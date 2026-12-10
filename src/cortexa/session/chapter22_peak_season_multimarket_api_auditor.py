"""Chapter 22: Peak Season (Q4/Eid/BFCM), Multi-Market Scaling & Marketing API Automation.

Implements Master Meta Ads Engineering Handbook Chapter 22 (Sections 22.1 - 22.4):
- 22.1 Peak Season / Eid / Black Friday Engineering (Budget Scheduling without
       Learning Reset, T-14d 20%-30% retargeting pool ramp, T-7d pre-approved
       PAUSED sale ads, 15%-25% Bid/Cost Cap headroom expansion, >= 48h
       pre-flight check, 4h-6h sale-day pacing & inventory monitoring)
- 22.2 Multi-Market & International Scaling (CPM Tiered Country Grouping:
       Tier 1A USA standalone, Tier 1B UK/CA/AU/NZ, Tier 2 GCC/Europe separate,
       Tier 3 Emerging BD/IN/PK/SEA never mixed with Tier 1/2; Multi-Language
       Dynamic Ads & preview truncation check; Shopify Markets localized
       currency/VAT + CAPI currency/value parity)
- 22.3 Meta Marketing API & External Automation (System User permanent token
       with ads_read + ads_management for $20k+/mo scale; 3 core workflows:
       inventory < 5 auto-pause + Slack, hourly Live MER alert, daily 8AM
       Hook/Hold Rate report; 30-60 min polling cadence to protect Rate Limits)
- 22.4 Emergency Crisis Playbook (30-min Code Blue/Red triage for Spend-No-Sales,
       3x CPM Spike, and Domain/Pixel Flag; root-cause isolation + recovery
       action + 24h 5-line Post-Mortem & new Automated Guardrail)

Strict engineering invariants:
- Pure Decimal arithmetic (allow_inf_nan=False, ROUND_HALF_UP), zero binary float.
- Pydantic v2 DTOs with ConfigDict(extra="ignore", frozen=True).
- O(1) lookup sets/dicts; zero quadratic scans; zero silent exception masking.
"""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Literal, Optional, Tuple

from pydantic import BaseModel, ConfigDict, Field, field_validator


_ZERO = Decimal("0")
_HUNDRED = Decimal("100")
_Q2 = Decimal("0.01")

# 22.1 Peak Season thresholds
_PEAK_T14_MIN_RAMP_PCT = Decimal("20.00")
_PEAK_T14_MAX_RAMP_PCT = Decimal("30.00")
_PEAK_CAP_RELAX_MIN_PCT = Decimal("15.00")
_PEAK_CAP_RELAX_MAX_PCT = Decimal("25.00")
_PEAK_PREFLIGHT_MIN_HOURS = 48
_PEAK_MAX_PACING_CHECK_HOURS = 6
_PEAK_MAX_UNSCHEDULED_SPIKE_PCT = Decimal("20.00")

_COUNTRY_ALIASES: Dict[str, str] = {
    "USA": "US",
    "UK": "GB",
    "UAE": "AE",
}

# 22.2 Multi-Market CPM Tier map (O(1) lookup)
_COUNTRY_TIER_MAP: Dict[str, str] = {
    "US": "TIER_1A",
    "GB": "TIER_1B",
    "CA": "TIER_1B",
    "AU": "TIER_1B",
    "NZ": "TIER_1B",
    "AE": "TIER_2_GCC",
    "SA": "TIER_2_GCC",
    "QA": "TIER_2_GCC",
    "KW": "TIER_2_GCC",
    "BH": "TIER_2_GCC",
    "OM": "TIER_2_GCC",
    "DE": "TIER_2_EU",
    "FR": "TIER_2_EU",
    "ES": "TIER_2_EU",
    "IT": "TIER_2_EU",
    "NL": "TIER_2_EU",
    "SE": "TIER_2_EU",
    "BD": "TIER_3",
    "IN": "TIER_3",
    "PK": "TIER_3",
    "PH": "TIER_3",
    "ID": "TIER_3",
    "VN": "TIER_3",
    "TH": "TIER_3",
    "MY": "TIER_3",
}
_COUNTRY_DOMINANCE_MAX_SHARE_PCT = Decimal("75.00")

# 22.3 Marketing API & Automation thresholds
_API_AUTOMATION_MIN_MONTHLY_SPEND_USD = Decimal("20000.00")
_INVENTORY_AUTO_PAUSE_THRESHOLD = 5
_MIN_API_POLL_INTERVAL_MINUTES = 30
_MAX_API_POLL_INTERVAL_MINUTES = 60

