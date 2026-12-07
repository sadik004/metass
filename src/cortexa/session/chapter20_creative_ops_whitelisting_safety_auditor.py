"""Chapter 20: Creative Ops, Creator Whitelisting, Exclusion Hygiene & Brand Safety.

Implements Master Meta Ads Engineering Handbook Chapter 20 (Sections 20.1 - 20.6):
- 20.1 Modular Creative Production Matrix (3 Hook x 2 Body x 2 CTA = 12 combinations,
       ConceptA_H1_B1_C1 naming, sandbox H1/H2/H3 isolation before B2/C2,
       Hook Rate >= 30%, highest CTA ROAS tracking)
- 20.2 Partnership Ads (Creator Whitelisting via Ad Code Sharing or Account-Level
       Partnership Permission, Paid partnership label verification, Brand Page vs
       Creator Profile CTR/CPM/CPA comparison with 20%-40% CPA reduction benchmark)
- 20.3 Post ID Stacking (Social Proof preservation via Use Existing Post / Post ID
       / Object Story ID across scaling/duplication, Flexible Ad & multi-placement
       customization conflict detection)
- 20.4 Comment Moderation & Toxicity Defense (Page Moderation keyword blocklist
       covering English & Bangla scam/spam/link terms while guarding against
       over-blocking generic words like 'price'/'dam', Strong/Medium profanity
       filter, link blocking, Hide vs Delete policy, daily Business Suite Inbox audit)
- 20.5 Audience Exclusion Hygiene & ASC Budget Cap (Audience Segments mapping for
       180-day Purchasers + Customer List + Engaged Audience, ASC Existing Customer
       Budget Cap 0%-5% one-time / 10%-20% repeatable, manual cold exclusions,
       80%-95% New Audience spend share, monthly Customer List refresh <= 30d)
- 20.6 Placement Brand Safety & Bot Click Blocklist (Inventory Filter Moderate/Limited,
       Content & Publisher Reports review, account-level Publisher Blocklist applied,
       Traffic/Leads Audience Network exclusion, bot/accidental click inflation guard)

Strict engineering invariants:
- Pure Decimal arithmetic (allow_inf_nan=False, ROUND_HALF_UP), zero binary float.
- Pydantic v2 DTOs with ConfigDict(extra="ignore", frozen=True).
- O(1) lookup sets/dicts; zero quadratic scans; zero silent exception masking.
"""
from __future__ import annotations

import re
import unicodedata
from decimal import Decimal, ROUND_HALF_UP
from typing import List, Literal, Optional, Tuple

from pydantic import BaseModel, ConfigDict, Field


_ZERO = Decimal("0")
_Q2 = Decimal("0.01")
_HUNDRED = Decimal("100")

# 20.1 Modular Creative Matrix thresholds
_MIN_HOOKS_COUNT = 3
_MIN_BODIES_COUNT = 2
_MIN_CTAS_COUNT = 2
_MIN_HOOK_RATE_PCT = Decimal("30.00")

# 20.2 Partnership Ads thresholds
_MIN_PARTNERSHIP_CPA_REDUCTION_PCT = Decimal("20.00")

# 20.4 Comment Moderation O(1) keyword sets
_REQUIRED_MODERATION_KEYWORDS = frozenset(
    unicodedata.normalize("NFC", kw)
    for kw in (
        "scam",
        "fraud",
        "fake",
        "spam",
        "cheat",
        "overprice",
        "garbage",
        "http",
        "https",
        "www",
        ".com",
        "dm me",
        "inbox me",
        "বাটপার",
        "প্রতারক",
        "নকল",
        "ফালতু",
        "চিটার",
        "ভুয়া",
        "দাম বেশি",
        "batpar",
        "vuya",
        "nokol",
    )
)
_DEFAULT_MODERATION_KEYWORDS: Tuple[str, ...] = tuple(sorted(_REQUIRED_MODERATION_KEYWORDS))
_FORBIDDEN_GENERIC_KEYWORDS = frozenset({"price", "dam", "দাম"})
_POST_ID_PATTERN = re.compile(r"^\d+(_\d+)?$")

