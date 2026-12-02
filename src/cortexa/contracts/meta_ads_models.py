# File: E:\Cortexa\src\cortexa\contracts\meta_ads_models.py
"""L0 Pure Contracts & Decimal DTOs for the Cortexa 'metas' (Meta Hospital) Subsystem.

Strict L0 invariants (enforced by cortexa.contracts.arch_gate.ArchitectureAndAntiGamingGate):
- Python standard library + Decimal ONLY (zero third-party runtime drivers).
- Zero mocks, zero silent exception swallowing, zero sleep calls, zero stubs.
- All monetary, budget, ROAS, MER, CPA, POAS, rate, and statistical values use Decimal.
- All mutating campaign specs default strictly to status="PAUSED".
"""
from __future__ import annotations

from dataclasses import dataclass, field, fields, is_dataclass
from decimal import Decimal
from enum import Enum
from typing import Any, Dict, FrozenSet, List, Optional, Tuple


RATE_LIMIT_ERROR_CODES: FrozenSet[int] = frozenset({4, 17, 613, 80000, 80003, 80004})
DEPRECATED_V25_PLUS_FIELDS: FrozenSet[str] = frozenset(
    {"smart_promotion_type", "existing_customer_budget_percentage"}
)
DEPRECATED_VIEW_WINDOWS: FrozenSet[str] = frozenset({"7d_view", "28d_view"})
VALID_2026_ATTRIBUTION_WINDOWS: FrozenSet[str] = frozenset(
    {"1d_click", "7d_click", "1d_view", "incrementality"}
)
FORBIDDEN_ADVANTAGE_PLACEMENT_KEYS: FrozenSet[str] = frozenset(
    {
        "publisher_platforms",
        "facebook_positions",
        "instagram_positions",
        "audience_network_positions",
        "messenger_positions",
        "excluded_publisher_categories",
    }
)


def _serialize_value(value: Any) -> Any:
    """Recursively convert stdlib DTOs, Enums, Decimals, and tuples into JSON-safe primitives."""
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, Decimal):
        return str(value)
    if is_dataclass(value) and not isinstance(value, type):
        return {f.name: _serialize_value(getattr(value, f.name)) for f in fields(value)}
    if isinstance(value, (list, tuple)):
        return [_serialize_value(item) for item in value]
    if isinstance(value, dict):
        return {str(k): _serialize_value(v) for k, v in value.items()}
    return value


class _SerializableDTO:
    """Base mixin providing consistent Cortexa to_dict() and model_dump() serialization."""

    def to_dict(self) -> Dict[str, Any]:
        return _serialize_value(self)

    def model_dump(self) -> Dict[str, Any]:
        return _serialize_value(self)


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------
class TreatmentTier(str, Enum):
    TIER_1_REPAIR = "TIER_1_REPAIR"
    TIER_2_STAGED_PAUSED = "TIER_2_STAGED_PAUSED"
    TIER_3_LIVE_SCALE = "TIER_3_LIVE_SCALE"


class GateVerdict(str, Enum):
    ALLOW_MUTATION = "ALLOW_MUTATION"
    FAIL_CLOSED_ABORT = "FAIL_CLOSED_ABORT"


class BidStrategy(str, Enum):
    LOWEST_COST_WITHOUT_CAP = "LOWEST_COST_WITHOUT_CAP"
    COST_CAP = "COST_CAP"
    LOWEST_COST_WITH_BID_CAP = "LOWEST_COST_WITH_BID_CAP"
    LOWEST_COST_WITH_MIN_ROAS = "LOWEST_COST_WITH_MIN_ROAS"


class AdvantageState(str, Enum):
    ADVANTAGE_PLUS_SALES = "ADVANTAGE_PLUS_SALES"
    ADVANTAGE_PLUS_APP = "ADVANTAGE_PLUS_APP"
    ADVANTAGE_PLUS_LEADS = "ADVANTAGE_PLUS_LEADS"
    DISABLED = "DISABLED"


class CreativeVerdict(str, Enum):
    WINNER = "WINNER"
    HOOK_WEAK = "HOOK_WEAK"
    HOLD_WEAK = "HOLD_WEAK"
    FATIGUED = "FATIGUED"
    CFS_RISK = "CFS_RISK"


class SignificanceVerdict(str, Enum):
    SIGNIFICANT_WINNER = "SIGNIFICANT_WINNER"
    SIGNIFICANT_LOSER = "SIGNIFICANT_LOSER"
    UNDERPOWERED_WAIT = "UNDERPOWERED_WAIT"


class CrmLeadStage(str, Enum):
    MQL = "MQL"
    SQL = "SQL"
    CLOSED_WON = "Purchase"


