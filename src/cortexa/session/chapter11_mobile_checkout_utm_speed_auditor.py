"""Chapter 11: Mobile Checkout, UTM Tracking & Landing Page Speed.

Implements Master Meta Ads Engineering Handbook Chapter 11 (Sections 11.1 - 11.5):
- 11.1 Meta In-App Browser (IAB) Drop-off Tragedy (Connect Rate >= 75%-90%+, LCP <= 2.5s, <3s IAB load, no redirect chains, WebP hero < 150 KB, lazy load, 5-10s popup delay)
- 11.2 Dynamic UTM Parameter Engineering (Name vs ID Lock with {{campaign.id}}, {{adset.id}}, {{ad.id}}, no leading '?', fb_placement={{placement}}, live macro resolution)
- 11.3 Mobile Checkout Friction & One-Click Purchase Optimization (Checkout-to-Purchase >= 25%-30%, Guest Checkout, 1-page / Express Checkout, <= 6 fields, no surprise shipping, COD/Return trust badge, numeric phone keypad, <= 60s completion)
- 11.4 Payment Gateway Redirect UTM Drop Fix (Unwanted Referral Exclusion for bKash/Nagad/SSLCommerz/PayPal/Stripe, Pending Order UTM & _fbp/_fbc metadata, backend Webhook CAPI Purchase)
- 11.5 Landing Page Speed & Mobile Experience 10-Point Audit Checklist (Mobile PageSpeed LCP <= 2.5s & CLS <= 0.1, 10-point mobile UX pass)

Strict engineering invariants:
- Pure Decimal arithmetic (allow_inf_nan=False, ROUND_HALF_UP), zero binary float.
- Pydantic v2 DTOs with ConfigDict(extra="ignore", frozen=True).
- O(1) lookup sets/dicts; zero quadratic scans; zero silent exception masking.
"""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Literal, Optional
from urllib.parse import parse_qs, urlsplit

from pydantic import BaseModel, ConfigDict, Field


_ZERO = Decimal("0")
_HUNDRED = Decimal("100")
_Q2 = Decimal("0.01")

# 11.1 Meta In-App Browser & Speed thresholds
_CONNECT_RATE_MIN_PCT = Decimal("75.00")
_CONNECT_RATE_OPTIMAL_PCT = Decimal("90.00")
_LCP_TARGET_SECONDS = Decimal("2.50")
_IAB_SEVERE_LOAD_SECONDS = Decimal("3.00")
_HERO_IMAGE_MAX_KB = Decimal("150.00")
_POPUP_MIN_DELAY_SECONDS = Decimal("5.00")

# 11.2 Dynamic UTM standard template (without leading '?')
STANDARD_DYNAMIC_UTM_TEMPLATE = (
    "utm_source=meta&utm_medium=paid_social"
    "&utm_campaign={{campaign.name}}_{{campaign.id}}"
    "&utm_content={{adset.name}}_{{adset.id}}"
    "&utm_term={{ad.name}}_{{ad.id}}"
    "&fb_placement={{placement}}"
)
_REQUIRED_UTM_KEYS = frozenset(
    {"utm_source", "utm_medium", "utm_campaign", "utm_content", "utm_term"}
)
_REQUIRED_ID_LOCK_MACROS = (
    ("utm_campaign", "{{campaign.id}}"),
    ("utm_content", "{{adset.id}}"),
    ("utm_term", "{{ad.id}}"),
)

# 11.3 Mobile Checkout thresholds
_CHECKOUT_MIN_CONVERSION_PCT = Decimal("25.00")
_CHECKOUT_IDEAL_CONVERSION_PCT = Decimal("30.00")
_MAX_FRICTIONLESS_FORM_FIELDS = 6
_MAX_CHECKOUT_COMPLETION_SECONDS = Decimal("60.00")

# 11.4 Payment Gateway Unwanted Referrals (O(1) frozenset)
DEFAULT_REDIRECT_GATEWAY_DOMAINS = frozenset(
    {
        "bkash.com",
        "nagad.com.bd",
        "sslcommerz.com",
        "paypal.com",
        "stripe.com",
    }
)
_MAX_HEALTHY_GATEWAY_REFERRAL_SHARE_PCT = Decimal("5.00")

# 11.5 Mobile UX & PageSpeed thresholds
_PAGESPEED_CLS_MAX = Decimal("0.10")
_MOBILE_CVR_AUDIT_TRIGGER_PCT = Decimal("1.50")


