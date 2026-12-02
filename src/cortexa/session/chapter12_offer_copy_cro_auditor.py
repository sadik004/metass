"""Chapter 12: Offer Psychology, Copywriting & Conversion Rate Optimization (CRO).

Implements Master Meta Ads Engineering Handbook Chapter 12 (Sections 12.1 - 12.5):
- 12.1 Grand Slam Offer Structure (Value Stacking, Risk Reversal, Named Core Outcome, >=2 High-Margin Bonuses, Real Urgency, ATC >= 4%, CVR >= 1.2%)
- 12.2 3-Second Video Hook Psychology (Hook Rate >= 25% floor / 30%-40% target, 5 proven formulas, Visual-Audio-Text sync, >=3 hook variants)
- 12.3 Ad Primary Text & Headline Framework (Above-the-Fold 125-char hook, PAS / Storytelling, Benefit-First, 4-7 word headline, Outbound CTR >= 1.0% floor / 1.5%+ target)
- 12.4 Objection Pre-emption (Comment/Inbox mining >= 100, top-4 objection assets, Dedicated Objection-Buster Ad, Checkout-to-Purchase >= 25% floor / 35%-45% target)
- 12.5 Landing Page High-Conversion Audit Checklist (6 mandatory blocks, 5-second Ad-to-Page message match, Microsoft Clarity heatmap, CVR >= 1.0%)

Strict engineering invariants:
- Pure Decimal arithmetic (allow_inf_nan=False, ROUND_HALF_UP), zero binary float.
- Pydantic v2 DTOs with ConfigDict(extra="ignore", frozen=True).
- O(1) lookup sets/dicts; zero quadratic scans; zero silent exception masking.
"""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


_ZERO = Decimal("0")
_HUNDRED = Decimal("100")
_Q2 = Decimal("0.01")

# 12.1 Grand Slam Offer thresholds
_ATC_MIN_PCT = Decimal("4.00")
_OFFER_CVR_REDESIGN_TRIGGER_PCT = Decimal("1.20")
_HEAVY_DISCOUNT_WARNING_PCT = Decimal("15.00")
_MIN_HIGH_MARGIN_BONUSES = 2

# 12.2 3-Second Video Hook thresholds
_HOOK_RATE_FLOOR_PCT = Decimal("25.00")
_HOOK_RATE_TARGET_PCT = Decimal("30.00")
_MIN_HOOK_VARIANTS = 3
PROVEN_HOOK_FORMULAS = frozenset(
    {
        "DIRECT_PAIN_CALLOUT",
        "VISUAL_SHOCK_DEMO",
        "SECRET_OR_MISTAKE_EXPOSURE",
        "SPLIT_SCREEN_US_VS_THEM",
        "SPECIFIC_NUMBER_PROOF",
    }
)

# 12.3 Ad Primary Text & Headline thresholds
_OUTBOUND_CTR_FLOOR_PCT = Decimal("1.00")
_OUTBOUND_CTR_TARGET_PCT = Decimal("1.50")
_ABOVE_FOLD_CHAR_LIMIT = 125
_HEADLINE_MIN_WORDS = 4
_HEADLINE_MAX_WORDS = 7

# 12.4 Objection Pre-emption thresholds
_CHECKOUT_TO_PURCHASE_FLOOR_PCT = Decimal("25.00")
_CHECKOUT_TO_PURCHASE_TARGET_PCT = Decimal("35.00")
_MIN_MINED_COMMENTS = 100

# 12.5 Landing Page CRO thresholds
_LP_CRITICAL_CVR_PCT = Decimal("1.00")
_MIN_REAL_PHOTO_REVIEWS = 4


def _q2(val: Decimal) -> Decimal:
    return val.quantize(_Q2, rounding=ROUND_HALF_UP)


# ---------------------------------------------------------------------------
# 12.1 Grand Slam Offer Structure
# ---------------------------------------------------------------------------


