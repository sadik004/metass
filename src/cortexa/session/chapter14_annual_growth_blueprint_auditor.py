"""Chapter 14: Annual Growth Blueprint, Career Roadmap & Principal Architect Mastery.

Implements Master Meta Ads Engineering Handbook Chapter 14 (Sections 14.1 - 14.5):
- 14.1 Seasonal Planning & Black Friday / Eid / Q4 Growth Blueprint (4-week T-4 to
       Sale Week preparation + 48h post-sale gradual step-down & evergreen recovery)
- 14.2 Advanced Troubleshooting Master Guide (strict top-down 5-Tier Diagnostic Root-Cause
       Tree: Tier 1 Tracking/Data -> Tier 2 Auction/CPM -> Tier 3 Creative/Attention ->
       Tier 4 Post-Click/Website -> Tier 5 Offer/Trust/Checkout)
- 14.3 Freelancing, Agency & In-House Scaling Strategy ($10k-$100k/mo client handling:
       7-14d expectation setting, zero magical ROAS guarantees, BM/Pixel ownership
       clarity, Model A/B pricing math, and proactive Monday Loom/bullet reporting)
- 14.4 Principal Meta Ads Architect Mindset & Discipline (emotionless data decisions,
       sandbox validation over secret tricks, business-first P&L mindset, radical
       simplicity, and mandatory Change Log)
- 14.5 30-Day Practical Action Plan (4 weekly execution milestones from Signal/Foundation
       to Consolidation/Economics, Creative/Offer/CRO, and Scaling/Looker Mastery)

Strict engineering invariants:
- Pure Decimal arithmetic (allow_inf_nan=False, ROUND_HALF_UP), zero binary float.
- Pydantic v2 DTOs with ConfigDict(extra="ignore", frozen=True).
- O(1) lookup sets/dicts; zero quadratic scans; zero silent exception masking.
"""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Literal, Optional, Tuple

from pydantic import BaseModel, ConfigDict, Field


_ZERO = Decimal("0")
_Q2 = Decimal("0.01")
_HUNDRED = Decimal("100")

# 14.1 Seasonal Blueprint thresholds
_MIN_PREP_WEEKS = 4
_SEASONAL_MIN_EMQ = Decimal("8.0")
_SEASONAL_MIN_DEDUP_PCT = Decimal("95.0")
_SEASONAL_MIN_CFS = Decimal("3.0")
_PRIMING_MAX_INCREASE_PCT = Decimal("30.00")
_MIN_DAILY_PACING_CHECKS = 2

# 14.2 5-Tier Diagnostic Tree thresholds
_DIAG_MAX_TRACKING_GAP_PCT = Decimal("20.00")
_DIAG_MIN_DEDUP_PCT = Decimal("95.00")
_DIAG_MIN_EMQ = Decimal("7.5")
_DIAG_CPM_SPIKE_PCT = Decimal("50.00")
_DIAG_HIGH_FREQUENCY = Decimal("3.50")
_DIAG_HIGH_FTIR_PCT = Decimal("40.00")
_DIAG_MIN_HOOK_RATE_PCT = Decimal("25.00")
_DIAG_MIN_OUTBOUND_CTR_PCT = Decimal("1.00")
_DIAG_MIN_CONNECT_RATE_PCT = Decimal("70.00")
_DIAG_MIN_ATC_RATE_PCT = Decimal("6.00")
_DIAG_MIN_CHECKOUT_PURCHASE_PCT = Decimal("30.00")

# 14.3 Client Pricing & Scaling thresholds
_MIN_FLAT_RETAINER_USD = Decimal("1500.00")
_MIN_SPEND_SHARE_PCT = Decimal("8.00")
_MAX_SPEND_SHARE_PCT = Decimal("12.00")

# Blocking finding prefixes / codes for Chapter 14
_SEASONAL_BLOCK_CODES = frozenset(
    {
        "SEASONAL_INSUFFICIENT_LEAD_TIME",
        "SEASONAL_W1_BILLING_UNPREPARED",
        "SEASONAL_W1_CFS_RISK",
        "SEASONAL_W4_NEW_CAMPAIGN_ON_SALE_DAY",
        "SEASONAL_POST_SALE_ABRUPT_SHUTDOWN",
    }
)
_DIAG_BLOCK_TIERS = frozenset(
    {
        "TIER_1_TRACKING_DATA",
        "TIER_2_AUCTION_CPM",
        "TIER_4_POST_CLICK_WEBSITE",
    }
)
_CLIENT_BLOCK_CODES = frozenset(
    {
        "CLIENT_ASSET_OWNERSHIP_VIOLATION",
        "CLIENT_MAGICAL_ROAS_GUARANTEE_RISK",
        "CLIENT_PERSONAL_AD_ACCOUNT_OUTSIDE_BM",
    }
)


