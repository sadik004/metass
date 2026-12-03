"""Chapter 10: Business Manager Security, Policy Protection & Restriction Recovery.

Implements Master Meta Ads Engineering Handbook Chapter 10 (Sections 10.1 - 10.5):
- 10.1 Meta Ad Policy Firewall (Personal Attributes, Before/After, Unrealistic Claims, Engagement Bait, Landing Page, Circumvention)
- 10.2 Business Manager Security Architecture (2FA, Business Verification, 2-3 Admins, Holding BM Vault, Backup Ad Account & Pixel)
- 10.3 Ad Reject / Account Restriction Appeal SOP (Delete Rejected Ads First, Clean Landing Page, False Positive Template, 24-72h Cooldown)
- 10.4 Page Quality & Customer Feedback Score (0-5 Scale, < 2.0 Delivery Penalty, < 1.0 Permanent Ban Risk, 30-60d Service Recovery)
- 10.5 Account Rescue & 2-Hour Disaster Recovery Checklist (5-Step 120-Minute Failover Protocol, New Backup Card Rule, Drive Backup)

Strict engineering invariants:
- Pure Decimal arithmetic (allow_inf_nan=False, ROUND_HALF_UP), zero binary float.
- Pydantic v2 DTOs with ConfigDict(extra="ignore", frozen=True).
- O(1) lookup sets/dicts; zero quadratic scans; zero silent exception masking.
"""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
import re
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


_ZERO = Decimal("0")
_HUNDRED = Decimal("100")
_Q2 = Decimal("0.01")

_BM_REDUNDANCY_SPEND_THRESHOLD = Decimal("2000.00")
_MIN_FULL_CONTROL_ADMINS = 2
_MIN_AD_ACCOUNTS = 2

_APPEAL_MIN_COOLDOWN_HOURS = Decimal("24")
_APPEAL_MAX_COOLDOWN_HOURS = Decimal("72")

_CFS_MIN_BOUND = Decimal("0")
_CFS_MAX_BOUND = Decimal("5.00")
_CFS_HEALTHY_MIN = Decimal("3.00")
_CFS_WARNING_MIN = Decimal("2.00")
_CFS_PENALTY_MIN = Decimal("1.00")

_DISASTER_RECOVERY_SLA_MINUTES = Decimal("120")

# Pre-compiled O(1) regex patterns for 10.1 Policy Firewall (English + Bengali handbook phrases)
_PERSONAL_ATTRIBUTES_RE = re.compile(
    r"(?i)(?:"
    r"আপনার\s*কি\s*(?:মুখে\s*)?ব্রণ\s*আছে|"
    r"আপনার\s*কি\s*চুল\s*পড়ে|"
    r"আপনার\s*কি\s*ওজন|"
    r"\bdo\s+you\s+(?:have|suffer\s+from|struggle\s+with)\b|"
    r"\bare\s+you\s+(?:overweight|broke|bald|depressed|tired\s+of\s+your)\b|"
    r"\byour\s+(?:acne|hair\s+loss|debt|belly\s+fat)\b"
    r")"
)
_UNREALISTIC_CLAIMS_RE = re.compile(
    r"(?i)(?:"
    r"(?:\d+|৭)\s*দিনে\s*গ্যারান্টিড|"
    r"(?:\d+|১)\s*মাসে\s*লাখপতি|"
    r"১০০%\s*(?:গ্যারান্টি|সমাধান|নিরাময়)|"
    r"\bguaranteed\s+(?:weight\s+loss|income|results|cure)\b|"
    r"\b100%\s*(?:guaranteed|cure|effective)\b|"
    r"\bget\s+rich\s+quick\b|\bovernight\s+results\b|\bin\s+7\s+days\s+guaranteed\b"
    r")"
)
_ENGAGEMENT_BAIT_RE = re.compile(
    r"(?i)(?:"
    r"নিচের\s*বাটনে\s*ক্লিক\s*করুন|"
    r"লাইক[\s\-]*কমেন্ট\s*করুন|"
    r"\blike\s+and\s+comment\b|"
    r"\bcomment\s+below\b|"
    r"\btag\s+a\s+friend\b|"
    r"\bshare\s+this\s+post\b"
    r")"
)