class GrandSlamOfferInput(BaseModel):
    """Input telemetry for 12.1 Grand Slam Offer audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    base_price: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    bonus_perceived_value: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    bonus_cogs: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    discount_pct: Decimal = Field(default=_ZERO, ge=_ZERO, le=_HUNDRED, allow_inf_nan=False)
    named_core_outcome: bool = True
    high_margin_bonus_count: int = Field(default=2, ge=0)
    has_unconditional_risk_reversal: bool = True
    has_real_urgency: bool = True
    free_delivery_included: bool = True
    ctr_pct: Optional[Decimal] = Field(default=None, ge=_ZERO, le=_HUNDRED, allow_inf_nan=False)
    add_to_cart_rate_pct: Optional[Decimal] = Field(
        default=None, ge=_ZERO, le=_HUNDRED, allow_inf_nan=False
    )
    cvr_pct: Optional[Decimal] = Field(default=None, ge=_ZERO, le=_HUNDRED, allow_inf_nan=False)
    flat_discount_contribution_margin: Optional[Decimal] = Field(
        default=None, allow_inf_nan=False
    )
    grand_slam_contribution_margin: Optional[Decimal] = Field(
        default=None, allow_inf_nan=False
    )


class GrandSlamOfferReport(BaseModel):
    """Report for 12.1 Grand Slam Offer audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    total_perceived_value: Decimal
    value_to_price_ratio: Decimal
    four_tier_score: int
    redesign_required: bool
    passed: bool
    warnings: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# 12.2 3-Second Video Hook Psychology
# ---------------------------------------------------------------------------


class VideoHookInput(BaseModel):
    """Input telemetry for 12.2 3-Second Video Hook audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    three_second_video_views: int = Field(default=0, ge=0)
    impressions: int = Field(default=0, ge=0)
    hook_rate_pct: Optional[Decimal] = Field(
        default=None, ge=_ZERO, le=_HUNDRED, allow_inf_nan=False
    )
    hook_formulas_used: list[str] = Field(default_factory=list)
    hook_variants_tested: int = Field(default=3, ge=0)
    visual_audio_text_sync: bool = True


class VideoHookReport(BaseModel):
    """Report for 12.2 3-Second Video Hook audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    hook_rate_pct: Decimal
    hook_status: Literal["TARGET_MET", "ACCEPTABLE", "REDESIGN_FIRST_3S", "NO_DATA"]
    valid_proven_formulas_count: int
    unrecognized_formulas: list[str] = Field(default_factory=list)
    passed: bool
    warnings: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# 12.3 Ad Primary Text & Headline Framework
# ---------------------------------------------------------------------------


class AdCopyFrameworkInput(BaseModel):
    """Input telemetry for 12.3 Ad Primary Text & Headline audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    outbound_clicks: int = Field(default=0, ge=0)
    impressions: int = Field(default=0, ge=0)
    outbound_ctr_pct: Optional[Decimal] = Field(
        default=None, ge=_ZERO, le=_HUNDRED, allow_inf_nan=False
    )
    above_fold_hook_within_125_chars: bool = True
    uses_pas_or_storytelling: bool = True
    benefit_first_copy: bool = True
    headline: str = ""
    headline_variants_tested: int = Field(default=2, ge=0)


class AdCopyFrameworkReport(BaseModel):
    """Report for 12.3 Ad Primary Text & Headline audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    outbound_ctr_pct: Decimal
    ctr_status: Literal["TARGET_MET", "ACCEPTABLE", "REDESIGN_COPY", "NO_DATA"]
    headline_word_count: int
    passed: bool
    warnings: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# 12.4 Objection Pre-emption
# ---------------------------------------------------------------------------


