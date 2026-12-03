"""Chapter 7: Practical Budget Scaling Rules, Marginal Saturation & Pre-Scaling Danger Zone Auditor.

Implements Master Meta Ads Engineering Handbook Chapter 7 (Sections 7.1 - 7.5)
with Meta Marketing API v27.0 (2025/2026) mechanics:
- 7.1 Vertical Scaling (Safe 20%-25% / 48-72h rule, 00:01 AM window, Surfing Scaling, Budget Shock, Pullback)
- 7.2 Horizontal Scaling (4 True Pillars vs. Dumb Duplication & Self-Cannibalization)
- 7.3 Budget Saturation & Diminishing Returns (Marginal ROAS & Marginal CPA vs. Break-Even)
- 7.4 CBO vs. ABO Scaling Strategy (Sandbox/Geo ABO vs. Proven-Winner CBO/ASC & 3-day 15% min spend)
- 7.5 Scaling Danger Zone Audit Checklist (5 Mandatory Pre-Scaling Gates + 48-72h Pullback Protocol)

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

_SAFE_VERTICAL_MAX_PCT = Decimal("25.00")
_EXTREME_SURFING_PCT = Decimal("100.00")
_MAX_CUT_PCT = Decimal("30.00")
_CPA_PULLBACK_SURGE_PCT = Decimal("30.00")
_CANNIBALIZATION_PCT = Decimal("20.00")
_HERO_SKU_CONCENTRATION_PCT = Decimal("75.00")
_DANGER_ZONE_SCALE_PCT = Decimal("50.00")
_MIN_INVENTORY_DAYS = Decimal("30")
_MAX_MOBILE_LOAD_SECONDS = Decimal("3.00")
_MIN_PRE_SCALE_EMQ = Decimal("7.50")
_MAX_TEMP_MIN_SPEND_PCT = Decimal("25.00")

_CAP_BID_STRATEGIES = frozenset(
    {
        "COST_CAP",
        "BID_CAP",
        "LOWEST_COST_WITH_BID_CAP",
        "COST_PER_RESULT_GOAL",
    }
)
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
_ABO_REQUIRED_ROLES = frozenset({"SANDBOX_TEST", "GEO_GUARANTEE"})
_CBO_REQUIRED_ROLES = frozenset({"MAIN_SCALE", "ASC"})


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
# 7.1 Vertical Scaling (20% Rule vs. Surfing Scaling & Budget Shock)
# ---------------------------------------------------------------------------


class VerticalScalingCampaignInput(BaseModel):
    """Per-campaign telemetry for 7.1 Vertical Scaling audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    campaign_id: str
    campaign_name: str = ""
    effective_status: str = "ACTIVE"
    bid_strategy: str = "HIGHEST_VOLUME"
    previous_daily_budget: Decimal = Field(gt=_ZERO, allow_inf_nan=False)
    new_daily_budget: Decimal = Field(gt=_ZERO, allow_inf_nan=False)
    hours_since_last_budget_change: int = Field(default=72, ge=0)
    stable_days_prior: int = Field(default=3, ge=0)
    purchases_last_3d: int = Field(default=12, ge=0)
    roas_last_3d: Optional[Decimal] = Field(default=None, ge=_ZERO, allow_inf_nan=False)
    target_roas: Optional[Decimal] = Field(default=None, gt=_ZERO, allow_inf_nan=False)
    cpa_before_scale: Optional[Decimal] = Field(default=None, ge=_ZERO, allow_inf_nan=False)
    cpa_after_scale: Optional[Decimal] = Field(default=None, ge=_ZERO, allow_inf_nan=False)
    hours_post_scale: int = Field(default=0, ge=0)
    change_hour_local: int = Field(default=0, ge=0, le=23)
    change_minute_local: int = Field(default=1, ge=0, le=59)
    is_peak_event_day: bool = False
    automated_rule_configured: bool = True
    max_daily_budget_cap: Optional[Decimal] = Field(default=None, gt=_ZERO, allow_inf_nan=False)


class VerticalScalingAuditInput(BaseModel):
    """Input payload for 7.1 Vertical Scaling audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    campaigns: list[VerticalScalingCampaignInput] = Field(default_factory=list)


class VerticalScalingCampaignFinding(BaseModel):
    """Per-campaign 7.1 Vertical Scaling verdict."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    campaign_id: str
    campaign_name: str
    effective_status: str
    scaling_mode: Literal[
        "EXCLUDED_INACTIVE",
        "SAFE_VERTICAL_20_RULE",
        "SURFING_FAST_SCALE",
        "BUDGET_SHOCK",
        "SAFE_REDUCTION",
        "ABRUPT_SLASH",
        "PULLBACK_REQUIRED",
        "HOLD_NO_CHANGE",
    ]
    budget_change_pct: Decimal
    cpa_change_pct: Optional[Decimal] = None
    pullback_required: bool = False
    codes: list[str] = Field(default_factory=list)
    recommendation: str


class VerticalScalingAuditReport(BaseModel):
    """7.1 Vertical Scaling audit report."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    active_campaigns_checked: int
    pullback_campaign_ids: list[str] = Field(default_factory=list)
    shock_campaign_ids: list[str] = Field(default_factory=list)
    findings: list[VerticalScalingCampaignFinding] = Field(default_factory=list)
    passed: bool
    warnings: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# 7.2 Horizontal Scaling (4 True Pillars vs. Dumb Duplication)
# ---------------------------------------------------------------------------


HorizontalPillar = Literal[
    "NEW_OFFER_BUNDLE",
    "SECONDARY_BESTSELLER_DPA",
    "NEW_GEO",
    "BID_DIVERSIFICATION",
    "EXACT_DUPLICATE",
]


class HorizontalScalingCampaignInput(BaseModel):
    """Per-expansion-campaign telemetry for 7.2 Horizontal Scaling audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    campaign_id: str
    pillar: HorizontalPillar
    distinct_offer_or_landing_page: bool = False
    distinct_product_or_catalog_set: bool = False
    distinct_geo: bool = False
    distinct_bid_strategy: bool = False
    days_running: int = Field(default=7, ge=0)
    account_spend_before: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    account_spend_after: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    account_revenue_before: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    account_revenue_after: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    legacy_campaign_revenue_drop_pct: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    auction_overlap_pct: Decimal = Field(default=_ZERO, ge=_ZERO, le=_HUNDRED, allow_inf_nan=False)