def _q2(val: Decimal) -> Decimal:
    return val.quantize(_Q2, rounding=ROUND_HALF_UP)


# ---------------------------------------------------------------------------
# 10.1 Meta Ad Policy Firewall
# ---------------------------------------------------------------------------


class AdCreativePolicySample(BaseModel):
    """Single ad creative + copy payload for 10.1 pre-flight policy firewall."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_id: str
    ad_copy: str = ""
    video_script_or_ocr_text: str = ""
    has_before_after_split_image: bool = False
    is_rejected_ad: bool = False
    was_duplicated_after_rejection: bool = False
    is_false_positive: bool = False


class PolicyFirewallInput(BaseModel):
    """Input payload for 10.1 Meta Ad Policy Firewall."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    ads: list[AdCreativePolicySample] = Field(default_factory=list)
    has_privacy_policy: bool = True
    has_terms_of_service: bool = True
    has_refund_policy: bool = True
    has_real_contact_info: bool = True
    rejected_ads_pending_deletion: int = Field(default=0, ge=0)


class PolicyFirewallReport(BaseModel):
    """Report for 10.1 Meta Ad Policy Firewall."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    flagged_ad_ids: list[str] = Field(default_factory=list)
    circumventing_systems_risk: bool
    landing_page_compliant: bool
    risk_level: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
    safe_alternatives: list[str] = Field(default_factory=list)
    passed: bool
    warnings: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# 10.2 Business Manager Security Architecture
# ---------------------------------------------------------------------------


class BmSecurityInput(BaseModel):
    """Input payload for 10.2 Business Manager Security & Redundancy Architecture."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    monthly_spend: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    two_factor_auth_enforced: bool = True
    business_verified: bool = True
    full_control_admin_count: int = Field(default=2, ge=0)
    uses_holding_bm_vault: bool = True
    operational_bm_separated: bool = True
    ad_account_count: int = Field(default=2, ge=0)
    backup_pixel_ready: bool = True
    restricted_admin_ids: list[str] = Field(default_factory=list)


class BmSecurityReport(BaseModel):
    """Report for 10.2 Business Manager Security Architecture."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    spof_risk_detected: bool
    redundancy_mandatory: bool
    redundancy_score_pct: Decimal
    passed: bool
    remediation_actions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# 10.3 Ad Reject / Account Restriction Appeal SOP
# ---------------------------------------------------------------------------


class AppealSopInput(BaseModel):
    """Input payload for 10.3 Account Restriction Appeal SOP."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_account_id: str = ""
    brand_name: str = ""
    website_url: str = ""
    product_summary: str = ""
    restriction_detected: bool = False
    is_false_positive: bool = True
    rejected_ads_deleted_before_appeal: bool = True
    landing_page_cleaned_before_appeal: bool = True
    tickets_opened_last_24h: int = Field(default=0, ge=0)
    hours_since_last_appeal: Optional[Decimal] = Field(
        default=None, ge=_ZERO, allow_inf_nan=False
    )
    case_id_saved: bool = True


class AppealSopReport(BaseModel):
    """Report for 10.3 Account Restriction Appeal SOP."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    appeal_ready: bool
    cooldown_violation: bool
    generated_appeal_message: str
    passed: bool
    warnings: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# 10.4 Page Quality & Customer Feedback Score (CFS)
# ---------------------------------------------------------------------------


class CfsHealthInput(BaseModel):
    """Input payload for 10.4 Page Quality & Customer Feedback Score."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    cfs_score: Decimal = Field(
        ge=_CFS_MIN_BOUND, le=_CFS_MAX_BOUND, allow_inf_nan=False
    )
    accurate_delivery_promises: bool = True
    tracking_sent_on_order: bool = True
    whatsapp_feedback_48h: bool = True
    support_number_on_packaging: bool = True