# 20.5 Audience Exclusion Hygiene & ASC Budget Cap thresholds
_MAX_ONETIME_EXISTING_CAP_PCT = Decimal("5.00")
_MIN_REPEATABLE_EXISTING_CAP_PCT = Decimal("10.00")
_MAX_REPEATABLE_EXISTING_CAP_PCT = Decimal("20.00")
_MIN_ASC_NEW_AUDIENCE_SHARE_PCT = Decimal("80.00")
_MAX_CUSTOMER_LIST_STALE_DAYS = 30

# 20.6 Placement Brand Safety & Bot Click thresholds
_BOT_CLICK_BOUNCE_RATE_PCT = Decimal("85.00")
_BOT_CLICK_SPEND_SHARE_PCT = Decimal("10.00")
_BOT_CLICK_LOW_CPC_USD = Decimal("0.05")

# Blocking code sets (O(1) membership)
_POST_ID_BLOCK_CODES = frozenset(
    {
        "CH20_POST_ID_STACKING_MISSING",
        "CH20_POST_ID_FLEXIBLE_OR_MULTIPLACEMENT_CONFLICT",
    }
)
_MODERATION_BLOCK_CODES = frozenset(
    {
        "CH20_COMMENT_LINK_BLOCKING_DISABLED",
        "CH20_UNMODERATED_TOXIC_COMMENTS",
    }
)
_EXCLUSION_BLOCK_CODES = frozenset(
    {
        "CH20_AUDIENCE_SEGMENTS_NOT_MAPPED",
        "CH20_ASC_EXISTING_CAP_TOO_HIGH_ONETIME",
        "CH20_ASC_EXISTING_CAP_TOO_HIGH_REPEATABLE",
        "CH20_MANUAL_COLD_EXCLUSIONS_MISSING",
        "CH20_NEW_AUDIENCE_SHARE_BELOW_80PCT",
    }
)
_BRAND_SAFETY_BLOCK_CODES = frozenset(
    {
        "CH20_INVENTORY_FILTER_EXPANDED",
        "CH20_PUBLISHER_BLOCKLIST_MISSING",
        "CH20_AUDIENCE_NETWORK_BOT_CLICK_BLEED",
    }
)


def _q2(val: Decimal) -> Decimal:
    return val.quantize(_Q2, rounding=ROUND_HALF_UP)


# ---------------------------------------------------------------------------
# Input DTOs
# ---------------------------------------------------------------------------


class ModularCreativeMatrixInput(BaseModel):
    """20.1 Modular Creative Production Matrix (3 Hook x 2 Body x 2 CTA)."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    hooks_count: int = Field(default=3, ge=0)
    bodies_count: int = Field(default=2, ge=0)
    ctas_count: int = Field(default=2, ge=0)
    exported_combinations_count: int = Field(default=12, ge=0)
    naming_convention_compliant: bool = True
    sandbox_hook_isolated_first: bool = True
    best_hook_rate_pct: Decimal = Field(
        default=Decimal("34.50"), ge=0, le=_HUNDRED, allow_inf_nan=False
    )
    best_cta_roas: Optional[Decimal] = Field(
        default=Decimal("3.20"), ge=0, allow_inf_nan=False
    )


class PartnershipAdsInput(BaseModel):
    """20.2 Partnership Ads (Creator Whitelisting) Telemetry."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    partnership_ads_enabled: bool = True
    authorization_method: Literal["ad_code", "account_permission", "none"] = "ad_code"
    ad_code_or_permission_verified: bool = True
    paid_partnership_label_visible: bool = True
    brand_page_cpa: Decimal = Field(
        default=Decimal("25.00"), gt=0, allow_inf_nan=False
    )
    creator_profile_cpa: Decimal = Field(
        default=Decimal("17.50"), gt=0, allow_inf_nan=False
    )
    brand_page_ctr_pct: Decimal = Field(
        default=Decimal("1.20"), ge=0, le=_HUNDRED, allow_inf_nan=False
    )
    creator_profile_ctr_pct: Decimal = Field(
        default=Decimal("1.95"), ge=0, le=_HUNDRED, allow_inf_nan=False
    )


