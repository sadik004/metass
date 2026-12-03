from __future__ import annotations

import json
from decimal import Decimal, ROUND_HALF_UP
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


Severity = Literal["critical", "high", "medium", "low"]
BidStrategyMode = Literal[
    "HIGHEST_VOLUME",
    "HIGHEST_VALUE",
    "COST_PER_RESULT_GOAL",
    "ROAS_GOAL",
    "BID_CAP",
]
BudgetType = Literal["DAILY", "LIFETIME"]
DeliveryType = Literal["STANDARD", "ACCELERATED"]
PacingHealth = Literal[
    "healthy_standard",
    "normal_high_opportunity_flex",
    "daily_flex_exceeded",
    "midnight_spike_burnout",
    "under_delivering",
    "weekly_cap_or_asl_risk",
]

_ZERO = Decimal("0")
_ONE = Decimal("1")
_SEVEN = Decimal("7")
_EIGHT = Decimal("8")
_HUNDRED = Decimal("100")
_Q2 = Decimal("0.01")
_Q4 = Decimal("0.0001")

_GOAL_BASED_STRATEGIES = frozenset({"COST_PER_RESULT_GOAL", "ROAS_GOAL"})
_VALID_VALUE_RULE_DIMENSIONS = frozenset(
    {"age", "gender", "location", "device", "placement", "conversion_location"}
)


def _q2(val: Decimal) -> Decimal:
    return val.quantize(_Q2, rounding=ROUND_HALF_UP)


def _pct(numerator: Decimal, denominator: Decimal) -> Decimal:
    if denominator <= _ZERO:
        return Decimal("0.00")
    return _q2((numerator / denominator) * _HUNDRED)


class BidStrategyInput(BaseModel):
    model_config = ConfigDict(frozen=True)

    adset_id: str
    bid_strategy: BidStrategyMode = "HIGHEST_VOLUME"
    daily_budget: Decimal = Field(gt=Decimal("0"), allow_inf_nan=False)
    actual_daily_spend: Decimal = Field(ge=Decimal("0"), allow_inf_nan=False)
    conversions_7d: int = Field(ge=0)
    days_since_last_bid_edit: int = Field(default=7, ge=0)
    recent_avg_cpa: Decimal | None = Field(default=None, gt=Decimal("0"), allow_inf_nan=False)
    break_even_cpa: Decimal | None = Field(default=None, gt=Decimal("0"), allow_inf_nan=False)
    cost_goal_or_bid_cap: Decimal | None = Field(default=None, gt=Decimal("0"), allow_inf_nan=False)
    roas_goal: Decimal | None = Field(default=None, gt=Decimal("0"), allow_inf_nan=False)
    recent_avg_roas: Decimal | None = Field(default=None, ge=Decimal("0"), allow_inf_nan=False)
    break_even_roas: Decimal | None = Field(default=None, gt=Decimal("0"), allow_inf_nan=False)
    is_bid_limited_flag: bool = False
    is_cbo_campaign: bool = True


class ValueRuleItem(BaseModel):
    model_config = ConfigDict(frozen=True)

    rule_name: str
    dimensions: list[str] = Field(default_factory=list)
    adjustment_pct: Decimal = Field(allow_inf_nan=False)


class ValueRulesInput(BaseModel):
    model_config = ConfigDict(frozen=True)

    campaign_id: str
    rules: list[ValueRuleItem] = Field(default_factory=list)
    weekly_purchases: int = Field(default=0, ge=0)
    segment_roas_variance_pct: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"), allow_inf_nan=False)
    is_special_ad_category: bool = False
    base_cost_cap_or_cpa: Decimal | None = Field(default=None, gt=Decimal("0"), allow_inf_nan=False)
    break_even_cpa: Decimal | None = Field(default=None, gt=Decimal("0"), allow_inf_nan=False)


