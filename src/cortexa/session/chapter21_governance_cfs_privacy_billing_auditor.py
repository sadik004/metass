"""Chapter 21: System Governance, Customer Feedback Score, Privacy/LDU & Billing Architecture.

Implements Master Meta Ads Engineering Handbook Chapter 21 (Sections 21.1 - 21.4):
- 21.1 Customer Feedback Score (0-5 scale: 3.0-5.0 Healthy, 2.0-2.9 Warning Zone
       with action required < 2.5, 1.0-1.9 Delivery Penalty 2x-3x CPM, < 1.0
       Permanently Banned; 4-step recovery protocol & 14d/30d audit cadence)
- 21.2 GDPR / CCPA Consent Mode & Limited Data Use (LDU) (Cookiebot/Pandectes CMP +
       GTM Consent Overview, ad_storage & ad_user_data enforced, sGTM blocks when
       x-ga-gcs denied, Shopify region-specific privacy, LDU only for opt-out or
       Automatic Geolocation country=0/state=0, never LDU globally on non-regulated)
- 21.3 Special Ad Categories (Housing, Credit, Employment, Politics mandatory
       declaration, Age 18-65+ & Gender All lock, 15-mile / 25-km minimum radius,
       no standard Lookalike -> Special Ad Audience with Closed-Won/Qualified seed,
       Creative-Led Filtering, Instant Form Conditional Logic, 48-72h CPQL check)
- 21.4 Billing, Credit Line & BM Ownership Architecture (Client-owned Verified BM
       housing Page/Domain/Pixel/Ad Account, agency Partner access only, Primary
       + different-bank Backup Credit Card pre-approved for FACEBK *ADS, Monthly
       Invoicing / Meta Credit Line when >= $10k/mo for 3+ months, strict Timezone
       & Currency lock matching store/backend)

Strict engineering invariants:
- Pure Decimal arithmetic (allow_inf_nan=False, ROUND_HALF_UP), zero binary float.
- Pydantic v2 DTOs with ConfigDict(extra="ignore", frozen=True).
- O(1) lookup sets/dicts; zero quadratic scans; zero silent exception masking.
"""
from __future__ import annotations

from decimal import Decimal, ROUND_DOWN, ROUND_HALF_UP
from typing import List, Literal, Optional, Tuple

from pydantic import BaseModel, ConfigDict, Field, field_validator


_ZERO = Decimal("0")
_Q2 = Decimal("0.01")

# 21.1 Customer Feedback Score thresholds (0.00 - 5.00)
_CFS_MIN = Decimal("0.00")
_CFS_MAX = Decimal("5.00")
_CFS_BAN_THRESHOLD = Decimal("1.00")
_CFS_PENALTY_THRESHOLD = Decimal("2.00")
_CFS_PROACTIVE_ACTION_THRESHOLD = Decimal("2.50")
_CFS_HEALTHY_THRESHOLD = Decimal("3.00")
_CFS_MAX_AUDIT_DAYS_HEALTHY = 30
_CFS_MAX_AUDIT_DAYS_RECOVERING = 14
_CFS_CPM_PENALTY_MULTIPLIER = Decimal("2.00")

# 21.3 Special Ad Categories thresholds
_REGULATED_SPECIAL_AD_CATEGORIES = frozenset(
    {"HOUSING", "CREDIT", "EMPLOYMENT", "POLITICS"}
)
_MIN_RADIUS_MILES = Decimal("15.00")
_MIN_RADIUS_KM = Decimal("25.00")

# 21.4 Billing & Credit Line thresholds
_CREDIT_LINE_MIN_MONTHLY_SPEND_USD = Decimal("10000.00")
_CREDIT_LINE_MIN_MONTHS = 3
_MIN_VALID_PAYMENT_METHODS = 2