class PostIdStackingInput(BaseModel):
    """20.3 Post ID Stacking (Social Proof Preservation) Telemetry."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    use_existing_post_enabled: bool = True
    post_id: Optional[str] = Field(default="123456789012345_987654321098765")
    flexible_ad_enabled: bool = False
    multi_placement_customization_enabled: bool = False
    preserved_likes_count: int = Field(default=1200, ge=0)
    preserved_comments_count: int = Field(default=85, ge=0)
    engagement_accumulating_across_campaigns: bool = True


class CommentModerationInput(BaseModel):
    """20.4 Comment Moderation & Toxicity Defense Telemetry."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    configured_blocklist_keywords: Tuple[str, ...] = Field(
        default=_DEFAULT_MODERATION_KEYWORDS
    )
    profanity_filter_level: Literal["off", "medium", "strong"] = "strong"
    block_links_enabled: bool = True
    troll_action_policy: Literal["hide", "delete", "none"] = "hide"
    polite_reply_for_genuine_complaints: bool = True
    daily_inbox_audit_active: bool = True
    unmoderated_toxic_comments_count: int = Field(default=0, ge=0)


class AudienceExclusionHygieneInput(BaseModel):
    """20.5 Audience Exclusion Hygiene & ASC Budget Cap Telemetry."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    audience_segments_mapped: bool = True
    product_repurchase_type: Literal["one_time", "repeatable"] = "one_time"
    asc_existing_customer_budget_cap_pct: Decimal = Field(
        default=Decimal("5.00"), ge=0, le=_HUNDRED, allow_inf_nan=False
    )
    manual_cold_excludes_180d_purchasers: bool = True
    manual_cold_excludes_customer_list: bool = True
    asc_new_audience_spend_share_pct: Decimal = Field(
        default=Decimal("88.00"), ge=0, le=_HUNDRED, allow_inf_nan=False
    )
    days_since_customer_list_refresh: int = Field(default=14, ge=0)


class PlacementBrandSafetyInput(BaseModel):
    """20.6 Placement Brand Safety & Bot Click Blocklist Telemetry."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    inventory_filter: Literal["limited", "moderate", "expanded"] = "moderate"
    publisher_report_reviewed: bool = True
    publisher_blocklist_applied: bool = True
    blocked_domains_or_apps_count: int = Field(default=150, ge=0)
    traffic_leads_audience_network_excluded: bool = True
    audience_network_cpc_usd: Decimal = Field(
        default=Decimal("0.45"), ge=0, allow_inf_nan=False
    )
    audience_network_bounce_rate_pct: Decimal = Field(
        default=Decimal("45.00"), ge=0, le=_HUNDRED, allow_inf_nan=False
    )
    audience_network_spend_share_pct: Decimal = Field(
        default=Decimal("3.00"), ge=0, le=_HUNDRED, allow_inf_nan=False
    )
    audience_network_purchases: int = Field(default=5, ge=0)