class PacingMidnightInput(BaseModel):
    model_config = ConfigDict(frozen=True)

    adset_id: str
    budget_type: BudgetType = "DAILY"
    delivery_type: DeliveryType = "STANDARD"
    daily_budget: Decimal = Field(gt=Decimal("0"), allow_inf_nan=False)
    today_spend: Decimal = Field(ge=Decimal("0"), allow_inf_nan=False)
    first_4h_midnight_spend: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"), allow_inf_nan=False)
    week_sun_sat_spend: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"), allow_inf_nan=False)
    adset_budget_sharing_enabled: bool = False
    mid_week_budget_edited: bool = False
    account_spending_limit: Decimal | None = Field(default=None, gt=Decimal("0"), allow_inf_nan=False)
    account_spend_towards_asl: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"), allow_inf_nan=False)


class BudgetScheduleAuditInput(BaseModel):
    model_config = ConfigDict(frozen=True)

    target_object_id: str
    budget_type: BudgetType = "DAILY"
    base_daily_budget: Decimal = Field(gt=Decimal("0"), allow_inf_nan=False)
    peak_budget_multiplier: Decimal = Field(gt=Decimal("0"), allow_inf_nan=False)
    duration_hours: int = Field(ge=0)
    total_scheduled_periods: int = Field(default=1, ge=0)
    has_roas_or_cost_floor: bool = True


class Chapter4BiddingPacingInput(BaseModel):
    model_config = ConfigDict(frozen=True)

    ad_account_id: str
    bid_strategy: BidStrategyInput
    value_rules: ValueRulesInput | None = None
    pacing_midnight: PacingMidnightInput
    budget_schedule: BudgetScheduleAuditInput | None = None


class BiddingPacingFinding(BaseModel):
    model_config = ConfigDict(frozen=True)

    code: str
    severity: Severity
    detail: str
    fix_action: str


class BidStrategyAuditResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    adset_id: str
    bid_strategy: BidStrategyMode
    budget_utilization_pct: Decimal
    recommended_starting_cost_goal: Decimal | None = None
    passed: bool
    findings: list[BiddingPacingFinding] = Field(default_factory=list)
    fix_snippet: str


class ValueRulesAuditResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    campaign_id: str
    rule_count: int
    max_effective_segment_cpa: Decimal | None = None
    passed: bool
    findings: list[BiddingPacingFinding] = Field(default_factory=list)
    fix_snippet: str


class PacingMidnightAuditResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    adset_id: str
    daily_spend_ratio_pct: Decimal
    allowed_daily_flex_cap_pct: Decimal
    first_4h_burn_pct: Decimal
    weekly_cap_utilization_pct: Decimal
    asl_utilization_pct: Decimal | None = None
    pacing_health: PacingHealth
    passed: bool
    findings: list[BiddingPacingFinding] = Field(default_factory=list)
    fix_snippet: str


class BudgetScheduleAuditResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    target_object_id: str
    peak_daily_budget: Decimal
    passed: bool
    findings: list[BiddingPacingFinding] = Field(default_factory=list)
    fix_snippet: str


class Chapter4BiddingPacingAuditReport(BaseModel):
    model_config = ConfigDict(frozen=True)

    ad_account_id: str
    bid_strategy: BidStrategyAuditResult
    value_rules: ValueRulesAuditResult | None = None
    pacing_midnight: PacingMidnightAuditResult
    budget_schedule: BudgetScheduleAuditResult | None = None
    overall_passed: bool
    priority_fix_plan: list[str] = Field(default_factory=list)