def _q2(val: Decimal) -> Decimal:
    return val.quantize(_Q2, rounding=ROUND_HALF_UP)


# ---------------------------------------------------------------------------
# 14.1 Seasonal Planning & Peak Growth Blueprint
# ---------------------------------------------------------------------------


class SeasonalBlueprintInput(BaseModel):
    """Input telemetry for 14.1 4-week Seasonal Peak Growth Blueprint."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    season_name: str = "Q4_PEAK"
    weeks_before_peak: int = Field(default=4, ge=0)
    # Week 1 (T-4): System, Data & Policy
    capi_active: bool = True
    emq_score: Decimal = Field(default=Decimal("8.5"), ge=_ZERO, le=Decimal("10.0"), allow_inf_nan=False)
    dedup_rate_pct: Decimal = Field(default=Decimal("100.0"), ge=_ZERO, le=_HUNDRED, allow_inf_nan=False)
    card_limit_raised: bool = True
    backup_card_added: bool = True
    asl_removed_or_raised: bool = True
    cfs_score: Decimal = Field(default=Decimal("4.0"), ge=_ZERO, le=Decimal("5.0"), allow_inf_nan=False)
    # Week 2 (T-3): Offer & Creative Batch
    grand_slam_offer_finalized: bool = True
    sandbox_winners_selected: bool = True
    winning_creatives_count: int = Field(default=3, ge=0)
    vip_early_access_warmup_started: bool = True
    # Week 3 (T-2): Audience Priming & Pre-Approval
    cold_budget_increase_pct: Decimal = Field(default=Decimal("25.00"), ge=_ZERO, allow_inf_nan=False)
    main_sale_ads_pre_approved_paused: bool = True
    # Week 4 (Sale Week): Surfing Scaling & 24/7 Guardrails
    launched_new_campaign_on_sale_day: bool = False
    bid_or_cost_cap_enabled: bool = True
    daily_pacing_inventory_checks: int = Field(default=2, ge=0)
    # Post-Sale (48h recovery)
    sale_ended: bool = False
    abrupt_full_campaign_shutdown: bool = False
    gradual_budget_stepdown: bool = True
    evergreen_creatives_re_enabled: bool = True


class SeasonalBlueprintReport(BaseModel):
    """Audit output for 14.1 Seasonal Growth Blueprint."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    season_name: str
    weeks_before_peak: int
    readiness_score_pct: Decimal
    findings: Tuple[str, ...] = ()
    passed: bool


# ---------------------------------------------------------------------------
# 14.2 5-Tier Diagnostic Root-Cause Tree
# ---------------------------------------------------------------------------


class DiagnosticTreeInput(BaseModel):
    """Input telemetry for 14.2 5-Tier Diagnostic Root-Cause Tree."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    # Tier 1: Tracking / Data
    backend_orders: int = Field(default=100, ge=0)
    ads_manager_purchases: int = Field(default=98, ge=0)
    capi_dedup_rate_pct: Decimal = Field(default=Decimal("98.0"), ge=_ZERO, le=_HUNDRED, allow_inf_nan=False)
    emq_score: Decimal = Field(default=Decimal("8.5"), ge=_ZERO, le=Decimal("10.0"), allow_inf_nan=False)
    # Tier 2: Auction / CPM
    cpm_spike_pct: Decimal = Field(default=_ZERO, allow_inf_nan=False)
    frequency: Decimal = Field(default=Decimal("1.80"), ge=_ZERO, allow_inf_nan=False)
    ftir_pct: Decimal = Field(default=Decimal("15.00"), ge=_ZERO, le=_HUNDRED, allow_inf_nan=False)
    quality_ranking: Literal["ABOVE_AVERAGE", "AVERAGE", "BELOW_AVERAGE"] = "AVERAGE"
    # Tier 3: Creative / Attention
    hook_rate_pct: Decimal = Field(default=Decimal("32.00"), ge=_ZERO, le=_HUNDRED, allow_inf_nan=False)
    outbound_ctr_pct: Decimal = Field(default=Decimal("1.60"), ge=_ZERO, le=_HUNDRED, allow_inf_nan=False)
    # Tier 4: Post-Click / Website
    connect_rate_pct: Decimal = Field(default=Decimal("80.00"), ge=_ZERO, le=_HUNDRED, allow_inf_nan=False)
    # Tier 5: Offer / Trust / Checkout
    add_to_cart_rate_pct: Decimal = Field(default=Decimal("8.50"), ge=_ZERO, le=_HUNDRED, allow_inf_nan=False)
    checkout_to_purchase_pct: Decimal = Field(default=Decimal("42.00"), ge=_ZERO, le=_HUNDRED, allow_inf_nan=False)


class DiagnosticTreeReport(BaseModel):
    """Audit output for 14.2 5-Tier Diagnostic Root-Cause Tree."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    primary_root_cause_tier: str
    triggered_tiers: Tuple[str, ...] = ()
    tracking_discrepancy_pct: Decimal
    recommended_chapter_refs: Tuple[str, ...] = ()
    findings: Tuple[str, ...] = ()
    passed: bool


