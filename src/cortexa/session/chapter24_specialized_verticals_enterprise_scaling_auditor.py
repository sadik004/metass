"""Chapter 24: Specialized Business Verticals & Enterprise Scaling Playbook.

Implements Master Meta Ads Engineering Handbook Chapter 24 (Sections 24.1 - 24.6):
- 24.1 Local Brick-and-Mortar & Offline POS CAPI (action_source="physical_store",
       SHA-256 PII hashing, event_id Invoice ID dedup, <=48h upload SLA,
       Match Rate >=70%, Store Locations & Dynamic Location Extensions)
- 24.2 Collaborative Ads (CPAS) — Marketplace & Retail Partner Catalogs
       (Shared Catalog Segment, SALES objective with catalog, marketplace callout,
       in-stock SKUs > 0, Purchase ROAS attribution)
- 24.3 Non-Retail Specialized Catalog Schemas (Travel, Automotive, Real Estate)
       (Vertical-specific required columns, matching Pixel/CAPI content_type,
       Travel checkin/checkout dates, Real Estate Special Ad Category: HOUSING)
- 24.4 B2B Account-Based Marketing (ABM) & LinkedIn-to-Meta Bridging
       (ACV >= $3,000, personal email/phone enrichment for >=65% match rate,
       UTM cohort retargeting bridge, <=2s executive hook & non-direct-Buy offer)
- 24.5 Paid Retention & Churn-Prevention Ads (Subscription & Repeat Funnels)
       (5%-8% budget share, non-overlapping Exclusion Window Sandwiching:
       Cohort 1 Day 14-45 onboarding/no hard pitch, Cohort 2 Day 60-150 win-back,
       7-day frequency cap <= 3.0)
- 24.6 Causal Measurement — Marketing Mix Modeling (Meta Robyn) & Data Clean Rooms
       (>=104 weekly rows, 7 required MMM columns, NRMSE < 0.10 & DECOMP.RSSD < 0.10,
       30-day MER cross-validation, Data Clean Room for privacy-regulated enterprises)

Strict engineering invariants:
- Pure Decimal arithmetic (allow_inf_nan=False, ROUND_HALF_UP), zero binary float.
- Pydantic v2 DTOs with ConfigDict(extra="ignore", frozen=True).
- O(1) lookup sets/dicts; zero quadratic scans; zero silent exception masking.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_DOWN, ROUND_HALF_UP
from typing import Dict, FrozenSet, List, Literal, Optional, Tuple

from pydantic import BaseModel, ConfigDict, Field, field_validator


_ZERO = Decimal("0")
_HUNDRED = Decimal("100")
_Q2 = Decimal("0.01")
_Q4 = Decimal("0.0001")

# 24.1 Local Brick-and-Mortar & Offline POS CAPI thresholds
_POS_MAX_UPLOAD_DELAY_HOURS = 48
_POS_MIN_MATCH_RATE_PCT = Decimal("70.00")

# 24.3 Specialized Vertical Catalog Schemas (O(1) lookup)
_VERTICAL_CATALOG_SPECS: Dict[str, Dict[str, object]] = {
    "TRAVEL": {
        "expected_content_type": "hotel",
        "required_columns": frozenset(
            {
                "hotel_id",
                "name",
                "address",
                "latitude",
                "longitude",
                "base_price",
                "image[0].url",
                "url",
            }
        ),
    },
    "AUTOMOTIVE": {
        "expected_content_type": "vehicle",
        "required_columns": frozenset(
            {
                "vehicle_id",
                "vin",
                "title",
                "make",
                "model",
                "year",
                "mileage.value",
                "price",
                "exterior_color",
                "address",
            }
        ),
    },
    "REAL_ESTATE": {
        "expected_content_type": "home_listing",
        "required_columns": frozenset(
            {
                "home_listing_id",
                "name",
                "availability",
                "address",
                "latitude",
                "longitude",
                "price",
                "num_beds",
                "num_baths",
                "property_type",
            }
        ),
    },
}

# 24.4 B2B ABM thresholds
_B2B_HIGH_ACV_USD = Decimal("3000.00")
_B2B_MIN_ENRICHED_MATCH_RATE_PCT = Decimal("65.00")
_B2B_MAX_HOOK_CALLOUT_SECONDS = Decimal("2.00")
_B2B_ALLOWED_OFFERS: FrozenSet[str] = frozenset(
    {"ROI_CALCULATOR", "CASE_STUDY", "EXECUTIVE_DEMO"}
)

# 24.5 Paid Retention & Churn-Prevention thresholds
_RETENTION_MIN_BUDGET_PCT = Decimal("5.00")
_RETENTION_MAX_BUDGET_PCT = Decimal("8.00")
_RETENTION_MAX_FREQ_7D = Decimal("3.00")

# 24.6 MMM (Meta Robyn) & Data Clean Room thresholds
_MMM_MIN_HISTORICAL_WEEKS = 104
_MMM_MAX_NRMSE = Decimal("0.10")
_MMM_MAX_DECOMP_RSSD = Decimal("0.10")
_MMM_REQUIRED_COLUMNS: FrozenSet[str] = frozenset(
    {
        "DATE",
        "net_revenue",
        "meta_spend",
        "meta_impressions",
        "google_spend",
        "tiktok_spend",
        "organic_promo_flag",
    }
)
_MMM_REQUIRED_COLUMNS_LOWER: FrozenSet[str] = frozenset(
    c.lower() for c in _MMM_REQUIRED_COLUMNS
)

# Blocking code sets (O(1) membership)
_LOCAL_POS_BLOCK_CODES: FrozenSet[str] = frozenset(
    {
        "CH24_LOCAL_POS_UNHASHED_PII",
        "CH24_LOCAL_POS_INVALID_ACTION_SOURCE",
        "CH24_LOCAL_POS_MISSING_EVENT_ID",
        "CH24_LOCAL_POS_UPLOAD_DELAY_EXCEEDS_48H",
        "CH24_LOCAL_POS_MATCH_RATE_BELOW_70",
    }
)
_CPAS_BLOCK_CODES: FrozenSet[str] = frozenset(
    {
        "CH24_CPAS_TRAFFIC_OBJECTIVE_BLIND",
        "CH24_CPAS_SHARED_CATALOG_NOT_ACCEPTED",
        "CH24_CPAS_ZERO_IN_STOCK_SKUS",
        "CH24_CPAS_PURCHASE_ROAS_NOT_RECORDED",
    }
)
_VERTICAL_CATALOG_BLOCK_CODES: FrozenSet[str] = frozenset(
    {
        "CH24_VERTICAL_CATALOG_GENERIC_PRODUCT_SCHEMA",
        "CH24_VERTICAL_CATALOG_MISSING_REQUIRED_COLUMNS",
        "CH24_VERTICAL_CATALOG_PIXEL_CONTENT_TYPE_MISMATCH",
        "CH24_VERTICAL_REAL_ESTATE_MISSING_HOUSING_CATEGORY",
        "CH24_VERTICAL_TRAVEL_MISSING_CHECKIN_CHECKOUT_DATES",
        "CH24_VERTICAL_CATALOG_DIAGNOSTICS_ERRORS",
    }
)
_B2B_ABM_BLOCK_CODES: FrozenSet[str] = frozenset(
    {
        "CH24_B2B_ABM_BROAD_NO_FILTERING",
        "CH24_B2B_ABM_CORPORATE_EMAIL_ONLY_LOW_MATCH",
        "CH24_B2B_ABM_MISSING_UTM_BRIDGE_AUDIENCE",
    }
)
_RETENTION_BLOCK_CODES: FrozenSet[str] = frozenset(
    {
        "CH24_RETENTION_COHORT_OVERLAP_EXCLUSION_MISSING",
        "CH24_RETENTION_COHORT1_HARD_SALES_PITCH",
        "CH24_RETENTION_FREQUENCY_CAP_EXCEEDED",
    }
)
_MMM_CLEAN_ROOM_BLOCK_CODES: FrozenSet[str] = frozenset(
    {
        "CH24_MMM_INSUFFICIENT_HISTORICAL_WEEKS",
        "CH24_MMM_MISSING_REQUIRED_COLUMNS",
        "CH24_MMM_ROBYN_NRMSE_HIGH",
        "CH24_MMM_ROBYN_DECOMP_RSSD_HIGH",
        "CH24_CLEAN_ROOM_RAW_PII_EXPOSED",
        "CH24_CLEAN_ROOM_NOT_ENROLLED",
    }
)


def _validate_finite_decimal(value: object) -> Decimal:
    if isinstance(value, bool):
        raise ValueError("Boolean is not a valid Decimal")
    try:
        dec = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError(f"Invalid Decimal value: {value!r}") from exc
    if not dec.is_finite():
        raise ValueError("Decimal value must be finite (NaN/Infinity prohibited)")
    return dec


def _validate_non_empty_str(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("String field must not be empty or whitespace-only")
    return cleaned


def _q2(val: Decimal) -> Decimal:
    return val.quantize(_Q2, rounding=ROUND_HALF_UP)


def _q2_floor(val: Decimal) -> Decimal:
    """Truncate to 2 decimals so 69.995% / 64.995% never round up into passing thresholds in messages."""
    return val.quantize(_Q2, rounding=ROUND_DOWN)


def _q4(val: Decimal) -> Decimal:
    return val.quantize(_Q4, rounding=ROUND_HALF_UP)


# ---------------------------------------------------------------------------
# 24.1 Local Brick-and-Mortar & Offline POS CAPI
# ---------------------------------------------------------------------------


class LocalPosCapiInput(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    store_locations_connected: bool = True
    dynamic_location_extensions_enabled: bool = True
    pos_phone_email_required: bool = True
    pii_sha256_hashed: bool = True
    action_source: str = "physical_store"
    event_id_invoice_present: bool = True
    upload_delay_hours: int = Field(default=24, ge=0)
    match_rate_pct: Decimal = Field(default=Decimal("78.00"), ge=_ZERO, le=_HUNDRED)
    ad_preview_location_pin_verified: bool = True

    @field_validator("action_source")
    @classmethod
    def _v_action_source(cls, v: str) -> str:
        return _validate_non_empty_str(v)

    @field_validator("match_rate_pct", mode="before")
    @classmethod
    def _v_dec(cls, v: object) -> Decimal:
        return _validate_finite_decimal(v)


class LocalPosCapiReport(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    passed: bool
    scaling_blocked: bool
    match_rate_pct: Decimal
    findings: Tuple[str, ...]
    recommendations: Tuple[str, ...]


# ---------------------------------------------------------------------------
# 24.2 Collaborative Ads (CPAS) — Marketplace & Retail Partner Catalogs
# ---------------------------------------------------------------------------


class CollaborativeAdsCpasInput(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    sells_on_third_party_marketplace: bool = True
    marketplace_name: str = "Daraz"
    shared_catalog_requested_and_accepted: bool = True
    catalog_assigned_to_ad_account_and_page: bool = True
    campaign_objective: str = "SALES"
    catalog_sales_enabled: bool = True
    ad_copy_states_marketplace_callout: bool = True
    in_stock_sku_count: int = Field(default=50, ge=0)
    purchase_roas_recorded: bool = True

    @field_validator("marketplace_name", "campaign_objective")
    @classmethod
    def _v_str(cls, v: str) -> str:
        return _validate_non_empty_str(v)


class CollaborativeAdsCpasReport(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    passed: bool
    scaling_blocked: bool
    in_stock_sku_count: int
    findings: Tuple[str, ...]
    recommendations: Tuple[str, ...]


# ---------------------------------------------------------------------------
# 24.3 Non-Retail Specialized Catalog Schemas (Travel, Automotive, Real Estate)
# ---------------------------------------------------------------------------


class SpecializedCatalogInput(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    vertical_type: Literal["TRAVEL", "AUTOMOTIVE", "REAL_ESTATE"]
    catalog_schema_type: str = "VERTICAL_NATIVE"
    feed_columns: Tuple[str, ...] = ()
    pixel_content_type: str = ""
    has_checkin_checkout_dates: bool = True
    special_ad_category: str = "NONE"
    commerce_manager_red_errors: int = Field(default=0, ge=0)

    @field_validator("catalog_schema_type", "special_ad_category")
    @classmethod
    def _v_non_empty(cls, v: str) -> str:
        return _validate_non_empty_str(v)


class SpecializedCatalogReport(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    passed: bool
    scaling_blocked: bool
    vertical_type: str
    expected_content_type: str
    missing_columns: Tuple[str, ...]
    findings: Tuple[str, ...]
    recommendations: Tuple[str, ...]


# ---------------------------------------------------------------------------
# 24.4 B2B Account-Based Marketing (ABM) & LinkedIn-to-Meta Bridging
# ---------------------------------------------------------------------------


class B2bAbmBridgingInput(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    annual_contract_value_usd: Decimal = Field(default=Decimal("5000.00"), ge=_ZERO)
    broad_targeting_without_abm_or_bridge: bool = False
    personal_email_phone_enriched: bool = True
    seed_match_rate_pct: Decimal = Field(default=Decimal("72.00"), ge=_ZERO, le=_HUNDRED)
    utm_bridge_audience_active: bool = True
    executive_callout_seconds: Decimal = Field(default=Decimal("1.50"), ge=_ZERO)
    offer_type: str = "ROI_CALCULATOR"

    @field_validator("offer_type")
    @classmethod
    def _v_offer(cls, v: str) -> str:
        return _validate_non_empty_str(v)

    @field_validator(
        "annual_contract_value_usd",
        "seed_match_rate_pct",
        "executive_callout_seconds",
        mode="before",
    )
    @classmethod
    def _v_dec(cls, v: object) -> Decimal:
        return _validate_finite_decimal(v)


class B2bAbmBridgingReport(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    passed: bool
    scaling_blocked: bool
    annual_contract_value_usd: Decimal
    seed_match_rate_pct: Decimal
    findings: Tuple[str, ...]
    recommendations: Tuple[str, ...]


# ---------------------------------------------------------------------------
# 24.5 Paid Retention & Churn-Prevention Ads
# ---------------------------------------------------------------------------


class PaidRetentionFunnelInput(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    retention_budget_share_pct: Decimal = Field(default=Decimal("6.50"), ge=_ZERO, le=_HUNDRED)
    cohort1_include_days: int = Field(default=45, ge=1)
    cohort1_exclude_days: int = Field(default=14, ge=0)
    cohort1_uses_hard_sales_pitch: bool = False
    cohort2_include_days: int = Field(default=150, ge=1)
    cohort2_exclude_days: int = Field(default=60, ge=0)
    frequency_cap_7d: Decimal = Field(default=Decimal("2.50"), ge=_ZERO)

    @field_validator("retention_budget_share_pct", "frequency_cap_7d", mode="before")
    @classmethod
    def _v_dec(cls, v: object) -> Decimal:
        return _validate_finite_decimal(v)


class PaidRetentionFunnelReport(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    passed: bool
    scaling_blocked: bool
    retention_budget_share_pct: Decimal
    frequency_cap_7d: Decimal
    findings: Tuple[str, ...]
    recommendations: Tuple[str, ...]


# ---------------------------------------------------------------------------
# 24.6 Marketing Mix Modeling (Meta Robyn) & Data Clean Rooms
# ---------------------------------------------------------------------------


class MmmCleanRoomInput(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    mmm_enabled: bool = True
    historical_weeks: int = Field(default=104, ge=0)
    mmm_columns: Tuple[str, ...] = (
        "DATE",
        "net_revenue",
        "meta_spend",
        "meta_impressions",
        "google_spend",
        "tiktok_spend",
        "organic_promo_flag",
    )
    robyn_nrmse: Decimal = Field(default=Decimal("0.07"), ge=_ZERO)
    robyn_decomp_rssd: Decimal = Field(default=Decimal("0.06"), ge=_ZERO)
    budget_allocator_cross_validated_30d_mer: bool = True
    is_privacy_regulated_enterprise: bool = False
    data_clean_room_enrolled: bool = False
    raw_pii_shared_directly_with_meta: bool = False

    @field_validator("robyn_nrmse", "robyn_decomp_rssd", mode="before")
    @classmethod
    def _v_dec(cls, v: object) -> Decimal:
        return _validate_finite_decimal(v)


class MmmCleanRoomReport(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    passed: bool
    scaling_blocked: bool
    historical_weeks: int
    robyn_nrmse: Decimal
    robyn_decomp_rssd: Decimal
    missing_mmm_columns: Tuple[str, ...]
    findings: Tuple[str, ...]
    recommendations: Tuple[str, ...]


# ---------------------------------------------------------------------------
# Unified Chapter 24 Input & Report DTOs
# ---------------------------------------------------------------------------


class Chapter24SpecializedVerticalsInput(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_account_id: str
    local_pos_capi: Optional[LocalPosCapiInput] = None
    collaborative_ads_cpas: Optional[CollaborativeAdsCpasInput] = None
    specialized_catalog: Optional[SpecializedCatalogInput] = None
    b2b_abm_bridging: Optional[B2bAbmBridgingInput] = None
    paid_retention_funnel: Optional[PaidRetentionFunnelInput] = None
    mmm_clean_room: Optional[MmmCleanRoomInput] = None

    @field_validator("ad_account_id")
    @classmethod
    def _v_account_id(cls, v: str) -> str:
        return _validate_non_empty_str(v)


class Chapter24SpecializedVerticalsReport(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_account_id: str
    overall_passed: bool
    scaling_blocked: bool
    local_pos_capi: Optional[LocalPosCapiReport] = None
    collaborative_ads_cpas: Optional[CollaborativeAdsCpasReport] = None
    specialized_catalog: Optional[SpecializedCatalogReport] = None
    b2b_abm_bridging: Optional[B2bAbmBridgingReport] = None
    paid_retention_funnel: Optional[PaidRetentionFunnelReport] = None
    mmm_clean_room: Optional[MmmCleanRoomReport] = None
    priority_fix_plan: Tuple[str, ...]
    warnings: Tuple[str, ...]


# ---------------------------------------------------------------------------
# Auditor Engine
# ---------------------------------------------------------------------------


class Chapter24SpecializedVerticalsAuditor:
    """Pure, deterministic, Decimal-only auditor for Chapter 24."""

    def audit_local_pos_capi(self, inp: LocalPosCapiInput) -> LocalPosCapiReport:
        findings: List[str] = []
        recs: List[str] = []

        if not inp.pii_sha256_hashed:
            findings.append(
                "CH24_LOCAL_POS_UNHASHED_PII: Offline POS customer phone/email must be SHA-256 hashed before CAPI upload."
            )
            recs.append(
                "Hash all POS phone numbers (+country code) and emails with SHA-256 prior to Dataset upload."
            )

        if inp.action_source.strip().lower() != "physical_store":
            findings.append(
                f"CH24_LOCAL_POS_INVALID_ACTION_SOURCE: action_source={inp.action_source!r} must be 'physical_store' for showroom sales."
            )
            recs.append("Set action_source='physical_store' on all offline POS Purchase CAPI events.")

        if not inp.event_id_invoice_present:
            findings.append(
                "CH24_LOCAL_POS_MISSING_EVENT_ID: Missing event_id (Invoice ID) for offline Purchase deduplication."
            )
            recs.append("Pass deterministic POS Invoice ID as event_id on every offline Purchase event.")

        if inp.upload_delay_hours > _POS_MAX_UPLOAD_DELAY_HOURS:
            findings.append(
                f"CH24_LOCAL_POS_UPLOAD_DELAY_EXCEEDS_48H: POS upload delay {inp.upload_delay_hours}h exceeds 24-48h SLA."
            )
            recs.append("Automate daily or real-time webhook POS CAPI sync within 24-48 hours of checkout.")

        match_rate = (
            _q2_floor(inp.match_rate_pct)
            if inp.match_rate_pct < _POS_MIN_MATCH_RATE_PCT
            else _q2(inp.match_rate_pct)
        )
        if inp.match_rate_pct < _POS_MIN_MATCH_RATE_PCT:
            findings.append(
                f"CH24_LOCAL_POS_MATCH_RATE_BELOW_70: Offline POS match rate {match_rate}% is below 70.00% minimum."
            )
            recs.append("Enforce mandatory phone (+880/country code) and email capture at POS checkout.")

        if not inp.store_locations_connected or not inp.dynamic_location_extensions_enabled:
            findings.append(
                "CH24_LOCAL_POS_STORE_LOCATIONS_NOT_CONNECTED: Store Locations or Dynamic Location Extensions disabled."
            )
            recs.append(
                "Connect all branches in Business Settings > Store Locations and enable Dynamic Location Extensions."
            )

        if not inp.pos_phone_email_required:
            findings.append(
                "CH24_LOCAL_POS_MISSING_PHONE_FIELD: POS billing software lacks mandatory phone/email capture."
            )
            recs.append("Add mandatory customer phone/email field to POS checkout workflow.")

        if not inp.ad_preview_location_pin_verified:
            findings.append(
                "CH24_LOCAL_POS_LOCATION_PIN_UNVERIFIED: Ad Preview location pin and branch distance not verified."
            )
            recs.append("Verify branch map pin and distance rendering in Ad Preview.")

        blocked = any(f.split(":", 1)[0] in _LOCAL_POS_BLOCK_CODES for f in findings)
        return LocalPosCapiReport(
            passed=len(findings) == 0,
            scaling_blocked=blocked,
            match_rate_pct=match_rate,
            findings=tuple(findings),
            recommendations=tuple(recs),
        )

    def audit_collaborative_ads_cpas(
        self, inp: CollaborativeAdsCpasInput
    ) -> CollaborativeAdsCpasReport:
        findings: List[str] = []
        recs: List[str] = []

        if inp.sells_on_third_party_marketplace:
            obj = inp.campaign_objective.strip().upper()
            if obj != "SALES" or not inp.catalog_sales_enabled:
                findings.append(
                    f"CH24_CPAS_TRAFFIC_OBJECTIVE_BLIND: Marketplace brand ({inp.marketplace_name}) using objective={obj!r} / catalog={inp.catalog_sales_enabled} instead of SALES + CPAS Catalog."
                )
                recs.append(
                    "Switch from Traffic to Sales objective with the retailer's CPAS Shared Catalog selected."
                )

            if (
                not inp.shared_catalog_requested_and_accepted
                or not inp.catalog_assigned_to_ad_account_and_page
            ):
                findings.append(
                    "CH24_CPAS_SHARED_CATALOG_NOT_ACCEPTED: CPAS Shared Catalog Segment not accepted or not assigned to Ad Account/Page."
                )
                recs.append(
                    "Accept the marketplace Shared Catalog in Business Settings > Data Sources > Catalogs and assign to Ad Account & Page."
                )

            if not inp.ad_copy_states_marketplace_callout:
                findings.append(
                    f"CH24_CPAS_MISSING_MARKETPLACE_CALLOUT: Ad copy lacks explicit '{inp.marketplace_name}' callout, risking landing-page bounce."
                )
                recs.append(
                    f"Include explicit callout in ad copy (e.g. 'Order now on {inp.marketplace_name}')."
                )

            if inp.in_stock_sku_count <= 0:
                findings.append(
                    "CH24_CPAS_ZERO_IN_STOCK_SKUS: Commerce Manager CPAS shared catalog shows 0 in-stock SKUs."
                )
                recs.append("Coordinate with marketplace account manager to sync in-stock brand SKUs.")

            if not inp.purchase_roas_recorded:
                findings.append(
                    "CH24_CPAS_PURCHASE_ROAS_NOT_RECORDED: Partner attribution access not recording Purchases / Purchase ROAS."
                )
                recs.append("Verify marketplace AddToCart and Purchase partner attribution signals in Ads Manager.")

        blocked = any(f.split(":", 1)[0] in _CPAS_BLOCK_CODES for f in findings)
        return CollaborativeAdsCpasReport(
            passed=len(findings) == 0,
            scaling_blocked=blocked,
            in_stock_sku_count=inp.in_stock_sku_count,
            findings=tuple(findings),
            recommendations=tuple(recs),
        )

    def audit_specialized_catalog(
        self, inp: SpecializedCatalogInput
    ) -> SpecializedCatalogReport:
        findings: List[str] = []
        recs: List[str] = []

        spec = _VERTICAL_CATALOG_SPECS[inp.vertical_type]
        expected_content_type = str(spec["expected_content_type"])
        required_cols: FrozenSet[str] = spec["required_columns"]  # type: ignore[assignment]

        schema_upper = inp.catalog_schema_type.strip().upper()
        if schema_upper not in {inp.vertical_type, "VERTICAL_NATIVE"}:
            findings.append(
                f"CH24_VERTICAL_CATALOG_GENERIC_PRODUCT_SCHEMA: Vertical {inp.vertical_type} requires native schema ({inp.vertical_type} / VERTICAL_NATIVE), got {inp.catalog_schema_type!r}."
            )
            recs.append(
                f"Recreate catalog in Commerce Manager using {inp.vertical_type} vertical schema."
            )

        present_cols = {c.strip() for c in inp.feed_columns if c.strip()}
        missing = tuple(sorted(required_cols - present_cols))
        if missing:
            findings.append(
                f"CH24_VERTICAL_CATALOG_MISSING_REQUIRED_COLUMNS: {inp.vertical_type} feed missing required columns: {', '.join(missing)}."
            )
            recs.append(f"Add all required {inp.vertical_type} feed columns before uploading CSV/XML.")

        actual_ct = inp.pixel_content_type.strip().lower()
        if actual_ct != expected_content_type:
            findings.append(
                f"CH24_VERTICAL_CATALOG_PIXEL_CONTENT_TYPE_MISMATCH: Pixel/CAPI content_type={actual_ct!r} must equal {expected_content_type!r}."
            )
            recs.append(
                f"Emit content_type='{expected_content_type}' with matching content_ids on ViewContent."
            )

        if inp.vertical_type == "TRAVEL" and not inp.has_checkin_checkout_dates:
            findings.append(
                "CH24_VERTICAL_TRAVEL_MISSING_CHECKIN_CHECKOUT_DATES: Travel ViewContent missing checkin_date / checkout_date parameters."
            )
            recs.append("Pass checkin_date and checkout_date on Travel ViewContent Pixel/CAPI events.")

        if inp.vertical_type == "REAL_ESTATE" and inp.special_ad_category.strip().upper() != "HOUSING":
            findings.append(
                f"CH24_VERTICAL_REAL_ESTATE_MISSING_HOUSING_CATEGORY: Real Estate campaign special_ad_category={inp.special_ad_category!r} must be 'HOUSING'."
            )
            recs.append("Select Special Ad Category: HOUSING on all Real Estate catalog campaigns.")

        if inp.commerce_manager_red_errors > 0:
            findings.append(
                f"CH24_VERTICAL_CATALOG_DIAGNOSTICS_ERRORS: Commerce Manager Diagnostics reports {inp.commerce_manager_red_errors} red feed error(s)."
            )
            recs.append("Resolve all red Required Field errors in Commerce Manager > Diagnostics.")

        blocked = any(f.split(":", 1)[0] in _VERTICAL_CATALOG_BLOCK_CODES for f in findings)
        return SpecializedCatalogReport(
            passed=len(findings) == 0,
            scaling_blocked=blocked,
            vertical_type=inp.vertical_type,
            expected_content_type=expected_content_type,
            missing_columns=missing,
            findings=tuple(findings),
            recommendations=tuple(recs),
        )

    def audit_b2b_abm_bridging(self, inp: B2bAbmBridgingInput) -> B2bAbmBridgingReport:
        findings: List[str] = []
        recs: List[str] = []

        acv = _q2(inp.annual_contract_value_usd)
        match_rate = _q2(inp.seed_match_rate_pct)
        hook_sec = _q2(inp.executive_callout_seconds)

        if inp.annual_contract_value_usd >= _B2B_HIGH_ACV_USD:
            if inp.broad_targeting_without_abm_or_bridge:
                findings.append(
                    f"CH24_B2B_ABM_BROAD_NO_FILTERING: High-ACV (${acv}) B2B running broad targeting without ABM seed or UTM bridge."
                )
                recs.append(
                    "Deploy Apollo/Clay enriched ABM Custom Audience and LinkedIn/Search UTM bridge retargeting."
                )

            if not inp.personal_email_phone_enriched or inp.seed_match_rate_pct < _B2B_MIN_ENRICHED_MATCH_RATE_PCT:
                display_match = (
                    _q2_floor(inp.seed_match_rate_pct)
                    if inp.seed_match_rate_pct < _B2B_MIN_ENRICHED_MATCH_RATE_PCT
                    else match_rate
                )
                findings.append(
                    f"CH24_B2B_ABM_CORPORATE_EMAIL_ONLY_LOW_MATCH: Enriched={inp.personal_email_phone_enriched}, match_rate={display_match}% (< 65.00% target)."
                )
                recs.append(
                    "Enrich corporate ABM lists with personal emails and phone numbers to reach 65%-80%+ Meta match rate."
                )

            if not inp.utm_bridge_audience_active:
                findings.append(
                    "CH24_B2B_ABM_MISSING_UTM_BRIDGE_AUDIENCE: Missing Website Custom Audience for utm_source=linkedin / enterprise_search."
                )
                recs.append(
                    "Create Website Custom Audience capturing utm_source=linkedin and high-intent search visitors."
                )

            offer_upper = inp.offer_type.strip().upper()
            if inp.executive_callout_seconds > _B2B_MAX_HOOK_CALLOUT_SECONDS or offer_upper not in _B2B_ALLOWED_OFFERS:
                findings.append(
                    f"CH24_B2B_ABM_MISSING_EXECUTIVE_HOOK_2S: Hook={hook_sec}s (>2.00s) or offer={offer_upper!r} not in ROI_CALCULATOR/CASE_STUDY/EXECUTIVE_DEMO."
                )
                recs.append(
                    "Call out decision-makers within first 2 seconds and offer ROI Calculator, Case Study, or Executive Demo."
                )

        blocked = any(f.split(":", 1)[0] in _B2B_ABM_BLOCK_CODES for f in findings)
        return B2bAbmBridgingReport(
            passed=len(findings) == 0,
            scaling_blocked=blocked,
            annual_contract_value_usd=acv,
            seed_match_rate_pct=match_rate,
            findings=tuple(findings),
            recommendations=tuple(recs),
        )

    def audit_paid_retention_funnel(
        self, inp: PaidRetentionFunnelInput
    ) -> PaidRetentionFunnelReport:
        findings: List[str] = []
        recs: List[str] = []

        budget_pct = _q2(inp.retention_budget_share_pct)
        freq = _q2(inp.frequency_cap_7d)

        # Exclusion Window Sandwiching validation:
        # Cohort 1: exclude < include (e.g. 14 < 45)
        # Cohort 2: exclude < include (e.g. 60 < 150)
        # Non-overlapping: Cohort 1 include_days <= Cohort 2 exclude_days (e.g. 45 <= 60)
        c1_invalid = inp.cohort1_exclude_days <= 0 or inp.cohort1_exclude_days >= inp.cohort1_include_days
        c2_invalid = inp.cohort2_exclude_days <= 0 or inp.cohort2_exclude_days >= inp.cohort2_include_days
        overlap = inp.cohort1_include_days > inp.cohort2_exclude_days
        if c1_invalid or c2_invalid or overlap:
            findings.append(
                f"CH24_RETENTION_COHORT_OVERLAP_EXCLUSION_MISSING: Invalid or overlapping exclusion sandwiching (C1: {inp.cohort1_exclude_days}-{inp.cohort1_include_days}d, C2: {inp.cohort2_exclude_days}-{inp.cohort2_include_days}d)."
            )
            recs.append(
                "Enforce non-overlapping Exclusion Window Sandwiching: Cohort 1 (14-45d) and Cohort 2 (60-150d)."
            )

        if inp.cohort1_uses_hard_sales_pitch:
            findings.append(
                "CH24_RETENTION_COHORT1_HARD_SALES_PITCH: Cohort 1 (Day 14-45 Onboarding) must not run hard sales pitches."
            )
            recs.append(
                "Replace Cohort 1 sales pitch with a 1-minute product usage tutorial or customer success story."
            )

        if inp.frequency_cap_7d <= _ZERO or inp.frequency_cap_7d > _RETENTION_MAX_FREQ_7D:
            findings.append(
                f"CH24_RETENTION_FREQUENCY_CAP_EXCEEDED: 7-day retention frequency {freq} must be in (0, 3.00]."
            )
            recs.append("Cap 7-day retention frequency at 2-3 impressions to prevent buyer fatigue.")

        if (
            inp.retention_budget_share_pct < _RETENTION_MIN_BUDGET_PCT
            or inp.retention_budget_share_pct > _RETENTION_MAX_BUDGET_PCT
        ):
            findings.append(
                f"CH24_RETENTION_BUDGET_SHARE_OUT_OF_BAND: Retention budget share {budget_pct}% outside 5.00%-8.00% target band."
            )
            recs.append("Allocate 5%-8% of total ad budget to Paid Retention & Win-Back funnels.")

        blocked = any(f.split(":", 1)[0] in _RETENTION_BLOCK_CODES for f in findings)
        return PaidRetentionFunnelReport(
            passed=len(findings) == 0,
            scaling_blocked=blocked,
            retention_budget_share_pct=budget_pct,
            frequency_cap_7d=freq,
            findings=tuple(findings),
            recommendations=tuple(recs),
        )

    def audit_mmm_clean_room(self, inp: MmmCleanRoomInput) -> MmmCleanRoomReport:
        findings: List[str] = []
        recs: List[str] = []

        nrmse = _q4(inp.robyn_nrmse)
        decomp_rssd = _q4(inp.robyn_decomp_rssd)
        missing_cols: Tuple[str, ...] = ()

        if inp.mmm_enabled:
            present_cols_lower = {c.strip().lower() for c in inp.mmm_columns if c.strip()}
            missing_cols = tuple(sorted(_MMM_REQUIRED_COLUMNS_LOWER - present_cols_lower))

            if inp.historical_weeks < _MMM_MIN_HISTORICAL_WEEKS:
                findings.append(
                    f"CH24_MMM_INSUFFICIENT_HISTORICAL_WEEKS: {inp.historical_weeks} weeks < 104 weeks (2 years) required for Robyn MMM."
                )
                recs.append("Collect at least 104 weekly rows of spend, revenue, and promo data.")

            if missing_cols:
                findings.append(
                    f"CH24_MMM_MISSING_REQUIRED_COLUMNS: MMM table missing required columns: {', '.join(missing_cols)}."
                )
                recs.append(
                    "Include DATE, net_revenue, meta_spend, meta_impressions, google_spend, tiktok_spend, organic_promo_flag."
                )

            if inp.robyn_nrmse >= _MMM_MAX_NRMSE:
                findings.append(
                    f"CH24_MMM_ROBYN_NRMSE_HIGH: Robyn NRMSE={nrmse} >= 0.10 threshold."
                )
                recs.append("Recalibrate Meta Robyn adstock/saturation hyperparameters until NRMSE < 0.10.")

            if inp.robyn_decomp_rssd >= _MMM_MAX_DECOMP_RSSD:
                findings.append(
                    f"CH24_MMM_ROBYN_DECOMP_RSSD_HIGH: Robyn DECOMP.RSSD={decomp_rssd} >= 0.10 threshold."
                )
                recs.append("Refine channel spend priors and promo flags until DECOMP.RSSD < 0.10.")

            if not inp.budget_allocator_cross_validated_30d_mer:
                findings.append(
                    "CH24_MMM_BUDGET_ALLOCATOR_NOT_CROSS_VALIDATED: Robyn Budget Allocator output not cross-validated against 30-day actual MER."
                )
                recs.append("Cross-validate Robyn projected allocation against next 30-day live MER.")

        if inp.raw_pii_shared_directly_with_meta:
            findings.append(
                "CH24_CLEAN_ROOM_RAW_PII_EXPOSED: Raw PII must never be shared directly with Meta; route via Data Clean Room."
            )
            recs.append(
                "Stop direct raw PII sharing and enroll in Meta Advanced Analytics (Data Clean Room)."
            )
        if inp.is_privacy_regulated_enterprise and not inp.data_clean_room_enrolled:
            findings.append(
                "CH24_CLEAN_ROOM_NOT_ENROLLED: Privacy-regulated enterprise is not enrolled in Meta Advanced Analytics (Data Clean Room)."
            )
            recs.append(
                "Enroll in Meta Advanced Analytics (Data Clean Room) to match encrypted ERP/POS data without exposing raw PII."
            )

        blocked = any(f.split(":", 1)[0] in _MMM_CLEAN_ROOM_BLOCK_CODES for f in findings)
        return MmmCleanRoomReport(
            passed=len(findings) == 0,
            scaling_blocked=blocked,
            historical_weeks=inp.historical_weeks,
            robyn_nrmse=nrmse,
            robyn_decomp_rssd=decomp_rssd,
            missing_mmm_columns=missing_cols,
            findings=tuple(findings),
            recommendations=tuple(recs),
        )

    def audit(
        self, inp: Chapter24SpecializedVerticalsInput
    ) -> Chapter24SpecializedVerticalsReport:
        return self.run_audit(inp)

    def run_audit(
        self, inp: Chapter24SpecializedVerticalsInput
    ) -> Chapter24SpecializedVerticalsReport:
        local_pos_rep: Optional[LocalPosCapiReport] = None
        cpas_rep: Optional[CollaborativeAdsCpasReport] = None
        catalog_rep: Optional[SpecializedCatalogReport] = None
        b2b_rep: Optional[B2bAbmBridgingReport] = None
        retention_rep: Optional[PaidRetentionFunnelReport] = None
        mmm_rep: Optional[MmmCleanRoomReport] = None

        priority_fixes: List[str] = []
        warnings: List[str] = []
        scaling_blocked = False
        sub_audits_run = 0

        if inp.local_pos_capi is not None:
            sub_audits_run += 1
            local_pos_rep = self.audit_local_pos_capi(inp.local_pos_capi)
            priority_fixes.extend(local_pos_rep.findings)
            scaling_blocked = scaling_blocked or local_pos_rep.scaling_blocked

        if inp.collaborative_ads_cpas is not None:
            sub_audits_run += 1
            cpas_rep = self.audit_collaborative_ads_cpas(inp.collaborative_ads_cpas)
            priority_fixes.extend(cpas_rep.findings)
            scaling_blocked = scaling_blocked or cpas_rep.scaling_blocked

        if inp.specialized_catalog is not None:
            sub_audits_run += 1
            catalog_rep = self.audit_specialized_catalog(inp.specialized_catalog)
            priority_fixes.extend(catalog_rep.findings)
            scaling_blocked = scaling_blocked or catalog_rep.scaling_blocked

        if inp.b2b_abm_bridging is not None:
            sub_audits_run += 1
            b2b_rep = self.audit_b2b_abm_bridging(inp.b2b_abm_bridging)
            priority_fixes.extend(b2b_rep.findings)
            scaling_blocked = scaling_blocked or b2b_rep.scaling_blocked

        if inp.paid_retention_funnel is not None:
            sub_audits_run += 1
            retention_rep = self.audit_paid_retention_funnel(inp.paid_retention_funnel)
            priority_fixes.extend(retention_rep.findings)
            scaling_blocked = scaling_blocked or retention_rep.scaling_blocked

        if inp.mmm_clean_room is not None:
            sub_audits_run += 1
            mmm_rep = self.audit_mmm_clean_room(inp.mmm_clean_room)
            priority_fixes.extend(mmm_rep.findings)
            scaling_blocked = scaling_blocked or mmm_rep.scaling_blocked

        if sub_audits_run == 0:
            warnings.append(
                "Chapter 24 audit invoked with no specialized vertical or enterprise scaling telemetry sections populated."
            )

        return Chapter24SpecializedVerticalsReport(
            ad_account_id=inp.ad_account_id,
            overall_passed=len(priority_fixes) == 0,
            scaling_blocked=scaling_blocked,
            local_pos_capi=local_pos_rep,
            collaborative_ads_cpas=cpas_rep,
            specialized_catalog=catalog_rep,
            b2b_abm_bridging=b2b_rep,
            paid_retention_funnel=retention_rep,
            mmm_clean_room=mmm_rep,
            priority_fix_plan=tuple(priority_fixes),
            warnings=tuple(warnings),
        )