class ColabJobType(str, Enum):
    ROBYN_MMM = "ROBYN_MMM"
    GEOLIFT_INCREMENTALITY = "GEOLIFT_INCREMENTALITY"
    EWMA_CUSUM_BACKTEST = "EWMA_CUSUM_BACKTEST"


class RateLimitErrorCode(int, Enum):
    APP_LIMIT = 4
    USER_LIMIT = 17
    CUSTOM_LIMIT = 613
    BUC_ADS_INSIGHTS = 80000
    BUC_CUSTOM_AUDIENCE = 80003
    BUC_ADS_MANAGEMENT = 80004


class TreatmentActionType(str, Enum):
    PAUSE_FATIGUED_AD = "PAUSE_FATIGUED_AD"
    FIX_CAPI_TRACKING = "FIX_CAPI_TRACKING"
    ADD_BUYER_EXCLUSION = "ADD_BUYER_EXCLUSION"
    CREATE_PAUSED_OUTCOME_SALES = "CREATE_PAUSED_OUTCOME_SALES"
    CREATE_CURATED_PRODUCT_SET = "CREATE_CURATED_PRODUCT_SET"
    SCALE_BUDGET_OR_BID = "SCALE_BUDGET_OR_BID"
    ACTIVATE_CAMPAIGN = "ACTIVATE_CAMPAIGN"
    SCHEDULE_PEAK_BUDGET = "SCHEDULE_PEAK_BUDGET"


# ---------------------------------------------------------------------------
# Rate-Limit Header DTOs
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class AppUsageHeaderDTO(_SerializableDTO):
    call_count: int = 0
    total_cputime: int = 0
    total_time: int = 0

    @property
    def max_pct(self) -> Decimal:
        return Decimal(max(self.call_count, self.total_cputime, self.total_time))


@dataclass(frozen=True)
class BucUsageEntryDTO(_SerializableDTO):
    usage_type: str
    call_count: int = 0
    total_cputime: int = 0
    total_time: int = 0
    estimated_time_to_regain_access: int = 0  # minutes; 0 means not yet blocked

    @property
    def max_pct(self) -> Decimal:
        return Decimal(max(self.call_count, self.total_cputime, self.total_time))


@dataclass(frozen=True)
class AdAccountUsageHeaderDTO(_SerializableDTO):
    acc_id_util_pct: Decimal = Decimal("0.00")
    reset_time_duration: int = 0
    ads_api_access_tier: str = "unknown"


@dataclass(frozen=True)
class RateLimitSnapshotDTO(_SerializableDTO):
    app_usage: Optional[AppUsageHeaderDTO] = None
    buc_usage: Dict[str, Tuple[BucUsageEntryDTO, ...]] = field(default_factory=dict)
    ad_account_usage: Optional[AdAccountUsageHeaderDTO] = None
    max_utilization_pct: Decimal = Decimal("0.00")
    regain_access_seconds: int = 0


# ---------------------------------------------------------------------------
# CAPI (Web + CRM) DTOs
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class CapiUserDataDTO(_SerializableDTO):
    em: Tuple[str, ...] = ()
    ph: Tuple[str, ...] = ()
    fn: Tuple[str, ...] = ()
    ln: Tuple[str, ...] = ()
    ct: Tuple[str, ...] = ()
    st: Tuple[str, ...] = ()
    zp: Tuple[str, ...] = ()
    country: Tuple[str, ...] = ()
    db: Tuple[str, ...] = ()
    ge: Tuple[str, ...] = ()
    external_id: Tuple[str, ...] = ()
    # Strictly unhashed browser / connection / messaging identifiers
    fbc: Optional[str] = None
    fbp: Optional[str] = None
    client_ip_address: Optional[str] = None
    client_user_agent: Optional[str] = None
    fb_login_id: Optional[int] = None
    lead_id: Optional[int] = None
    ctwa_clid: Optional[str] = None


@dataclass(frozen=True)
class CapiCustomDataDTO(_SerializableDTO):
    currency: str = "USD"
    value: Decimal = Decimal("0.00")
    content_ids: Tuple[str, ...] = ()
    content_type: Optional[str] = None
    num_items: Optional[int] = None
    order_id: Optional[str] = None
    event_source: Optional[str] = None
    lead_event_source: Optional[str] = None

    def __post_init__(self) -> None:
        cleaned = self.currency.strip().upper()
        if len(cleaned) != 3 or not cleaned.isalpha():
            raise ValueError(f"currency must be a 3-letter ISO 4217 code, got {self.currency!r}")
        if not self.value.is_finite() or self.value < Decimal("0"):
            raise ValueError(f"value must be finite and >= 0, got {self.value!r}")