# ---------------------------------------------------------------------------
# 14.3 Agency & High-Ticket Client Scaling
# ---------------------------------------------------------------------------


class ClientScalingInput(BaseModel):
    """Input telemetry for 14.3 High-Ticket Client Handling & Pricing."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    monthly_ad_spend_usd: Decimal = Field(default=Decimal("25000.00"), ge=_ZERO, allow_inf_nan=False)
    pricing_model: Literal["FLAT_RETAINER_OR_PCT_SPEND", "HYBRID_PERFORMANCE"] = (
        "FLAT_RETAINER_OR_PCT_SPEND"
    )
    flat_retainer_usd: Decimal = Field(default=Decimal("2000.00"), ge=_ZERO, allow_inf_nan=False)
    spend_share_pct: Decimal = Field(default=Decimal("10.00"), ge=_ZERO, le=_HUNDRED, allow_inf_nan=False)
    performance_bonus_usd: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    expectation_7_14_day_set: bool = True
    mer_7d_rolling_decision_model: bool = True
    magical_roas_promised: bool = False
    unit_economics_mer_anchored: bool = True
    client_owns_bm_pixel_domain: bool = True
    ad_account_inside_client_bm: bool = True
    agency_uses_partner_access: bool = True
    weekly_proactive_report_enabled: bool = True
    includes_mer_spend_rev: bool = True
    includes_creative_summary: bool = True
    includes_next_week_plan: bool = True


class ClientScalingReport(BaseModel):
    """Audit output for 14.3 High-Ticket Client Handling."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    pricing_model: str
    recommended_monthly_fee_usd: Decimal
    findings: Tuple[str, ...] = ()
    passed: bool


# ---------------------------------------------------------------------------
# 14.4 Principal Architect Mindset & Discipline
# ---------------------------------------------------------------------------


class ArchitectMindsetInput(BaseModel):
    """Input telemetry for 14.4 Principal Architect Mindset & Habits."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    panic_killed_good_ad: bool = False
    euphoria_rule_break_5x: bool = False
    blind_secret_trick_usage: bool = False
    sandbox_proven_feature_adoption: bool = True
    tracks_margin_inventory_returns_cashflow: bool = True
    radical_simplicity_enforced: bool = True
    change_log_maintained: bool = True


class ArchitectMindsetReport(BaseModel):
    """Audit output for 14.4 Principal Architect Mindset & Habits."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    discipline_score_pct: Decimal
    findings: Tuple[str, ...] = ()
    passed: bool


# ---------------------------------------------------------------------------
# 14.5 30-Day Practical Action Plan
# ---------------------------------------------------------------------------


