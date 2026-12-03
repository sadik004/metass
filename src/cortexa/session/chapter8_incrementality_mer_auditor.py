"""Chapter 8: Real Incrementality, Blended ROAS, MER & P&L Cash-Flow Auditor.

Implements Master Meta Ads Engineering Handbook Chapter 8 (Sections 8.1 - 8.5):
- 8.1 Incrementality & Attribution Bias (1dV vs 7dC separation, Organic Baseline)
- 8.2 Marketing Efficiency Ratio (MER), aMER & nCAC Ecosystem Ledger
- 8.3 Cannibalization Prevention (ASC Existing Customer Cap <= 10%, 180d Exclusion, Retargeting <= 10%-15%)
- 8.4 Meta Conversion Lift & DIY Geo-Holdout Test Setup (iROAS / Platform ROAS Multiplier)
- 8.5 Business P&L & Cash-Flow Audit (COGS, COD Return Loss, Break-Even CPA/ROAS, CCC)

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
_ONE = Decimal("1")
_HUNDRED = Decimal("100")
_Q2 = Decimal("0.01")

_MAX_VIEW_THROUGH_SHARE_PCT = Decimal("30.00")
_SPEND_CHANGE_THRESHOLD_PCT = Decimal("20.00")
_REVENUE_FLAT_THRESHOLD_PCT = Decimal("5.00")
_HOLDOUT_MIN_DROP_PCT = Decimal("2.00")

_DEFAULT_SCALE_MIN_MER = Decimal("4.50")
_DEFAULT_SCALE_MIN_AMER = Decimal("2.50")
_DEFAULT_AUDIT_MAX_MER = Decimal("2.00")
_DEFAULT_HIGH_PLATFORM_ROAS = Decimal("5.00")

_MAX_ASC_EXISTING_CAP_PCT = Decimal("10.00")
_MIN_ASC_NEW_AUDIENCE_PCT = Decimal("85.00")
_MAX_RETARGETING_BUDGET_SHARE_PCT = Decimal("15.00")

_MIN_MONTHLY_SPEND_FOR_LIFT = Decimal("15000.00")
_MAX_HOLDOUT_PCT = Decimal("25.00")
_MIN_STAT_CONFIDENCE_PCT = Decimal("80.00")
_MIN_ATTRIBUTION_MULTIPLIER = Decimal("0.50")

_MIN_WORKING_CAPITAL_DAYS = 14
_MIN_LIFT_DURATION_DAYS = 14

_INACTIVE_STATUSES = frozenset(
    {
        "PAUSED",
        "CAMPAIGN_PAUSED",
        "ADSET_PAUSED",
        "ARCHIVED",
        "DELETED",
        "DRAFT",
        "IN_PROCESS",
        "PENDING_REVIEW",
        "PREAPPROVED",
        "DISAPPROVED",
    }
)


def _q2(value: Decimal) -> Decimal:
    return value.quantize(_Q2, rounding=ROUND_HALF_UP)


def _pct(num: Decimal, den: Decimal) -> Decimal:
    if den <= _ZERO:
        return _q2(_ZERO)
    return _q2((num / den) * _HUNDRED)


def _norm_upper(raw: Optional[str], default: str = "") -> str:
    if raw is None:
        return default
    return raw.strip().upper()


# ---------------------------------------------------------------------------
# 8.1 Incrementality & Attribution Bias
# ---------------------------------------------------------------------------


class IncrementalityObservationInput(BaseModel):
    """Per-period telemetry for 8.1 Incrementality & View-Through Bias audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    period_label: str
    meta_spend: Decimal = Field(ge=_ZERO, allow_inf_nan=False)
    reported_revenue_7dc: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    reported_revenue_1dv: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    reported_revenue_total: Optional[Decimal] = Field(
        default=None, ge=_ZERO, allow_inf_nan=False
    )
    total_store_revenue: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    new_customer_revenue: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    retargeting_holdout_city_revenue_drop_pct: Optional[Decimal] = Field(
        default=None, allow_inf_nan=False
    )


class IncrementalityAuditInput(BaseModel):
    """Input payload for 8.1 Incrementality audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    observations: list[IncrementalityObservationInput] = Field(default_factory=list)


class IncrementalityPeriodFinding(BaseModel):
    """Per-period 8.1 Incrementality finding."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    period_label: str
    meta_spend: Decimal
    reported_revenue_total: Decimal
    view_through_share_pct: Decimal
    platform_roas: Decimal
    codes: list[str] = Field(default_factory=list)
    recommendation: str


class IncrementalityAuditReport(BaseModel):
    """8.1 Incrementality audit report."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    periods_checked: int
    avg_view_through_share_pct: Decimal
    flagged_periods: list[str] = Field(default_factory=list)
    findings: list[IncrementalityPeriodFinding] = Field(default_factory=list)
    passed: bool
    warnings: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# 8.2 Marketing Efficiency Ratio (MER) & Blended ROAS Tracking
# ---------------------------------------------------------------------------


class MerLedgerDayInput(BaseModel):
    """Daily North-Star Ledger row for 8.2 MER / aMER / nCAC tracking."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    date_label: str
    total_net_revenue: Decimal = Field(ge=_ZERO, allow_inf_nan=False)
    new_customer_revenue: Decimal = Field(ge=_ZERO, allow_inf_nan=False)
    total_ad_spend: Decimal = Field(ge=_ZERO, allow_inf_nan=False)
    new_customers_count: int = Field(default=0, ge=0)
    platform_reported_roas: Optional[Decimal] = Field(
        default=None, ge=_ZERO, allow_inf_nan=False
    )


