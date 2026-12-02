"""Chapter 16: Server-Side Tracking Part 2 — Safari ITP Cookie Restoration, Bot Filtering, CRM Webhook & EMQ 9.0+ Debugging.

Implements Master Meta Ads Engineering Handbook Chapter 16 (Sections 16.1 - 16.5):
- 16.1 Safari ITP & Cookie Restoration (_fbp and _fbc 180-day Server-Set HttpOnly cookies,
       Stape Cookie Keeper / sGTM Cookie Extender, Secure + auto domain, ?fbclid=TEST_ITP_180 check)
- 16.2 Bot & Scraper Traffic Filtering (3-layer defense: Web Custom JS navigator.webdriver + UA regex
       blocking exception, Server Request Header UA filter on CAPI, 1-2s delay / scroll trigger)
- 16.3 Asynchronous Offline & CRM Webhook Pipeline (DB persistence of _fbp/_fbc/client_ip_address,
       sGTM Data Client / Stape Webhook URL, action_source='system_generated', COD OrderPlaced vs
       ConfirmedPurchase separation, data freshness <= 168h, live 200 OK verification)
- 16.4 Event Match Quality (EMQ) 9.0+ Engineering (Purchase/Lead >= 8.5 target 9.0+, IC >= 7.0,
       VC/ATC >= 5.5; 6 mandatory Purchase param groups >= 95% coverage; real client_ip_address
       not server IP; upper-funnel user_data cookie persistence)
- 16.5 Live Network & Payload Replay Debugging (3-Tab Production Runbook: Tab 1 Chrome DevTools,
       Tab 2 sGTM Server Preview, Tab 3 Meta Test Events; 4 hidden bugs: credential whitespace,
       event_id case/format mismatch, prod test_event_code leak / allow-list omission, Cloudflare
       Orange Cloud IP collapse)

Strict engineering invariants:
- Pure Decimal arithmetic (allow_inf_nan=False, ROUND_HALF_UP), zero binary float.
- Pydantic v2 DTOs with ConfigDict(extra="ignore", frozen=True).
- O(1) lookup sets/dicts; zero quadratic scans; zero silent exception masking.
"""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
import re
from typing import Dict, List, Literal, Optional, Tuple

from pydantic import BaseModel, ConfigDict, Field


_ZERO = Decimal("0")
_Q2 = Decimal("0.01")
_HUNDRED = Decimal("100")

# 16.1 Safari ITP thresholds
_ITP_IOS_TRAFFIC_TRIGGER_PCT = Decimal("20.00")
_ITP_CONSIDERATION_TRIGGER_DAYS = 7
_ITP_REQUIRED_TTL_SECONDS = 15_552_000  # 180 days * 86400s

# 16.2 Bot filtering thresholds
_BOT_VIEWCONTENT_SPIKE_MULTIPLIER = Decimal("3.00")
_BOT_MAX_HEALTHY_TRAFFIC_SHARE_PCT = Decimal("5.00")
_MIN_VIEWCONTENT_DELAY_MS = 1000
_BOT_UA_PATTERN = re.compile(
    r"(bot|crawler|crawl|spider|headless|puppeteer|playwright|selenium|phantomjs|"
    r"facebookexternalhit|lighthouse|pagespeed|gtmetrix|curl|wget|python|postman)",
    re.IGNORECASE,
)

# 16.3 CRM Webhook thresholds
_COD_RETURN_TRIGGER_PCT = Decimal("15.00")
_MAX_WEBHOOK_FRESHNESS_HOURS = Decimal("168.00")  # 7 days
_ISO_CURRENCY_RE = re.compile(r"^[A-Z]{3}$")

# 16.4 EMQ thresholds
_EMQ_PURCHASE_MIN = Decimal("8.50")
_EMQ_PURCHASE_IDEAL = Decimal("9.00")
_EMQ_LEAD_MIN = Decimal("8.50")
_EMQ_IC_MIN = Decimal("7.00")
_EMQ_UPPER_FUNNEL_MIN = Decimal("5.50")
_PARAM_COVERAGE_TARGET_PCT = Decimal("95.00")
_PARAM_COVERAGE_GREEN_MIN_PCT = Decimal("90.00")

_MANDATORY_PURCHASE_PARAMS: Tuple[str, ...] = (
    "em",
    "ph",
    "fbp_fbc",
    "client_ip_and_ua",
    "name_geo_zip",
    "external_id",
)