class ThirtyDayActionPlanInput(BaseModel):
    """Input telemetry for 14.5 30-Day Practical Execution Roadmap."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    # Days 1-7: Signal & Foundation
    audit_50pt_scorecard_done: bool = True
    pixel_capi_dedup_emq_fixed: bool = True
    domain_verified_utm_applied: bool = True
    # Days 8-14: Consolidation & Economics
    breakeven_mer_sheet_built: bool = True
    consolidated_scale_sandbox_campaigns: bool = True
    automated_rules_24_7_deployed: bool = True
    # Days 15-21: Creative, Offer & CRO
    hook_hold_connect_columns_and_hooks_built: bool = True
    mobile_4g_speed_checkout_fixed: bool = True
    grand_slam_offer_launched: bool = True
    # Days 22-30: Scaling, Reporting & Mastery
    sandbox_winner_graduated_post_id: bool = True
    midnight_20pct_or_cost_cap_scaling_started: bool = True
    looker_studio_month1_mer_pnl_presented: bool = True


class ThirtyDayActionPlanReport(BaseModel):
    """Audit output for 14.5 30-Day Practical Action Plan."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    completed_milestones: int
    total_milestones: int
    completion_pct: Decimal
    incomplete_weeks: Tuple[str, ...] = ()
    findings: Tuple[str, ...] = ()
    passed: bool


# ---------------------------------------------------------------------------
# Chapter 14 Top-Level Input & Report
# ---------------------------------------------------------------------------


class Chapter14AnnualGrowthBlueprintInput(BaseModel):
    """Top-level input DTO for Chapter 14 Annual Growth Blueprint & Mastery."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_account_id: str = Field(..., min_length=1)
    seasonal_blueprint: Optional[SeasonalBlueprintInput] = None
    diagnostic_tree: Optional[DiagnosticTreeInput] = None
    client_scaling: Optional[ClientScalingInput] = None
    architect_mindset: Optional[ArchitectMindsetInput] = None
    thirty_day_plan: Optional[ThirtyDayActionPlanInput] = None


class Chapter14AnnualGrowthBlueprintReport(BaseModel):
    """Top-level report DTO for Chapter 14 Annual Growth Blueprint & Mastery."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_account_id: str = Field(..., min_length=1)
    seasonal_blueprint_report: Optional[SeasonalBlueprintReport] = None
    diagnostic_tree_report: Optional[DiagnosticTreeReport] = None
    client_scaling_report: Optional[ClientScalingReport] = None
    architect_mindset_report: Optional[ArchitectMindsetReport] = None
    thirty_day_plan_report: Optional[ThirtyDayActionPlanReport] = None
    scaling_blocked: bool = False
    priority_fix_plan: Tuple[str, ...] = ()
    warnings: Tuple[str, ...] = ()
    overall_passed: bool = True


# ---------------------------------------------------------------------------
# Auditor Engine
# ---------------------------------------------------------------------------