class ObjectionPreemptionInput(BaseModel):
    """Input telemetry for 12.4 Objection Pre-emption audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    initiate_checkouts: int = Field(default=0, ge=0)
    purchases: int = Field(default=0, ge=0)
    checkout_to_purchase_pct: Optional[Decimal] = Field(
        default=None, ge=_ZERO, le=_HUNDRED, allow_inf_nan=False
    )
    mined_comments_count: int = Field(default=100, ge=0)
    has_daylight_unboxing_video: bool = True
    has_delivery_cod_banner: bool = True
    has_price_comparison_logic: bool = True
    has_free_exchange_refund_guarantee: bool = True
    has_dedicated_objection_buster_ad: bool = True


class ObjectionPreemptionReport(BaseModel):
    """Report for 12.4 Objection Pre-emption audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    checkout_to_purchase_pct: Decimal
    conversion_status: Literal["TARGET_MET", "ACCEPTABLE", "WEAK_CONVERSION", "NO_DATA"]
    objection_pillars_active: int
    passed: bool
    warnings: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# 12.5 Landing Page High-Conversion Audit Checklist
# ---------------------------------------------------------------------------


class LandingPageCroInput(BaseModel):
    """Input telemetry for 12.5 Landing Page High-Conversion Audit Checklist."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    above_the_fold_complete: bool = True
    trust_badges_below_cta: bool = True
    scannable_benefits_and_usage_visual: bool = True
    real_photo_reviews_count: int = Field(default=4, ge=0)
    prominent_risk_free_guarantee_box: bool = True
    top5_objection_accordion_faq: bool = True
    ad_to_page_message_match_verified: bool = True
    clarity_heatmap_active: bool = True
    landing_page_cvr_pct: Optional[Decimal] = Field(
        default=None, ge=_ZERO, le=_HUNDRED, allow_inf_nan=False
    )


class LandingPageCroReport(BaseModel):
    """Report for 12.5 Landing Page High-Conversion Audit Checklist."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    passed_blocks_count: int
    total_blocks: int = 6
    missing_blocks: list[str] = Field(default_factory=list)
    passed: bool
    warnings: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Combined Chapter 12 Input & Report
# ---------------------------------------------------------------------------


class Chapter12OfferCopyCroInput(BaseModel):
    """Top-level input payload for Chapter 12 Offer, Copywriting & CRO audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_account_id: str = "unknown"
    grand_slam_offer: Optional[GrandSlamOfferInput] = None
    video_hook: Optional[VideoHookInput] = None
    ad_copy: Optional[AdCopyFrameworkInput] = None
    objection_preemption: Optional[ObjectionPreemptionInput] = None
    landing_page_cro: Optional[LandingPageCroInput] = None


class Chapter12OfferCopyCroReport(BaseModel):
    """Top-level report for Chapter 12 Offer, Copywriting & CRO audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_account_id: str
    grand_slam_offer: Optional[GrandSlamOfferReport] = None
    video_hook: Optional[VideoHookReport] = None
    ad_copy: Optional[AdCopyFrameworkReport] = None
    objection_preemption: Optional[ObjectionPreemptionReport] = None
    landing_page_cro: Optional[LandingPageCroReport] = None
    overall_passed: bool
    passed: bool
    scaling_blocked: bool
    priority_fix_plan: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Auditor Implementation
# ---------------------------------------------------------------------------


