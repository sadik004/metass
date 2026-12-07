"""Chapter 13: Automated Rules, Alerts & Spend Velocity Guardrails.

Implements Master Meta Ads Engineering Handbook Chapter 13 (Sections 13.1 - 13.5):
- 13.1 Meta Automated Rules Architecture (required >= $100/day spend, [GUARDRAIL] naming,
       Account Default attribution window, 3-5 day Send-Notification-Only dry run before
       enabling destructive rules, email notifications enabled)
- 13.2 Stop-Loss Rules (Intraday [TEST] Ad rule at 2.5x-3.0x Target CPA + <1 purchase
       to avoid attribution lag kills; 3-day trailing [SCALE] Ad rule at 11:30 PM;
       optional 12:05 AM Auto-Revive when 7d ROAS > target)
- 13.3 Winning Ad Scaling Rules (Surfing 3:00-3:30 PM +10%-15% once daily; Midnight +20%
       once every 3 days; strict ban on CONTINUOUSLY scaling to prevent infinite-loop
       budget explosion; mandatory max daily budget cap & inventory check)
- 13.4 Budget Glitch & Spend Velocity Breakers (Site-Down Breaker: Spend > $40 + Clicks > 30
       + LPV < 3; CPM Spike Watchdog: Impressions > 2000 + CPM > 3x normal / $35;
       Budget Typo Breaker: Daily Budget > $1500 + Today Spend > $800 + ROAS < 1.5;
       Account Spending Limit + Gmail-to-Slack #ads-alerts dummy test)
- 13.5 24/7 Automated Monitoring Checklist (5 non-conflicting core rules, conflict
       detection, rule bloat guard, weekly hygiene & billing ASL verification)

Strict engineering invariants:
- Pure Decimal arithmetic (allow_inf_nan=False, ROUND_HALF_UP), zero binary float.
- Pydantic v2 DTOs with ConfigDict(extra="ignore", frozen=True).
- O(1) lookup sets/dicts; zero quadratic scans; zero silent exception masking.
"""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Literal, Optional, Tuple

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, model_validator


_ZERO = Decimal("0")
_Q2 = Decimal("0.01")

# 13.1 Automated Rules Architecture thresholds
_AUTOMATION_REQUIRED_SPEND_USD = Decimal("100.00")
_MIN_DRY_RUN_DAYS = 3

# 13.2 Stop-Loss thresholds
_MIN_INTRADAY_CPA_MULTIPLIER = Decimal("2.50")
_DEFAULT_INTRADAY_CPA_MULTIPLIER = Decimal("3.00")
_DEFAULT_TRAILING_3D_CPA_MULTIPLIER = Decimal("3.00")

# 13.3 Scaling Rule thresholds
_SURF_MIN_SPEND_USD = Decimal("50.00")
_SURF_MIN_PURCHASES = 3
_SURF_MIN_ROAS = Decimal("3.50")
_SURF_MIN_INCREASE_PCT = Decimal("10.00")
_SURF_MAX_INCREASE_PCT = Decimal("15.00")

_MIDNIGHT_MIN_3D_PURCHASES = 10
_MIDNIGHT_MIN_3D_ROAS = Decimal("3.00")
_MIDNIGHT_MAX_INCREASE_PCT = Decimal("20.00")

# 13.4 Velocity Breaker thresholds
_SITE_DOWN_MIN_SPEND_USD = Decimal("40.00")
_SITE_DOWN_MIN_CLICKS = 30
_SITE_DOWN_MAX_LPV = 3

_CPM_SPIKE_MIN_IMPRESSIONS = 2000
_CPM_SPIKE_MULTIPLIER = Decimal("3.00")
_CPM_SPIKE_DEFAULT_CEILING_USD = Decimal("35.00")

_TYPO_DEFAULT_DAILY_BUDGET_USD = Decimal("1500.00")
_TYPO_DEFAULT_TODAY_SPEND_USD = Decimal("800.00")
_TYPO_MAX_ROAS = Decimal("1.50")

# 13.5 Core 5 Non-Conflicting Rules
CORE_FIVE_RULES = frozenset(
    {
        "SITE_DOWN_BREAKER",
        "INTRADAY_STOP_LOSS",
        "TRAILING_3D_STOP_LOSS",
        "MIDNIGHT_SAFE_SCALER",
        "CPM_SPIKE_WATCHDOG",
    }
)
_MAX_RECOMMENDED_RULES = 15

DESTRUCTIVE_RULE_ACTIONS = frozenset({"TURN_OFF", "ADJUST_BUDGET"})


def _q2(val: Decimal) -> Decimal:
    return val.quantize(_Q2, rounding=ROUND_HALF_UP)