class Chapter14AnnualGrowthBlueprintAuditor:
    """Deterministic auditor for Chapter 14 Annual Growth Blueprint & Mastery."""

    def audit_seasonal_blueprint(self, inp: SeasonalBlueprintInput) -> SeasonalBlueprintReport:
        findings: List[str] = []
        total_checks = 10
        failed_checks = 0

        if inp.weeks_before_peak < _MIN_PREP_WEEKS:
            failed_checks += 1
            findings.append(
                f"SEASONAL_INSUFFICIENT_LEAD_TIME: Prep started {inp.weeks_before_peak}w before peak "
                f"(< {_MIN_PREP_WEEKS}w required); high risk of CPM spike, learning crash & ad rejection."
            )

        if not inp.capi_active or inp.emq_score < _SEASONAL_MIN_EMQ or inp.dedup_rate_pct < _SEASONAL_MIN_DEDUP_PCT:
            failed_checks += 1
            findings.append(
                f"SEASONAL_W1_SIGNAL_AUDIT_FAILED: capi_active={inp.capi_active}, "
                f"EMQ={inp.emq_score} (min {_SEASONAL_MIN_EMQ}), dedup={inp.dedup_rate_pct}% "
                f"(min {_SEASONAL_MIN_DEDUP_PCT}%)."
            )

        if not (inp.card_limit_raised and inp.backup_card_added and inp.asl_removed_or_raised):
            failed_checks += 1
            findings.append(
                "SEASONAL_W1_BILLING_UNPREPARED: Raise card limit, add backup card, and remove/raise "
                "Account Spending Limit (ASL) at T-4 weeks."
            )

        if inp.cfs_score < _SEASONAL_MIN_CFS:
            failed_checks += 1
            findings.append(
                f"SEASONAL_W1_CFS_RISK: Customer Feedback Score {inp.cfs_score} < {_SEASONAL_MIN_CFS}."
            )

        if (
            not inp.grand_slam_offer_finalized
            or not inp.sandbox_winners_selected
            or inp.winning_creatives_count < 1
            or not inp.vip_early_access_warmup_started
        ):
            failed_checks += 1
            findings.append(
                "SEASONAL_W2_OFFER_CREATIVE_UNREADY: Finalize Grand Slam Offer, select Sandbox "
                "winning creatives, and start VIP Early-Access warm-up at T-3 weeks."
            )

        if inp.cold_budget_increase_pct > _PRIMING_MAX_INCREASE_PCT:
            failed_checks += 1
            findings.append(
                f"SEASONAL_W3_PRIMING_BUDGET_SPIKE: Cold priming increase {inp.cold_budget_increase_pct}% "
                f"> {_PRIMING_MAX_INCREASE_PCT}% safe ceiling (20%-30% recommended)."
            )

        if not inp.main_sale_ads_pre_approved_paused:
            failed_checks += 1
            findings.append(
                "SEASONAL_W3_ADS_NOT_PRE_APPROVED: Main sale ads must be published, Approved, and "
                "kept PAUSED at T-2 weeks to avoid sale-day review delays."
            )

        if inp.launched_new_campaign_on_sale_day:
            failed_checks += 1
            findings.append(
                "SEASONAL_W4_NEW_CAMPAIGN_ON_SALE_DAY: Do not launch new campaigns on sale day; "
                "activate pre-approved campaigns/adsets."
            )

        if not inp.bid_or_cost_cap_enabled or inp.daily_pacing_inventory_checks < _MIN_DAILY_PACING_CHECKS:
            failed_checks += 1
            findings.append(
                "SEASONAL_W4_GUARDRAILS_INCOMPLETE: Enable Bid/Cost Cap protection and check pacing "
                "& inventory at least 2-3x daily during peak sale week."
            )

        if inp.abrupt_full_campaign_shutdown or (
            inp.sale_ended and (not inp.gradual_budget_stepdown or not inp.evergreen_creatives_re_enabled)
        ):
            failed_checks += 1
            if inp.abrupt_full_campaign_shutdown:
                findings.append(
                    "SEASONAL_POST_SALE_ABRUPT_SHUTDOWN: Never shut down entire campaigns abruptly "
                    "post-sale; causes a 2-week account vacuum."
                )
            else:
                findings.append(
                    "SEASONAL_POST_SALE_RECOVERY_INCOMPLETE: Step budget down gradually over 48h and "
                    "re-enable evergreen creatives."
                )

        passed_checks = total_checks - failed_checks
        readiness = _q2(Decimal(passed_checks) / Decimal(total_checks) * _HUNDRED)
        return SeasonalBlueprintReport(
            season_name=inp.season_name,
            weeks_before_peak=inp.weeks_before_peak,
            readiness_score_pct=readiness,
            findings=tuple(findings),
            passed=len(findings) == 0,
        )

    def audit_diagnostic_tree(self, inp: DiagnosticTreeInput) -> DiagnosticTreeReport:
        triggered: List[str] = []
        refs: List[str] = []
        findings: List[str] = []

        if inp.backend_orders > 0:
            raw_gap = Decimal(abs(inp.backend_orders - inp.ads_manager_purchases)) / Decimal(
                inp.backend_orders
            )
            gap_pct = _q2(raw_gap * _HUNDRED)
        else:
            gap_pct = _q2(_HUNDRED) if inp.ads_manager_purchases > 0 else _q2(_ZERO)

        # Tier 1: Tracking / Data
        if (
            gap_pct > _DIAG_MAX_TRACKING_GAP_PCT
            or inp.capi_dedup_rate_pct < _DIAG_MIN_DEDUP_PCT
            or inp.emq_score < _DIAG_MIN_EMQ
        ):
            triggered.append("TIER_1_TRACKING_DATA")
            refs.append("Chapter 1")
            findings.append(
                f"DIAG_TIER_1_TRACKING_DATA: Tracking discrepancy={gap_pct}%, "
                f"dedup={inp.capi_dedup_rate_pct}%, EMQ={inp.emq_score}. Fix CAPI, event_id & Diagnostics."
            )

        # Tier 2: Auction / CPM
        if (
            inp.cpm_spike_pct >= _DIAG_CPM_SPIKE_PCT
            or inp.frequency >= _DIAG_HIGH_FREQUENCY
            or inp.ftir_pct >= _DIAG_HIGH_FTIR_PCT
            or inp.quality_ranking == "BELOW_AVERAGE"
        ):
            triggered.append("TIER_2_AUCTION_CPM")
            refs.append("Chapter 3 & Chapter 6")
            findings.append(
                f"DIAG_TIER_2_AUCTION_CPM: CPM spike={inp.cpm_spike_pct}%, freq={inp.frequency}, "
                f"FTIR={inp.ftir_pct}%, quality={inp.quality_ranking}. Inspect Auction Competition & Fatigue."
            )

        # Tier 3: Creative / Attention (CPM normal, Hook < 25% or Outbound CTR < 1%)
        if inp.cpm_spike_pct < _DIAG_CPM_SPIKE_PCT and (
            inp.hook_rate_pct < _DIAG_MIN_HOOK_RATE_PCT or inp.outbound_ctr_pct < _DIAG_MIN_OUTBOUND_CTR_PCT
        ):
            triggered.append("TIER_3_CREATIVE_ATTENTION")
            refs.append("Chapter 6 & Chapter 12")
            findings.append(
                f"DIAG_TIER_3_CREATIVE_ATTENTION: Hook Rate={inp.hook_rate_pct}% (< 25%) or "
                f"Outbound CTR={inp.outbound_ctr_pct}% (< 1%). Launch new 3s hooks, angles & PAS copy."
            )

        # Tier 4: Post-Click / Website (Outbound CTR >= 1.00%, Connect Rate < 70%)
        if inp.outbound_ctr_pct >= _DIAG_MIN_OUTBOUND_CTR_PCT and inp.connect_rate_pct < _DIAG_MIN_CONNECT_RATE_PCT:
            triggered.append("TIER_4_POST_CLICK_WEBSITE")
            refs.append("Chapter 11")
            findings.append(
                f"DIAG_TIER_4_POST_CLICK_WEBSITE: Outbound CTR={inp.outbound_ctr_pct}% good but "
                f"Connect Rate={inp.connect_rate_pct}% (< 70%). Fix 4G mobile speed & redirects."
            )

        # Tier 5: Offer / Trust / Checkout (LPV good, ATC < 6% or Checkout->Purchase < 30%)
        if inp.connect_rate_pct >= _DIAG_MIN_CONNECT_RATE_PCT and (
            inp.add_to_cart_rate_pct < _DIAG_MIN_ATC_RATE_PCT
            or inp.checkout_to_purchase_pct < _DIAG_MIN_CHECKOUT_PURCHASE_PCT
        ):
            triggered.append("TIER_5_OFFER_TRUST_CHECKOUT")
            refs.append("Chapter 11 & Chapter 12")
            findings.append(
                f"DIAG_TIER_5_OFFER_TRUST_CHECKOUT: ATC={inp.add_to_cart_rate_pct}% (< 6%) or "
                f"Checkout->Purchase={inp.checkout_to_purchase_pct}% (< 30%). Fix Grand Slam Offer, "
                "social proof, FAQ & Guest Checkout."
            )

        primary = triggered[0] if triggered else "HEALTHY"
        return DiagnosticTreeReport(
            primary_root_cause_tier=primary,
            triggered_tiers=tuple(triggered),
            tracking_discrepancy_pct=gap_pct,
            recommended_chapter_refs=tuple(dict.fromkeys(refs)),
            findings=tuple(findings),
            passed=len(findings) == 0,
        )

    def audit_client_scaling(self, inp: ClientScalingInput) -> ClientScalingReport:
        findings: List[str] = []

        if inp.pricing_model == "FLAT_RETAINER_OR_PCT_SPEND":
            pct_fee = _q2(inp.monthly_ad_spend_usd * inp.spend_share_pct / _HUNDRED)
            recommended_fee = max(_q2(inp.flat_retainer_usd), pct_fee)
            if inp.flat_retainer_usd < _MIN_FLAT_RETAINER_USD:
                findings.append(
                    f"CLIENT_PRICING_RETAINER_BELOW_MIN: Flat retainer ${inp.flat_retainer_usd} "
                    f"< ${_MIN_FLAT_RETAINER_USD} high-ticket floor."
                )
            if inp.spend_share_pct < _MIN_SPEND_SHARE_PCT or inp.spend_share_pct > _MAX_SPEND_SHARE_PCT:
                findings.append(
                    f"CLIENT_PRICING_SPEND_PCT_OUT_OF_BAND: Spend share {inp.spend_share_pct}% "
                    f"outside 8%-12% Model A band."
                )
        else:
            recommended_fee = _q2(inp.flat_retainer_usd + inp.performance_bonus_usd)
            if inp.flat_retainer_usd <= _ZERO:
                findings.append(
                    "CLIENT_HYBRID_MISSING_BASE_FEE: Hybrid model requires a safe base retainer."
                )

        if not inp.expectation_7_14_day_set or not inp.mer_7d_rolling_decision_model:
            findings.append(
                "CLIENT_ONBOARDING_EXPECTATION_MISSING: Set 7-14d signal cleanup expectation and "
                "7-day rolling MER decision cadence on day 1."
            )

        if inp.magical_roas_promised or not inp.unit_economics_mer_anchored:
            findings.append(
                "CLIENT_MAGICAL_ROAS_GUARANTEE_RISK: Never promise magical ROAS; anchor goals on "
                "Unit Economics Break-Even & Target MER."
            )

        if not inp.client_owns_bm_pixel_domain or not inp.agency_uses_partner_access:
            findings.append(
                "CLIENT_ASSET_OWNERSHIP_VIOLATION: Client must own primary BM, Pixel & Domain; "
                "agency must operate via Partner Access."
            )

        if not inp.ad_account_inside_client_bm:
            findings.append(
                "CLIENT_PERSONAL_AD_ACCOUNT_OUTSIDE_BM: Ad account is outside the client's primary "
                "Business Portfolio (personal ad account risk); claim inside client BM before scaling."
            )

        if (
            not inp.weekly_proactive_report_enabled
            or not inp.includes_mer_spend_rev
            or not inp.includes_creative_summary
            or not inp.includes_next_week_plan
        ):
            findings.append(
                "CLIENT_WEEKLY_REPORT_INCOMPLETE: Send proactive weekly Loom/bullet update with "
                "MER/Spend/Revenue, winning/paused creatives, and next-week action plan."
            )

        return ClientScalingReport(
            pricing_model=inp.pricing_model,
            recommended_monthly_fee_usd=recommended_fee,
            findings=tuple(findings),
            passed=len(findings) == 0,
        )

    def audit_architect_mindset(self, inp: ArchitectMindsetInput) -> ArchitectMindsetReport:
        findings: List[str] = []
        total_habits = 5
        failed_habits = 0

        if inp.panic_killed_good_ad or inp.euphoria_rule_break_5x:
            failed_habits += 1
            findings.append(
                "MINDSET_EMOTIONAL_DECISION_VIOLATION: Avoid panic-killing good ads or euphoria 5x "
                "budget rule breaks."
            )

        if inp.blind_secret_trick_usage or not inp.sandbox_proven_feature_adoption:
            failed_habits += 1
            findings.append(
                "MINDSET_UNVALIDATED_TRICK_RISK: Reject blind 'secret tricks'; prove every feature "
                "in Sandbox with data."
            )

        if not inp.tracks_margin_inventory_returns_cashflow:
            failed_habits += 1
            findings.append(
                "MINDSET_NOT_BUSINESS_FIRST: Track product margin, inventory, courier return rate, "
                "and cash-flow—not just CPC/CTR."
            )

        if not inp.radical_simplicity_enforced:
            failed_habits += 1
            findings.append(
                "MINDSET_SIMPLICITY_VIOLATION: Enforce radical simplicity (consolidated campaigns, "
                "clean naming, accurate tracking, 24/7 guardrails)."
            )

        if not inp.change_log_maintained:
            failed_habits += 1
            findings.append(
                "MINDSET_CHANGE_LOG_MISSING: Log every edit's date and reason in the Change Log."
            )

        score = _q2(Decimal(total_habits - failed_habits) / Decimal(total_habits) * _HUNDRED)
        return ArchitectMindsetReport(
            discipline_score_pct=score,
            findings=tuple(findings),
            passed=len(findings) == 0,
        )

    def audit_thirty_day_plan(self, inp: ThirtyDayActionPlanInput) -> ThirtyDayActionPlanReport:
        milestones: Tuple[Tuple[str, bool], ...] = (
            ("WEEK_1_DAYS_1_7", inp.audit_50pt_scorecard_done),
            ("WEEK_1_DAYS_1_7", inp.pixel_capi_dedup_emq_fixed),
            ("WEEK_1_DAYS_1_7", inp.domain_verified_utm_applied),
            ("WEEK_2_DAYS_8_14", inp.breakeven_mer_sheet_built),
            ("WEEK_2_DAYS_8_14", inp.consolidated_scale_sandbox_campaigns),
            ("WEEK_2_DAYS_8_14", inp.automated_rules_24_7_deployed),
            ("WEEK_3_DAYS_15_21", inp.hook_hold_connect_columns_and_hooks_built),
            ("WEEK_3_DAYS_15_21", inp.mobile_4g_speed_checkout_fixed),
            ("WEEK_3_DAYS_15_21", inp.grand_slam_offer_launched),
            ("WEEK_4_DAYS_22_30", inp.sandbox_winner_graduated_post_id),
            ("WEEK_4_DAYS_22_30", inp.midnight_20pct_or_cost_cap_scaling_started),
            ("WEEK_4_DAYS_22_30", inp.looker_studio_month1_mer_pnl_presented),
        )

        completed = 0
        incomplete_map: Dict[str, bool] = {}
        for week_label, done in milestones:
            if done:
                completed += 1
            else:
                incomplete_map[week_label] = True

        incomplete_weeks = tuple(incomplete_map.keys())
        findings = tuple(
            f"ACTION_PLAN_{week}_INCOMPLETE: Complete all Chapter 14.5 milestones for {week}."
            for week in incomplete_weeks
        )
        total = len(milestones)
        pct = _q2(Decimal(completed) / Decimal(total) * _HUNDRED)
        return ThirtyDayActionPlanReport(
            completed_milestones=completed,
            total_milestones=total,
            completion_pct=pct,
            incomplete_weeks=incomplete_weeks,
            findings=findings,
            passed=len(findings) == 0,
        )

    def audit(self, inp: Chapter14AnnualGrowthBlueprintInput) -> Chapter14AnnualGrowthBlueprintReport:
        return self.run_audit(inp)

    def run_audit(
        self, inp: Chapter14AnnualGrowthBlueprintInput
    ) -> Chapter14AnnualGrowthBlueprintReport:
        fix_plan: List[str] = []
        warnings: List[str] = []
        scaling_blocked = False

        seasonal_report = None
        if inp.seasonal_blueprint is not None:
            seasonal_report = self.audit_seasonal_blueprint(inp.seasonal_blueprint)
            fix_plan.extend(seasonal_report.findings)
            if any(f.split(":", 1)[0] in _SEASONAL_BLOCK_CODES for f in seasonal_report.findings):
                scaling_blocked = True

        diag_report = None
        if inp.diagnostic_tree is not None:
            diag_report = self.audit_diagnostic_tree(inp.diagnostic_tree)
            fix_plan.extend(diag_report.findings)
            if any(t in _DIAG_BLOCK_TIERS for t in diag_report.triggered_tiers):
                scaling_blocked = True

        client_report = None
        if inp.client_scaling is not None:
            client_report = self.audit_client_scaling(inp.client_scaling)
            fix_plan.extend(client_report.findings)
            if any(f.split(":", 1)[0] in _CLIENT_BLOCK_CODES for f in client_report.findings):
                scaling_blocked = True

        mindset_report = None
        if inp.architect_mindset is not None:
            mindset_report = self.audit_architect_mindset(inp.architect_mindset)
            fix_plan.extend(mindset_report.findings)
            if any(
                f.split(":", 1)[0] == "MINDSET_EMOTIONAL_DECISION_VIOLATION"
                for f in mindset_report.findings
            ):
                scaling_blocked = True

        plan_report = None
        if inp.thirty_day_plan is not None:
            plan_report = self.audit_thirty_day_plan(inp.thirty_day_plan)
            fix_plan.extend(plan_report.findings)

        if all(
            r is None
            for r in (
                seasonal_report,
                diag_report,
                client_report,
                mindset_report,
                plan_report,
            )
        ):
            warnings.append(
                "No Chapter 14 annual growth blueprint telemetry provided; audit skipped."
            )

        return Chapter14AnnualGrowthBlueprintReport(
            ad_account_id=inp.ad_account_id,
            seasonal_blueprint_report=seasonal_report,
            diagnostic_tree_report=diag_report,
            client_scaling_report=client_report,
            architect_mindset_report=mindset_report,
            thirty_day_plan_report=plan_report,
            scaling_blocked=scaling_blocked,
            priority_fix_plan=tuple(fix_plan),
            warnings=tuple(warnings),
            overall_passed=len(fix_plan) == 0,
        )