class Chapter12OfferCopyCroAuditor:
    """Stateless auditor for Chapter 12 Offer Psychology, Copywriting & CRO."""

    def audit_grand_slam_offer(self, inp: GrandSlamOfferInput) -> GrandSlamOfferReport:
        issues: list[str] = []
        warnings: list[str] = []

        total_perceived = _q2(inp.base_price + inp.bonus_perceived_value)
        if inp.base_price > _ZERO:
            ratio = _q2(total_perceived / inp.base_price)
        else:
            ratio = _q2(_ZERO)

        tiers = (
            inp.named_core_outcome,
            inp.high_margin_bonus_count >= _MIN_HIGH_MARGIN_BONUSES,
            inp.has_unconditional_risk_reversal,
            inp.has_real_urgency,
        )
        tier_score = sum(1 for t in tiers if t)

        if not inp.named_core_outcome:
            issues.append(
                "OFFER_MISSING_NAMED_OUTCOME: Give core product a result-oriented name "
                "(Tier 1 of Grand Slam Offer)."
            )
        if inp.high_margin_bonus_count < _MIN_HIGH_MARGIN_BONUSES:
            issues.append(
                f"OFFER_INSUFFICIENT_BONUSES: {inp.high_margin_bonus_count} high-margin "
                f"bonus(es) found; stack at least {_MIN_HIGH_MARGIN_BONUSES} bonuses."
            )
        if not inp.has_unconditional_risk_reversal:
            issues.append(
                "OFFER_MISSING_RISK_REVERSAL: Add unconditional risk reversal "
                "(check-before-payment or 30-day money-back guarantee)."
            )
        if not inp.has_real_urgency:
            issues.append(
                "OFFER_MISSING_REAL_URGENCY: Add genuine scarcity/urgency "
                "(e.g., bonus for first 150 orders)."
            )

        if inp.discount_pct >= _HEAVY_DISCOUNT_WARNING_PCT and inp.high_margin_bonus_count == 0:
            issues.append(
                f"OFFER_DISCOUNT_MARGIN_TRAP: Relying on {inp.discount_pct}% discount "
                "without value-stacked bonuses erodes contribution margin."
            )

        if inp.bonus_cogs > _ZERO and (
            (inp.bonus_perceived_value > _ZERO and inp.bonus_cogs > inp.bonus_perceived_value * Decimal("0.50"))
            or (inp.base_price > _ZERO and inp.bonus_cogs >= inp.base_price)
        ):
            issues.append(
                f"OFFER_HIGH_BONUS_COGS_EROSION: Bonus COGS ({inp.bonus_cogs}) is too high "
                "relative to perceived value/base price; bonuses must be high-margin."
            )

        if inp.add_to_cart_rate_pct is not None and inp.add_to_cart_rate_pct < _ATC_MIN_PCT:
            issues.append(
                f"OFFER_LOW_ADD_TO_CART_RATE: ATC rate {inp.add_to_cart_rate_pct}% < "
                f"{_ATC_MIN_PCT}% threshold; strengthen perceived value stack."
            )

        redesign_required = False
        if inp.cvr_pct is not None and inp.cvr_pct < _OFFER_CVR_REDESIGN_TRIGGER_PCT:
            redesign_required = True
            issues.append(
                f"OFFER_LOW_CVR_REDESIGN_REQUIRED: CVR {inp.cvr_pct}% < "
                f"{_OFFER_CVR_REDESIGN_TRIGGER_PCT}% trigger; redesign offer structure."
            )

        if (
            inp.ctr_pct is not None
            and inp.ctr_pct >= Decimal("1.00")
            and (
                (inp.add_to_cart_rate_pct is not None and inp.add_to_cart_rate_pct < _ATC_MIN_PCT)
                or (inp.cvr_pct is not None and inp.cvr_pct < _OFFER_CVR_REDESIGN_TRIGGER_PCT)
            )
        ):
            warnings.append(
                f"OFFER_CONFIRMED_OVER_CREATIVE: Healthy CTR ({inp.ctr_pct}%) with lagging "
                "ATC/CVR confirms an Offer problem rather than a Creative problem."
            )

        if not inp.free_delivery_included:
            warnings.append(
                "OFFER_NO_FREE_DELIVERY: Consider bundling free delivery into Grand Slam Offer."
            )

        if (
            inp.flat_discount_contribution_margin is not None
            and inp.grand_slam_contribution_margin is not None
            and inp.grand_slam_contribution_margin <= inp.flat_discount_contribution_margin
        ):
            warnings.append(
                "OFFER_SANDBOX_MARGIN_UNDERPERFORMING: Grand Slam Offer contribution margin "
                f"({inp.grand_slam_contribution_margin}) did not beat flat discount "
                f"({inp.flat_discount_contribution_margin}); tune bonus COGS."
            )

        return GrandSlamOfferReport(
            total_perceived_value=total_perceived,
            value_to_price_ratio=ratio,
            four_tier_score=tier_score,
            redesign_required=redesign_required,
            passed=len(issues) == 0,
            warnings=warnings,
            issues=issues,
        )

    def audit_video_hook(self, inp: VideoHookInput) -> VideoHookReport:
        issues: list[str] = []
        warnings: list[str] = []

        if inp.impressions > 0:
            if inp.three_second_video_views > inp.impressions:
                warnings.append(
                    f"HOOK_VIEWS_EXCEED_IMPRESSIONS: 3s views ({inp.three_second_video_views}) > "
                    f"impressions ({inp.impressions}); clamping hook rate to 100.00%."
                )
                hook_rate = _q2(_HUNDRED)
            else:
                hook_rate = _q2(
                    (Decimal(inp.three_second_video_views) / Decimal(inp.impressions)) * _HUNDRED
                )
            has_data = True
        elif inp.hook_rate_pct is not None:
            hook_rate = _q2(inp.hook_rate_pct)
            has_data = True
        else:
            hook_rate = _q2(_ZERO)
            has_data = False

        if not has_data:
            hook_status: Literal["TARGET_MET", "ACCEPTABLE", "REDESIGN_FIRST_3S", "NO_DATA"] = (
                "NO_DATA"
            )
        elif hook_rate < _HOOK_RATE_FLOOR_PCT:
            hook_status = "REDESIGN_FIRST_3S"
            issues.append(
                f"HOOK_RATE_BELOW_25_PCT: 3-second hook rate {hook_rate}% < "
                f"{_HOOK_RATE_FLOOR_PCT}% floor; replace ONLY the first 3 seconds."
            )
        elif hook_rate < _HOOK_RATE_TARGET_PCT:
            hook_status = "ACCEPTABLE"
            warnings.append(
                f"HOOK_RATE_BELOW_30_TARGET: Hook rate {hook_rate}% is below "
                f"{_HOOK_RATE_TARGET_PCT}%-40% target; test sharper pattern interrupts."
            )
        else:
            hook_status = "TARGET_MET"

        normalized = [f.strip().upper() for f in inp.hook_formulas_used if f.strip()]
        valid_formulas = {f for f in normalized if f in PROVEN_HOOK_FORMULAS}
        unrecognized = [f for f in normalized if f not in PROVEN_HOOK_FORMULAS]
        if unrecognized:
            warnings.append(
                f"HOOK_UNRECOGNIZED_FORMULAS: {len(unrecognized)} formula(s) not in proven 5-formula set."
            )

        if not inp.visual_audio_text_sync:
            issues.append(
                "HOOK_MISSING_VISUAL_AUDIO_TEXT_SYNC: Synchronize visual shock, audio hook, "
                "and on-screen text in the first 3 seconds."
            )

        if inp.hook_variants_tested < _MIN_HOOK_VARIANTS:
            warnings.append(
                f"HOOK_FEWER_THAN_3_VARIANTS: Only {inp.hook_variants_tested} hook variant(s) "
                f"tested on body; test at least {_MIN_HOOK_VARIANTS} hooks."
            )

        return VideoHookReport(
            hook_rate_pct=hook_rate,
            hook_status=hook_status,
            valid_proven_formulas_count=len(valid_formulas),
            unrecognized_formulas=unrecognized,
            passed=len(issues) == 0,
            warnings=warnings,
            issues=issues,
        )

    def audit_ad_copy(self, inp: AdCopyFrameworkInput) -> AdCopyFrameworkReport:
        issues: list[str] = []
        warnings: list[str] = []

        if inp.impressions > 0:
            if inp.outbound_clicks > inp.impressions:
                warnings.append(
                    f"COPY_CLICKS_EXCEED_IMPRESSIONS: Outbound clicks ({inp.outbound_clicks}) > "
                    f"impressions ({inp.impressions}); clamping outbound CTR to 100.00%."
                )
                outbound_ctr = _q2(_HUNDRED)
            else:
                outbound_ctr = _q2(
                    (Decimal(inp.outbound_clicks) / Decimal(inp.impressions)) * _HUNDRED
                )
            has_data = True
        elif inp.outbound_ctr_pct is not None:
            outbound_ctr = _q2(inp.outbound_ctr_pct)
            has_data = True
        else:
            outbound_ctr = _q2(_ZERO)
            has_data = False

        if not has_data:
            ctr_status: Literal["TARGET_MET", "ACCEPTABLE", "REDESIGN_COPY", "NO_DATA"] = "NO_DATA"
        elif outbound_ctr < _OUTBOUND_CTR_FLOOR_PCT:
            ctr_status = "REDESIGN_COPY"
            issues.append(
                f"COPY_OUTBOUND_CTR_BELOW_1_PCT: Outbound CTR {outbound_ctr}% < "
                f"{_OUTBOUND_CTR_FLOOR_PCT}% floor; rewrite primary text and headline."
            )
        elif outbound_ctr < _OUTBOUND_CTR_TARGET_PCT:
            ctr_status = "ACCEPTABLE"
            warnings.append(
                f"COPY_OUTBOUND_CTR_BELOW_1_5_TARGET: Outbound CTR {outbound_ctr}% < "
                f"{_OUTBOUND_CTR_TARGET_PCT}% target; tighten PAS/Storytelling hook."
            )
        else:
            ctr_status = "TARGET_MET"

        if not inp.above_fold_hook_within_125_chars:
            issues.append(
                f"COPY_MISSING_ABOVE_FOLD_HOOK: Place pain callout within first "
                f"{_ABOVE_FOLD_CHAR_LIMIT} characters before 'See More'."
            )
        if not inp.uses_pas_or_storytelling:
            issues.append(
                "COPY_MISSING_PAS_OR_STORYTELLING: Structure copy using PAS "
                "(Problem -> Agitate -> Solution) or short storytelling."
            )
        if not inp.benefit_first_copy:
            issues.append(
                "COPY_SPEC_DUMPING_DETECTED: Lead with buyer transformation/benefits "
                "instead of raw product specifications."
            )

        words = [w for w in inp.headline.strip().split() if w]
        word_count = len(words)
        if word_count > 0 and not (_HEADLINE_MIN_WORDS <= word_count <= _HEADLINE_MAX_WORDS):
            warnings.append(
                f"COPY_HEADLINE_WORD_COUNT: Headline has {word_count} word(s); "
                f"recommended {_HEADLINE_MIN_WORDS}-{_HEADLINE_MAX_WORDS} words."
            )
        if inp.headline_variants_tested < 2:
            warnings.append(
                f"COPY_SINGLE_HEADLINE: Only {inp.headline_variants_tested} headline variant(s); "
                "split-test at least 2 headlines."
            )

        return AdCopyFrameworkReport(
            outbound_ctr_pct=outbound_ctr,
            ctr_status=ctr_status,
            headline_word_count=word_count,
            passed=len(issues) == 0,
            warnings=warnings,
            issues=issues,
        )

    def audit_objection_preemption(
        self, inp: ObjectionPreemptionInput
    ) -> ObjectionPreemptionReport:
        issues: list[str] = []
        warnings: list[str] = []

        if inp.initiate_checkouts > 0:
            if inp.purchases > inp.initiate_checkouts:
                warnings.append(
                    f"OBJECTION_PURCHASES_EXCEED_CHECKOUTS: Purchases ({inp.purchases}) > "
                    f"initiate_checkouts ({inp.initiate_checkouts}); clamping rate to 100.00%."
                )
                c2p = _q2(_HUNDRED)
            else:
                c2p = _q2(
                    (Decimal(inp.purchases) / Decimal(inp.initiate_checkouts)) * _HUNDRED
                )
            has_data = True
        elif inp.checkout_to_purchase_pct is not None:
            c2p = _q2(inp.checkout_to_purchase_pct)
            has_data = True
        else:
            c2p = _q2(_ZERO)
            has_data = False

        if not has_data:
            conv_status: Literal["TARGET_MET", "ACCEPTABLE", "WEAK_CONVERSION", "NO_DATA"] = (
                "NO_DATA"
            )
        elif c2p < _CHECKOUT_TO_PURCHASE_FLOOR_PCT:
            conv_status = "WEAK_CONVERSION"
            issues.append(
                f"OBJECTION_WEAK_CHECKOUT_TO_PURCHASE: Checkout-to-Purchase {c2p}% < "
                f"{_CHECKOUT_TO_PURCHASE_FLOOR_PCT}% floor; launch Objection-Buster Ads."
            )
        elif c2p < _CHECKOUT_TO_PURCHASE_TARGET_PCT:
            conv_status = "ACCEPTABLE"
            warnings.append(
                f"OBJECTION_BELOW_35_TARGET: Checkout-to-Purchase {c2p}% < "
                f"{_CHECKOUT_TO_PURCHASE_TARGET_PCT}%-45% target."
            )
        else:
            conv_status = "TARGET_MET"

        if inp.mined_comments_count < _MIN_MINED_COMMENTS:
            warnings.append(
                f"OBJECTION_LOW_COMMENT_MINING: Only {inp.mined_comments_count} comment(s)/inbox "
                f"messages mined; mine at least {_MIN_MINED_COMMENTS} to extract top-4 objections."
            )

        pillars = (
            ("DAYLIGHT_UNBOXING_VIDEO", inp.has_daylight_unboxing_video),
            ("DELIVERY_COD_BANNER", inp.has_delivery_cod_banner),
            ("PRICE_COMPARISON_LOGIC", inp.has_price_comparison_logic),
            ("FREE_EXCHANGE_REFUND_GUARANTEE", inp.has_free_exchange_refund_guarantee),
        )
        active_pillars = sum(1 for _, ok in pillars if ok)
        missing_pillars = [name for name, ok in pillars if not ok]
        if missing_pillars:
            issues.append(
                f"OBJECTION_MISSING_PREEMPTION_PILLARS: Missing {', '.join(missing_pillars)}."
            )
        if not inp.has_dedicated_objection_buster_ad:
            issues.append(
                "OBJECTION_MISSING_BUSTER_AD: Run dedicated Objection-Buster Ad targeting "
                "high-intent non-purchasers."
            )

        return ObjectionPreemptionReport(
            checkout_to_purchase_pct=c2p,
            conversion_status=conv_status,
            objection_pillars_active=active_pillars,
            passed=len(issues) == 0,
            warnings=warnings,
            issues=issues,
        )

    def audit_landing_page_cro(self, inp: LandingPageCroInput) -> LandingPageCroReport:
        issues: list[str] = []
        warnings: list[str] = []

        blocks = (
            ("ABOVE_THE_FOLD", inp.above_the_fold_complete),
            ("TRUST_BADGES_BELOW_CTA", inp.trust_badges_below_cta),
            ("SCANNABLE_BENEFITS_AND_USAGE", inp.scannable_benefits_and_usage_visual),
            ("REAL_PHOTO_REVIEWS", inp.real_photo_reviews_count >= _MIN_REAL_PHOTO_REVIEWS),
            ("RISK_FREE_GUARANTEE_BOX", inp.prominent_risk_free_guarantee_box),
            ("TOP5_OBJECTION_ACCORDION_FAQ", inp.top5_objection_accordion_faq),
        )
        missing_blocks = [name for name, ok in blocks if not ok]
        passed_count = len(blocks) - len(missing_blocks)

        for name in missing_blocks:
            issues.append(f"LP_MISSING_MANDATORY_BLOCK_{name}: Fix before scaling budget.")

        if not inp.ad_to_page_message_match_verified:
            issues.append(
                "LP_AD_TO_PAGE_MESSAGE_MISMATCH: Ad promise and landing page hero must match "
                "within 5 seconds."
            )

        if inp.landing_page_cvr_pct is not None and inp.landing_page_cvr_pct < _LP_CRITICAL_CVR_PCT:
            issues.append(
                f"LP_CRITICAL_LOW_CVR_BELOW_1_PCT: Landing page CVR {inp.landing_page_cvr_pct}% < "
                f"{_LP_CRITICAL_CVR_PCT}%; scaling blocked until CRO fixes applied."
            )

        if not inp.clarity_heatmap_active:
            warnings.append(
                "LP_CLARITY_HEATMAP_INACTIVE: Install Microsoft Clarity to inspect Rage Clicks "
                "and Scroll Heatmap."
            )

        return LandingPageCroReport(
            passed_blocks_count=passed_count,
            total_blocks=len(blocks),
            missing_blocks=missing_blocks,
            passed=len(issues) == 0,
            warnings=warnings,
            issues=issues,
        )

    def audit(self, inp: Chapter12OfferCopyCroInput) -> Chapter12OfferCopyCroReport:
        """Alias for run_audit matching Chapters 5-11 auditor interface."""
        return self.run_audit(inp)

    def run_audit(self, inp: Chapter12OfferCopyCroInput) -> Chapter12OfferCopyCroReport:
        issues: list[str] = []
        warnings: list[str] = []
        fix_plan: list[str] = []
        scaling_blocked = False

        if (
            inp.grand_slam_offer is None
            and inp.video_hook is None
            and inp.ad_copy is None
            and inp.objection_preemption is None
            and inp.landing_page_cro is None
        ):
            warnings.append(
                "No Chapter 12 offer/copy/CRO telemetry supplied; returning clean pass."
            )
            return Chapter12OfferCopyCroReport(
                ad_account_id=inp.ad_account_id,
                overall_passed=True,
                passed=True,
                scaling_blocked=False,
                warnings=warnings,
            )

        offer_rep: Optional[GrandSlamOfferReport] = None
        if inp.grand_slam_offer is not None:
            offer_rep = self.audit_grand_slam_offer(inp.grand_slam_offer)
            issues.extend(offer_rep.issues)
            warnings.extend(offer_rep.warnings)
            fix_plan.extend(offer_rep.issues)
            if offer_rep.redesign_required or not inp.grand_slam_offer.has_unconditional_risk_reversal:
                scaling_blocked = True

        hook_rep: Optional[VideoHookReport] = None
        if inp.video_hook is not None:
            hook_rep = self.audit_video_hook(inp.video_hook)
            issues.extend(hook_rep.issues)
            warnings.extend(hook_rep.warnings)
            fix_plan.extend(hook_rep.issues)
            if hook_rep.hook_status == "REDESIGN_FIRST_3S":
                scaling_blocked = True

        copy_rep: Optional[AdCopyFrameworkReport] = None
        if inp.ad_copy is not None:
            copy_rep = self.audit_ad_copy(inp.ad_copy)
            issues.extend(copy_rep.issues)
            warnings.extend(copy_rep.warnings)
            fix_plan.extend(copy_rep.issues)
            if copy_rep.ctr_status == "REDESIGN_COPY":
                scaling_blocked = True

        obj_rep: Optional[ObjectionPreemptionReport] = None
        if inp.objection_preemption is not None:
            obj_rep = self.audit_objection_preemption(inp.objection_preemption)
            issues.extend(obj_rep.issues)
            warnings.extend(obj_rep.warnings)
            fix_plan.extend(obj_rep.issues)
            if obj_rep.conversion_status == "WEAK_CONVERSION":
                scaling_blocked = True

        lp_rep: Optional[LandingPageCroReport] = None
        if inp.landing_page_cro is not None:
            lp_rep = self.audit_landing_page_cro(inp.landing_page_cro)
            issues.extend(lp_rep.issues)
            warnings.extend(lp_rep.warnings)
            fix_plan.extend(lp_rep.issues)
            if (
                not inp.landing_page_cro.ad_to_page_message_match_verified
                or lp_rep.passed_blocks_count < lp_rep.total_blocks
                or (
                    inp.landing_page_cro.landing_page_cvr_pct is not None
                    and inp.landing_page_cro.landing_page_cvr_pct < _LP_CRITICAL_CVR_PCT
                )
            ):
                scaling_blocked = True

        overall_passed = len(issues) == 0
        return Chapter12OfferCopyCroReport(
            ad_account_id=inp.ad_account_id,
            grand_slam_offer=offer_rep,
            video_hook=hook_rep,
            ad_copy=copy_rep,
            objection_preemption=obj_rep,
            landing_page_cro=lp_rep,
            overall_passed=overall_passed,
            passed=overall_passed,
            scaling_blocked=scaling_blocked,
            priority_fix_plan=fix_plan,
            issues=issues,
            warnings=warnings,
        )