# ---------------------------------------------------------------------------
# 13.1 Meta Automated Rules Architecture
# ---------------------------------------------------------------------------


class AutomatedRuleSpec(BaseModel):
    """Configuration of a single Meta Automated Rule."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    rule_name: str
    level: Literal["CAMPAIGN", "AD_SET", "AD"] = "AD_SET"
    action: Literal["TURN_OFF", "TURN_ON", "ADJUST_BUDGET", "SEND_NOTIFICATION_ONLY"] = (
        "SEND_NOTIFICATION_ONLY"
    )
    schedule: Literal["CONTINUOUSLY", "DAILY", "ONCE_EVERY_3_DAYS", "CUSTOM"] = "CONTINUOUSLY"
    attribution_window: str = "ACCOUNT_DEFAULT"
    is_active: bool = True
    dry_run_days_completed: int = Field(default=3, ge=0)
    email_notification_enabled: bool = True
    target_tag: str = ""


class AutomatedRulesArchitectureInput(BaseModel):
    """Input telemetry for 13.1 Automated Rules Architecture audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    daily_spend_usd: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    rules: Tuple[AutomatedRuleSpec, ...] = ()


class AutomatedRulesArchitectureReport(BaseModel):
    """Audit output for 13.1 Automated Rules Architecture."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    automation_required: bool
    active_rule_count: int
    untested_destructive_rules: Tuple[str, ...]
    attribution_mismatch_rules: Tuple[str, ...]
    untagged_rules: Tuple[str, ...]
    notification_disabled_rules: Tuple[str, ...]
    findings: Tuple[str, ...]
    passed: bool


# ---------------------------------------------------------------------------
# 13.2 Stop-Loss Rules
# ---------------------------------------------------------------------------


class StopLossCandidateInput(BaseModel):
    """Live ad performance telemetry evaluated against Stop-Loss & Auto-Revive rules."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_id: str
    campaign_tag: Literal["TEST", "SCALE", "OTHER"] = "TEST"
    is_active: bool = True
    today_spend_usd: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    today_purchases: int = Field(default=0, ge=0)
    last_3d_spend_usd: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    last_3d_purchases: int = Field(default=0, ge=0)
    last_7d_roas: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)


class StopLossInput(BaseModel):
    """Input telemetry for 13.2 Stop-Loss Rules audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    target_cpa_usd: Decimal = Field(default=Decimal("20.00"), gt=_ZERO, allow_inf_nan=False)
    break_even_cpa_usd: Decimal = Field(default=Decimal("30.00"), gt=_ZERO, allow_inf_nan=False)
    target_roas: Decimal = Field(default=Decimal("3.00"), gt=_ZERO, allow_inf_nan=False)
    intraday_cpa_multiplier: Decimal = Field(
        default=_DEFAULT_INTRADAY_CPA_MULTIPLIER, gt=_ZERO, allow_inf_nan=False
    )
    trailing_3d_cpa_multiplier: Decimal = Field(
        default=_DEFAULT_TRAILING_3D_CPA_MULTIPLIER, gt=_ZERO, allow_inf_nan=False
    )
    intraday_rule_schedule: Literal["CONTINUOUSLY", "DAILY"] = "CONTINUOUSLY"
    trailing_3d_rule_schedule: Literal["CONTINUOUSLY", "DAILY"] = "DAILY"
    candidates: Tuple[StopLossCandidateInput, ...] = ()


class StopLossReport(BaseModel):
    """Audit output for 13.2 Stop-Loss Rules."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    intraday_spend_threshold_usd: Decimal
    trailing_3d_spend_threshold_usd: Decimal
    intraday_bleeder_ids: Tuple[str, ...]
    trailing_bleeder_ids: Tuple[str, ...]
    auto_revive_candidate_ids: Tuple[str, ...]
    findings: Tuple[str, ...]
    passed: bool


# ---------------------------------------------------------------------------
# 13.3 Winning Ad Scaling Rules
# ---------------------------------------------------------------------------


