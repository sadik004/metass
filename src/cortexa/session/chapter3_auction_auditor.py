from __future__ import annotations

import json
from decimal import Decimal, ROUND_HALF_UP
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


Severity = Literal["critical", "high", "medium", "low"]
RelevanceRank = Literal[
    "ABOVE_AVERAGE",
    "AVERAGE",
    "BELOW_AVERAGE_35",
    "BELOW_AVERAGE_20",
    "BELOW_AVERAGE_10",
    "UNKNOWN",
]
LearningStatus = Literal["ACTIVE", "LEARNING", "LEARNING_LIMITED"]
CpmRootCause = Literal[
    "healthy_stable",
    "creative_fatigue",
    "auction_competition",
    "cvr_or_signal_drop",
    "mixed_pressure",
    "unattributed",
]

_ZERO = Decimal("0")
_ONE = Decimal("1")
_SEVEN = Decimal("7")
_FIFTY = Decimal("50")
_HUNDRED = Decimal("100")
_THOUSAND = Decimal("1000")
_Q2 = Decimal("0.01")
_Q4 = Decimal("0.0001")

_BELOW_AVG_RANKS = frozenset({"BELOW_AVERAGE_35", "BELOW_AVERAGE_20", "BELOW_AVERAGE_10"})
_SEVERE_RANKS = frozenset({"BELOW_AVERAGE_20", "BELOW_AVERAGE_10"})


def _q2(val: Decimal) -> Decimal:
    return val.quantize(_Q2, rounding=ROUND_HALF_UP)


def _q4(val: Decimal) -> Decimal:
    return val.quantize(_Q4, rounding=ROUND_HALF_UP)


def _pct_change(baseline: Decimal, current: Decimal) -> Decimal:
    if baseline <= _ZERO:
        return Decimal("0.00")
    return _q2(((current - baseline) / baseline) * _HUNDRED)


_V27_LEARNING_STATUS_MAP: dict[str, LearningStatus] = {
    "SUCCESS": "ACTIVE",
    "ACTIVE": "ACTIVE",
    "FAIL": "LEARNING_LIMITED",
    "LEARNING_LIMITED": "LEARNING_LIMITED",
    "LEARNING": "LEARNING",
}


def map_v27_learning_status(raw_status: str) -> LearningStatus:
    """Map Meta Graph v27.0 learning_stage_info.status to LearningStatus."""
    key = raw_status.strip().upper()
    if key not in _V27_LEARNING_STATUS_MAP:
        raise ValueError(f"Unsupported Meta v27.0 learning_stage_info status: {raw_status!r}")
    return _V27_LEARNING_STATUS_MAP[key]


class TotalValueInput(BaseModel):
    model_config = ConfigDict(frozen=True)

    adset_id: str
    advertiser_bid: Decimal = Field(ge=Decimal("0"), allow_inf_nan=False)
    estimated_action_rate: Decimal = Field(ge=Decimal("0"), le=Decimal("1"), allow_inf_nan=False)
    user_value_score: Decimal = Field(default=Decimal("0.00"), allow_inf_nan=False)
    benchmark_total_value: Decimal | None = Field(default=None, ge=Decimal("0"), allow_inf_nan=False)
    bid_strategy: str = "LOWEST_COST_WITHOUT_CAP"
    is_bid_capped: bool = False
    cfs_score: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("5"), allow_inf_nan=False)


class EcpmRankingsInput(BaseModel):
    model_config = ConfigDict(frozen=True)

    ad_id: str
    spend: Decimal = Field(ge=Decimal("0"), allow_inf_nan=False)
    impressions: int = Field(ge=0)
    quality_ranking: RelevanceRank = "UNKNOWN"
    engagement_rate_ranking: RelevanceRank = "UNKNOWN"
    conversion_rate_ranking: RelevanceRank = "UNKNOWN"
    target_max_ecpm: Decimal | None = Field(default=None, gt=Decimal("0"), allow_inf_nan=False)
    roas: Decimal | None = Field(default=None, ge=Decimal("0"), allow_inf_nan=False)
    target_roas: Decimal | None = Field(default=None, gt=Decimal("0"), allow_inf_nan=False)
    cpa: Decimal | None = Field(default=None, ge=Decimal("0"), allow_inf_nan=False)
    target_cpa: Decimal | None = Field(default=None, gt=Decimal("0"), allow_inf_nan=False)