def _q2(val: Decimal) -> Decimal:
    return val.quantize(_Q2, rounding=ROUND_HALF_UP)


# ---------------------------------------------------------------------------
# 11.1 Meta In-App Browser (IAB) Drop-off & Speed
# ---------------------------------------------------------------------------


class IabSpeedInput(BaseModel):
    """Input telemetry for 11.1 Meta In-App Browser & landing speed audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    outbound_clicks: int = Field(default=0, ge=0)
    landing_page_views: int = Field(default=0, ge=0)
    lcp_seconds: Optional[Decimal] = Field(default=None, ge=_ZERO, allow_inf_nan=False)
    has_redirect_chain: bool = False
    hero_image_kb: Optional[Decimal] = Field(default=None, ge=_ZERO, allow_inf_nan=False)
    hero_image_is_webp: bool = True
    below_fold_lazy_load_enabled: bool = True
    chat_popup_delay_seconds: Optional[Decimal] = Field(
        default=None, ge=_ZERO, allow_inf_nan=False
    )


class IabSpeedReport(BaseModel):
    """Report for 11.1 Meta In-App Browser & landing speed audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    connect_rate_pct: Decimal
    connect_rate_status: Literal["OPTIMAL", "ACCEPTABLE", "CRITICAL_DROP_OFF", "NO_TRAFFIC"]
    bounce_back_tax_risk: bool
    passed: bool
    warnings: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# 11.2 Dynamic UTM Parameter Engineering
# ---------------------------------------------------------------------------


class DynamicUtmInput(BaseModel):
    """Input payload for 11.2 Dynamic UTM Parameter Engineering."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    url_parameters_raw: str = ""
    observed_live_url: Optional[str] = None
    ads_checked: int = Field(default=0, ge=0)


class DynamicUtmReport(BaseModel):
    """Report for 11.2 Dynamic UTM Parameter Engineering."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    has_leading_question_mark: bool
    missing_required_params: list[str] = Field(default_factory=list)
    id_lock_verified: bool
    unresolved_macros_detected: bool
    recommended_url_parameters: str = STANDARD_DYNAMIC_UTM_TEMPLATE
    passed: bool
    warnings: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# 11.3 Mobile Checkout Friction & One-Click Purchase Optimization
# ---------------------------------------------------------------------------


class MobileCheckoutInput(BaseModel):
    """Input telemetry for 11.3 Mobile Checkout Friction audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    initiate_checkouts: int = Field(default=0, ge=0)
    purchases: int = Field(default=0, ge=0)
    guest_checkout_enabled: bool = True
    one_page_checkout_enabled: bool = True
    express_checkout_enabled: bool = True
    checkout_form_field_count: int = Field(default=4, ge=0)
    has_surprise_shipping_cost: bool = False
    has_cod_return_trust_badge: bool = True
    phone_field_numeric_keypad: bool = True
    checkout_completion_seconds: Optional[Decimal] = Field(
        default=None, ge=_ZERO, allow_inf_nan=False
    )


class MobileCheckoutReport(BaseModel):
    """Report for 11.3 Mobile Checkout Friction audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    checkout_to_purchase_rate_pct: Decimal
    checkout_abandonment_rate_pct: Decimal
    high_friction_detected: bool
    passed: bool
    warnings: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# 11.4 Payment Gateway Redirect UTM Drop Fix
# ---------------------------------------------------------------------------


class GatewayAttributionInput(BaseModel):
    """Input telemetry for 11.4 Payment Gateway Redirect UTM Drop audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    uses_redirect_gateway: bool = False
    configured_redirect_gateways: list[str] = Field(default_factory=list)
    ga4_unwanted_referrals: list[str] = Field(default_factory=list)
    saves_utm_fbp_fbc_in_pending_order: bool = True
    fires_capi_purchase_on_payment_webhook: bool = True
    gateway_referral_share_pct: Optional[Decimal] = Field(
        default=None, ge=_ZERO, le=_HUNDRED, allow_inf_nan=False
    )


class GatewayAttributionReport(BaseModel):
    """Report for 11.4 Payment Gateway Redirect UTM Drop audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    missing_unwanted_referrals: list[str] = Field(default_factory=list)
    self_referral_hijacking_detected: bool
    server_side_webhook_ready: bool
    passed: bool
    warnings: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# 11.5 Landing Page Speed & Mobile Experience 10-Point Audit Checklist
