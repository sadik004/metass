"""Chapter 23: 2026 Modern Meta AI, Advanced Attribution & Creative Engineering.

Implements Master Meta Ads Engineering Handbook Chapter 23 (Sections 23.1 - 23.7):
- 23.1 Incremental Attribution, 1-Day Engaged-View & First vs. All Conversions
- 23.2 Advantage+ Value Rules & Value-Based Lookalike (VBL) Seed Engineering
- 23.3 Andromeda Creative Library (12-25 distinct concepts), Media Breakdown,
       Reels Safe Zones (Top >= 250px / Bottom >= 380px / Right >= 120px), & PAC vs. Post ID
- 23.4 Advantage+ Creative GenAI Guardrails & Opportunity Score (0-100) Filtering
- 23.5 Modern Formats & Destination Routing (Meta Shops, Threads Ads, Reminder Ads,
       Promo Code Ads, Instant Experiences)
- 23.6 Reservation Buying (Reach & Frequency, >= 200k audience, Frequency Cap) & Ad Sequencing
- 23.7 Meta Ad Library Funnel X-Ray & Competitive Intelligence (5-7 competitors,
       60+ day Evergreen Winners, 5-point extraction, 3+ modular sandbox concepts)

Strict engineering invariants:
- Pure Decimal arithmetic (allow_inf_nan=False, ROUND_HALF_UP), zero binary float.
- Pydantic v2 DTOs with ConfigDict(extra="ignore", frozen=True).
- O(1) lookup sets/dicts; zero quadratic scans; zero silent exception masking.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, ROUND_UP
from typing import FrozenSet, List, Literal, Optional, Tuple

from pydantic import BaseModel, ConfigDict, Field, field_validator


_ZERO = Decimal("0")
_HUNDRED = Decimal("100")
_Q2 = Decimal("0.01")

# 23.1 Attribution thresholds
_INCREMENTAL_MIN_MONTHLY_SPEND_USD = Decimal("15000.00")
_HIGH_REPEAT_CUSTOMER_SHARE_PCT = Decimal("35.00")
_MAX_LEAD_DISCREPANCY_PCT = Decimal("5.00")

# 23.2 Value Rules & VBL thresholds
_HIGH_LTV_DELTA_PCT = Decimal("30.00")
_LOW_MARGIN_DELTA_PCT = Decimal("-20.00")
_VBL_MIN_LOOKBACK_DAYS = 180
_VBL_MAX_LOOKBACK_DAYS = 365

# 23.3 Andromeda & Reels Safe Zone thresholds
_ANDROMEDA_MIN_CONCEPTS = 12
_ANDROMEDA_MAX_CONCEPTS = 25
_REELS_MIN_TOP_PX = 250
_REELS_MIN_BOTTOM_PX = 380
_REELS_MIN_RIGHT_PX = 120

# 23.5 Routing thresholds
_SLOW_MOBILE_LOAD_SECONDS = Decimal("4.00")

# 23.6 Reservation thresholds
_RESERVATION_MIN_AUDIENCE = 200_000
_RESERVATION_ALLOWED_OBJECTIVES: FrozenSet[str] = frozenset({"AWARENESS", "ENGAGEMENT"})

# 23.7 Ad Library thresholds
_AD_LIBRARY_MIN_COMPETITORS = 5
_EVERGREEN_MIN_DAYS_ACTIVE = 60
_MIN_MODULAR_SANDBOX_CONCEPTS = 3

# O(1) lookup sets
_LEAD_TRIAL_EVENTS: FrozenSet[str] = frozenset({"Lead", "StartTrial", "CompleteRegistration"})
_SPECIAL_AD_RESTRICTED_SEGMENTS: FrozenSet[str] = frozenset({"AGE", "GENDER"})
_US_REGION_ALIASES: FrozenSet[str] = frozenset({"US", "USA", "UNITED STATES"})

# Blocking code sets (O(1) membership)
_ATTRIBUTION_BLOCK_CODES: FrozenSet[str] = frozenset(
    {
        "CH23_ATTRIBUTION_LEAD_ALL_CONVERSIONS_INFLATION",
        "CH23_ATTRIBUTION_PURCHASE_FIRST_CONVERSION_UNDERCOUNT",
        "CH23_ATTRIBUTION_CRM_LEAD_DISCREPANCY_EXCEEDS_5PCT",
    }
)
_VALUE_VBL_BLOCK_CODES: FrozenSet[str] = frozenset(
    {
        "CH23_VBL_SEPARATE_ADSETS_LIQUIDITY_FRAGMENTED",
        "CH23_VALUE_RULE_INVALID_FOR_SPECIAL_AD_CATEGORY",
        "CH23_VBL_SEED_MISSING_NET_LTV_OR_CM2",
        "CH23_VBL_SEED_INCLUDES_REFUNDS",
    }
)
_CREATIVE_BLOCK_CODES: FrozenSet[str] = frozenset(
    {
        "CH23_ANDROMEDA_PAC_BREAKS_SCALING_POST_ID",
        "CH23_REELS_SAFE_ZONE_VIOLATION",
    }
)
_GENAI_BLOCK_CODES: FrozenSet[str] = frozenset(
    {
        "CH23_GENAI_IMAGE_BACKGROUND_ENABLED",
        "CH23_GENAI_TEXT_COPY_SWAP_ENABLED",
        "CH23_GENAI_AUTO_MUSIC_CLASHES_WITH_VOICEOVER",
        "CH23_OPPORTUNITY_SCORE_AUTO_APPLY_ALL_TRAP",
        "CH23_OPPORTUNITY_SCORE_SPEND_SANDBOX_REC_APPLIED",
    }
)
_ROUTING_BLOCK_CODES: FrozenSet[str] = frozenset(
    {
        "CH23_ROUTING_PROMO_CODE_CHECKOUT_UNVERIFIED",
    }
)
_RESERVATION_BLOCK_CODES: FrozenSet[str] = frozenset(
    {
        "CH23_RESERVATION_INVALID_OBJECTIVE",
        "CH23_RESERVATION_AUDIENCE_BELOW_200K",
        "CH23_RESERVATION_FREQUENCY_CAP_MISSING",
        "CH23_RESERVATION_FREQUENCY_CAP_BREACHED",
        "CH23_RESERVATION_SEQUENCE_NEEDS_MIN_2_ADS",
        "CH23_RESERVATION_SEQUENCING_REQUIRES_RESERVATION_BUYING",
    }
)
_AD_LIBRARY_BLOCK_CODES: FrozenSet[str] = frozenset(
    {
        "CH23_AD_LIBRARY_VERBATIM_COPY_VIOLATION",
    }
)


def _validate_finite_decimal(value: object) -> Decimal:
    if isinstance(value, bool):
        raise ValueError("Boolean is not a valid Decimal")
    try:
        dec = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError(f"Invalid Decimal value: {value!r}") from exc
    if not dec.is_finite():
        raise ValueError("Decimal value must be finite (NaN/Infinity prohibited)")
    return dec


def _q2(value: Decimal) -> Decimal:
    return value.quantize(_Q2, rounding=ROUND_HALF_UP)


def _has_block_code(findings: List[str], block_codes: FrozenSet[str]) -> bool:
    for item in findings:
        code = item.split(":", 1)[0].strip()
        if code in block_codes:
            return True
    return False


# =============================================================================
# Section 23.1: Incremental Attribution, Engage-Through & First vs All
# =============================================================================


class IncrementalAttributionInput(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True, str_strip_whitespace=True)

    campaign_objective: Literal["SALES", "LEADS", "APP", "AWARENESS", "ENGAGEMENT"] = "SALES"
    monthly_account_spend_usd: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    incremental_attribution_eligible: bool = False
    incremental_attribution_enabled: bool = False
    incremental_ab_test_running: bool = False
    repeat_customer_share_pct: Decimal = Field(default=_ZERO, ge=_ZERO, le=_HUNDRED, allow_inf_nan=False)
    engage_through_1d_enabled: bool = False
    conversion_event_type: Literal["Purchase", "Lead", "StartTrial", "CompleteRegistration", "Other"] = "Purchase"
    conversion_count_setting: Literal["FIRST_CONVERSION", "ALL_CONVERSIONS"] = "ALL_CONVERSIONS"
    crm_unique_leads: Optional[int] = Field(default=None, ge=0)
    ads_manager_reported_leads: Optional[int] = Field(default=None, ge=0)
    standard_amer: Optional[Decimal] = Field(default=None, ge=_ZERO, allow_inf_nan=False)
    incremental_amer: Optional[Decimal] = Field(default=None, ge=_ZERO, allow_inf_nan=False)

    @field_validator(
        "monthly_account_spend_usd",
        "repeat_customer_share_pct",
        "standard_amer",
        "incremental_amer",
        mode="before",
    )
    @classmethod
    def _v_finite(cls, v: object) -> Optional[Decimal]:
        if v is None:
            return None
        return _validate_finite_decimal(v)


class IncrementalAttributionAuditDTO(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True, str_strip_whitespace=True)

    passed: bool
    incremental_recommended: bool
    conversion_count_valid: bool
    lead_discrepancy_pct: Optional[Decimal]
    findings: Tuple[str, ...] = ()


# =============================================================================
# Section 23.2: Value Rules & Value-Based Lookalike (VBL)
# =============================================================================


class SegmentPerformanceInput(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True, str_strip_whitespace=True)

    segment_name: str = Field(..., min_length=1)
    segment_type: Literal["LOCATION", "AGE", "GENDER", "DEVICE", "OS"] = "LOCATION"
    segment_cm2_roas_delta_pct: Decimal = Field(default=_ZERO, allow_inf_nan=False)
    value_rule_applied: bool = False
    value_rule_multiplier_pct: Decimal = Field(default=_ZERO, allow_inf_nan=False)

    @field_validator("segment_cm2_roas_delta_pct", "value_rule_multiplier_pct", mode="before")
    @classmethod
    def _v_finite(cls, v: object) -> Decimal:
        return _validate_finite_decimal(v)


class ValueRulesAndVblInput(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True, str_strip_whitespace=True)

    is_special_ad_category: bool = False
    separate_adsets_created_for_segments: bool = False
    segments: Tuple[SegmentPerformanceInput, ...] = ()
    vbl_enabled: bool = False
    vbl_seed_lookback_days: int = Field(default=180, ge=1)
    vbl_seed_uses_net_ltv_or_cm2: bool = True
    vbl_seed_excludes_refunds: bool = True
    vbl_percentages_configured: Tuple[str, ...] = ("1%", "1%-3%")


class ValueRulesAndVblAuditDTO(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True, str_strip_whitespace=True)

    passed: bool
    liquidity_preserved: bool
    vbl_seed_compliant: bool
    findings: Tuple[str, ...] = ()


# =============================================================================
# Section 23.3: Andromeda Creative Library, Media Breakdown & Reels Safe Zones
# =============================================================================


class ReelsAssetSpecInput(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True, str_strip_whitespace=True)

    asset_id: str = Field(..., min_length=1)
    aspect_ratio: Literal["9:16", "4:5", "1:1", "16:9"] = "9:16"
    top_margin_px: int = Field(default=250, ge=0)
    bottom_margin_px: int = Field(default=380, ge=0)
    right_margin_px: int = Field(default=120, ge=0)


class AndromedaCreativeLibraryInput(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True, str_strip_whitespace=True)

    distinct_psychological_concepts: int = Field(default=0, ge=0)
    has_short_copy: bool = False
    has_medium_bullet_copy: bool = False
    has_long_story_copy: bool = False
    uses_flexible_or_dynamic_ad: bool = False
    media_asset_breakdown_checked: bool = False
    is_scaling_winning_ad: bool = False
    pac_enabled_on_scaling_ad: bool = False
    reels_assets: Tuple[ReelsAssetSpecInput, ...] = ()


class AndromedaCreativeLibraryAuditDTO(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True, str_strip_whitespace=True)

    passed: bool
    concept_count: int
    reels_safe_zones_valid: bool
    post_id_preserved: bool
    findings: Tuple[str, ...] = ()


# =============================================================================
# Section 23.4: Advantage+ Creative GenAI Guardrails & Opportunity Score
# =============================================================================


class GenAiAndOpportunityScoreInput(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True, str_strip_whitespace=True)

    image_background_generation_enabled: bool = False
    text_improvements_ai_copy_swap_enabled: bool = False
    auto_music_enabled: bool = False
    has_custom_voiceover_or_audio: bool = True
    relevant_comments_or_visual_touchups_enabled: bool = True
    opportunity_score: int = Field(default=80, ge=0, le=100)
    auto_apply_all_recommendations_enabled: bool = False
    unfiltered_spend_or_sandbox_recs_applied: bool = False
    preview_all_variations_verified: bool = True


class GenAiAndOpportunityScoreAuditDTO(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True, str_strip_whitespace=True)

    passed: bool
    genai_guardrails_intact: bool
    safe_enhancements_enabled: bool
    opportunity_score: int
    findings: Tuple[str, ...] = ()


# =============================================================================
# Section 23.5: Modern Formats & Destination Routing
# =============================================================================


class DestinationRoutingInput(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True, str_strip_whitespace=True)

    market_region: str = Field(default="GLOBAL", min_length=1)
    uses_website_and_shop_destination: bool = False
    threads_placement_enabled: bool = False
    has_4x5_and_1x1_assets: bool = True
    is_product_drop_or_launch: bool = False
    reminder_ad_configured: bool = False
    has_active_promo_code: bool = False
    promo_code_attached_to_ad: bool = False
    promo_code_checkout_verified: bool = True
    mobile_page_load_seconds: Decimal = Field(default=Decimal("2.00"), ge=_ZERO, allow_inf_nan=False)
    instant_experience_enabled: bool = False

    @field_validator("mobile_page_load_seconds", mode="before")
    @classmethod
    def _v_finite(cls, v: object) -> Decimal:
        return _validate_finite_decimal(v)


class DestinationRoutingAuditDTO(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True, str_strip_whitespace=True)

    passed: bool
    market_region: str
    findings: Tuple[str, ...] = ()


# =============================================================================
# Section 23.6: Reservation Buying & Ad Sequencing
# =============================================================================


class ReservationAndSequencingInput(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True, str_strip_whitespace=True)

    is_brand_launch_or_major_event: bool = False
    buying_type: Literal["AUCTION", "RESERVATION"] = "AUCTION"
    campaign_objective: Literal["AWARENESS", "ENGAGEMENT", "SALES", "LEADS"] = "SALES"
    target_audience_size: int = Field(default=0, ge=0)
    frequency_cap_impressions: Optional[int] = Field(default=None, ge=1)
    frequency_cap_days: Optional[int] = Field(default=None, ge=1)
    actual_frequency: Optional[Decimal] = Field(default=None, ge=_ZERO, allow_inf_nan=False)
    ad_sequencing_enabled: bool = False
    sequence_steps_count: int = Field(default=0, ge=0)
    locked_cpm_verified: bool = False

    @field_validator("actual_frequency", mode="before")
    @classmethod
    def _v_finite(cls, v: object) -> Optional[Decimal]:
        if v is None:
            return None
        return _validate_finite_decimal(v)


class ReservationAndSequencingAuditDTO(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True, str_strip_whitespace=True)

    passed: bool
    buying_type: str
    findings: Tuple[str, ...] = ()


# =============================================================================
# Section 23.7: Meta Ad Library Funnel X-Ray & Competitive Intelligence
# =============================================================================


class CompetitorEvergreenAdInput(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True, str_strip_whitespace=True)

    competitor_name: str = Field(..., min_length=1)
    ad_id: str = Field(..., min_length=1)
    days_active: int = Field(default=0, ge=0)
    hook_3s_noted: bool = False
    format_noted: bool = False
    offer_structure_noted: bool = False
    landing_page_url_noted: bool = False
    eu_uk_target: bool = False
    eu_dsa_reach_noted: bool = False


class AdLibraryIntelInput(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True, str_strip_whitespace=True)

    competitors_analyzed_count: int = Field(default=0, ge=0)
    evergreen_winners: Tuple[CompetitorEvergreenAdInput, ...] = ()
    verbatim_copy_detected: bool = False
    modular_concepts_created_for_sandbox: int = Field(default=0, ge=0)


class AdLibraryIntelAuditDTO(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True, str_strip_whitespace=True)

    passed: bool
    evergreen_winner_count: int
    findings: Tuple[str, ...] = ()


# =============================================================================
# Unified Chapter 23 Input & Report
# =============================================================================


class Chapter23ModernAiAttributionCreativeInput(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True, str_strip_whitespace=True)

    ad_account_id: str = Field(..., min_length=1)
    incremental_attribution: Optional[IncrementalAttributionInput] = None
    value_rules_and_vbl: Optional[ValueRulesAndVblInput] = None
    andromeda_creative_library: Optional[AndromedaCreativeLibraryInput] = None
    genai_and_opportunity_score: Optional[GenAiAndOpportunityScoreInput] = None
    destination_routing: Optional[DestinationRoutingInput] = None
    reservation_and_sequencing: Optional[ReservationAndSequencingInput] = None
    ad_library_intel: Optional[AdLibraryIntelInput] = None


class Chapter23ModernAiAttributionCreativeReport(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True, str_strip_whitespace=True)

    ad_account_id: str
    overall_passed: bool
    scaling_blocked: bool
    incremental_attribution_audit: Optional[IncrementalAttributionAuditDTO] = None
    value_rules_and_vbl_audit: Optional[ValueRulesAndVblAuditDTO] = None
    andromeda_creative_library_audit: Optional[AndromedaCreativeLibraryAuditDTO] = None
    genai_and_opportunity_score_audit: Optional[GenAiAndOpportunityScoreAuditDTO] = None
    destination_routing_audit: Optional[DestinationRoutingAuditDTO] = None
    reservation_and_sequencing_audit: Optional[ReservationAndSequencingAuditDTO] = None
    ad_library_intel_audit: Optional[AdLibraryIntelAuditDTO] = None
    priority_fix_plan: Tuple[str, ...] = ()
    warnings: Tuple[str, ...] = ()


# =============================================================================
# Auditor Implementation
# =============================================================================


class Chapter23ModernAiAttributionCreativeAuditor:
    """Deterministic Chapter 23 auditor for 2026 Meta AI, Attribution & Creative Engineering."""

    def audit_incremental_attribution(
        self, inp: IncrementalAttributionInput
    ) -> IncrementalAttributionAuditDTO:
        findings: List[str] = []
        conversion_count_valid = True
        incremental_recommended = (
            inp.campaign_objective == "SALES"
            and inp.monthly_account_spend_usd >= _INCREMENTAL_MIN_MONTHLY_SPEND_USD
            and inp.incremental_attribution_eligible
        )

        if (
            incremental_recommended
            and not inp.incremental_attribution_enabled
            and not inp.incremental_ab_test_running
        ):
            findings.append(
                "CH23_ATTRIBUTION_INCREMENTAL_NOT_ENABLED_OR_TESTED: Account spends "
                f"${_q2(inp.monthly_account_spend_usd)}/mo and is eligible for Incremental Attribution; "
                "run an A/B test vs. standard 7dC/1dV to measure causal lift."
            )
            if inp.repeat_customer_share_pct >= _HIGH_REPEAT_CUSTOMER_SHARE_PCT:
                findings.append(
                    "CH23_ATTRIBUTION_HIGH_REPEAT_CANNIBALIZATION_RISK: Repeat customer share "
                    f"({_q2(inp.repeat_customer_share_pct)}%) >= 35%; standard optimization risks "
                    "over-crediting existing buyers."
                )

        if inp.conversion_event_type in _LEAD_TRIAL_EVENTS:
            if inp.conversion_count_setting != "FIRST_CONVERSION":
                conversion_count_valid = False
                findings.append(
                    f"CH23_ATTRIBUTION_LEAD_ALL_CONVERSIONS_INFLATION: {inp.conversion_event_type} "
                    "must use FIRST_CONVERSION count setting to prevent duplicate form/trial inflation."
                )
        elif inp.conversion_event_type == "Purchase":
            if inp.conversion_count_setting != "ALL_CONVERSIONS":
                conversion_count_valid = False
                findings.append(
                    "CH23_ATTRIBUTION_PURCHASE_FIRST_CONVERSION_UNDERCOUNT: Ecommerce Purchase "
                    "must use ALL_CONVERSIONS so repeat order value is not dropped."
                )

        if (
            inp.campaign_objective == "SALES"
            and inp.monthly_account_spend_usd >= _INCREMENTAL_MIN_MONTHLY_SPEND_USD
            and not inp.engage_through_1d_enabled
        ):
            findings.append(
                "CH23_ATTRIBUTION_ENGAGE_THROUGH_1D_DISABLED: High-spend Sales campaigns should "
                "enable 1-Day Engaged-View (Engage-Through) attribution to capture video-assisted conversions."
            )

        lead_discrepancy_pct: Optional[Decimal] = None
        if inp.crm_unique_leads is not None and inp.ads_manager_reported_leads is not None:
            if inp.crm_unique_leads > 0:
                diff = Decimal(abs(inp.ads_manager_reported_leads - inp.crm_unique_leads))
                raw_discrepancy = (diff * _HUNDRED) / Decimal(inp.crm_unique_leads)
                lead_discrepancy_pct = (
                    raw_discrepancy.quantize(_Q2, rounding=ROUND_UP)
                    if raw_discrepancy > _MAX_LEAD_DISCREPANCY_PCT
                    else _q2(raw_discrepancy)
                )
                if raw_discrepancy > _MAX_LEAD_DISCREPANCY_PCT:
                    findings.append(
                        f"CH23_ATTRIBUTION_CRM_LEAD_DISCREPANCY_EXCEEDS_5PCT: Ads Manager vs CRM "
                        f"unique leads discrepancy is {lead_discrepancy_pct}% (> 5.00%)."
                    )
            elif inp.ads_manager_reported_leads > 0:
                lead_discrepancy_pct = _q2(_HUNDRED)
                findings.append(
                    "CH23_ATTRIBUTION_CRM_LEAD_DISCREPANCY_EXCEEDS_5PCT: Ads Manager reports "
                    f"{inp.ads_manager_reported_leads} leads while CRM unique leads is 0."
                )

        if (
            inp.standard_amer is not None
            and inp.incremental_amer is not None
            and inp.incremental_amer < inp.standard_amer
        ):
            findings.append(
                f"CH23_ATTRIBUTION_INCREMENTAL_TEST_UNDERPERFORMING: Incremental aMER "
                f"({_q2(inp.incremental_amer)}) < Standard aMER ({_q2(inp.standard_amer)})."
            )

        return IncrementalAttributionAuditDTO(
            passed=len(findings) == 0,
            incremental_recommended=incremental_recommended,
            conversion_count_valid=conversion_count_valid,
            lead_discrepancy_pct=lead_discrepancy_pct,
            findings=tuple(findings),
        )

    def audit_value_rules_and_vbl(
        self, inp: ValueRulesAndVblInput
    ) -> ValueRulesAndVblAuditDTO:
        findings: List[str] = []
        liquidity_preserved = True
        vbl_seed_compliant = True

        if inp.separate_adsets_created_for_segments:
            liquidity_preserved = False
            findings.append(
                "CH23_VBL_SEPARATE_ADSETS_LIQUIDITY_FRAGMENTED: Do not split segments into "
                "separate ad sets; use Advantage+ Value Rules inside Broad/ASC campaigns."
            )

        for seg in inp.segments:
            restricted_by_sac = (
                inp.is_special_ad_category and seg.segment_type in _SPECIAL_AD_RESTRICTED_SEGMENTS
            )
            if restricted_by_sac and seg.value_rule_applied:
                findings.append(
                    f"CH23_VALUE_RULE_INVALID_FOR_SPECIAL_AD_CATEGORY: Segment '{seg.segment_name}' "
                    f"({seg.segment_type}) cannot use Value Rules under Special Ad Categories."
                )
                continue
            if not restricted_by_sac:
                if seg.segment_cm2_roas_delta_pct >= _HIGH_LTV_DELTA_PCT and (
                    not seg.value_rule_applied or seg.value_rule_multiplier_pct <= _ZERO
                ):
                    findings.append(
                        f"CH23_VALUE_RULE_HIGH_LTV_SEGMENT_MISSING_BOOST: Segment '{seg.segment_name}' "
                        f"has +{_q2(seg.segment_cm2_roas_delta_pct)}% CM2/ROAS delta without a positive Value Rule boost."
                    )
                elif seg.segment_cm2_roas_delta_pct <= _LOW_MARGIN_DELTA_PCT and (
                    not seg.value_rule_applied or seg.value_rule_multiplier_pct >= _ZERO
                ):
                    findings.append(
                        f"CH23_VALUE_RULE_LOW_MARGIN_SEGMENT_NOT_THROTTLED: Segment '{seg.segment_name}' "
                        f"has {_q2(seg.segment_cm2_roas_delta_pct)}% CM2/ROAS delta without a negative Value Rule throttle."
                    )

        if inp.vbl_enabled:
            if not (_VBL_MIN_LOOKBACK_DAYS <= inp.vbl_seed_lookback_days <= _VBL_MAX_LOOKBACK_DAYS):
                vbl_seed_compliant = False
                findings.append(
                    f"CH23_VBL_SEED_LOOKBACK_OUT_OF_RANGE: VBL seed lookback ({inp.vbl_seed_lookback_days}d) "
                    "should be 180-365 days."
                )
            if not inp.vbl_seed_uses_net_ltv_or_cm2:
                vbl_seed_compliant = False
                findings.append(
                    "CH23_VBL_SEED_MISSING_NET_LTV_OR_CM2: VBL customer list seed must include "
                    "Net LTV or CM2 profit value column."
                )
            if not inp.vbl_seed_excludes_refunds:
                vbl_seed_compliant = False
                findings.append(
                    "CH23_VBL_SEED_INCLUDES_REFUNDS: VBL seed list must exclude refunded orders "
                    "before computing customer value."
                )
            if not inp.vbl_percentages_configured:
                vbl_seed_compliant = False
                findings.append(
                    "CH23_VBL_PERCENTAGES_MISSING: Configure 1% and 1%-3% Value-Based Lookalike "
                    "tiers from the Net LTV/CM2 seed list."
                )

        return ValueRulesAndVblAuditDTO(
            passed=len(findings) == 0,
            liquidity_preserved=liquidity_preserved,
            vbl_seed_compliant=vbl_seed_compliant,
            findings=tuple(findings),
        )

    def audit_andromeda_creative_library(
        self, inp: AndromedaCreativeLibraryInput
    ) -> AndromedaCreativeLibraryAuditDTO:
        findings: List[str] = []
        reels_safe_zones_valid = True
        post_id_preserved = True

        if inp.distinct_psychological_concepts < _ANDROMEDA_MIN_CONCEPTS:
            findings.append(
                f"CH23_ANDROMEDA_CREATIVE_DIVERSITY_LOW: {inp.distinct_psychological_concepts} "
                f"distinct concepts (< {_ANDROMEDA_MIN_CONCEPTS} minimum for Andromeda retrieval)."
            )
        elif inp.distinct_psychological_concepts > _ANDROMEDA_MAX_CONCEPTS:
            findings.append(
                f"CH23_ANDROMEDA_CREATIVE_BLOAT_EXCEEDS_25: {inp.distinct_psychological_concepts} "
                f"distinct concepts (> {_ANDROMEDA_MAX_CONCEPTS} cap fragments Andromeda learning)."
            )

        if not (inp.has_short_copy and inp.has_medium_bullet_copy and inp.has_long_story_copy):
            findings.append(
                "CH23_ANDROMEDA_COPY_LENGTH_MIX_INCOMPLETE: Andromeda library requires a mix of "
                "short (2-line), medium (bullet), and long-form story copy."
            )

        if inp.uses_flexible_or_dynamic_ad and not inp.media_asset_breakdown_checked:
            findings.append(
                "CH23_ANDROMEDA_MEDIA_BREAKDOWN_UNCHECKED: Flexible/Dynamic ads must be audited "
                "via Breakdown > Dynamic Creative Element > Media to isolate winning assets."
            )

        if inp.is_scaling_winning_ad and inp.pac_enabled_on_scaling_ad:
            post_id_preserved = False
            findings.append(
                "CH23_ANDROMEDA_PAC_BREAKS_SCALING_POST_ID: Disable Placement Asset Customization "
                "(PAC) on scaling winning ads; supply clean 4:5 + 9:16 assets to preserve Post ID."
            )

        for asset in inp.reels_assets:
            if asset.aspect_ratio == "9:16" and (
                asset.top_margin_px < _REELS_MIN_TOP_PX
                or asset.bottom_margin_px < _REELS_MIN_BOTTOM_PX
                or asset.right_margin_px < _REELS_MIN_RIGHT_PX
            ):
                reels_safe_zones_valid = False
                findings.append(
                    f"CH23_REELS_SAFE_ZONE_VIOLATION: 9:16 asset '{asset.asset_id}' violates "
                    f"Reels safe zones (top={asset.top_margin_px}px>=250, "
                    f"bottom={asset.bottom_margin_px}px>=380, right={asset.right_margin_px}px>=120)."
                )

        return AndromedaCreativeLibraryAuditDTO(
            passed=len(findings) == 0,
            concept_count=inp.distinct_psychological_concepts,
            reels_safe_zones_valid=reels_safe_zones_valid,
            post_id_preserved=post_id_preserved,
            findings=tuple(findings),
        )

    def audit_genai_and_opportunity_score(
        self, inp: GenAiAndOpportunityScoreInput
    ) -> GenAiAndOpportunityScoreAuditDTO:
        findings: List[str] = []
        genai_guardrails_intact = True

        if inp.image_background_generation_enabled:
            genai_guardrails_intact = False
            findings.append(
                "CH23_GENAI_IMAGE_BACKGROUND_ENABLED: Advantage+ Image/Background Generation "
                "must be OFF to prevent product and brand distortion."
            )

        if inp.text_improvements_ai_copy_swap_enabled:
            genai_guardrails_intact = False
            findings.append(
                "CH23_GENAI_TEXT_COPY_SWAP_ENABLED: Advantage+ Text Improvements / AI Copy Swap "
                "must be OFF to protect tested hooks and policy-safe copy."
            )

        if inp.auto_music_enabled and inp.has_custom_voiceover_or_audio:
            genai_guardrails_intact = False
            findings.append(
                "CH23_GENAI_AUTO_MUSIC_CLASHES_WITH_VOICEOVER: Disable Auto Music when custom "
                "voiceover or brand audio is present."
            )

        if inp.auto_apply_all_recommendations_enabled:
            findings.append(
                "CH23_OPPORTUNITY_SCORE_AUTO_APPLY_ALL_TRAP: Never enable Auto-Apply All "
                "Opportunity Score recommendations; filter technical hygiene fixes manually."
            )

        if inp.unfiltered_spend_or_sandbox_recs_applied:
            findings.append(
                "CH23_OPPORTUNITY_SCORE_SPEND_SANDBOX_REC_APPLIED: Dismiss Opportunity Score "
                "recommendations that force +50% budget spikes or Advantage+ Audience on sandboxes."
            )

        if not inp.preview_all_variations_verified:
            findings.append(
                "CH23_GENAI_PREVIEW_VARIATIONS_UNVERIFIED: Scroll all Ad Preview variations before "
                "publishing to confirm no AI-distorted media goes live."
            )

        return GenAiAndOpportunityScoreAuditDTO(
            passed=len(findings) == 0,
            genai_guardrails_intact=genai_guardrails_intact,
            safe_enhancements_enabled=inp.relevant_comments_or_visual_touchups_enabled,
            opportunity_score=inp.opportunity_score,
            findings=tuple(findings),
        )

    def audit_destination_routing(
        self, inp: DestinationRoutingInput
    ) -> DestinationRoutingAuditDTO:
        findings: List[str] = []
        raw_region = inp.market_region.strip().upper()
        region = "US" if raw_region in _US_REGION_ALIASES else raw_region

        if region == "US" and not inp.uses_website_and_shop_destination:
            findings.append(
                "CH23_ROUTING_US_SHOPS_INAPP_CHECKOUT_DISABLED: US e-commerce Sales campaigns "
                "should enable 'Website and shop' destination for zero-ITP-loss in-app checkout."
            )

        if inp.threads_placement_enabled and not inp.has_4x5_and_1x1_assets:
            findings.append(
                "CH23_ROUTING_THREADS_MISSING_4X5_OR_1X1_ASSETS: Threads Feed placement requires "
                "4:5 and 1:1 creative assets to avoid text/image cropping."
            )

        if inp.is_product_drop_or_launch and not inp.reminder_ad_configured:
            findings.append(
                "CH23_ROUTING_LAUNCH_REMINDER_AD_MISSING: Product drops/launches should configure "
                "Reminder Ads for automated push notifications at launch time."
            )

        if inp.has_active_promo_code:
            if not inp.promo_code_attached_to_ad:
                findings.append(
                    "CH23_ROUTING_PROMO_CODE_NOT_ATTACHED: Attach active discount promo code at "
                    "Ad Level > Destination > Promo codes for auto-apply at checkout."
                )
            if not inp.promo_code_checkout_verified:
                findings.append(
                    "CH23_ROUTING_PROMO_CODE_CHECKOUT_UNVERIFIED: Promo code checkout auto-apply "
                    "has not been verified."
                )

        if inp.mobile_page_load_seconds >= _SLOW_MOBILE_LOAD_SECONDS and not inp.instant_experience_enabled:
            findings.append(
                f"CH23_ROUTING_SLOW_MOBILE_MISSING_INSTANT_EXPERIENCE: Mobile load time is "
                f"{_q2(inp.mobile_page_load_seconds)}s (>= 4.00s); enable Instant Experience (Canvas)."
            )

        return DestinationRoutingAuditDTO(
            passed=len(findings) == 0,
            market_region=region,
            findings=tuple(findings),
        )

    def audit_reservation_and_sequencing(
        self, inp: ReservationAndSequencingInput
    ) -> ReservationAndSequencingAuditDTO:
        findings: List[str] = []

        if inp.buying_type == "RESERVATION":
            if inp.campaign_objective not in _RESERVATION_ALLOWED_OBJECTIVES:
                findings.append(
                    f"CH23_RESERVATION_INVALID_OBJECTIVE: Reservation Buying supports only "
                    f"AWARENESS or ENGAGEMENT, got {inp.campaign_objective}."
                )
            if inp.target_audience_size < _RESERVATION_MIN_AUDIENCE:
                findings.append(
                    f"CH23_RESERVATION_AUDIENCE_BELOW_200K: Target audience size "
                    f"({inp.target_audience_size:,}) is below 200,000 minimum for Reservation."
                )
            if inp.frequency_cap_impressions is None or inp.frequency_cap_days is None:
                findings.append(
                    "CH23_RESERVATION_FREQUENCY_CAP_MISSING: Reservation campaigns require an "
                    "explicit Frequency Cap (e.g., 2 impressions every 7 days)."
                )
            elif (
                inp.actual_frequency is not None
                and inp.actual_frequency > Decimal(inp.frequency_cap_impressions)
            ):
                findings.append(
                    f"CH23_RESERVATION_FREQUENCY_CAP_BREACHED: Actual frequency "
                    f"({_q2(inp.actual_frequency)}) exceeds cap ({inp.frequency_cap_impressions})."
                )
            if not inp.locked_cpm_verified:
                findings.append(
                    "CH23_RESERVATION_LOCKED_CPM_UNVERIFIED: Verify Predicted Reach and Locked CPM "
                    "in the Reservation planner before launch."
                )
            if inp.ad_sequencing_enabled and inp.sequence_steps_count < 2:
                findings.append(
                    "CH23_RESERVATION_SEQUENCE_NEEDS_MIN_2_ADS: Ad Sequencing requires at least "
                    "2 ordered creative steps."
                )
        else:
            if inp.ad_sequencing_enabled:
                findings.append(
                    "CH23_RESERVATION_SEQUENCING_REQUIRES_RESERVATION_BUYING: Ad Sequencing "
                    "requires buying_type='RESERVATION', not 'AUCTION'."
                )
            elif (
                inp.is_brand_launch_or_major_event
                and inp.target_audience_size >= _RESERVATION_MIN_AUDIENCE
                and inp.campaign_objective in _RESERVATION_ALLOWED_OBJECTIVES
            ):
                findings.append(
                    "CH23_RESERVATION_RECOMMENDED_FOR_BRAND_LAUNCH: Brand launch/event with >= 200k "
                    "audience should evaluate Reservation Buying + Ad Sequencing for controlled storytelling."
                )

        return ReservationAndSequencingAuditDTO(
            passed=len(findings) == 0,
            buying_type=inp.buying_type,
            findings=tuple(findings),
        )

    def audit_ad_library_intel(
        self, inp: AdLibraryIntelInput
    ) -> AdLibraryIntelAuditDTO:
        findings: List[str] = []

        if inp.competitors_analyzed_count < _AD_LIBRARY_MIN_COMPETITORS:
            findings.append(
                f"CH23_AD_LIBRARY_COMPETITORS_BELOW_5: Analyzed {inp.competitors_analyzed_count} "
                f"competitors (< {_AD_LIBRARY_MIN_COMPETITORS} minimum)."
            )

        if inp.verbatim_copy_detected:
            findings.append(
                "CH23_AD_LIBRARY_VERBATIM_COPY_VIOLATION: Never copy competitor winning ads "
                "verbatim; reverse-engineer psychological patterns into original modular concepts."
            )

        evergreen_count = 0
        for ad in inp.evergreen_winners:
            if ad.days_active >= _EVERGREEN_MIN_DAYS_ACTIVE:
                evergreen_count += 1
                xray_complete = (
                    ad.hook_3s_noted
                    and ad.format_noted
                    and ad.offer_structure_noted
                    and ad.landing_page_url_noted
                    and (not ad.eu_uk_target or ad.eu_dsa_reach_noted)
                )
                if not xray_complete:
                    findings.append(
                        f"CH23_AD_LIBRARY_EVERGREEN_5POINT_XRAY_INCOMPLETE: Evergreen winner "
                        f"'{ad.competitor_name}:{ad.ad_id}' ({ad.days_active}d active) is missing "
                        "required 5-point X-ray fields (3s hook, format, offer, LP URL, or EU DSA reach)."
                    )

        if evergreen_count == 0:
            findings.append(
                "CH23_AD_LIBRARY_NO_EVERGREEN_WINNERS_ANALYZED: Zero 60+ day Evergreen winners "
                "analyzed; complete 5-point X-ray on at least 1 active 60+ day winner."
            )

        if inp.modular_concepts_created_for_sandbox < _MIN_MODULAR_SANDBOX_CONCEPTS:
            findings.append(
                f"CH23_AD_LIBRARY_MODULAR_SANDBOX_CONCEPTS_BELOW_3: Created "
                f"{inp.modular_concepts_created_for_sandbox} modular sandbox concepts (< 3 minimum)."
            )

        return AdLibraryIntelAuditDTO(
            passed=len(findings) == 0,
            evergreen_winner_count=evergreen_count,
            findings=tuple(findings),
        )

    def audit(
        self, inp: Chapter23ModernAiAttributionCreativeInput
    ) -> Chapter23ModernAiAttributionCreativeReport:
        return self.run_audit(inp)

    def run_audit(
        self, inp: Chapter23ModernAiAttributionCreativeInput
    ) -> Chapter23ModernAiAttributionCreativeReport:
        warnings: List[str] = []
        priority_fix_plan: List[str] = []
        scaling_blocked = False

        attr_res: Optional[IncrementalAttributionAuditDTO] = None
        vbl_res: Optional[ValueRulesAndVblAuditDTO] = None
        andromeda_res: Optional[AndromedaCreativeLibraryAuditDTO] = None
        genai_res: Optional[GenAiAndOpportunityScoreAuditDTO] = None
        routing_res: Optional[DestinationRoutingAuditDTO] = None
        reservation_res: Optional[ReservationAndSequencingAuditDTO] = None
        ad_lib_res: Optional[AdLibraryIntelAuditDTO] = None

        if inp.incremental_attribution is not None:
            attr_res = self.audit_incremental_attribution(inp.incremental_attribution)
            priority_fix_plan.extend(attr_res.findings)
            if _has_block_code(list(attr_res.findings), _ATTRIBUTION_BLOCK_CODES):
                scaling_blocked = True

        if inp.value_rules_and_vbl is not None:
            vbl_res = self.audit_value_rules_and_vbl(inp.value_rules_and_vbl)
            priority_fix_plan.extend(vbl_res.findings)
            if _has_block_code(list(vbl_res.findings), _VALUE_VBL_BLOCK_CODES):
                scaling_blocked = True

        if inp.andromeda_creative_library is not None:
            andromeda_res = self.audit_andromeda_creative_library(inp.andromeda_creative_library)
            priority_fix_plan.extend(andromeda_res.findings)
            if _has_block_code(list(andromeda_res.findings), _CREATIVE_BLOCK_CODES):
                scaling_blocked = True

        if inp.genai_and_opportunity_score is not None:
            genai_res = self.audit_genai_and_opportunity_score(inp.genai_and_opportunity_score)
            priority_fix_plan.extend(genai_res.findings)
            if _has_block_code(list(genai_res.findings), _GENAI_BLOCK_CODES):
                scaling_blocked = True

        if inp.destination_routing is not None:
            routing_res = self.audit_destination_routing(inp.destination_routing)
            priority_fix_plan.extend(routing_res.findings)
            if _has_block_code(list(routing_res.findings), _ROUTING_BLOCK_CODES):
                scaling_blocked = True

        if inp.reservation_and_sequencing is not None:
            reservation_res = self.audit_reservation_and_sequencing(inp.reservation_and_sequencing)
            priority_fix_plan.extend(reservation_res.findings)
            if _has_block_code(list(reservation_res.findings), _RESERVATION_BLOCK_CODES):
                scaling_blocked = True

        if inp.ad_library_intel is not None:
            ad_lib_res = self.audit_ad_library_intel(inp.ad_library_intel)
            priority_fix_plan.extend(ad_lib_res.findings)
            if _has_block_code(list(ad_lib_res.findings), _AD_LIBRARY_BLOCK_CODES):
                scaling_blocked = True

        sub_results = [
            r
            for r in (
                attr_res,
                vbl_res,
                andromeda_res,
                genai_res,
                routing_res,
                reservation_res,
                ad_lib_res,
            )
            if r is not None
        ]
        if not sub_results:
            warnings.append(
                "Chapter 23 Modern Meta AI, Attribution & Creative audit skipped: no telemetry sections provided."
            )
            overall_passed = True
        else:
            overall_passed = all(r.passed for r in sub_results)

        return Chapter23ModernAiAttributionCreativeReport(
            ad_account_id=inp.ad_account_id,
            overall_passed=overall_passed,
            scaling_blocked=scaling_blocked,
            incremental_attribution_audit=attr_res,
            value_rules_and_vbl_audit=vbl_res,
            andromeda_creative_library_audit=andromeda_res,
            genai_and_opportunity_score_audit=genai_res,
            destination_routing_audit=routing_res,
            reservation_and_sequencing_audit=reservation_res,
            ad_library_intel_audit=ad_lib_res,
            priority_fix_plan=tuple(priority_fix_plan),
            warnings=tuple(warnings),
        )