# Blocking code sets (O(1) membership)
_ITP_BLOCK_CODES = frozenset(
    {
        "ITP_MISSING_HTTPONLY_SERVER_COOKIE",
        "ITP_INSECURE_COOKIE_FLAG",
        "ITP_COOKIE_TTL_UNDER_180_DAYS",
        "ITP_SET_COOKIE_HEADER_MISSING",
        "ITP_FBC_MISSING_AFTER_FBCLID",
        "ITP_COOKIE_KEEPER_DISABLED",
    }
)
_BOT_BLOCK_CODES = frozenset(
    {
        "BOT_WEB_CONTAINER_EXCEPTION_MISSING",
        "BOT_WEBDRIVER_CHECK_MISSING",
        "BOT_SERVER_UA_FILTER_MISSING",
        "BOT_LIVE_TEST_NOT_BLOCKED",
        "BOT_PIXEL_POISONING_SPIKE",
    }
)
_CRM_BLOCK_CODES = frozenset(
    {
        "CRM_DB_ATTRIBUTION_KEYS_MISSING",
        "CRM_WEBHOOK_ENDPOINT_MISSING",
        "CRM_PAYLOAD_INCOMPLETE",
        "CRM_INVALID_ACTION_SOURCE",
        "CRM_COD_PREMATURE_WEB_PURCHASE",
        "CRM_WEBHOOK_LIVE_TEST_FAILED",
        "CRM_DATA_FRESHNESS_EXPIRED",
    }
)
_EMQ_BLOCK_CODES = frozenset(
    {
        "EMQ_PURCHASE_BELOW_TARGET",
        "EMQ_LEAD_BELOW_TARGET",
        "EMQ_SERVER_IP_LEAK_INSTEAD_OF_CLIENT_IP",
        "EMQ_MANDATORY_PARAM_COVERAGE_LOW",
    }
)
_DEBUG_BLOCK_CODES = frozenset(
    {
        "DEBUG_TAB1_DEVTOOLS_FAILED",
        "DEBUG_TAB2_SGTM_FAILED",
        "DEBUG_TAB3_TEST_EVENTS_FAILED",
        "DEBUG_CROSS_TAB_EVENT_ID_MISMATCH",
        "DEBUG_CROSS_TAB_VALUE_MISMATCH",
        "DEBUG_CREDENTIAL_WHITESPACE_BUG",
        "DEBUG_PROD_TEST_CODE_LEAK",
        "DEBUG_ALLOW_LIST_DOMAIN_MISSING",
        "DEBUG_CLOUDFLARE_IP_COLLAPSE",
        "DEBUG_CONTAINERS_UNPUBLISHED",
    }
)


def _q2(val: Decimal) -> Decimal:
    return val.quantize(_Q2, rounding=ROUND_HALF_UP)


# ---------------------------------------------------------------------------
# 16.1 Safari ITP & Cookie Restoration DTOs
# ---------------------------------------------------------------------------