# ---------------------------------------------------------------------------


class MobileUxChecklistInput(BaseModel):
    """Input payload for 11.5 Landing Page Speed & Mobile UX 10-Point Checklist."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    connect_rate_ok: bool = True
    mobile_4g_load_under_3s: bool = True
    above_the_fold_clear: bool = True
    message_match_verified: bool = True
    no_blocking_popup_first_5s: bool = True
    tap_target_and_font_16px_ok: bool = True
    sticky_cta_enabled: bool = True
    guest_checkout_under_1min: bool = True
    utm_fbclid_preserved: bool = True
    social_proof_and_refund_near_cta: bool = True
    pagespeed_lcp_seconds: Optional[Decimal] = Field(
        default=None, ge=_ZERO, allow_inf_nan=False
    )
    pagespeed_cls: Optional[Decimal] = Field(
        default=None, ge=_ZERO, allow_inf_nan=False
    )
    mobile_cvr_pct: Optional[Decimal] = Field(
        default=None, ge=_ZERO, le=_HUNDRED, allow_inf_nan=False
    )


class MobileUxChecklistReport(BaseModel):
    """Report for 11.5 Landing Page Speed & Mobile UX 10-Point Checklist."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    passed_checks_count: int
    total_checks: int = 10
    failed_check_names: list[str] = Field(default_factory=list)
    pagespeed_core_vitals_passed: bool
    passed: bool
    warnings: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Unified Chapter 11 Input & Report
# ---------------------------------------------------------------------------


class Chapter11MobileCheckoutUtmSpeedInput(BaseModel):
    """Top-level input DTO for Chapter 11 Mobile Checkout, UTM & Page Speed audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_account_id: str = "unknown"
    iab_speed: Optional[IabSpeedInput] = None
    dynamic_utm: Optional[DynamicUtmInput] = None
    mobile_checkout: Optional[MobileCheckoutInput] = None
    gateway_attribution: Optional[GatewayAttributionInput] = None
    mobile_ux_checklist: Optional[MobileUxChecklistInput] = None


class Chapter11MobileCheckoutUtmSpeedReport(BaseModel):
    """Unified Chapter 11 Mobile Checkout, UTM & Page Speed audit report."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_account_id: str
    iab_speed: Optional[IabSpeedReport] = None
    dynamic_utm: Optional[DynamicUtmReport] = None
    mobile_checkout: Optional[MobileCheckoutReport] = None
    gateway_attribution: Optional[GatewayAttributionReport] = None
    mobile_ux_checklist: Optional[MobileUxChecklistReport] = None
    overall_passed: bool
    passed: bool
    scaling_blocked: bool = False
    priority_fix_plan: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Auditor Engine
# ---------------------------------------------------------------------------