class ScalingRuleConfig(BaseModel):
    """Configuration of an automated budget-scaling rule."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    rule_name: str
    mode: Literal["SURFING_3PM", "MIDNIGHT_3D"] = "SURFING_3PM"
    schedule: Literal["CONTINUOUSLY", "ONCE_DAILY", "ONCE_EVERY_3_DAYS", "CUSTOM"] = "ONCE_DAILY"
    budget_increase_pct: Decimal = Field(default=Decimal("15.00"), gt=_ZERO, allow_inf_nan=False)
    max_daily_budget_cap_usd: Optional[Decimal] = Field(
        default=Decimal("1000.00"), ge=_ZERO, allow_inf_nan=False
    )
    applies_to_proven_scale_only: bool = True
    has_sufficient_inventory: bool = True


class ScalingCampaignTelemetry(BaseModel):
    """Live campaign telemetry evaluated for Surfing / Midnight scaling eligibility."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    campaign_id: str
    is_proven_scale: bool = True
    current_daily_budget_usd: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    max_daily_budget_cap_usd: Decimal = Field(
        default=Decimal("1000.00"), gt=_ZERO, allow_inf_nan=False
    )
    today_spend_usd: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    today_purchases: int = Field(default=0, ge=0)
    today_roas: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    last_3d_purchases: int = Field(default=0, ge=0)
    last_3d_roas: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)


class ScalingDecisionDTO(BaseModel):
    """Computed scaling decision for an eligible campaign."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    campaign_id: str
    rule_mode: Literal["SURFING_3PM", "MIDNIGHT_3D"]
    proposed_budget_usd: Decimal
    capped_budget_usd: Decimal
    was_capped: bool


class ScalingRulesInput(BaseModel):
    """Input telemetry for 13.3 Winning Ad Scaling Rules audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    scaling_rules: Tuple[ScalingRuleConfig, ...] = ()
    campaigns: Tuple[ScalingCampaignTelemetry, ...] = ()


class ScalingRulesReport(BaseModel):
    """Audit output for 13.3 Winning Ad Scaling Rules."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    infinite_loop_risk_rules: Tuple[str, ...]
    uncapped_scaling_rules: Tuple[str, ...]
    scaling_decisions: Tuple[ScalingDecisionDTO, ...]
    findings: Tuple[str, ...]
    passed: bool


# ---------------------------------------------------------------------------
# 13.4 Budget Glitch & Spend Velocity Breakers
# ---------------------------------------------------------------------------


class AdSetVelocityTelemetry(BaseModel):
    """Intraday ad set telemetry for Site-Down & CPM Spike circuit breakers."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    adset_id: str
    today_spend_usd: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    today_link_clicks: int = Field(default=0, ge=0)
    today_landing_page_views: int = Field(default=0, ge=0)
    today_impressions: int = Field(default=0, ge=0)
    today_cpm_usd: Optional[Decimal] = Field(default=None, ge=_ZERO, allow_inf_nan=False)


class CampaignTypoTelemetry(BaseModel):
    """Intraday campaign telemetry for Wrong Budget Typo / Pacing Glitch breaker."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    campaign_id: str
    daily_budget_usd: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    today_spend_usd: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    today_roas: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)


class VelocityBreakerInput(BaseModel):
    """Input telemetry for 13.4 Spend Velocity Breakers & Alerting audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    baseline_cpm_usd: Optional[Decimal] = Field(default=None, gt=_ZERO, allow_inf_nan=False)
    max_safe_daily_budget_usd: Decimal = Field(
        default=_TYPO_DEFAULT_DAILY_BUDGET_USD, gt=_ZERO, allow_inf_nan=False
    )
    typo_spend_threshold_usd: Decimal = Field(
        default=_TYPO_DEFAULT_TODAY_SPEND_USD, gt=_ZERO, allow_inf_nan=False
    )
    account_spending_limit_configured: bool = True
    slack_email_alert_configured: bool = True
    dummy_alert_tested: bool = True
    adsets: Tuple[AdSetVelocityTelemetry, ...] = Field(
        default=(),
        validation_alias=AliasChoices("adsets", "ad_sets"),
    )
    campaigns: Tuple[CampaignTypoTelemetry, ...] = ()

    @model_validator(mode="before")
    @classmethod
    def _reject_ambiguous_adsets_keys(cls, data: Any) -> Any:
        if isinstance(data, dict) and "adsets" in data and "ad_sets" in data:
            raise ValueError("Provide either 'adsets' or 'ad_sets', not both.")
        return data


class VelocityBreakerReport(BaseModel):
    """Audit output for 13.4 Spend Velocity Breakers."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    site_down_triggered_adsets: Tuple[str, ...]
    cpm_spike_triggered_adsets: Tuple[str, ...]
    budget_typo_triggered_campaigns: Tuple[str, ...]
    cpm_ceiling_usd: Decimal
    findings: Tuple[str, ...]
    passed: bool


# ---------------------------------------------------------------------------
# 13.5 24/7 Automated Monitoring Checklist & Rule Hygiene
# ---------------------------------------------------------------------------


class MonitoringChecklistInput(BaseModel):
    """Input telemetry for 13.5 24/7 Automated Monitoring & Rule Conflict audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    active_core_rules: Tuple[str, ...] = (
        "SITE_DOWN_BREAKER",
        "INTRADAY_STOP_LOSS",
        "TRAILING_3D_STOP_LOSS",
        "MIDNIGHT_SAFE_SCALER",
        "CPM_SPIKE_WATCHDOG",
    )
    total_rule_count: int = Field(default=5, ge=0)
    stale_seasonal_rules_paused: bool = True
    weekly_activity_log_audited: bool = True
    billing_asl_manually_verified: bool = True