class HorizontalScalingInput(BaseModel):
    """Input payload for 7.2 Horizontal Scaling audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    campaigns: list[HorizontalScalingCampaignInput] = Field(default_factory=list)
    main_campaign_at_vertical_ceiling: bool = False
    single_hero_sku_revenue_share_pct: Decimal = Field(
        default=_ZERO, ge=_ZERO, le=_HUNDRED, allow_inf_nan=False
    )


class HorizontalCampaignFinding(BaseModel):
    """Per-campaign 7.2 Horizontal Scaling diagnosis."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    campaign_id: str
    pillar: HorizontalPillar
    is_true_horizontal: bool
    cannibalizing: bool
    incremental_revenue_delta: Decimal
    codes: list[str] = Field(default_factory=list)
    recommendation: str


class HorizontalScalingReport(BaseModel):
    """7.2 Horizontal Scaling audit report."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    findings: list[HorizontalCampaignFinding] = Field(default_factory=list)
    dumb_duplication_ids: list[str] = Field(default_factory=list)
    passed: bool
    warnings: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# 7.3 Budget Saturation & Marginal Return Decline (Diminishing Returns)
# ---------------------------------------------------------------------------


class MarginalSaturationPeriodInput(BaseModel):
    """Spend/revenue comparison before vs. after budget increase for 7.3."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    campaign_or_account_id: str
    baseline_spend: Decimal = Field(gt=_ZERO, allow_inf_nan=False)
    scaled_spend: Decimal = Field(ge=_ZERO, allow_inf_nan=False)
    baseline_revenue: Decimal = Field(ge=_ZERO, allow_inf_nan=False)
    scaled_revenue: Decimal = Field(ge=_ZERO, allow_inf_nan=False)
    baseline_conversions: int = Field(default=0, ge=0)
    scaled_conversions: int = Field(default=0, ge=0)
    break_even_roas: Decimal = Field(gt=_ZERO, allow_inf_nan=False)
    break_even_cpa: Optional[Decimal] = Field(default=None, gt=_ZERO, allow_inf_nan=False)
    days_since_scale: int = Field(default=7, ge=0)


class MarginalSaturationInput(BaseModel):
    """Input payload for 7.3 Budget Saturation & Marginal Return Decline audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    periods: list[MarginalSaturationPeriodInput] = Field(default_factory=list)


class MarginalSaturationFinding(BaseModel):
    """Per-period Marginal ROAS / Marginal CPA calculation and saturation verdict."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    campaign_or_account_id: str
    incremental_spend: Decimal
    incremental_revenue: Decimal
    incremental_conversions: int
    baseline_roas: Decimal
    blended_roas_after: Decimal
    marginal_roas: Optional[Decimal] = None
    marginal_cpa: Optional[Decimal] = None
    saturation_hit: bool
    scaling_forbidden: bool
    recommendation: str


class MarginalSaturationReport(BaseModel):
    """7.3 Budget Saturation audit report."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    saturated_ids: list[str] = Field(default_factory=list)
    findings: list[MarginalSaturationFinding] = Field(default_factory=list)
    passed: bool
    warnings: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# 7.4 CBO vs. ABO Scaling Strategy
# ---------------------------------------------------------------------------


class CboAboCampaignInput(BaseModel):
    """Per-campaign budget optimization topology for 7.4."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    campaign_id: str
    role: Literal["SANDBOX_TEST", "GEO_GUARANTEE", "MAIN_SCALE", "ASC"]
    budget_optimization: Literal["CBO", "ABO"]
    campaign_roas: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    target_roas: Optional[Decimal] = Field(default=None, gt=_ZERO, allow_inf_nan=False)
    campaign_cpa: Optional[Decimal] = Field(default=None, ge=_ZERO, allow_inf_nan=False)
    target_cpa: Optional[Decimal] = Field(default=None, gt=_ZERO, allow_inf_nan=False)
    starved_new_adset_present: bool = False
    temp_min_spend_pct: Optional[Decimal] = Field(default=None, ge=_ZERO, le=_HUNDRED, allow_inf_nan=False)
    temp_min_spend_days: int = Field(default=0, ge=0)
    permanent_adset_spend_limits_count: int = Field(default=0, ge=0)
    evaluated_by_single_low_spend_adset: bool = False


class CboAboStrategyInput(BaseModel):
    """Input payload for 7.4 CBO vs. ABO strategy audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    campaigns: list[CboAboCampaignInput] = Field(default_factory=list)


class CboAboFinding(BaseModel):
    """Per-campaign 7.4 CBO vs. ABO diagnostic finding."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    campaign_id: str
    role: str
    budget_optimization: str
    compliant: bool
    codes: list[str] = Field(default_factory=list)
    recommendation: str