class Chapter4BiddingPacingAuditor:
    """Audits Ch 4 (4.1-4.5): Meta v27.0 Bid Strategies, Value Rules, Probabilistic Pacing & Midnight Spikes."""

    def __init__(
        self,
        *,
        under_delivery_threshold_pct: Decimal = Decimal("70.00"),
        midnight_4h_spike_threshold_pct: Decimal = Decimal("40.00"),
        asl_warning_threshold_pct: Decimal = Decimal("90.00"),
        min_value_rule_roas_variance_pct: Decimal = Decimal("20.00"),
    ) -> None:
        self._under_delivery_threshold_pct = under_delivery_threshold_pct
        self._midnight_4h_spike_threshold_pct = midnight_4h_spike_threshold_pct
        self._asl_warning_threshold_pct = asl_warning_threshold_pct
        self._min_value_rule_roas_variance_pct = min_value_rule_roas_variance_pct

    def audit_bid_strategy(self, inp: BidStrategyInput) -> BidStrategyAuditResult:
        util_pct = _pct(inp.actual_daily_spend, inp.daily_budget)
        raw_rec_goal = (
            _q2(inp.recent_avg_cpa * Decimal("1.15"))
            if inp.recent_avg_cpa is not None
            else None
        )
        rec_cost_goal = (
            min(raw_rec_goal, inp.break_even_cpa)
            if (raw_rec_goal is not None and inp.break_even_cpa is not None)
            else raw_rec_goal
        )
        findings: list[BiddingPacingFinding] = []

        if (
            inp.bid_strategy == "HIGHEST_VOLUME"
            and inp.recent_avg_cpa is not None
            and inp.break_even_cpa is not None
            and inp.recent_avg_cpa > inp.break_even_cpa
        ):
            bleed = _q2(inp.recent_avg_cpa - inp.break_even_cpa)
            overrun_pct = _pct(bleed, inp.break_even_cpa)
            sev: Severity = "critical" if overrun_pct >= Decimal("25.00") else "high"
            findings.append(
                BiddingPacingFinding(
                    code="HIGHEST_VOLUME_CPA_RUNAWAY",
                    severity=sev,
                    detail=(
                        f"HIGHEST_VOLUME avg CPA ({inp.recent_avg_cpa}) exceeds break-even CPA "
                        f"({inp.break_even_cpa}) by {bleed}/order (+{overrun_pct}%) at {util_pct}% spend."
                    ),
                    fix_action=(
                        f"Audit creative/LP conversion drop first; once >=50 conv/7d, test "
                        f"COST_PER_RESULT_GOAL <= {inp.break_even_cpa} to halt margin bleed."
                    ),
                )
            )

        if inp.bid_strategy == "BID_CAP" and (
            inp.is_bid_limited_flag or util_pct < self._under_delivery_threshold_pct
        ):
            findings.append(
                BiddingPacingFinding(
                    code="BID_CAP_CHOKING_DELIVERY",
                    severity="critical",
                    detail=(
                        f"Ad set {inp.adset_id} on BID_CAP is Bid Limited / under-delivering "
                        f"at {util_pct}% of daily budget."
                    ),
                    fix_action="Raise Bid Cap in 10%-15% steps, switch to COST_PER_RESULT_GOAL, or broaden audience.",
                )
            )

        if inp.bid_strategy in _GOAL_BASED_STRATEGIES and inp.conversions_7d < 50:
            findings.append(
                BiddingPacingFinding(
                    code="GOAL_BIDDING_INSUFFICIENT_VOLUME",
                    severity="high",
                    detail=(
                        f"{inp.bid_strategy} requires 50-100+ weekly conversions for stable weekly averaging "
                        f"(observed {inp.conversions_7d}/7d)."
                    ),
                    fix_action="Start on HIGHEST_VOLUME (or consolidate ad sets) until hitting >=50 conversions/7d.",
                )
            )

        if inp.bid_strategy == "COST_PER_RESULT_GOAL":
            if inp.cost_goal_or_bid_cap is None:
                findings.append(
                    BiddingPacingFinding(
                        code="MISSING_COST_PER_RESULT_TARGET",
                        severity="critical",
                        detail="COST_PER_RESULT_GOAL selected without a cost_goal_or_bid_cap value.",
                        fix_action="Set Cost Per Result Goal to break-even CPA or 10%-20% above recent 7d average CPA.",
                    )
                )
            else:
                if inp.break_even_cpa is not None and inp.cost_goal_or_bid_cap > inp.break_even_cpa:
                    findings.append(
                        BiddingPacingFinding(
                            code="COST_GOAL_ABOVE_BREAK_EVEN_CPA",
                            severity="high",
                            detail=(
                                f"Cost Per Result Goal ({inp.cost_goal_or_bid_cap}) exceeds "
                                f"break-even CPA ({inp.break_even_cpa})."
                            ),
                            fix_action=f"Lower Cost Per Result Goal to <= {inp.break_even_cpa} or lift AOV/CM2.",
                        )
                    )
                if (
                    inp.recent_avg_cpa is not None
                    and inp.cost_goal_or_bid_cap < _q2(inp.recent_avg_cpa * Decimal("0.85"))
                    and util_pct < self._under_delivery_threshold_pct
                ):
                    findings.append(
                        BiddingPacingFinding(
                            code="COST_GOAL_BELOW_MARKET_UNDERSPEND",
                            severity="high",
                            detail=(
                                f"Cost goal ({inp.cost_goal_or_bid_cap}) is >15% below recent CPA "
                                f"({inp.recent_avg_cpa}), causing {util_pct}% spend utilization."
                            ),
                            fix_action=f"Set starting Cost Per Result Goal near {rec_cost_goal} (+10%-20% above avg CPA) and step down weekly.",
                        )
                    )

        if inp.bid_strategy == "BID_CAP" and inp.cost_goal_or_bid_cap is None:
            findings.append(
                BiddingPacingFinding(
                    code="MISSING_BID_CAP_AMOUNT",
                    severity="critical",
                    detail="BID_CAP selected without a numeric cost_goal_or_bid_cap ceiling.",
                    fix_action="Set explicit Bid Cap (e.g., 1.2x-1.5x break-even CPA) or switch to HIGHEST_VOLUME.",
                )
            )

        if inp.bid_strategy == "ROAS_GOAL":
            if inp.roas_goal is None:
                findings.append(
                    BiddingPacingFinding(
                        code="MISSING_ROAS_GOAL_FLOOR",
                        severity="critical",
                        detail="ROAS_GOAL selected without a numeric roas_goal floor.",
                        fix_action="Set roas_goal >= break-even ROAS (1 / gross_margin_ratio).",
                    )
                )
            else:
                if inp.break_even_roas is not None and inp.roas_goal < inp.break_even_roas:
                    findings.append(
                        BiddingPacingFinding(
                            code="ROAS_GOAL_BELOW_BREAK_EVEN",
                            severity="high",
                            detail=f"ROAS goal ({inp.roas_goal}) is below break-even ROAS ({inp.break_even_roas}).",
                            fix_action=f"Raise ROAS goal floor to at least {inp.break_even_roas} to protect CM2.",
                        )
                    )
                if (
                    inp.recent_avg_roas is not None
                    and inp.recent_avg_roas > _ZERO
                    and inp.roas_goal > _q2(inp.recent_avg_roas * Decimal("1.25"))
                    and util_pct < self._under_delivery_threshold_pct
                ):
                    findings.append(
                        BiddingPacingFinding(
                            code="ROAS_GOAL_UNREALISTIC_UNDERSPEND",
                            severity="high",
                            detail=(
                                f"ROAS goal ({inp.roas_goal}) is >25% above recent ROAS ({inp.recent_avg_roas}), "
                                f"stalling spend at {util_pct}%."
                            ),
                            fix_action="Lower ROAS goal closer to recent realized ROAS (remember ROAS_GOAL campaigns cannot switch strategy later).",
                        )
                    )

        if inp.bid_strategy in _GOAL_BASED_STRATEGIES and inp.days_since_last_bid_edit < 7:
            findings.append(
                BiddingPacingFinding(
                    code="PREMATURE_BID_GOAL_EVALUATION",
                    severity="medium",
                    detail=(
                        f"Only {inp.days_since_last_bid_edit} day(s) since last bid change; "
                        "goal-based strategies optimize on 7-day rolling averages (min 3d on iOS)."
                    ),
                    fix_action="Wait at least 7 full days before modifying Cost Per Result Goal or ROAS Goal.",
                )
            )

        fix_snippet = json.dumps(
            {
                "bid_strategy_audit": {
                    "adset_id": inp.adset_id,
                    "strategy": inp.bid_strategy,
                    "budget_utilization_pct": str(util_pct),
                    "recommended_starting_cost_goal": str(rec_cost_goal) if rec_cost_goal is not None else None,
                }
            },
            indent=2,
        )
        passed = not any(f.severity in ("critical", "high") for f in findings)
        return BidStrategyAuditResult(
            adset_id=inp.adset_id,
            bid_strategy=inp.bid_strategy,
            budget_utilization_pct=util_pct,
            recommended_starting_cost_goal=rec_cost_goal,
            passed=passed,
            findings=findings,
            fix_snippet=fix_snippet,
        )

    def audit_value_rules(self, inp: ValueRulesInput) -> ValueRulesAuditResult:
        findings: list[BiddingPacingFinding] = []
        rule_count = len(inp.rules)

        if inp.is_special_ad_category and rule_count > 0:
            findings.append(
                BiddingPacingFinding(
                    code="VALUE_RULES_FORBIDDEN_SPECIAL_AD_CATEGORY",
                    severity="critical",
                    detail="Value Rules are not permitted on Special Ad Category campaigns.",
                    fix_action="Remove all Value Rules from Special Ad Category campaigns immediately.",
                )
            )
        if rule_count > 10:
            findings.append(
                BiddingPacingFinding(
                    code="VALUE_RULES_EXCEED_10_LIMIT",
                    severity="critical",
                    detail=f"Campaign {inp.campaign_id} defines {rule_count} Value Rules (Meta max is 10 per campaign).",
                    fix_action="Consolidate to <=10 highest-impact Value Rules prioritizing bid decreases on low-LTV segments.",
                )
            )

        max_pos_adj = _ZERO
        for rule in inp.rules:
            if len(rule.dimensions) == 0 or len(rule.dimensions) > 2:
                findings.append(
                    BiddingPacingFinding(
                        code="VALUE_RULE_CRITERIA_LIMIT",
                        severity="critical",
                        detail=f"Rule '{rule.rule_name}' has {len(rule.dimensions)} criteria (Meta allows 1-2 per rule).",
                        fix_action="Limit each Value Rule to 1 or 2 supported dimensions.",
                    )
                )
            invalid_dims = [
                d for d in rule.dimensions if d.strip().lower() not in _VALID_VALUE_RULE_DIMENSIONS
            ]
            if invalid_dims:
                findings.append(
                    BiddingPacingFinding(
                        code="VALUE_RULE_INVALID_DIMENSION",
                        severity="high",
                        detail=f"Rule '{rule.rule_name}' uses unsupported dimension(s): {', '.join(invalid_dims)}.",
                        fix_action="Use only age, gender, location, device, placement, or conversion_location.",
                    )
                )
            if rule.adjustment_pct < Decimal("-90.00") or rule.adjustment_pct > Decimal("200.00"):
                findings.append(
                    BiddingPacingFinding(
                        code="VALUE_RULE_MULTIPLIER_OUT_OF_BOUNDS",
                        severity="critical",
                        detail=(
                            f"Rule '{rule.rule_name}' adjustment {rule.adjustment_pct}% is outside "
                            "Meta's [-90%, +200%] Value Rules range."
                        ),
                        fix_action="Clamp Value Rule bid adjustments within -90% to +200% (use account_controls for 100% Audience Network block).",
                    )
                )
            if rule.adjustment_pct > max_pos_adj:
                max_pos_adj = rule.adjustment_pct

        if rule_count > 0 and inp.weekly_purchases < 50:
            findings.append(
                BiddingPacingFinding(
                    code="VALUE_RULES_INSUFFICIENT_PURCHASE_VOLUME",
                    severity="high",
                    detail=f"Only {inp.weekly_purchases} weekly purchases (<50 prerequisite for Value Rules).",
                    fix_action="Disable Value Rules until ad set reaches >=50 purchases/7d so GEM can estimate segment eAR.",
                )
            )
        if rule_count > 0 and inp.segment_roas_variance_pct < self._min_value_rule_roas_variance_pct:
            findings.append(
                BiddingPacingFinding(
                    code="VALUE_RULES_LOW_SEGMENT_VARIANCE",
                    severity="medium",
                    detail=(
                        f"Segment ROAS variance is {inp.segment_roas_variance_pct}% "
                        f"(<{self._min_value_rule_roas_variance_pct}%); Value Rules add noise without lift."
                    ),
                    fix_action="Remove unnecessary Value Rules and let Advantage+ allocate freely.",
                )
            )

        max_eff_cpa: Decimal | None = None
        if inp.base_cost_cap_or_cpa is not None and max_pos_adj > _ZERO:
            multiplier = _ONE + (max_pos_adj / _HUNDRED)
            max_eff_cpa = _q2(inp.base_cost_cap_or_cpa * multiplier)
            if inp.break_even_cpa is not None and max_eff_cpa > inp.break_even_cpa:
                findings.append(
                    BiddingPacingFinding(
                        code="VALUE_RULE_STACKED_CPA_BREACH",
                        severity="critical",
                        detail=(
                            f"Positive Value Rule (+{max_pos_adj}%) stacks base CPA {inp.base_cost_cap_or_cpa} "
                            f"to effective {max_eff_cpa}, breaching break-even CPA ({inp.break_even_cpa})."
                        ),
                        fix_action="Favor negative bid adjustments (-20% to -90%) on weak segments instead of inflating positive caps past break-even.",
                    )
                )

        fix_snippet = json.dumps(
            {
                "value_rules_guardrails": {
                    "campaign_id": inp.campaign_id,
                    "allowed_adjustment_range_pct": ["-90.00", "200.00"],
                    "max_rules_per_campaign": 10,
                    "max_effective_segment_cpa": str(max_eff_cpa) if max_eff_cpa is not None else None,
                }
            },
            indent=2,
        )
        passed = not any(f.severity in ("critical", "high") for f in findings)
        return ValueRulesAuditResult(
            campaign_id=inp.campaign_id,
            rule_count=rule_count,
            max_effective_segment_cpa=max_eff_cpa,
            passed=passed,
            findings=findings,
            fix_snippet=fix_snippet,
        )

    def audit_pacing_and_midnight_spike(self, inp: PacingMidnightInput) -> PacingMidnightAuditResult:
        allowed_flex = Decimal("210.00") if inp.adset_budget_sharing_enabled else Decimal("175.00")
        daily_ratio = _pct(inp.today_spend, inp.daily_budget)
        first_4h_burn = _pct(inp.first_4h_midnight_spend, inp.daily_budget)
        weekly_cap = _q2(inp.daily_budget * _SEVEN)
        weekly_util = _pct(inp.week_sun_sat_spend, weekly_cap)
        asl_util = (
            _pct(inp.account_spend_towards_asl, inp.account_spending_limit)
            if inp.account_spending_limit is not None
            else None
        )
        findings: list[BiddingPacingFinding] = []

        if inp.delivery_type == "ACCELERATED":
            findings.append(
                BiddingPacingFinding(
                    code="ACCELERATED_DELIVERY_BURNOUT",
                    severity="critical",
                    detail=f"Ad set {inp.adset_id} uses ACCELERATED delivery, which can exhaust daily budget in <1 hour at inflated CPMs.",
                    fix_action="Switch delivery_type to STANDARD probabilistic pacing unless running a short flash-sale bid cap.",
                )
            )

        midnight_spike = first_4h_burn >= self._midnight_4h_spike_threshold_pct
        if midnight_spike:
            findings.append(
                BiddingPacingFinding(
                    code="MIDNIGHT_PACING_SPEND_SPIKE",
                    severity="high",
                    detail=(
                        f"{first_4h_burn}% of daily budget burned in first 4 hours (00:00-04:00 account TZ), "
                        f"exceeding {self._midnight_4h_spike_threshold_pct}% threshold."
                    ),
                    fix_action="Check for recent learning-phase reset, overly loose bid cap, or switch to Lifetime Budget + dayparting for B2B hours.",
                )
            )

        if inp.budget_type == "DAILY" and daily_ratio > allowed_flex:
            findings.append(
                BiddingPacingFinding(
                    code="DAILY_FLEX_LIMIT_EXCEEDED",
                    severity="high",
                    detail=(
                        f"Today spend ({daily_ratio}% of daily budget) exceeded Meta's "
                        f"{allowed_flex}% single-day flex ceiling."
                    ),
                    fix_action="Verify mid-week budget edits, active high-demand budget schedules, or campaign-level spend limits.",
                )
            )

        if inp.budget_type == "DAILY" and weekly_util > Decimal("100.00") and not inp.mid_week_budget_edited:
            findings.append(
                BiddingPacingFinding(
                    code="WEEKLY_7X_CAP_BREACHED",
                    severity="high",
                    detail=f"Sunday-Saturday spend ({inp.week_sun_sat_spend}) exceeded 7x daily budget ({weekly_cap}).",
                    fix_action="Audit billing logs for overlapping budget schedules or mid-week budget edits.",
                )
            )

        if asl_util is not None and asl_util >= self._asl_warning_threshold_pct:
            sev: Severity = "critical" if asl_util >= Decimal("98.00") else "high"
            findings.append(
                BiddingPacingFinding(
                    code="ACCOUNT_SPENDING_LIMIT_IMMINENT",
                    severity=sev,
                    detail=(
                        f"Account Spending Limit is {asl_util}% consumed "
                        f"({inp.account_spend_towards_asl}/{inp.account_spending_limit}); "
                        "all campaigns silently pause at 100% while still showing Active."
                    ),
                    fix_action="Raise or reset the Account Spending Limit in Billing Settings before delivery halts.",
                )
            )

        if midnight_spike or inp.delivery_type == "ACCELERATED":
            pacing_health: PacingHealth = "midnight_spike_burnout"
        elif (asl_util is not None and asl_util >= self._asl_warning_threshold_pct) or (
            inp.budget_type == "DAILY" and weekly_util > Decimal("100.00") and not inp.mid_week_budget_edited
        ):
            pacing_health = "weekly_cap_or_asl_risk"
        elif inp.budget_type == "DAILY" and daily_ratio > allowed_flex:
            pacing_health = "daily_flex_exceeded"
        elif daily_ratio < self._under_delivery_threshold_pct:
            pacing_health = "under_delivering"
        elif daily_ratio > Decimal("110.00") and daily_ratio <= allowed_flex:
            pacing_health = "normal_high_opportunity_flex"
        else:
            pacing_health = "healthy_standard"

        fix_snippet = json.dumps(
            {
                "pacing_telemetry": {
                    "adset_id": inp.adset_id,
                    "daily_spend_ratio_pct": str(daily_ratio),
                    "allowed_daily_flex_cap_pct": str(allowed_flex),
                    "first_4h_burn_pct": str(first_4h_burn),
                    "weekly_7x_cap": str(weekly_cap),
                    "pacing_health": pacing_health,
                }
            },
            indent=2,
        )
        passed = not any(f.severity in ("critical", "high") for f in findings)
        return PacingMidnightAuditResult(
            adset_id=inp.adset_id,
            daily_spend_ratio_pct=daily_ratio,
            allowed_daily_flex_cap_pct=allowed_flex,
            first_4h_burn_pct=first_4h_burn,
            weekly_cap_utilization_pct=weekly_util,
            asl_utilization_pct=asl_util,
            pacing_health=pacing_health,
            passed=passed,
            findings=findings,
            fix_snippet=fix_snippet,
        )

    def audit_budget_schedule(self, inp: BudgetScheduleAuditInput) -> BudgetScheduleAuditResult:
        peak_budget = _q2(inp.base_daily_budget * inp.peak_budget_multiplier)
        findings: list[BiddingPacingFinding] = []

        if inp.budget_type != "DAILY":
            findings.append(
                BiddingPacingFinding(
                    code="BUDGET_SCHEDULE_REQUIRES_DAILY_BUDGET",
                    severity="critical",
                    detail="Meta high-demand Budget Scheduling only supports DAILY budgets, not LIFETIME budgets.",
                    fix_action="Use DAILY budget for high-demand budget schedules or Lifetime ad scheduling for dayparting.",
                )
            )
        if inp.duration_hours < 3:
            findings.append(
                BiddingPacingFinding(
                    code="BUDGET_SCHEDULE_UNDER_3H",
                    severity="critical",
                    detail=f"Scheduled high-demand period is {inp.duration_hours}h (Meta minimum is 3 hours).",
                    fix_action="Extend high-demand schedule window to at least 3 hours (10800 seconds).",
                )
            )
        if inp.peak_budget_multiplier > _EIGHT:
            findings.append(
                BiddingPacingFinding(
                    code="BUDGET_SCHEDULE_EXCEEDS_8X",
                    severity="critical",
                    detail=f"Peak multiplier {inp.peak_budget_multiplier}x exceeds Meta's 8x (800%) cap.",
                    fix_action="Cap scheduled budget multiplier at <= 8.00x base daily budget.",
                )
            )
        if inp.total_scheduled_periods > 50:
            findings.append(
                BiddingPacingFinding(
                    code="BUDGET_SCHEDULE_EXCEEDS_50_PERIODS",
                    severity="high",
                    detail=f"{inp.total_scheduled_periods} scheduled periods exceed Meta's 50-period limit per object.",
                    fix_action="Prune expired periods so active/future schedules stay <= 50.",
                )
            )
        if inp.peak_budget_multiplier > Decimal("2.00") and not inp.has_roas_or_cost_floor:
            findings.append(
                BiddingPacingFinding(
                    code="UNPROTECTED_PEAK_BUDGET_SURGE",
                    severity="high",
                    detail=(
                        f"{inp.peak_budget_multiplier}x budget surge (peak={peak_budget}) has no "
                        "ROAS Goal or Cost Per Result Goal margin guardrail."
                    ),
                    fix_action="Pair >2x seasonal budget surges with break-even ROAS floor or Cost Per Result Goal.",
                )
            )

        fix_snippet = json.dumps(
            {
                "budget_schedule_guardrails": {
                    "target_object_id": inp.target_object_id,
                    "peak_daily_budget": str(peak_budget),
                    "min_duration_hours": 3,
                    "max_multiplier": "8.00",
                    "max_periods": 50,
                }
            },
            indent=2,
        )
        passed = not any(f.severity in ("critical", "high") for f in findings)
        return BudgetScheduleAuditResult(
            target_object_id=inp.target_object_id,
            peak_daily_budget=peak_budget,
            passed=passed,
            findings=findings,
            fix_snippet=fix_snippet,
        )

    def run_audit(self, inp: Chapter4BiddingPacingInput) -> Chapter4BiddingPacingAuditReport:
        bid_res = self.audit_bid_strategy(inp.bid_strategy)
        vr_res = self.audit_value_rules(inp.value_rules) if inp.value_rules is not None else None
        pace_res = self.audit_pacing_and_midnight_spike(inp.pacing_midnight)
        sched_res = (
            self.audit_budget_schedule(inp.budget_schedule)
            if inp.budget_schedule is not None
            else None
        )

        all_findings: list[BiddingPacingFinding] = [
            *bid_res.findings,
            *(vr_res.findings if vr_res is not None else []),
            *pace_res.findings,
            *(sched_res.findings if sched_res is not None else []),
        ]
        sev_rank = {"critical": 0, "high": 1, "medium": 2, "low": 3}
        sev_prefix = {"critical": "P0", "high": "P1", "medium": "P2", "low": "P3"}
        plan = [
            f"{sev_prefix[f.severity]} [{f.code}]: {f.fix_action}"
            for f in sorted(all_findings, key=lambda x: sev_rank[x.severity])
        ]

        overall_passed = (
            bid_res.passed
            and (vr_res is None or vr_res.passed)
            and pace_res.passed
            and (sched_res is None or sched_res.passed)
        )
        return Chapter4BiddingPacingAuditReport(
            ad_account_id=inp.ad_account_id,
            bid_strategy=bid_res,
            value_rules=vr_res,
            pacing_midnight=pace_res,
            budget_schedule=sched_res,
            overall_passed=overall_passed,
            priority_fix_plan=plan,
        )