class MonitoringChecklistReport(BaseModel):
    """Audit output for 13.5 24/7 Monitoring Checklist."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    missing_core_rules: Tuple[str, ...]
    rule_bloat_detected: bool
    conflicting_rule_pairs: Tuple[str, ...]
    findings: Tuple[str, ...]
    passed: bool


# ---------------------------------------------------------------------------
# Unified Chapter 13 Input & Report
# ---------------------------------------------------------------------------


class Chapter13AutomationVelocityInput(BaseModel):
    """Unified input DTO for Chapter 13 Automated Rules & Velocity Guardrails audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_account_id: str
    rules_architecture: Optional[AutomatedRulesArchitectureInput] = None
    stop_loss: Optional[StopLossInput] = None
    scaling_rules: Optional[ScalingRulesInput] = None
    velocity_breakers: Optional[VelocityBreakerInput] = None
    monitoring_checklist: Optional[MonitoringChecklistInput] = None


class Chapter13AutomationVelocityReport(BaseModel):
    """Unified audit report for Chapter 13 Automated Rules & Velocity Guardrails."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_account_id: str
    rules_architecture_report: Optional[AutomatedRulesArchitectureReport] = None
    stop_loss_report: Optional[StopLossReport] = None
    scaling_rules_report: Optional[ScalingRulesReport] = None
    velocity_breaker_report: Optional[VelocityBreakerReport] = None
    monitoring_checklist_report: Optional[MonitoringChecklistReport] = None
    scaling_blocked: bool = False
    priority_fix_plan: Tuple[str, ...] = ()
    warnings: Tuple[str, ...] = ()
    overall_passed: bool = True


# ---------------------------------------------------------------------------
# Auditor Implementation
# ---------------------------------------------------------------------------


class Chapter13AutomationVelocityAuditor:
    """Stateless auditor for Chapter 13: Automated Rules, Alerts & Velocity Guardrails."""

    def audit_rules_architecture(
        self, inp: AutomatedRulesArchitectureInput
    ) -> AutomatedRulesArchitectureReport:
        findings: List[str] = []
        untested_destructive: List[str] = []
        attr_mismatch: List[str] = []
        untagged: List[str] = []
        notif_disabled: List[str] = []

        automation_required = inp.daily_spend_usd >= _AUTOMATION_REQUIRED_SPEND_USD
        active_rules = [r for r in inp.rules if r.is_active]

        if automation_required and not active_rules:
            findings.append(
                f"RULES_REQUIRED_FOR_SPEND_OVER_100: Daily spend ${_q2(inp.daily_spend_usd)} >= "
                "$100.00 requires active Automated Rules guardrails."
            )

        for rule in active_rules:
            if (
                rule.action in DESTRUCTIVE_RULE_ACTIONS
                and rule.dry_run_days_completed < _MIN_DRY_RUN_DAYS
            ):
                untested_destructive.append(rule.rule_name)
                findings.append(
                    f"RULE_DESTRUCTIVE_WITHOUT_DRY_RUN: '{rule.rule_name}' ({rule.action}) has "
                    f"only {rule.dry_run_days_completed}d dry-run (< {_MIN_DRY_RUN_DAYS}d "
                    "Send-Notification-Only minimum)."
                )
            if rule.attribution_window.strip().upper() != "ACCOUNT_DEFAULT":
                attr_mismatch.append(rule.rule_name)
                findings.append(
                    f"RULE_ATTRIBUTION_WINDOW_MISMATCH: '{rule.rule_name}' uses "
                    f"{rule.attribution_window!r} instead of ACCOUNT_DEFAULT."
                )
            if not rule.rule_name.strip().startswith("[GUARDRAIL]"):
                untagged.append(rule.rule_name)
                findings.append(
                    f"RULE_MISSING_GUARDRAIL_PREFIX: '{rule.rule_name}' should start with '[GUARDRAIL]'."
                )
            if not rule.email_notification_enabled:
                notif_disabled.append(rule.rule_name)
                findings.append(
                    f"RULE_NOTIFICATION_DISABLED: '{rule.rule_name}' has email notifications disabled."
                )

        return AutomatedRulesArchitectureReport(
            automation_required=automation_required,
            active_rule_count=len(active_rules),
            untested_destructive_rules=tuple(untested_destructive),
            attribution_mismatch_rules=tuple(attr_mismatch),
            untagged_rules=tuple(untagged),
            notification_disabled_rules=tuple(notif_disabled),
            findings=tuple(findings),
            passed=len(findings) == 0,
        )

    def audit_stop_loss(self, inp: StopLossInput) -> StopLossReport:
        findings: List[str] = []
        intraday_threshold = _q2(inp.target_cpa_usd * inp.intraday_cpa_multiplier)
        trailing_threshold = _q2(inp.target_cpa_usd * inp.trailing_3d_cpa_multiplier)

        if inp.intraday_cpa_multiplier < _MIN_INTRADAY_CPA_MULTIPLIER:
            findings.append(
                f"STOP_LOSS_TOO_TIGHT_ATTRIBUTION_LAG_RISK: Intraday multiplier "
                f"{_q2(inp.intraday_cpa_multiplier)}x < 2.50x Target CPA risks killing winning "
                "ads due to intraday attribution lag."
            )
        if inp.intraday_rule_schedule != "CONTINUOUSLY":
            findings.append(
                f"STOP_LOSS_INTRADAY_SCHEDULE_SUBOPTIMAL: Intraday rule schedule is "
                f"{inp.intraday_rule_schedule}; expected CONTINUOUSLY (~30 min)."
            )
        if inp.trailing_3d_rule_schedule != "DAILY":
            findings.append(
                f"STOP_LOSS_TRAILING_SCHEDULE_SUBOPTIMAL: 3-day trailing rule schedule is "
                f"{inp.trailing_3d_rule_schedule}; expected DAILY (11:30 PM)."
            )

        intraday_bleeders: List[str] = []
        trailing_bleeders: List[str] = []
        auto_revive: List[str] = []

        for c in inp.candidates:
            if c.is_active and c.campaign_tag == "TEST":
                if c.today_spend_usd > intraday_threshold and c.today_purchases < 1:
                    intraday_bleeders.append(c.ad_id)
                    findings.append(
                        f"STOP_LOSS_INTRADAY_BLEEDER: [TEST] ad '{c.ad_id}' spent "
                        f"${_q2(c.today_spend_usd)} > ${intraday_threshold} today with 0 purchases."
                    )
            if c.is_active and c.campaign_tag == "SCALE":
                if c.last_3d_spend_usd > trailing_threshold and c.last_3d_purchases > 0:
                    trailing_cpa = _q2(c.last_3d_spend_usd / Decimal(c.last_3d_purchases))
                    if trailing_cpa > inp.break_even_cpa_usd:
                        trailing_bleeders.append(c.ad_id)
                        findings.append(
                            f"STOP_LOSS_TRAILING_3D_BLEEDER: [SCALE] ad '{c.ad_id}' 3d CPA "
                            f"${trailing_cpa} > break-even ${_q2(inp.break_even_cpa_usd)}."
                        )
                elif c.last_3d_spend_usd > trailing_threshold and c.last_3d_purchases == 0:
                    trailing_bleeders.append(c.ad_id)
                    findings.append(
                        f"STOP_LOSS_TRAILING_3D_BLEEDER: [SCALE] ad '{c.ad_id}' spent "
                        f"${_q2(c.last_3d_spend_usd)} over 3d with 0 purchases."
                    )
            if not c.is_active and c.last_7d_roas > inp.target_roas:
                auto_revive.append(c.ad_id)

        return StopLossReport(
            intraday_spend_threshold_usd=intraday_threshold,
            trailing_3d_spend_threshold_usd=trailing_threshold,
            intraday_bleeder_ids=tuple(intraday_bleeders),
            trailing_bleeder_ids=tuple(trailing_bleeders),
            auto_revive_candidate_ids=tuple(auto_revive),
            findings=tuple(findings),
            passed=len(findings) == 0,
        )

    def audit_scaling_rules(self, inp: ScalingRulesInput) -> ScalingRulesReport:
        findings: List[str] = []
        infinite_loop_rules: List[str] = []
        uncapped_rules: List[str] = []
        decisions: List[ScalingDecisionDTO] = []

        for rule in inp.scaling_rules:
            if rule.schedule == "CONTINUOUSLY":
                infinite_loop_rules.append(rule.rule_name)
                findings.append(
                    f"SCALING_CONTINUOUS_INFINITE_LOOP_RISK: '{rule.rule_name}' runs "
                    "CONTINUOUSLY (30-min compounding explosion risk); use ONCE_DAILY or ONCE_EVERY_3_DAYS."
                )
            if rule.max_daily_budget_cap_usd is None or rule.max_daily_budget_cap_usd <= _ZERO:
                uncapped_rules.append(rule.rule_name)
                findings.append(
                    f"SCALING_MISSING_MAX_BUDGET_CAP: '{rule.rule_name}' lacks a positive "
                    "max_daily_budget_cap_usd ceiling."
                )
            if not rule.applies_to_proven_scale_only:
                findings.append(
                    f"SCALING_NON_PROVEN_CAMPAIGN_SCOPE: '{rule.rule_name}' must target proven "
                    "[SCALE] CBO/ASC campaigns only."
                )
            if not rule.has_sufficient_inventory:
                findings.append(
                    f"SCALING_INSUFFICIENT_INVENTORY: '{rule.rule_name}' active without sufficient inventory."
                )
            if rule.mode == "SURFING_3PM":
                if rule.schedule not in ("ONCE_DAILY", "CUSTOM"):
                    findings.append(
                        f"SCALING_SURFING_SCHEDULE_INVALID: '{rule.rule_name}' Surfing rule "
                        f"schedule is {rule.schedule}; expected ONCE_DAILY or CUSTOM (3:00-3:30 PM)."
                    )
                if (
                    rule.budget_increase_pct < _SURF_MIN_INCREASE_PCT
                    or rule.budget_increase_pct > _SURF_MAX_INCREASE_PCT
                ):
                    findings.append(
                        f"SCALING_SURFING_PCT_OUT_OF_BAND: '{rule.rule_name}' Surfing increase "
                        f"{_q2(rule.budget_increase_pct)}% outside 10%-15% band."
                    )
            if rule.mode == "MIDNIGHT_3D":
                if rule.schedule != "ONCE_EVERY_3_DAYS":
                    findings.append(
                        f"SCALING_MIDNIGHT_SCHEDULE_INVALID: '{rule.rule_name}' Midnight rule "
                        f"schedule is {rule.schedule}; expected ONCE_EVERY_3_DAYS to prevent daily compounding."
                    )
                if rule.budget_increase_pct > _MIDNIGHT_MAX_INCREASE_PCT:
                    findings.append(
                        f"SCALING_MIDNIGHT_PCT_TOO_HIGH: '{rule.rule_name}' Midnight increase "
                        f"{_q2(rule.budget_increase_pct)}% exceeds 20% ceiling."
                    )

        for camp in inp.campaigns:
            if (
                not camp.is_proven_scale
                or camp.current_daily_budget_usd <= _ZERO
                or camp.current_daily_budget_usd >= camp.max_daily_budget_cap_usd
            ):
                continue
            if (
                camp.today_spend_usd > _SURF_MIN_SPEND_USD
                and camp.today_purchases > _SURF_MIN_PURCHASES
                and camp.today_roas > _SURF_MIN_ROAS
            ):
                proposed = _q2(camp.current_daily_budget_usd * Decimal("1.15"))
                capped = _q2(min(proposed, camp.max_daily_budget_cap_usd))
                decisions.append(
                    ScalingDecisionDTO(
                        campaign_id=camp.campaign_id,
                        rule_mode="SURFING_3PM",
                        proposed_budget_usd=proposed,
                        capped_budget_usd=capped,
                        was_capped=proposed > camp.max_daily_budget_cap_usd,
                    )
                )
            elif (
                camp.last_3d_purchases > _MIDNIGHT_MIN_3D_PURCHASES
                and camp.last_3d_roas > _MIDNIGHT_MIN_3D_ROAS
            ):
                proposed = _q2(camp.current_daily_budget_usd * Decimal("1.20"))
                capped = _q2(min(proposed, camp.max_daily_budget_cap_usd))
                decisions.append(
                    ScalingDecisionDTO(
                        campaign_id=camp.campaign_id,
                        rule_mode="MIDNIGHT_3D",
                        proposed_budget_usd=proposed,
                        capped_budget_usd=capped,
                        was_capped=proposed > camp.max_daily_budget_cap_usd,
                    )
                )

        return ScalingRulesReport(
            infinite_loop_risk_rules=tuple(infinite_loop_rules),
            uncapped_scaling_rules=tuple(uncapped_rules),
            scaling_decisions=tuple(decisions),
            findings=tuple(findings),
            passed=len(findings) == 0,
        )

    def audit_velocity_breakers(self, inp: VelocityBreakerInput) -> VelocityBreakerReport:
        findings: List[str] = []
        site_down_ids: List[str] = []
        cpm_spike_ids: List[str] = []
        typo_ids: List[str] = []

        cpm_ceiling = (
            _q2(inp.baseline_cpm_usd * _CPM_SPIKE_MULTIPLIER)
            if inp.baseline_cpm_usd is not None
            else _CPM_SPIKE_DEFAULT_CEILING_USD
        )

        for adset in inp.adsets:
            if (
                adset.today_spend_usd > _SITE_DOWN_MIN_SPEND_USD
                and adset.today_link_clicks > _SITE_DOWN_MIN_CLICKS
                and adset.today_landing_page_views < _SITE_DOWN_MAX_LPV
            ):
                site_down_ids.append(adset.adset_id)
                findings.append(
                    f"VELOCITY_BREAKER_SITE_DOWN_TRIGGERED: AdSet '{adset.adset_id}' spent "
                    f"${_q2(adset.today_spend_usd)} with {adset.today_link_clicks} clicks but only "
                    f"{adset.today_landing_page_views} LPV (< 3); turn off immediately."
                )
            effective_cpm = (
                adset.today_cpm_usd
                if adset.today_cpm_usd is not None
                else (
                    _q2((adset.today_spend_usd / Decimal(adset.today_impressions)) * Decimal("1000"))
                    if adset.today_impressions > 0 and adset.today_spend_usd > _ZERO
                    else _ZERO
                )
            )
            if adset.today_impressions > _CPM_SPIKE_MIN_IMPRESSIONS and effective_cpm > cpm_ceiling:
                cpm_spike_ids.append(adset.adset_id)
                findings.append(
                    f"VELOCITY_BREAKER_CPM_SPIKE_TRIGGERED: AdSet '{adset.adset_id}' CPM "
                    f"${_q2(effective_cpm)} > ${cpm_ceiling} ceiling across "
                    f"{adset.today_impressions} impressions."
                )

        for camp in inp.campaigns:
            if (
                camp.daily_budget_usd > inp.max_safe_daily_budget_usd
                and camp.today_spend_usd > inp.typo_spend_threshold_usd
                and camp.today_roas < _TYPO_MAX_ROAS
            ):
                typo_ids.append(camp.campaign_id)
                findings.append(
                    f"VELOCITY_BREAKER_BUDGET_TYPO_TRIGGERED: Campaign '{camp.campaign_id}' budget "
                    f"${_q2(camp.daily_budget_usd)} > ${_q2(inp.max_safe_daily_budget_usd)} with "
                    f"today spend ${_q2(camp.today_spend_usd)} and ROAS {_q2(camp.today_roas)} < 1.50."
                )

        if not inp.account_spending_limit_configured:
            findings.append(
                "VELOCITY_MISSING_ACCOUNT_SPENDING_LIMIT: Account Spending Limit (ASL) is not configured."
            )
        if not inp.slack_email_alert_configured:
            findings.append(
                "VELOCITY_MISSING_SLACK_EMAIL_ALERT: Gmail-to-Slack #ads-alerts forwarding is not configured."
            )
        if not inp.dummy_alert_tested:
            findings.append(
                "VELOCITY_ALERT_PIPELINE_UNTESTED: Dummy Send-Notification-Only alert test not completed."
            )

        return VelocityBreakerReport(
            site_down_triggered_adsets=tuple(site_down_ids),
            cpm_spike_triggered_adsets=tuple(cpm_spike_ids),
            budget_typo_triggered_campaigns=tuple(typo_ids),
            cpm_ceiling_usd=cpm_ceiling,
            findings=tuple(findings),
            passed=len(findings) == 0,
        )

    def audit_monitoring_checklist(
        self,
        inp: MonitoringChecklistInput,
        arch_rules: Tuple[AutomatedRuleSpec, ...] = (),
    ) -> MonitoringChecklistReport:
        findings: List[str] = []
        active_set = frozenset(r.strip().upper() for r in inp.active_core_rules)
        missing_core = tuple(sorted(CORE_FIVE_RULES - active_set))
        for m in missing_core:
            findings.append(f"MONITORING_MISSING_CORE_RULE: Core guardrail '{m}' is not active.")

        rule_bloat = inp.total_rule_count > _MAX_RECOMMENDED_RULES
        if rule_bloat:
            findings.append(
                f"MONITORING_RULE_BLOAT_CONFLICT_RISK: {inp.total_rule_count} rules > "
                f"{_MAX_RECOMMENDED_RULES} max recommended; consolidate to 5 non-conflicting core rules."
            )

        # O(1) per-rule conflict detection scoped by (level, schedule) to avoid false positives
        # on 13.2 CONTINUOUSLY TURN_OFF + DAILY 12:05 AM TURN_ON Auto-Revive, while catching
        # wildcard (target_tag == "") vs tagged conflicts and deduplicating results.
        actions_by_scope: Dict[Tuple[str, str], Dict[str, set]] = {}
        raw_conflicts: List[str] = []
        for r in arch_rules:
            if not r.is_active or r.action not in ("TURN_OFF", "TURN_ON"):
                continue
            scope_key = (r.level, r.schedule)
            tag = r.target_tag.strip().upper()
            opposing = "TURN_ON" if r.action == "TURN_OFF" else "TURN_OFF"
            tag_map = actions_by_scope.setdefault(scope_key, {})

            # Check exact tag, wildcard "", or all existing tags if this rule is wildcard ""
            tags_to_check = (
                list(tag_map.keys()) if tag == "" else ([tag, ""] if "" in tag_map else [tag])
            )
            for chk_tag in tags_to_check:
                if opposing in tag_map.get(chk_tag, ()):
                    label_tag = tag or chk_tag or "ALL"
                    raw_conflicts.append(
                        f"{r.level}:{label_tag}[{r.schedule}](TURN_ON vs TURN_OFF)"
                    )
            tag_map.setdefault(tag, set()).add(r.action)

        conflicts = list(dict.fromkeys(raw_conflicts))

        for conflict in conflicts:
            findings.append(f"MONITORING_RULE_CONFLICT_DETECTED: Opposing active rules on {conflict}.")

        if not inp.stale_seasonal_rules_paused:
            findings.append("MONITORING_STALE_SEASONAL_RULES_ACTIVE: Pause expired seasonal rules.")
        if not inp.weekly_activity_log_audited:
            findings.append(
                "MONITORING_WEEKLY_ACTIVITY_LOG_UNAUDITED: Audit Automated Rules > Activity log every Monday."
            )
        if not inp.billing_asl_manually_verified:
            findings.append(
                "MONITORING_BILLING_ASL_UNVERIFIED: Manually verify Billing > Account Spending Limit weekly."
            )

        return MonitoringChecklistReport(
            missing_core_rules=missing_core,
            rule_bloat_detected=rule_bloat,
            conflicting_rule_pairs=tuple(conflicts),
            findings=tuple(findings),
            passed=len(findings) == 0,
        )

    def audit(self, inp: Chapter13AutomationVelocityInput) -> Chapter13AutomationVelocityReport:
        return self.run_audit(inp)

    def run_audit(self, inp: Chapter13AutomationVelocityInput) -> Chapter13AutomationVelocityReport:
        fix_plan: List[str] = []
        warnings: List[str] = []
        scaling_blocked = False

        arch_report = None
        if inp.rules_architecture is not None:
            arch_report = self.audit_rules_architecture(inp.rules_architecture)
            fix_plan.extend(arch_report.findings)

        stop_loss_report = None
        if inp.stop_loss is not None:
            stop_loss_report = self.audit_stop_loss(inp.stop_loss)
            fix_plan.extend(stop_loss_report.findings)

        scaling_report = None
        if inp.scaling_rules is not None:
            scaling_report = self.audit_scaling_rules(inp.scaling_rules)
            fix_plan.extend(scaling_report.findings)
            if scaling_report.infinite_loop_risk_rules or scaling_report.uncapped_scaling_rules:
                scaling_blocked = True

        velocity_report = None
        if inp.velocity_breakers is not None:
            velocity_report = self.audit_velocity_breakers(inp.velocity_breakers)
            fix_plan.extend(velocity_report.findings)
            if (
                velocity_report.site_down_triggered_adsets
                or velocity_report.budget_typo_triggered_campaigns
            ):
                scaling_blocked = True

        monitoring_report = None
        if inp.monitoring_checklist is not None:
            arch_rules = inp.rules_architecture.rules if inp.rules_architecture is not None else ()
            monitoring_report = self.audit_monitoring_checklist(
                inp.monitoring_checklist, arch_rules=arch_rules
            )
            fix_plan.extend(monitoring_report.findings)
            if monitoring_report.conflicting_rule_pairs:
                scaling_blocked = True

        if all(
            r is None
            for r in (
                arch_report,
                stop_loss_report,
                scaling_report,
                velocity_report,
                monitoring_report,
            )
        ):
            warnings.append(
                "No Chapter 13 automation or velocity guardrail telemetry provided; audit skipped."
            )

        return Chapter13AutomationVelocityReport(
            ad_account_id=inp.ad_account_id,
            rules_architecture_report=arch_report,
            stop_loss_report=stop_loss_report,
            scaling_rules_report=scaling_report,
            velocity_breaker_report=velocity_report,
            monitoring_checklist_report=monitoring_report,
            scaling_blocked=scaling_blocked,
            priority_fix_plan=tuple(fix_plan),
            warnings=tuple(warnings),
            overall_passed=len(fix_plan) == 0,
        )