class CfsHealthReport(BaseModel):
    """Report for 10.4 Page Quality & Customer Feedback Score."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    cfs_score: Decimal
    cfs_tier: Literal["HEALTHY", "WARNING", "DELIVERY_PENALTY", "PERMANENT_BAN_RISK"]
    delivery_penalty_active: bool
    scaling_blocked: bool
    estimated_recovery_days: str
    passed: bool
    warnings: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# 10.5 Account Rescue & 2-Hour Disaster Recovery Checklist
# ---------------------------------------------------------------------------


class DisasterRecoveryInput(BaseModel):
    """Input payload for 10.5 2-Hour Account Rescue & Disaster Recovery Checklist."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    main_account_disabled: bool = False
    step1_account_quality_checked_and_flagged_deleted: bool = True
    step2_appeal_and_support_ticket_opened: bool = True
    step3_backup_account_activated_with_new_card: bool = True
    step4_clean_winning_creatives_launched: bool = True
    step5_delivery_and_events_manager_green: bool = True
    reused_flagged_payment_card: bool = False
    page_banned: bool = False
    monthly_creative_copy_drive_backup: bool = True
    recovery_elapsed_minutes: Optional[Decimal] = Field(
        default=None, ge=_ZERO, allow_inf_nan=False
    )


class DisasterRecoveryReport(BaseModel):
    """Report for 10.5 2-Hour Account Rescue & Disaster Recovery Checklist."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    completed_steps_count: int
    total_steps: int
    failover_completed: bool
    sla_120m_met: bool
    pixel_reusable_on_backup: bool
    passed: bool
    warnings: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Unified Chapter 10 Input & Report
# ---------------------------------------------------------------------------


class Chapter10SecurityRecoveryInput(BaseModel):
    """Unified Chapter 10 input model wired into MetaHospitalMcpRouter & Schema ETL."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_account_id: str = ""
    policy_firewall: Optional[PolicyFirewallInput] = None
    bm_security: Optional[BmSecurityInput] = None
    appeal_sop: Optional[AppealSopInput] = None
    cfs_health: Optional[CfsHealthInput] = None
    disaster_recovery: Optional[DisasterRecoveryInput] = None


