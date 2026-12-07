"""Chapter 19: Deep Unit Economics, COD Fraud Defense & Scientific Incrementality.

Implements Master Meta Ads Engineering Handbook Chapter 19 (Sections 19.1 - 19.5):
- 19.1 Contribution Margin (CM1, CM2, CM3) & True Break-even (Net AOV, COGS + packing,
       delivery & gateway/COD fee, return & damage reserve, Break-Even CPA/ROAS,
       POAS = CM2 / Ad Spend, Target CPA/ROAS for desired CM3 profit)
- 19.2 LTV:CAC & Cashflow Payback Window (nCAC, LTV:CAC >= 3:1, Day-0/30/60/90
       Payback Window, 3 mandatory zero-cost retention flows: Post-Purchase
       Education Day 1-3, Cross-Sell Day 14-21, Replenishment Day 25-45,
       Returning Customer Revenue >= 25%-40%+, <10% critical)
- 19.3 COD Return & Fake Order Defense (Pixel Poisoning prevention: Thank You page
       fires OrderSubmitted instead of Purchase, _fbp/_fbc persisted in DB,
       4-digit OTP gate, Duplicate IP/Phone block, Courier Fraud Check <50% ->
       Advance Payment only, Server CAPI Purchase on Confirmed webhook only,
       Delivery Success Rate >= 85%-92%+)
- 19.4 Conversion Lift & Geo-Holdout Testing (Conversion Lift RCT >= 10% holdout
       14-28d or Geo-Holdout 21d with 0 holdout impressions, 100-200+ conversions,
       monthly spend >= $15,000 requirement, Attribution Multiplier = iROAS / Platform ROAS)
- 19.5 Cross-Channel Attribution De-duplication (HDYHAU Post-Purchase Survey with
       randomized options & 30%-50%+ response rate, Google Branded Search isolation,
       Triangulation across Platform Sales / GA4 Last-Click / HDYHAU / MER & aMER)

Strict engineering invariants:
- Pure Decimal arithmetic (allow_inf_nan=False, ROUND_HALF_UP), zero binary float.
- Pydantic v2 DTOs with ConfigDict(extra="ignore", frozen=True).
- O(1) lookup sets/dicts; zero quadratic scans; zero silent exception masking.
"""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Annotated, Dict, List, Literal, Optional, Tuple

from pydantic import BaseModel, ConfigDict, Field


_ZERO = Decimal("0")
_Q2 = Decimal("0.01")
_HUNDRED = Decimal("100")

# 19.2 LTV:CAC & Retention thresholds
_MIN_LTV_CAC_RATIO = Decimal("3.00")
_MIN_LOW_CASH_DAY0_CM3_PCT = Decimal("15.00")
_MAX_PAYBACK_DAYS = 90
_CRITICAL_LOW_RETURNING_REV_PCT = Decimal("10.00")
_TARGET_MIN_RETURNING_REV_PCT = Decimal("25.00")

# 19.3 COD Fraud Defense thresholds
_MAX_COD_RETURN_RATE_PCT = Decimal("15.00")
_MIN_DELIVERY_SUCCESS_RATE_PCT = Decimal("85.00")
_MAX_CONFIRM_WEBHOOK_LATENCY_SEC = 60

# 19.4 Incrementality & Lift thresholds
_MIN_MONTHLY_SPEND_FOR_LIFT_USD = Decimal("15000.00")
_MIN_RCT_HOLDOUT_PCT = Decimal("10.00")
_MIN_TEST_DURATION_DAYS = 14
_MIN_GEO_HOLDOUT_DAYS = 21
_MIN_TEST_CONVERSIONS = 100
_MIN_ATTRIBUTION_MULTIPLIER = Decimal("0.50")

# 19.5 Cross-Channel De-duplication thresholds
_MAX_OVER_ATTRIBUTION_RATIO = Decimal("1.15")
_MIN_HDYHAU_RESPONSE_RATE_PCT = Decimal("30.00")