# Blocking code sets (O(1) membership)
_CFS_BLOCK_CODES = frozenset(
    {
        "CH21_CFS_PAGE_BANNED",
        "CH21_CFS_DELIVERY_PENALTY",
        "CH21_CFS_BELOW_2_5_ACTION_REQUIRED",
        "CH21_CFS_RECOVERY_PROTOCOL_INCOMPLETE",
        "CH21_CFS_CPM_INFLATION_CONFIRMED",
    }
)
_PRIVACY_BLOCK_CODES = frozenset(
    {
        "CH21_GDPR_CONSENT_LEAK_ON_DENIED",
        "CH21_GDPR_CMP_OR_GTM_MISSING",
        "CH21_GDPR_CONSENT_SIGNALS_NOT_ENFORCED",
        "CH21_CCPA_LDU_MISSING_ON_OPTOUT",
        "CH21_CCPA_REGION_PRIVACY_DISABLED",
        "CH21_LDU_OVER_APPLIED_NON_REGULATED",
    }
)
_SPECIAL_AD_BLOCK_CODES = frozenset(
    {
        "CH21_SPECIAL_AD_CATEGORY_MISSING",
        "CH21_SPECIAL_AD_STANDARD_LOOKALIKE_USED",
        "CH21_SPECIAL_AD_DEMOGRAPHIC_UNLOCKED",
        "CH21_SPECIAL_AD_RADIUS_TOO_SMALL",
        "CH21_SPECIAL_AD_RADIUS_MISSING",
    }
)
_BILLING_BLOCK_CODES = frozenset(
    {
        "CH21_BM_NOT_CLIENT_OWNED",
        "CH21_ASSETS_NOT_IN_CLIENT_BM",
        "CH21_BUSINESS_INFO_UNVERIFIED",
        "CH21_PAYMENT_FAILED_ACTIVE_DISRUPTION",
        "CH21_BACKUP_PAYMENT_METHOD_MISSING",
        "CH21_BANK_FACEBK_PREAPPROVAL_MISSING",
        "CH21_TIMEZONE_MISMATCH",
        "CH21_CURRENCY_MISMATCH",
    }
)


def _q2(val: Decimal) -> Decimal:
    return val.quantize(_Q2, rounding=ROUND_HALF_UP)


def _q2_floor(val: Decimal) -> Decimal:
    """Truncate to 2 decimals so boundary values like 2.995 never round up into 3.00 HEALTHY."""
    return val.quantize(_Q2, rounding=ROUND_DOWN)


def _norm_upper(val: str) -> str:
    return val.strip().upper()


def _has_block_code(findings: Tuple[str, ...], block_codes: frozenset[str]) -> bool:
    return any(f.split(":", 1)[0] in block_codes for f in findings)