class MerAuditInput(BaseModel):
    """Input payload for 8.2 MER & Blended ROAS audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    days: list[MerLedgerDayInput] = Field(default_factory=list)
    scale_min_mer: Decimal = Field(default=_DEFAULT_SCALE_MIN_MER, gt=_ZERO, allow_inf_nan=False)
    scale_min_amer: Decimal = Field(default=_DEFAULT_SCALE_MIN_AMER, gt=_ZERO, allow_inf_nan=False)
    audit_max_mer: Decimal = Field(default=_DEFAULT_AUDIT_MAX_MER, gt=_ZERO, allow_inf_nan=False)
    high_platform_roas_threshold: Decimal = Field(
        default=_DEFAULT_HIGH_PLATFORM_ROAS, gt=_ZERO, allow_inf_nan=False
    )
    target_ncac: Optional[Decimal] = Field(default=None, gt=_ZERO, allow_inf_nan=False)


MerVerdict = Literal[
    "SCALE_ECOSYSTEM_HEALTHY",
    "HOLD_MONITOR",
    "BELOW_ECOSYSTEM_FLOOR",
    "AUDIT_DISCREPANCY",
]


class MerDayFinding(BaseModel):
    """Per-day 8.2 MER / aMER / nCAC finding."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    date_label: str
    mer: Decimal
    amer: Decimal
    ncac: Optional[Decimal] = None
    verdict: MerVerdict
    codes: list[str] = Field(default_factory=list)


class MerAuditReport(BaseModel):
    """8.2 MER & Blended ROAS audit report."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    days_checked: int
    total_net_revenue: Decimal
    total_new_customer_revenue: Decimal
    total_ad_spend: Decimal
    total_new_customers: int
    blended_mer: Decimal
    blended_amer: Decimal
    blended_ncac: Optional[Decimal] = None
    overall_verdict: MerVerdict
    discrepancy_days: list[str] = Field(default_factory=list)
    findings: list[MerDayFinding] = Field(default_factory=list)
    passed: bool
    warnings: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# 8.3 Cannibalization Prevention
# ---------------------------------------------------------------------------


CannibalizationRole = Literal[
    "COLD_PROSPECTING",
    "ASC",
    "RETARGETING",
    "BRAND_SEARCH",
    "OTHER",
]


class CannibalizationCampaignInput(BaseModel):
    """Per-campaign telemetry for 8.3 Cannibalization Prevention audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    campaign_id: str
    campaign_name: str = ""
    effective_status: str = "ACTIVE"
    campaign_role: CannibalizationRole = "COLD_PROSPECTING"
    daily_budget: Decimal = Field(ge=_ZERO, allow_inf_nan=False)
    excludes_180d_purchasers: bool = True
    existing_customer_budget_cap_pct: Optional[Decimal] = Field(
        default=None, ge=_ZERO, le=_HUNDRED, allow_inf_nan=False
    )
    asc_new_audience_spend_pct: Optional[Decimal] = Field(
        default=None, ge=_ZERO, le=_HUNDRED, allow_inf_nan=False
    )
    has_social_proof_or_guarantee_creative: bool = True


class CannibalizationAuditInput(BaseModel):
    """Input payload for 8.3 Cannibalization Prevention audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    campaigns: list[CannibalizationCampaignInput] = Field(default_factory=list)


class CannibalizationCampaignFinding(BaseModel):
    """Per-campaign 8.3 Cannibalization finding."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    campaign_id: str
    campaign_name: str
    campaign_role: CannibalizationRole
    effective_status: str
    codes: list[str] = Field(default_factory=list)
    recommendation: str


class CannibalizationAuditReport(BaseModel):
    """8.3 Cannibalization Prevention audit report."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    active_campaigns_checked: int
    total_active_budget: Decimal
    retargeting_budget_share_pct: Decimal
    cannibalizing_campaign_ids: list[str] = Field(default_factory=list)
    findings: list[CannibalizationCampaignFinding] = Field(default_factory=list)
    passed: bool
    warnings: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# 8.4 Meta Conversion Lift & Geo-Holdout Test Setup
# ---------------------------------------------------------------------------


class LiftExperimentInput(BaseModel):
    """Per-experiment telemetry for 8.4 Conversion Lift / Geo-Holdout audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    experiment_id: str
    method: Literal["META_CONVERSION_LIFT", "DIY_GEO_HOLDOUT"] = "META_CONVERSION_LIFT"
    study_type: Literal["SINGLE_CELL", "MULTI_CELL", "GEO_MATCHED"] = "SINGLE_CELL"
    holdout_pct: Decimal = Field(
        default=Decimal("10.00"), ge=_ZERO, le=_HUNDRED, allow_inf_nan=False
    )
    duration_days: int = Field(default=14, ge=0)
    geo_holdout_excluded_from_ads: bool = True
    holdout_contaminated_by_promo_or_email: bool = False
    statistical_confidence_pct: Optional[Decimal] = Field(
        default=None, ge=_ZERO, le=_HUNDRED, allow_inf_nan=False
    )
    incremental_roas: Optional[Decimal] = Field(
        default=None, ge=_ZERO, allow_inf_nan=False
    )
    platform_roas: Optional[Decimal] = Field(
        default=None, ge=_ZERO, allow_inf_nan=False
    )


