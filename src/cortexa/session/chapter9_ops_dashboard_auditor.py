"""Chapter 9: Daily Admin Checklist, Client Executive Dashboard & 50-Point Audit Routine.

Implements Master Meta Ads Engineering Handbook Chapter 9 (Sections 9.1 - 9.5):
- 9.1 Morning 15-Minute Triage / Health Check (Billing, Backend vs Meta MER, Bleeding Ads, Pacing, Comments, Change Log)
- 9.2 Weekly & Monthly Optimization Cadence (2x/week cadence, 7d Kill/Scale Criteria, 20% Midnight Rule, Post ID, Monthly P&L)
- 9.3 Client Executive Dashboard Setup (12-Column Ads Manager Preset, 4-Block Looker Studio Layout, Sync Verification)
- 9.4 Client Panic Handling Protocol (5-Min Outage/Tracking/Delivery Check, 7d Rolling ROAS vs 24h Variance)
- 9.5 50-Point Master Account Audit Scorecard (5 Categories x 10 Points x 2 Marks = 100 Marks; Critical/Growth Ready/Elite)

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
_TWO = Decimal("2")
_THREE = Decimal("3")
_HUNDRED = Decimal("100")
_Q2 = Decimal("0.01")

_DEFAULT_MIN_MER = Decimal("2.50")
_RUNAWAY_BUDGET_RATIO = Decimal("1.20")
_EARLY_DAY_HOURS = Decimal("12")
_EARLY_DAY_SPEND_RATIO = Decimal("0.85")

_MAX_WEEKLY_EDIT_DAYS = 3
_SANDBOX_MIN_HOOK_PCT = Decimal("25.00")
_SANDBOX_MIN_CTR_PCT = Decimal("1.00")
_MAIN_KILL_CPA_MULTIPLIER = Decimal("1.25")
_MAX_SCALE_INCREASE_PCT = Decimal("20.00")
_FREQUENCY_HOOK_REFRESH_THRESHOLD = Decimal("2.80")

_PANIC_METRIC_SPIKE_RATIO = Decimal("1.50")
_PANIC_CTR_DROP_RATIO = Decimal("0.50")

_POINTS_PER_ITEM = Decimal("2")
_CRITICAL_MAX_SCORE = Decimal("49")
_GROWTH_READY_MAX_SCORE = Decimal("74")

_REQUIRED_EXEC_COLUMNS: frozenset[str] = frozenset(
    {
        "delivery",
        "budget",
        "amount spent",
        "purchases",
        "cost per purchase",
        "purchase value",
        "roas",
        "cpm",
        "outbound ctr",
        "cost per outbound click",
        "hook rate",
        "frequency",
    }
)

_SCORECARD_CATALOG: dict[int, tuple[str, str]] = {
    1: ("tracking_signal_privacy", "Domain verified in Business Manager"),
    2: ("tracking_signal_privacy", "Both Meta Pixel and CAPI active"),
    3: ("tracking_signal_privacy", "Purchase & Lead deduplication >= 95%"),
    4: ("tracking_signal_privacy", "Purchase Event Match Quality (EMQ) >= 7.5"),
    5: ("tracking_signal_privacy", "value and currency passed on revenue events"),
    6: ("tracking_signal_privacy", "_fbp and _fbc cookie coverage healthy"),
    7: ("tracking_signal_privacy", "Automatic Advanced Matching enabled"),
    8: ("tracking_signal_privacy", "Unknown domains blocked in Traffic Permissions"),
    9: ("tracking_signal_privacy", "LDU not unnecessarily enabled"),
    10: ("tracking_signal_privacy", "Dynamic UTM parameters present on all ads"),
    11: ("account_structure_liquidity", "Account consolidated into 2-4 main campaigns"),
    12: ("account_structure_liquidity", "70%+ of spend in Active (non-limited) ad sets"),
    13: ("account_structure_liquidity", "Existing Customers & Engaged Audience defined"),
    14: ("account_structure_liquidity", "Advantage+ Sales Existing Customer cap (two-ad-set split / user_segment_key <= 10%)"),
    15: ("account_structure_liquidity", "Auction Overlap < 15%"),
    16: ("account_structure_liquidity", "Broad targeting used over fragmented small interests"),
    17: ("account_structure_liquidity", "Advantage+ Placements enabled"),
    18: ("account_structure_liquidity", "Retargeting spend share <= 15%"),
    19: ("account_structure_liquidity", "180-day Purchasers excluded from cold campaigns"),
    20: ("account_structure_liquidity", "Clear naming convention enforced"),
    21: ("bidding_budget_pacing", "Bid strategy aligned with unit margins"),
    22: ("bidding_budget_pacing", "Cost/Bid Cap has 3x-5x headroom"),
    23: ("bidding_budget_pacing", "Budget changes follow midnight 20% rule"),
    24: ("bidding_budget_pacing", "Break-Even CPA and ROAS calculated"),
    25: ("bidding_budget_pacing", "Marginal return positive on recent budget increases"),
    26: ("bidding_budget_pacing", "Backup payment card configured in Billing"),
    27: ("bidding_budget_pacing", "Account Spending Limit not throttling delivery"),
    28: ("bidding_budget_pacing", "No unnecessary Manual Day-parting"),
    29: ("bidding_budget_pacing", "Automated Stop-Loss rules active"),
    30: ("bidding_budget_pacing", "Attribution setting aligned with business cycle"),
    31: ("creative_funnel_engineering", "Dedicated Creative Sandbox active"),
    32: ("creative_funnel_engineering", "4-5 distinct angles/formats in scaling campaigns"),
    33: ("creative_funnel_engineering", "9:16, 1:1, and 4:5 aspect ratios covered"),
    34: ("creative_funnel_engineering", "Average Hook Rate >= 25%-30%"),
    35: ("creative_funnel_engineering", "Hold Rate >= 20%-25%"),
    36: ("creative_funnel_engineering", "Outbound CTR >= 1.0%"),
    37: ("creative_funnel_engineering", "Cold Frequency < 2.5-3.0 and FTIR >= 65%"),
    38: ("creative_funnel_engineering", "Post ID preserved on sandbox winner graduation"),
    39: ("creative_funnel_engineering", "Ad Relevance Diagnostics healthy"),
    40: ("creative_funnel_engineering", "Landing page speed < 3s and message match intact"),
    41: ("incrementality_compliance_governance", "1dV attribution inflation < 25%-30%"),
    42: ("incrementality_compliance_governance", "MER and aMER tracked daily"),
    43: ("incrementality_compliance_governance", "BM has 2+ Admins and 2FA enforced"),
    44: ("incrementality_compliance_governance", "Customer Feedback Score >= 3.0"),
    45: ("incrementality_compliance_governance", "Zero pending rejections in Account Quality"),
    46: ("incrementality_compliance_governance", "Ad comments actively moderated"),
    47: ("incrementality_compliance_governance", "Catalog (DPA) match rate >= 95%"),
    48: ("incrementality_compliance_governance", "Cross-checked with CRM/COD confirmation data"),
    49: ("incrementality_compliance_governance", "Client executive dashboard live"),
    50: ("incrementality_compliance_governance", "Daily Change Log & Experiment Tracker maintained"),
}

_CATEGORY_ORDER: tuple[str, ...] = (
    "tracking_signal_privacy",
    "account_structure_liquidity",
    "bidding_budget_pacing",
    "creative_funnel_engineering",
    "incrementality_compliance_governance",
)


def _q2(value: Decimal) -> Decimal:
    return value.quantize(_Q2, rounding=ROUND_HALF_UP)


def _norm_lower(raw: str) -> str:
    return " ".join(raw.strip().lower().split())


# ---------------------------------------------------------------------------
# 9.1 Morning 15-Minute Triage / Health Check
# ---------------------------------------------------------------------------


class TriageAdObservation(BaseModel):
    """Per-ad spend & purchase observation for 9.1 Morning Triage (Min 7-10)."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_id: str
    ad_name: str = ""
    spend_last_3d: Decimal = Field(ge=_ZERO, allow_inf_nan=False)
    purchases_last_3d: int = Field(default=0, ge=0)
    spend_last_7d: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    purchases_last_7d: int = Field(default=0, ge=0)