# ---------------------------------------------------------------------------
# 21.1 Customer Feedback Score (CFS) DTOs
# ---------------------------------------------------------------------------
class CustomerFeedbackScoreInput(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    cfs_score: Decimal = Field(default=Decimal("3.80"), allow_inf_nan=False, ge=_CFS_MIN, le=_CFS_MAX)
    days_since_last_cfs_audit: int = Field(default=10, ge=0)
    cpm_current_usd: Decimal = Field(default=Decimal("10.00"), allow_inf_nan=False, ge=_ZERO)
    cpm_baseline_usd: Decimal = Field(default=Decimal("10.00"), allow_inf_nan=False, ge=_ZERO)
    # 4-step recovery protocol
    exaggerated_claims_removed: bool = True
    high_complaint_products_paused: bool = True
    tracking_notifications_enabled: bool = True
    happy_call_48h_enabled: bool = True


class CustomerFeedbackScoreAuditDTO(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    passed: bool
    cfs_score: Decimal = Field(..., allow_inf_nan=False)
    tier: Literal["HEALTHY", "WARNING_ZONE", "DELIVERY_PENALTY", "BANNED"]
    cpm_multiplier: Decimal = Field(..., allow_inf_nan=False)
    recovery_protocol_complete: bool
    findings: Tuple[str, ...] = ()


# ---------------------------------------------------------------------------
# 21.2 GDPR / CCPA Consent Mode & Limited Data Use (LDU) DTOs
# ---------------------------------------------------------------------------
class PrivacyLduComplianceInput(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    serves_eu_uk_gdpr: bool = False
    gdpr_cmp_installed: bool = True
    gtm_consent_overview_enabled: bool = True
    ad_storage_enforced: bool = True
    ad_user_data_enforced: bool = True
    sgtm_blocks_when_gcs_denied: bool = True
    eu_reject_all_fires_events: bool = False

    serves_us_ccpa: bool = False
    shopify_region_privacy_enabled: bool = True
    ldu_mode: Literal["OFF", "OPT_OUT_ONLY", "AUTO_GEO_0_0", "GLOBAL_ALL_USERS"] = "OFF"
    ca_opt_out_sends_ldu: bool = True
    non_regulated_regions_ldu_active: bool = False


class PrivacyLduComplianceAuditDTO(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    passed: bool
    gdpr_compliant: bool
    ccpa_ldu_compliant: bool
    ldu_over_applied: bool
    findings: Tuple[str, ...] = ()


# ---------------------------------------------------------------------------
# 21.3 Special Ad Categories DTOs
# ---------------------------------------------------------------------------
class SpecialAdCategoryInput(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    declared_vertical: Literal["NONE", "HOUSING", "CREDIT", "EMPLOYMENT", "POLITICS"] = "NONE"
    selected_special_ad_category: Literal[
        "NONE", "HOUSING", "CREDIT", "EMPLOYMENT", "POLITICS"
    ] = "NONE"
    age_18_65_gender_all_locked: bool = True
    targeting_radius_miles: Optional[Decimal] = Field(default=None, allow_inf_nan=False, ge=_ZERO)
    targeting_radius_km: Optional[Decimal] = Field(default=None, allow_inf_nan=False, ge=_ZERO)
    uses_standard_lookalike: bool = False
    uses_special_ad_audience: bool = True
    special_ad_audience_seeded_with_qualified: bool = True
    creative_led_filtering_enabled: bool = True
    instant_form_conditional_logic_enabled: bool = True
    cpql_actual_usd: Optional[Decimal] = Field(default=None, allow_inf_nan=False, ge=_ZERO)
    cpql_target_usd: Optional[Decimal] = Field(default=None, allow_inf_nan=False, ge=_ZERO)


class SpecialAdCategoryAuditDTO(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    passed: bool
    category_required: bool
    category_properly_declared: bool
    pro_techniques_score: int
    findings: Tuple[str, ...] = ()


# ---------------------------------------------------------------------------
# 21.4 Billing, Credit Line & BM Ownership Architecture DTOs
# ---------------------------------------------------------------------------
class BillingBmOwnershipInput(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    client_owns_verified_bm: bool = True
    assets_in_client_bm: bool = True
    agency_uses_partner_access: bool = True
    business_info_verified: bool = True

    valid_payment_methods_count: int = Field(default=2, ge=0)
    backup_card_different_bank: bool = True
    bank_preapproved_facebk_charges: bool = True
    payment_failed_last_30d: bool = False

    monthly_spend_usd: Decimal = Field(default=Decimal("5000.00"), allow_inf_nan=False, ge=_ZERO)
    consecutive_months_10k_plus: int = Field(default=0, ge=0)
    has_meta_credit_line: bool = False
    credit_line_applied: bool = False

    ad_account_timezone: str = "Asia/Dhaka"
    store_backend_timezone: str = "Asia/Dhaka"
    ad_account_currency: str = "USD"
    store_backend_currency: str = "USD"

    @field_validator(
        "ad_account_timezone",
        "store_backend_timezone",
        "ad_account_currency",
        "store_backend_currency",
    )
    @classmethod
    def _strip_non_empty(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Value must be non-empty")
        return stripped


class BillingBmOwnershipAuditDTO(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    passed: bool
    bm_ownership_sound: bool
    billing_resilient: bool
    credit_line_eligible: bool
    timezone_matched: bool
    currency_matched: bool
    findings: Tuple[str, ...] = ()


# ---------------------------------------------------------------------------
# Aggregate Chapter 21 Input & Report DTOs
# ---------------------------------------------------------------------------
class Chapter21GovernanceCfsPrivacyBillingInput(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_account_id: str = Field(..., min_length=1)
    customer_feedback: Optional[CustomerFeedbackScoreInput] = None
    privacy_ldu: Optional[PrivacyLduComplianceInput] = None
    special_ad_category: Optional[SpecialAdCategoryInput] = None
    billing_bm_ownership: Optional[BillingBmOwnershipInput] = None


class Chapter21GovernanceCfsPrivacyBillingReport(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_account_id: str
    overall_passed: bool
    scaling_blocked: bool
    customer_feedback_audit: Optional[CustomerFeedbackScoreAuditDTO] = None
    privacy_ldu_audit: Optional[PrivacyLduComplianceAuditDTO] = None
    special_ad_category_audit: Optional[SpecialAdCategoryAuditDTO] = None
    billing_bm_ownership_audit: Optional[BillingBmOwnershipAuditDTO] = None
    priority_fix_plan: Tuple[str, ...] = ()
    warnings: Tuple[str, ...] = ()


# ---------------------------------------------------------------------------
# Auditor Implementation
# ---------------------------------------------------------------------------
class Chapter21GovernanceCfsPrivacyBillingAuditor:
    """Audits Meta Ads Chapter 21 governance, CFS, privacy/LDU, Special Ad & billing."""

    def audit_customer_feedback(
        self, inp: CustomerFeedbackScoreInput
    ) -> CustomerFeedbackScoreAuditDTO:
        findings: List[str] = []
        score = _q2_floor(inp.cfs_score)

        if score < _CFS_BAN_THRESHOLD:
            tier: Literal["HEALTHY", "WARNING_ZONE", "DELIVERY_PENALTY", "BANNED"] = "BANNED"
            findings.append(
                f"CH21_CFS_PAGE_BANNED: CFS {score} < 1.00; Page is permanently banned from advertising."
            )
        elif score < _CFS_PENALTY_THRESHOLD:
            tier = "DELIVERY_PENALTY"
            findings.append(
                f"CH21_CFS_DELIVERY_PENALTY: CFS {score} in 1.00-1.99 range; Meta applies 2x-3x CPM delivery penalty."
            )
        elif score < _CFS_HEALTHY_THRESHOLD:
            tier = "WARNING_ZONE"
            if score < _CFS_PROACTIVE_ACTION_THRESHOLD:
                findings.append(
                    f"CH21_CFS_BELOW_2_5_ACTION_REQUIRED: CFS {score} < 2.50 proactive floor; execute recovery before penalty."
                )
            else:
                findings.append(
                    f"CH21_CFS_WARNING_ZONE: CFS {score} in 2.00-2.99 warning zone; monitor bi-weekly toward 3.00+."
                )
        else:
            tier = "HEALTHY"

        cpm_multiplier = (
            _q2(inp.cpm_current_usd / inp.cpm_baseline_usd)
            if inp.cpm_baseline_usd > _ZERO
            else _q2(_ZERO)
        )
        if tier in {"DELIVERY_PENALTY", "WARNING_ZONE"} and cpm_multiplier >= _CFS_CPM_PENALTY_MULTIPLIER:
            findings.append(
                f"CH21_CFS_CPM_INFLATION_CONFIRMED: Current CPM is {cpm_multiplier}x baseline ({inp.cpm_current_usd} vs {inp.cpm_baseline_usd})."
            )

        recovery_complete = (
            inp.exaggerated_claims_removed
            and inp.high_complaint_products_paused
            and inp.tracking_notifications_enabled
            and inp.happy_call_48h_enabled
        )
        if score < _CFS_HEALTHY_THRESHOLD and not recovery_complete:
            findings.append(
                "CH21_CFS_RECOVERY_PROTOCOL_INCOMPLETE: Enforce all 4 recovery steps (remove exaggerated claims, pause high-complaint SKUs, instant tracking SMS/WhatsApp, 48h happy call)."
            )

        max_audit_days = (
            _CFS_MAX_AUDIT_DAYS_RECOVERING
            if score < _CFS_HEALTHY_THRESHOLD
            else _CFS_MAX_AUDIT_DAYS_HEALTHY
        )
        if inp.days_since_last_cfs_audit > max_audit_days:
            findings.append(
                f"CH21_CFS_AUDIT_STALE: {inp.days_since_last_cfs_audit}d since last Account Quality CFS check (max {max_audit_days}d)."
            )

        passed = (
            tier == "HEALTHY"
            and inp.days_since_last_cfs_audit <= max_audit_days
        )
        return CustomerFeedbackScoreAuditDTO(
            passed=passed,
            cfs_score=score,
            tier=tier,
            cpm_multiplier=cpm_multiplier,
            recovery_protocol_complete=recovery_complete,
            findings=tuple(findings),
        )

    def audit_privacy_ldu(
        self, inp: PrivacyLduComplianceInput
    ) -> PrivacyLduComplianceAuditDTO:
        findings: List[str] = []
        gdpr_ok = True
        ccpa_ok = True
        ldu_over_applied = False

        if inp.serves_eu_uk_gdpr:
            if not (inp.gdpr_cmp_installed and inp.gtm_consent_overview_enabled):
                gdpr_ok = False
                findings.append(
                    "CH21_GDPR_CMP_OR_GTM_MISSING: Install Cookiebot/Pandectes CMP and enable GTM Consent Overview for EU/UK."
                )
            if not (inp.ad_storage_enforced and inp.ad_user_data_enforced):
                gdpr_ok = False
                findings.append(
                    "CH21_GDPR_CONSENT_SIGNALS_NOT_ENFORCED: Require ad_storage and ad_user_data consent on Pixel & GA4 tags."
                )
            if not inp.sgtm_blocks_when_gcs_denied or inp.eu_reject_all_fires_events:
                gdpr_ok = False
                findings.append(
                    "CH21_GDPR_CONSENT_LEAK_ON_DENIED: Events fire when x-ga-gcs is denied or Reject All is clicked."
                )

        if inp.serves_us_ccpa:
            if not inp.shopify_region_privacy_enabled:
                ccpa_ok = False
                findings.append(
                    "CH21_CCPA_REGION_PRIVACY_DISABLED: Enable Shopify Region-specific privacy for US regulated states."
                )
            if inp.ldu_mode == "OFF" or not inp.ca_opt_out_sends_ldu:
                ccpa_ok = False
                findings.append(
                    "CH21_CCPA_LDU_MISSING_ON_OPTOUT: California/CCPA opt-out must send data_processing_options=['LDU'] or use AUTO_GEO_0_0."
                )

        if inp.ldu_mode == "GLOBAL_ALL_USERS" or inp.non_regulated_regions_ldu_active:
            ldu_over_applied = True
            ccpa_ok = False
            findings.append(
                "CH21_LDU_OVER_APPLIED_NON_REGULATED: LDU is enabled globally/in non-regulated regions, breaking retargeting."
            )

        passed = gdpr_ok and ccpa_ok and not ldu_over_applied
        return PrivacyLduComplianceAuditDTO(
            passed=passed,
            gdpr_compliant=gdpr_ok,
            ccpa_ldu_compliant=ccpa_ok,
            ldu_over_applied=ldu_over_applied,
            findings=tuple(findings),
        )

    def audit_special_ad_category(
        self, inp: SpecialAdCategoryInput
    ) -> SpecialAdCategoryAuditDTO:
        findings: List[str] = []
        category_required = inp.declared_vertical in _REGULATED_SPECIAL_AD_CATEGORIES

        if not category_required:
            if inp.selected_special_ad_category != "NONE":
                return SpecialAdCategoryAuditDTO(
                    passed=False,
                    category_required=False,
                    category_properly_declared=False,
                    pro_techniques_score=3,
                    findings=(
                        f"CH21_SPECIAL_AD_CATEGORY_UNNECESSARILY_ENABLED: Vertical is NONE but Special Ad Category '{inp.selected_special_ad_category}' is enabled, restricting Age/Gender/Lookalike.",
                    ),
                )
            return SpecialAdCategoryAuditDTO(
                passed=True,
                category_required=False,
                category_properly_declared=True,
                pro_techniques_score=3,
                findings=(),
            )

        category_declared = inp.selected_special_ad_category == inp.declared_vertical
        if not category_declared:
            findings.append(
                f"CH21_SPECIAL_AD_CATEGORY_MISSING: Vertical {inp.declared_vertical} requires Special Ad Category '{inp.declared_vertical}' (account ban risk)."
            )

        if not inp.age_18_65_gender_all_locked:
            findings.append(
                "CH21_SPECIAL_AD_DEMOGRAPHIC_UNLOCKED: Special Ad Category Ad Set must lock Age 18-65+ and Gender All."
            )

        if inp.targeting_radius_miles is None and inp.targeting_radius_km is None:
            findings.append(
                "CH21_SPECIAL_AD_RADIUS_MISSING: Targeting radius must be explicitly provided (>= 15 miles / 25 km) for Special Ad Categories."
            )
        else:
            radius_ok = True
            if inp.targeting_radius_miles is not None and inp.targeting_radius_miles < _MIN_RADIUS_MILES:
                radius_ok = False
            if inp.targeting_radius_km is not None and inp.targeting_radius_km < _MIN_RADIUS_KM:
                radius_ok = False
            if not radius_ok:
                findings.append(
                    "CH21_SPECIAL_AD_RADIUS_TOO_SMALL: Minimum targeting radius is 15 miles / 25 km."
                )

        if inp.uses_standard_lookalike:
            findings.append(
                "CH21_SPECIAL_AD_STANDARD_LOOKALIKE_USED: Standard Lookalike is disallowed; replace with Special Ad Audience."
            )

        pro_score = 0
        if inp.uses_special_ad_audience and inp.special_ad_audience_seeded_with_qualified:
            pro_score += 1
        else:
            findings.append(
                "CH21_SPECIAL_AD_AUDIENCE_UNSEEDED: Seed Special Ad Audience with Closed-Won Buyers / Qualified Leads."
            )

        if inp.creative_led_filtering_enabled:
            pro_score += 1
        else:
            findings.append(
                "CH21_SPECIAL_AD_CREATIVE_FILTER_MISSING: Add Creative-Led Filtering in first 3s & headline to qualify leads."
            )

        if inp.instant_form_conditional_logic_enabled:
            pro_score += 1
        else:
            findings.append(
                "CH21_SPECIAL_AD_CONDITIONAL_LOGIC_MISSING: Enable Instant Form Conditional Logic to filter unqualified leads."
            )

        if (
            inp.cpql_actual_usd is not None
            and inp.cpql_target_usd is not None
            and inp.cpql_target_usd > _ZERO
            and inp.cpql_actual_usd > inp.cpql_target_usd
        ):
            findings.append(
                f"CH21_SPECIAL_AD_CPQL_ABOVE_TARGET: 48-72h CPQL ${inp.cpql_actual_usd} exceeds target ${inp.cpql_target_usd}."
            )

        passed = len(findings) == 0
        return SpecialAdCategoryAuditDTO(
            passed=passed,
            category_required=True,
            category_properly_declared=category_declared,
            pro_techniques_score=pro_score,
            findings=tuple(findings),
        )

    def audit_billing_bm_ownership(
        self, inp: BillingBmOwnershipInput
    ) -> BillingBmOwnershipAuditDTO:
        findings: List[str] = []

        bm_sound = (
            inp.client_owns_verified_bm
            and inp.assets_in_client_bm
            and inp.agency_uses_partner_access
            and inp.business_info_verified
        )
        if not inp.client_owns_verified_bm:
            findings.append(
                "CH21_BM_NOT_CLIENT_OWNED: Client must own the Verified Business Manager to prevent agency lock-in."
            )
        if not inp.assets_in_client_bm:
            findings.append(
                "CH21_ASSETS_NOT_IN_CLIENT_BM: Page, Domain, Pixel, and Ad Account must reside in client's BM."
            )
        if not inp.agency_uses_partner_access:
            findings.append(
                "CH21_AGENCY_PARTNER_ACCESS_MISSING: Agency must access assets via Partners > Add, not asset ownership."
            )
        if not inp.business_info_verified:
            findings.append(
                "CH21_BUSINESS_INFO_UNVERIFIED: Complete BM Business Verification (green Verified badge) before scaling."
            )

        billing_resilient = (
            not inp.payment_failed_last_30d
            and inp.valid_payment_methods_count >= _MIN_VALID_PAYMENT_METHODS
            and inp.backup_card_different_bank
            and inp.bank_preapproved_facebk_charges
        )
        if inp.payment_failed_last_30d:
            findings.append(
                "CH21_PAYMENT_FAILED_ACTIVE_DISRUPTION: Payment failure in last 30d risks ad pause and learning reset."
            )
        if inp.valid_payment_methods_count < _MIN_VALID_PAYMENT_METHODS or not inp.backup_card_different_bank:
            findings.append(
                "CH21_BACKUP_PAYMENT_METHOD_MISSING: Add Primary Corporate Card + Backup Card from a different bank."
            )
        if not inp.bank_preapproved_facebk_charges:
            findings.append(
                "CH21_BANK_FACEBK_PREAPPROVAL_MISSING: Pre-approve FACEBK *ADS charges with issuing bank to prevent fraud blocks."
            )

        credit_line_eligible = (
            inp.business_info_verified
            and inp.monthly_spend_usd >= _CREDIT_LINE_MIN_MONTHLY_SPEND_USD
            and inp.consecutive_months_10k_plus >= _CREDIT_LINE_MIN_MONTHS
        )
        if credit_line_eligible and not (inp.has_meta_credit_line or inp.credit_line_applied):
            findings.append(
                "CH21_META_CREDIT_LINE_NOT_APPLIED: Eligible for Monthly Invoicing ($10k+/mo for 3+ months); apply for Meta Credit Line."
            )

        tz_matched = _norm_upper(inp.ad_account_timezone) == _norm_upper(inp.store_backend_timezone)
        if not tz_matched:
            findings.append(
                f"CH21_TIMEZONE_MISMATCH: Ad Account timezone '{inp.ad_account_timezone}' != store/backend '{inp.store_backend_timezone}' (locked after creation)."
            )

        curr_matched = _norm_upper(inp.ad_account_currency) == _norm_upper(inp.store_backend_currency)
        if not curr_matched:
            findings.append(
                f"CH21_CURRENCY_MISMATCH: Ad Account currency '{inp.ad_account_currency}' != store/backend '{inp.store_backend_currency}' (locked after creation)."
            )

        passed = (
            bm_sound
            and billing_resilient
            and tz_matched
            and curr_matched
            and not (credit_line_eligible and not (inp.has_meta_credit_line or inp.credit_line_applied))
        )
        return BillingBmOwnershipAuditDTO(
            passed=passed,
            bm_ownership_sound=bm_sound,
            billing_resilient=billing_resilient,
            credit_line_eligible=credit_line_eligible,
            timezone_matched=tz_matched,
            currency_matched=curr_matched,
            findings=tuple(findings),
        )

    def audit(
        self, inp: Chapter21GovernanceCfsPrivacyBillingInput
    ) -> Chapter21GovernanceCfsPrivacyBillingReport:
        return self.run_audit(inp)

    def run_audit(
        self, inp: Chapter21GovernanceCfsPrivacyBillingInput
    ) -> Chapter21GovernanceCfsPrivacyBillingReport:
        warnings: List[str] = []
        priority_fix_plan: List[str] = []
        scaling_blocked = False

        cfs_res: Optional[CustomerFeedbackScoreAuditDTO] = None
        privacy_res: Optional[PrivacyLduComplianceAuditDTO] = None
        special_res: Optional[SpecialAdCategoryAuditDTO] = None
        billing_res: Optional[BillingBmOwnershipAuditDTO] = None

        if inp.customer_feedback is not None:
            cfs_res = self.audit_customer_feedback(inp.customer_feedback)
            priority_fix_plan.extend(cfs_res.findings)
            if _has_block_code(cfs_res.findings, _CFS_BLOCK_CODES):
                scaling_blocked = True

        if inp.privacy_ldu is not None:
            privacy_res = self.audit_privacy_ldu(inp.privacy_ldu)
            priority_fix_plan.extend(privacy_res.findings)
            if _has_block_code(privacy_res.findings, _PRIVACY_BLOCK_CODES):
                scaling_blocked = True

        if inp.special_ad_category is not None:
            special_res = self.audit_special_ad_category(inp.special_ad_category)
            priority_fix_plan.extend(special_res.findings)
            if _has_block_code(special_res.findings, _SPECIAL_AD_BLOCK_CODES):
                scaling_blocked = True

        if inp.billing_bm_ownership is not None:
            billing_res = self.audit_billing_bm_ownership(inp.billing_bm_ownership)
            priority_fix_plan.extend(billing_res.findings)
            if _has_block_code(billing_res.findings, _BILLING_BLOCK_CODES):
                scaling_blocked = True

        sub_results = [r for r in (cfs_res, privacy_res, special_res, billing_res) if r is not None]
        if not sub_results:
            warnings.append(
                "Chapter 21 Governance, CFS, Privacy/LDU & Billing audit skipped: no telemetry sections provided."
            )
            overall_passed = True
        else:
            overall_passed = all(r.passed for r in sub_results)

        return Chapter21GovernanceCfsPrivacyBillingReport(
            ad_account_id=inp.ad_account_id,
            overall_passed=overall_passed,
            scaling_blocked=scaling_blocked,
            customer_feedback_audit=cfs_res,
            privacy_ldu_audit=privacy_res,
            special_ad_category_audit=special_res,
            billing_bm_ownership_audit=billing_res,
            priority_fix_plan=tuple(priority_fix_plan),
            warnings=tuple(warnings),
        )