# 22.4 Emergency Crisis thresholds
_CONNECT_RATE_MIN_PCT = Decimal("70.00")
_AUCTION_COMPETITION_SPIKE_PCT = Decimal("20.00")
_CPM_SPIKE_MULTIPLIER_THRESHOLD = Decimal("2.50")

# Blocking code sets (O(1) membership)
_PEAK_BLOCK_CODES = frozenset(
    {
        "CH22_PEAK_SUDDEN_BUDGET_SPIKE_LEARNING_RESET",
        "CH22_PEAK_BUDGET_SCHEDULING_MISSING",
        "CH22_PEAK_ADS_NOT_PREAPPROVED_48H",
        "CH22_PEAK_BID_CAP_NOT_RELAXED",
        "CH22_PEAK_BID_CAP_OVER_RELAXED",
        "CH22_PEAK_PACING_MONITORING_STALE",
    }
)
_MULTIMARKET_BLOCK_CODES = frozenset(
    {
        "CH22_MULTIMARKET_TIER_MIXED_IN_ADSET",
        "CH22_MULTIMARKET_USA_NOT_STANDALONE",
        "CH22_MULTIMARKET_UNKNOWN_TIER_MIX_RISK",
        "CH22_MULTIMARKET_SPEND_SKEW_DOMINANCE",
        "CH22_MULTIMARKET_DYNAMIC_LANGUAGE_DISABLED",
        "CH22_MULTIMARKET_LOCALIZED_CURRENCY_VAT_MISSING",
        "CH22_MULTIMARKET_CAPI_CURRENCY_MISMATCH",
        "CH22_MULTIMARKET_LANGUAGE_TEXT_TRUNCATED",
    }
)
_API_AUTOMATION_BLOCK_CODES = frozenset(
    {
        "CH22_API_SYSTEM_USER_TOKEN_MISSING",
        "CH22_API_REQUIRED_SCOPES_MISSING",
        "CH22_API_LOW_INVENTORY_ADS_STILL_ACTIVE",
        "CH22_API_INVENTORY_AUTOPAUSE_MISSING",
        "CH22_API_RATE_LIMIT_POLL_TOO_FAST",
        "CH22_API_POLL_INTERVAL_TOO_SLOW",
    }
)
_CRISIS_BLOCK_CODES = frozenset(
    {
        "CH22_CRISIS_SITE_BROKEN_ADS_STILL_ACTIVE",
        "CH22_CRISIS_FLAGGED_URL_ADS_ACTIVE",
        "CH22_CRISIS_UNRESOLVED_ACTIVE_BLEED",
        "CH22_CRISIS_CONNECT_RATE_LOW",
        "CH22_CRISIS_TOXIC_COMMENTS_UNHIDDEN",
        "CH22_CRISIS_OVERLAPPING_ADSETS_ACTIVE",
        "CH22_CRISIS_SENSITIVE_URL_PARAMS_PRESENT",
        "CH22_CRISIS_RECOVERY_LAUNCH_INCOMPLETE",
        "CH22_CRISIS_POST_MORTEM_GUARDRAIL_MISSING",
    }
)


def _q2(val: Decimal) -> Decimal:
    return val.quantize(_Q2, rounding=ROUND_HALF_UP)


def _norm_upper(val: str) -> str:
    return val.strip().upper()


def _has_block_code(findings: Tuple[str, ...], block_codes: frozenset[str]) -> bool:
    return any(f.split(":", 1)[0] in block_codes for f in findings)