# Blocking code sets (O(1) membership)
_UNIT_ECON_BLOCK_CODES = frozenset(
    {
        "CH19_NET_AOV_NON_POSITIVE",
        "CH19_NEGATIVE_OR_ZERO_CM2",
        "CH19_CM3_NEGATIVE_BLEED",
    }
)
_LTV_PAYBACK_BLOCK_CODES = frozenset(
    {
        "CH19_LTV_CAC_UNHEALTHY",
        "CH19_LOW_CASH_DAY0_PROFIT_BELOW_15PCT",
        "CH19_PAYBACK_WINDOW_EXCEEDS_90D",
        "CH19_RETENTION_REVENUE_CRITICAL_LOW",
    }
)
_COD_FRAUD_BLOCK_CODES = frozenset(
    {
        "CH19_PIXEL_POISONING_THANK_YOU_PURCHASE",
        "CH19_SERVER_CAPI_CONFIRM_GATE_MISSING",
        "CH19_FBP_FBC_NOT_PERSISTED",
        "CH19_COD_RETURN_RATE_HIGH",
        "CH19_DELIVERY_SUCCESS_RATE_LOW",
        "CH19_OTP_GATE_MISSING",
        "CH19_COURIER_FRAUD_CHECK_MISSING",
    }
)
_INCREMENTALITY_BLOCK_CODES = frozenset(
    {
        "CH19_INCREMENTALITY_TEST_MISSING",
        "CH19_GEO_HOLDOUT_IMPRESSION_LEAK",
        "CH19_LOW_INCREMENTALITY_MULTIPLIER",
    }
)
_CROSS_CHANNEL_BLOCK_CODES = frozenset(
    {
        "CH19_CROSS_CHANNEL_OVER_ATTRIBUTION",
        "CH19_BRANDED_SEARCH_NOT_ISOLATED",
    }
)


def _q2(val: Decimal) -> Decimal:
    return val.quantize(_Q2, rounding=ROUND_HALF_UP)


# ---------------------------------------------------------------------------
# Input DTOs
# ---------------------------------------------------------------------------


class ContributionMarginInput(BaseModel):
    """19.1 Contribution Margin (CM1, CM2, CM3) & Break-even Telemetry."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    gross_aov: Decimal = Field(default=Decimal("2200.00"), gt=0, allow_inf_nan=False)
    avg_discount: Decimal = Field(default=Decimal("200.00"), ge=0, allow_inf_nan=False)
    cogs_plus_packing: Decimal = Field(default=Decimal("700.00"), ge=0, allow_inf_nan=False)
    delivery_and_gateway_fee: Decimal = Field(
        default=Decimal("160.00"), ge=0, allow_inf_nan=False
    )
    return_and_damage_reserve: Decimal = Field(
        default=Decimal("140.00"), ge=0, allow_inf_nan=False
    )
    actual_cpa: Decimal = Field(default=Decimal("600.00"), ge=0, allow_inf_nan=False)
    target_cm3_profit_per_order: Decimal = Field(
        default=Decimal("400.00"), ge=0, allow_inf_nan=False
    )
    sgtm_profit_value_enabled: bool = True
    monthly_reconciliation_verified: bool = True


class LtvCacPaybackInput(BaseModel):
    """19.2 LTV:CAC & Cashflow Payback Window Telemetry."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    ncac: Decimal = Field(default=Decimal("600.00"), gt=0, allow_inf_nan=False)
    ltv: Decimal = Field(default=Decimal("2100.00"), ge=0, allow_inf_nan=False)
    day0_cm3_pct: Decimal = Field(default=Decimal("20.00"), allow_inf_nan=False)
    payback_window_days: int = Field(default=30, ge=0)
    cash_reserve_sufficient_for_60_90d: bool = True
    is_repeatable_product: bool = True
    returning_customer_revenue_pct: Decimal = Field(
        default=Decimal("30.00"), ge=0, le=100, allow_inf_nan=False
    )
    post_purchase_education_flow_active: bool = True
    cross_sell_flow_active: bool = True
    replenishment_reminder_flow_active: bool = True


class CodFraudDefenseInput(BaseModel):
    """19.3 COD Return & Fake Order Defense Telemetry."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    cod_share_pct: Decimal = Field(default=Decimal("80.00"), ge=0, le=100, allow_inf_nan=False)
    cod_return_rate_pct: Decimal = Field(
        default=Decimal("10.00"), ge=0, le=100, allow_inf_nan=False
    )
    delivery_success_rate_pct: Decimal = Field(
        default=Decimal("90.00"), ge=0, le=100, allow_inf_nan=False
    )
    otp_gate_enabled: bool = True
    duplicate_ip_phone_block_enabled: bool = True
    courier_fraud_check_api_enabled: bool = True
    advance_payment_enforced_under_50_score: bool = True
    thank_you_page_fires_purchase: bool = False
    thank_you_page_fires_order_submitted: bool = True
    server_capi_purchase_on_confirm_only: bool = True
    fbp_fbc_persisted_in_db: bool = True
    confirm_webhook_latency_seconds: int = Field(default=5, ge=0)


class IncrementalityLiftInput(BaseModel):
    """19.4 Conversion Lift & Geo-Holdout Experiment Telemetry."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    monthly_ad_spend_usd: Decimal = Field(
        default=Decimal("20000.00"), ge=0, allow_inf_nan=False
    )
    experiment_method: Literal["conversion_lift_rct", "geo_holdout", "none"] = (
        "conversion_lift_rct"
    )
    holdout_pct: Decimal = Field(default=Decimal("10.00"), ge=0, le=100, allow_inf_nan=False)
    test_duration_days: int = Field(default=21, ge=0)
    test_conversions_count: int = Field(default=150, ge=0)
    holdout_impressions_zero_verified: bool = True
    platform_reported_roas: Decimal = Field(default=Decimal("3.20"), gt=0, allow_inf_nan=False)
    incremental_roas: Decimal = Field(default=Decimal("2.40"), ge=0, allow_inf_nan=False)
    lift_pct: Decimal = Field(default=Decimal("18.50"), allow_inf_nan=False)