class MorningTriageInput(BaseModel):
    """Input payload for 9.1 Morning 15-Minute Triage SOP."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    payment_failed_or_disabled: bool = False
    pixel_capi_active: bool = True
    yesterday_purchases: int = Field(default=0, ge=0)
    yesterday_total_spend: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    yesterday_backend_revenue: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    yesterday_new_customer_revenue: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    target_min_mer: Decimal = Field(default=_DEFAULT_MIN_MER, ge=_ZERO, allow_inf_nan=False)
    target_cpa: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    daily_budget: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    today_spend_so_far: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    hours_elapsed_today: Decimal = Field(default=Decimal("12"), ge=_ZERO, le=Decimal("24"), allow_inf_nan=False)
    unmoderated_negative_or_spam_comments: int = Field(default=0, ge=0)
    edits_made_today: int = Field(default=0, ge=0)
    change_log_entries_today: int = Field(default=0, ge=0)
    ads: list[TriageAdObservation] = Field(default_factory=list)


class MorningTriageReport(BaseModel):
    """Report for 9.1 Morning 15-Minute Triage SOP."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    yesterday_mer: Decimal
    yesterday_amer: Decimal
    bleeding_ad_ids: list[str] = Field(default_factory=list)
    watchlist_ad_ids: list[str] = Field(default_factory=list)
    runaway_spend_detected: bool
    passed: bool
    warnings: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# 9.2 Weekly & Monthly Campaign Optimization Cadence
# ---------------------------------------------------------------------------