# ---------------------------------------------------------------------------
# 22.1 Peak Season / Eid / BFCM Engineering DTOs
# ---------------------------------------------------------------------------
class PeakSeasonEngineeringInput(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    is_peak_window_active_or_upcoming: bool = True
    days_until_peak_start: int = Field(default=7, ge=0)
    t14_retargeting_ramp_pct: Decimal = Field(
        default=Decimal("25.00"), allow_inf_nan=False, ge=_ZERO
    )
    sale_ads_preapproved_paused: bool = True
    hours_before_sale_verified: int = Field(default=48, ge=0)
    budget_scheduling_configured: bool = True
    manual_sale_night_budget_spike_pct: Decimal = Field(
        default=Decimal("0.00"), allow_inf_nan=False, ge=_ZERO
    )
    uses_bid_or_cost_cap: bool = True
    cap_headroom_relaxation_pct: Decimal = Field(
        default=Decimal("20.00"), allow_inf_nan=False, ge=_ZERO
    )
    pacing_inventory_check_interval_hours: int = Field(default=4, ge=1)


class PeakSeasonEngineeringAuditDTO(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    passed: bool
    learning_reset_protected: bool
    preflight_ready_48h: bool
    cap_headroom_calibrated: bool
    findings: Tuple[str, ...] = ()


# ---------------------------------------------------------------------------
# 22.2 Multi-Market & International Scaling DTOs
# ---------------------------------------------------------------------------
class AdSetMarketGroupInput(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    adset_name: str = Field(..., min_length=1)
    countries: Tuple[str, ...] = Field(..., min_length=1)
    top_country_spend_share_pct: Decimal = Field(
        default=Decimal("50.00"), allow_inf_nan=False, ge=_ZERO, le=_HUNDRED
    )

    @field_validator("countries")
    @classmethod
    def _validate_non_empty_countries(cls, value: Tuple[str, ...]) -> Tuple[str, ...]:
        cleaned: List[str] = []
        for raw in value:
            code = raw.strip().upper()
            if not code:
                raise ValueError("Country code cannot be empty or whitespace")
            cleaned.append(_COUNTRY_ALIASES.get(code, code))
        return tuple(cleaned)


class MultiMarketScalingInput(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    adset_groups: Tuple[AdSetMarketGroupInput, ...] = ()
    multi_language_markets_active: bool = False
    multi_language_dynamic_ads_enabled: bool = True
    language_preview_text_truncated: bool = False
    localized_currency_vat_enabled: bool = True
    capi_currency_value_matched: bool = True


class MultiMarketScalingAuditDTO(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    passed: bool
    tier_isolation_clean: bool
    localization_compliant: bool
    adset_tiers_detected: Dict[str, Tuple[str, ...]] = Field(default_factory=dict)
    findings: Tuple[str, ...] = ()


# ---------------------------------------------------------------------------
# 22.3 Meta Marketing API & External Automation DTOs
# ---------------------------------------------------------------------------
class MarketingApiAutomationInput(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    monthly_spend_usd: Decimal = Field(
        default=Decimal("25000.00"), allow_inf_nan=False, ge=_ZERO
    )
    system_user_token_configured: bool = True
    token_never_expires: bool = True
    token_has_ads_read: bool = True
    token_has_ads_management: bool = True
    inventory_auto_pause_workflow_active: bool = True
    low_inventory_active_ads_count: int = Field(default=0, ge=0)
    hourly_live_mer_slack_alert_active: bool = True
    daily_hook_hold_sheet_report_active: bool = True
    api_poll_interval_minutes: int = Field(default=30, ge=1)
    # Optional sample telemetry for API-computed Hook/Hold Rate & Live MER verification
    today_meta_spend_usd: Decimal = Field(
        default=Decimal("1000.00"), allow_inf_nan=False, ge=_ZERO
    )
    today_shopify_sales_usd: Decimal = Field(
        default=Decimal("3500.00"), allow_inf_nan=False, ge=_ZERO
    )
    video_impressions: int = Field(default=10000, ge=0)
    video_3_sec_views: int = Field(default=3200, ge=0)
    video_thruplay_views: int = Field(default=960, ge=0)


class MarketingApiAutomationAuditDTO(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    passed: bool
    automation_required_for_spend: bool
    token_governance_valid: bool
    workflows_complete: bool
    live_mer: Decimal = Field(..., allow_inf_nan=False)
    hook_rate_pct: Decimal = Field(..., allow_inf_nan=False)
    hold_rate_pct: Decimal = Field(..., allow_inf_nan=False)
    findings: Tuple[str, ...] = ()


# ---------------------------------------------------------------------------
# 22.4 Emergency Crisis Playbook DTOs
# ---------------------------------------------------------------------------
class EmergencyCrisisPlaybookInput(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    crisis_type: Literal["NONE", "SPEND_NO_SALES", "CPM_3X_SPIKE", "DOMAIN_OR_PIXEL_FLAG"] = "NONE"
    # Spend-no-sales triage
    checkout_broken_on_mobile_test: bool = False
    all_ads_paused_during_outage: bool = True
    testing_ads_paused_or_cut_50pct: bool = True
    connect_rate_pct: Decimal = Field(
        default=Decimal("85.00"), allow_inf_nan=False, ge=_ZERO, le=_HUNDRED
    )
    cost_cap_applied_on_recovery: bool = True
    # CPM 3x spike triage
    cpm_spike_multiplier: Decimal = Field(
        default=Decimal("1.00"), allow_inf_nan=False, ge=_ZERO
    )
    auction_competition_increase_pct: Decimal = Field(
        default=Decimal("0.00"), allow_inf_nan=False, ge=_ZERO
    )
    toxic_comments_hidden: bool = True
    overlapping_adsets_consolidated: bool = True
    # Domain/Pixel flag triage
    flagged_url_ads_paused: bool = True
    sensitive_health_or_personal_attr_removed: bool = True
    clean_domain_and_backup_pixel_ready: bool = True
    support_case_id_opened: bool = True
    # 24h Post-Mortem
    hours_since_crisis_resolved: int = Field(default=0, ge=0)
    post_mortem_5line_written: bool = True
    new_automated_guardrail_added: bool = True


class EmergencyCrisisPlaybookAuditDTO(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    passed: bool
    crisis_type: str
    triage_complete: bool
    post_mortem_compliant: bool
    findings: Tuple[str, ...] = ()


# ---------------------------------------------------------------------------
# Unified Chapter 22 Input & Report DTOs
# ---------------------------------------------------------------------------
class Chapter22PeakSeasonMultimarketApiInput(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_account_id: str = Field(..., min_length=1)
    peak_season: Optional[PeakSeasonEngineeringInput] = None
    multi_market: Optional[MultiMarketScalingInput] = None
    marketing_api_automation: Optional[MarketingApiAutomationInput] = None
    emergency_crisis: Optional[EmergencyCrisisPlaybookInput] = None


class Chapter22PeakSeasonMultimarketApiReport(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_account_id: str
    overall_passed: bool
    scaling_blocked: bool
    peak_season_audit: Optional[PeakSeasonEngineeringAuditDTO] = None
    multi_market_audit: Optional[MultiMarketScalingAuditDTO] = None
    marketing_api_automation_audit: Optional[MarketingApiAutomationAuditDTO] = None
    emergency_crisis_audit: Optional[EmergencyCrisisPlaybookAuditDTO] = None
    priority_fix_plan: Tuple[str, ...] = ()
    warnings: Tuple[str, ...] = ()


# ---------------------------------------------------------------------------
# Auditor Implementation
# ---------------------------------------------------------------------------
class Chapter22PeakSeasonMultimarketApiAuditor:
    """Deterministic Chapter 22 auditor for Peak Season, Multi-Market, Marketing API & Crisis Playbook."""

    def audit_peak_season(
        self, inp: PeakSeasonEngineeringInput
    ) -> PeakSeasonEngineeringAuditDTO:
        findings: List[str] = []

        if not inp.is_peak_window_active_or_upcoming:
            return PeakSeasonEngineeringAuditDTO(
                passed=True,
                learning_reset_protected=True,
                preflight_ready_48h=True,
                cap_headroom_calibrated=True,
                findings=(),
            )

        learning_reset_protected = True
        if inp.manual_sale_night_budget_spike_pct > _PEAK_MAX_UNSCHEDULED_SPIKE_PCT:
            learning_reset_protected = False
            findings.append(
                f"CH22_PEAK_SUDDEN_BUDGET_SPIKE_LEARNING_RESET: Manual sale-night budget spike "
                f"{_q2(inp.manual_sale_night_budget_spike_pct)}% exceeds {_PEAK_MAX_UNSCHEDULED_SPIKE_PCT}% "
                "and triggers Learning Reset; use Budget Scheduling instead."
            )

        if not inp.budget_scheduling_configured:
            learning_reset_protected = False
            findings.append(
                "CH22_PEAK_BUDGET_SCHEDULING_MISSING: Configure Meta Budget Scheduling "
                "(High-Demand Periods) ahead of peak dates to scale without Learning Reset."
            )

        if (
            inp.days_until_peak_start >= 14
            and not (_PEAK_T14_MIN_RAMP_PCT <= inp.t14_retargeting_ramp_pct <= _PEAK_T14_MAX_RAMP_PCT)
        ):
            findings.append(
                f"CH22_PEAK_T14_RAMP_OUT_OF_BAND: T-14d retargeting pool ramp is "
                f"{_q2(inp.t14_retargeting_ramp_pct)}% (handbook target: 20%-30% at cheaper CPM)."
            )

        preflight_ready_48h = (
            inp.sale_ads_preapproved_paused
            and inp.hours_before_sale_verified >= _PEAK_PREFLIGHT_MIN_HOURS
        )
        if not preflight_ready_48h:
            findings.append(
                "CH22_PEAK_ADS_NOT_PREAPPROVED_48H: Sale ads must be uploaded, Approved, and "
                "PAUSED/Scheduled at least 48h prior to peak launch."
            )

        cap_headroom_calibrated = True
        if inp.uses_bid_or_cost_cap:
            if inp.cap_headroom_relaxation_pct < _PEAK_CAP_RELAX_MIN_PCT:
                cap_headroom_calibrated = False
                findings.append(
                    f"CH22_PEAK_BID_CAP_NOT_RELAXED: Bid/Cost Cap relaxation is "
                    f"{_q2(inp.cap_headroom_relaxation_pct)}% (< 15% minimum headroom for 2x-3x peak CPM)."
                )
            elif inp.cap_headroom_relaxation_pct > _PEAK_CAP_RELAX_MAX_PCT:
                cap_headroom_calibrated = False
                findings.append(
                    f"CH22_PEAK_BID_CAP_OVER_RELAXED: Bid/Cost Cap relaxation "
                    f"{_q2(inp.cap_headroom_relaxation_pct)}% exceeds 15%-25% handbook range; watch CPA."
                )

        if inp.pacing_inventory_check_interval_hours > _PEAK_MAX_PACING_CHECK_HOURS:
            findings.append(
                f"CH22_PEAK_PACING_MONITORING_STALE: Pacing/inventory check interval "
                f"{inp.pacing_inventory_check_interval_hours}h exceeds 4-6h sale-day cadence."
            )

        passed = (
            learning_reset_protected
            and preflight_ready_48h
            and cap_headroom_calibrated
            and len(findings) == 0
        )
        return PeakSeasonEngineeringAuditDTO(
            passed=passed,
            learning_reset_protected=learning_reset_protected,
            preflight_ready_48h=preflight_ready_48h,
            cap_headroom_calibrated=cap_headroom_calibrated,
            findings=tuple(findings),
        )

    def audit_multi_market(
        self, inp: MultiMarketScalingInput
    ) -> MultiMarketScalingAuditDTO:
        findings: List[str] = []
        adset_tiers_detected: Dict[str, Tuple[str, ...]] = {}
        tier_isolation_clean = True

        for group in inp.adset_groups:
            unique_countries = frozenset(_COUNTRY_ALIASES.get(_norm_upper(c), _norm_upper(c)) for c in group.countries)
            tiers = tuple(
                sorted({_COUNTRY_TIER_MAP.get(c, "UNKNOWN_TIER") for c in unique_countries})
            )
            adset_tiers_detected[group.adset_name] = tiers

            if "TIER_1A" in tiers and len(unique_countries) > 1:
                tier_isolation_clean = False
                findings.append(
                    f"CH22_MULTIMARKET_USA_NOT_STANDALONE: Ad set '{group.adset_name}' mixes USA "
                    "with other countries; Tier 1A (USA) must always run in a standalone campaign."
                )
            elif len(tiers) > 1:
                tier_isolation_clean = False
                findings.append(
                    f"CH22_MULTIMARKET_TIER_MIXED_IN_ADSET: Ad set '{group.adset_name}' mixes "
                    f"CPM tiers {tiers}; separate Tier 1A / 1B / 2 / 3 to prevent cheap-CPM spend drain."
                )
            elif "UNKNOWN_TIER" in tiers and len(unique_countries) > 1:
                tier_isolation_clean = False
                findings.append(
                    f"CH22_MULTIMARKET_UNKNOWN_TIER_MIX_RISK: Ad set '{group.adset_name}' mixes "
                    f"unmapped countries {sorted(unique_countries)}; isolate unknown-CPM markets until verified."
                )

            if (
                len(unique_countries) > 1
                and group.top_country_spend_share_pct > _COUNTRY_DOMINANCE_MAX_SHARE_PCT
            ):
                tier_isolation_clean = False
                findings.append(
                    f"CH22_MULTIMARKET_SPEND_SKEW_DOMINANCE: Ad set '{group.adset_name}' has "
                    f"{_q2(group.top_country_spend_share_pct)}% spend in one country (> 75% threshold)."
                )

        localization_compliant = True
        if inp.multi_language_markets_active:
            if not inp.multi_language_dynamic_ads_enabled:
                localization_compliant = False
                findings.append(
                    "CH22_MULTIMARKET_DYNAMIC_LANGUAGE_DISABLED: Enable Ad Level > Languages > "
                    "Create ads in multiple languages for multi-language markets."
                )
            if inp.language_preview_text_truncated:
                localization_compliant = False
                findings.append(
                    "CH22_MULTIMARKET_LANGUAGE_TEXT_TRUNCATED: Language Preview shows truncated copy; "
                    "shorten localized headlines/primary text."
                )

        if not inp.localized_currency_vat_enabled:
            localization_compliant = False
            findings.append(
                "CH22_MULTIMARKET_LOCALIZED_CURRENCY_VAT_MISSING: Enable localized currency & VAT "
                "(e.g. Shopify Markets) per target country."
            )

        if not inp.capi_currency_value_matched:
            localization_compliant = False
            findings.append(
                "CH22_MULTIMARKET_CAPI_CURRENCY_MISMATCH: CAPI Purchase currency/value must match "
                "localized storefront order currency."
            )

        passed = tier_isolation_clean and localization_compliant and len(findings) == 0
        return MultiMarketScalingAuditDTO(
            passed=passed,
            tier_isolation_clean=tier_isolation_clean,
            localization_compliant=localization_compliant,
            adset_tiers_detected=adset_tiers_detected,
            findings=tuple(findings),
        )

    def audit_marketing_api_automation(
        self, inp: MarketingApiAutomationInput
    ) -> MarketingApiAutomationAuditDTO:
        findings: List[str] = []
        automation_required = inp.monthly_spend_usd >= _API_AUTOMATION_MIN_MONTHLY_SPEND_USD

        live_mer = (
            _q2(inp.today_shopify_sales_usd / inp.today_meta_spend_usd)
            if inp.today_meta_spend_usd > _ZERO
            else _q2(_ZERO)
        )
        hook_rate_pct = (
            min(_q2(_HUNDRED), _q2((Decimal(inp.video_3_sec_views) / Decimal(inp.video_impressions)) * _HUNDRED))
            if inp.video_impressions > 0
            else _q2(_ZERO)
        )
        hold_rate_pct = (
            min(_q2(_HUNDRED), _q2((Decimal(inp.video_thruplay_views) / Decimal(inp.video_3_sec_views)) * _HUNDRED))
            if inp.video_3_sec_views > 0
            else _q2(_ZERO)
        )

        if inp.video_3_sec_views > inp.video_impressions or inp.video_thruplay_views > inp.video_3_sec_views:
            findings.append(
                "CH22_API_VIDEO_METRIC_ANOMALY: Video funnel counts exceed parent denominator "
                "(3s_views > impressions or thruplay > 3s_views), inflating Hook/Hold Rate > 100%."
            )

        token_governance_valid = (
            inp.system_user_token_configured
            and inp.token_never_expires
            and inp.token_has_ads_read
            and inp.token_has_ads_management
        )
        workflows_complete = (
            inp.inventory_auto_pause_workflow_active
            and inp.hourly_live_mer_slack_alert_active
            and inp.daily_hook_hold_sheet_report_active
        )
        any_automation_active = (
            inp.system_user_token_configured
            or inp.inventory_auto_pause_workflow_active
            or inp.hourly_live_mer_slack_alert_active
            or inp.daily_hook_hold_sheet_report_active
        )

        if automation_required:
            if not inp.system_user_token_configured or not inp.token_never_expires:
                findings.append(
                    "CH22_API_SYSTEM_USER_TOKEN_MISSING: Configure a permanent (Never expire) "
                    "Admin System User Access Token in Business Settings."
                )
            if not (inp.token_has_ads_read and inp.token_has_ads_management):
                findings.append(
                    "CH22_API_REQUIRED_SCOPES_MISSING: System User token requires both "
                    "ads_read and ads_management permissions."
                )
            if not inp.inventory_auto_pause_workflow_active:
                findings.append(
                    "CH22_API_INVENTORY_AUTOPAUSE_MISSING: Activate n8n/Make workflow to PAUSE ads "
                    f"when Shopify inventory_quantity < {_INVENTORY_AUTO_PAUSE_THRESHOLD} + Slack alert."
                )
            if not inp.hourly_live_mer_slack_alert_active:
                findings.append(
                    "CH22_API_LIVE_MER_ALERT_MISSING: Enable hourly Meta Insights + Shopify Live MER "
                    "alert to #profit-alerts Slack channel."
                )
            if not inp.daily_hook_hold_sheet_report_active:
                findings.append(
                    "CH22_API_HOOK_HOLD_REPORT_MISSING: Enable daily 8AM Hook/Hold Rate API report to Sheets."
                )

        if inp.low_inventory_active_ads_count > 0:
            findings.append(
                f"CH22_API_LOW_INVENTORY_ADS_STILL_ACTIVE: {inp.low_inventory_active_ads_count} "
                f"active ad(s) have inventory < {_INVENTORY_AUTO_PAUSE_THRESHOLD}; pause immediately via API."
            )

        if automation_required or any_automation_active:
            if inp.api_poll_interval_minutes < _MIN_API_POLL_INTERVAL_MINUTES:
                findings.append(
                    f"CH22_API_RATE_LIMIT_POLL_TOO_FAST: API poll interval {inp.api_poll_interval_minutes}m "
                    "< 30m risks Meta Graph API Rate Limit; schedule every 30-60 minutes."
                )
            elif inp.api_poll_interval_minutes > _MAX_API_POLL_INTERVAL_MINUTES:
                findings.append(
                    f"CH22_API_POLL_INTERVAL_TOO_SLOW: API poll interval {inp.api_poll_interval_minutes}m "
                    "exceeds 30-60m operational window."
                )

        passed = len(findings) == 0
        return MarketingApiAutomationAuditDTO(
            passed=passed,
            automation_required_for_spend=automation_required,
            token_governance_valid=token_governance_valid,
            workflows_complete=workflows_complete,
            live_mer=live_mer,
            hook_rate_pct=hook_rate_pct,
            hold_rate_pct=hold_rate_pct,
            findings=tuple(findings),
        )

    def audit_emergency_crisis(
        self, inp: EmergencyCrisisPlaybookInput
    ) -> EmergencyCrisisPlaybookAuditDTO:
        findings: List[str] = []

        if inp.crisis_type == "NONE":
            return EmergencyCrisisPlaybookAuditDTO(
                passed=True,
                crisis_type="NONE",
                triage_complete=True,
                post_mortem_compliant=True,
                findings=(),
            )

        triage_complete = True
        if inp.crisis_type == "SPEND_NO_SALES":
            if inp.checkout_broken_on_mobile_test and not inp.all_ads_paused_during_outage:
                triage_complete = False
                findings.append(
                    "CH22_CRISIS_SITE_BROKEN_ADS_STILL_ACTIVE: Mobile test checkout failed; "
                    "pause ALL ads immediately until checkout is restored."
                )
            elif not inp.checkout_broken_on_mobile_test:
                if not inp.testing_ads_paused_or_cut_50pct:
                    triage_complete = False
                    findings.append(
                        "CH22_CRISIS_UNRESOLVED_ACTIVE_BLEED: Pause testing ads or cut budget 50% "
                        "within first 10 minutes of zero-sale spend."
                    )
                if inp.connect_rate_pct < _CONNECT_RATE_MIN_PCT:
                    triage_complete = False
                    findings.append(
                        f"CH22_CRISIS_CONNECT_RATE_LOW: Connect Rate {_q2(inp.connect_rate_pct)}% "
                        "< 70% indicates landing page/tracking drop-off."
                    )
                if not inp.cost_cap_applied_on_recovery:
                    triage_complete = False
                    findings.append(
                        "CH22_CRISIS_COST_CAP_MISSING: Keep proven ad sets only and apply Cost Cap."
                    )

        elif inp.crisis_type == "CPM_3X_SPIKE":
            if (
                inp.auction_competition_increase_pct >= _AUCTION_COMPETITION_SPIKE_PCT
                and not inp.cost_cap_applied_on_recovery
            ) or (
                inp.cpm_spike_multiplier >= _CPM_SPIKE_MULTIPLIER_THRESHOLD
                and not inp.cost_cap_applied_on_recovery
            ):
                triage_complete = False
                findings.append(
                    "CH22_CRISIS_UNRESOLVED_ACTIVE_BLEED: CPM spike / auction competition surge requires "
                    "applying Cost Cap to stop overpaying."
                )
            if not inp.toxic_comments_hidden:
                triage_complete = False
                findings.append(
                    "CH22_CRISIS_TOXIC_COMMENTS_UNHIDDEN: Hide spam/toxic comments on winning ads "
                    "to protect CFS and CPM."
                )
            if not inp.overlapping_adsets_consolidated:
                triage_complete = False
                findings.append(
                    "CH22_CRISIS_OVERLAPPING_ADSETS_ACTIVE: Consolidate overlapping ad sets "
                    "competing in the same auction."
                )

        elif inp.crisis_type == "DOMAIN_OR_PIXEL_FLAG":
            if not inp.flagged_url_ads_paused:
                triage_complete = False
                findings.append(
                    "CH22_CRISIS_FLAGGED_URL_ADS_ACTIVE: Pause all ads pointing to flagged URL immediately."
                )
            if not inp.sensitive_health_or_personal_attr_removed:
                triage_complete = False
                findings.append(
                    "CH22_CRISIS_SENSITIVE_URL_PARAMS_PRESENT: Remove Health/Personal Attributes "
                    "URLs (e.g. /weight-loss) or parameters."
                )
            if not inp.clean_domain_and_backup_pixel_ready or not inp.support_case_id_opened:
                triage_complete = False
                findings.append(
                    "CH22_CRISIS_RECOVERY_LAUNCH_INCOMPLETE: Relaunch on clean domain + Backup Pixel "
                    "within 2h and open Meta Support Case ID."
                )

        post_mortem_compliant = True
        if inp.hours_since_crisis_resolved >= 24 and not (
            inp.post_mortem_5line_written and inp.new_automated_guardrail_added
        ):
            post_mortem_compliant = False
            findings.append(
                "CH22_CRISIS_POST_MORTEM_GUARDRAIL_MISSING: 24h+ post-crisis requires a 5-line "
                "Post-Mortem Note and a new Automated Guardrail."
            )

        passed = triage_complete and post_mortem_compliant and len(findings) == 0
        return EmergencyCrisisPlaybookAuditDTO(
            passed=passed,
            crisis_type=inp.crisis_type,
            triage_complete=triage_complete,
            post_mortem_compliant=post_mortem_compliant,
            findings=tuple(findings),
        )

    def audit(
        self, inp: Chapter22PeakSeasonMultimarketApiInput
    ) -> Chapter22PeakSeasonMultimarketApiReport:
        return self.run_audit(inp)

    def run_audit(
        self, inp: Chapter22PeakSeasonMultimarketApiInput
    ) -> Chapter22PeakSeasonMultimarketApiReport:
        warnings: List[str] = []
        priority_fix_plan: List[str] = []
        scaling_blocked = False

        peak_res: Optional[PeakSeasonEngineeringAuditDTO] = None
        multimarket_res: Optional[MultiMarketScalingAuditDTO] = None
        api_res: Optional[MarketingApiAutomationAuditDTO] = None
        crisis_res: Optional[EmergencyCrisisPlaybookAuditDTO] = None

        if inp.peak_season is not None:
            peak_res = self.audit_peak_season(inp.peak_season)
            priority_fix_plan.extend(peak_res.findings)
            if _has_block_code(peak_res.findings, _PEAK_BLOCK_CODES):
                scaling_blocked = True

        if inp.multi_market is not None:
            multimarket_res = self.audit_multi_market(inp.multi_market)
            priority_fix_plan.extend(multimarket_res.findings)
            if _has_block_code(multimarket_res.findings, _MULTIMARKET_BLOCK_CODES):
                scaling_blocked = True

        if inp.marketing_api_automation is not None:
            api_res = self.audit_marketing_api_automation(inp.marketing_api_automation)
            priority_fix_plan.extend(api_res.findings)
            if _has_block_code(api_res.findings, _API_AUTOMATION_BLOCK_CODES):
                scaling_blocked = True

        if inp.emergency_crisis is not None:
            crisis_res = self.audit_emergency_crisis(inp.emergency_crisis)
            priority_fix_plan.extend(crisis_res.findings)
            if _has_block_code(crisis_res.findings, _CRISIS_BLOCK_CODES):
                scaling_blocked = True

        sub_results = [r for r in (peak_res, multimarket_res, api_res, crisis_res) if r is not None]
        if not sub_results:
            warnings.append(
                "Chapter 22 Peak Season, Multi-Market, Marketing API & Crisis audit skipped: no telemetry sections provided."
            )
            overall_passed = True
        else:
            overall_passed = all(r.passed for r in sub_results)

        return Chapter22PeakSeasonMultimarketApiReport(
            ad_account_id=inp.ad_account_id,
            overall_passed=overall_passed,
            scaling_blocked=scaling_blocked,
            peak_season_audit=peak_res,
            multi_market_audit=multimarket_res,
            marketing_api_automation_audit=api_res,
            emergency_crisis_audit=crisis_res,
            priority_fix_plan=tuple(priority_fix_plan),
            warnings=tuple(warnings),
        )