class CrossChannelAttributionInput(BaseModel):
    """19.5 Cross-Channel Attribution De-duplication Telemetry."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    paid_channels_count: int = Field(default=3, ge=1)
    platform_claimed_orders_sum: int = Field(default=105, ge=0)
    backend_actual_orders: int = Field(default=100, gt=0)
    hdyhau_survey_enabled: bool = True
    hdyhau_options_randomized: bool = True
    hdyhau_response_rate_pct: Decimal = Field(
        default=Decimal("42.00"), ge=0, le=100, allow_inf_nan=False
    )
    google_branded_search_isolated: bool = True
    triangulation_sheet_active: bool = True
    channel_shares_pct: Dict[
        str, Annotated[Decimal, Field(ge=0, le=100, allow_inf_nan=False)]
    ] = Field(default_factory=dict)
    weekly_mer: Optional[Decimal] = Field(default=Decimal("3.50"), ge=0, allow_inf_nan=False)
    weekly_amer: Optional[Decimal] = Field(default=Decimal("2.80"), ge=0, allow_inf_nan=False)


class Chapter19UnitEconomicsCodIncrementalityInput(BaseModel):
    """Unified Chapter 19 Deep Unit Economics, COD Defense & Incrementality Input."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_account_id: str = Field(..., min_length=1)
    contribution_margin: Optional[ContributionMarginInput] = None
    ltv_cac_payback: Optional[LtvCacPaybackInput] = None
    cod_fraud_defense: Optional[CodFraudDefenseInput] = None
    incrementality_lift: Optional[IncrementalityLiftInput] = None
    cross_channel_attribution: Optional[CrossChannelAttributionInput] = None


# ---------------------------------------------------------------------------
# Output DTOs
# ---------------------------------------------------------------------------