class CadenceAdEvaluation(BaseModel):
    """Per-ad 7-day evaluation for 9.2 Weekly/Monthly Optimization Cadence."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_id: str
    ad_name: str = ""
    zone: Literal["SANDBOX", "MAIN"] = "MAIN"
    spend_7d: Decimal = Field(ge=_ZERO, allow_inf_nan=False)
    purchases_7d: int = Field(default=0, ge=0)
    target_cpa: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    break_even_cpa: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    hook_rate_pct: Decimal = Field(default=Decimal("30.00"), ge=_ZERO, allow_inf_nan=False)
    outbound_ctr_pct: Decimal = Field(default=Decimal("1.20"), ge=_ZERO, allow_inf_nan=False)
    frequency_7d: Decimal = Field(default=Decimal("1.50"), ge=_ZERO, allow_inf_nan=False)
    consecutive_profitable_days: int = Field(default=0, ge=0)
    is_winner_in_sandbox: bool = False
    graduated_with_post_id: bool = True
    proposed_budget_increase_pct: Optional[Decimal] = Field(default=None, allow_inf_nan=False)
    proposed_budget_change_hour_local: Optional[int] = Field(default=None, ge=0, le=23)


class OptimizationCadenceInput(BaseModel):
    """Input payload for 9.2 Weekly & Monthly Optimization Cadence."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    weekly_edit_days_count: int = Field(default=2, ge=0, le=7)
    change_log_entries_this_week: int = Field(default=2, ge=0)
    is_monthly_review_due: bool = False
    monthly_reconciliation_completed: bool = True
    ads: list[CadenceAdEvaluation] = Field(default_factory=list)


class OptimizationCadenceFinding(BaseModel):
    """Per-ad finding for 9.2 Optimization Cadence."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_id: str
    zone: str
    action: str
    codes: list[str] = Field(default_factory=list)
    recommendation: str


class OptimizationCadenceReport(BaseModel):
    """Report for 9.2 Weekly & Monthly Optimization Cadence."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    ads_evaluated: int
    pause_candidates: list[str] = Field(default_factory=list)
    hook_refresh_candidates: list[str] = Field(default_factory=list)
    findings: list[OptimizationCadenceFinding] = Field(default_factory=list)
    passed: bool
    warnings: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# 9.3 Client Executive Dashboard Setup
# ---------------------------------------------------------------------------


class ExecutiveDashboardInput(BaseModel):
    """Input payload for 9.3 Client Executive Dashboard verification."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    ads_manager_preset_columns: list[str] = Field(default_factory=list)
    has_top_kpi_cards: bool = False
    has_spend_vs_revenue_trend_chart: bool = False
    has_top5_winning_creatives_thumbnails: bool = False
    has_weekly_action_notes_3lines: bool = False
    date_range_comparison_on: bool = True
    currency_matches_store: bool = True
    connector_sync_healthy: bool = True


class ExecutiveDashboardReport(BaseModel):
    """Report for 9.3 Client Executive Dashboard verification."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    missing_preset_columns: list[str] = Field(default_factory=list)
    looker_blocks_present: int
    passed: bool
    warnings: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# 9.4 Client Panic Handling Protocol
# ---------------------------------------------------------------------------


class PanicHandlingInput(BaseModel):
    """Input payload for 9.4 Client Panic Handling Protocol."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    website_and_checkout_live: bool = True
    events_manager_atc_vc_flowing: bool = True
    today_cpm: Decimal = Field(ge=_ZERO, allow_inf_nan=False)
    avg_7d_cpm: Decimal = Field(ge=_ZERO, allow_inf_nan=False)
    today_outbound_ctr_pct: Decimal = Field(ge=_ZERO, allow_inf_nan=False)
    avg_7d_outbound_ctr_pct: Decimal = Field(ge=_ZERO, allow_inf_nan=False)
    today_cpc: Decimal = Field(ge=_ZERO, allow_inf_nan=False)
    avg_7d_cpc: Decimal = Field(ge=_ZERO, allow_inf_nan=False)
    rolling_7d_roas: Decimal = Field(ge=_ZERO, allow_inf_nan=False)
    target_roas: Decimal = Field(ge=_ZERO, allow_inf_nan=False)
    automated_stop_loss_active: bool = True
    client_requested_emergency_pause: bool = True


class PanicHandlingReport(BaseModel):
    """Report for 9.4 Client Panic Handling Protocol."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    verdict: Literal[
        "CALM_CLIENT_HOLD_STEADY",
        "REAL_OUTAGE_INTERVENE",
        "METRIC_ANOMALY_INVESTIGATE",
        "ROLLING_7D_UNDERPERFORMING_REVIEW",
    ]
    recommend_pause_now: bool
    pro_response_summary: str
    passed: bool
    warnings: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# 9.5 50-Point Account Audit Scorecard
# ---------------------------------------------------------------------------


class Scorecard50Input(BaseModel):
    """Input payload for 9.5 50-Point Master Account Audit Scorecard."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    point_results: dict[int, bool] = Field(default_factory=dict)


class ScorecardCategoryScore(BaseModel):
    """Per-category score breakdown for 9.5 50-Point Scorecard."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    category: str
    passed_points: int
    total_points: int
    score: Decimal
    max_score: Decimal
    failed_point_ids: list[int] = Field(default_factory=list)