class Chapter11MobileCheckoutUtmSpeedAuditor:
    """Pure Decimal auditor for Chapter 11 (Sections 11.1 - 11.5)."""

    def audit_iab_speed(self, inp: IabSpeedInput) -> IabSpeedReport:
        issues: list[str] = []
        warnings: list[str] = []

        if inp.outbound_clicks == 0:
            connect_rate = _q2(_ZERO)
            status: Literal["OPTIMAL", "ACCEPTABLE", "CRITICAL_DROP_OFF", "NO_TRAFFIC"] = (
                "NO_TRAFFIC"
            )
            warnings.append(
                "IAB_ZERO_OUTBOUND_CLICKS: Cannot compute Connect Rate with 0 outbound clicks."
            )
            bounce_tax = False
        else:
            raw_rate = (
                Decimal(inp.landing_page_views) / Decimal(inp.outbound_clicks)
            ) * _HUNDRED
            connect_rate = _q2(raw_rate)
            if inp.landing_page_views > inp.outbound_clicks:
                warnings.append(
                    "IAB_LPV_EXCEEDS_CLICKS: Landing page views exceed outbound clicks "
                    "(possible multi-tab reload or tracking inflation)."
                )
            if connect_rate < _CONNECT_RATE_MIN_PCT:
                status = "CRITICAL_DROP_OFF"
                bounce_tax = True
                issues.append(
                    f"IAB_LOW_CONNECT_RATE: Connect Rate {connect_rate}% < {_CONNECT_RATE_MIN_PCT}% "
                    "target (75%-90%+). Meta In-App Browser drop-off & Bounce-Back CPM tax active."
                )
            elif connect_rate < _CONNECT_RATE_OPTIMAL_PCT:
                status = "ACCEPTABLE"
                bounce_tax = False
            else:
                status = "OPTIMAL"
                bounce_tax = False

        if inp.lcp_seconds is not None:
            if inp.lcp_seconds > _IAB_SEVERE_LOAD_SECONDS:
                bounce_tax = True
                issues.append(
                    f"IAB_SEVERE_LOAD_LATENCY: LCP {inp.lcp_seconds}s > {_IAB_SEVERE_LOAD_SECONDS}s "
                    "causes 40%+ Meta IAB bounce-back before page render."
                )
            elif inp.lcp_seconds > _LCP_TARGET_SECONDS:
                issues.append(
                    f"IAB_LCP_ABOVE_TARGET: LCP {inp.lcp_seconds}s > {_LCP_TARGET_SECONDS}s target."
                )

        if inp.has_redirect_chain:
            bounce_tax = True
            issues.append(
                "IAB_REDIRECT_CHAIN_DETECTED: Remove http:// or bit.ly redirect hops and use "
                "final HTTPS destination URL directly."
            )

        if inp.hero_image_kb is not None and inp.hero_image_kb >= _HERO_IMAGE_MAX_KB:
            issues.append(
                f"IAB_HERO_IMAGE_TOO_LARGE: Hero image {inp.hero_image_kb} KB >= "
                f"{_HERO_IMAGE_MAX_KB} KB limit; compress to WebP < 150 KB."
            )

        if not inp.hero_image_is_webp:
            warnings.append(
                "IAB_HERO_IMAGE_NOT_WEBP: Convert hero image to WebP for faster 4G IAB decode."
            )

        if not inp.below_fold_lazy_load_enabled:
            warnings.append(
                "IAB_LAZY_LOAD_DISABLED: Enable lazy loading on below-the-fold images."
            )

        if (
            inp.chat_popup_delay_seconds is not None
            and inp.chat_popup_delay_seconds < _POPUP_MIN_DELAY_SECONDS
        ):
            issues.append(
                f"IAB_EARLY_POPUP_OR_CHAT_WIDGET: Delay {inp.chat_popup_delay_seconds}s < "
                f"{_POPUP_MIN_DELAY_SECONDS}s blocks mobile viewport; set 5-10s delay."
            )

        return IabSpeedReport(
            connect_rate_pct=connect_rate,
            connect_rate_status=status,
            bounce_back_tax_risk=bounce_tax,
            passed=len(issues) == 0,
            warnings=warnings,
            issues=issues,
        )

    def audit_dynamic_utm(self, inp: DynamicUtmInput) -> DynamicUtmReport:
        issues: list[str] = []
        warnings: list[str] = []

        raw = inp.url_parameters_raw.strip()
        has_leading_q = raw.startswith("?")
        if "://" in raw:
            issues.append(
                "UTM_FULL_URL_IN_PARAMS_BOX: Paste only query parameters (no 'https://domain/') in Meta Ads Manager URL Parameters box."
            )
        if has_leading_q:
            issues.append(
                "UTM_LEADING_QUESTION_MARK: Paste URL parameters without leading '?' in "
                "Meta Ads Manager URL Parameters box."
            )

        clean_qs = raw.lstrip("?")
        parsed = parse_qs(clean_qs, keep_blank_values=True) if clean_qs else {}
        present_keys = set(parsed.keys())
        missing_params = sorted(_REQUIRED_UTM_KEYS - present_keys)

        if missing_params:
            issues.append(
                "UTM_MISSING_REQUIRED_PARAMS: Missing required UTM parameters: "
                + ", ".join(missing_params)
            )

        utm_source = (parsed.get("utm_source") or [""])[0].strip().lower()
        utm_medium = (parsed.get("utm_medium") or [""])[0].strip().lower()
        if "utm_source" in present_keys and utm_source not in {"meta", "facebook", "fb"}:
            warnings.append(
                f"UTM_NON_STANDARD_SOURCE: utm_source={utm_source!r}; handbook standard is 'meta'."
            )
        if "utm_medium" in present_keys and utm_medium != "paid_social":
            warnings.append(
                f"UTM_NON_STANDARD_MEDIUM: utm_medium={utm_medium!r}; handbook standard is 'paid_social'."
            )

        missing_id_locks: list[str] = []
        for param_name, required_macro in _REQUIRED_ID_LOCK_MACROS:
            val = (parsed.get(param_name) or [""])[0]
            if required_macro not in val:
                missing_id_locks.append(f"{param_name}->{required_macro}")

        id_lock_verified = len(missing_id_locks) == 0
        if not id_lock_verified:
            issues.append(
                "UTM_MISSING_DYNAMIC_ID_LOCK: Include Meta ID macros ("
                + ", ".join(missing_id_locks)
                + ") so renaming campaigns/adsets/ads never splits GA4 attribution."
            )

        fb_placement_val = (parsed.get("fb_placement") or [""])[0]
        if "fb_placement" not in present_keys or "{{placement}}" not in fb_placement_val:
            warnings.append(
                "UTM_MISSING_FB_PLACEMENT: Add fb_placement={{placement}} to track placement-level ROI."
            )

        unresolved_macros = False
        if inp.observed_live_url:
            live_url = inp.observed_live_url.strip()
            if "{{" in live_url or "}}" in live_url or "%7B%7B" in live_url.upper():
                unresolved_macros = True
                issues.append(
                    "UTM_UNRESOLVED_DYNAMIC_MACROS: Live URL still contains literal '{{...}}' "
                    "macros; verify Ad-level URL parameters syntax via Advanced Preview."
                )

        return DynamicUtmReport(
            has_leading_question_mark=has_leading_q,
            missing_required_params=missing_params,
            id_lock_verified=id_lock_verified,
            unresolved_macros_detected=unresolved_macros,
            recommended_url_parameters=STANDARD_DYNAMIC_UTM_TEMPLATE,
            passed=len(issues) == 0,
            warnings=warnings,
            issues=issues,
        )

    def audit_mobile_checkout(self, inp: MobileCheckoutInput) -> MobileCheckoutReport:
        issues: list[str] = []
        warnings: list[str] = []

        if inp.initiate_checkouts == 0:
            conv_rate = _q2(_ZERO)
            abandon_rate = _q2(_ZERO)
            warnings.append(
                "CHECKOUT_ZERO_INITIATE_CHECKOUT: Cannot compute Checkout-to-Purchase rate with 0 InitiateCheckouts."
            )
        else:
            raw_conv = (Decimal(inp.purchases) / Decimal(inp.initiate_checkouts)) * _HUNDRED
            conv_rate = _q2(raw_conv)
            abandon_rate = _q2(max(_ZERO, _HUNDRED - conv_rate))
            if inp.purchases > inp.initiate_checkouts:
                warnings.append(
                    "CHECKOUT_PURCHASES_EXCEED_IC: Purchases exceed InitiateCheckouts "
                    "(possible broken InitiateCheckout event or Express Checkout bypassing IC)."
                )
            if conv_rate < _CHECKOUT_MIN_CONVERSION_PCT:
                issues.append(
                    f"CHECKOUT_HIGH_ABANDONMENT: Checkout-to-Purchase {conv_rate}% < "
                    f"{_CHECKOUT_MIN_CONVERSION_PCT}% (Abandonment {abandon_rate}%)."
                )
            elif conv_rate < _CHECKOUT_IDEAL_CONVERSION_PCT:
                warnings.append(
                    f"CHECKOUT_BELOW_IDEAL_30PCT: Checkout-to-Purchase {conv_rate}% is below "
                    f"ideal {_CHECKOUT_IDEAL_CONVERSION_PCT}% benchmark."
                )

        if not inp.guest_checkout_enabled:
            issues.append(
                "CHECKOUT_FORCED_REGISTRATION: Mandatory account creation causes 60%-70% "
                "InitiateCheckout abandonment; enable Guest Checkout."
            )

        if not inp.one_page_checkout_enabled:
            warnings.append(
                "CHECKOUT_MULTI_PAGE_FRICTION: Switch to One-Page Checkout to reduce mobile drop-off."
            )

        if not inp.express_checkout_enabled:
            warnings.append(
                "CHECKOUT_NO_EXPRESS_PAY: Enable Express Checkout (Shop Pay / Apple Pay / Google Pay) "
                "or 1-page COD."
            )

        if inp.checkout_form_field_count > _MAX_FRICTIONLESS_FORM_FIELDS:
            issues.append(
                f"CHECKOUT_EXCESSIVE_FORM_FIELDS: {inp.checkout_form_field_count} fields > "
                f"{_MAX_FRICTIONLESS_FORM_FIELDS} max recommended (keep Name, Phone, Address, Area)."
            )

        if inp.has_surprise_shipping_cost:
            issues.append(
                "CHECKOUT_SURPRISE_SHIPPING_COST: Disclose shipping cost upfront before final "
                "checkout step to stop last-second abandonment."
            )

        if not inp.has_cod_return_trust_badge:
            warnings.append(
                "CHECKOUT_MISSING_TRUST_BADGE: Place COD & easy return trust badge next to Order button."
            )

        if not inp.phone_field_numeric_keypad:
            warnings.append(
                "CHECKOUT_PHONE_KEYPAD_NOT_NUMERIC: Use inputmode='numeric' / type='tel' on phone field."
            )

        if (
            inp.checkout_completion_seconds is not None
            and inp.checkout_completion_seconds > _MAX_CHECKOUT_COMPLETION_SECONDS
        ):
            issues.append(
                f"CHECKOUT_SLOW_COMPLETION_TIME: {inp.checkout_completion_seconds}s > "
                f"{_MAX_CHECKOUT_COMPLETION_SECONDS}s (45-60s mobile target)."
            )

        high_friction = (
            not inp.guest_checkout_enabled
            or inp.checkout_form_field_count > _MAX_FRICTIONLESS_FORM_FIELDS
            or inp.has_surprise_shipping_cost
            or (inp.initiate_checkouts > 0 and conv_rate < _CHECKOUT_MIN_CONVERSION_PCT)
        )

        return MobileCheckoutReport(
            checkout_to_purchase_rate_pct=conv_rate,
            checkout_abandonment_rate_pct=abandon_rate,
            high_friction_detected=high_friction,
            passed=len(issues) == 0,
            warnings=warnings,
            issues=issues,
        )

    @staticmethod
    def _normalize_domain(raw: str) -> str:
        text = raw.strip().lower()
        if "://" in text:
            text = urlsplit(text).netloc or text
        if text.startswith("www."):
            text = text[4:]
        return text.rstrip("/")

    def audit_gateway_attribution(
        self, inp: GatewayAttributionInput
    ) -> GatewayAttributionReport:
        issues: list[str] = []
        warnings: list[str] = []

        uses_redirect = inp.uses_redirect_gateway or bool(inp.configured_redirect_gateways)
        excluded_set = {
            self._normalize_domain(d) for d in inp.ga4_unwanted_referrals if d.strip()
        }
        if inp.configured_redirect_gateways:
            expected_set = {
                self._normalize_domain(d)
                for d in inp.configured_redirect_gateways
                if d.strip()
            }
        elif uses_redirect:
            expected_set = set(DEFAULT_REDIRECT_GATEWAY_DOMAINS)
        else:
            expected_set = set()

        missing_referrals = sorted(
            exp
            for exp in expected_set
            if not any(exp == excl or exp.endswith("." + excl) for excl in excluded_set)
        )
        if uses_redirect and missing_referrals:
            issues.append(
                "GATEWAY_REFERRAL_EXCLUSION_MISSING: Add redirect gateway domains to GA4 "
                "List unwanted referrals: " + ", ".join(missing_referrals)
            )

        if uses_redirect and not inp.saves_utm_fbp_fbc_in_pending_order:
            issues.append(
                "GATEWAY_MISSING_PENDING_ORDER_METADATA: Save UTM params and _fbp/_fbc in "
                "Pending Order metadata before redirecting customer to payment gateway."
            )

        if uses_redirect and not inp.fires_capi_purchase_on_payment_webhook:
            issues.append(
                "GATEWAY_MISSING_WEBHOOK_CAPI_PURCHASE: Fire CAPI Purchase from backend payment "
                "Success Webhook so closing tab before Thank You page never loses conversions."
            )

        self_referral_hijack = (
            inp.gateway_referral_share_pct is not None
            and inp.gateway_referral_share_pct > _MAX_HEALTHY_GATEWAY_REFERRAL_SHARE_PCT
        )
        if self_referral_hijack:
            issues.append(
                f"GATEWAY_SELF_REFERRAL_HIJACKING: {inp.gateway_referral_share_pct}% of GA4 "
                "orders attributed to payment gateway referral (> 5.00% threshold)."
            )

        server_side_ready = (
            inp.saves_utm_fbp_fbc_in_pending_order
            and inp.fires_capi_purchase_on_payment_webhook
        )

        return GatewayAttributionReport(
            missing_unwanted_referrals=missing_referrals,
            self_referral_hijacking_detected=self_referral_hijack,
            server_side_webhook_ready=server_side_ready,
            passed=len(issues) == 0,
            warnings=warnings,
            issues=issues,
        )

    def audit_mobile_ux_checklist(
        self, inp: MobileUxChecklistInput
    ) -> MobileUxChecklistReport:
        issues: list[str] = []
        warnings: list[str] = []

        checks: tuple[tuple[str, bool, str], ...] = (
            ("1_connect_rate_75_90_plus", inp.connect_rate_ok, "UX_CONNECT_RATE_FAILED"),
            ("2_mobile_4g_load_under_3s", inp.mobile_4g_load_under_3s, "UX_MOBILE_4G_SLOW"),
            ("3_above_the_fold_clear", inp.above_the_fold_clear, "UX_ABOVE_THE_FOLD_UNCLEAR"),
            ("4_message_match_verified", inp.message_match_verified, "UX_MESSAGE_MATCH_BROKEN"),
            ("5_no_blocking_popup_first_5s", inp.no_blocking_popup_first_5s, "UX_BLOCKING_POPUP"),
            (
                "6_tap_target_and_font_16px",
                inp.tap_target_and_font_16px_ok,
                "UX_TAP_TARGET_OR_FONT_SMALL",
            ),
            ("7_sticky_cta_enabled", inp.sticky_cta_enabled, "UX_STICKY_CTA_MISSING"),
            ("8_guest_checkout_under_1min", inp.guest_checkout_under_1min, "UX_CHECKOUT_OVER_1MIN"),
            ("9_utm_fbclid_preserved", inp.utm_fbclid_preserved, "UX_UTM_FBCLID_DROPPED"),
            (
                "10_social_proof_and_refund_near_cta",
                inp.social_proof_and_refund_near_cta,
                "UX_SOCIAL_PROOF_OR_REFUND_MISSING",
            ),
        )

        failed_names: list[str] = []
        passed_count = 0
        for check_label, is_ok, code in checks:
            if is_ok:
                passed_count += 1
            else:
                failed_names.append(check_label)
                issues.append(f"{code}: Mobile 10-point checklist failed '{check_label}'.")

        vitals_passed = True
        if (
            inp.pagespeed_lcp_seconds is not None
            and inp.pagespeed_lcp_seconds > _LCP_TARGET_SECONDS
        ):
            vitals_passed = False
            issues.append(
                f"UX_PAGESPEED_LCP_EXCEEDED: Mobile PageSpeed LCP {inp.pagespeed_lcp_seconds}s > "
                f"{_LCP_TARGET_SECONDS}s."
            )

        if inp.pagespeed_cls is not None and inp.pagespeed_cls > _PAGESPEED_CLS_MAX:
            vitals_passed = False
            issues.append(
                f"UX_PAGESPEED_CLS_EXCEEDED: Mobile PageSpeed CLS {inp.pagespeed_cls} > "
                f"{_PAGESPEED_CLS_MAX} (layout shift jumping)."
            )

        if (
            inp.mobile_cvr_pct is not None
            and inp.mobile_cvr_pct < _MOBILE_CVR_AUDIT_TRIGGER_PCT
        ):
            warnings.append(
                f"MOBILE_LOW_CVR_AUDIT_TRIGGERED: Mobile CVR {inp.mobile_cvr_pct}% < "
                f"{_MOBILE_CVR_AUDIT_TRIGGER_PCT}% threshold; inspect friction points."
            )

        return MobileUxChecklistReport(
            passed_checks_count=passed_count,
            total_checks=len(checks),
            failed_check_names=failed_names,
            pagespeed_core_vitals_passed=vitals_passed,
            passed=len(issues) == 0,
            warnings=warnings,
            issues=issues,
        )

    def audit(
        self, inp: Chapter11MobileCheckoutUtmSpeedInput
    ) -> Chapter11MobileCheckoutUtmSpeedReport:
        """Alias for run_audit matching Chapters 5-10 auditor interface."""
        return self.run_audit(inp)

    def run_audit(
        self, inp: Chapter11MobileCheckoutUtmSpeedInput
    ) -> Chapter11MobileCheckoutUtmSpeedReport:
        issues: list[str] = []
        warnings: list[str] = []
        fix_plan: list[str] = []
        scaling_blocked = False

        if (
            inp.iab_speed is None
            and inp.dynamic_utm is None
            and inp.mobile_checkout is None
            and inp.gateway_attribution is None
            and inp.mobile_ux_checklist is None
        ):
            warnings.append(
                "No Chapter 11 mobile checkout/UTM/speed telemetry supplied; returning clean pass."
            )
            return Chapter11MobileCheckoutUtmSpeedReport(
                ad_account_id=inp.ad_account_id,
                overall_passed=True,
                passed=True,
                scaling_blocked=False,
                warnings=warnings,
            )

        iab_rep: Optional[IabSpeedReport] = None
        if inp.iab_speed is not None:
            iab_rep = self.audit_iab_speed(inp.iab_speed)
            issues.extend(iab_rep.issues)
            warnings.extend(iab_rep.warnings)
            fix_plan.extend(iab_rep.issues)
            if iab_rep.connect_rate_status == "CRITICAL_DROP_OFF" or (
                inp.iab_speed.lcp_seconds is not None
                and inp.iab_speed.lcp_seconds > _IAB_SEVERE_LOAD_SECONDS
            ):
                scaling_blocked = True

        utm_rep: Optional[DynamicUtmReport] = None
        if inp.dynamic_utm is not None:
            utm_rep = self.audit_dynamic_utm(inp.dynamic_utm)
            issues.extend(utm_rep.issues)
            warnings.extend(utm_rep.warnings)
            fix_plan.extend(utm_rep.issues)
            if not utm_rep.id_lock_verified or utm_rep.unresolved_macros_detected:
                scaling_blocked = True

        checkout_rep: Optional[MobileCheckoutReport] = None
        if inp.mobile_checkout is not None:
            checkout_rep = self.audit_mobile_checkout(inp.mobile_checkout)
            issues.extend(checkout_rep.issues)
            warnings.extend(checkout_rep.warnings)
            fix_plan.extend(checkout_rep.issues)
            if not inp.mobile_checkout.guest_checkout_enabled or (
                inp.mobile_checkout.initiate_checkouts > 0
                and checkout_rep.checkout_to_purchase_rate_pct < _CHECKOUT_MIN_CONVERSION_PCT
            ):
                scaling_blocked = True

        gateway_rep: Optional[GatewayAttributionReport] = None
        if inp.gateway_attribution is not None:
            gateway_rep = self.audit_gateway_attribution(inp.gateway_attribution)
            issues.extend(gateway_rep.issues)
            warnings.extend(gateway_rep.warnings)
            fix_plan.extend(gateway_rep.issues)
            uses_redirect = inp.gateway_attribution.uses_redirect_gateway or bool(
                inp.gateway_attribution.configured_redirect_gateways
            )
            if gateway_rep.self_referral_hijacking_detected or (
                uses_redirect and not gateway_rep.server_side_webhook_ready
            ):
                scaling_blocked = True

        ux_rep: Optional[MobileUxChecklistReport] = None
        if inp.mobile_ux_checklist is not None:
            ux_rep = self.audit_mobile_ux_checklist(inp.mobile_ux_checklist)
            issues.extend(ux_rep.issues)
            warnings.extend(ux_rep.warnings)
            fix_plan.extend(ux_rep.issues)
            if not ux_rep.pagespeed_core_vitals_passed or ux_rep.passed_checks_count < 7:
                scaling_blocked = True

        overall_passed = len(issues) == 0
        return Chapter11MobileCheckoutUtmSpeedReport(
            ad_account_id=inp.ad_account_id,
            iab_speed=iab_rep,
            dynamic_utm=utm_rep,
            mobile_checkout=checkout_rep,
            gateway_attribution=gateway_rep,
            mobile_ux_checklist=ux_rep,
            overall_passed=overall_passed,
            passed=overall_passed,
            scaling_blocked=scaling_blocked,
            priority_fix_plan=fix_plan,
            issues=issues,
            warnings=warnings,
        )