@dataclass(frozen=True)
class CapiEventDTO(_SerializableDTO):
    event_name: str
    event_time: int
    event_id: str
    user_data: CapiUserDataDTO
    action_source: str = "website"
    event_source_url: Optional[str] = None
    custom_data: Optional[CapiCustomDataDTO] = None
    opt_out: bool = False
    data_processing_options: Tuple[str, ...] = ()
    data_processing_options_country: Optional[int] = None
    data_processing_options_state: Optional[int] = None

    def __post_init__(self) -> None:
        if not self.event_name.strip():
            raise ValueError("event_name is required")
        if not self.event_id.strip():
            raise ValueError("event_id is required for 48-hour Pixel/CAPI deduplication")
        if self.event_time <= 0:
            raise ValueError("event_time must be a positive Unix epoch timestamp")


@dataclass(frozen=True)
class CrmCapiLeadEventDTO(_SerializableDTO):
    dataset_id: str
    event_id: str
    event_time: int
    stage: CrmLeadStage
    lead_event_source: str
    lead_id: Optional[int] = None
    ctwa_clid: Optional[str] = None
    action_source: str = "system_generated"
    event_source: str = "crm"
    value: Optional[Decimal] = None
    currency: str = "USD"
    external_id_sha256: Optional[str] = None

    def __post_init__(self) -> None:
        if self.lead_id is None and not (self.ctwa_clid and self.ctwa_clid.strip()):
            raise ValueError("CRM CAPI event requires either lead_id or ctwa_clid")
        if self.lead_id is not None and self.lead_id <= 0:
            raise ValueError("lead_id must be a positive unhashed integer")
        if not self.lead_event_source.strip():
            raise ValueError("lead_event_source is required for CRM CAPI events")
        if self.action_source != "system_generated":
            raise ValueError("CRM Conversion Leads events require action_source='system_generated'")


@dataclass(frozen=True)
class CapiDispatchRequestDTO(_SerializableDTO):
    pixel_id: str
    events: Tuple[CapiEventDTO, ...]
    test_event_code: Optional[str] = None
    is_production: bool = True

    def __post_init__(self) -> None:
        if not self.pixel_id.strip():
            raise ValueError("pixel_id is required")
        if not self.events:
            raise ValueError("events cannot be empty")
        if len(self.events) > 1000:
            raise ValueError("Meta CAPI accepts at most 1000 events per batch")
        if self.is_production and self.test_event_code:
            raise ValueError("test_event_code is forbidden in production CAPI dispatch")


@dataclass(frozen=True)
class CapiDispatchResultDTO(_SerializableDTO):
    pixel_id: str
    dispatched_count: int
    dedup_skipped_count: int
    events_received: int
    fbtrace_id: Optional[str] = None
    deferred_to_queue: bool = False
    emq_warnings: Tuple[str, ...] = ()


# ---------------------------------------------------------------------------
# Advantage+ Sales (OUTCOME_SALES) & Budget Schedule DTOs
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class OutcomeSalesSpecDTO(_SerializableDTO):
    ad_account_id: str
    campaign_name: str
    adset_name: str
    pixel_id: str
    custom_event_type: str = "PURCHASE"
    status: str = "PAUSED"
    confirm_active_spend: bool = False
    daily_budget: Optional[Decimal] = None
    lifetime_budget: Optional[Decimal] = None
    bid_strategy: BidStrategy = BidStrategy.LOWEST_COST_WITHOUT_CAP
    bid_amount: Optional[Decimal] = None
    roas_average_floor: Optional[Decimal] = None
    special_ad_categories: Tuple[str, ...] = ()
    countries: Tuple[str, ...] = ("US",)
    advantage_audience: int = 1
    restrict_mobile_devices_v27: bool = False
    excluded_custom_audience_ids: Tuple[str, ...] = ()
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    extra_params: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.status not in ("PAUSED", "ACTIVE"):
            raise ValueError(f"status must be 'PAUSED' or 'ACTIVE', got {self.status!r}")
        if self.status == "ACTIVE" and not self.confirm_active_spend:
            raise ValueError("Mutations default to PAUSED; set confirm_active_spend=True to launch ACTIVE")
        if (self.daily_budget is None) == (self.lifetime_budget is None):
            raise ValueError("Provide exactly one of daily_budget or lifetime_budget at campaign level")
        if self.daily_budget is not None and self.daily_budget <= Decimal("0"):
            raise ValueError("daily_budget must be > 0")
        if self.lifetime_budget is not None:
            if self.lifetime_budget <= Decimal("0"):
                raise ValueError("lifetime_budget must be > 0")
            if not self.end_time:
                raise ValueError("end_time is required when using lifetime_budget")
        if self.bid_strategy in (BidStrategy.COST_CAP, BidStrategy.LOWEST_COST_WITH_BID_CAP):
            if self.bid_amount is None or self.bid_amount <= Decimal("0"):
                raise ValueError(f"Positive bid_amount is required for {self.bid_strategy.value}")
        if self.bid_strategy == BidStrategy.LOWEST_COST_WITH_MIN_ROAS:
            if self.roas_average_floor is None or self.roas_average_floor <= Decimal("0"):
                raise ValueError("Positive roas_average_floor is required for LOWEST_COST_WITH_MIN_ROAS")
        if self.advantage_audience not in (0, 1):
            raise ValueError("advantage_audience must be 0 or 1")
        if not self.countries:
            raise ValueError("At least one country ISO code is required")

        deprecated_hit = DEPRECATED_V25_PLUS_FIELDS.intersection(self.extra_params.keys())
        if deprecated_hit:
            raise ValueError(f"Deprecated v25+/v27.0 fields blocked: {sorted(deprecated_hit)}")

        placement_hit = FORBIDDEN_ADVANTAGE_PLACEMENT_KEYS.intersection(self.extra_params.keys())
        if placement_hit:
            raise ValueError(f"Placement restrictions break ADVANTAGE_PLUS_SALES: {sorted(placement_hit)}")