class Scorecard50Report(BaseModel):
    """Report for 9.5 50-Point Master Account Audit Scorecard."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    total_score: Decimal
    max_score: Decimal
    tier: Literal["CRITICAL", "GROWTH_READY", "ELITE"]
    category_scores: list[ScorecardCategoryScore] = Field(default_factory=list)
    failed_point_ids: list[int] = Field(default_factory=list)
    passed: bool
    warnings: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Unified Chapter 9 Input & Report
# ---------------------------------------------------------------------------


class Chapter9OpsDashboardInput(BaseModel):
    """Unified input payload for Chapter 9 Ops, Executive Dashboard & 50-Point Audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_account_id: str = ""
    morning_triage: Optional[MorningTriageInput] = None
    optimization_cadence: Optional[OptimizationCadenceInput] = None
    executive_dashboard: Optional[ExecutiveDashboardInput] = None
    panic_handling: Optional[PanicHandlingInput] = None
    scorecard_50: Optional[Scorecard50Input] = None


class Chapter9OpsDashboardReport(BaseModel):
    """Unified Chapter 9 Ops, Executive Dashboard & 50-Point Audit report."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_account_id: str
    morning_triage_report: Optional[MorningTriageReport] = None
    optimization_cadence_report: Optional[OptimizationCadenceReport] = None
    executive_dashboard_report: Optional[ExecutiveDashboardReport] = None
    panic_handling_report: Optional[PanicHandlingReport] = None
    scorecard_50_report: Optional[Scorecard50Report] = None
    scaling_blocked: bool
    priority_fix_plan: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    passed: bool
    overall_passed: bool
    summary: str


# ---------------------------------------------------------------------------
# Auditor Engine
# ---------------------------------------------------------------------------


class Chapter9OpsDashboardAuditor:
    """Deterministic auditor for Handbook Chapter 9 (Sections 9.1 - 9.5)."""

    def audit_morning_triage(self, inp: MorningTriageInput) -> MorningTriageReport:
        """9.1 Morning 15-Minute Triage SOP audit."""
        issues: list[str] = []
        warnings: list[str] = []

        if inp.payment_failed_or_disabled:
            issues.append(
                "[9.1 Billing] Red banner: Payment Failed or Account Disabled detected."
            )
        if not inp.pixel_capi_active:
            issues.append(
                "[9.1 Pixel] Pixel/CAPI signal inactive in Events Manager."
            )
        if inp.yesterday_total_spend > _ZERO and inp.yesterday_purchases == 0:
            issues.append(
                f"[9.1 Signal Drop] Yesterday purchases dropped to 0 on spend {inp.yesterday_total_spend}."
            )

        yesterday_mer = (
            _q2(inp.yesterday_backend_revenue / inp.yesterday_total_spend)
            if inp.yesterday_total_spend > _ZERO
            else _q2(_ZERO)
        )
        yesterday_amer = (
            _q2(inp.yesterday_new_customer_revenue / inp.yesterday_total_spend)
            if inp.yesterday_total_spend > _ZERO
            else _q2(_ZERO)
        )

        if (
            inp.yesterday_new_customer_revenue > inp.yesterday_backend_revenue
        ):
            issues.append(
                f"[9.1 Revenue Integrity] Yesterday new customer revenue ({inp.yesterday_new_customer_revenue}) "
                f"> backend revenue ({inp.yesterday_backend_revenue})."
            )

        if (
            inp.yesterday_total_spend > _ZERO
            and inp.target_min_mer > _ZERO
            and yesterday_mer < inp.target_min_mer
        ):
            issues.append(
                f"[9.1 MER] Yesterday MER {yesterday_mer}x < target floor {inp.target_min_mer}x."
            )

        for ad in inp.ads:
            if ad.spend_last_3d > ad.spend_last_7d or ad.purchases_last_3d > ad.purchases_last_7d:
                warnings.append(
                    f"[9.1 Telemetry Integrity] {ad.ad_id}: 3d metrics (spend={ad.spend_last_3d}, purch={ad.purchases_last_3d}) "
                    f"exceed 7d metrics (spend={ad.spend_last_7d}, purch={ad.purchases_last_7d})."
                )

        bleeding_ids: list[str] = []
        watchlist_ids: list[str] = []
        if inp.target_cpa <= _ZERO and any(ad.spend_last_3d > _ZERO and ad.purchases_last_3d == 0 for ad in inp.ads):
            warnings.append("[9.1 Target CPA Missing] target_cpa <= 0; bleeding-ad 2x/3x threshold check skipped.")
        elif inp.target_cpa > _ZERO:
            two_x = inp.target_cpa * _TWO
            three_x = inp.target_cpa * _THREE
            for ad in inp.ads:
                if ad.purchases_last_3d == 0 and ad.spend_last_3d >= two_x:
                    severity = "3x+" if ad.spend_last_3d >= three_x else "2x+"
                    if ad.purchases_last_7d == 0:
                        bleeding_ids.append(ad.ad_id)
                        issues.append(
                            f"[9.1 Bleeding Ad] {ad.ad_id} spent {ad.spend_last_3d} ({severity} Target CPA) "
                            "with 0 purchases over 3d and 7d."
                        )
                    else:
                        watchlist_ids.append(ad.ad_id)
                        warnings.append(
                            f"[9.1 Watchlist Ad] {ad.ad_id} spent {ad.spend_last_3d} ({severity} Target CPA) "
                            f"with 0 purchases in 3d (7d purchases={ad.purchases_last_7d}); monitor."
                        )

        runaway = False
        if inp.daily_budget > _ZERO:
            if inp.today_spend_so_far > inp.daily_budget * _RUNAWAY_BUDGET_RATIO:
                runaway = True
                issues.append(
                    f"[9.1 Runaway Spend] Today spend {inp.today_spend_so_far} > 120% of daily budget {inp.daily_budget}."
                )
            elif (
                inp.hours_elapsed_today < _EARLY_DAY_HOURS
                and inp.today_spend_so_far > inp.daily_budget * _EARLY_DAY_SPEND_RATIO
            ):
                runaway = True
                issues.append(
                    f"[9.1 Runaway Pacing] Spend {inp.today_spend_so_far} (>85% of {inp.daily_budget}) "
                    f"in only {inp.hours_elapsed_today}h."
                )

        if inp.unmoderated_negative_or_spam_comments > 0:
            warnings.append(
                f"[9.1 Comment Hygiene] {inp.unmoderated_negative_or_spam_comments} spam/negative comment(s) require moderation."
            )

        if inp.edits_made_today > inp.change_log_entries_today:
            issues.append(
                f"[9.1 Change Log] {inp.edits_made_today} edit(s) made today but only "
                f"{inp.change_log_entries_today} Change Log entry(ies) recorded."
            )

        return MorningTriageReport(
            yesterday_mer=yesterday_mer,
            yesterday_amer=yesterday_amer,
            bleeding_ad_ids=bleeding_ids,
            watchlist_ad_ids=watchlist_ids,
            runaway_spend_detected=runaway,
            passed=len(issues) == 0,
            warnings=warnings,
            issues=issues,
        )

    def audit_optimization_cadence(
        self, inp: OptimizationCadenceInput
    ) -> OptimizationCadenceReport:
        """9.2 Weekly & Monthly Optimization Cadence audit."""
        issues: list[str] = []
        warnings: list[str] = []
        pause_candidates: list[str] = []
        hook_refresh_candidates: list[str] = []
        findings: list[OptimizationCadenceFinding] = []

        if inp.weekly_edit_days_count > _MAX_WEEKLY_EDIT_DAYS:
            issues.append(
                f"[9.2 Over-Optimizing] Edits occurred on {inp.weekly_edit_days_count} days/week "
                f"(> {_MAX_WEEKLY_EDIT_DAYS} max); stick to 2x/week cadence (Mon/Thu) to protect learning."
            )

        if inp.weekly_edit_days_count > 0 and inp.change_log_entries_this_week < inp.weekly_edit_days_count:
            issues.append(
                f"[9.2 Change Log] {inp.weekly_edit_days_count} edit day(s) this week but only "
                f"{inp.change_log_entries_this_week} Change Log entry(ies) recorded."
            )

        if inp.is_monthly_review_due and not inp.monthly_reconciliation_completed:
            issues.append(
                "[9.2 Monthly Routine] 30-day MER/aMER/P&L reconciliation and overlap cleanup overdue."
            )

        for ad in inp.ads:
            codes: list[str] = []
            recs: list[str] = []
            action = "HOLD"

            unprofitable_main = False
            if ad.zone == "SANDBOX":
                weak_signal = (
                    ad.hook_rate_pct < _SANDBOX_MIN_HOOK_PCT
                    or ad.outbound_ctr_pct < _SANDBOX_MIN_CTR_PCT
                )
                if (
                    ad.target_cpa > _ZERO
                    and ad.spend_7d >= ad.target_cpa * _TWO
                    and (ad.purchases_7d == 0 or (ad.purchases_7d == 1 and weak_signal))
                ):
                    codes.append("PAUSE_SANDBOX_LOSER")
                    action = "PAUSE"
                    pause_candidates.append(ad.ad_id)
                    msg = (
                        f"[9.2 Sandbox Kill] {ad.ad_id}: 7d spend {ad.spend_7d} (>= 2x Target CPA) "
                        f"with {ad.purchases_7d} purchase(s)."
                    )
                    issues.append(msg)
                    recs.append(msg)

                if ad.is_winner_in_sandbox and not ad.graduated_with_post_id:
                    codes.append("POST_ID_NOT_PRESERVED")
                    msg = f"[9.2 Graduation] {ad.ad_id}: Sandbox winner must graduate using existing Post ID."
                    issues.append(msg)
                    recs.append(msg)
            else:
                if ad.break_even_cpa > _ZERO:
                    if ad.purchases_7d > 0:
                        cpa_7d = _q2(ad.spend_7d / Decimal(ad.purchases_7d))
                        if cpa_7d > ad.break_even_cpa:
                            unprofitable_main = True
                        if cpa_7d > _q2(ad.break_even_cpa * _MAIN_KILL_CPA_MULTIPLIER):
                            codes.append("PAUSE_MAIN_BLEEDER")
                            action = "PAUSE"
                            pause_candidates.append(ad.ad_id)
                            msg = (
                                f"[9.2 Main Kill] {ad.ad_id}: 7d CPA {cpa_7d} exceeds Break-Even CPA "
                                f"{ad.break_even_cpa} by >25%."
                            )
                            issues.append(msg)
                            recs.append(msg)
                    elif ad.spend_7d >= ad.break_even_cpa * _TWO:
                        codes.append("PAUSE_MAIN_BLEEDER")
                        action = "PAUSE"
                        pause_candidates.append(ad.ad_id)
                        msg = (
                            f"[9.2 Main Kill] {ad.ad_id}: 7d spend {ad.spend_7d} (>= 2x Break-Even CPA) "
                            "with 0 purchases."
                        )
                        issues.append(msg)
                        recs.append(msg)

            if ad.frequency_7d >= _FREQUENCY_HOOK_REFRESH_THRESHOLD:
                codes.append("NEW_HOOK_BRIEF_NEEDED")
                hook_refresh_candidates.append(ad.ad_id)
                warnings.append(
                    f"[9.2 Frequency Fatigue] {ad.ad_id}: 7d Frequency {ad.frequency_7d} >= 2.80; brief new hook."
                )
                recs.append("Brief new opening hook for fatigued creative.")

            if ad.proposed_budget_increase_pct is not None and ad.proposed_budget_increase_pct > _ZERO:
                non_midnight = (
                    ad.proposed_budget_change_hour_local is not None
                    and ad.proposed_budget_change_hour_local != 0
                )
                if non_midnight:
                    codes.append("BUDGET_CHANGE_NOT_AT_MIDNIGHT")
                    warnings.append(
                        f"[9.2 Midnight Rule] {ad.ad_id}: budget change scheduled at hour "
                        f"{ad.proposed_budget_change_hour_local}:00 instead of 00:00."
                    )

                if action == "PAUSE":
                    codes.append("CANNOT_SCALE_PAUSE_CANDIDATE")
                    msg = (
                        f"[9.2 Scale Conflict] {ad.ad_id}: flagged for PAUSE; cannot scale budget by "
                        f"{ad.proposed_budget_increase_pct}%."
                    )
                    issues.append(msg)
                    recs.append(msg)
                elif unprofitable_main:
                    codes.append("UNPROFITABLE_CPA_CANNOT_SCALE")
                    msg = f"[9.2 Scale Gate] {ad.ad_id}: 7d CPA exceeds Break-Even CPA {ad.break_even_cpa}; cannot scale."
                    issues.append(msg)
                    recs.append(msg)
                elif ad.consecutive_profitable_days < 3:
                    codes.append("INSUFFICIENT_PROFITABLE_DAYS")
                    msg = (
                        f"[9.2 Scale Gate] {ad.ad_id}: {ad.consecutive_profitable_days} consecutive profitable days "
                        "(< 3 required before scaling)."
                    )
                    issues.append(msg)
                    recs.append(msg)
                elif ad.proposed_budget_increase_pct > _MAX_SCALE_INCREASE_PCT:
                    codes.append("SCALE_EXCEEDS_20PCT_RULE")
                    msg = (
                        f"[9.2 Scale Rule] {ad.ad_id}: proposed increase {ad.proposed_budget_increase_pct}% > 20% limit."
                    )
                    issues.append(msg)
                    recs.append(msg)
                elif "POST_ID_NOT_PRESERVED" not in codes and not non_midnight:
                    action = "SCALE_20PCT"

            findings.append(
                OptimizationCadenceFinding(
                    ad_id=ad.ad_id,
                    zone=ad.zone,
                    action=action,
                    codes=codes,
                    recommendation=" ".join(recs) if recs else "Maintain current cadence.",
                )
            )

        return OptimizationCadenceReport(
            ads_evaluated=len(inp.ads),
            pause_candidates=pause_candidates,
            hook_refresh_candidates=hook_refresh_candidates,
            findings=findings,
            passed=len(issues) == 0,
            warnings=warnings,
            issues=issues,
        )

    def audit_executive_dashboard(
        self, inp: ExecutiveDashboardInput
    ) -> ExecutiveDashboardReport:
        """9.3 Client Executive Dashboard setup verification."""
        issues: list[str] = []
        warnings: list[str] = []

        present_cols = {_norm_lower(col) for col in inp.ads_manager_preset_columns}
        missing_cols = sorted(_REQUIRED_EXEC_COLUMNS - present_cols)
        if missing_cols:
            issues.append(
                f"[9.3 Executive Preset] Missing {len(missing_cols)} required Ads Manager column(s): "
                + ", ".join(missing_cols)
            )

        blocks = (
            inp.has_top_kpi_cards,
            inp.has_spend_vs_revenue_trend_chart,
            inp.has_top5_winning_creatives_thumbnails,
            inp.has_weekly_action_notes_3lines,
        )
        looker_blocks_present = sum(1 for b in blocks if b)
        if looker_blocks_present < 4:
            issues.append(
                f"[9.3 Looker Studio] Only {looker_blocks_present}/4 required executive dashboard blocks configured."
            )

        if not inp.date_range_comparison_on:
            warnings.append("[9.3 Dashboard] Date Range Comparison is OFF.")
        if not inp.currency_matches_store:
            issues.append("[9.3 Dashboard] Dashboard currency does not match store currency.")
        if not inp.connector_sync_healthy:
            issues.append("[9.3 Dashboard] Data connector sync is unhealthy/stale.")

        return ExecutiveDashboardReport(
            missing_preset_columns=missing_cols,
            looker_blocks_present=looker_blocks_present,
            passed=len(issues) == 0,
            warnings=warnings,
            issues=issues,
        )

    def evaluate_panic_handling(self, inp: PanicHandlingInput) -> PanicHandlingReport:
        """9.4 Client Panic Handling Protocol (5-Min Diagnostic + 7d Rolling ROAS)."""
        issues: list[str] = []
        warnings: list[str] = []

        if not inp.website_and_checkout_live or not inp.events_manager_atc_vc_flowing:
            issues.append(
                "[9.4 Outage] Website checkout down or Events Manager ViewContent/ATC stopped."
            )
            return PanicHandlingReport(
                verdict="REAL_OUTAGE_INTERVENE",
                recommend_pause_now=True,
                pro_response_summary=(
                    "Immediate intervention required: website checkout or Events Manager tracking is down. "
                    "Pausing/protecting spend until checkout and pixel/CAPI signals recover."
                ),
                passed=False,
                warnings=warnings,
                issues=issues,
            )

        cpm_spiked = (
            inp.avg_7d_cpm > _ZERO
            and inp.today_cpm > _q2(inp.avg_7d_cpm * _PANIC_METRIC_SPIKE_RATIO)
        )
        ctr_collapsed = (
            inp.avg_7d_outbound_ctr_pct > _ZERO
            and inp.today_outbound_ctr_pct < _q2(inp.avg_7d_outbound_ctr_pct * _PANIC_CTR_DROP_RATIO)
        )
        cpc_spiked = (
            inp.avg_7d_cpc > _ZERO
            and inp.today_cpc > _q2(inp.avg_7d_cpc * _PANIC_METRIC_SPIKE_RATIO)
        )

        if not inp.automated_stop_loss_active:
            warnings.append(
                "[9.4 Stop-Loss] Automated Stop-Loss guardrail is inactive; enable protection rule."
            )

        if cpm_spiked or ctr_collapsed or cpc_spiked:
            issues.append(
                "[9.4 Metric Anomaly] Intraday CPM/CTR/CPC deviated >50% from 7-day baseline; investigate delivery."
            )
            return PanicHandlingReport(
                verdict="METRIC_ANOMALY_INVESTIGATE",
                recommend_pause_now=False,
                pro_response_summary=(
                    "Site and tracking are live, but intraday CPM/CTR/CPC deviated sharply from the 7-day average. "
                    "Investigating auction/creative delivery before making any irreversible changes."
                ),
                passed=False,
                warnings=warnings,
                issues=issues,
            )

        if inp.rolling_7d_roas < inp.target_roas or (inp.rolling_7d_roas == _ZERO and inp.target_roas == _ZERO):
            issues.append(
                f"[9.4 7d Rolling ROAS] 7-day rolling ROAS {inp.rolling_7d_roas}x < target {inp.target_roas}x (or 0.00 target/ROAS)."
            )
            return PanicHandlingReport(
                verdict="ROLLING_7D_UNDERPERFORMING_REVIEW",
                recommend_pause_now=False,
                pro_response_summary=(
                    f"7-day rolling ROAS ({inp.rolling_7d_roas}x) is below target ({inp.target_roas}x); "
                    "schedule structured optimization review rather than reactive mid-day panic pause."
                ),
                passed=False,
                warnings=warnings,
                issues=issues,
            )

        if inp.client_requested_emergency_pause:
            warnings.append(
                "[9.4 Micro-Management Guard] Rejected emotional mid-day pause; 7-day rolling ROAS is healthy."
            )

        return PanicHandlingReport(
            verdict="CALM_CLIENT_HOLD_STEADY",
            recommend_pause_now=False,
            pro_response_summary=(
                f"Website checkout and Events Manager tracking are 100% healthy, and intraday CTR ({inp.today_outbound_ctr_pct}%) "
                f"and CPM ({inp.today_cpm}) align with the 7-day average. Daily variance and attribution lag are normal; "
                f"7-day rolling ROAS is {inp.rolling_7d_roas}x (above {inp.target_roas}x target). "
                "Do not pause mid-day and break learning; Automated Stop-Loss guardrails remain active."
            ),
            passed=True,
            warnings=warnings,
            issues=issues,
        )

    def audit_50_point_scorecard(self, inp: Scorecard50Input) -> Scorecard50Report:
        """9.5 50-Point Master Account Audit Scorecard (100 marks total)."""
        issues: list[str] = []
        warnings: list[str] = []

        unknown_ids = sorted(pid for pid in inp.point_results if pid not in _SCORECARD_CATALOG)
        if unknown_ids:
            warnings.append(f"[9.5 Scorecard] Ignored unknown point IDs: {unknown_ids}")
        missing_ids = [pid for pid in range(1, 51) if pid not in inp.point_results]
        if missing_ids:
            warnings.append(
                f"[9.5 Scorecard] {len(missing_ids)} point ID(s) omitted from input and defaulted to False."
            )

        cat_passed: dict[str, int] = {cat: 0 for cat in _CATEGORY_ORDER}
        cat_failed_ids: dict[str, list[int]] = {cat: [] for cat in _CATEGORY_ORDER}
        all_failed_ids: list[int] = []

        for pid in range(1, 51):
            cat, desc = _SCORECARD_CATALOG[pid]
            if inp.point_results.get(pid, False):
                cat_passed[cat] += 1
            else:
                cat_failed_ids[cat].append(pid)
                all_failed_ids.append(pid)
                issues.append(f"[9.5 Point {pid:02d}] Failed ({cat}): {desc}")

        category_scores: list[ScorecardCategoryScore] = []
        total_passed_points = 0
        for cat in _CATEGORY_ORDER:
            passed_cnt = cat_passed[cat]
            total_passed_points += passed_cnt
            category_scores.append(
                ScorecardCategoryScore(
                    category=cat,
                    passed_points=passed_cnt,
                    total_points=10,
                    score=_q2(Decimal(passed_cnt) * _POINTS_PER_ITEM),
                    max_score=_q2(Decimal("20")),
                    failed_point_ids=cat_failed_ids[cat],
                )
            )

        total_score = _q2(Decimal(total_passed_points) * _POINTS_PER_ITEM)
        max_score = _q2(_HUNDRED)

        if total_score <= _CRITICAL_MAX_SCORE:
            tier: Literal["CRITICAL", "GROWTH_READY", "ELITE"] = "CRITICAL"
            issues.insert(
                0,
                f"[9.5 Scorecard CRITICAL] Total score {total_score}/100 (<= 49); "
                "fix CAPI, consolidation, and funnel hygiene before scaling.",
            )
        elif total_score <= _GROWTH_READY_MAX_SCORE:
            tier = "GROWTH_READY"
        else:
            tier = "ELITE"

        return Scorecard50Report(
            total_score=total_score,
            max_score=max_score,
            tier=tier,
            category_scores=category_scores,
            failed_point_ids=all_failed_ids,
            passed=tier == "ELITE",
            warnings=warnings,
            issues=issues,
        )

    def run_audit(self, inp: Chapter9OpsDashboardInput) -> Chapter9OpsDashboardReport:
        """Execute all provided Chapter 9 sub-audits and compute unified ops verdict."""
        triage_rep = (
            self.audit_morning_triage(inp.morning_triage)
            if inp.morning_triage is not None
            else None
        )
        cadence_rep = (
            self.audit_optimization_cadence(inp.optimization_cadence)
            if inp.optimization_cadence is not None
            else None
        )
        dash_rep = (
            self.audit_executive_dashboard(inp.executive_dashboard)
            if inp.executive_dashboard is not None
            else None
        )
        panic_rep = (
            self.evaluate_panic_handling(inp.panic_handling)
            if inp.panic_handling is not None
            else None
        )
        score_rep = (
            self.audit_50_point_scorecard(inp.scorecard_50)
            if inp.scorecard_50 is not None
            else None
        )

        sub_reports = [
            r for r in (triage_rep, cadence_rep, dash_rep, panic_rep, score_rep) if r is not None
        ]
        if not sub_reports:
            return Chapter9OpsDashboardReport(
                ad_account_id=inp.ad_account_id,
                scaling_blocked=False,
                priority_fix_plan=[],
                warnings=["No Chapter 9 ops/dashboard/audit telemetry sections provided."],
                passed=True,
                overall_passed=True,
                summary="Chapter 9: No ops/dashboard/audit telemetry provided.",
            )

        all_warnings: list[str] = []
        priority_fix_plan: list[str] = []
        for rep in sub_reports:
            all_warnings.extend(rep.warnings)
            priority_fix_plan.extend(rep.issues)

        scaling_blocked = bool(
            (triage_rep is not None and (triage_rep.runaway_spend_detected or not triage_rep.passed))
            or (cadence_rep is not None and not cadence_rep.passed)
            or (dash_rep is not None and not dash_rep.passed)
            or (panic_rep is not None and not panic_rep.passed)
            or (score_rep is not None and score_rep.tier == "CRITICAL")
        )
        overall_passed = all(rep.passed for rep in sub_reports)

        summary = (
            f"Chapter 9 Ops & Audit ({inp.ad_account_id or 'account'}): "
            f"{'PASSED' if overall_passed else f'FAILED ({len(priority_fix_plan)} issue(s))'}, "
            f"scaling_blocked={scaling_blocked}, {len(all_warnings)} warning(s)."
        )

        return Chapter9OpsDashboardReport(
            ad_account_id=inp.ad_account_id,
            morning_triage_report=triage_rep,
            optimization_cadence_report=cadence_rep,
            executive_dashboard_report=dash_rep,
            panic_handling_report=panic_rep,
            scorecard_50_report=score_rep,
            scaling_blocked=scaling_blocked,
            priority_fix_plan=priority_fix_plan,
            warnings=all_warnings,
            passed=overall_passed,
            overall_passed=overall_passed,
            summary=summary,
        )

    def audit(self, inp: Chapter9OpsDashboardInput) -> Chapter9OpsDashboardReport:
        """Alias for run_audit matching Chapters 5-8 convention."""
        return self.run_audit(inp)