class LearningPhaseInput(BaseModel):
    model_config = ConfigDict(frozen=True)

    adset_id: str
    learning_status: LearningStatus = "LEARNING"
    conversions_7d: int = Field(ge=0)
    daily_budget: Decimal = Field(ge=Decimal("0"), allow_inf_nan=False)
    target_cpa: Decimal = Field(gt=Decimal("0"), allow_inf_nan=False)
    significant_edits_7d: int = Field(default=0, ge=0)
    active_adsets_in_campaign: int = Field(default=1, ge=1)
    optimization_event: str = "PURCHASE"


class CpmSpikeInput(BaseModel):
    model_config = ConfigDict(frozen=True)

    adset_id: str
    baseline_cpm: Decimal = Field(gt=Decimal("0"), allow_inf_nan=False)
    current_cpm: Decimal = Field(ge=Decimal("0"), allow_inf_nan=False)
    baseline_frequency_7d: Decimal = Field(ge=Decimal("0"), allow_inf_nan=False)
    current_frequency_7d: Decimal = Field(ge=Decimal("0"), allow_inf_nan=False)
    baseline_ctr_pct: Decimal = Field(ge=Decimal("0"), allow_inf_nan=False)
    current_ctr_pct: Decimal = Field(ge=Decimal("0"), allow_inf_nan=False)
    baseline_cvr_pct: Decimal = Field(ge=Decimal("0"), allow_inf_nan=False)
    current_cvr_pct: Decimal = Field(ge=Decimal("0"), allow_inf_nan=False)
    auction_competition_change_pct: Decimal = Field(default=Decimal("0.00"), allow_inf_nan=False)
    auction_overlap_pct: Decimal | None = Field(
        default=None, ge=Decimal("0"), le=Decimal("100"), allow_inf_nan=False
    )
    first_time_impression_ratio_pct: Decimal | None = Field(
        default=None, ge=Decimal("0"), le=Decimal("100"), allow_inf_nan=False
    )


class Chapter3AuctionInput(BaseModel):
    model_config = ConfigDict(frozen=True)

    ad_account_id: str
    total_value: TotalValueInput
    ecpm_rankings: EcpmRankingsInput
    learning_phase: LearningPhaseInput
    cpm_spike: CpmSpikeInput


class AuctionFinding(BaseModel):
    model_config = ConfigDict(frozen=True)

    code: str
    severity: Severity
    detail: str
    fix_action: str


class TotalValueAuditResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    adset_id: str
    bid_x_ear: Decimal
    total_value: Decimal
    implied_ecpm: Decimal
    benchmark_gap: Decimal | None = None
    passed: bool
    findings: list[AuctionFinding] = Field(default_factory=list)
    fix_snippet: str


class EcpmRankingsAuditResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    ad_id: str
    ecpm: Decimal
    below_average_dimensions: list[str] = Field(default_factory=list)
    passed: bool
    findings: list[AuctionFinding] = Field(default_factory=list)
    fix_snippet: str


class LearningPhaseAuditResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    adset_id: str
    learning_status: LearningStatus
    conversions_7d: int
    conversions_remaining: int
    min_daily_budget_for_50_7d: Decimal
    daily_budget_shortfall: Decimal
    passed: bool
    findings: list[AuctionFinding] = Field(default_factory=list)
    fix_snippet: str


class CpmSpikeAuditResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    adset_id: str
    cpm_change_pct: Decimal
    ctr_change_pct: Decimal
    cvr_change_pct: Decimal
    frequency_delta: Decimal
    root_cause: CpmRootCause
    passed: bool
    findings: list[AuctionFinding] = Field(default_factory=list)
    fix_snippet: str


class Chapter3AuctionAuditReport(BaseModel):
    model_config = ConfigDict(frozen=True)

    ad_account_id: str
    total_value: TotalValueAuditResult
    ecpm_rankings: EcpmRankingsAuditResult
    learning_phase: LearningPhaseAuditResult
    cpm_spike: CpmSpikeAuditResult
    overall_passed: bool
    priority_fix_plan: list[str] = Field(default_factory=list)