@dataclass(frozen=True)
class OutcomeSalesResultDTO(_SerializableDTO):
    campaign_id: str
    adset_id: str
    status: str
    objective: str = "OUTCOME_SALES"
    advantage_state: AdvantageState = AdvantageState.DISABLED
    is_advantage_plus_sales: bool = False
    daily_budget_minor_units: Optional[int] = None
    lifetime_budget_minor_units: Optional[int] = None
    break_even_roas_estimate: Optional[Decimal] = None


@dataclass(frozen=True)
class BudgetScheduleSpecDTO(_SerializableDTO):
    target_object_id: str
    budget_value: int
    budget_value_type: str  # "ABSOLUTE" | "MULTIPLIER"
    time_start: int
    time_end: int
    min_roas_floor: Decimal
    verified_in_readback: bool = False

    def __post_init__(self) -> None:
        if self.budget_value_type not in ("ABSOLUTE", "MULTIPLIER"):
            raise ValueError("budget_value_type must be 'ABSOLUTE' or 'MULTIPLIER'")
        if self.budget_value <= 0:
            raise ValueError("budget_value must be > 0")
        if (self.time_end - self.time_start) < 10800:
            raise ValueError("Budget schedule duration must be at least 3 hours (10800 seconds)")
        if self.budget_value_type == "MULTIPLIER" and self.budget_value > 800:
            raise ValueError("Budget schedule multiplier cannot exceed 8x (800%)")


# ---------------------------------------------------------------------------
# Unit Economics, Creative, NCAC, Catalog, Overlap & Colab DTOs
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class UnitEconomicsDTO(_SerializableDTO):
    spend: Decimal
    revenue: Decimal
    orders: int
    aov: Decimal
    cogs_per_order: Decimal
    shipping_and_fees_per_order: Decimal
    cm1_per_order: Decimal
    cm2_per_order: Decimal
    gross_margin_ratio: Decimal
    mer: Decimal
    break_even_roas: Decimal
    break_even_cpa: Decimal
    poas: Decimal


@dataclass(frozen=True)
class CreativeMetricsDTO(_SerializableDTO):
    ad_id: str
    ad_name: str
    impressions: int
    video_3s_views: int
    thruplay_views: int
    link_clicks: int
    spend: Decimal
    frequency_7d: Decimal
    thumbstop_rate_pct: Decimal
    hook_rate_pct: Decimal
    hold_rate_pct: Decimal
    ctr_pct: Decimal
    cfs_score: Decimal
    verdict: CreativeVerdict


@dataclass(frozen=True)
class NcacSignificanceDTO(_SerializableDTO):
    campaign_id: str
    total_spend: Decimal
    new_customer_orders: int
    returning_customer_orders: int
    new_customer_revenue: Decimal
    returning_customer_revenue: Decimal
    ncac: Optional[Decimal]
    n_roas: Decimal
    blended_roas: Decimal
    returning_cannibalization_pct: Decimal
    control_conversions: int
    control_trials: int
    variant_conversions: int
    variant_trials: int
    z_score: Decimal
    p_value: Decimal
    alpha: Decimal
    min_conversions_met: bool
    is_statistically_significant: bool
    verdict: SignificanceVerdict