class CboAboStrategyReport(BaseModel):
    """7.4 CBO vs. ABO strategy audit report."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    findings: list[CboAboFinding] = Field(default_factory=list)
    passed: bool
    warnings: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# 7.5 Scaling Danger Zone Audit Checklist (5 Mandatory Pre-Scaling Gates)
# ---------------------------------------------------------------------------


class PreScalingDangerZoneInput(BaseModel):
    """Input payload for 7.5 Pre-Scaling 5-Gate Checklist & Pullback Protocol."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    planned_scale_increase_pct: Decimal = Field(default=Decimal("20.00"), ge=_ZERO, allow_inf_nan=False)
    is_major_sale_or_double_prep: bool = False

    # Gate 1: Billing & Limits
    card_balance_healthy: bool = True
    backup_credit_card_added: bool = True
    payment_decline_hold: bool = False
    asl_limit: Optional[Decimal] = Field(default=None, ge=_ZERO, allow_inf_nan=False)
    asl_spent: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    planned_30d_spend: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    daily_spending_limit_headroom_ok: bool = True

    # Gate 2: Inventory & Site Speed
    inventory_days_available: Decimal = Field(default=Decimal("30"), ge=_ZERO, allow_inf_nan=False)
    mobile_pagespeed_load_seconds: Decimal = Field(default=Decimal("2.00"), ge=_ZERO, allow_inf_nan=False)

    # Gate 3: Creative Backlog
    ready_tested_creatives_count: int = Field(default=3, ge=0)

    # Gate 4: Tracking & EMQ
    purchase_emq_score: Decimal = Field(default=Decimal("8.50"), ge=_ZERO, le=Decimal("10.00"), allow_inf_nan=False)
    tracking_errors_count: int = Field(default=0, ge=0)
    browser_and_server_green: bool = True

    # Gate 5: Automated Safety Net
    stop_loss_rule_configured: bool = True

    # Pullback Protocol (48-72h post-scale CPA > Break-Even)
    post_scale_hours: int = Field(default=0, ge=0)
    current_cpa: Optional[Decimal] = Field(default=None, ge=_ZERO, allow_inf_nan=False)
    break_even_cpa: Optional[Decimal] = Field(default=None, gt=_ZERO, allow_inf_nan=False)
    campaign_turned_off_instead_of_pullback: bool = False


class PreScalingGateResult(BaseModel):
    """Single pre-scaling gate result (Gate 1..5)."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    gate_number: int
    gate_name: str
    passed: bool
    issues: list[str] = Field(default_factory=list)
    remediation: str


class PreScalingDangerZoneReport(BaseModel):
    """7.5 Scaling Danger Zone Audit report."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    gates: list[PreScalingGateResult] = Field(default_factory=list)
    asl_remaining: Optional[Decimal] = None
    pullback_required: bool = False
    scaling_blocked: bool = False
    passed: bool
    warnings: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Unified Chapter 7 Input & Report
# ---------------------------------------------------------------------------


class Chapter7BudgetScalingInput(BaseModel):
    """Top-level Chapter 7 input DTO covering Sections 7.1 - 7.5."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_account_id: str = ""
    vertical_scaling: Optional[VerticalScalingAuditInput] = None
    horizontal_scaling: Optional[HorizontalScalingInput] = None
    marginal_saturation: Optional[MarginalSaturationInput] = None
    cbo_abo_strategy: Optional[CboAboStrategyInput] = None
    danger_zone: Optional[PreScalingDangerZoneInput] = None


class Chapter7BudgetScalingReport(BaseModel):
    """Aggregated Chapter 7 Budget Scaling audit report."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_account_id: str
    vertical_scaling_report: Optional[VerticalScalingAuditReport] = None
    horizontal_scaling_report: Optional[HorizontalScalingReport] = None
    marginal_saturation_report: Optional[MarginalSaturationReport] = None
    cbo_abo_report: Optional[CboAboStrategyReport] = None
    danger_zone_report: Optional[PreScalingDangerZoneReport] = None
    scaling_blocked: bool = False
    pullback_campaign_ids: list[str] = Field(default_factory=list)
    priority_fix_plan: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    passed: bool
    overall_passed: bool
    summary: str


# ---------------------------------------------------------------------------
# Chapter 7 Auditor Engine
# ---------------------------------------------------------------------------


