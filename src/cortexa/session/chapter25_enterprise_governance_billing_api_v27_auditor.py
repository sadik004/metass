"""Chapter 25: Enterprise Governance, Billing Architecture & Fail-Closed Marketing API v27.0.

Implements Master Meta Ads Engineering Handbook Chapter 25 (Sections 25.1 - 25.4):
- 25.1 New Ad Account 14-Day Warm-Up & Billing Threshold Ladder
       ($2 -> $10 -> $25 -> $50 -> $250 -> $900 ladder, Business Info & 2FA,
        corporate/personal credit card vs prepaid/disposable virtual card,
        Days 1-3 <= $15/day Engagement/Traffic, Days 4-7 <= $30/day Pixel+CAPI + Pay Now,
        Days 8-14 <= 30% increase every 48-72h, >= 4 consecutive Paid tx, 0 failures)
- 25.2 Cross-Border Tax/VAT, BIN (Bangladesh/Global) & FX Spread Engineering
       (13-digit BD BIN / VAT/GST registration, USD account currency lock for
        international cards to avoid 3%-5% DCC/FX spread, Meta Business Partner
        Credit Line option, PDF invoice verification)
- 25.3 Multi-BM Master Dataset, Multi-Pixel Routing & Custom Conversion Mapping
       (Single Master Dataset with Cross-BM Partner Assignment, sGTM Lookup Table
        routing by Page Hostname / Country, Custom Conversion mapping & Active status)
- 25.4 Marketing API v27.0 Silent Defaults, BUC Rate Limit & Fail-Closed Rollback
       (Explicit OUTCOME_SALES + GUIDED_CREATION + advantage_audience=1,
        no deprecated existing_customer_budget_percentage, GenAI OPT_OUT,
        X-Business-Use-Case-Usage >= 75% circuit breaker, Full-Jitter Exponential
        Backoff on codes {4, 17, 613, 80000, 80004}, hardcoded status="PAUSED",
        compensating Saga DELETE rollback with zero orphaned objects)

Strict engineering invariants:
- Pure Decimal arithmetic (allow_inf_nan=False, ROUND_HALF_UP), zero binary float.
- Pydantic v2 DTOs with ConfigDict(extra="ignore", frozen=True).
- O(1) lookup sets/dicts; zero quadratic scans; zero silent exception masking.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import FrozenSet, List, Literal, Optional, Tuple

from pydantic import BaseModel, ConfigDict, Field, field_validator


_ZERO = Decimal("0")
_HUNDRED = Decimal("100")
_Q2 = Decimal("0.01")

# 25.1 New Ad Account 14-Day Warm-Up & Billing Threshold Ladder
_WARMUP_BILLING_LADDER_USD: Tuple[Decimal, ...] = (
    Decimal("2.00"),
    Decimal("10.00"),
    Decimal("25.00"),
    Decimal("50.00"),
    Decimal("250.00"),
    Decimal("900.00"),
)
_WARMUP_DAY1_3_MAX_BUDGET_USD = Decimal("15.00")
_WARMUP_DAY4_7_MAX_BUDGET_USD = Decimal("30.00")
_WARMUP_DAY8_14_MAX_INCREASE_PCT = Decimal("30.00")
_WARMUP_MIN_PAID_TRANSACTIONS = 4
_WARMUP_DAY1_3_SAFE_OBJECTIVES: FrozenSet[str] = frozenset(
    {"ENGAGEMENT", "TRAFFIC", "OUTCOME_ENGAGEMENT", "OUTCOME_TRAFFIC"}
)

# 25.2 Cross-Border Tax/VAT & FX Spread
_BD_BIN_LENGTH = 13
_FX_LEAKAGE_BLOCK_PCT = Decimal("3.00")

# 25.4 Marketing API v27.0 Silent Defaults, BUC Rate Limit & Fail-Closed Rollback
_API_REQUIRED_VERSION = "v27.0"
_BUC_CIRCUIT_BREAKER_PCT = Decimal("75.00")
_RETRYABLE_BUC_ERROR_CODES: FrozenSet[int] = frozenset({4, 17, 613, 80000, 80004})

# Blocking code sets (O(1) membership)
_WARMUP_BLOCK_CODES: FrozenSet[str] = frozenset(
    {
        "CH25_WARMUP_MISSING_BUSINESS_INFO_OR_2FA",
        "CH25_WARMUP_DISPOSABLE_OR_PREPAID_CARD",
        "CH25_WARMUP_POLICY_UNSAFE_COPY",
        "CH25_WARMUP_PAYMENT_FAILURE_DETECTED",
        "CH25_WARMUP_DAY1_3_BUDGET_SPIKE",
        "CH25_WARMUP_DAY1_3_UNSAFE_OBJECTIVE",
        "CH25_WARMUP_DAY4_7_BUDGET_SPIKE",
        "CH25_WARMUP_SIGNAL_NOT_CONNECTED",
        "CH25_WARMUP_VELOCITY_EXCEEDS_30PCT",
        "CH25_WARMUP_INSUFFICIENT_PAID_HISTORY",
    }
)

_BILLING_BLOCK_CODES: FrozenSet[str] = frozenset(
    {
        "CH25_BILLING_TAX_ID_NOT_REGISTERED",
        "CH25_BILLING_INVALID_BD_13_DIGIT_BIN",
        "CH25_BILLING_NON_USD_CURRENCY_FX_LEAK",
        "CH25_BILLING_DCC_CURRENCY_MISMATCH",
        "CH25_BILLING_UNEXPLAINED_VAT_OR_FX_SURCHARGE",
    }
)

_DATASET_BLOCK_CODES: FrozenSet[str] = frozenset(
    {
        "CH25_DATASET_FRAGMENTED_MULTI_PIXEL",
        "CH25_DATASET_MISSING_PARTNER_ASSIGNMENT",
        "CH25_SGTM_ROUTING_MISSING_LOOKUP_KEY",
        "CH25_CUSTOM_CONVERSION_UNMAPPED_EVENTS",
        "CH25_CUSTOM_CONVERSION_NOT_ACTIVE",
        "CH25_CUSTOM_CONVERSION_NOT_SELECTABLE_IN_ADSET",
    }
)

_API_V27_BLOCK_CODES: FrozenSet[str] = frozenset(
    {
        "CH25_API_NON_V27_VERSION",
        "CH25_API_INVALID_CAMPAIGN_OBJECTIVE",
        "CH25_API_MISSING_GUIDED_CREATION",
        "CH25_API_MISSING_ADVANTAGE_AUDIENCE_EXPLICIT",
        "CH25_API_DEPRECATED_FIELD_SENT",
        "CH25_API_SILENT_GENAI_DEFAULT_ENABLED",
        "CH25_API_BUC_CIRCUIT_BREAKER_OPEN",
        "CH25_API_MISSING_FULL_JITTER_BACKOFF",
        "CH25_API_BACKOFF_NOT_CONFIGURED",
        "CH25_API_FAIL_OPEN_ACTIVE_DEFAULT",
        "CH25_API_MISSING_SAGA_ROLLBACK",
        "CH25_API_ORPHANED_OBJECTS_PRESENT",
    }
)


def _validate_finite_decimal(value: object) -> Decimal:
    if isinstance(value, (bool, float)):
        raise ValueError("Boolean and binary float are prohibited; pass Decimal, int, or str")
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


def _next_ladder_threshold(current_threshold_usd: Decimal) -> Decimal:
    for tier in _WARMUP_BILLING_LADDER_USD:
        if current_threshold_usd < tier:
            return tier
    return _WARMUP_BILLING_LADDER_USD[-1]


# ---------------------------------------------------------------------------
# 25.1 New Ad Account 14-Day Warm-Up & Billing Threshold Ladder
# ---------------------------------------------------------------------------


class NewAccountWarmupInput(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    is_new_ad_account: bool = True
    account_age_days: int = Field(default=1, ge=0, le=36500)
    business_info_and_2fa_completed: bool = True
    payment_method_type: Literal[
        "CORPORATE_CREDIT_CARD",
        "PERSONAL_CREDIT_CARD",
        "PARTNER_CREDIT_LINE",
        "PREPAID_OR_DISPOSABLE_VIRTUAL",
    ] = "CORPORATE_CREDIT_CARD"
    campaign_objective: str = "ENGAGEMENT"
    policy_safe_copy_verified: bool = True
    daily_budget_usd: Decimal = Field(default=Decimal("10.00"), ge=_ZERO, allow_inf_nan=False)
    budget_increase_pct_48_72h: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    pixel_capi_connected: bool = True
    manual_pay_now_executed: bool = True
    current_dsl_usd: Decimal = Field(default=Decimal("50.00"), ge=_ZERO, allow_inf_nan=False)
    current_billing_threshold_usd: Decimal = Field(default=Decimal("10.00"), ge=_ZERO, allow_inf_nan=False)
    consecutive_paid_transactions: int = Field(default=4, ge=0)
    failed_payment_count: int = Field(default=0, ge=0)

    @field_validator(
        "daily_budget_usd",
        "budget_increase_pct_48_72h",
        "current_dsl_usd",
        "current_billing_threshold_usd",
        mode="before",
    )
    @classmethod
    def _v_dec(cls, v: object) -> Decimal:
        return _validate_finite_decimal(v)

    @field_validator("campaign_objective")
    @classmethod
    def _v_obj(cls, v: str) -> str:
        return _validate_non_empty_str(v).upper()


class NewAccountWarmupReport(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    passed: bool
    scaling_blocked: bool
    warmup_phase: str
    next_billing_threshold_usd: Decimal
    daily_budget_usd: Decimal
    current_dsl_usd: Decimal
    findings: Tuple[str, ...] = ()
    recommendations: Tuple[str, ...] = ()


# ---------------------------------------------------------------------------
# 25.2 Cross-Border Tax/VAT, BIN (Bangladesh/Global) & FX Spread Engineering
# ---------------------------------------------------------------------------


class CrossBorderTaxBillingInput(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    country_code: str = "BD"
    tax_id_registered: bool = True
    tax_id_value: str = "1234567890123"
    ad_account_currency: str = "USD"
    card_billing_currency: str = "USD"
    using_international_card: bool = True
    uses_partner_credit_line: bool = False
    meta_spend_usd: Decimal = Field(default=Decimal("1000.00"), ge=_ZERO, allow_inf_nan=False)
    bank_charged_usd: Decimal = Field(default=Decimal("1000.00"), ge=_ZERO, allow_inf_nan=False)
    invoice_shows_company_and_tax_id: bool = True

    @field_validator("meta_spend_usd", "bank_charged_usd", mode="before")
    @classmethod
    def _v_dec(cls, v: object) -> Decimal:
        return _validate_finite_decimal(v)

    @field_validator("country_code", "ad_account_currency", "card_billing_currency")
    @classmethod
    def _v_upper(cls, v: str) -> str:
        return _validate_non_empty_str(v).upper()


class CrossBorderTaxBillingReport(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    passed: bool
    scaling_blocked: bool
    country_code: str
    ad_account_currency: str
    unexplained_leakage_usd: Decimal
    unexplained_leakage_pct: Decimal
    findings: Tuple[str, ...] = ()
    recommendations: Tuple[str, ...] = ()


# ---------------------------------------------------------------------------
# 25.3 Multi-BM Master Dataset, Multi-Pixel Routing & Custom Conversion Mapping
# ---------------------------------------------------------------------------


class MultiBmDatasetRoutingInput(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    multi_account_or_brand_setup: bool = True
    master_dataset_id: str = "ds_master_001"
    separate_pixels_created_per_account: bool = False
    partner_asset_assignment_verified: bool = True
    partner_permission_level: Literal["MANAGE_DATASET", "VIEW_AND_USE", "NONE"] = "MANAGE_DATASET"
    sgtm_conditional_routing_enabled: bool = True
    sgtm_lookup_table_key: Literal["PAGE_HOSTNAME", "COUNTRY", "NONE"] = "PAGE_HOSTNAME"
    custom_events_sent: Tuple[str, ...] = ("ConfirmedPurchase", "ActivatedTrial")
    mapped_custom_conversions: Tuple[str, ...] = ("ConfirmedPurchase", "ActivatedTrial")
    custom_conversion_status_active: bool = True
    adset_dropdown_selectable: bool = True

    @field_validator("master_dataset_id")
    @classmethod
    def _v_ds(cls, v: str) -> str:
        return _validate_non_empty_str(v)


class MultiBmDatasetRoutingReport(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    passed: bool
    scaling_blocked: bool
    master_dataset_id: str
    unmapped_custom_events: Tuple[str, ...] = ()
    findings: Tuple[str, ...] = ()
    recommendations: Tuple[str, ...] = ()


# ---------------------------------------------------------------------------
# 25.4 Marketing API v27.0 Silent Defaults, BUC Rate Limit & Fail-Closed Rollback
# ---------------------------------------------------------------------------


class MarketingApiV27FailClosedInput(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    api_version: str = "v27.0"
    campaign_objective: str = "OUTCOME_SALES"
    smart_promotion_type: str = "GUIDED_CREATION"
    advantage_audience_flag: Optional[int] = 1
    deprecated_existing_customer_budget_pct_sent: bool = False
    genai_enhancements_opted_out: bool = True
    buc_call_count_pct: Decimal = Field(default=Decimal("12.00"), ge=_ZERO, le=_HUNDRED, allow_inf_nan=False)
    buc_total_cputime_pct: Decimal = Field(default=Decimal("10.00"), ge=_ZERO, le=_HUNDRED, allow_inf_nan=False)
    buc_total_time_pct: Decimal = Field(default=Decimal("8.00"), ge=_ZERO, le=_HUNDRED, allow_inf_nan=False)
    last_api_error_code: Optional[int] = None
    full_jitter_backoff_enabled: bool = True
    create_payload_status: str = "PAUSED"
    saga_rollback_on_failure_enabled: bool = True
    orphaned_objects_detected: int = Field(default=0, ge=0)

    @field_validator(
        "buc_call_count_pct",
        "buc_total_cputime_pct",
        "buc_total_time_pct",
        mode="before",
    )
    @classmethod
    def _v_dec(cls, v: object) -> Decimal:
        return _validate_finite_decimal(v)

    @field_validator("api_version", "campaign_objective", "smart_promotion_type", "create_payload_status")
    @classmethod
    def _v_str(cls, v: str) -> str:
        return _validate_non_empty_str(v)


class MarketingApiV27FailClosedReport(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    passed: bool
    scaling_blocked: bool
    circuit_breaker_open: bool
    max_buc_utilization_pct: Decimal
    findings: Tuple[str, ...] = ()
    recommendations: Tuple[str, ...] = ()


# ---------------------------------------------------------------------------
# Unified Chapter 25 Input & Report
# ---------------------------------------------------------------------------


class Chapter25EnterpriseGovernanceInput(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_account_id: str
    new_account_warmup: Optional[NewAccountWarmupInput] = None
    cross_border_tax_billing: Optional[CrossBorderTaxBillingInput] = None
    multi_bm_dataset_routing: Optional[MultiBmDatasetRoutingInput] = None
    marketing_api_v27_fail_closed: Optional[MarketingApiV27FailClosedInput] = None

    @field_validator("ad_account_id")
    @classmethod
    def _v_act(cls, v: str) -> str:
        return _validate_non_empty_str(v)


class Chapter25EnterpriseGovernanceReport(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_account_id: str
    overall_passed: bool
    scaling_blocked: bool
    new_account_warmup: Optional[NewAccountWarmupReport] = None
    cross_border_tax_billing: Optional[CrossBorderTaxBillingReport] = None
    multi_bm_dataset_routing: Optional[MultiBmDatasetRoutingReport] = None
    marketing_api_v27_fail_closed: Optional[MarketingApiV27FailClosedReport] = None
    priority_fix_plan: Tuple[str, ...] = ()
    warnings: Tuple[str, ...] = ()


# ---------------------------------------------------------------------------
# Auditor Engine
# ---------------------------------------------------------------------------


class Chapter25EnterpriseGovernanceAuditor:
    """Enterprise Governance, Billing Architecture & Fail-Closed Marketing API v27.0 Auditor."""

    def audit_new_account_warmup(self, inp: NewAccountWarmupInput) -> NewAccountWarmupReport:
        findings: List[str] = []
        recs: List[str] = []

        budget = _q2(inp.daily_budget_usd)
        dsl = _q2(inp.current_dsl_usd)
        next_tier = _next_ladder_threshold(_q2(inp.current_billing_threshold_usd))

        if not inp.is_new_ad_account or inp.account_age_days > 14:
            phase = "MATURE_ACCOUNT"
        elif inp.account_age_days <= 3:
            phase = "DAY_1_3_TRUST_FOUNDATION"
        elif inp.account_age_days <= 7:
            phase = "DAY_4_7_SIGNAL_AND_LOW_SALES"
        else:
            phase = "DAY_8_14_DSL_UNLOCK"

        if not inp.business_info_and_2fa_completed:
            findings.append(
                "CH25_WARMUP_MISSING_BUSINESS_INFO_OR_2FA: Business Info and 2FA must be completed before running spend."
            )
            recs.append("Complete Business Info verification and enable 2FA on all BM admins.")

        if inp.payment_method_type == "PREPAID_OR_DISPOSABLE_VIRTUAL":
            findings.append(
                "CH25_WARMUP_DISPOSABLE_OR_PREPAID_CARD: Prepaid or disposable virtual cards trigger Unusual Activity locks."
            )
            recs.append("Attach a corporate/personal credit card or official Meta Partner Credit Line.")

        if not inp.policy_safe_copy_verified:
            findings.append(
                "CH25_WARMUP_POLICY_UNSAFE_COPY: Aggressive or policy-unsafe copy on a warming account risks instant disablement."
            )
            recs.append("Use 100% policy-safe educational/brand copy during the 14-day warm-up window.")

        if inp.failed_payment_count > 0:
            findings.append(
                f"CH25_WARMUP_PAYMENT_FAILURE_DETECTED: {inp.failed_payment_count} failed payment(s) recorded; billing trust damaged."
            )
            recs.append("Resolve failed payment immediately and clear 4-5 consecutive Paid transactions.")

        if phase == "DAY_1_3_TRUST_FOUNDATION":
            if inp.daily_budget_usd > _WARMUP_DAY1_3_MAX_BUDGET_USD:
                findings.append(
                    f"CH25_WARMUP_DAY1_3_BUDGET_SPIKE: Daily budget ${inp.daily_budget_usd} exceeds Days 1-3 safe cap (${_WARMUP_DAY1_3_MAX_BUDGET_USD})."
                )
                recs.append("Keep Days 1-3 daily budget at $10-$15/day to clear initial $2-$10 billing thresholds.")
            if inp.campaign_objective not in _WARMUP_DAY1_3_SAFE_OBJECTIVES:
                findings.append(
                    f"CH25_WARMUP_DAY1_3_UNSAFE_OBJECTIVE: Objective {inp.campaign_objective!r} used on Days 1-3; use Engagement or Traffic."
                )
                recs.append("Run a policy-safe Engagement or Traffic campaign during Days 1-3.")

        elif phase == "DAY_4_7_SIGNAL_AND_LOW_SALES":
            if inp.daily_budget_usd > _WARMUP_DAY4_7_MAX_BUDGET_USD:
                findings.append(
                    f"CH25_WARMUP_DAY4_7_BUDGET_SPIKE: Daily budget ${inp.daily_budget_usd} exceeds Days 4-7 safe cap (${_WARMUP_DAY4_7_MAX_BUDGET_USD})."
                )
                recs.append("Keep Days 4-7 Sales campaign budget at $20-$30/day.")
            if not inp.pixel_capi_connected:
                findings.append(
                    "CH25_WARMUP_SIGNAL_NOT_CONNECTED: Pixel + CAPI must be connected by Days 4-7 before Sales launch."
                )
                recs.append("Connect Pixel + CAPI before launching low-budget Sales campaigns.")
            if not inp.manual_pay_now_executed:
                findings.append(
                    "CH25_WARMUP_NO_MANUAL_PAY_NOW: Execute a manual 'Pay Now' settlement during Days 4-7 to build payment velocity."
                )
                recs.append("Trigger a manual Pay Now transaction in Billing & Payments.")

        elif phase == "DAY_8_14_DSL_UNLOCK":
            if inp.budget_increase_pct_48_72h > _WARMUP_DAY8_14_MAX_INCREASE_PCT:
                findings.append(
                    f"CH25_WARMUP_VELOCITY_EXCEEDS_30PCT: Budget increase {_q2(inp.budget_increase_pct_48_72h)}% exceeds 20%-30% per 48-72h limit."
                )
                recs.append("Increase budget by at most 20%-30% every 48-72 hours while clearing $25->$50->$250 thresholds.")
            if not inp.pixel_capi_connected:
                findings.append(
                    "CH25_WARMUP_SIGNAL_NOT_CONNECTED: Pixel + CAPI must remain connected during Days 8-14 DSL unlock."
                )
                recs.append("Verify Pixel + CAPI event delivery before scaling.")

        if inp.is_new_ad_account and inp.account_age_days >= 14 and inp.consecutive_paid_transactions < _WARMUP_MIN_PAID_TRANSACTIONS:
            findings.append(
                f"CH25_WARMUP_INSUFFICIENT_PAID_HISTORY: {inp.consecutive_paid_transactions} consecutive Paid tx < 4 required at Day 14."
            )
            recs.append("Accumulate at least 4-5 consecutive Paid transactions with zero failures before lifting DSL.")

        blocked = any(f.split(":", 1)[0] in _WARMUP_BLOCK_CODES for f in findings)
        return NewAccountWarmupReport(
            passed=len(findings) == 0,
            scaling_blocked=blocked,
            warmup_phase=phase,
            next_billing_threshold_usd=next_tier,
            daily_budget_usd=budget,
            current_dsl_usd=dsl,
            findings=tuple(findings),
            recommendations=tuple(recs),
        )

    def audit_cross_border_tax_billing(
        self, inp: CrossBorderTaxBillingInput
    ) -> CrossBorderTaxBillingReport:
        findings: List[str] = []
        recs: List[str] = []

        spend = _q2(inp.meta_spend_usd)
        charged = _q2(inp.bank_charged_usd)
        leakage_usd = _q2(max(_ZERO, inp.bank_charged_usd - inp.meta_spend_usd))
        leakage_pct = _q2((leakage_usd / inp.meta_spend_usd) * _HUNDRED) if inp.meta_spend_usd > _ZERO else _q2(_ZERO)

        if not inp.uses_partner_credit_line:
            if not inp.tax_id_registered:
                findings.append(
                    "CH25_BILLING_TAX_ID_NOT_REGISTERED: Business BIN/VAT/GST ID not registered; Meta may deduct 15%-20% retail VAT."
                )
                recs.append("Register company name, address, and BIN/VAT/GST ID in Payment Settings -> Business Info.")
            elif inp.country_code == "BD":
                cleaned_bin = inp.tax_id_value.strip()
                if len(cleaned_bin) != _BD_BIN_LENGTH or not (cleaned_bin.isascii() and cleaned_bin.isdigit()):
                    findings.append(
                        f"CH25_BILLING_INVALID_BD_13_DIGIT_BIN: Bangladesh BIN must be exactly 13 ASCII digits (got {len(cleaned_bin)} chars)."
                    )
                    recs.append("Enter the exact 13-digit Bangladesh Business Identification Number (BIN).")
            elif not inp.tax_id_value.strip():
                findings.append(
                    f"CH25_BILLING_TAX_ID_NOT_REGISTERED: Tax/VAT/GST ID marked registered for {inp.country_code} but tax_id_value is empty."
                )
                recs.append("Provide a valid non-empty Business VAT/GST/Tax ID in Payment Settings -> Business Info.")

        if inp.using_international_card and inp.ad_account_currency != "USD" and not inp.uses_partner_credit_line:
            findings.append(
                f"CH25_BILLING_NON_USD_CURRENCY_FX_LEAK: Ad account currency is {inp.ad_account_currency!r} with international card; triggers 3%-5% FX spread."
            )
            recs.append("Lock Ad Account Currency to USD when paying with international cards (or use Partner Credit Line).")

        if inp.ad_account_currency != inp.card_billing_currency and not inp.uses_partner_credit_line:
            findings.append(
                f"CH25_BILLING_DCC_CURRENCY_MISMATCH: Account currency ({inp.ad_account_currency}) != card currency ({inp.card_billing_currency}); DCC risk."
            )
            recs.append("Align Ad Account Currency and card billing currency to eliminate Dynamic Currency Conversion.")

        if leakage_pct >= _FX_LEAKAGE_BLOCK_PCT or (inp.meta_spend_usd == _ZERO and leakage_usd > _ZERO):
            findings.append(
                f"CH25_BILLING_UNEXPLAINED_VAT_OR_FX_SURCHARGE: Bank charged ${charged} vs Meta spend ${spend} (+{leakage_pct}% / ${leakage_usd} leakage)."
            )
            recs.append("Audit PDF invoice for retail VAT and FX spread; register BIN/VAT or switch to USD / Partner Credit Line.")

        if not inp.invoice_shows_company_and_tax_id and not inp.uses_partner_credit_line:
            findings.append(
                "CH25_BILLING_INVOICE_MISSING_TAX_ID: Latest PDF invoice does not print company name and BIN/Tax ID."
            )
            recs.append("Download latest PDF invoice in Billing -> Payment Activity and verify BIN/Tax ID rendering.")

        blocked = any(f.split(":", 1)[0] in _BILLING_BLOCK_CODES for f in findings)
        return CrossBorderTaxBillingReport(
            passed=len(findings) == 0,
            scaling_blocked=blocked,
            country_code=inp.country_code,
            ad_account_currency=inp.ad_account_currency,
            unexplained_leakage_usd=leakage_usd,
            unexplained_leakage_pct=leakage_pct,
            findings=tuple(findings),
            recommendations=tuple(recs),
        )

    def audit_multi_bm_dataset_routing(
        self, inp: MultiBmDatasetRoutingInput
    ) -> MultiBmDatasetRoutingReport:
        findings: List[str] = []
        recs: List[str] = []

        if inp.multi_account_or_brand_setup:
            if inp.separate_pixels_created_per_account:
                findings.append(
                    "CH25_DATASET_FRAGMENTED_MULTI_PIXEL: Separate pixels created per ad account; fragments conversion signals and breaks learning."
                )
                recs.append("Consolidate into one Master Dataset in Holding BM and share via Partner Asset Assignment.")

            if not inp.partner_asset_assignment_verified or inp.partner_permission_level == "NONE":
                findings.append(
                    "CH25_DATASET_MISSING_PARTNER_ASSIGNMENT: Master Dataset not shared to Operational BMs with Manage/View & Use permissions."
                )
                recs.append("Assign Operational BM Partner ID on Master Dataset with Manage Dataset or View & Use access.")

        if inp.sgtm_conditional_routing_enabled and inp.sgtm_lookup_table_key == "NONE":
            findings.append(
                "CH25_SGTM_ROUTING_MISSING_LOOKUP_KEY: sGTM conditional multi-pixel routing enabled without Page Hostname or Country Lookup Table."
            )
            recs.append("Configure sGTM Lookup Table variable keyed on Page Hostname or country to route Pixel IDs.")

        sent_set = frozenset(e.strip() for e in inp.custom_events_sent if e.strip())
        mapped_set = frozenset(e.strip() for e in inp.mapped_custom_conversions if e.strip())
        unmapped = tuple(sorted(sent_set - mapped_set))

        if unmapped:
            findings.append(
                f"CH25_CUSTOM_CONVERSION_UNMAPPED_EVENTS: Custom events {list(unmapped)} not mapped to Custom Conversions."
            )
            recs.append("Create Custom Conversions in Events Manager for every two-stage/custom event.")

        if sent_set and not inp.custom_conversion_status_active:
            findings.append(
                "CH25_CUSTOM_CONVERSION_NOT_ACTIVE: Custom Conversion status is not green Active in Events Manager."
            )
            recs.append("Verify Test Events and rule matching until Custom Conversion shows Active.")

        if sent_set and not inp.adset_dropdown_selectable:
            findings.append(
                "CH25_CUSTOM_CONVERSION_NOT_SELECTABLE_IN_ADSET: Custom Conversion not selectable in Ad Set Conversion Event dropdown."
            )
            recs.append("Ensure Ad Account has asset access to the Master Dataset and Custom Conversion.")

        blocked = any(f.split(":", 1)[0] in _DATASET_BLOCK_CODES for f in findings)
        return MultiBmDatasetRoutingReport(
            passed=len(findings) == 0,
            scaling_blocked=blocked,
            master_dataset_id=inp.master_dataset_id,
            unmapped_custom_events=unmapped,
            findings=tuple(findings),
            recommendations=tuple(recs),
        )

    def audit_marketing_api_v27_fail_closed(
        self, inp: MarketingApiV27FailClosedInput
    ) -> MarketingApiV27FailClosedReport:
        findings: List[str] = []
        recs: List[str] = []

        raw_max_buc = max(
            inp.buc_call_count_pct,
            inp.buc_total_cputime_pct,
            inp.buc_total_time_pct,
        )
        circuit_open = raw_max_buc >= _BUC_CIRCUIT_BREAKER_PCT
        max_buc = _q2(raw_max_buc)

        if inp.api_version.lower() != _API_REQUIRED_VERSION:
            findings.append(
                f"CH25_API_NON_V27_VERSION: Marketing API version {inp.api_version!r} != 'v27.0'."
            )
            recs.append("Pin Graph/Marketing API calls to v27.0.")

        if inp.campaign_objective.upper() != "OUTCOME_SALES":
            findings.append(
                f"CH25_API_INVALID_CAMPAIGN_OBJECTIVE: Objective {inp.campaign_objective!r} != 'OUTCOME_SALES'."
            )
            recs.append("Explicitly pass objective='OUTCOME_SALES' in v27.0 campaign creation payloads.")

        if inp.smart_promotion_type.upper() != "GUIDED_CREATION":
            findings.append(
                f"CH25_API_MISSING_GUIDED_CREATION: smart_promotion_type={inp.smart_promotion_type!r} != 'GUIDED_CREATION'."
            )
            recs.append("Explicitly pass smart_promotion_type='GUIDED_CREATION' for v27.0 campaigns.")

        if inp.advantage_audience_flag != 1:
            findings.append(
                "CH25_API_MISSING_ADVANTAGE_AUDIENCE_EXPLICIT: targeting_automation={'advantage_audience': 1} not explicitly set."
            )
            recs.append("Include targeting_automation={'advantage_audience': 1} in Ad Set payload.")

        if inp.deprecated_existing_customer_budget_pct_sent:
            findings.append(
                "CH25_API_DEPRECATED_FIELD_SENT: Deprecated 'existing_customer_budget_percentage' field sent to v27.0 API."
            )
            recs.append("Remove deprecated existing_customer_budget_percentage from v27.0 payloads.")

        if not inp.genai_enhancements_opted_out:
            findings.append(
                "CH25_API_SILENT_GENAI_DEFAULT_ENABLED: degrees_of_freedom_spec GenAI enhancements not OPT_OUT; silent AI creative mutation risk."
            )
            recs.append("Set degrees_of_freedom_spec creative_features_spec to OPT_OUT for unwanted GenAI enhancements.")

        if circuit_open:
            findings.append(
                f"CH25_API_BUC_CIRCUIT_BREAKER_OPEN: X-Business-Use-Case-Usage max utilization {max_buc}% >= 75.00%; write operations halted."
            )
            recs.append("Trip BUC Circuit Breaker (OPEN) and pause write mutations until header utilization drops below 75%.")

        if inp.last_api_error_code in _RETRYABLE_BUC_ERROR_CODES and not inp.full_jitter_backoff_enabled:
            findings.append(
                f"CH25_API_MISSING_FULL_JITTER_BACKOFF: Retryable BUC/rate error #{inp.last_api_error_code} encountered without Full-Jitter Exponential Backoff."
            )
            recs.append("Implement AWS Full-Jitter Exponential Backoff for error codes {4, 17, 613, 80000, 80004}.")
        elif not inp.full_jitter_backoff_enabled:
            findings.append(
                "CH25_API_BACKOFF_NOT_CONFIGURED: Full-Jitter Exponential Backoff is disabled."
            )
            recs.append("Enable Full-Jitter Exponential Backoff on all Marketing API clients.")

        if inp.create_payload_status.upper() != "PAUSED":
            findings.append(
                f"CH25_API_FAIL_OPEN_ACTIVE_DEFAULT: Create payload status={inp.create_payload_status!r} != 'PAUSED'; Fail-Closed invariant violated."
            )
            recs.append("Hardcode status='PAUSED' on all Campaign, Ad Set, and Ad create payloads.")

        if not inp.saga_rollback_on_failure_enabled:
            findings.append(
                "CH25_API_MISSING_SAGA_ROLLBACK: Compensating Saga DELETE rollback on step 2/3 failure is disabled."
            )
            recs.append("Implement compensating DELETE rollback of campaign_id when Ad Set or Ad Creative step fails.")

        if inp.orphaned_objects_detected > 0:
            findings.append(
                f"CH25_API_ORPHANED_OBJECTS_PRESENT: {inp.orphaned_objects_detected} orphaned campaign/adset object(s) left after failed mutation."
            )
            recs.append("Delete orphaned objects and verify Saga rollback in sandbox before production.")

        blocked = any(f.split(":", 1)[0] in _API_V27_BLOCK_CODES for f in findings)
        return MarketingApiV27FailClosedReport(
            passed=len(findings) == 0,
            scaling_blocked=blocked,
            circuit_breaker_open=circuit_open,
            max_buc_utilization_pct=max_buc,
            findings=tuple(findings),
            recommendations=tuple(recs),
        )

    def audit(
        self, inp: Chapter25EnterpriseGovernanceInput
    ) -> Chapter25EnterpriseGovernanceReport:
        return self.run_audit(inp)

    def run_audit(
        self, inp: Chapter25EnterpriseGovernanceInput
    ) -> Chapter25EnterpriseGovernanceReport:
        warmup_rep: Optional[NewAccountWarmupReport] = None
        billing_rep: Optional[CrossBorderTaxBillingReport] = None
        dataset_rep: Optional[MultiBmDatasetRoutingReport] = None
        api_rep: Optional[MarketingApiV27FailClosedReport] = None

        priority_fixes: List[str] = []
        warnings: List[str] = []
        scaling_blocked = False
        sub_audits_run = 0

        if inp.new_account_warmup is not None:
            sub_audits_run += 1
            warmup_rep = self.audit_new_account_warmup(inp.new_account_warmup)
            priority_fixes.extend(warmup_rep.findings)
            scaling_blocked = scaling_blocked or warmup_rep.scaling_blocked

        if inp.cross_border_tax_billing is not None:
            sub_audits_run += 1
            billing_rep = self.audit_cross_border_tax_billing(inp.cross_border_tax_billing)
            priority_fixes.extend(billing_rep.findings)
            scaling_blocked = scaling_blocked or billing_rep.scaling_blocked

        if inp.multi_bm_dataset_routing is not None:
            sub_audits_run += 1
            dataset_rep = self.audit_multi_bm_dataset_routing(inp.multi_bm_dataset_routing)
            priority_fixes.extend(dataset_rep.findings)
            scaling_blocked = scaling_blocked or dataset_rep.scaling_blocked

        if inp.marketing_api_v27_fail_closed is not None:
            sub_audits_run += 1
            api_rep = self.audit_marketing_api_v27_fail_closed(inp.marketing_api_v27_fail_closed)
            priority_fixes.extend(api_rep.findings)
            scaling_blocked = scaling_blocked or api_rep.scaling_blocked

        if sub_audits_run == 0:
            warnings.append(
                "Chapter 25 audit invoked with no enterprise governance, billing, or API v27.0 telemetry sections populated."
            )

        return Chapter25EnterpriseGovernanceReport(
            ad_account_id=inp.ad_account_id,
            overall_passed=len(priority_fixes) == 0,
            scaling_blocked=scaling_blocked,
            new_account_warmup=warmup_rep,
            cross_border_tax_billing=billing_rep,
            multi_bm_dataset_routing=dataset_rep,
            marketing_api_v27_fail_closed=api_rep,
            priority_fix_plan=tuple(priority_fixes),
            warnings=tuple(warnings),
        )