@dataclass(frozen=True)
class CatalogCustomLabelAuditDTO(_SerializableDTO):
    catalog_id: str
    total_skus: int
    in_stock_skus: int
    label_slot: str
    hero_skus: int
    cash_cow_skus: int
    hidden_gem_skus: int
    zombie_skus: int
    catalog_match_rate_pct: Decimal
    out_of_stock_waste_spend: Decimal
    curated_product_set_id: Optional[str] = None


@dataclass(frozen=True)
class AuctionOverlapDTO(_SerializableDTO):
    adset_a_id: str
    adset_b_id: str
    overlap_rate_pct: Decimal
    account_hhi: Decimal
    is_self_bidding_risk: bool
    recommended_action: str


@dataclass(frozen=True)
class SeasonalityBidFloorDTO(_SerializableDTO):
    campaign_id: str
    event_window: str
    baseline_daily_budget: Decimal
    surge_multiplier: Decimal
    duration_hours: int
    gross_margin_ratio: Decimal
    break_even_roas: Decimal
    dynamic_min_roas_floor: Decimal
    dynamic_cost_cap: Optional[Decimal] = None
    auto_revert_scheduled: bool = True

    def __post_init__(self) -> None:
        if self.surge_multiplier <= Decimal("0") or self.surge_multiplier > Decimal("8.00"):
            raise ValueError("surge_multiplier must be in (0, 8.00]")
        if self.duration_hours < 3:
            raise ValueError("duration_hours must be >= 3")


@dataclass(frozen=True)
class ColabEconometricsJobDTO(_SerializableDTO):
    job_id: str
    job_type: ColabJobType
    runtime_id: Optional[str] = None
    session_id: Optional[str] = None
    max_cell_seconds: int = 290
    incremental_roas: Optional[Decimal] = None
    ci_low: Optional[Decimal] = None
    ci_high: Optional[Decimal] = None
    is_statistically_significant: bool = False
    runtime_deleted_in_finally: bool = False
    warnings: Tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.max_cell_seconds <= 0 or self.max_cell_seconds >= 300:
            raise ValueError("max_cell_seconds must be strictly < 300 due to Colab MCP stream cutoff")


# ---------------------------------------------------------------------------
# 5-Gate Verifier, Saga Rollback & Meta Hospital Diagnosis/Treatment DTOs
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class FiveGateAuditInputDTO(_SerializableDTO):
    tier: TreatmentTier
    max_buc_pct: Decimal
    has_prod_test_event_code: bool
    uses_deprecated_view_window: bool
    emq_score: Decimal
    dedup_rate_pct: Decimal
    mer: Decimal
    break_even_roas: Decimal
    cfs_score: Decimal
    stat_sig_passed: bool = True
    auction_overlap_pct: Decimal = Decimal("0.00")
    extra_blockers: Tuple[str, ...] = ()


@dataclass(frozen=True)
class FiveGateVerdictDTO(_SerializableDTO):
    verdict: GateVerdict
    tier: TreatmentTier
    failed_gates: Tuple[str, ...] = ()
    bypassed_gates: Tuple[str, ...] = ()
    remediation_hints: Tuple[str, ...] = ()


@dataclass(frozen=True)
class TreatmentActionDTO(_SerializableDTO):
    action_id: str
    action_type: TreatmentActionType
    tier: TreatmentTier
    target_id: str
    summary: str
    parameters: Dict[str, Any] = field(default_factory=dict)
    default_status: str = "PAUSED"
    requires_hitl_approval: bool = True


@dataclass(frozen=True)
class SagaRollbackReceiptDTO(_SerializableDTO):
    failed_step: str
    error_message: str
    created_object_ids: Tuple[str, ...] = ()
    rolled_back_ids: Tuple[str, ...] = ()
    rollback_succeeded: bool = True


@dataclass(frozen=True)
class HospitalDiagnosisDTO(_SerializableDTO):
    ad_account_id: str
    generated_at_epoch: int
    unit_economics: UnitEconomicsDTO
    emq_score: Decimal
    dedup_rate_pct: Decimal
    cfs_score: Decimal
    max_buc_pct: Decimal
    creative_audits: Tuple[CreativeMetricsDTO, ...] = ()
    ncac_audits: Tuple[NcacSignificanceDTO, ...] = ()
    catalog_audits: Tuple[CatalogCustomLabelAuditDTO, ...] = ()
    overlap_audits: Tuple[AuctionOverlapDTO, ...] = ()
    queued_treatments: Tuple[TreatmentActionDTO, ...] = ()
    five_gate_preview: Optional[FiveGateVerdictDTO] = None