class LiftExperimentAuditInput(BaseModel):
    """Input payload for 8.4 Conversion Lift & Geo-Holdout audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    monthly_ad_spend: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    experiments: list[LiftExperimentInput] = Field(default_factory=list)


class LiftExperimentFinding(BaseModel):
    """Per-experiment 8.4 Lift / Geo-Holdout finding."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    experiment_id: str
    method: Literal["META_CONVERSION_LIFT", "DIY_GEO_HOLDOUT"]
    attribution_multiplier: Optional[Decimal] = None
    codes: list[str] = Field(default_factory=list)
    recommendation: str


class LiftExperimentAuditReport(BaseModel):
    """8.4 Conversion Lift & Geo-Holdout audit report."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    experiments_checked: int
    avg_attribution_multiplier: Optional[Decimal] = None
    findings: list[LiftExperimentFinding] = Field(default_factory=list)
    passed: bool
    warnings: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# 8.5 Business P&L & Cash-Flow Audit Checklist
# ---------------------------------------------------------------------------


class PnlCashflowInput(BaseModel):
    """Input payload for 8.5 Business P&L & Cash-Flow Break-Even audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    aov: Decimal = Field(gt=_ZERO, allow_inf_nan=False)
    cogs_and_packaging: Decimal = Field(ge=_ZERO, allow_inf_nan=False)
    shipping_and_return_loss: Decimal = Field(ge=_ZERO, allow_inf_nan=False)
    gateway_or_cod_fee_pct: Decimal = Field(
        default=Decimal("2.00"), ge=_ZERO, le=_HUNDRED, allow_inf_nan=False
    )
    gateway_or_cod_fee_amount: Optional[Decimal] = Field(
        default=None, ge=_ZERO, allow_inf_nan=False
    )
    desired_net_profit_per_order: Decimal = Field(
        default=_ZERO, ge=_ZERO, allow_inf_nan=False
    )
    delivery_success_rate: Decimal = Field(
        default=Decimal("1.00"), gt=_ZERO, le=_ONE, allow_inf_nan=False
    )
    working_capital_days: int = Field(default=21, ge=0)
    courier_payout_cycle_days: int = Field(default=7, ge=0)
    current_cpa: Optional[Decimal] = Field(default=None, ge=_ZERO, allow_inf_nan=False)
    current_roas: Optional[Decimal] = Field(default=None, ge=_ZERO, allow_inf_nan=False)


class PnlCashflowAuditReport(BaseModel):
    """8.5 Business P&L & Cash-Flow audit report."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    aov: Decimal
    gateway_fee_amount: Decimal
    pre_ad_margin: Decimal
    gross_margin_pct: Decimal
    delivery_adjusted_margin: Decimal
    break_even_cpa: Decimal
    break_even_roas: Decimal
    target_cpa: Decimal
    target_roas: Decimal
    passed: bool
    warnings: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Unified Chapter 8 Input & Report
# ---------------------------------------------------------------------------


class Chapter8IncrementalityMerInput(BaseModel):
    """Unified input payload for Chapter 8 Incrementality, MER & P&L audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_account_id: str = ""
    incrementality: Optional[IncrementalityAuditInput] = None
    mer_ledger: Optional[MerAuditInput] = None
    cannibalization: Optional[CannibalizationAuditInput] = None
    lift_experiments: Optional[LiftExperimentAuditInput] = None
    pnl_cashflow: Optional[PnlCashflowInput] = None