class Chapter10SecurityRecoveryReport(BaseModel):
    """Unified Chapter 10 audit report."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_account_id: str
    policy_firewall: Optional[PolicyFirewallReport] = None
    bm_security: Optional[BmSecurityReport] = None
    appeal_sop: Optional[AppealSopReport] = None
    cfs_health: Optional[CfsHealthReport] = None
    disaster_recovery: Optional[DisasterRecoveryReport] = None
    overall_passed: bool
    passed: bool
    scaling_blocked: bool
    priority_fix_plan: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class Chapter10SecurityRecoveryAuditor:
    """Stateless auditor for Chapter 10: BM Security, Policy Protection & Recovery."""

    def audit_policy_firewall(self, inp: PolicyFirewallInput) -> PolicyFirewallReport:
        issues: list[str] = []
        warnings: list[str] = []
        safe_alternatives: list[str] = []
        flagged_ids: list[str] = []
        circumventing_risk = False

        for ad in inp.ads:
            combined_text = f"{ad.ad_copy}\n{ad.video_script_or_ocr_text}".strip()
            ad_flagged = False

            if _PERSONAL_ATTRIBUTES_RE.search(combined_text):
                ad_flagged = True
                issues.append(
                    f"PERSONAL_ATTRIBUTES ({ad.ad_id}): Direct targeting of user attributes/vulnerabilities detected."
                )
                safe_alternatives.append(
                    f"{ad.ad_id}: Replace personal attribute callouts with social-proof framing "
                    "(e.g., 'Thousands now use this routine for clearer skin')."
                )

            if ad.has_before_after_split_image:
                ad_flagged = True
                issues.append(
                    f"BEFORE_AFTER_SPLIT_IMAGE ({ad.ad_id}): Side-by-side Before/After imagery violates Meta policy."
                )
                safe_alternatives.append(
                    f"{ad.ad_id}: Show only the 'After' outcome or usage process without split comparison."
                )

            if _UNREALISTIC_CLAIMS_RE.search(combined_text):
                ad_flagged = True
                issues.append(
                    f"UNREALISTIC_CLAIMS ({ad.ad_id}): Guaranteed or unrealistic outcome claim detected."
                )
                safe_alternatives.append(
                    f"{ad.ad_id}: Frame around realistic lifestyle/process benefits without time-bound guarantees."
                )

            if _ENGAGEMENT_BAIT_RE.search(combined_text):
                ad_flagged = True
                issues.append(
                    f"ENGAGEMENT_BAIT ({ad.ad_id}): Explicit click/like/comment/share bait detected."
                )
                safe_alternatives.append(
                    f"{ad.ad_id}: Use clean value CTA (e.g., 'Visit the link to claim today's 20% offer')."
                )

            if ad.was_duplicated_after_rejection:
                ad_flagged = True
                circumventing_risk = True
                issues.append(
                    f"CIRCUMVENTING_SYSTEMS ({ad.ad_id}): Rejected ad was duplicated instead of deleted; "
                    "high permanent ban risk."
                )
            elif ad.is_rejected_ad and not ad.is_false_positive:
                ad_flagged = True
                issues.append(
                    f"TRUE_POLICY_VIOLATION ({ad.ad_id}): Delete rejected ad immediately; do NOT appeal a true violation."
                )
            elif ad.is_rejected_ad and ad.is_false_positive and not ad_flagged:
                warnings.append(
                    f"FALSE_POSITIVE_CANDIDATE ({ad.ad_id}): Eligible for Account Quality Request Review."
                )

            if ad_flagged:
                flagged_ids.append(ad.ad_id)

        if inp.rejected_ads_pending_deletion > 0:
            issues.append(
                f"PENDING_REJECTED_ADS: {inp.rejected_ads_pending_deletion} rejected ad(s) still present; "
                "delete from Ads Manager instead of leaving or duplicating."
            )

        missing_lp: list[str] = []
        if not inp.has_privacy_policy:
            missing_lp.append("Privacy Policy")
        if not inp.has_terms_of_service:
            missing_lp.append("Terms of Service")
        if not inp.has_refund_policy:
            missing_lp.append("Refund Policy")
        if not inp.has_real_contact_info:
            missing_lp.append("Real Address/Email/Phone")

        landing_page_compliant = len(missing_lp) == 0
        if not landing_page_compliant:
            issues.append(
                f"LANDING_PAGE_NON_COMPLIANCE: Missing required footer/trust elements: {', '.join(missing_lp)}."
            )

        if circumventing_risk:
            risk_level: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"] = "CRITICAL"
        elif len(issues) >= 3 or (flagged_ids and not landing_page_compliant):
            risk_level = "HIGH"
        elif issues:
            risk_level = "MEDIUM"
        else:
            risk_level = "LOW"

        return PolicyFirewallReport(
            flagged_ad_ids=flagged_ids,
            circumventing_systems_risk=circumventing_risk,
            landing_page_compliant=landing_page_compliant,
            risk_level=risk_level,
            safe_alternatives=safe_alternatives,
            passed=len(issues) == 0,
            warnings=warnings,
            issues=issues,
        )

    def audit_bm_security(self, inp: BmSecurityInput) -> BmSecurityReport:
        issues: list[str] = []
        warnings: list[str] = []
        remediation: list[str] = []

        redundancy_mandatory = inp.monthly_spend >= _BM_REDUNDANCY_SPEND_THRESHOLD

        checks = (
            (
                inp.two_factor_auth_enforced,
                "BM_2FA_DISABLED: Enforce 2FA for all users in Business Settings > Security Center.",
                "Enable mandatory 2FA for all BM members.",
            ),
            (
                inp.business_verified,
                "BM_UNVERIFIED: Complete Business Verification with trade license/tax documents.",
                "Submit official business verification documents in Security Center.",
            ),
            (
                inp.full_control_admin_count >= _MIN_FULL_CONTROL_ADMINS,
                f"BM_SINGLE_ADMIN_SPOF: Only {inp.full_control_admin_count} Full Control Admin(s); "
                f"minimum {_MIN_FULL_CONTROL_ADMINS}-3 trusted admins required.",
                "Add 1-2 trusted backup Full Control Admins immediately.",
            ),
            (
                inp.uses_holding_bm_vault,
                "BM_NO_HOLDING_VAULT: Primary Page, Verified Domain & Master Pixel must live in a Holding BM vault.",
                "Isolate Page, Domain, and Primary Pixel in Asset Holding BM.",
            ),
            (
                inp.operational_bm_separated,
                "BM_NO_OPERATIONAL_SEPARATION: Share assets via Partner Access to an Operational BM for daily ads.",
                "Run daily ads from Operational BM via Partner Access.",
            ),
            (
                inp.ad_account_count >= _MIN_AD_ACCOUNTS,
                f"BM_SINGLE_AD_ACCOUNT: Only {inp.ad_account_count} Ad Account(s); keep at least {_MIN_AD_ACCOUNTS} ready.",
                "Provision a clean backup Ad Account.",
            ),
            (
                inp.backup_pixel_ready,
                "BM_NO_BACKUP_PIXEL: Secondary Backup Pixel is not configured.",
                "Create and warm a Secondary Backup Pixel.",
            ),
        )

        passed_checks = 0
        for ok, issue_msg, rem_msg in checks:
            if ok:
                passed_checks += 1
            else:
                issues.append(issue_msg)
                remediation.append(rem_msg)

        if inp.restricted_admin_ids:
            issues.append(
                f"BM_RESTRICTED_ADMIN: Personal ID(s) restricted ({', '.join(inp.restricted_admin_ids)}); "
                "remove immediately using a backup Full Control Admin."
            )
            remediation.append(
                f"Remove restricted admin(s) {inp.restricted_admin_ids} via backup admin."
            )

        redundancy_score_pct = _q2(
            (Decimal(passed_checks) / Decimal(len(checks))) * _HUNDRED
        )
        spof_risk = (
            inp.full_control_admin_count < _MIN_FULL_CONTROL_ADMINS
            or not inp.uses_holding_bm_vault
            or not inp.operational_bm_separated
            or inp.ad_account_count < _MIN_AD_ACCOUNTS
            or bool(inp.restricted_admin_ids)
        )
        if spof_risk and not redundancy_mandatory:
            warnings.append(
                "BM redundancy gaps detected below $2,000/mo threshold; fix before scaling."
            )

        return BmSecurityReport(
            spof_risk_detected=spof_risk,
            redundancy_mandatory=redundancy_mandatory,
            redundancy_score_pct=redundancy_score_pct,
            passed=len(issues) == 0,
            remediation_actions=remediation,
            warnings=warnings,
            issues=issues,
        )

    def audit_appeal_sop(self, inp: AppealSopInput) -> AppealSopReport:
        issues: list[str] = []
        warnings: list[str] = []
        cooldown_violation = False

        if inp.restriction_detected:
            if not inp.rejected_ads_deleted_before_appeal:
                issues.append(
                    "APPEAL_SOP_REJECTED_ADS_PRESENT: Delete all rejected ads from Ads Manager before appealing."
                )
            if not inp.landing_page_cleaned_before_appeal:
                issues.append(
                    "APPEAL_SOP_LANDING_PAGE_DIRTY: Clean landing page compliance before Request Review."
                )
            if not inp.is_false_positive:
                issues.append(
                    "APPEAL_SOP_TRUE_VIOLATION: Do NOT appeal a true policy violation; delete flagged ads and launch clean."
                )

        if inp.tickets_opened_last_24h > 1:
            cooldown_violation = True
            issues.append(
                f"APPEAL_TICKET_SPAM: {inp.tickets_opened_last_24h} tickets opened in 24h; "
                "wait 24-72 hours instead of opening duplicate tickets on the same day."
            )
        elif (
            inp.hours_since_last_appeal is not None
            and inp.hours_since_last_appeal < _APPEAL_MIN_COOLDOWN_HOURS
        ):
            cooldown_violation = True
            warnings.append(
                f"APPEAL_COOLDOWN_ACTIVE: Only {inp.hours_since_last_appeal}h since last appeal; "
                f"wait {_APPEAL_MIN_COOLDOWN_HOURS}-{_APPEAL_MAX_COOLDOWN_HOURS}h for review."
            )

        if inp.restriction_detected and not inp.case_id_saved:
            warnings.append(
                "APPEAL_CASE_ID_MISSING: Save the Meta Business Help Center Support Chat Case ID."
            )

        act_label = inp.ad_account_id.strip() or "[ID]"
        brand_label = inp.brand_name.strip() or "[Brand Name]"
        site_label = inp.website_url.strip() or "[Website]"
        prod_label = inp.product_summary.strip() or "[Product]"
        appeal_msg = (
            f"Hello Meta Policy Team, I believe our Ad Account {act_label} was restricted due to an "
            f"automated false positive. We are a verified business ({brand_label}, {site_label}) selling "
            f"{prod_label}. We strictly follow Meta Advertising Standards and have thoroughly audited our "
            f"active ads and landing page to ensure full compliance. Please conduct a manual human review "
            f"and reinstate our ad account. Thank you."
        )

        has_appeal_identity = bool(
            inp.ad_account_id.strip() and inp.brand_name.strip() and inp.website_url.strip()
        )
        if inp.restriction_detected and not has_appeal_identity:
            warnings.append(
                "APPEAL_IDENTITY_INCOMPLETE: Provide ad_account_id, brand_name, and website_url before submitting appeal."
            )

        appeal_ready = (
            inp.restriction_detected
            and inp.is_false_positive
            and inp.rejected_ads_deleted_before_appeal
            and inp.landing_page_cleaned_before_appeal
            and not cooldown_violation
            and has_appeal_identity
        )

        return AppealSopReport(
            appeal_ready=appeal_ready,
            cooldown_violation=cooldown_violation,
            generated_appeal_message=appeal_msg,
            passed=len(issues) == 0,
            warnings=warnings,
            issues=issues,
        )

    def audit_cfs_health(self, inp: CfsHealthInput) -> CfsHealthReport:
        issues: list[str] = []
        warnings: list[str] = []
        score = _q2(inp.cfs_score)

        if score >= _CFS_HEALTHY_MIN:
            tier: Literal["HEALTHY", "WARNING", "DELIVERY_PENALTY", "PERMANENT_BAN_RISK"] = "HEALTHY"
            penalty_active = False
            scaling_blocked = False
            recovery_days = "0 days (Healthy)"
        elif score >= _CFS_WARNING_MIN:
            tier = "WARNING"
            penalty_active = False
            scaling_blocked = False
            recovery_days = "30-60 days via proactive customer service"
            warnings.append(
                f"CFS_WARNING ({score}): Score in 2.0-2.9 warning zone; improve fulfillment before CPM penalty triggers."
            )
        elif score >= _CFS_PENALTY_MIN:
            tier = "DELIVERY_PENALTY"
            penalty_active = True
            scaling_blocked = True
            recovery_days = "30-60 days (No appeal button; service recovery only)"
            issues.append(
                f"CFS_DELIVERY_PENALTY ({score}): Score < 2.0 triggers severe CPM spikes and delivery penalty."
            )
        else:
            tier = "PERMANENT_BAN_RISK"
            penalty_active = True
            scaling_blocked = True
            recovery_days = "30-60 days urgent recovery (Permanent Page ban risk < 1.0)"
            issues.append(
                f"CFS_PERMANENT_BAN_RISK ({score}): Score < 1.0 risks permanent Page ban; halt scaling immediately."
            )

        if score < _CFS_HEALTHY_MIN:
            if not inp.accurate_delivery_promises:
                issues.append("CFS_ACTION: Stop unrealistic delivery-time promises on ads/checkout.")
            if not inp.tracking_sent_on_order:
                issues.append("CFS_ACTION: Send order tracking SMS/email immediately after purchase.")
            if not inp.whatsapp_feedback_48h:
                issues.append("CFS_ACTION: Collect WhatsApp feedback 2 days post-delivery and resolve/refund fast.")
            if not inp.support_number_on_packaging:
                issues.append("CFS_ACTION: Print direct customer support number on product packaging.")

        return CfsHealthReport(
            cfs_score=score,
            cfs_tier=tier,
            delivery_penalty_active=penalty_active,
            scaling_blocked=scaling_blocked,
            estimated_recovery_days=recovery_days,
            passed=len(issues) == 0,
            warnings=warnings,
            issues=issues,
        )

    def audit_disaster_recovery(
        self, inp: DisasterRecoveryInput
    ) -> DisasterRecoveryReport:
        issues: list[str] = []
        warnings: list[str] = []

        steps = (
            (
                inp.step1_account_quality_checked_and_flagged_deleted,
                "DR_STEP1_INCOMPLETE (Min 0-15): Check Account Quality and delete flagged ads.",
            ),
            (
                inp.step2_appeal_and_support_ticket_opened,
                "DR_STEP2_INCOMPLETE (Min 15-30): Submit SOP Request Review and open Support Chat ticket.",
            ),
            (
                inp.step3_backup_account_activated_with_new_card,
                "DR_STEP3_INCOMPLETE (Min 30-60): Assign Page & Pixel from Holding BM to Backup Ad Account with a new card.",
            ),
            (
                inp.step4_clean_winning_creatives_launched,
                "DR_STEP4_INCOMPLETE (Min 60-90): Launch 2-3 100% policy-safe winning creatives (exclude flagged ads).",
            ),
            (
                inp.step5_delivery_and_events_manager_green,
                "DR_STEP5_INCOMPLETE (Min 90-120): Verify delivery started and Events Manager green signal.",
            ),
        )

        completed_steps = 0
        for done, msg in steps:
            if done:
                completed_steps += 1
            elif inp.main_account_disabled:
                issues.append(msg)

        if inp.reused_flagged_payment_card:
            issues.append(
                "DR_FLAGGED_CARD_REUSED: Never reuse the payment card from a disabled ad account; "
                "use a fresh backup card to prevent instant chain ban."
            )

        if inp.page_banned:
            issues.append(
                "DR_PAGE_BANNED: Main Page is banned; cannot reuse existing Pixel from Backup Ad Account — "
                "switch to a clean backup Page and Secondary Pixel."
            )

        if not inp.monthly_creative_copy_drive_backup:
            warnings.append(
                "DR_DRIVE_BACKUP_MISSING: Maintain monthly creative & ad copy backups in Google Drive."
            )

        sla_met = True
        if inp.recovery_elapsed_minutes is not None:
            sla_met = inp.recovery_elapsed_minutes <= _DISASTER_RECOVERY_SLA_MINUTES
            if not sla_met:
                issues.append(
                    f"DR_SLA_BREACHED: Recovery took {inp.recovery_elapsed_minutes}m > "
                    f"{_DISASTER_RECOVERY_SLA_MINUTES}m (2-hour target)."
                )

        failover_completed = (
            (completed_steps == len(steps))
            and not inp.reused_flagged_payment_card
            and not inp.page_banned
        )
        pixel_reusable = not inp.page_banned

        return DisasterRecoveryReport(
            completed_steps_count=completed_steps,
            total_steps=len(steps),
            failover_completed=failover_completed,
            sla_120m_met=sla_met,
            pixel_reusable_on_backup=pixel_reusable,
            passed=len(issues) == 0,
            warnings=warnings,
            issues=issues,
        )

    def audit(
        self, inp: Chapter10SecurityRecoveryInput
    ) -> Chapter10SecurityRecoveryReport:
        """Alias for run_audit matching Chapters 5-9 auditor interface."""
        return self.run_audit(inp)

    def run_audit(
        self, inp: Chapter10SecurityRecoveryInput
    ) -> Chapter10SecurityRecoveryReport:
        issues: list[str] = []
        warnings: list[str] = []
        fix_plan: list[str] = []
        scaling_blocked = False

        if (
            inp.policy_firewall is None
            and inp.bm_security is None
            and inp.appeal_sop is None
            and inp.cfs_health is None
            and inp.disaster_recovery is None
        ):
            warnings.append(
                "No Chapter 10 security/policy/recovery telemetry supplied; returning clean pass."
            )
            return Chapter10SecurityRecoveryReport(
                ad_account_id=inp.ad_account_id,
                overall_passed=True,
                passed=True,
                scaling_blocked=False,
                warnings=warnings,
            )

        policy_rep: Optional[PolicyFirewallReport] = None
        if inp.policy_firewall is not None:
            policy_rep = self.audit_policy_firewall(inp.policy_firewall)
            issues.extend(policy_rep.issues)
            warnings.extend(policy_rep.warnings)
            fix_plan.extend(policy_rep.issues)
            if policy_rep.risk_level in ("HIGH", "CRITICAL") or policy_rep.circumventing_systems_risk:
                scaling_blocked = True

        bm_rep: Optional[BmSecurityReport] = None
        if inp.bm_security is not None:
            bm_rep = self.audit_bm_security(inp.bm_security)
            issues.extend(bm_rep.issues)
            warnings.extend(bm_rep.warnings)
            fix_plan.extend(bm_rep.issues)
            if bm_rep.spof_risk_detected and bm_rep.redundancy_mandatory:
                scaling_blocked = True

        appeal_rep: Optional[AppealSopReport] = None
        if inp.appeal_sop is not None:
            appeal_rep = self.audit_appeal_sop(inp.appeal_sop)
            issues.extend(appeal_rep.issues)
            warnings.extend(appeal_rep.warnings)
            fix_plan.extend(appeal_rep.issues)
            if inp.appeal_sop.restriction_detected and not appeal_rep.appeal_ready:
                scaling_blocked = True

        cfs_rep: Optional[CfsHealthReport] = None
        if inp.cfs_health is not None:
            cfs_rep = self.audit_cfs_health(inp.cfs_health)
            issues.extend(cfs_rep.issues)
            warnings.extend(cfs_rep.warnings)
            fix_plan.extend(cfs_rep.issues)
            if cfs_rep.scaling_blocked:
                scaling_blocked = True

        dr_rep: Optional[DisasterRecoveryReport] = None
        if inp.disaster_recovery is not None:
            dr_rep = self.audit_disaster_recovery(inp.disaster_recovery)
            issues.extend(dr_rep.issues)
            warnings.extend(dr_rep.warnings)
            fix_plan.extend(dr_rep.issues)
            if (
                inp.disaster_recovery.reused_flagged_payment_card
                or inp.disaster_recovery.page_banned
                or not dr_rep.sla_120m_met
                or (inp.disaster_recovery.main_account_disabled and not dr_rep.failover_completed)
            ):
                scaling_blocked = True

        overall_passed = len(issues) == 0
        return Chapter10SecurityRecoveryReport(
            ad_account_id=inp.ad_account_id,
            policy_firewall=policy_rep,
            bm_security=bm_rep,
            appeal_sop=appeal_rep,
            cfs_health=cfs_rep,
            disaster_recovery=dr_rep,
            overall_passed=overall_passed,
            passed=overall_passed,
            scaling_blocked=scaling_blocked,
            priority_fix_plan=fix_plan,
            issues=issues,
            warnings=warnings,
        )