class Chapter7BudgetScalingAuditor:
    """Deterministic auditor for Handbook Chapter 7 (Practical Budget Scaling Rules)."""

    def audit_vertical_scaling(self, inp: VerticalScalingAuditInput) -> VerticalScalingAuditReport:
        warnings: list[str] = []
        issues: list[str] = []
        findings: list[VerticalScalingCampaignFinding] = []
        pullback_ids: list[str] = []
        shock_ids: list[str] = []
        active_checked = 0

        for camp in inp.campaigns:
            status_norm = _norm_upper(camp.effective_status, "ACTIVE")
            change_pct = _pct(camp.new_daily_budget - camp.previous_daily_budget, camp.previous_daily_budget)
            cpa_change_pct: Optional[Decimal] = None
            zero_post_scale_cpa = False
            if camp.cpa_before_scale is not None and camp.cpa_before_scale > _ZERO and camp.cpa_after_scale is not None:
                if camp.cpa_after_scale > _ZERO:
                    cpa_change_pct = _pct(camp.cpa_after_scale - camp.cpa_before_scale, camp.cpa_before_scale)
                else:
                    zero_post_scale_cpa = True

            if status_norm in _INACTIVE_STATUSES:
                warnings.append(
                    f"[7.1] Campaign {camp.campaign_id} ({camp.campaign_name}) is {status_norm}; excluded from active vertical scaling check."
                )
                findings.append(
                    VerticalScalingCampaignFinding(
                        campaign_id=camp.campaign_id,
                        campaign_name=camp.campaign_name,
                        effective_status=status_norm,
                        scaling_mode="EXCLUDED_INACTIVE",
                        budget_change_pct=change_pct,
                        cpa_change_pct=cpa_change_pct,
                        pullback_required=False,
                        codes=[],
                        recommendation="Campaign inactive; verify tracking/inventory before relaunching.",
                    )
                )
                continue

            active_checked += 1
            codes: list[str] = []
            pullback_required = False
            mode: Literal[
                "SAFE_VERTICAL_20_RULE",
                "SURFING_FAST_SCALE",
                "BUDGET_SHOCK",
                "SAFE_REDUCTION",
                "ABRUPT_SLASH",
                "PULLBACK_REQUIRED",
                "HOLD_NO_CHANGE",
            ] = "HOLD_NO_CHANGE"

            bid_norm = _norm_upper(camp.bid_strategy, "HIGHEST_VOLUME")
            surfing_eligible = (bid_norm in _CAP_BID_STRATEGIES) or camp.is_peak_event_day

            if change_pct > _ZERO:
                in_midnight_window = camp.change_hour_local == 0 and camp.change_minute_local <= 30
                in_peak_morning = camp.is_peak_event_day and camp.change_hour_local <= 10
                if not in_midnight_window and not in_peak_morning:
                    codes.append("OFF_MIDNIGHT_BUDGET_EDIT")
                    issues.append(
                        f"[7.1] Campaign {camp.campaign_id}: budget increased at {camp.change_hour_local:02d}:{camp.change_minute_local:02d} "
                        "instead of 00:00-00:30 AM (causes uneven same-day spend spike)."
                    )

                if camp.hours_since_last_budget_change < 48:
                    codes.append("VERTICAL_COOLDOWN_VIOLATION")
                    issues.append(
                        f"[7.1] Campaign {camp.campaign_id}: scaled again after {camp.hours_since_last_budget_change}h (< 48h minimum; 72h recommended)."
                    )
                elif camp.hours_since_last_budget_change < 72:
                    warnings.append(
                        f"[7.1] Campaign {camp.campaign_id}: {camp.hours_since_last_budget_change}h since last change; 72h cadence is safer."
                    )

                if camp.stable_days_prior < 3 and not camp.is_peak_event_day:
                    codes.append("UNSTABLE_PRE_SCALE")
                    issues.append(
                        f"[7.1] Campaign {camp.campaign_id}: only {camp.stable_days_prior} stable day(s) prior to scaling (need 3-5 consecutive stable days)."
                    )

                if camp.purchases_last_3d <= 10 and not camp.is_peak_event_day:
                    codes.append("INSUFFICIENT_3D_PURCHASES")
                    issues.append(
                        f"[7.1] Campaign {camp.campaign_id}: {camp.purchases_last_3d} purchases in last 3 days (Automated Rule requires > 10)."
                    )

                if (
                    camp.roas_last_3d is not None
                    and camp.target_roas is not None
                    and camp.roas_last_3d < camp.target_roas
                ):
                    codes.append("ROAS_BELOW_TARGET_BEFORE_SCALE")
                    issues.append(
                        f"[7.1] Campaign {camp.campaign_id}: 3d ROAS {camp.roas_last_3d} < target {camp.target_roas}; freeze vertical scale."
                    )

                if change_pct > _SAFE_VERTICAL_MAX_PCT:
                    if not surfing_eligible:
                        mode = "BUDGET_SHOCK"
                        codes.append("BUDGET_SHOCK_RISK")
                        shock_ids.append(camp.campaign_id)
                        issues.append(
                            f"[7.1] Campaign {camp.campaign_id}: +{change_pct}% jump on {bid_norm} breaches 20%-25% Vertical Scaling limit (Budget Shock / Learning reset)."
                        )
                    elif change_pct > _EXTREME_SURFING_PCT:
                        mode = "BUDGET_SHOCK"
                        codes.append("EXTREME_SURFING_SHOCK")
                        shock_ids.append(camp.campaign_id)
                        issues.append(
                            f"[7.1] Campaign {camp.campaign_id}: +{change_pct}% Surfing scale exceeds 100% safe cap."
                        )
                    else:
                        mode = "SURFING_FAST_SCALE"
                        warnings.append(
                            f"[7.1] Campaign {camp.campaign_id}: Surfing Scaling +{change_pct}% permitted under {bid_norm}/peak event; monitor 72h pacing."
                        )
                else:
                    mode = "SAFE_VERTICAL_20_RULE"

                if not camp.automated_rule_configured:
                    warnings.append(
                        f"[7.1] Campaign {camp.campaign_id}: configure Automated Rule (+20% once every 3 days at 00:00-00:30 AM) with Maximum daily budget cap."
                    )
                elif camp.max_daily_budget_cap is None:
                    warnings.append(
                        f"[7.1] Campaign {camp.campaign_id}: Automated Rule active without Maximum daily budget cap."
                    )

                if camp.max_daily_budget_cap is not None and camp.new_daily_budget > camp.max_daily_budget_cap:
                    codes.append("EXCEEDS_MAX_DAILY_BUDGET_CAP")
                    issues.append(
                        f"[7.1] Campaign {camp.campaign_id}: new daily budget {camp.new_daily_budget} exceeds max cap {camp.max_daily_budget_cap}."
                    )

            elif change_pct < _ZERO:
                cut_pct = abs(change_pct)
                if cut_pct > _MAX_CUT_PCT:
                    mode = "ABRUPT_SLASH"
                    codes.append("ABRUPT_BUDGET_SLASH")
                    issues.append(
                        f"[7.1] Campaign {camp.campaign_id}: -{cut_pct}% cut exceeds 20%-30% safe step-down rule (never slash 80% abruptly)."
                    )
                else:
                    mode = "SAFE_REDUCTION"

            if zero_post_scale_cpa and change_pct > _ZERO:
                if camp.hours_post_scale >= 72:
                    pullback_required = True
                    mode = "PULLBACK_REQUIRED"
                    codes.append("ZERO_CONVERSION_POST_SCALE_PULLBACK")
                    pullback_ids.append(camp.campaign_id)
                    issues.append(
                        f"[7.1] Campaign {camp.campaign_id}: post-scale CPA is 0.00 (0 conversions) after {camp.hours_post_scale}h (>= 72h) — "
                        f"pull back to {camp.previous_daily_budget} at 00:01 AM."
                    )
                else:
                    warnings.append(
                        f"[7.1] Campaign {camp.campaign_id}: post-scale CPA is 0.00 (0 conversions recorded at {camp.hours_post_scale}h); monitor closely."
                    )
            elif cpa_change_pct is not None:
                if camp.hours_post_scale < 72 and cpa_change_pct > _ZERO and change_pct > _ZERO:
                    warnings.append(
                        f"[7.1] Campaign {camp.campaign_id}: only {camp.hours_post_scale}h post-scale; wait full 72h before judging CPA (+{cpa_change_pct}%)."
                    )
                elif camp.hours_post_scale >= 72 and cpa_change_pct >= _CPA_PULLBACK_SURGE_PCT:
                    pullback_required = True
                    mode = "PULLBACK_REQUIRED"
                    codes.append("CPA_SURGE_PULLBACK_REQUIRED")
                    pullback_ids.append(camp.campaign_id)
                    issues.append(
                        f"[7.1] Campaign {camp.campaign_id}: CPA +{cpa_change_pct}% >= +30% after {camp.hours_post_scale}h — pull back to {camp.previous_daily_budget} at 00:01 AM."
                    )

            rec = (
                "Pull back to previous stable daily budget at 00:01 AM and hold 48h."
                if pullback_required
                else (
                    "Revert budget shock immediately to <= +20%-25% step at 00:01 AM."
                    if mode == "BUDGET_SHOCK"
                    else (
                        "Step down only 20%-30% per 48-72h cycle."
                        if mode == "ABRUPT_SLASH"
                        else "Maintain 20% / 72h midnight scaling cadence with Automated Rule cap."
                    )
                )
            )
            findings.append(
                VerticalScalingCampaignFinding(
                    campaign_id=camp.campaign_id,
                    campaign_name=camp.campaign_name,
                    effective_status=status_norm,
                    scaling_mode=mode,
                    budget_change_pct=change_pct,
                    cpa_change_pct=cpa_change_pct,
                    pullback_required=pullback_required,
                    codes=codes,
                    recommendation=rec,
                )
            )

        return VerticalScalingAuditReport(
            active_campaigns_checked=active_checked,
            pullback_campaign_ids=pullback_ids,
            shock_campaign_ids=shock_ids,
            findings=findings,
            passed=len(issues) == 0,
            warnings=warnings,
            issues=issues,
        )

    def audit_horizontal_scaling(self, inp: HorizontalScalingInput) -> HorizontalScalingReport:
        warnings: list[str] = []
        issues: list[str] = []
        findings: list[HorizontalCampaignFinding] = []
        dumb_dup_ids: list[str] = []

        valid_horizontal_count = 0
        for camp in inp.campaigns:
            codes: list[str] = []
            pillar_flag_map = {
                "NEW_OFFER_BUNDLE": camp.distinct_offer_or_landing_page,
                "SECONDARY_BESTSELLER_DPA": camp.distinct_product_or_catalog_set,
                "NEW_GEO": camp.distinct_geo,
                "BID_DIVERSIFICATION": camp.distinct_bid_strategy,
            }
            has_differentiator = pillar_flag_map.get(camp.pillar, False)
            is_true = camp.pillar != "EXACT_DUPLICATE" and has_differentiator
            if not is_true:
                codes.append("DUMB_DUPLICATION")
                dumb_dup_ids.append(camp.campaign_id)
                issues.append(
                    f"[7.2] Campaign {camp.campaign_id}: Dumb Duplication detected (must diversify Offer/Bundle, Bestseller/DPA, Geo, or Bid Strategy)."
                )

            cannibalizing = (
                camp.auction_overlap_pct >= _CANNIBALIZATION_PCT
                or camp.legacy_campaign_revenue_drop_pct >= _CANNIBALIZATION_PCT
            )
            if is_true and not cannibalizing:
                valid_horizontal_count += 1
            if cannibalizing:
                codes.append("HORIZONTAL_SELF_CANNIBALIZATION")
                issues.append(
                    f"[7.2] Campaign {camp.campaign_id}: self-cannibalization detected (overlap={camp.auction_overlap_pct}%, legacy_drop={camp.legacy_campaign_revenue_drop_pct}%)."
                )

            rev_delta = _q2(camp.account_revenue_after - camp.account_revenue_before)
            spend_delta = _q2(camp.account_spend_after - camp.account_spend_before)
            if camp.days_running >= 7 and spend_delta > _ZERO and rev_delta <= _ZERO:
                codes.append("NON_INCREMENTAL_HORIZONTAL_EXPANSION")
                issues.append(
                    f"[7.2] Campaign {camp.campaign_id}: after {camp.days_running}d, account spend +{spend_delta} yielded non-positive store revenue delta {rev_delta}."
                )
            elif camp.days_running < 7:
                warnings.append(
                    f"[7.2] Campaign {camp.campaign_id}: only {camp.days_running}d active; evaluate total store incremental revenue after 7 days."
                )

            rec = (
                "Replace exact duplicate with one of the 4 True Horizontal Pillars (New Offer/Bundle, 2nd-3rd Bestseller/DPA, New Geo, or Cost Cap diversification)."
                if not is_true
                else (
                    "Resolve auction overlap / legacy cannibalization before adding horizontal budget."
                    if cannibalizing
                    else "True Horizontal pillar validated; verify 7d total store revenue lift."
                )
            )
            findings.append(
                HorizontalCampaignFinding(
                    campaign_id=camp.campaign_id,
                    pillar=camp.pillar,
                    is_true_horizontal=is_true,
                    cannibalizing=cannibalizing,
                    incremental_revenue_delta=rev_delta,
                    codes=codes,
                    recommendation=rec,
                )
            )

        if (inp.main_campaign_at_vertical_ceiling or inp.single_hero_sku_revenue_share_pct >= _HERO_SKU_CONCENTRATION_PCT) and valid_horizontal_count == 0:
            issues.append(
                "[7.2] Account at vertical ceiling or >=75% hero-SKU dependency with 0 True Horizontal expansion pillars; launch New Offer/Bundle, 2nd Bestseller/DPA, New Geo, or Cost Cap."
            )

        return HorizontalScalingReport(
            findings=findings,
            dumb_duplication_ids=dumb_dup_ids,
            passed=len(issues) == 0,
            warnings=warnings,
            issues=issues,
        )

    def audit_marginal_saturation(self, inp: MarginalSaturationInput) -> MarginalSaturationReport:
        warnings: list[str] = []
        issues: list[str] = []
        findings: list[MarginalSaturationFinding] = []
        saturated_ids: list[str] = []

        for p in inp.periods:
            inc_spend = _q2(p.scaled_spend - p.baseline_spend)
            inc_rev = _q2(p.scaled_revenue - p.baseline_revenue)
            inc_conv = p.scaled_conversions - p.baseline_conversions
            base_roas = _q2(p.baseline_revenue / p.baseline_spend)
            after_roas = _q2(p.scaled_revenue / p.scaled_spend) if p.scaled_spend > _ZERO else _q2(_ZERO)

            marginal_roas: Optional[Decimal] = None
            marginal_cpa: Optional[Decimal] = None
            saturation_hit = False
            scaling_forbidden = False

            if inc_spend <= _ZERO:
                warnings.append(
                    f"[7.3] {p.campaign_or_account_id}: incremental spend {inc_spend} <= 0; Marginal ROAS requires scaled_spend > baseline_spend."
                )
                rec = "No incremental spend added; collect 7-day post-increase data to measure marginal return."
            else:
                marginal_roas = _q2(inc_rev / inc_spend)
                if inc_conv > 0:
                    marginal_cpa = _q2(inc_spend / Decimal(inc_conv))

                if p.days_since_scale < 7:
                    warnings.append(
                        f"[7.3] {p.campaign_or_account_id}: evaluated at {p.days_since_scale}d (< 7d recommended after 20%-50% bump)."
                    )

                if marginal_roas < p.break_even_roas:
                    saturation_hit = True
                    scaling_forbidden = True
                    saturated_ids.append(p.campaign_or_account_id)
                    issues.append(
                        f"[7.3] {p.campaign_or_account_id}: SATURATION HIT — Marginal ROAS {marginal_roas} < Break-Even ROAS {p.break_even_roas} "
                        f"(Blended ROAS {after_roas} masks diminishing returns). Further vertical scaling 100% FORBIDDEN."
                    )

                if inc_conv <= 0:
                    saturation_hit = True
                    scaling_forbidden = True
                    if p.campaign_or_account_id not in saturated_ids:
                        saturated_ids.append(p.campaign_or_account_id)
                    issues.append(
                        f"[7.3] {p.campaign_or_account_id}: incremental spend {inc_spend} produced {inc_conv} incremental conversions (infinite Marginal CPA)."
                    )
                elif p.break_even_cpa is not None and marginal_cpa is not None and marginal_cpa > p.break_even_cpa:
                    saturation_hit = True
                    scaling_forbidden = True
                    if p.campaign_or_account_id not in saturated_ids:
                        saturated_ids.append(p.campaign_or_account_id)
                    issues.append(
                        f"[7.3] {p.campaign_or_account_id}: Marginal CPA {marginal_cpa} > Break-Even CPA {p.break_even_cpa}; halt scaling."
                    )

                rec = (
                    "STOP vertical scaling immediately (Marginal Return < Break-Even); pivot to Horizontal Scaling (7.2) or new creative angles."
                    if scaling_forbidden
                    else f"Marginal ROAS {marginal_roas} >= Break-Even {p.break_even_roas}; vertical scaling remains profitable."
                )

            findings.append(
                MarginalSaturationFinding(
                    campaign_or_account_id=p.campaign_or_account_id,
                    incremental_spend=inc_spend,
                    incremental_revenue=inc_rev,
                    incremental_conversions=inc_conv,
                    baseline_roas=base_roas,
                    blended_roas_after=after_roas,
                    marginal_roas=marginal_roas,
                    marginal_cpa=marginal_cpa,
                    saturation_hit=saturation_hit,
                    scaling_forbidden=scaling_forbidden,
                    recommendation=rec,
                )
            )

        return MarginalSaturationReport(
            saturated_ids=saturated_ids,
            findings=findings,
            passed=len(issues) == 0,
            warnings=warnings,
            issues=issues,
        )

    def audit_cbo_abo_strategy(self, inp: CboAboStrategyInput) -> CboAboStrategyReport:
        warnings: list[str] = []
        issues: list[str] = []
        findings: list[CboAboFinding] = []

        for camp in inp.campaigns:
            codes: list[str] = []
            if camp.role in _ABO_REQUIRED_ROLES and camp.budget_optimization != "ABO":
                codes.append("SANDBOX_OR_GEO_REQUIRES_ABO")
                issues.append(
                    f"[7.4] Campaign {camp.campaign_id} ({camp.role}): uses CBO instead of ABO (sandbox testing & fixed geo guarantees require ABO)."
                )
            if camp.role in _CBO_REQUIRED_ROLES and camp.budget_optimization != "CBO":
                codes.append("MAIN_SCALE_REQUIRES_CBO")
                issues.append(
                    f"[7.4] Campaign {camp.campaign_id} ({camp.role}): uses ABO instead of CBO/ASC for scaling proven winners."
                )

            if camp.budget_optimization == "CBO":
                if camp.permanent_adset_spend_limits_count > 0:
                    codes.append("PERMANENT_CBO_SPEND_LIMITS_THROTTLE")
                    issues.append(
                        f"[7.4] Campaign {camp.campaign_id}: {camp.permanent_adset_spend_limits_count} permanent ad set spend limit(s) throttle CBO liquidity."
                    )
                if camp.starved_new_adset_present and (camp.temp_min_spend_pct is None or camp.temp_min_spend_pct == _ZERO):
                    warnings.append(
                        f"[7.4] Campaign {camp.campaign_id}: starved new ad set in CBO — apply temporary 15% Daily Minimum for 3 days."
                    )
                if camp.temp_min_spend_pct is not None and camp.temp_min_spend_pct > _MAX_TEMP_MIN_SPEND_PCT:
                    warnings.append(
                        f"[7.4] Campaign {camp.campaign_id}: temporary daily minimum {camp.temp_min_spend_pct}% > 15%-25%; avoid starving top performers."
                    )
                if camp.temp_min_spend_days > 3:
                    codes.append("TEMP_MIN_SPEND_EXCEEDED_3_DAYS")
                    issues.append(
                        f"[7.4] Campaign {camp.campaign_id}: temporary CBO ad set min spend active for {camp.temp_min_spend_days}d (> 3d limit; remove to restore liquidity)."
                    )

                if camp.evaluated_by_single_low_spend_adset:
                    has_target = camp.target_roas is not None or camp.target_cpa is not None
                    roas_ok = camp.target_roas is None or camp.campaign_roas >= camp.target_roas
                    cpa_ok = camp.target_cpa is None or (camp.campaign_cpa is not None and camp.campaign_cpa <= camp.target_cpa)
                    if has_target and roas_ok and cpa_ok and camp.campaign_roas > _ZERO:
                        warnings.append(
                            f"[7.4] Campaign {camp.campaign_id}: The Breakdown Effect — campaign-level ROAS/CPA meets target; do not judge CBO by one low-spend ad set."
                        )
                    else:
                        warnings.append(
                            f"[7.4] Campaign {camp.campaign_id}: The Breakdown Effect — do not judge CBO by one low-spend ad set alone; verify campaign-level ROAS/CPA against target."
                        )

            compliant = len(codes) == 0
            rec = (
                "Fix CBO/ABO role alignment and remove permanent ad set spend limits."
                if not compliant
                else "Budget optimization structure aligns with Chapter 7.4 CBO/ABO protocol."
            )
            findings.append(
                CboAboFinding(
                    campaign_id=camp.campaign_id,
                    role=camp.role,
                    budget_optimization=camp.budget_optimization,
                    compliant=compliant,
                    codes=codes,
                    recommendation=rec,
                )
            )

        return CboAboStrategyReport(
            findings=findings,
            passed=len(issues) == 0,
            warnings=warnings,
            issues=issues,
        )

    def audit_danger_zone(self, inp: PreScalingDangerZoneInput) -> PreScalingDangerZoneReport:
        warnings: list[str] = []
        issues: list[str] = []
        gates: list[PreScalingGateResult] = []
        scaling_blocked = False

        # Gate 1: Billing & Limits
        g1_issues: list[str] = []
        asl_remaining: Optional[Decimal] = None
        if not inp.card_balance_healthy:
            g1_issues.append("Primary card balance unhealthy or insufficient for scaled spend.")
        if not inp.backup_credit_card_added:
            g1_issues.append("No Backup Credit Card configured in Billing & Payments.")
        if inp.payment_decline_hold:
            g1_issues.append("Active payment decline hold on Ad Account.")
        if not inp.daily_spending_limit_headroom_ok:
            g1_issues.append("Daily Spending Limit (DSL) lacks headroom for planned scale.")
        if inp.asl_limit is not None and inp.asl_limit > _ZERO:
            asl_remaining = _q2(inp.asl_limit - inp.asl_spent)
            if asl_remaining <= _ZERO:
                g1_issues.append(f"Account Spending Limit (ASL) exhausted (remaining={asl_remaining}).")
            elif inp.planned_30d_spend > _ZERO and asl_remaining < inp.planned_30d_spend:
                g1_issues.append(
                    f"ASL remaining {asl_remaining} < planned 30d spend {inp.planned_30d_spend}; raise or remove ASL."
                )
        if g1_issues:
            scaling_blocked = True
            issues.extend(f"[7.5 Gate 1 Billing] {m}" for m in g1_issues)
        gates.append(
            PreScalingGateResult(
                gate_number=1,
                gate_name="Billing & Spending Limits",
                passed=len(g1_issues) == 0,
                issues=g1_issues,
                remediation="Verify card balance, add Backup Credit Card, clear holds, and raise/remove ASL.",
            )
        )

        # Gate 2: Inventory & Site Speed
        g2_issues: list[str] = []
        if inp.inventory_days_available < _MIN_INVENTORY_DAYS:
            g2_issues.append(
                f"Inventory runway {inp.inventory_days_available}d < 30d minimum (stockout risk under scale)."
            )
        if inp.mobile_pagespeed_load_seconds >= _MAX_MOBILE_LOAD_SECONDS:
            g2_issues.append(
                f"Mobile PageSpeed load {inp.mobile_pagespeed_load_seconds}s >= 3.00s limit (conversion collapse risk)."
            )
        if g2_issues:
            if inp.inventory_days_available <= _ZERO:
                scaling_blocked = True
            issues.extend(f"[7.5 Gate 2 Inventory/Speed] {m}" for m in g2_issues)
        gates.append(
            PreScalingGateResult(
                gate_number=2,
                gate_name="Inventory & Mobile PageSpeed",
                passed=len(g2_issues) == 0,
                issues=g2_issues,
                remediation="Ensure >= 30 days stock runway and mobile landing page load < 3.00s.",
            )
        )

        # Gate 3: Creative Backlog
        g3_issues: list[str] = []
        if inp.ready_tested_creatives_count < 3:
            if inp.ready_tested_creatives_count == 0:
                scaling_blocked = True
            g3_issues.append(
                f"Only {inp.ready_tested_creatives_count} tested backup creative(s) ready (minimum 3-5 required)."
            )
            issues.extend(f"[7.5 Gate 3 Creative Backlog] {m}" for m in g3_issues)
        elif inp.ready_tested_creatives_count < 5:
            warnings.append(
                f"[7.5 Gate 3 Creative Backlog] {inp.ready_tested_creatives_count} tested creatives ready (3 minimum met; 5 recommended for rapid fatigue swap)."
            )
        gates.append(
            PreScalingGateResult(
                gate_number=3,
                gate_name="Creative Backlog",
                passed=len(g3_issues) == 0,
                issues=g3_issues,
                remediation="Stage 3-5 tested backup creatives in Creative Sandbox before scaling.",
            )
        )

        # Gate 4: Tracking & EMQ
        g4_issues: list[str] = []
        if inp.purchase_emq_score < _MIN_PRE_SCALE_EMQ:
            g4_issues.append(
                f"Purchase EMQ {inp.purchase_emq_score} < 7.50 minimum pre-scaling threshold."
            )
        if inp.tracking_errors_count > 0:
            g4_issues.append(
                f"{inp.tracking_errors_count} active Events Manager diagnostic error(s) detected."
            )
        if not inp.browser_and_server_green:
            g4_issues.append("Browser Pixel + Server CAPI dual green status not verified.")
        if g4_issues:
            scaling_blocked = True
            issues.extend(f"[7.5 Gate 4 Tracking/EMQ] {m}" for m in g4_issues)
        gates.append(
            PreScalingGateResult(
                gate_number=4,
                gate_name="Tracking & EMQ",
                passed=len(g4_issues) == 0,
                issues=g4_issues,
                remediation="Restore Purchase EMQ >= 7.50 (8.50+ for Tier 3), 0 diagnostics errors, Browser+Server green.",
            )
        )

        # Gate 5: Automated Safety Net
        g5_issues: list[str] = []
        if not inp.stop_loss_rule_configured:
            g5_issues.append("No Automated Stop-Loss Rule configured in Ads Manager.")
            scaling_blocked = True
            issues.extend(f"[7.5 Gate 5 Safety Net] {m}" for m in g5_issues)
        gates.append(
            PreScalingGateResult(
                gate_number=5,
                gate_name="Automated Safety Net",
                passed=len(g5_issues) == 0,
                issues=g5_issues,
                remediation="Configure Automated Stop-Loss Rule before increasing spend.",
            )
        )

        # High-surge (>=50% or major sale prep): ALL 5 gates must pass strictly
        is_heavy_scale = inp.planned_scale_increase_pct >= _DANGER_ZONE_SCALE_PCT or inp.is_major_sale_or_double_prep
        if is_heavy_scale and any(not g.passed for g in gates):
            scaling_blocked = True

        # Pullback Protocol (48-72h post-scale CPA > break-even)
        pullback_required = False
        if inp.campaign_turned_off_instead_of_pullback:
            pullback_required = True
            scaling_blocked = True
            issues.append(
                "[7.5 Pullback Anti-Pattern] Campaign was turned OFF instead of executing Midnight Pullback — "
                "never turn off after 48-72h CPA spike; restore previous stable budget at 00:01 AM, rest 2 days, and inject fresh creatives."
            )
        if (
            inp.post_scale_hours >= 48
            and inp.current_cpa is not None
            and (
                inp.current_cpa == _ZERO
                or (inp.break_even_cpa is not None and inp.current_cpa > inp.break_even_cpa)
            )
        ):
            pullback_required = True
            scaling_blocked = True
            issues.append(
                f"[7.5 Pullback Required] CPA {inp.current_cpa} (0 conversions or > Break-Even {inp.break_even_cpa}) for {inp.post_scale_hours}h (>= 48h) — "
                "do NOT turn off campaign; pull back at 00:01 AM to previous stable budget, hold 2 days, and add new creatives."
            )

        return PreScalingDangerZoneReport(
            gates=gates,
            asl_remaining=asl_remaining,
            pullback_required=pullback_required,
            scaling_blocked=scaling_blocked,
            passed=len(issues) == 0,
            warnings=warnings,
            issues=issues,
        )

    def run_audit(self, inp: Chapter7BudgetScalingInput) -> Chapter7BudgetScalingReport:
        """Execute all provided Chapter 7 sub-audits and compute unified scaling readiness."""
        v_rep = self.audit_vertical_scaling(inp.vertical_scaling) if inp.vertical_scaling is not None else None
        h_rep = self.audit_horizontal_scaling(inp.horizontal_scaling) if inp.horizontal_scaling is not None else None
        m_rep = self.audit_marginal_saturation(inp.marginal_saturation) if inp.marginal_saturation is not None else None
        c_rep = self.audit_cbo_abo_strategy(inp.cbo_abo_strategy) if inp.cbo_abo_strategy is not None else None
        d_rep = self.audit_danger_zone(inp.danger_zone) if inp.danger_zone is not None else None

        sub_reports = [r for r in (v_rep, h_rep, m_rep, c_rep, d_rep) if r is not None]
        if not sub_reports:
            return Chapter7BudgetScalingReport(
                ad_account_id=inp.ad_account_id,
                scaling_blocked=False,
                pullback_campaign_ids=[],
                priority_fix_plan=[],
                warnings=["No Chapter 7 budget scaling telemetry sections provided."],
                passed=True,
                overall_passed=True,
                summary="Chapter 7: No budget scaling telemetry provided.",
            )

        all_warnings: list[str] = []
        priority_fix_plan: list[str] = []
        for rep in sub_reports:
            all_warnings.extend(rep.warnings)
            priority_fix_plan.extend(rep.issues)

        pullback_ids = list(v_rep.pullback_campaign_ids) if v_rep is not None else []
        scaling_blocked = bool(
            (v_rep is not None and (len(v_rep.shock_campaign_ids) > 0 or len(v_rep.pullback_campaign_ids) > 0))
            or (h_rep is not None and len(h_rep.dumb_duplication_ids) > 0)
            or (m_rep is not None and len(m_rep.saturated_ids) > 0)
            or (d_rep is not None and d_rep.scaling_blocked)
        )
        overall_passed = all(rep.passed for rep in sub_reports)

        summary = (
            f"Chapter 7 Budget Scaling Audit ({inp.ad_account_id or 'account'}): "
            f"{'PASSED' if overall_passed else f'FAILED ({len(priority_fix_plan)} issue(s))'}, "
            f"scaling_blocked={scaling_blocked}, {len(all_warnings)} warning(s)."
        )

        return Chapter7BudgetScalingReport(
            ad_account_id=inp.ad_account_id,
            vertical_scaling_report=v_rep,
            horizontal_scaling_report=h_rep,
            marginal_saturation_report=m_rep,
            cbo_abo_report=c_rep,
            danger_zone_report=d_rep,
            scaling_blocked=scaling_blocked,
            pullback_campaign_ids=pullback_ids,
            priority_fix_plan=priority_fix_plan,
            warnings=all_warnings,
            passed=overall_passed,
            overall_passed=overall_passed,
            summary=summary,
        )

    def audit(self, inp: Chapter7BudgetScalingInput) -> Chapter7BudgetScalingReport:
        """Alias for run_audit matching Chapters 5 & 6 convention."""
        return self.run_audit(inp)