class ContributionMarginReport(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    net_aov: Decimal
    cm1: Decimal
    cm2: Decimal
    cm3: Decimal
    cm1_margin_pct: Decimal
    cm2_margin_pct: Decimal
    cm3_margin_pct: Decimal
    break_even_cpa: Decimal
    break_even_roas: Optional[Decimal]
    poas: Optional[Decimal]
    target_cpa: Decimal
    target_roas: Optional[Decimal]
    findings: Tuple[str, ...]
    passed: bool


class LtvCacPaybackReport(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    ltv_cac_ratio: Decimal
    payback_window_days: int
    active_retention_flows_count: int
    returning_customer_revenue_pct: Decimal
    findings: Tuple[str, ...]
    passed: bool


class CodFraudDefenseReport(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    two_stage_capi_compliant: bool
    fraud_gate_compliant: bool
    cod_return_rate_pct: Decimal
    delivery_success_rate_pct: Decimal
    findings: Tuple[str, ...]
    passed: bool


class IncrementalityLiftReport(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    experiment_method: str
    attribution_multiplier: Optional[Decimal]
    lift_pct: Decimal
    statistically_powered: bool
    findings: Tuple[str, ...]
    passed: bool


class CrossChannelAttributionReport(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    over_attribution_ratio: Decimal
    over_attribution_pct: Decimal
    hdyhau_response_rate_pct: Decimal
    triangulation_compliant: bool
    findings: Tuple[str, ...]
    passed: bool


class Chapter19UnitEconomicsCodIncrementalityReport(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_account_id: str
    contribution_margin_report: Optional[ContributionMarginReport] = None
    ltv_cac_payback_report: Optional[LtvCacPaybackReport] = None
    cod_fraud_defense_report: Optional[CodFraudDefenseReport] = None
    incrementality_lift_report: Optional[IncrementalityLiftReport] = None
    cross_channel_attribution_report: Optional[CrossChannelAttributionReport] = None
    scaling_blocked: bool
    priority_fix_plan: Tuple[str, ...]
    warnings: Tuple[str, ...] = ()
    overall_passed: bool


# ---------------------------------------------------------------------------
# Auditor
# ---------------------------------------------------------------------------


class Chapter19UnitEconomicsCodIncrementalityAuditor:
    """Audits Unit Economics (CM1/CM2/CM3), LTV:CAC, COD Fraud Defense, Incrementality & Cross-Channel De-dup."""

    @staticmethod
    def audit_contribution_margin(
        inp: ContributionMarginInput,
    ) -> ContributionMarginReport:
        """19.1: Compute CM1, CM2, CM3, Break-Even CPA/ROAS, POAS & Target CPA/ROAS."""
        findings: List[str] = []

        net_aov = _q2(inp.gross_aov - inp.avg_discount)
        cm1 = _q2(net_aov - inp.cogs_plus_packing)
        cm2 = _q2(cm1 - inp.delivery_and_gateway_fee - inp.return_and_damage_reserve)
        cm3 = _q2(cm2 - inp.actual_cpa)

        if net_aov > _ZERO:
            cm1_margin_pct = _q2((cm1 / net_aov) * _HUNDRED)
            cm2_margin_pct = _q2((cm2 / net_aov) * _HUNDRED)
            cm3_margin_pct = _q2((cm3 / net_aov) * _HUNDRED)
        else:
            cm1_margin_pct = _q2(_ZERO)
            cm2_margin_pct = _q2(_ZERO)
            cm3_margin_pct = _q2(_ZERO)
            findings.append(
                f"CH19_NET_AOV_NON_POSITIVE: Net AOV ({net_aov}) <= 0 after discount "
                f"({_q2(inp.avg_discount)})."
            )

        break_even_cpa = cm2
        break_even_roas: Optional[Decimal] = (
            _q2(net_aov / cm2) if (net_aov > _ZERO and cm2 > _ZERO) else None
        )
        poas: Optional[Decimal] = (
            _q2(cm2 / inp.actual_cpa) if inp.actual_cpa > _ZERO else None
        )
        target_cpa = _q2(cm2 - inp.target_cm3_profit_per_order)
        target_roas: Optional[Decimal] = (
            _q2(net_aov / target_cpa) if (net_aov > _ZERO and target_cpa > _ZERO) else None
        )

        if cm2 <= _ZERO:
            findings.append(
                f"CH19_NEGATIVE_OR_ZERO_CM2: CM2 ({cm2}) <= 0; unit economics cannot "
                "support paid acquisition."
            )
        elif cm3 < _ZERO:
            findings.append(
                f"CH19_CM3_NEGATIVE_BLEED: Actual CPA ({_q2(inp.actual_cpa)}) exceeds "
                f"Break-Even CPA/CM2 ({cm2}); losing {abs(cm3)} per order."
            )
        elif (
            inp.target_cm3_profit_per_order > _ZERO
            and cm3 < inp.target_cm3_profit_per_order
        ):
            if target_cpa <= _ZERO:
                findings.append(
                    f"CH19_TARGET_CM3_EXCEEDS_CM2: Target CM3 profit "
                    f"({_q2(inp.target_cm3_profit_per_order)}) >= CM2 ({cm2}); "
                    "impossible without raising Net AOV or cutting COGS/fulfillment."
                )
            else:
                findings.append(
                    f"CH19_BELOW_TARGET_CM3_PROFIT: CM3 ({cm3}) < target "
                    f"({_q2(inp.target_cm3_profit_per_order)}); reduce CPA to <= {target_cpa}."
                )

        if not inp.sgtm_profit_value_enabled:
            findings.append(
                "CH19_SGTM_PROFIT_VALUE_DISABLED: Configure sGTM to dispatch CM2 "
                "profit value for variable-margin products."
            )

        if not inp.monthly_reconciliation_verified:
            findings.append(
                "CH19_MONTHLY_RECONCILIATION_UNVERIFIED: Reconcile return % and "
                "discounts against courier and bank statements at month-end."
            )

        return ContributionMarginReport(
            net_aov=net_aov,
            cm1=cm1,
            cm2=cm2,
            cm3=cm3,
            cm1_margin_pct=cm1_margin_pct,
            cm2_margin_pct=cm2_margin_pct,
            cm3_margin_pct=cm3_margin_pct,
            break_even_cpa=break_even_cpa,
            break_even_roas=break_even_roas,
            poas=poas,
            target_cpa=target_cpa,
            target_roas=target_roas,
            findings=tuple(findings),
            passed=len(findings) == 0,
        )

    @staticmethod
    def audit_ltv_cac_payback(inp: LtvCacPaybackInput) -> LtvCacPaybackReport:
        """19.2: Audit LTV:CAC ratio (>= 3:1), Cashflow Payback Window & 3 retention flows."""
        findings: List[str] = []

        ltv_cac_ratio = _q2(inp.ltv / inp.ncac)
        active_flows = sum(
            1
            for flag in (
                inp.post_purchase_education_flow_active,
                inp.cross_sell_flow_active,
                inp.replenishment_reminder_flow_active,
            )
            if flag
        )

        if ltv_cac_ratio < _MIN_LTV_CAC_RATIO:
            findings.append(
                f"CH19_LTV_CAC_UNHEALTHY: LTV:CAC ratio {ltv_cac_ratio}:1 < "
                f"{_MIN_LTV_CAC_RATIO}:1 healthy threshold."
            )

        if (
            not inp.cash_reserve_sufficient_for_60_90d
            and inp.day0_cm3_pct < _MIN_LOW_CASH_DAY0_CM3_PCT
        ):
            findings.append(
                f"CH19_LOW_CASH_DAY0_PROFIT_BELOW_15PCT: Insufficient cash reserve for "
                f"60-90d payback requires Day-0 CM3 >= 15.00% (current {_q2(inp.day0_cm3_pct)}%)."
            )

        if inp.payback_window_days > _MAX_PAYBACK_DAYS:
            findings.append(
                f"CH19_PAYBACK_WINDOW_EXCEEDS_90D: Payback window {inp.payback_window_days}d "
                f"exceeds 90-day cashflow ceiling."
            )

        if inp.is_repeatable_product:
            if inp.returning_customer_revenue_pct < _CRITICAL_LOW_RETURNING_REV_PCT:
                findings.append(
                    f"CH19_RETENTION_REVENUE_CRITICAL_LOW: Returning customer revenue "
                    f"{_q2(inp.returning_customer_revenue_pct)}% < 10.00%; fix retention before scaling."
                )
            elif inp.returning_customer_revenue_pct < _TARGET_MIN_RETURNING_REV_PCT:
                findings.append(
                    f"CH19_RETENTION_REVENUE_BELOW_TARGET: Returning customer revenue "
                    f"{_q2(inp.returning_customer_revenue_pct)}% < 25.00%-40.00%+ target."
                )

            if active_flows < 3:
                findings.append(
                    f"CH19_MANDATORY_RETENTION_FLOWS_INCOMPLETE: Only {active_flows}/3 "
                    "mandatory zero-cost flows active (Post-Purchase, Cross-Sell, Replenishment)."
                )

        return LtvCacPaybackReport(
            ltv_cac_ratio=ltv_cac_ratio,
            payback_window_days=inp.payback_window_days,
            active_retention_flows_count=active_flows,
            returning_customer_revenue_pct=_q2(inp.returning_customer_revenue_pct),
            findings=tuple(findings),
            passed=len(findings) == 0,
        )

    @staticmethod
    def audit_cod_fraud_defense(inp: CodFraudDefenseInput) -> CodFraudDefenseReport:
        """19.3: Enforce Two-Stage CAPI Purchase on Confirm, OTP/Courier Fraud Gate & Delivery Rate."""
        findings: List[str] = []

        if inp.cod_share_pct > _ZERO:
            if inp.thank_you_page_fires_purchase:
                findings.append(
                    "CH19_PIXEL_POISONING_THANK_YOU_PURCHASE: Stop firing Purchase on Thank You "
                    "page; fire OrderSubmitted instead to prevent fake COD pixel poisoning."
                )
            if not inp.thank_you_page_fires_order_submitted:
                findings.append(
                    "CH19_ORDER_SUBMITTED_EVENT_MISSING: Fire custom OrderSubmitted (or "
                    "InitiateCheckout) on Thank You page."
                )
            if not inp.server_capi_purchase_on_confirm_only:
                findings.append(
                    "CH19_SERVER_CAPI_CONFIRM_GATE_MISSING: Dispatch Server CAPI Purchase only "
                    "after OTP/Call-Center order confirmation webhook."
                )
            if not inp.fbp_fbc_persisted_in_db:
                findings.append(
                    "CH19_FBP_FBC_NOT_PERSISTED: Persist _fbp, _fbc, email, and phone in DB "
                    "at checkout for deferred server-side CAPI Purchase."
                )
            if inp.confirm_webhook_latency_seconds > _MAX_CONFIRM_WEBHOOK_LATENCY_SEC:
                findings.append(
                    f"CH19_CONFIRM_WEBHOOK_LATENCY_HIGH: Confirmation-to-CAPI dispatch latency "
                    f"{inp.confirm_webhook_latency_seconds}s > {_MAX_CONFIRM_WEBHOOK_LATENCY_SEC}s."
                )
            if not inp.otp_gate_enabled:
                findings.append(
                    "CH19_OTP_GATE_MISSING: Enable 4-digit OTP verification at COD checkout."
                )
            if not inp.duplicate_ip_phone_block_enabled:
                findings.append(
                    "CH19_DUPLICATE_IP_PHONE_BLOCK_MISSING: Enable duplicate IP/phone blocking."
                )
            if (
                not inp.courier_fraud_check_api_enabled
                or not inp.advance_payment_enforced_under_50_score
            ):
                findings.append(
                    "CH19_COURIER_FRAUD_CHECK_MISSING: Enable Courier Fraud Check API and "
                    "enforce Advance Payment when delivery score < 50%."
                )
            if inp.cod_return_rate_pct > _MAX_COD_RETURN_RATE_PCT:
                findings.append(
                    f"CH19_COD_RETURN_RATE_HIGH: COD return rate {_q2(inp.cod_return_rate_pct)}% "
                    f"> {_MAX_COD_RETURN_RATE_PCT}% threshold."
                )
            if inp.delivery_success_rate_pct < _MIN_DELIVERY_SUCCESS_RATE_PCT:
                findings.append(
                    f"CH19_DELIVERY_SUCCESS_RATE_LOW: Delivery success rate "
                    f"{_q2(inp.delivery_success_rate_pct)}% < {_MIN_DELIVERY_SUCCESS_RATE_PCT}% target."
                )

        two_stage_ok = inp.cod_share_pct == _ZERO or (
            not inp.thank_you_page_fires_purchase
            and inp.thank_you_page_fires_order_submitted
            and inp.server_capi_purchase_on_confirm_only
            and inp.fbp_fbc_persisted_in_db
        )
        fraud_gate_ok = inp.cod_share_pct == _ZERO or (
            inp.otp_gate_enabled
            and inp.duplicate_ip_phone_block_enabled
            and inp.courier_fraud_check_api_enabled
            and inp.advance_payment_enforced_under_50_score
        )

        return CodFraudDefenseReport(
            two_stage_capi_compliant=two_stage_ok,
            fraud_gate_compliant=fraud_gate_ok,
            cod_return_rate_pct=_q2(inp.cod_return_rate_pct),
            delivery_success_rate_pct=_q2(inp.delivery_success_rate_pct),
            findings=tuple(findings),
            passed=len(findings) == 0,
        )

    @staticmethod
    def audit_incrementality_lift(
        inp: IncrementalityLiftInput,
    ) -> IncrementalityLiftReport:
        """19.4: Audit Conversion Lift RCT / Geo-Holdout statistical power & Attribution Multiplier."""
        findings: List[str] = []

        attribution_multiplier: Optional[Decimal] = (
            _q2(inp.incremental_roas / inp.platform_reported_roas)
            if inp.experiment_method != "none"
            else None
        )
        spend_requires_test = inp.monthly_ad_spend_usd >= _MIN_MONTHLY_SPEND_FOR_LIFT_USD

        if inp.experiment_method == "none":
            if spend_requires_test:
                findings.append(
                    f"CH19_INCREMENTALITY_TEST_MISSING: Monthly spend "
                    f"${_q2(inp.monthly_ad_spend_usd)} >= $15,000 requires Conversion Lift "
                    "RCT or Geo-Holdout experiment."
                )
        else:
            if (
                inp.experiment_method == "conversion_lift_rct"
                and inp.holdout_pct < _MIN_RCT_HOLDOUT_PCT
            ):
                findings.append(
                    f"CH19_HOLDOUT_PCT_INVALID: Conversion Lift RCT holdout "
                    f"{_q2(inp.holdout_pct)}% < 10.00% minimum."
                )
            elif inp.experiment_method == "geo_holdout" and inp.holdout_pct <= _ZERO:
                findings.append(
                    f"CH19_HOLDOUT_PCT_INVALID: Geo-Holdout holdout_pct must be > 0.00% "
                    f"(got {_q2(inp.holdout_pct)}%)."
                )
            min_days = (
                _MIN_GEO_HOLDOUT_DAYS
                if inp.experiment_method == "geo_holdout"
                else _MIN_TEST_DURATION_DAYS
            )
            if inp.test_duration_days < min_days:
                findings.append(
                    f"CH19_TEST_DURATION_TOO_SHORT: {inp.experiment_method} duration "
                    f"{inp.test_duration_days}d < {min_days}d minimum."
                )
            if inp.test_conversions_count < _MIN_TEST_CONVERSIONS:
                findings.append(
                    f"CH19_TEST_CONVERSIONS_UNDERPOWERED: Test conversions "
                    f"{inp.test_conversions_count} < {_MIN_TEST_CONVERSIONS} minimum."
                )
            if (
                inp.experiment_method == "geo_holdout"
                and not inp.holdout_impressions_zero_verified
            ):
                findings.append(
                    "CH19_GEO_HOLDOUT_IMPRESSION_LEAK: Holdout city had non-zero "
                    "impressions; verify Location Exclude."
                )
            if (
                attribution_multiplier is not None
                and attribution_multiplier < _MIN_ATTRIBUTION_MULTIPLIER
            ):
                findings.append(
                    f"CH19_LOW_INCREMENTALITY_MULTIPLIER: Attribution Multiplier "
                    f"{attribution_multiplier} (iROAS/Platform ROAS) < {_MIN_ATTRIBUTION_MULTIPLIER}; "
                    "platform ROAS is severely inflated."
                )

        holdout_valid = (
            inp.holdout_pct >= _MIN_RCT_HOLDOUT_PCT
            if inp.experiment_method == "conversion_lift_rct"
            else (inp.holdout_pct > _ZERO and inp.holdout_impressions_zero_verified)
        )
        statistically_powered = (
            inp.experiment_method != "none"
            and holdout_valid
            and inp.test_conversions_count >= _MIN_TEST_CONVERSIONS
            and inp.test_duration_days
            >= (
                _MIN_GEO_HOLDOUT_DAYS
                if inp.experiment_method == "geo_holdout"
                else _MIN_TEST_DURATION_DAYS
            )
        )

        return IncrementalityLiftReport(
            experiment_method=inp.experiment_method,
            attribution_multiplier=attribution_multiplier,
            lift_pct=_q2(inp.lift_pct),
            statistically_powered=statistically_powered,
            findings=tuple(findings),
            passed=len(findings) == 0,
        )

    @staticmethod
    def audit_cross_channel_attribution(
        inp: CrossChannelAttributionInput,
    ) -> CrossChannelAttributionReport:
        """19.5: Audit Cross-Channel Over-Attribution, HDYHAU Survey, Branded Search & Triangulation."""
        findings: List[str] = []

        claimed = Decimal(inp.platform_claimed_orders_sum)
        actual = Decimal(inp.backend_actual_orders)
        over_ratio = _q2(claimed / actual)
        over_pct = _q2(((claimed - actual) / actual) * _HUNDRED)

        if inp.paid_channels_count >= 2:
            if over_ratio > _MAX_OVER_ATTRIBUTION_RATIO:
                findings.append(
                    f"CH19_CROSS_CHANNEL_OVER_ATTRIBUTION: Platform claimed orders "
                    f"({inp.platform_claimed_orders_sum}) = {over_ratio}x backend orders "
                    f"({inp.backend_actual_orders}); do not sum platform ROAS."
                )
            if not inp.hdyhau_survey_enabled:
                findings.append(
                    "CH19_HDYHAU_SURVEY_MISSING: Deploy 1-question Post-Purchase HDYHAU "
                    "survey on Thank You page."
                )
            elif not inp.hdyhau_options_randomized:
                findings.append(
                    "CH19_HDYHAU_OPTIONS_NOT_RANDOMIZED: Randomize HDYHAU survey channel "
                    "options to prevent position bias."
                )
            if inp.hdyhau_survey_enabled and (
                inp.hdyhau_response_rate_pct < _MIN_HDYHAU_RESPONSE_RATE_PCT
            ):
                findings.append(
                    f"CH19_HDYHAU_RESPONSE_RATE_LOW: HDYHAU response rate "
                    f"{_q2(inp.hdyhau_response_rate_pct)}% < 30.00%-50.00%+ target."
                )
            if not inp.google_branded_search_isolated:
                findings.append(
                    "CH19_BRANDED_SEARCH_NOT_ISOLATED: Isolate Google Branded Search "
                    "campaign so Meta-driven demand is not captured as Google credit."
                )
            if not inp.triangulation_sheet_active:
                findings.append(
                    "CH19_TRIANGULATION_MISSING: Maintain weekly Triangulation across "
                    "Platform Sales, GA4 Last-Click, HDYHAU % Share, and MER/aMER."
                )
            if inp.weekly_mer is None and inp.weekly_amer is None:
                findings.append(
                    "CH19_WEEKLY_MER_AMER_MISSING: Track weekly MER/aMER alongside "
                    "HDYHAU trends for budget allocation."
                )
            if inp.channel_shares_pct:
                shares_sum = _q2(sum(inp.channel_shares_pct.values(), _ZERO))
                if shares_sum < Decimal("95.00") or shares_sum > Decimal("105.00"):
                    findings.append(
                        f"CH19_HDYHAU_SHARES_SUM_INVALID: HDYHAU channel shares sum to "
                        f"{shares_sum}% (expected 95.00%-105.00%)."
                    )

        triangulation_ok = inp.paid_channels_count < 2 or (
            inp.hdyhau_survey_enabled
            and inp.hdyhau_options_randomized
            and inp.google_branded_search_isolated
            and inp.triangulation_sheet_active
            and (inp.weekly_mer is not None or inp.weekly_amer is not None)
        )

        return CrossChannelAttributionReport(
            over_attribution_ratio=over_ratio,
            over_attribution_pct=over_pct,
            hdyhau_response_rate_pct=_q2(inp.hdyhau_response_rate_pct),
            triangulation_compliant=triangulation_ok,
            findings=tuple(findings),
            passed=len(findings) == 0,
        )

    def audit(
        self, inp: Chapter19UnitEconomicsCodIncrementalityInput
    ) -> Chapter19UnitEconomicsCodIncrementalityReport:
        return self.run_audit(inp)

    def run_audit(
        self, inp: Chapter19UnitEconomicsCodIncrementalityInput
    ) -> Chapter19UnitEconomicsCodIncrementalityReport:
        """Execute all provided Chapter 19 sub-audits and aggregate blocking guardrails."""
        fix_plan: List[str] = []
        warnings: List[str] = []
        scaling_blocked = False

        cm_report = None
        if inp.contribution_margin is not None:
            cm_report = self.audit_contribution_margin(inp.contribution_margin)
            fix_plan.extend(cm_report.findings)
            if any(f.split(":", 1)[0] in _UNIT_ECON_BLOCK_CODES for f in cm_report.findings):
                scaling_blocked = True

        ltv_report = None
        if inp.ltv_cac_payback is not None:
            ltv_report = self.audit_ltv_cac_payback(inp.ltv_cac_payback)
            fix_plan.extend(ltv_report.findings)
            if any(f.split(":", 1)[0] in _LTV_PAYBACK_BLOCK_CODES for f in ltv_report.findings):
                scaling_blocked = True

        cod_report = None
        if inp.cod_fraud_defense is not None:
            cod_report = self.audit_cod_fraud_defense(inp.cod_fraud_defense)
            fix_plan.extend(cod_report.findings)
            if any(f.split(":", 1)[0] in _COD_FRAUD_BLOCK_CODES for f in cod_report.findings):
                scaling_blocked = True

        lift_report = None
        if inp.incrementality_lift is not None:
            lift_report = self.audit_incrementality_lift(inp.incrementality_lift)
            fix_plan.extend(lift_report.findings)
            if any(f.split(":", 1)[0] in _INCREMENTALITY_BLOCK_CODES for f in lift_report.findings):
                scaling_blocked = True

        cross_report = None
        if inp.cross_channel_attribution is not None:
            cross_report = self.audit_cross_channel_attribution(
                inp.cross_channel_attribution
            )
            fix_plan.extend(cross_report.findings)
            if any(f.split(":", 1)[0] in _CROSS_CHANNEL_BLOCK_CODES for f in cross_report.findings):
                scaling_blocked = True

        if all(
            r is None
            for r in (cm_report, ltv_report, cod_report, lift_report, cross_report)
        ):
            warnings.append(
                "No Chapter 19 Unit Economics, COD & Incrementality telemetry provided; audit skipped."
            )

        return Chapter19UnitEconomicsCodIncrementalityReport(
            ad_account_id=inp.ad_account_id,
            contribution_margin_report=cm_report,
            ltv_cac_payback_report=ltv_report,
            cod_fraud_defense_report=cod_report,
            incrementality_lift_report=lift_report,
            cross_channel_attribution_report=cross_report,
            scaling_blocked=scaling_blocked,
            priority_fix_plan=tuple(fix_plan),
            warnings=tuple(warnings),
            overall_passed=len(fix_plan) == 0,
        )