class SafariItpCookieInput(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    ios_safari_traffic_pct: Decimal = Field(default=Decimal("0"), ge=_ZERO, le=_HUNDRED, allow_inf_nan=False)
    consideration_window_days: int = Field(default=1, ge=0)
    hosting_provider: Literal["stape", "gcp", "manual"] = "stape"
    stape_cookie_keeper_enabled: bool = False
    cookie_extender_enabled: bool = False
    generate_fbc_if_missing: bool = False
    extend_meta_cookies: bool = False
    cookie_domain: str = "auto"
    httponly_flag: bool = False
    secure_flag: bool = False
    set_cookie_header_present: bool = False
    fbp_ttl_seconds: int = Field(default=0, ge=0)
    fbc_ttl_seconds: int = Field(default=0, ge=0)
    test_fbclid_fbp_present: bool = False
    test_fbclid_fbc_present: bool = False


class SafariItpCookieReport(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    itp_high_risk: bool
    cookie_restoration_active: bool
    httponly_and_secure_valid: bool
    ttl_180d_valid: bool
    live_fbclid_verified: bool
    findings: Tuple[str, ...] = ()
    passed: bool


# ---------------------------------------------------------------------------
# 16.2 Bot & Scraper Traffic Filtering DTOs
# ---------------------------------------------------------------------------


class BotTrafficFilterInput(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    viewcontent_spike_multiplier: Decimal = Field(default=Decimal("1.00"), ge=_ZERO, allow_inf_nan=False)
    orders_in_spike_window: int = Field(default=0, ge=0)
    estimated_bot_traffic_share_pct: Decimal = Field(default=Decimal("0"), ge=_ZERO, le=_HUNDRED, allow_inf_nan=False)
    web_js_bot_variable_configured: bool = False
    web_checks_webdriver: bool = False
    web_blocking_exception_on_pixel_ga4: bool = False
    server_ua_header_filter_enabled: bool = False
    viewcontent_delay_ms: int = Field(default=0, ge=0)
    viewcontent_scroll_trigger_enabled: bool = False
    test_bot_ua_sample: str = "Googlebot/2.1"
    test_bot_blocked_in_sgtm_preview: bool = False


class BotTrafficFilterReport(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    pixel_poisoning_detected: bool
    layer1_web_filter_valid: bool
    layer2_server_ua_valid: bool
    layer3_behavioral_valid: bool
    live_bot_block_verified: bool
    findings: Tuple[str, ...] = ()
    passed: bool


# ---------------------------------------------------------------------------
# 16.3 Asynchronous Offline & CRM Webhook Pipeline DTOs
# ---------------------------------------------------------------------------


class CrmWebhookPipelineInput(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    business_model: Literal["prepaid_ecom", "cod", "saas_subscription", "lead_crm"] = "prepaid_ecom"
    cod_return_rate_pct: Decimal = Field(default=Decimal("0"), ge=_ZERO, le=_HUNDRED, allow_inf_nan=False)
    web_fires_purchase_on_unconfirmed_cod: bool = False
    persists_fbp_fbc_ip_in_db: bool = False
    webhook_endpoint_configured: bool = False
    action_source: str = "system_generated"
    event_name: str = "Purchase"
    event_id: str = ""
    value: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    currency: str = ""
    has_email: bool = False
    has_phone: bool = False
    has_fbp: bool = False
    has_fbc: bool = False
    webhook_latency_hours: Decimal = Field(default=Decimal("1.00"), ge=_ZERO, allow_inf_nan=False)
    live_test_http_status: int = Field(default=0, ge=0)
    events_manager_server_pii_verified: bool = False


class CrmWebhookPipelineReport(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    cod_separation_valid: bool
    db_attribution_persisted: bool
    payload_complete: bool
    action_source_valid: bool
    freshness_valid: bool
    live_webhook_verified: bool
    findings: Tuple[str, ...] = ()
    passed: bool


# ---------------------------------------------------------------------------
# 16.4 Event Match Quality (EMQ) 9.0+ Engineering DTOs
# ---------------------------------------------------------------------------


class EmqEngineeringInput(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    purchase_emq: Optional[Decimal] = Field(default=None, ge=_ZERO, le=Decimal("10.00"), allow_inf_nan=False)
    lead_emq: Optional[Decimal] = Field(default=None, ge=_ZERO, le=Decimal("10.00"), allow_inf_nan=False)
    initiate_checkout_emq: Optional[Decimal] = Field(default=None, ge=_ZERO, le=Decimal("10.00"), allow_inf_nan=False)
    view_content_emq: Optional[Decimal] = Field(default=None, ge=_ZERO, le=Decimal("10.00"), allow_inf_nan=False)
    add_to_cart_emq: Optional[Decimal] = Field(default=None, ge=_ZERO, le=Decimal("10.00"), allow_inf_nan=False)
    em_coverage_pct: Decimal = Field(default=_ZERO, ge=_ZERO, le=_HUNDRED, allow_inf_nan=False)
    ph_coverage_pct: Decimal = Field(default=_ZERO, ge=_ZERO, le=_HUNDRED, allow_inf_nan=False)
    fbp_fbc_coverage_pct: Decimal = Field(default=_ZERO, ge=_ZERO, le=_HUNDRED, allow_inf_nan=False)
    client_ip_ua_coverage_pct: Decimal = Field(default=_ZERO, ge=_ZERO, le=_HUNDRED, allow_inf_nan=False)
    name_geo_zip_coverage_pct: Decimal = Field(default=_ZERO, ge=_ZERO, le=_HUNDRED, allow_inf_nan=False)
    external_id_coverage_pct: Decimal = Field(default=_ZERO, ge=_ZERO, le=_HUNDRED, allow_inf_nan=False)
    server_ip_forwarded_as_client_ip: bool = False
    persist_user_data_in_cookies: bool = False


class EmqEngineeringReport(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    purchase_emq_elite: bool
    all_mandatory_params_green: bool
    all_mandatory_params_95_plus: bool
    min_mandatory_coverage_pct: Decimal = Field(..., allow_inf_nan=False)
    real_client_ip_forwarded: bool
    upper_funnel_cookie_persistence: bool
    findings: Tuple[str, ...] = ()
    passed: bool


# ---------------------------------------------------------------------------
# 16.5 Live Network & Payload Replay Debugging (3-Tab Runbook) DTOs
# ---------------------------------------------------------------------------


class LiveThreeTabDebugInput(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    # Tab 1: Chrome DevTools
    tab1_first_party_http_status: int = Field(default=0, ge=0)
    tab1_ep_event_id: str = ""
    tab1_ep_value: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    tab1_tr_event_name: str = ""
    tab1_tr_eid: str = ""
    # Tab 2: sGTM Server Preview
    tab2_event_in_left_column: bool = False
    tab2_capi_tag_succeeded: bool = False
    tab2_outgoing_http_status: int = Field(default=0, ge=0)
    tab2_events_received: int = Field(default=0, ge=0)
    tab2_outgoing_event_id: str = ""
    tab2_outgoing_value: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    # Tab 3: Meta Test Events
    tab3_browser_and_server_received: bool = False
    tab3_second_event_deduplicated: bool = False
    tab3_parameters_complete: bool = False
    tab3_fbtrace_id_present: bool = False
    # 4 Common Hidden Bugs + Production Sign-Off
    pixel_id_raw: str = ""
    access_token_raw: str = ""
    prod_test_event_code_present: bool = False
    domain_in_traffic_allow_list: bool = True
    cloudflare_orange_cloud_ip_collapse: bool = False
    web_and_server_containers_published: bool = False


class LiveThreeTabDebugReport(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    tab1_devtools_ok: bool
    tab2_sgtm_ok: bool
    tab3_test_events_ok: bool
    cross_tab_event_id_match: bool
    cross_tab_value_match: bool
    zero_hidden_bugs: bool
    production_signed_off: bool
    findings: Tuple[str, ...] = ()
    passed: bool


# ---------------------------------------------------------------------------
# Top-Level Chapter 16 Input & Report DTOs
# ---------------------------------------------------------------------------


class Chapter16ItpBotCrmEmqInput(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_account_id: str = Field(default="act_default", min_length=1)
    safari_itp: Optional[SafariItpCookieInput] = None
    bot_filter: Optional[BotTrafficFilterInput] = None
    crm_webhook: Optional[CrmWebhookPipelineInput] = None
    emq_engineering: Optional[EmqEngineeringInput] = None
    live_three_tab_debug: Optional[LiveThreeTabDebugInput] = None


class Chapter16ItpBotCrmEmqReport(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_account_id: str
    safari_itp_report: Optional[SafariItpCookieReport] = None
    bot_filter_report: Optional[BotTrafficFilterReport] = None
    crm_webhook_report: Optional[CrmWebhookPipelineReport] = None
    emq_engineering_report: Optional[EmqEngineeringReport] = None
    live_three_tab_debug_report: Optional[LiveThreeTabDebugReport] = None
    scaling_blocked: bool = False
    priority_fix_plan: Tuple[str, ...] = ()
    warnings: Tuple[str, ...] = ()
    overall_passed: bool = True


# ---------------------------------------------------------------------------
# Chapter 16 Auditor
# ---------------------------------------------------------------------------


class Chapter16ItpBotCrmEmqAuditor:
    """Deterministic auditor for Chapter 16: Safari ITP, Bot Filtering, CRM Webhook & EMQ 9.0+."""

    def audit_safari_itp(self, inp: SafariItpCookieInput) -> SafariItpCookieReport:
        findings: List[str] = []
        itp_high_risk = (
            inp.ios_safari_traffic_pct >= _ITP_IOS_TRAFFIC_TRIGGER_PCT
            or inp.consideration_window_days > _ITP_CONSIDERATION_TRIGGER_DAYS
        )

        if inp.hosting_provider == "stape":
            restoration_active = inp.stape_cookie_keeper_enabled and (
                inp.generate_fbc_if_missing and inp.extend_meta_cookies
            )
            if not inp.stape_cookie_keeper_enabled:
                findings.append(
                    "ITP_COOKIE_KEEPER_DISABLED: Enable Stape Power-Ups > Cookie Keeper "
                    "to prevent Safari ITP 24h-7d JS cookie deletion."
                )
            if not (inp.generate_fbc_if_missing and inp.extend_meta_cookies):
                findings.append(
                    "ITP_COOKIE_KEEPER_DISABLED: Enable 'Generate _fbc cookie if missing' and "
                    "'Extend Meta cookies' inside Stape Meta CAPI tag."
                )
        else:
            restoration_active = inp.cookie_extender_enabled
            if not inp.cookie_extender_enabled:
                findings.append(
                    "ITP_COOKIE_KEEPER_DISABLED: Install sGTM Gallery Cookie Extender / Cookie Monster "
                    "for manual/GCP sGTM container."
                )

        if not inp.httponly_flag:
            findings.append(
                "ITP_MISSING_HTTPONLY_SERVER_COOKIE: _fbp/_fbc must be written via Server-Set "
                "HttpOnly Set-Cookie header so Safari preserves them for 180 days."
            )
        if not inp.secure_flag:
            findings.append(
                "ITP_INSECURE_COOKIE_FLAG: Server-set _fbp/_fbc cookies must enable Secure flag."
            )
        if not inp.set_cookie_header_present:
            findings.append(
                "ITP_SET_COOKIE_HEADER_MISSING: Network Response Headers missing Set-Cookie "
                "from first-party server."
            )

        min_ttl = min(inp.fbp_ttl_seconds, inp.fbc_ttl_seconds)
        ttl_180d_valid = min_ttl >= _ITP_REQUIRED_TTL_SECONDS
        if not ttl_180d_valid:
            findings.append(
                f"ITP_COOKIE_TTL_UNDER_180_DAYS: _fbp ttl={inp.fbp_ttl_seconds}s, "
                f"_fbc ttl={inp.fbc_ttl_seconds}s; both must be >= {_ITP_REQUIRED_TTL_SECONDS}s (180 days)."
            )

        domain_clean = inp.cookie_domain.strip().lower()
        if not domain_clean:
            findings.append(
                "ITP_INVALID_COOKIE_DOMAIN: Set Cookie Domain to 'auto' or root first-party domain."
            )

        live_fbclid_verified = inp.test_fbclid_fbp_present and inp.test_fbclid_fbc_present
        if not live_fbclid_verified:
            findings.append(
                "ITP_FBC_MISSING_AFTER_FBCLID: Live ?fbclid=TEST_ITP_180 check failed to persist "
                "both _fbp and _fbc cookies."
            )

        return SafariItpCookieReport(
            itp_high_risk=itp_high_risk,
            cookie_restoration_active=restoration_active,
            httponly_and_secure_valid=inp.httponly_flag and inp.secure_flag,
            ttl_180d_valid=ttl_180d_valid,
            live_fbclid_verified=live_fbclid_verified,
            findings=tuple(findings),
            passed=len(findings) == 0,
        )

    def audit_bot_filter(self, inp: BotTrafficFilterInput) -> BotTrafficFilterReport:
        findings: List[str] = []
        pixel_poisoning_detected = (
            (
                inp.viewcontent_spike_multiplier >= _BOT_VIEWCONTENT_SPIKE_MULTIPLIER
                and inp.orders_in_spike_window == 0
            )
            or inp.estimated_bot_traffic_share_pct > _BOT_MAX_HEALTHY_TRAFFIC_SHARE_PCT
        )
        if pixel_poisoning_detected:
            findings.append(
                f"BOT_PIXEL_POISONING_SPIKE: ViewContent spike={_q2(inp.viewcontent_spike_multiplier)}x "
                f"(orders={inp.orders_in_spike_window}, bot_share={_q2(inp.estimated_bot_traffic_share_pct)}%) "
                "indicates IVT signal pollution."
            )

        if not inp.web_checks_webdriver:
            findings.append(
                "BOT_WEBDRIVER_CHECK_MISSING: Custom JS variable 'JS - Is Bot Traffic' must check "
                "navigator.webdriver === true and bot/headless UA patterns."
            )

        layer1_ok = (
            inp.web_js_bot_variable_configured
            and inp.web_checks_webdriver
            and inp.web_blocking_exception_on_pixel_ga4
        )
        if not (inp.web_js_bot_variable_configured and inp.web_blocking_exception_on_pixel_ga4):
            findings.append(
                "BOT_WEB_CONTAINER_EXCEPTION_MISSING: Attach 'Blocking - Bot Traffic' trigger "
                "as Exception on both Meta Pixel and GA4 tags in Web GTM."
            )

        layer2_ok = inp.server_ua_header_filter_enabled
        if not layer2_ok:
            findings.append(
                "BOT_SERVER_UA_FILTER_MISSING: Block Meta CAPI tag in sGTM when Request Header "
                "User-Agent matches bot/crawl/spider/headless/curl/wget/python/postman."
            )

        layer3_ok = (
            inp.viewcontent_delay_ms >= _MIN_VIEWCONTENT_DELAY_MS
            or inp.viewcontent_scroll_trigger_enabled
        )
        if not layer3_ok:
            findings.append(
                "BOT_BEHAVIORAL_TRIGGER_MISSING: Add 1-2s delay (>=1000ms) or scroll trigger "
                "on ViewContent to drop simple scraper bots."
            )

        ua_is_bot = bool(_BOT_UA_PATTERN.search(inp.test_bot_ua_sample.strip()))
        live_ok = ua_is_bot and inp.test_bot_blocked_in_sgtm_preview
        if not live_ok:
            findings.append(
                "BOT_LIVE_TEST_NOT_BLOCKED: Verify Googlebot/2.1 or curl in sGTM Preview shows "
                "Meta CAPI Tag 'Not Fired (Blocked by Exception)'."
            )

        return BotTrafficFilterReport(
            pixel_poisoning_detected=pixel_poisoning_detected,
            layer1_web_filter_valid=layer1_ok,
            layer2_server_ua_valid=layer2_ok,
            layer3_behavioral_valid=layer3_ok,
            live_bot_block_verified=live_ok,
            findings=tuple(findings),
            passed=len(findings) == 0,
        )

    def audit_crm_webhook(self, inp: CrmWebhookPipelineInput) -> CrmWebhookPipelineReport:
        findings: List[str] = []

        cod_mode = (
            inp.business_model == "cod"
            or inp.cod_return_rate_pct >= _COD_RETURN_TRIGGER_PCT
        )
        cod_separation_valid = not (cod_mode and inp.web_fires_purchase_on_unconfirmed_cod)
        if not cod_separation_valid:
            findings.append(
                "CRM_COD_PREMATURE_WEB_PURCHASE: High-return/COD business must fire OrderPlaced "
                "on website and dispatch Purchase strictly via confirmed CRM Webhook."
            )

        if not inp.persists_fbp_fbc_ip_in_db:
            findings.append(
                "CRM_DB_ATTRIBUTION_KEYS_MISSING: Save _fbp, _fbc, and client_ip_address into "
                "order/DB attributes at checkout creation."
            )

        if not inp.webhook_endpoint_configured:
            findings.append(
                "CRM_WEBHOOK_ENDPOINT_MISSING: Configure sGTM Data Client or Stape Webhook URL "
                "for asynchronous S2S dispatch."
            )

        action_source_clean = inp.action_source.strip().lower()
        action_source_valid = action_source_clean == "system_generated"
        if not action_source_valid:
            findings.append(
                f"CRM_INVALID_ACTION_SOURCE: Offline/CRM webhook action_source={inp.action_source!r} "
                "must be 'system_generated'."
            )

        missing_fields: List[str] = []
        if not inp.event_name.strip():
            missing_fields.append("event_name")
        if not inp.event_id.strip():
            missing_fields.append("event_id")
        if inp.value <= _ZERO:
            missing_fields.append("value>0")
        if not _ISO_CURRENCY_RE.match(inp.currency):
            missing_fields.append("currency(3-char uppercase ISO)")
        if not inp.has_email:
            missing_fields.append("email")
        if not inp.has_phone:
            missing_fields.append("phone")
        if not inp.has_fbp:
            missing_fields.append("fbp")
        if not inp.has_fbc:
            missing_fields.append("fbc")

        payload_complete = len(missing_fields) == 0
        if not payload_complete:
            findings.append(
                f"CRM_PAYLOAD_INCOMPLETE: Webhook payload missing required fields: "
                f"{', '.join(missing_fields)}."
            )

        freshness_valid = inp.webhook_latency_hours <= _MAX_WEBHOOK_FRESHNESS_HOURS
        if not freshness_valid:
            findings.append(
                f"CRM_DATA_FRESHNESS_EXPIRED: Webhook latency={_q2(inp.webhook_latency_hours)}h "
                f"exceeds Meta 7-day ({_MAX_WEBHOOK_FRESHNESS_HOURS}h) freshness window."
            )

        live_ok = inp.live_test_http_status == 200 and inp.events_manager_server_pii_verified
        if not live_ok:
            findings.append(
                f"CRM_WEBHOOK_LIVE_TEST_FAILED: Live test HTTP={inp.live_test_http_status}, "
                f"events_manager_server_pii_verified={inp.events_manager_server_pii_verified}; "
                "must return 200 OK with fbp/fbc/em/ph in Events Manager Server source."
            )

        return CrmWebhookPipelineReport(
            cod_separation_valid=cod_separation_valid,
            db_attribution_persisted=inp.persists_fbp_fbc_ip_in_db,
            payload_complete=payload_complete,
            action_source_valid=action_source_valid,
            freshness_valid=freshness_valid,
            live_webhook_verified=live_ok,
            findings=tuple(findings),
            passed=len(findings) == 0,
        )

    def audit_emq_engineering(self, inp: EmqEngineeringInput) -> EmqEngineeringReport:
        findings: List[str] = []

        if inp.purchase_emq is not None and inp.purchase_emq < _EMQ_PURCHASE_MIN:
            findings.append(
                f"EMQ_PURCHASE_BELOW_TARGET: Purchase EMQ={_q2(inp.purchase_emq)} < {_EMQ_PURCHASE_MIN} "
                "(target 8.5-9.5+)."
            )
        if inp.lead_emq is not None and inp.lead_emq < _EMQ_LEAD_MIN:
            findings.append(
                f"EMQ_LEAD_BELOW_TARGET: Lead EMQ={_q2(inp.lead_emq)} < {_EMQ_LEAD_MIN}."
            )
        if inp.initiate_checkout_emq is not None and inp.initiate_checkout_emq < _EMQ_IC_MIN:
            findings.append(
                f"EMQ_INITIATE_CHECKOUT_BELOW_TARGET: InitiateCheckout EMQ="
                f"{_q2(inp.initiate_checkout_emq)} < {_EMQ_IC_MIN}."
            )
        if inp.view_content_emq is not None and inp.view_content_emq < _EMQ_UPPER_FUNNEL_MIN:
            findings.append(
                f"EMQ_MID_FUNNEL_BELOW_TARGET: ViewContent EMQ={_q2(inp.view_content_emq)} < {_EMQ_UPPER_FUNNEL_MIN}."
            )
        if inp.add_to_cart_emq is not None and inp.add_to_cart_emq < _EMQ_UPPER_FUNNEL_MIN:
            findings.append(
                f"EMQ_MID_FUNNEL_BELOW_TARGET: AddToCart EMQ={_q2(inp.add_to_cart_emq)} < {_EMQ_UPPER_FUNNEL_MIN}."
            )

        if inp.server_ip_forwarded_as_client_ip:
            findings.append(
                "EMQ_SERVER_IP_LEAK_INSTEAD_OF_CLIENT_IP: CAPI is forwarding server IP instead "
                "of real client_ip_address; fix X-Forwarded-For / real IP extraction."
            )

        param_map: Dict[str, Decimal] = {
            "em": inp.em_coverage_pct,
            "ph": inp.ph_coverage_pct,
            "fbp_fbc": inp.fbp_fbc_coverage_pct,
            "client_ip_and_ua": inp.client_ip_ua_coverage_pct,
            "name_geo_zip": inp.name_geo_zip_coverage_pct,
            "external_id": inp.external_id_coverage_pct,
        }
        min_cov = min(param_map[k] for k in _MANDATORY_PURCHASE_PARAMS)
        low_green = [
            f"{k}={_q2(param_map[k])}%"
            for k in _MANDATORY_PURCHASE_PARAMS
            if param_map[k] < _PARAM_COVERAGE_GREEN_MIN_PCT
        ]
        below_95 = [
            f"{k}={_q2(param_map[k])}%"
            for k in _MANDATORY_PURCHASE_PARAMS
            if param_map[k] < _PARAM_COVERAGE_TARGET_PCT
        ]

        all_green = len(low_green) == 0
        all_95_plus = len(below_95) == 0
        if not all_green:
            findings.append(
                f"EMQ_MANDATORY_PARAM_COVERAGE_LOW: Mandatory Purchase params below 90% green "
                f"threshold: {', '.join(low_green)}."
            )
        elif not all_95_plus:
            findings.append(
                f"EMQ_MANDATORY_PARAM_BELOW_95: Mandatory Purchase params below 95% target: "
                f"{', '.join(below_95)}."
            )

        if not inp.persist_user_data_in_cookies:
            findings.append(
                "EMQ_USER_DATA_COOKIE_PERSISTENCE_MISSING: Enable first-party cookie / Stape "
                "'Store user data in cookies' so ViewContent & AddToCart inherit em/ph."
            )

        return EmqEngineeringReport(
            purchase_emq_elite=(
                inp.purchase_emq is not None and inp.purchase_emq >= _EMQ_PURCHASE_IDEAL
            ),
            all_mandatory_params_green=all_green,
            all_mandatory_params_95_plus=all_95_plus,
            min_mandatory_coverage_pct=_q2(min_cov),
            real_client_ip_forwarded=not inp.server_ip_forwarded_as_client_ip,
            upper_funnel_cookie_persistence=inp.persist_user_data_in_cookies,
            findings=tuple(findings),
            passed=len(findings) == 0,
        )

    def audit_three_tab_debug(self, inp: LiveThreeTabDebugInput) -> LiveThreeTabDebugReport:
        findings: List[str] = []

        # Tab 1: Chrome DevTools
        t1_eid = inp.tab1_ep_event_id
        t1_tr_eid = inp.tab1_tr_eid
        tab1_ok = (
            inp.tab1_first_party_http_status == 200
            and bool(t1_eid.strip())
            and inp.tab1_ep_value > _ZERO
            and inp.tab1_tr_event_name.strip() == "Purchase"
            and t1_tr_eid == t1_eid
        )
        if not tab1_ok:
            findings.append(
                "DEBUG_TAB1_DEVTOOLS_FAILED: Verify Chrome DevTools first-party endpoint returns 200, "
                "ep.event_id & ep.value > 0, and facebook.com/tr ev=Purchase with matching eid."
            )

        # Tab 2: sGTM Server Preview
        t2_eid = inp.tab2_outgoing_event_id
        tab2_ok = (
            inp.tab2_event_in_left_column
            and inp.tab2_capi_tag_succeeded
            and inp.tab2_outgoing_http_status == 200
            and inp.tab2_events_received >= 1
            and bool(t2_eid.strip())
        )
        if not tab2_ok:
            findings.append(
                "DEBUG_TAB2_SGTM_FAILED: Verify sGTM Server Preview shows event in left column, "
                "Meta CAPI Tag Succeeded, and outgoing graph.facebook.com 200 OK (events_received>=1)."
            )

        # Tab 3: Meta Test Events
        tab3_ok = (
            inp.tab3_browser_and_server_received
            and inp.tab3_second_event_deduplicated
            and inp.tab3_parameters_complete
            and inp.tab3_fbtrace_id_present
        )
        if not tab3_ok:
            findings.append(
                "DEBUG_TAB3_TEST_EVENTS_FAILED: Verify Meta Test Events shows both Browser & Server "
                "events, second event Deduplicated, complete parameters, and fbtrace_id."
            )

        # Cross-tab event_id & value parity (strict case-sensitive & whitespace-exact match)
        cross_eid_match = bool(t1_eid.strip()) and t1_eid == t1_tr_eid == t2_eid
        if not cross_eid_match:
            findings.append(
                f"DEBUG_CROSS_TAB_EVENT_ID_MISMATCH: Tab1 ep.event_id={t1_eid!r}, "
                f"tr.eid={t1_tr_eid!r}, Tab2 outgoing event_id={t2_eid!r} must match exactly (case & whitespace)."
            )

        cross_val_match = inp.tab1_ep_value > _ZERO and _q2(inp.tab1_ep_value) == _q2(inp.tab2_outgoing_value)
        if not cross_val_match:
            findings.append(
                f"DEBUG_CROSS_TAB_VALUE_MISMATCH: Tab1 value={_q2(inp.tab1_ep_value)} vs "
                f"Tab2 outgoing value={_q2(inp.tab2_outgoing_value)}."
            )

        # 4 Common Hidden Bugs
        hidden_bug = False
        if any(ch.isspace() for ch in inp.pixel_id_raw) or any(
            ch.isspace() for ch in inp.access_token_raw
        ):
            hidden_bug = True
            findings.append(
                "DEBUG_CREDENTIAL_WHITESPACE_BUG: Whitespace/newline detected in "
                "Pixel ID or CAPI Access Token."
            )
        if inp.prod_test_event_code_present:
            hidden_bug = True
            findings.append(
                "DEBUG_PROD_TEST_CODE_LEAK: Remove test_event_code from live production CAPI payloads."
            )
        if not inp.domain_in_traffic_allow_list:
            hidden_bug = True
            findings.append(
                "DEBUG_ALLOW_LIST_DOMAIN_MISSING: Add production domain to Meta Events Manager "
                "Traffic Permissions Allow List."
            )
        if inp.cloudflare_orange_cloud_ip_collapse:
            hidden_bug = True
            findings.append(
                "DEBUG_CLOUDFLARE_IP_COLLAPSE: Disable Cloudflare Orange Cloud proxy on tracking "
                "subdomain (set DNS-only) so real user IPs are preserved."
            )

        if not inp.web_and_server_containers_published:
            findings.append(
                "DEBUG_CONTAINERS_UNPUBLISHED: Publish both Web and Server GTM containers for final sign-off."
            )

        prod_signed_off = (
            tab1_ok
            and tab2_ok
            and tab3_ok
            and cross_eid_match
            and cross_val_match
            and not hidden_bug
            and inp.web_and_server_containers_published
        )

        return LiveThreeTabDebugReport(
            tab1_devtools_ok=tab1_ok,
            tab2_sgtm_ok=tab2_ok,
            tab3_test_events_ok=tab3_ok,
            cross_tab_event_id_match=cross_eid_match,
            cross_tab_value_match=cross_val_match,
            zero_hidden_bugs=not hidden_bug,
            production_signed_off=prod_signed_off,
            findings=tuple(findings),
            passed=len(findings) == 0,
        )

    def audit(self, inp: Chapter16ItpBotCrmEmqInput) -> Chapter16ItpBotCrmEmqReport:
        return self.run_audit(inp)

    def run_audit(self, inp: Chapter16ItpBotCrmEmqInput) -> Chapter16ItpBotCrmEmqReport:
        fix_plan: List[str] = []
        warnings: List[str] = []
        scaling_blocked = False

        itp_report = None
        if inp.safari_itp is not None:
            itp_report = self.audit_safari_itp(inp.safari_itp)
            fix_plan.extend(itp_report.findings)
            if any(f.split(":", 1)[0] in _ITP_BLOCK_CODES for f in itp_report.findings):
                scaling_blocked = True

        bot_report = None
        if inp.bot_filter is not None:
            bot_report = self.audit_bot_filter(inp.bot_filter)
            fix_plan.extend(bot_report.findings)
            if any(f.split(":", 1)[0] in _BOT_BLOCK_CODES for f in bot_report.findings):
                scaling_blocked = True

        crm_report = None
        if inp.crm_webhook is not None:
            crm_report = self.audit_crm_webhook(inp.crm_webhook)
            fix_plan.extend(crm_report.findings)
            if any(f.split(":", 1)[0] in _CRM_BLOCK_CODES for f in crm_report.findings):
                scaling_blocked = True

        emq_report = None
        if inp.emq_engineering is not None:
            emq_report = self.audit_emq_engineering(inp.emq_engineering)
            fix_plan.extend(emq_report.findings)
            if any(f.split(":", 1)[0] in _EMQ_BLOCK_CODES for f in emq_report.findings):
                scaling_blocked = True

        debug_report = None
        if inp.live_three_tab_debug is not None:
            debug_report = self.audit_three_tab_debug(inp.live_three_tab_debug)
            fix_plan.extend(debug_report.findings)
            if any(f.split(":", 1)[0] in _DEBUG_BLOCK_CODES for f in debug_report.findings):
                scaling_blocked = True

        if all(
            r is None
            for r in (itp_report, bot_report, crm_report, emq_report, debug_report)
        ):
            warnings.append(
                "No Chapter 16 ITP / Bot / CRM Webhook / EMQ telemetry provided; audit skipped."
            )

        return Chapter16ItpBotCrmEmqReport(
            ad_account_id=inp.ad_account_id,
            safari_itp_report=itp_report,
            bot_filter_report=bot_report,
            crm_webhook_report=crm_report,
            emq_engineering_report=emq_report,
            live_three_tab_debug_report=debug_report,
            scaling_blocked=scaling_blocked,
            priority_fix_plan=tuple(fix_plan),
            warnings=tuple(warnings),
            overall_passed=len(fix_plan) == 0,
        )