class Chapter8IncrementalityMerReport(BaseModel):
    """Unified Chapter 8 Incrementality, MER & P&L audit report."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_account_id: str = ""
    incrementality_report: Optional[IncrementalityAuditReport] = None
    mer_report: Optional[MerAuditReport] = None
    cannibalization_report: Optional[CannibalizationAuditReport] = None
    lift_experiments_report: Optional[LiftExperimentAuditReport] = None
    pnl_cashflow_report: Optional[PnlCashflowAuditReport] = None
    scaling_blocked: bool = False
    priority_fix_plan: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    passed: bool
    overall_passed: bool
    summary: str


# ---------------------------------------------------------------------------
# Auditor Implementation
# ---------------------------------------------------------------------------


class Chapter8IncrementalityMerAuditor:
    """Pure-Decimal auditor for Chapter 8 (8.1 - 8.5)."""

    def audit_incrementality(self, inp: IncrementalityAuditInput) -> IncrementalityAuditReport:
        """8.1 Audit view-through inflation (1dV vs 7dC) and spend-vs-store-revenue coupling."""
        if not inp.observations:
            return IncrementalityAuditReport(
                periods_checked=0,
                avg_view_through_share_pct=_q2(_ZERO),
                flagged_periods=[],
                findings=[],
                passed=True,
                warnings=["No incrementality observations provided for 8.1 audit."],
                issues=[],
            )

        findings: list[IncrementalityPeriodFinding] = []
        flagged_periods: list[str] = []
        warnings: list[str] = []
        issues: list[str] = []
        v_shares: list[Decimal] = []

        for obs in inp.observations:
            reported_total = (
                obs.reported_revenue_total
                if obs.reported_revenue_total is not None
                else obs.reported_revenue_7dc + obs.reported_revenue_1dv
            )
            v_share = _pct(obs.reported_revenue_1dv, reported_total)
            v_shares.append(v_share)
            p_roas = _q2(reported_total / obs.meta_spend) if obs.meta_spend > _ZERO else _q2(_ZERO)
            codes: list[str] = []
            recs: list[str] = []

            if obs.reported_revenue_1dv > reported_total and reported_total > _ZERO:
                codes.append("VIEW_THROUGH_EXCEEDS_TOTAL")
                issues.append(
                    f"[8.1 Incrementality] Period '{obs.period_label}': 1dV revenue {obs.reported_revenue_1dv} > reported total {reported_total}."
                )
            elif reported_total > _ZERO and (obs.reported_revenue_7dc + obs.reported_revenue_1dv) == _ZERO:
                warnings.append(
                    f"[8.1 Incrementality] Period '{obs.period_label}': reported_revenue_total={reported_total} has no 7dC/1dV breakdown."
                )

            if obs.total_store_revenue > _ZERO and obs.new_customer_revenue > obs.total_store_revenue:
                codes.append("NEW_CUSTOMER_REVENUE_EXCEEDS_STORE_REVENUE")
                issues.append(
                    f"[8.1 Incrementality] Period '{obs.period_label}': new_customer_revenue {obs.new_customer_revenue} > total_store_revenue {obs.total_store_revenue}."
                )

            if v_share > _MAX_VIEW_THROUGH_SHARE_PCT:
                codes.append("HIGH_VIEW_THROUGH_INFLATION")
                msg = (
                    f"[8.1 Incrementality] Period '{obs.period_label}': 1dV share is {v_share}% "
                    f"(> {_MAX_VIEW_THROUGH_SHARE_PCT}%), indicating view-through organic inflation."
                )
                issues.append(msg)
                recs.append("Compare 1dV vs 7dC in Attribution Settings and isolate incremental lift.")

            if obs.total_store_revenue > _ZERO and reported_total > obs.total_store_revenue:
                codes.append("PLATFORM_REVENUE_EXCEEDS_STORE_REVENUE")
                msg = (
                    f"[8.1 Incrementality] Period '{obs.period_label}': Meta reported revenue "
                    f"{reported_total} > total store revenue {obs.total_store_revenue}."
                )
                issues.append(msg)
                recs.append("Audit pixel/CAPI deduplication and cross-channel attribution overlap.")

            if (
                obs.retargeting_holdout_city_revenue_drop_pct is not None
                and obs.retargeting_holdout_city_revenue_drop_pct <= _HOLDOUT_MIN_DROP_PCT
            ):
                codes.append("RETARGETING_NON_INCREMENTAL")
                msg = (
                    f"[8.1 Incrementality] Period '{obs.period_label}': City retargeting holdout "
                    f"revenue drop was only {obs.retargeting_holdout_city_revenue_drop_pct}% (<= 2%)."
                )
                issues.append(msg)
                recs.append("Reallocate non-incremental retargeting spend to cold prospecting.")

            if codes:
                flagged_periods.append(obs.period_label)

            findings.append(
                IncrementalityPeriodFinding(
                    period_label=obs.period_label,
                    meta_spend=obs.meta_spend,
                    reported_revenue_total=reported_total,
                    view_through_share_pct=v_share,
                    platform_roas=p_roas,
                    codes=codes,
                    recommendation=" ".join(recs) if recs else "Incrementality signals within normal bounds.",
                )
            )

        if len(inp.observations) >= 2:
            pairs = list(zip(inp.observations[:-1], inp.observations[1:]))
            if len(inp.observations) > 2:
                pairs.append((inp.observations[0], inp.observations[-1]))
            for prev_obs, curr_obs in pairs:
                if prev_obs.meta_spend > _ZERO and prev_obs.total_store_revenue > _ZERO:
                    spend_delta_pct = _pct(curr_obs.meta_spend - prev_obs.meta_spend, prev_obs.meta_spend)
                    store_delta_pct = _pct(
                        curr_obs.total_store_revenue - prev_obs.total_store_revenue,
                        prev_obs.total_store_revenue,
                    )
                    if (
                        abs(spend_delta_pct) >= _SPEND_CHANGE_THRESHOLD_PCT
                        and abs(store_delta_pct) < _REVENUE_FLAT_THRESHOLD_PCT
                    ):
                        issues.append(
                            f"[8.1 Organic Baseline] Meta spend changed {spend_delta_pct}% ({prev_obs.period_label}->{curr_obs.period_label}) "
                            f"while total store revenue moved only {store_delta_pct}% — strong organic baseline masking incrementality."
                        )
                        if curr_obs.period_label not in flagged_periods:
                            flagged_periods.append(curr_obs.period_label)
                        break

        avg_v_share = _q2(sum(v_shares, _ZERO) / Decimal(len(v_shares)))
        return IncrementalityAuditReport(
            periods_checked=len(inp.observations),
            avg_view_through_share_pct=avg_v_share,
            flagged_periods=flagged_periods,
            findings=findings,
            passed=len(issues) == 0,
            warnings=warnings,
            issues=issues,
        )

    def audit_mer_ledger(self, inp: MerAuditInput) -> MerAuditReport:
        """8.2 Audit North-Star MER, aMER, and nCAC against platform ROAS."""
        if not inp.days:
            return MerAuditReport(
                days_checked=0,
                total_net_revenue=_q2(_ZERO),
                total_new_customer_revenue=_q2(_ZERO),
                total_ad_spend=_q2(_ZERO),
                total_new_customers=0,
                blended_mer=_q2(_ZERO),
                blended_amer=_q2(_ZERO),
                blended_ncac=None,
                overall_verdict="HOLD_MONITOR",
                discrepancy_days=[],
                findings=[],
                passed=True,
                warnings=["No MER ledger days provided for 8.2 audit."],
                issues=[],
            )

        total_rev = _ZERO
        total_new_rev = _ZERO
        total_spend = _ZERO
        total_new_cust = 0
        discrepancy_days: list[str] = []
        findings: list[MerDayFinding] = []
        warnings: list[str] = []
        issues: list[str] = []

        for day in inp.days:
            total_rev += day.total_net_revenue
            total_new_rev += day.new_customer_revenue
            total_spend += day.total_ad_spend
            total_new_cust += day.new_customers_count

            codes: list[str] = []
            if day.new_customer_revenue > day.total_net_revenue:
                codes.append("NEW_REVENUE_EXCEEDS_TOTAL")
                issues.append(
                    f"[8.2 MER Ledger] Day '{day.date_label}': new_customer_revenue "
                    f"{day.new_customer_revenue} > total_net_revenue {day.total_net_revenue}."
                )

            if day.total_ad_spend > _ZERO:
                d_mer = _q2(day.total_net_revenue / day.total_ad_spend)
                d_amer = _q2(day.new_customer_revenue / day.total_ad_spend)
            else:
                d_mer = _q2(_ZERO)
                d_amer = _q2(_ZERO)
                warnings.append(f"[8.2 MER Ledger] Day '{day.date_label}' has zero ad spend.")

            d_ncac = (
                _q2(day.total_ad_spend / Decimal(day.new_customers_count))
                if day.new_customers_count > 0
                else None
            )

            if (
                day.platform_reported_roas is not None
                and day.platform_reported_roas >= inp.high_platform_roas_threshold
                and d_mer <= inp.audit_max_mer
                and day.total_ad_spend > _ZERO
            ):
                verdict: MerVerdict = "AUDIT_DISCREPANCY"
                codes.append("MER_PLATFORM_DISCREPANCY")
                discrepancy_days.append(day.date_label)
                issues.append(
                    f"[8.2 MER Discrepancy] Day '{day.date_label}': Platform ROAS {day.platform_reported_roas}x "
                    f">= {inp.high_platform_roas_threshold}x while MER is {d_mer}x <= {inp.audit_max_mer}x."
                )
            elif d_mer >= inp.scale_min_mer and d_amer >= inp.scale_min_amer:
                verdict = "SCALE_ECOSYSTEM_HEALTHY"
            elif day.total_ad_spend > _ZERO and d_mer < inp.audit_max_mer:
                verdict = "BELOW_ECOSYSTEM_FLOOR"
                codes.append("MER_BELOW_FLOOR")
                issues.append(
                    f"[8.2 MER Floor] Day '{day.date_label}': MER {d_mer}x < {inp.audit_max_mer}x floor."
                )
            else:
                verdict = "HOLD_MONITOR"

            findings.append(
                MerDayFinding(
                    date_label=day.date_label,
                    mer=d_mer,
                    amer=d_amer,
                    ncac=d_ncac,
                    verdict=verdict,
                    codes=codes,
                )
            )

        blended_mer = _q2(total_rev / total_spend) if total_spend > _ZERO else _q2(_ZERO)
        blended_amer = _q2(total_new_rev / total_spend) if total_spend > _ZERO else _q2(_ZERO)
        blended_ncac = (
            _q2(total_spend / Decimal(total_new_cust)) if total_new_cust > 0 else None
        )
        if total_spend > _ZERO and total_new_cust == 0:
            if inp.target_ncac is not None:
                issues.append(
                    f"[8.2 nCAC Breach] Total ad spend {total_spend} produced 0 new customers (target nCAC {inp.target_ncac})."
                )
            else:
                warnings.append("[8.2 MER Ledger] Total ad spend > 0 with 0 new customers; nCAC undefined.")
        if total_new_rev > _ZERO and total_new_cust == 0:
            issues.append(
                f"[8.2 MER Ledger] New customer revenue {total_new_rev} > 0 with 0 new_customers_count."
            )

        if inp.target_ncac is not None and blended_ncac is not None and blended_ncac > inp.target_ncac:
            issues.append(
                f"[8.2 nCAC Breach] Blended nCAC {blended_ncac} > Target nCAC {inp.target_ncac}."
            )

        if discrepancy_days:
            overall_verdict: MerVerdict = "AUDIT_DISCREPANCY"
        elif total_spend > _ZERO and blended_mer < inp.audit_max_mer:
            overall_verdict = "BELOW_ECOSYSTEM_FLOOR"
        elif blended_mer >= inp.scale_min_mer and blended_amer >= inp.scale_min_amer and len(issues) == 0:
            overall_verdict = "SCALE_ECOSYSTEM_HEALTHY"
        else:
            overall_verdict = "HOLD_MONITOR"

        return MerAuditReport(
            days_checked=len(inp.days),
            total_net_revenue=_q2(total_rev),
            total_new_customer_revenue=_q2(total_new_rev),
            total_ad_spend=_q2(total_spend),
            total_new_customers=total_new_cust,
            blended_mer=blended_mer,
            blended_amer=blended_amer,
            blended_ncac=blended_ncac,
            overall_verdict=overall_verdict,
            discrepancy_days=discrepancy_days,
            findings=findings,
            passed=len(issues) == 0,
            warnings=warnings,
            issues=issues,
        )

    def audit_cannibalization(self, inp: CannibalizationAuditInput) -> CannibalizationAuditReport:
        """8.3 Audit retargeting trap, 180-day purchaser exclusions, and ASC existing customer cap."""
        active_campaigns = [
            c for c in inp.campaigns if _norm_upper(c.effective_status, "ACTIVE") not in _INACTIVE_STATUSES
        ]
        inactive_count = len(inp.campaigns) - len(active_campaigns)
        warnings: list[str] = []
        if inactive_count > 0:
            warnings.append(f"[8.3 Cannibalization] Excluded {inactive_count} inactive campaign(s).")

        if not active_campaigns:
            return CannibalizationAuditReport(
                active_campaigns_checked=0,
                total_active_budget=_q2(_ZERO),
                retargeting_budget_share_pct=_q2(_ZERO),
                cannibalizing_campaign_ids=[],
                findings=[],
                passed=True,
                warnings=warnings or ["No active campaigns provided for 8.3 Cannibalization audit."],
                issues=[],
            )

        total_budget = sum((c.daily_budget for c in active_campaigns), _ZERO)
        retargeting_budget = sum(
            (c.daily_budget for c in active_campaigns if c.campaign_role == "RETARGETING"),
            _ZERO,
        )
        retargeting_share_pct = _pct(retargeting_budget, total_budget)

        issues: list[str] = []
        findings: list[CannibalizationCampaignFinding] = []
        cannibalizing_ids: list[str] = []

        if retargeting_share_pct > _MAX_RETARGETING_BUDGET_SHARE_PCT:
            issues.append(
                f"[8.3 Retargeting Trap] Retargeting budget share is {retargeting_share_pct}% "
                f"(> {_MAX_RETARGETING_BUDGET_SHARE_PCT}%); cap dedicated retargeting at 5%-10%."
            )

        for camp in active_campaigns:
            codes: list[str] = []
            recs: list[str] = []

            if camp.campaign_role == "COLD_PROSPECTING" and not camp.excludes_180d_purchasers:
                codes.append("MISSING_180D_PURCHASER_EXCLUSION")
                issues.append(
                    f"[8.3 Exclusion] Cold campaign '{camp.campaign_id}' does not exclude 180-Day Purchasers."
                )
                recs.append("Exclude 180-Day Purchasers from cold prospecting ad sets.")

            if camp.campaign_role == "ASC":
                if camp.existing_customer_budget_cap_pct is not None:
                    if camp.existing_customer_budget_cap_pct > _MAX_ASC_EXISTING_CAP_PCT:
                        codes.append("ASC_EXISTING_CAP_VIOLATION")
                        issues.append(
                            f"[8.3 ASC Cap] ASC campaign '{camp.campaign_id}' existing customer budget cap is "
                            f"{camp.existing_customer_budget_cap_pct}% (> 10%)."
                        )
                        recs.append("Cap existing customer spend to 0%-10% via v27.0 Audience Segments.")
                elif camp.asc_new_audience_spend_pct is None:
                    codes.append("ASC_AUDIENCE_SEGMENT_UNVERIFIED")
                    issues.append(
                        f"[8.3 ASC Segment] ASC campaign '{camp.campaign_id}' missing v27.0 "
                        "asc_new_audience_spend_pct telemetry to verify <= 10% existing customer share."
                    )
                    recs.append("Provide v27.0 user_segment_key breakdown confirming >= 85% new audience spend.")

                if (
                    camp.asc_new_audience_spend_pct is not None
                    and camp.asc_new_audience_spend_pct < _MIN_ASC_NEW_AUDIENCE_PCT
                ):
                    codes.append("ASC_NEW_AUDIENCE_SHARE_LOW")
                    issues.append(
                        f"[8.3 ASC New Share] ASC campaign '{camp.campaign_id}' new audience spend is "
                        f"{camp.asc_new_audience_spend_pct}% (< 85%)."
                    )
                    recs.append("Tighten ASC Audience Segments so 85%-95%+ spend goes to new customers.")

            if camp.campaign_role == "RETARGETING" and not camp.has_social_proof_or_guarantee_creative:
                codes.append("RETARGETING_MISSING_PROOF_CREATIVE")
                warnings.append(
                    f"[8.3 Retargeting Creative] Campaign '{camp.campaign_id}' lacks review/guarantee creatives."
                )
                recs.append("Use customer reviews and guarantee creatives in retargeting.")

            if any(
                c in codes
                for c in (
                    "MISSING_180D_PURCHASER_EXCLUSION",
                    "ASC_EXISTING_CAP_VIOLATION",
                    "ASC_AUDIENCE_SEGMENT_UNVERIFIED",
                    "ASC_NEW_AUDIENCE_SHARE_LOW",
                )
            ):
                cannibalizing_ids.append(camp.campaign_id)

            findings.append(
                CannibalizationCampaignFinding(
                    campaign_id=camp.campaign_id,
                    campaign_name=camp.campaign_name,
                    campaign_role=camp.campaign_role,
                    effective_status=_norm_upper(camp.effective_status, "ACTIVE"),
                    codes=codes,
                    recommendation=" ".join(recs) if recs else "No cannibalization detected.",
                )
            )

        return CannibalizationAuditReport(
            active_campaigns_checked=len(active_campaigns),
            total_active_budget=_q2(total_budget),
            retargeting_budget_share_pct=retargeting_share_pct,
            cannibalizing_campaign_ids=cannibalizing_ids,
            findings=findings,
            passed=len(issues) == 0,
            warnings=warnings,
            issues=issues,
        )

    def audit_lift_experiments(self, inp: LiftExperimentAuditInput) -> LiftExperimentAuditReport:
        """8.4 Audit Meta Conversion Lift & DIY Geo-Holdout tests and Attribution Multiplier."""
        issues: list[str] = []
        warnings: list[str] = []
        findings: list[LiftExperimentFinding] = []
        multipliers: list[Decimal] = []

        if inp.monthly_ad_spend >= _MIN_MONTHLY_SPEND_FOR_LIFT and not inp.experiments:
            issues.append(
                f"[8.4 Conversion Lift] Monthly spend {inp.monthly_ad_spend} >= {_MIN_MONTHLY_SPEND_FOR_LIFT} "
                "with 0 causal Conversion Lift or Geo-Holdout experiments."
            )

        for exp in inp.experiments:
            codes: list[str] = []
            recs: list[str] = []

            if exp.duration_days < _MIN_LIFT_DURATION_DAYS:
                codes.append("UNDERPOWERED_DURATION")
                issues.append(
                    f"[8.4 Lift Duration] Experiment '{exp.experiment_id}' ran {exp.duration_days}d (< 14d minimum)."
                )
                recs.append("Run Conversion Lift / Geo-Holdout for 14-28 days.")

            if exp.holdout_pct <= _ZERO or exp.holdout_pct > _MAX_HOLDOUT_PCT:
                codes.append("INVALID_HOLDOUT_PCT")
                issues.append(
                    f"[8.4 Holdout %] Experiment '{exp.experiment_id}' holdout {exp.holdout_pct}% "
                    "outside valid (0%, 25%] range (standard 10%)."
                )
                recs.append("Configure a ~10% Holdout Group in Meta Experiments.")

            if exp.method == "DIY_GEO_HOLDOUT" and not exp.geo_holdout_excluded_from_ads:
                codes.append("GEO_HOLDOUT_NOT_EXCLUDED")
                issues.append(
                    f"[8.4 Geo Holdout] Experiment '{exp.experiment_id}' failed to Exclude Location on holdout city."
                )
                recs.append("Exclude holdout city in ad set location targeting.")

            if exp.holdout_contaminated_by_promo_or_email:
                codes.append("HOLDOUT_CONTAMINATED")
                issues.append(
                    f"[8.4 Holdout Contamination] Experiment '{exp.experiment_id}' had separate email/promo in holdout."
                )
                recs.append("Keep email and promo cadence identical across test and holdout geos.")

            if (
                exp.statistical_confidence_pct is not None
                and exp.statistical_confidence_pct < _MIN_STAT_CONFIDENCE_PCT
            ):
                codes.append("LOW_STATISTICAL_CONFIDENCE")
                warnings.append(
                    f"[8.4 Confidence] Experiment '{exp.experiment_id}' confidence {exp.statistical_confidence_pct}% < 80%."
                )
                recs.append("Extend test window or increase spend to reach statistical power.")

            multiplier: Optional[Decimal] = None
            if (
                exp.incremental_roas is not None
                and exp.platform_roas is not None
                and exp.platform_roas > _ZERO
            ):
                multiplier = _q2(exp.incremental_roas / exp.platform_roas)
                multipliers.append(multiplier)
                if multiplier < _MIN_ATTRIBUTION_MULTIPLIER:
                    codes.append("SEVERE_PLATFORM_OVERATTRIBUTION")
                    issues.append(
                        f"[8.4 Attribution Multiplier] Experiment '{exp.experiment_id}' multiplier is "
                        f"{multiplier} (< 0.50); platform ROAS heavily overstates incremental lift."
                    )
                    recs.append("Discount platform ROAS by Attribution Multiplier for budget planning.")

            findings.append(
                LiftExperimentFinding(
                    experiment_id=exp.experiment_id,
                    method=exp.method,
                    attribution_multiplier=multiplier,
                    codes=codes,
                    recommendation=" ".join(recs) if recs else "Experiment setup meets causal lift standards.",
                )
            )

        avg_mult = (
            _q2(sum(multipliers, _ZERO) / Decimal(len(multipliers)))
            if multipliers
            else None
        )
        return LiftExperimentAuditReport(
            experiments_checked=len(inp.experiments),
            avg_attribution_multiplier=avg_mult,
            findings=findings,
            passed=len(issues) == 0,
            warnings=warnings,
            issues=issues,
        )

    def audit_pnl_cashflow(self, inp: PnlCashflowInput) -> PnlCashflowAuditReport:
        """8.5 Audit unit economics (COGS, COD return, Break-Even CPA/ROAS) and Cash Conversion Cycle."""
        issues: list[str] = []
        warnings: list[str] = []

        fee_amount = (
            _q2(inp.gateway_or_cod_fee_amount)
            if inp.gateway_or_cod_fee_amount is not None
            else _q2((inp.aov * inp.gateway_or_cod_fee_pct) / _HUNDRED)
        )
        pre_ad_margin = _q2(
            inp.aov - inp.cogs_and_packaging - inp.shipping_and_return_loss - fee_amount
        )
        gross_margin_pct = _pct(pre_ad_margin, inp.aov)
        delivery_adjusted_margin = _q2(pre_ad_margin * inp.delivery_success_rate)

        if delivery_adjusted_margin <= _ZERO:
            issues.append(
                f"[8.5 P&L] Delivery-adjusted pre-ad margin is {delivery_adjusted_margin} (<= 0); "
                "unit economics cannot support ad spend."
            )
            break_even_cpa = _q2(_ZERO)
            break_even_roas = _q2(_ZERO)
            target_cpa = _q2(_ZERO)
            target_roas = _q2(_ZERO)
        else:
            break_even_cpa = delivery_adjusted_margin
            break_even_roas = _q2(inp.aov / break_even_cpa)
            raw_target_cpa = _q2(delivery_adjusted_margin - inp.desired_net_profit_per_order)
            if raw_target_cpa <= _ZERO:
                issues.append(
                    f"[8.5 Target Profit] Desired net profit {inp.desired_net_profit_per_order} >= "
                    f"delivery-adjusted margin {delivery_adjusted_margin}; Target CPA <= 0."
                )
                target_cpa = _q2(_ZERO)
                target_roas = _q2(_ZERO)
            else:
                target_cpa = raw_target_cpa
                target_roas = _q2(inp.aov / target_cpa)

        if inp.working_capital_days < _MIN_WORKING_CAPITAL_DAYS:
            issues.append(
                f"[8.5 Cash-Flow] Working capital {inp.working_capital_days}d < 14d minimum for COD/ad scaling."
            )

        if inp.courier_payout_cycle_days > inp.working_capital_days:
            issues.append(
                f"[8.5 Cash Conversion Cycle] Courier payout cycle ({inp.courier_payout_cycle_days}d) "
                f"> working capital ({inp.working_capital_days}d) — cash crunch risk."
            )

        if inp.current_cpa is not None and inp.current_cpa == _ZERO and (inp.current_roas is None or inp.current_roas == _ZERO):
            warnings.append(
                "[8.5 Telemetry] Current CPA is 0.00 with missing/0.00 ROAS (0 conversions or missing telemetry)."
            )

        if inp.current_cpa is not None and break_even_cpa > _ZERO and inp.current_cpa > break_even_cpa:
            issues.append(
                f"[8.5 P&L] Current CPA {inp.current_cpa} > Break-Even CPA {break_even_cpa}."
            )

        if inp.current_roas is not None and break_even_roas > _ZERO and inp.current_roas < break_even_roas:
            issues.append(
                f"[8.5 P&L] Current ROAS {inp.current_roas}x < Break-Even ROAS {break_even_roas}x."
            )

        if inp.delivery_success_rate < Decimal("0.85"):
            warnings.append(
                f"[8.5 COD Delivery] Delivery success rate {inp.delivery_success_rate} < 0.85; "
                f"delivery-adjusted margin is {delivery_adjusted_margin}."
            )

        return PnlCashflowAuditReport(
            aov=_q2(inp.aov),
            gateway_fee_amount=fee_amount,
            pre_ad_margin=pre_ad_margin,
            gross_margin_pct=gross_margin_pct,
            delivery_adjusted_margin=delivery_adjusted_margin,
            break_even_cpa=break_even_cpa,
            break_even_roas=break_even_roas,
            target_cpa=target_cpa,
            target_roas=target_roas,
            passed=len(issues) == 0,
            warnings=warnings,
            issues=issues,
        )

    def run_audit(self, inp: Chapter8IncrementalityMerInput) -> Chapter8IncrementalityMerReport:
        """Execute all provided Chapter 8 sub-audits and compute unified scaling/P&L verdict."""
        inc_rep = self.audit_incrementality(inp.incrementality) if inp.incrementality is not None else None
        mer_rep = self.audit_mer_ledger(inp.mer_ledger) if inp.mer_ledger is not None else None
        can_rep = self.audit_cannibalization(inp.cannibalization) if inp.cannibalization is not None else None
        lift_rep = self.audit_lift_experiments(inp.lift_experiments) if inp.lift_experiments is not None else None
        pnl_rep = self.audit_pnl_cashflow(inp.pnl_cashflow) if inp.pnl_cashflow is not None else None

        sub_reports = [r for r in (inc_rep, mer_rep, can_rep, lift_rep, pnl_rep) if r is not None]
        if not sub_reports:
            return Chapter8IncrementalityMerReport(
                ad_account_id=inp.ad_account_id,
                scaling_blocked=False,
                priority_fix_plan=[],
                warnings=["No Chapter 8 incrementality/MER/P&L telemetry sections provided."],
                passed=True,
                overall_passed=True,
                summary="Chapter 8: No incrementality/MER/P&L telemetry provided.",
            )

        all_warnings: list[str] = []
        priority_fix_plan: list[str] = []
        for rep in sub_reports:
            all_warnings.extend(rep.warnings)
            priority_fix_plan.extend(rep.issues)

        scaling_blocked = bool(
            (inc_rep is not None and not inc_rep.passed)
            or (mer_rep is not None and (not mer_rep.passed or mer_rep.overall_verdict in ("AUDIT_DISCREPANCY", "BELOW_ECOSYSTEM_FLOOR")))
            or (pnl_rep is not None and not pnl_rep.passed)
            or (can_rep is not None and not can_rep.passed)
            or (lift_rep is not None and not lift_rep.passed)
        )
        overall_passed = all(rep.passed for rep in sub_reports)

        summary = (
            f"Chapter 8 Incrementality & MER Audit ({inp.ad_account_id or 'account'}): "
            f"{'PASSED' if overall_passed else f'FAILED ({len(priority_fix_plan)} issue(s))'}, "
            f"scaling_blocked={scaling_blocked}, {len(all_warnings)} warning(s)."
        )

        return Chapter8IncrementalityMerReport(
            ad_account_id=inp.ad_account_id,
            incrementality_report=inc_rep,
            mer_report=mer_rep,
            cannibalization_report=can_rep,
            lift_experiments_report=lift_rep,
            pnl_cashflow_report=pnl_rep,
            scaling_blocked=scaling_blocked,
            priority_fix_plan=priority_fix_plan,
            warnings=all_warnings,
            passed=overall_passed,
            overall_passed=overall_passed,
            summary=summary,
        )

    def audit(self, inp: Chapter8IncrementalityMerInput) -> Chapter8IncrementalityMerReport:
        """Alias for run_audit matching Chapters 5-7 convention."""
        return self.run_audit(inp)