class Chapter3AuctionAuditor:
    """Audits Ch 3 (3.1-3.5): Total Value, eCPM & Relevance Rankings, Learning Phase, and CPM Spikes."""

    def __init__(
        self,
        *,
        min_ear_floor: Decimal = Decimal("0.0100"),
        cpm_spike_threshold_pct: Decimal = Decimal("15.00"),
        fatigue_frequency_threshold: Decimal = Decimal("3.00"),
        ctr_drop_threshold_pct: Decimal = Decimal("-20.00"),
        cvr_drop_threshold_pct: Decimal = Decimal("-20.00"),
        competition_spike_threshold_pct: Decimal = Decimal("20.00"),
        min_first_time_impression_pct: Decimal = Decimal("30.00"),
    ) -> None:
        self._min_ear_floor = min_ear_floor
        self._cpm_spike_threshold_pct = cpm_spike_threshold_pct
        self._fatigue_frequency_threshold = fatigue_frequency_threshold
        self._ctr_drop_threshold_pct = ctr_drop_threshold_pct
        self._cvr_drop_threshold_pct = cvr_drop_threshold_pct
        self._competition_spike_threshold_pct = competition_spike_threshold_pct
        self._min_first_time_impression_pct = min_first_time_impression_pct

    def audit_total_value(self, inp: TotalValueInput) -> TotalValueAuditResult:
        bid_x_ear = _q4(inp.advertiser_bid * inp.estimated_action_rate)
        total_value = _q4(bid_x_ear + inp.user_value_score)
        implied_ecpm = _q2(max(_ZERO, total_value * _THOUSAND))
        benchmark_gap = (
            _q4(total_value - inp.benchmark_total_value)
            if inp.benchmark_total_value is not None
            else None
        )
        findings: list[AuctionFinding] = []

        if inp.user_value_score < _ZERO:
            findings.append(
                AuctionFinding(
                    code="NEGATIVE_USER_VALUE_PENALTY",
                    severity="critical",
                    detail=(
                        f"Negative user_value_score ({inp.user_value_score}) is penalizing "
                        f"Total Value ({total_value}) in every auction."
                    ),
                    fix_action="Remove clickbait/low-quality creatives, fix landing page speed, and audit Page CFS.",
                )
            )
        if inp.cfs_score is not None and inp.cfs_score < Decimal("2.00"):
            findings.append(
                AuctionFinding(
                    code="CRITICAL_CFS_AUCTION_PENALTY",
                    severity="critical",
                    detail=f"Customer Feedback Score {inp.cfs_score} (<2.00) triggers severe Meta delivery penalties.",
                    fix_action="Halt scaling immediately; fix fulfillment/shipping delays and product expectation gaps.",
                )
            )
        if inp.estimated_action_rate < self._min_ear_floor:
            findings.append(
                AuctionFinding(
                    code="LOW_ESTIMATED_ACTION_RATE",
                    severity="high",
                    detail=f"Estimated Action Rate ({inp.estimated_action_rate}) is below {self._min_ear_floor} floor.",
                    fix_action="Improve creative hook/offer relevance and verify CAPI EMQ >= 8.5 so GEM predicts buyers accurately.",
                )
            )
        if benchmark_gap is not None and benchmark_gap < _ZERO:
            sev: Severity = "high" if inp.is_bid_capped else "medium"
            findings.append(
                AuctionFinding(
                    code="LOSING_AUCTION_TOTAL_VALUE",
                    severity=sev,
                    detail=(
                        f"Total Value ({total_value}) trails auction benchmark "
                        f"({inp.benchmark_total_value}) by {abs(benchmark_gap)}."
                    ),
                    fix_action=(
                        "Relax Cost Cap / Bid Cap by 10%-15% or switch to Highest Volume to restore delivery."
                        if inp.is_bid_capped
                        else "Lift eAR with fresh Andromeda creative concepts rather than forcing higher bids."
                    ),
                )
            )

        fix_snippet = json.dumps(
            {
                "total_value_formula": "TotalValue = (Bid * eAR) + UserValue",
                "adset_id": inp.adset_id,
                "bid_x_ear": str(bid_x_ear),
                "total_value": str(total_value),
                "implied_ecpm": str(implied_ecpm),
            },
            indent=2,
        )
        passed = not any(f.severity in ("critical", "high") for f in findings)
        return TotalValueAuditResult(
            adset_id=inp.adset_id,
            bid_x_ear=bid_x_ear,
            total_value=total_value,
            implied_ecpm=implied_ecpm,
            benchmark_gap=benchmark_gap,
            passed=passed,
            findings=findings,
            fix_snippet=fix_snippet,
        )

    def audit_ecpm_rankings(self, inp: EcpmRankingsInput) -> EcpmRankingsAuditResult:
        ecpm = (
            _q2((inp.spend / Decimal(inp.impressions)) * _THOUSAND)
            if inp.impressions > 0
            else Decimal("0.00")
        )
        findings: list[AuctionFinding] = []
        below_avg: list[str] = []

        if inp.spend > _ZERO and inp.impressions == 0:
            findings.append(
                AuctionFinding(
                    code="CORRUPT_SPEND_ZERO_IMPRESSIONS",
                    severity="high",
                    detail=f"Ad {inp.ad_id} reports spend={inp.spend} with 0 impressions.",
                    fix_action="Re-pull Insights telemetry; cannot compute valid eCPM with zero impressions.",
                )
            )

        is_profitable = (
            (inp.roas is not None and inp.target_roas is not None and inp.roas >= inp.target_roas)
            or (inp.cpa is not None and inp.target_cpa is not None and inp.cpa <= inp.target_cpa)
        )

        if inp.quality_ranking in _BELOW_AVG_RANKS:
            below_avg.append(f"quality:{inp.quality_ranking}")
            sev_q: Severity = (
                "low"
                if (is_profitable and inp.quality_ranking == "BELOW_AVERAGE_35")
                else ("critical" if inp.quality_ranking in _SEVERE_RANKS else "high")
            )
            findings.append(
                AuctionFinding(
                    code="LOW_QUALITY_RANKING",
                    severity=sev_q,
                    detail=f"Ad {inp.ad_id} Quality Ranking is {inp.quality_ranking}, inflating eCPM ({ecpm}).",
                    fix_action=(
                        "Profitable ROAS/CPA on target: do not pause solely for Below Average 35% ranking; monitor."
                        if sev_q == "low"
                        else "Remove engagement-bait/sensational copy, replace low-res media, and check LP bounce rate."
                    ),
                )
            )
        if inp.engagement_rate_ranking in _BELOW_AVG_RANKS:
            below_avg.append(f"engagement:{inp.engagement_rate_ranking}")
            sev_e: Severity = (
                "low"
                if (is_profitable and inp.engagement_rate_ranking == "BELOW_AVERAGE_35")
                else ("high" if inp.engagement_rate_ranking in _SEVERE_RANKS else "medium")
            )
            findings.append(
                AuctionFinding(
                    code="LOW_ENGAGEMENT_RATE_RANKING",
                    severity=sev_e,
                    detail=f"Ad {inp.ad_id} Engagement Rate Ranking is {inp.engagement_rate_ranking}.",
                    fix_action="Test 3-5 new 3-second visual hooks and native UGC pacing to raise thumbstop rate.",
                )
            )
        if inp.conversion_rate_ranking in _BELOW_AVG_RANKS:
            below_avg.append(f"conversion:{inp.conversion_rate_ranking}")
            sev_c: Severity = (
                "low"
                if (is_profitable and inp.conversion_rate_ranking == "BELOW_AVERAGE_35")
                else ("high" if inp.conversion_rate_ranking in _SEVERE_RANKS else "medium")
            )
            findings.append(
                AuctionFinding(
                    code="LOW_CONVERSION_RATE_RANKING",
                    severity=sev_c,
                    detail=f"Ad {inp.ad_id} Conversion Rate Ranking is {inp.conversion_rate_ranking}.",
                    fix_action="Audit post-click landing page message match, offer friction, checkout speed, and CTA clarity.",
                )
            )
        if inp.target_max_ecpm is not None and ecpm > inp.target_max_ecpm:
            findings.append(
                AuctionFinding(
                    code="ECPM_ABOVE_TARGET_CEILING",
                    severity="high",
                    detail=f"Observed eCPM ({ecpm}) exceeds target ceiling ({inp.target_max_ecpm}).",
                    fix_action="Broaden targeting (Advantage+ Audience), refresh creative, and audit placement Value Rules.",
                )
            )

        fix_snippet = json.dumps(
            {
                "ad_relevance_remediation": {
                    "ad_id": inp.ad_id,
                    "ecpm": str(ecpm),
                    "below_average_dimensions": below_avg,
                }
            },
            indent=2,
        )
        passed = not any(f.severity in ("critical", "high") for f in findings)
        return EcpmRankingsAuditResult(
            ad_id=inp.ad_id,
            ecpm=ecpm,
            below_average_dimensions=below_avg,
            passed=passed,
            findings=findings,
            fix_snippet=fix_snippet,
        )

    def audit_learning_phase(self, inp: LearningPhaseInput) -> LearningPhaseAuditResult:
        conv_remaining = max(0, 50 - inp.conversions_7d)
        min_daily_budget = _q2((_FIFTY / _SEVEN) * inp.target_cpa)
        shortfall = _q2(max(_ZERO, min_daily_budget - inp.daily_budget))
        findings: list[AuctionFinding] = []

        if inp.learning_status == "LEARNING_LIMITED":
            findings.append(
                AuctionFinding(
                    code="LEARNING_PHASE_UNDERPOWERED",
                    severity="critical",
                    detail=(
                        f"Ad set {inp.adset_id} is LEARNING_LIMITED with {inp.conversions_7d}/50 "
                        f"conversions in 7d ({conv_remaining} short)."
                    ),
                    fix_action=(
                        "Consolidate fragmented ad sets into a single Advantage+ campaign and fund >= 7.15x target CPA/day."
                        if inp.active_adsets_in_campaign > 1
                        else "Raise daily budget to >= 7.15x target CPA/day or temporarily optimize one step up-funnel."
                    ),
                )
            )
        elif inp.learning_status == "LEARNING" and inp.conversions_7d < 50:
            is_at_risk = (
                shortfall > _ZERO
                or inp.significant_edits_7d > 1
                or inp.active_adsets_in_campaign > 3
            )
            if is_at_risk:
                findings.append(
                    AuctionFinding(
                        code="LEARNING_PHASE_UNDERPOWERED",
                        severity="high",
                        detail=(
                            f"Ad set {inp.adset_id} is LEARNING with {inp.conversions_7d}/50 "
                            f"conversions in 7d and structural risk ({conv_remaining} short)."
                        ),
                        fix_action=(
                            "Consolidate fragmented ad sets into a single Advantage+ campaign and fund >= 7.15x target CPA/day."
                            if inp.active_adsets_in_campaign > 1
                            else "Raise daily budget to >= 7.15x target CPA/day and avoid significant edits."
                        ),
                    )
                )
        elif inp.learning_status == "ACTIVE" and inp.conversions_7d < 50:
            findings.append(
                AuctionFinding(
                    code="ACTIVE_VOLUME_DIP_BELOW_50",
                    severity="medium",
                    detail=(
                        f"Ad set {inp.adset_id} is ACTIVE (exited learning) but 7d volume dipped to "
                        f"{inp.conversions_7d}/50 ({conv_remaining} short)."
                    ),
                    fix_action="Monitor delivery stability; avoid resetting learning with unnecessary edits.",
                )
            )
        if shortfall > _ZERO:
            findings.append(
                AuctionFinding(
                    code="INSUFFICIENT_DAILY_BUDGET_FOR_LEARNING",
                    severity="high",
                    detail=(
                        f"Daily budget ({inp.daily_budget}) is {shortfall} below the {min_daily_budget}/day "
                        f"minimum needed for 50 conversions/7d at CPA={inp.target_cpa}."
                    ),
                    fix_action=f"Increase daily_budget to at least {min_daily_budget} (ideal 10x CPA = {_q2(inp.target_cpa * Decimal('10'))}).",
                )
            )
        if inp.significant_edits_7d > 1:
            findings.append(
                AuctionFinding(
                    code="FREQUENT_LEARNING_RESETS",
                    severity="high",
                    detail=f"{inp.significant_edits_7d} significant edits in 7d repeatedly reset Meta's learning phase.",
                    fix_action="Batch creative/bid changes and cap budget adjustments to <= 20% every 3 days.",
                )
            )
        if inp.active_adsets_in_campaign > 3 and inp.conversions_7d < 50:
            findings.append(
                AuctionFinding(
                    code="ADSET_BUDGET_FRAGMENTATION",
                    severity="high",
                    detail=f"{inp.active_adsets_in_campaign} active ad sets split conversion volume below 50/7d.",
                    fix_action="Consolidate into 1-2 broad/Advantage+ ad sets to pool conversion signals.",
                )
            )

        fix_snippet = json.dumps(
            {
                "learning_phase_exit_plan": {
                    "adset_id": inp.adset_id,
                    "target_conversions_7d": 50,
                    "min_daily_budget": str(min_daily_budget),
                    "recommended_10x_cpa_budget": str(_q2(inp.target_cpa * Decimal("10"))),
                    "max_budget_step_pct_per_72h": "20.00",
                }
            },
            indent=2,
        )
        passed = not any(f.severity in ("critical", "high") for f in findings)
        return LearningPhaseAuditResult(
            adset_id=inp.adset_id,
            learning_status=inp.learning_status,
            conversions_7d=inp.conversions_7d,
            conversions_remaining=conv_remaining,
            min_daily_budget_for_50_7d=min_daily_budget,
            daily_budget_shortfall=shortfall,
            passed=passed,
            findings=findings,
            fix_snippet=fix_snippet,
        )

    def audit_cpm_spike(self, inp: CpmSpikeInput) -> CpmSpikeAuditResult:
        cpm_chg = _pct_change(inp.baseline_cpm, inp.current_cpm)
        ctr_chg = _pct_change(inp.baseline_ctr_pct, inp.current_ctr_pct)
        cvr_chg = _pct_change(inp.baseline_cvr_pct, inp.current_cvr_pct)
        freq_delta = _q2(inp.current_frequency_7d - inp.baseline_frequency_7d)
        findings: list[AuctionFinding] = []

        spiked = cpm_chg >= self._cpm_spike_threshold_pct
        is_fatigue = (
            inp.current_frequency_7d >= self._fatigue_frequency_threshold
            or ctr_chg <= self._ctr_drop_threshold_pct
            or (
                inp.first_time_impression_ratio_pct is not None
                and inp.first_time_impression_ratio_pct < self._min_first_time_impression_pct
            )
        )
        is_competition = inp.auction_competition_change_pct >= self._competition_spike_threshold_pct
        is_cvr_drop = cvr_chg <= self._cvr_drop_threshold_pct

        if not spiked:
            root_cause: CpmRootCause = "healthy_stable"
        else:
            active_causes = [
                name
                for name, flag in (
                    ("creative_fatigue", is_fatigue),
                    ("auction_competition", is_competition),
                    ("cvr_or_signal_drop", is_cvr_drop),
                )
                if flag
            ]
            if len(active_causes) > 1:
                root_cause = "mixed_pressure"
            elif len(active_causes) == 1:
                root_cause = active_causes[0]  # type: ignore[assignment]
            else:
                root_cause = "unattributed"

            if root_cause in ("creative_fatigue", "mixed_pressure") and is_fatigue:
                findings.append(
                    AuctionFinding(
                        code="CPM_SPIKE_CREATIVE_FATIGUE",
                        severity="critical",
                        detail=(
                            f"CPM rose {cpm_chg}% with fatigue signals (freq={inp.current_frequency_7d}, "
                            f"CTR change={ctr_chg}%, first-time ratio={inp.first_time_impression_ratio_pct}%)."
                        ),
                        fix_action="Rotate in 3-5 net-new Andromeda creative angles/formats and pause fatigued ads.",
                    )
                )
            if root_cause in ("cvr_or_signal_drop", "mixed_pressure") and is_cvr_drop:
                findings.append(
                    AuctionFinding(
                        code="CPM_SPIKE_CVR_OR_SIGNAL_DROP",
                        severity="critical",
                        detail=f"CPM rose {cpm_chg}% alongside a {cvr_chg}% CVR drop (collapsing eAR).",
                        fix_action="Check checkout/LP uptime, stockouts, CAPI EMQ/dedup, and offer competitiveness immediately.",
                    )
                )
            if root_cause in ("auction_competition", "mixed_pressure") and is_competition:
                findings.append(
                    AuctionFinding(
                        code="CPM_SPIKE_AUCTION_COMPETITION",
                        severity="high",
                        detail=(
                            f"CPM rose {cpm_chg}% driven by +{inp.auction_competition_change_pct}% "
                            "auction competition (seasonal/Q4/sale pressure)."
                        ),
                        fix_action="Apply break-even Cost Cap / Min ROAS floor, expand placements, or schedule peak budget windows.",
                    )
                )
            if inp.auction_overlap_pct is not None and inp.auction_overlap_pct >= Decimal("20.00"):
                findings.append(
                    AuctionFinding(
                        code="CPM_SPIKE_AUCTION_OVERLAP",
                        severity="high",
                        detail=(
                            f"Auction Overlap is {inp.auction_overlap_pct}% (>= 20.00% threshold), "
                            "causing self-cannibalization and CPM inflation."
                        ),
                        fix_action="Merge overlapping ad sets or consolidate into Advantage+ broad targeting.",
                    )
                )
            if not findings:
                findings.append(
                    AuctionFinding(
                        code="CPM_SPIKE_UNATTRIBUTED",
                        severity="high",
                        detail=f"CPM rose {cpm_chg}% without clear CTR/CVR drop; inspect Delivery Insights & Value Rules.",
                        fix_action="Check Delivery Insights competition chart, audience saturation, and placement mix.",
                    )
                )

        fix_snippet = json.dumps(
            {
                "cpm_spike_diagnosis": {
                    "adset_id": inp.adset_id,
                    "cpm_change_pct": str(cpm_chg),
                    "ctr_change_pct": str(ctr_chg),
                    "cvr_change_pct": str(cvr_chg),
                    "root_cause": root_cause,
                }
            },
            indent=2,
        )
        passed = not any(f.severity in ("critical", "high") for f in findings)
        return CpmSpikeAuditResult(
            adset_id=inp.adset_id,
            cpm_change_pct=cpm_chg,
            ctr_change_pct=ctr_chg,
            cvr_change_pct=cvr_chg,
            frequency_delta=freq_delta,
            root_cause=root_cause,
            passed=passed,
            findings=findings,
            fix_snippet=fix_snippet,
        )

    def run_audit(self, inp: Chapter3AuctionInput) -> Chapter3AuctionAuditReport:
        tv_res = self.audit_total_value(inp.total_value)
        ecpm_res = self.audit_ecpm_rankings(inp.ecpm_rankings)
        learn_res = self.audit_learning_phase(inp.learning_phase)
        cpm_res = self.audit_cpm_spike(inp.cpm_spike)

        all_findings: list[AuctionFinding] = [
            *tv_res.findings,
            *ecpm_res.findings,
            *learn_res.findings,
            *cpm_res.findings,
        ]
        sev_rank = {"critical": 0, "high": 1, "medium": 2, "low": 3}
        sev_prefix = {"critical": "P0", "high": "P1", "medium": "P2", "low": "P3"}
        plan = [
            f"{sev_prefix[f.severity]} [{f.code}]: {f.fix_action}"
            for f in sorted(all_findings, key=lambda x: sev_rank[x.severity])
        ]

        overall_passed = tv_res.passed and ecpm_res.passed and learn_res.passed and cpm_res.passed
        return Chapter3AuctionAuditReport(
            ad_account_id=inp.ad_account_id,
            total_value=tv_res,
            ecpm_rankings=ecpm_res,
            learning_phase=learn_res,
            cpm_spike=cpm_res,
            overall_passed=overall_passed,
            priority_fix_plan=plan,
        )