class Chapter20CreativeOpsWhitelistingSafetyInput(BaseModel):
    """Unified Chapter 20 input bundle."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_account_id: str = Field(..., min_length=1)
    modular_creative_matrix: Optional[ModularCreativeMatrixInput] = None
    partnership_ads: Optional[PartnershipAdsInput] = None
    post_id_stacking: Optional[PostIdStackingInput] = None
    comment_moderation: Optional[CommentModerationInput] = None
    audience_exclusion_hygiene: Optional[AudienceExclusionHygieneInput] = None
    placement_brand_safety: Optional[PlacementBrandSafetyInput] = None


# ---------------------------------------------------------------------------
# Output Report DTOs
# ---------------------------------------------------------------------------


class ModularCreativeMatrixReport(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    expected_combinations: int
    exported_combinations_count: int
    best_hook_rate_pct: Decimal
    best_cta_roas: Optional[Decimal]
    matrix_compliant: bool
    findings: Tuple[str, ...]
    passed: bool


class PartnershipAdsReport(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    partnership_ads_enabled: bool
    authorization_method: str
    cpa_reduction_pct: Decimal
    ctr_lift_pct: Decimal
    whitelisting_compliant: bool
    findings: Tuple[str, ...]
    passed: bool


class PostIdStackingReport(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    use_existing_post_enabled: bool
    post_id_present: bool
    total_preserved_engagement: int
    stacking_compatible: bool
    findings: Tuple[str, ...]
    passed: bool


class CommentModerationReport(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    missing_required_keywords: Tuple[str, ...]
    overblocked_generic_keywords: Tuple[str, ...]
    profanity_filter_level: str
    troll_action_policy: str
    moderation_hygiene_compliant: bool
    findings: Tuple[str, ...]
    passed: bool


class AudienceExclusionHygieneReport(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    product_repurchase_type: str
    asc_existing_customer_budget_cap_pct: Decimal
    asc_new_audience_spend_share_pct: Decimal
    exclusion_hygiene_compliant: bool
    findings: Tuple[str, ...]
    passed: bool


class PlacementBrandSafetyReport(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    inventory_filter: str
    publisher_blocklist_applied: bool
    blocked_domains_or_apps_count: int
    bot_click_bleed_detected: bool
    findings: Tuple[str, ...]
    passed: bool


class Chapter20CreativeOpsWhitelistingSafetyReport(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_account_id: str
    modular_creative_matrix_report: Optional[ModularCreativeMatrixReport] = None
    partnership_ads_report: Optional[PartnershipAdsReport] = None
    post_id_stacking_report: Optional[PostIdStackingReport] = None
    comment_moderation_report: Optional[CommentModerationReport] = None
    audience_exclusion_hygiene_report: Optional[AudienceExclusionHygieneReport] = None
    placement_brand_safety_report: Optional[PlacementBrandSafetyReport] = None
    scaling_blocked: bool
    priority_fix_plan: Tuple[str, ...]
    warnings: Tuple[str, ...]
    overall_passed: bool


# ---------------------------------------------------------------------------
# Auditor Engine
# ---------------------------------------------------------------------------


class Chapter20CreativeOpsWhitelistingSafetyAuditor:
    """Deterministic auditor for Chapter 20 Creative Ops, Whitelisting & Brand Safety."""

    def audit_modular_creative_matrix(
        self, inp: ModularCreativeMatrixInput
    ) -> ModularCreativeMatrixReport:
        """20.1 Audit 3x2x2 Modular Creative Matrix, naming, and sandbox hook isolation."""
        findings: List[str] = []
        expected = inp.hooks_count * inp.bodies_count * inp.ctas_count

        if (
            inp.hooks_count < _MIN_HOOKS_COUNT
            or inp.bodies_count < _MIN_BODIES_COUNT
            or inp.ctas_count < _MIN_CTAS_COUNT
        ):
            findings.append(
                f"CH20_MODULAR_MATRIX_INCOMPLETE: Matrix {inp.hooks_count}x{inp.bodies_count}x"
                f"{inp.ctas_count} is below minimum 3 Hooks x 2 Bodies x 2 CTAs (12 combos)."
            )

        if inp.exported_combinations_count < expected:
            findings.append(
                f"CH20_MODULAR_COMBINATIONS_UNDER_EXPORTED: Exported "
                f"{inp.exported_combinations_count} combinations < expected {expected}."
            )

        if not inp.naming_convention_compliant:
            findings.append(
                "CH20_MODULAR_NAMING_NON_COMPLIANT: Export variants using "
                "ConceptA_H1_B1_C1 naming so Ads Manager filters (contains H2) work."
            )

        if not inp.sandbox_hook_isolated_first:
            findings.append(
                "CH20_SANDBOX_HOOK_NOT_ISOLATED: Test H1/H2/H3 with fixed B1+C1 first; "
                "iterate B2 and C2 only on the winning hook."
            )

        hook_rate = _q2(inp.best_hook_rate_pct)
        if hook_rate < _MIN_HOOK_RATE_PCT:
            findings.append(
                f"CH20_HOOK_RATE_BELOW_30PCT: Best hook rate {hook_rate}% < 30.00% target."
            )

        matrix_ok = len(findings) == 0
        return ModularCreativeMatrixReport(
            expected_combinations=expected,
            exported_combinations_count=inp.exported_combinations_count,
            best_hook_rate_pct=hook_rate,
            best_cta_roas=_q2(inp.best_cta_roas) if inp.best_cta_roas is not None else None,
            matrix_compliant=matrix_ok,
            findings=tuple(findings),
            passed=matrix_ok,
        )

    def audit_partnership_ads(self, inp: PartnershipAdsInput) -> PartnershipAdsReport:
        """20.2 Audit Creator Whitelisting / Partnership Ads setup and CPA reduction."""
        findings: List[str] = []
        if not inp.partnership_ads_enabled:
            cpa_reduction_pct = _q2(_ZERO)
            ctr_lift_pct = _q2(_ZERO)
            findings.append(
                "CH20_PARTNERSHIP_ADS_DISABLED: Enable Partnership Ads (Ad Code or "
                "Account-Level Permission) on UGC creator creatives to lower CPA 20%-40%."
            )
        else:
            cpa_reduction_pct = _q2(
                ((inp.brand_page_cpa - inp.creator_profile_cpa) / inp.brand_page_cpa)
                * _HUNDRED
            )
            ctr_lift_pct = (
                _q2(
                    ((inp.creator_profile_ctr_pct - inp.brand_page_ctr_pct) / inp.brand_page_ctr_pct)
                    * _HUNDRED
                )
                if inp.brand_page_ctr_pct > _ZERO
                else _q2(_ZERO)
            )
            if inp.authorization_method == "none" or not inp.ad_code_or_permission_verified:
                findings.append(
                    "CH20_PARTNERSHIP_AUTH_MISSING: Verify Partnership Ad Code (Method A) "
                    "or Account-Level Partnership Permission (Method B)."
                )
            if not inp.paid_partnership_label_visible:
                findings.append(
                    "CH20_PAID_PARTNERSHIP_LABEL_MISSING: Ad Preview must display creator "
                    "avatar+name and 'Paid partnership with [Brand]' label."
                )
            if cpa_reduction_pct < _MIN_PARTNERSHIP_CPA_REDUCTION_PCT:
                findings.append(
                    f"CH20_PARTNERSHIP_CPA_LIFT_BELOW_20PCT: Creator CPA reduction "
                    f"{cpa_reduction_pct}% is below the 20.00% benchmark vs brand page."
                )

        whitelisting_ok = len(findings) == 0
        return PartnershipAdsReport(
            partnership_ads_enabled=inp.partnership_ads_enabled,
            authorization_method=inp.authorization_method,
            cpa_reduction_pct=cpa_reduction_pct,
            ctr_lift_pct=ctr_lift_pct,
            whitelisting_compliant=whitelisting_ok,
            findings=tuple(findings),
            passed=whitelisting_ok,
        )

    def audit_post_id_stacking(self, inp: PostIdStackingInput) -> PostIdStackingReport:
        """20.3 Audit Post ID / Use Existing Post social proof preservation."""
        findings: List[str] = []
        stripped_id = inp.post_id.strip() if inp.post_id else ""
        post_id_present = bool(stripped_id and _POST_ID_PATTERN.match(stripped_id))
        total_engagement = inp.preserved_likes_count + inp.preserved_comments_count

        if not inp.use_existing_post_enabled or not post_id_present:
            findings.append(
                "CH20_POST_ID_STACKING_MISSING: Use 'Use existing post' with Object Story / "
                "Post ID when scaling or duplicating winners so social proof is not reset to 0."
            )

        if inp.flexible_ad_enabled or inp.multi_placement_customization_enabled:
            findings.append(
                "CH20_POST_ID_FLEXIBLE_OR_MULTIPLACEMENT_CONFLICT: Flexible Ad or "
                "multi-placement customization can break Post ID stacking; test scalable "
                "concepts as standard single ads."
            )

        if not inp.engagement_accumulating_across_campaigns:
            findings.append(
                "CH20_SOCIAL_PROOF_NOT_ACCUMULATING: Verify engagement across campaigns "
                "accumulates on the same Facebook Post with Comments."
            )

        stacking_ok = len(findings) == 0
        return PostIdStackingReport(
            use_existing_post_enabled=inp.use_existing_post_enabled,
            post_id_present=post_id_present,
            total_preserved_engagement=total_engagement,
            stacking_compatible=not (
                inp.flexible_ad_enabled or inp.multi_placement_customization_enabled
            ),
            findings=tuple(findings),
            passed=stacking_ok,
        )

    def audit_comment_moderation(
        self, inp: CommentModerationInput
    ) -> CommentModerationReport:
        """20.4 Audit Page Moderation blocklist, profanity filter, and Hide vs Delete."""
        findings: List[str] = []
        configured_set = frozenset(
            unicodedata.normalize("NFC", kw.strip().lower())
            for kw in inp.configured_blocklist_keywords
            if kw.strip()
        )
        missing_keywords = tuple(sorted(_REQUIRED_MODERATION_KEYWORDS - configured_set))
        overblocked = tuple(sorted(_FORBIDDEN_GENERIC_KEYWORDS & configured_set))

        if overblocked:
            findings.append(
                f"CH20_OVERBLOCKED_GENERIC_KEYWORD: Remove generic terms {list(overblocked)} "
                "(e.g. 'price'/'dam') from Page Moderation blocklist to avoid hiding buyer inquiries."
            )

        if missing_keywords:
            findings.append(
                f"CH20_MODERATION_KEYWORDS_INCOMPLETE: Missing {len(missing_keywords)} "
                f"required scam/link blocklist keywords: {list(missing_keywords[:5])}."
            )

        if inp.profanity_filter_level == "off":
            findings.append(
                "CH20_PROFANITY_FILTER_OFF: Set Page Profanity Filter to 'strong' or 'medium'."
            )

        if not inp.block_links_enabled:
            findings.append(
                "CH20_COMMENT_LINK_BLOCKING_DISABLED: Enable link blocking in comments "
                "to stop competitor/phishing URLs."
            )

        if inp.troll_action_policy != "hide":
            findings.append(
                "CH20_TROLL_POLICY_NOT_HIDE: Use 'Hide' (not 'Delete') on troll/spam "
                "comments so commenter & friends still see it without escalating conflict."
            )

        if not inp.polite_reply_for_genuine_complaints:
            findings.append(
                "CH20_GENUINE_COMPLAINT_REPLY_MISSING: Reply politely to genuine buyer "
                "complaints rather than hiding valid support requests."
            )

        if not inp.daily_inbox_audit_active:
            findings.append(
                "CH20_DAILY_INBOX_AUDIT_INACTIVE: Run 2-minute daily Business Suite Inbox "
                "comment audit."
            )

        if inp.unmoderated_toxic_comments_count > 0:
            findings.append(
                f"CH20_UNMODERATED_TOXIC_COMMENTS: {inp.unmoderated_toxic_comments_count} "
                "unmoderated toxic/spam comment(s) detected; Quality Ranking & CVR at risk."
            )

        hygiene_ok = len(findings) == 0
        return CommentModerationReport(
            missing_required_keywords=missing_keywords,
            overblocked_generic_keywords=overblocked,
            profanity_filter_level=inp.profanity_filter_level,
            troll_action_policy=inp.troll_action_policy,
            moderation_hygiene_compliant=hygiene_ok,
            findings=tuple(findings),
            passed=hygiene_ok,
        )

    def audit_audience_exclusion_hygiene(
        self, inp: AudienceExclusionHygieneInput
    ) -> AudienceExclusionHygieneReport:
        """20.5 Audit Audience Segments, ASC Existing Customer Budget Cap & NTB share."""
        findings: List[str] = []
        cap_pct = _q2(inp.asc_existing_customer_budget_cap_pct)
        new_share_pct = _q2(inp.asc_new_audience_spend_share_pct)

        if not inp.audience_segments_mapped:
            findings.append(
                "CH20_AUDIENCE_SEGMENTS_NOT_MAPPED: Map Existing Customers (Purchase - 180 Days "
                "+ All Time Customer List) and Engaged Audience in Advertising Settings."
            )

        if inp.product_repurchase_type == "one_time":
            if cap_pct > _MAX_ONETIME_EXISTING_CAP_PCT:
                findings.append(
                    f"CH20_ASC_EXISTING_CAP_TOO_HIGH_ONETIME: ASC existing customer cap "
                    f"{cap_pct}% > 5.00% max for one-time products."
                )
        else:
            if cap_pct > _MAX_REPEATABLE_EXISTING_CAP_PCT:
                findings.append(
                    f"CH20_ASC_EXISTING_CAP_TOO_HIGH_REPEATABLE: ASC existing customer cap "
                    f"{cap_pct}% > 20.00% max for repeatable products."
                )
            elif cap_pct < _MIN_REPEATABLE_EXISTING_CAP_PCT:
                findings.append(
                    f"CH20_ASC_EXISTING_CAP_BELOW_10PCT_REPEATABLE: ASC existing customer cap "
                    f"{cap_pct}% < 10.00% recommended floor for repeatable products."
                )

        if (
            not inp.manual_cold_excludes_180d_purchasers
            or not inp.manual_cold_excludes_customer_list
        ):
            findings.append(
                "CH20_MANUAL_COLD_EXCLUSIONS_MISSING: Exclude both Purchase - 180 Days "
                "and Customer List from manual cold Ad Sets."
            )

        if new_share_pct < _MIN_ASC_NEW_AUDIENCE_SHARE_PCT:
            findings.append(
                f"CH20_NEW_AUDIENCE_SHARE_BELOW_80PCT: ASC New Audience spend share "
                f"{new_share_pct}% < 80.00% (80%-95% New-to-Brand target)."
            )

        if inp.days_since_customer_list_refresh > _MAX_CUSTOMER_LIST_STALE_DAYS:
            findings.append(
                f"CH20_CUSTOMER_LIST_STALE_OVER_30D: Customer List last refreshed "
                f"{inp.days_since_customer_list_refresh}d ago (> 30d monthly cadence)."
            )

        hygiene_ok = len(findings) == 0
        return AudienceExclusionHygieneReport(
            product_repurchase_type=inp.product_repurchase_type,
            asc_existing_customer_budget_cap_pct=cap_pct,
            asc_new_audience_spend_share_pct=new_share_pct,
            exclusion_hygiene_compliant=hygiene_ok,
            findings=tuple(findings),
            passed=hygiene_ok,
        )

    def audit_placement_brand_safety(
        self, inp: PlacementBrandSafetyInput
    ) -> PlacementBrandSafetyReport:
        """20.6 Audit Inventory Filter, Publisher Blocklist & Audience Network bot clicks."""
        findings: List[str] = []

        if inp.inventory_filter == "expanded":
            findings.append(
                "CH20_INVENTORY_FILTER_EXPANDED: Inventory Filter is 'expanded'; set to "
                "'moderate' or 'limited' in Brand Safety and Suitability."
            )

        if not inp.publisher_report_reviewed:
            findings.append(
                "CH20_PUBLISHER_REPORT_NOT_REVIEWED: Review Content and Publisher Reports "
                "for low-quality apps and click-farm domains."
            )

        if not inp.publisher_blocklist_applied or inp.blocked_domains_or_apps_count == 0:
            findings.append(
                "CH20_PUBLISHER_BLOCKLIST_MISSING: Upload .txt/.csv Publisher Blocklist "
                "and apply it to the Ad Account."
            )

        if not inp.traffic_leads_audience_network_excluded:
            findings.append(
                "CH20_TRAFFIC_LEADS_AUDIENCE_NETWORK_ENABLED: Uncheck Audience Network in "
                "Manual Placements for Traffic/Leads campaigns."
            )

        bot_bleed = inp.audience_network_spend_share_pct > _ZERO and (
            (
                inp.audience_network_bounce_rate_pct >= _BOT_CLICK_BOUNCE_RATE_PCT
                and inp.audience_network_purchases == 0
            )
            or (
                inp.audience_network_spend_share_pct > _BOT_CLICK_SPEND_SHARE_PCT
                and inp.audience_network_purchases == 0
            )
            or (
                inp.audience_network_cpc_usd <= _BOT_CLICK_LOW_CPC_USD
                and inp.audience_network_purchases == 0
            )
        )
        if bot_bleed:
            findings.append(
                f"CH20_AUDIENCE_NETWORK_BOT_CLICK_BLEED: Audience Network shows bot/accidental "
                f"click bleed (CPC=${_q2(inp.audience_network_cpc_usd)}, "
                f"bounce={_q2(inp.audience_network_bounce_rate_pct)}%, "
                f"spend_share={_q2(inp.audience_network_spend_share_pct)}%, purchases=0)."
            )

        return PlacementBrandSafetyReport(
            inventory_filter=inp.inventory_filter,
            publisher_blocklist_applied=inp.publisher_blocklist_applied,
            blocked_domains_or_apps_count=inp.blocked_domains_or_apps_count,
            bot_click_bleed_detected=bot_bleed,
            findings=tuple(findings),
            passed=len(findings) == 0,
        )

    def audit(
        self, inp: Chapter20CreativeOpsWhitelistingSafetyInput
    ) -> Chapter20CreativeOpsWhitelistingSafetyReport:
        return self.run_audit(inp)

    def run_audit(
        self, inp: Chapter20CreativeOpsWhitelistingSafetyInput
    ) -> Chapter20CreativeOpsWhitelistingSafetyReport:
        """Execute all provided Chapter 20 sub-audits and aggregate blocking guardrails."""
        fix_plan: List[str] = []
        warnings: List[str] = []
        scaling_blocked = False

        matrix_report = None
        if inp.modular_creative_matrix is not None:
            matrix_report = self.audit_modular_creative_matrix(inp.modular_creative_matrix)
            fix_plan.extend(matrix_report.findings)

        partnership_report = None
        if inp.partnership_ads is not None:
            partnership_report = self.audit_partnership_ads(inp.partnership_ads)
            fix_plan.extend(partnership_report.findings)

        post_id_report = None
        if inp.post_id_stacking is not None:
            post_id_report = self.audit_post_id_stacking(inp.post_id_stacking)
            fix_plan.extend(post_id_report.findings)
            if any(f.split(":", 1)[0] in _POST_ID_BLOCK_CODES for f in post_id_report.findings):
                scaling_blocked = True

        moderation_report = None
        if inp.comment_moderation is not None:
            moderation_report = self.audit_comment_moderation(inp.comment_moderation)
            fix_plan.extend(moderation_report.findings)
            if any(f.split(":", 1)[0] in _MODERATION_BLOCK_CODES for f in moderation_report.findings):
                scaling_blocked = True

        exclusion_report = None
        if inp.audience_exclusion_hygiene is not None:
            exclusion_report = self.audit_audience_exclusion_hygiene(
                inp.audience_exclusion_hygiene
            )
            fix_plan.extend(exclusion_report.findings)
            if any(f.split(":", 1)[0] in _EXCLUSION_BLOCK_CODES for f in exclusion_report.findings):
                scaling_blocked = True

        safety_report = None
        if inp.placement_brand_safety is not None:
            safety_report = self.audit_placement_brand_safety(inp.placement_brand_safety)
            fix_plan.extend(safety_report.findings)
            if any(f.split(":", 1)[0] in _BRAND_SAFETY_BLOCK_CODES for f in safety_report.findings):
                scaling_blocked = True

        if all(
            r is None
            for r in (
                matrix_report,
                partnership_report,
                post_id_report,
                moderation_report,
                exclusion_report,
                safety_report,
            )
        ):
            warnings.append(
                "No Chapter 20 Creative Ops, Whitelisting, Exclusion Hygiene & Brand Safety telemetry provided; audit skipped."
            )

        return Chapter20CreativeOpsWhitelistingSafetyReport(
            ad_account_id=inp.ad_account_id,
            modular_creative_matrix_report=matrix_report,
            partnership_ads_report=partnership_report,
            post_id_stacking_report=post_id_report,
            comment_moderation_report=moderation_report,
            audience_exclusion_hygiene_report=exclusion_report,
            placement_brand_safety_report=safety_report,
            scaling_blocked=scaling_blocked,
            priority_fix_plan=tuple(fix_plan),
            warnings=tuple(warnings),
            overall_passed=len(fix_plan) == 0,
        )
