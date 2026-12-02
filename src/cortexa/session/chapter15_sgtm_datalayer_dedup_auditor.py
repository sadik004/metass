"""Chapter 15: Server-Side Tracking Part 1 — sGTM Infrastructure, DataLayer Schema & 100% Deduplication.

Implements Master Meta Ads Engineering Handbook Chapter 15 (Sections 15.1 - 15.5):
- 15.1 Stape.io vs Google Cloud Run (GCP) & Custom Subdomain CNAME Setup (First-Party
       Context, zero gtm/track ad-blocker keywords, Cloudflare DNS-only, SSL & /healthy)
- 15.2 Clean DataLayer Schema Design (ecommerce: null reset, pure numeric value,
       3-char ISO currency, catalog-aligned items, user_data without undefined fields)
- 15.3 PII Normalization & SHA-256 Hashing (canonical em/ph/fn/ln/ct/zp/country
       normalization, Double-Hashing Bug detection, outgoing CAPI hash verification)
- 15.4 100% Event Deduplication (event_name + event_id key pair, deterministic
       transaction_id for Purchase, PascalCase mapping, 48h coverage >= 95%)
- 15.5 Server-Side Tag Firing & Payload Validation (sGTM Preview 4-tab check:
       Requests, Tags, Event Data, Outgoing graph.facebook.com 200 OK & zero prod
       test_event_code)

Strict engineering invariants:
- Pure Decimal arithmetic (allow_inf_nan=False, ROUND_HALF_UP), zero binary float.
- Pydantic v2 DTOs with ConfigDict(extra="ignore", frozen=True).
- O(1) lookup sets/dicts; zero quadratic scans; zero silent exception masking.
"""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
import hashlib
import re
from typing import Dict, List, Literal, Optional, Tuple
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field


_ZERO = Decimal("0")
_Q2 = Decimal("0.01")
_HUNDRED = Decimal("100")

_MIN_EMQ_SCORE = Decimal("7.5")
_MIN_HEALTHY_DEDUP_PCT = Decimal("80.00")
_TARGET_DEDUP_PCT = Decimal("95.00")
_CLOUD_RUN_OVERPROVISION_COST_USD = Decimal("100.00")
_CLOUD_RUN_LOW_TRAFFIC_THRESHOLD = 100_000

_THIRD_PARTY_HOST_SUFFIXES = frozenset(
    {
        "stape.io",
        "stape.net",
        "run.app",
        "appspot.com",
        "herokuapp.com",
        "googletagmanager.com",
    }
)
_ADBLOCKER_SUBDOMAIN_KEYWORDS = ("gtm", "track")
_SHA256_HEX_RE = re.compile(r"^[0-9a-f]{64}$")
_NON_DIGIT_RE = re.compile(r"\D+")
_NAME_STRIP_RE = re.compile(r"[\s.\-]+")
_CITY_STRIP_RE = re.compile(r"[\s.,\-_]+")
_ZIP_STRIP_RE = re.compile(r"[\s\-]+")

_CANONICAL_PASCAL_EVENTS = frozenset(
    {
        "PageView",
        "ViewContent",
        "AddToCart",
        "InitiateCheckout",
        "AddPaymentInfo",
        "Purchase",
        "Lead",
        "CompleteRegistration",
        "Search",
        "Subscribe",
    }
)
_ECOM_ITEMS_REQUIRED_EVENTS = frozenset(
    {
        "view_content",
        "viewcontent",
        "add_to_cart",
        "addtocart",
        "initiate_checkout",
        "initiatecheckout",
        "purchase",
    }
)

_MARKET_REGION_MAP: Dict[str, Tuple[str, ...]] = {
    "bd": ("asia-southeast", "singapore", "sg"),
    "sg": ("asia-southeast", "singapore", "sg"),
    "apac": ("asia-southeast", "singapore", "asia-east", "tokyo"),
    "eu": ("europe", "frankfurt", "london", "eu-"),
    "uk": ("europe", "london", "frankfurt", "eu-"),
    "us": ("us-east", "us-central", "us-west", "us"),
}

_COUNTRY_NAME_TO_ISO: Dict[str, str] = {
    "bangladesh": "bd",
    "united states": "us",
    "usa": "us",
    "united kingdom": "gb",
    "uk": "gb",
    "india": "in",
    "singapore": "sg",
    "canada": "ca",
    "australia": "au",
    "germany": "de",
}

_INFRA_BLOCK_CODES = frozenset(
    {
        "INFRA_THIRD_PARTY_DOMAIN_LEAK",
        "INFRA_ADBLOCKER_SUBDOMAIN_KEYWORD",
        "INFRA_CLOUDFLARE_PROXY_ENABLED",
        "INFRA_HEALTH_CHECK_FAILED",
    }
)
_DATALAYER_BLOCK_CODES = frozenset(
    {
        "DATALAYER_NON_NUMERIC_VALUE",
        "DATALAYER_INVALID_CURRENCY_CODE",
        "DATALAYER_MISSING_CONTENT_IDS",
        "DATALAYER_CATALOG_ID_MISMATCH",
        "DATALAYER_USER_DATA_UNDEFINED_OR_MISSING",
        "DATALAYER_MISSING_EVENT_ID",
        "DATALAYER_INVALID_CONTENT_TYPE",
    }
)
_PII_BLOCK_CODES = frozenset(
    {
        "PII_DOUBLE_HASHING_BUG",
        "PII_UNHASHED_OUTGOING_CAPI",
    }
)
_DEDUP_BLOCK_CODES = frozenset(
    {
        "DEDUP_EVENT_ID_MISMATCH",
        "DEDUP_EVENT_NAME_MISMATCH_OR_CASE",
        "DEDUP_PURCHASE_NON_DETERMINISTIC_ID",
        "DEDUP_DOUBLE_COUNTING_DETECTED",
        "DEDUP_CRITICAL_LOW_COVERAGE",
    }
)
_PREVIEW_BLOCK_CODES = frozenset(
    {
        "PREVIEW_REQUEST_NOT_CLAIMED",
        "PREVIEW_CAPI_TAG_FAILED",
        "PREVIEW_INCOMPLETE_EVENT_DATA",
        "PREVIEW_OUTGOING_HTTP_ERROR",
        "PREVIEW_PROD_TEST_EVENT_CODE_LEAK",
        "PREVIEW_CONTAINERS_UNPUBLISHED",
    }
)


def _q2(val: Decimal) -> Decimal:
    return val.quantize(_Q2, rounding=ROUND_HALF_UP)


def _sha256(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _is_sha256_hex(value: Optional[str]) -> bool:
    if not value:
        return False
    return bool(_SHA256_HEX_RE.match(value.strip().lower()))


# ---------------------------------------------------------------------------
# 15.1 Stape.io vs Google Cloud Run & Custom Subdomain CNAME
# ---------------------------------------------------------------------------


class SgtmInfraCnameInput(BaseModel):
    """Input telemetry for 15.1 sGTM Hosting & Custom Subdomain CNAME audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    hosting_provider: Literal["stape", "cloud_run", "unknown"] = "stape"
    monthly_traffic_requests: int = Field(default=50000, ge=0)
    monthly_infra_cost_usd: Decimal = Field(
        default=Decimal("20.00"), ge=_ZERO, allow_inf_nan=False
    )
    server_container_url: str = "https://metrics.example.com"
    root_domain: str = "example.com"
    cloudflare_proxied: bool = False
    ssl_valid: bool = True
    health_check_status_code: int = Field(default=200, ge=0)
    health_check_body: str = "ok"
    cookie_keeper_enabled: bool = True
    custom_loader_enabled: bool = True
    target_market_region: str = "bd"
    server_region: str = "asia-southeast1"
    cloud_run_min_instances: Optional[int] = Field(default=None, ge=0)


class SgtmInfraCnameReport(BaseModel):
    """Report for 15.1 sGTM Hosting & Custom Subdomain CNAME audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    hosting_provider: str
    server_host: str
    is_first_party_context: bool
    adblocker_safe_subdomain: bool
    dns_only_verified: bool
    health_check_ok: bool
    recommended_provider: str
    findings: Tuple[str, ...]
    passed: bool


# ---------------------------------------------------------------------------
# 15.2 Clean DataLayer Schema Design
# ---------------------------------------------------------------------------


class DataLayerItemDTO(BaseModel):
    """Single item inside GA4/Meta ecommerce DataLayer items array."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    item_id: str = ""
    item_name: str = ""
    price: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    quantity: int = Field(default=1, ge=0)
    matches_catalog_id: bool = True


class DataLayerSchemaInput(BaseModel):
    """Input telemetry for 15.2 DataLayer schema & catalog parameter audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    event_name: str = "purchase"
    ecommerce_reset_before_push: bool = True
    event_id: Optional[str] = "ORD_98452"
    transaction_id: Optional[str] = "ORD_98452"
    value: Optional[Decimal] = Field(default=Decimal("2450.00"), allow_inf_nan=False)
    value_is_numeric: bool = True
    currency: str = "BDT"
    content_type: Literal["product", "product_group", ""] = "product"
    items: Tuple[DataLayerItemDTO, ...] = ()
    user_logged_in: bool = False
    user_data: Dict[str, Optional[str]] = Field(default_factory=dict)


class DataLayerSchemaReport(BaseModel):
    """Report for 15.2 DataLayer schema audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    event_name: str
    items_count: int
    catalog_match_ok: bool
    user_data_clean: bool
    findings: Tuple[str, ...]
    passed: bool


# ---------------------------------------------------------------------------
# 15.3 PII Normalization & SHA-256 Hashing
# ---------------------------------------------------------------------------


class PiiNormalizationInput(BaseModel):
    """Input telemetry for 15.3 PII normalization & SHA-256 hashing audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    email: Optional[str] = None
    phone: Optional[str] = None
    default_country_calling_code: str = "880"
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    city: Optional[str] = None
    postal_code: Optional[str] = None
    country: Optional[str] = None
    datalayer_sends_prehashed_pii: bool = False
    sgtm_capi_hashes_pii: bool = True
    outgoing_capi_em_is_sha256: bool = True
    outgoing_capi_ph_is_sha256: bool = True
    emq_score: Decimal = Field(
        default=Decimal("8.5"), ge=_ZERO, le=Decimal("10.0"), allow_inf_nan=False
    )
    diagnostics_errors: Tuple[str, ...] = ()


class PiiNormalizationReport(BaseModel):
    """Report for 15.3 PII normalization & SHA-256 hashing audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    normalized_fields: Dict[str, str]
    sha256_hashes: Dict[str, str]
    double_hashing_detected: bool
    emq_score: Decimal
    findings: Tuple[str, ...]
    passed: bool


# ---------------------------------------------------------------------------
# 15.4 100% Event Deduplication (event_id Architecture)
# ---------------------------------------------------------------------------


class EventDedupInput(BaseModel):
    """Input telemetry for 15.4 Browser + Server 100% Event Deduplication audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    event_name_web: str = "Purchase"
    event_name_server: str = "Purchase"
    web_event_id: str = "ORD_98452"
    server_event_id: str = "ORD_98452"
    transaction_id: Optional[str] = "ORD_98452"
    browser_events_48h: int = Field(default=100, ge=0)
    server_events_48h: int = Field(default=100, ge=0)
    deduplicated_events_48h: int = Field(default=98, ge=0)
    event_id_coverage_pct: Decimal = Field(
        default=Decimal("98.00"), ge=_ZERO, le=_HUNDRED, allow_inf_nan=False
    )


class EventDedupReport(BaseModel):
    """Report for 15.4 Event Deduplication audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    dedup_key_pair_matched: bool
    pascal_case_valid: bool
    realized_dedup_rate_pct: Decimal
    event_id_coverage_pct: Decimal
    findings: Tuple[str, ...]
    passed: bool


# ---------------------------------------------------------------------------
# 15.5 Server-Side Tag Firing & Payload Validation
# ---------------------------------------------------------------------------


class SgtmPreviewValidationInput(BaseModel):
    """Input telemetry for 15.5 sGTM Preview 4-tab & production sign-off audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    incoming_request_claimed_by: str = "GA4"
    meta_capi_tag_status: Literal["Succeeded", "Failed", "NotFired"] = "Succeeded"
    event_data_has_event_id: bool = True
    event_data_has_value_currency: bool = True
    event_data_has_items: bool = True
    event_data_has_user_data: bool = True
    event_data_has_ip_ua: bool = True
    outgoing_http_status: int = Field(default=200, ge=0)
    outgoing_events_received: int = Field(default=1, ge=0)
    outgoing_fbtrace_id: str = "fbtrace_sample"
    outgoing_error_message: str = ""
    test_event_code_present: bool = False
    web_container_published: bool = True
    server_container_published: bool = True


class SgtmPreviewValidationReport(BaseModel):
    """Report for 15.5 sGTM Preview 4-tab & production sign-off audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    request_claimed: bool
    capi_tag_succeeded: bool
    event_data_complete: bool
    outgoing_200_ok: bool
    production_ready: bool
    findings: Tuple[str, ...]
    passed: bool


# ---------------------------------------------------------------------------
# Unified Chapter 15 Input & Report
# ---------------------------------------------------------------------------


class Chapter15SgtmDatalayerDedupInput(BaseModel):
    """Unified Chapter 15 telemetry container."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_account_id: str = "act_default"
    sgtm_infra: Optional[SgtmInfraCnameInput] = None
    datalayer_schema: Optional[DataLayerSchemaInput] = None
    pii_normalization: Optional[PiiNormalizationInput] = None
    event_dedup: Optional[EventDedupInput] = None
    sgtm_preview: Optional[SgtmPreviewValidationInput] = None


class Chapter15SgtmDatalayerDedupReport(BaseModel):
    """Unified Chapter 15 audit report."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_account_id: str
    sgtm_infra_report: Optional[SgtmInfraCnameReport] = None
    datalayer_schema_report: Optional[DataLayerSchemaReport] = None
    pii_normalization_report: Optional[PiiNormalizationReport] = None
    event_dedup_report: Optional[EventDedupReport] = None
    sgtm_preview_report: Optional[SgtmPreviewValidationReport] = None
    scaling_blocked: bool
    priority_fix_plan: Tuple[str, ...]
    warnings: Tuple[str, ...]
    overall_passed: bool


# ---------------------------------------------------------------------------
# Auditor Implementation
# ---------------------------------------------------------------------------


class Chapter15SgtmDatalayerDedupAuditor:
    """Stateless auditor for Meta Ads Handbook Chapter 15 (Sections 15.1 - 15.5)."""

    def audit_sgtm_infra(self, inp: SgtmInfraCnameInput) -> SgtmInfraCnameReport:
        findings: List[str] = []

        raw_url = inp.server_container_url.strip()
        if raw_url and "://" not in raw_url:
            raw_url = f"https://{raw_url}"
        parsed = urlsplit(raw_url)
        host = (parsed.hostname or raw_url).lower().rstrip(".")
        root = inp.root_domain.strip().lower().lstrip(".")

        is_third_party = any(
            host == suffix or host.endswith(f".{suffix}")
            for suffix in _THIRD_PARTY_HOST_SUFFIXES
        )
        is_subdomain_of_root = bool(root) and host.endswith(f".{root}") and host != root
        is_first_party = (not is_third_party) and is_subdomain_of_root

        if not is_first_party:
            findings.append(
                f"INFRA_THIRD_PARTY_DOMAIN_LEAK: server_container_url host '{host}' is not a "
                f"first-party subdomain of '{root}' (e.g. metrics.{root}); Safari ITP & ad-blockers will block cookies."
            )

        subdomain_part = host[: -(len(root) + 1)] if is_subdomain_of_root else host
        adblocker_safe = not any(kw in subdomain_part for kw in _ADBLOCKER_SUBDOMAIN_KEYWORDS)
        if not adblocker_safe:
            findings.append(
                f"INFRA_ADBLOCKER_SUBDOMAIN_KEYWORD: Subdomain '{subdomain_part}' contains 'gtm' or 'track'; "
                "rename to neutral subdomain such as metrics.<domain>."
            )

        if inp.cloudflare_proxied:
            findings.append(
                "INFRA_CLOUDFLARE_PROXY_ENABLED: Disable Cloudflare orange-cloud Proxy and set DNS Only (grey cloud) for sGTM CNAME."
            )

        health_ok = (
            inp.ssl_valid
            and inp.health_check_status_code == 200
            and "ok" in inp.health_check_body.strip().lower()
        )
        if not health_ok:
            findings.append(
                f"INFRA_HEALTH_CHECK_FAILED: SSL valid={inp.ssl_valid}, /healthy status={inp.health_check_status_code}, "
                f"body={inp.health_check_body!r}; expected valid SSL + HTTP 200 'ok'."
            )

        if inp.hosting_provider == "stape":
            if not inp.cookie_keeper_enabled or not inp.custom_loader_enabled:
                findings.append(
                    "INFRA_STAPE_POWERUP_MISSING: Enable both Stape Cookie Keeper (Safari ITP) and Custom Loader (ad-blocker bypass)."
                )
        elif inp.hosting_provider == "cloud_run":
            if inp.cloud_run_min_instances is not None and inp.cloud_run_min_instances < 1:
                findings.append(
                    "INFRA_CLOUD_RUN_COLD_START: Set Cloud Run min_instances >= 1 to eliminate cold-start tracking drops."
                )
            if (
                inp.monthly_traffic_requests <= _CLOUD_RUN_LOW_TRAFFIC_THRESHOLD
                and inp.monthly_infra_cost_usd >= _CLOUD_RUN_OVERPROVISION_COST_USD
            ):
                findings.append(
                    f"INFRA_CLOUD_RUN_COST_OVERPROVISIONED: Paying ${inp.monthly_infra_cost_usd}/mo for "
                    f"{inp.monthly_traffic_requests} requests; migrate to Stape.io (~$20/mo with built-in Cookie Keeper)."
                )

        market_key = inp.target_market_region.strip().lower()
        expected_tokens = _MARKET_REGION_MAP.get(market_key)
        region_lower = inp.server_region.strip().lower()
        if expected_tokens and not any(tok in region_lower for tok in expected_tokens):
            findings.append(
                f"INFRA_REGION_LATENCY_MISMATCH: Server region '{inp.server_region}' does not match target market "
                f"'{inp.target_market_region}' (expected one of {expected_tokens})."
            )

        recommended = (
            "stape"
            if inp.monthly_traffic_requests <= 5_000_000
            else "stape_or_cloud_run_enterprise"
        )
        return SgtmInfraCnameReport(
            hosting_provider=inp.hosting_provider,
            server_host=host,
            is_first_party_context=is_first_party,
            adblocker_safe_subdomain=adblocker_safe,
            dns_only_verified=not inp.cloudflare_proxied,
            health_check_ok=health_ok,
            recommended_provider=recommended,
            findings=tuple(findings),
            passed=len(findings) == 0,
        )

    def audit_datalayer_schema(self, inp: DataLayerSchemaInput) -> DataLayerSchemaReport:
        findings: List[str] = []
        ev_lower = inp.event_name.strip().lower()

        if not inp.ecommerce_reset_before_push:
            findings.append(
                "DATALAYER_MISSING_ECOMMERCE_RESET: Push { ecommerce: null } before each ecommerce DataLayer event to prevent stale item bleed."
            )

        if not inp.value_is_numeric or inp.value is None or inp.value < _ZERO:
            findings.append(
                "DATALAYER_NON_NUMERIC_VALUE: ecommerce.value must be a pure non-negative number without currency symbols or commas."
            )

        curr = inp.currency.strip()
        if len(curr) != 3 or not curr.isalpha() or not curr.isupper():
            findings.append(
                f"DATALAYER_INVALID_CURRENCY_CODE: currency '{inp.currency}' must be a 3-letter uppercase ISO code (e.g. BDT, USD)."
            )

        catalog_match_ok = True
        if ev_lower in _ECOM_ITEMS_REQUIRED_EVENTS:
            if inp.content_type not in ("product", "product_group"):
                catalog_match_ok = False
                findings.append(
                    f"DATALAYER_INVALID_CONTENT_TYPE: Event '{inp.event_name}' requires content_type 'product' or 'product_group', got {inp.content_type!r}."
                )
            if not inp.items:
                catalog_match_ok = False
                findings.append(
                    f"DATALAYER_MISSING_CONTENT_IDS: Event '{inp.event_name}' has empty ecommerce.items; DPA & Catalog Match will fail."
                )
            else:
                missing_ids = [idx for idx, it in enumerate(inp.items) if not it.item_id.strip()]
                mismatched = [it.item_id for it in inp.items if not it.matches_catalog_id]
                if missing_ids:
                    catalog_match_ok = False
                    findings.append(
                        f"DATALAYER_MISSING_CONTENT_IDS: {len(missing_ids)} item(s) lack item_id."
                    )
                if mismatched:
                    catalog_match_ok = False
                    findings.append(
                        f"DATALAYER_CATALOG_ID_MISMATCH: item_id(s) {mismatched[:5]} do not match Commerce Manager catalog IDs."
                    )

        if not (inp.event_id and inp.event_id.strip()):
            findings.append(
                f"DATALAYER_MISSING_EVENT_ID: Event '{inp.event_name}' requires non-empty event_id for CAPI deduplication."
            )

        if ev_lower == "purchase":
            if not (inp.transaction_id and inp.transaction_id.strip()):
                findings.append(
                    "DATALAYER_MISSING_TRANSACTION_ID: Purchase event requires non-empty ecommerce.transaction_id."
                )
            elif inp.event_id and inp.event_id.strip() != inp.transaction_id.strip():
                findings.append(
                    f"DATALAYER_MISSING_EVENT_ID: Purchase event_id ({inp.event_id!r}) should equal transaction_id ({inp.transaction_id!r})."
                )

        # Check user_data cleanliness (no "undefined", "null", or missing on purchase / logged-in)
        bad_user_fields = [
            k
            for k, v in inp.user_data.items()
            if v is None or str(v).strip().lower() in {"", "undefined", "null", "none"}
        ]
        user_data_present = bool(inp.user_data) and len(bad_user_fields) < len(inp.user_data)
        user_data_clean = len(bad_user_fields) == 0 and (
            user_data_present or (ev_lower != "purchase" and not inp.user_logged_in)
        )

        if bad_user_fields:
            findings.append(
                f"DATALAYER_USER_DATA_UNDEFINED_OR_MISSING: user_data contains empty/undefined fields {bad_user_fields}."
            )
        elif (ev_lower == "purchase" or inp.user_logged_in) and not inp.user_data:
            findings.append(
                f"DATALAYER_USER_DATA_UNDEFINED_OR_MISSING: user_data object is required on '{inp.event_name}' "
                "(purchase or logged-in user) for high EMQ."
            )

        return DataLayerSchemaReport(
            event_name=inp.event_name,
            items_count=len(inp.items),
            catalog_match_ok=catalog_match_ok,
            user_data_clean=user_data_clean,
            findings=tuple(findings),
            passed=len(findings) == 0,
        )

    def audit_pii_normalization(self, inp: PiiNormalizationInput) -> PiiNormalizationReport:
        findings: List[str] = []
        normalized: Dict[str, str] = {}
        hashes: Dict[str, str] = {}

        raw_prehashed = any(
            _is_sha256_hex(val)
            for val in (
                inp.email,
                inp.phone,
                inp.first_name,
                inp.last_name,
                inp.city,
                inp.postal_code,
                inp.country,
            )
        )
        double_hashing = (inp.datalayer_sends_prehashed_pii or raw_prehashed) and inp.sgtm_capi_hashes_pii
        if double_hashing:
            findings.append(
                "PII_DOUBLE_HASHING_BUG: DataLayer sends pre-hashed SHA-256 PII while sGTM Meta CAPI tag also hashes; "
                "send plain-text PII in DataLayer and let sGTM hash once."
            )

        if not inp.outgoing_capi_em_is_sha256 or not inp.outgoing_capi_ph_is_sha256:
            findings.append(
                "PII_UNHASHED_OUTGOING_CAPI: Outgoing sGTM CAPI payload must contain 64-char SHA-256 hex for 'em' and 'ph'."
            )

        if inp.email and not _is_sha256_hex(inp.email):
            em_norm = inp.email.strip().lower()
            if em_norm:
                if inp.email != em_norm:
                    findings.append(
                        f"PII_NORMALIZATION_EMAIL: Normalize email '{inp.email}' -> '{em_norm}' before hashing."
                    )
                normalized["em"] = em_norm
                hashes["em"] = _sha256(em_norm)

        if inp.phone and not _is_sha256_hex(inp.phone):
            digits = _NON_DIGIT_RE.sub("", inp.phone)
            if digits.startswith("00"):
                digits = digits[2:]
            cc = _NON_DIGIT_RE.sub("", inp.default_country_calling_code) or "880"
            if digits.startswith(f"{cc}0"):
                digits = cc + digits[len(cc) + 1 :]
            elif digits.startswith("0"):
                digits = cc + digits[1:]
            elif digits and not digits.startswith(cc) and len(digits) <= 10:
                digits = cc + digits
            if digits:
                if inp.phone != digits:
                    findings.append(
                        f"PII_NORMALIZATION_PHONE: Normalize phone '{inp.phone}' -> '{digits}' (digits + country code, no leading 0)."
                    )
                normalized["ph"] = digits
                hashes["ph"] = _sha256(digits)

        if inp.first_name and not _is_sha256_hex(inp.first_name):
            fn_norm = _NAME_STRIP_RE.sub("", inp.first_name.strip().lower())
            if fn_norm:
                if inp.first_name != fn_norm:
                    findings.append(
                        f"PII_NORMALIZATION_NAME: Normalize first_name '{inp.first_name}' -> '{fn_norm}'."
                    )
                normalized["fn"] = fn_norm
                hashes["fn"] = _sha256(fn_norm)

        if inp.last_name and not _is_sha256_hex(inp.last_name):
            ln_norm = _NAME_STRIP_RE.sub("", inp.last_name.strip().lower())
            if ln_norm:
                if inp.last_name != ln_norm:
                    findings.append(
                        f"PII_NORMALIZATION_NAME: Normalize last_name '{inp.last_name}' -> '{ln_norm}'."
                    )
                normalized["ln"] = ln_norm
                hashes["ln"] = _sha256(ln_norm)

        if inp.city and not _is_sha256_hex(inp.city):
            ct_norm = _CITY_STRIP_RE.sub("", inp.city.strip().lower())
            if ct_norm:
                if inp.city != ct_norm:
                    findings.append(
                        f"PII_NORMALIZATION_CITY: Normalize city '{inp.city}' -> '{ct_norm}'."
                    )
                normalized["ct"] = ct_norm
                hashes["ct"] = _sha256(ct_norm)

        if inp.postal_code and not _is_sha256_hex(inp.postal_code):
            zp_norm = _ZIP_STRIP_RE.sub("", inp.postal_code.strip().lower())
            if zp_norm:
                if inp.postal_code != zp_norm:
                    findings.append(
                        f"PII_NORMALIZATION_ZIP: Normalize postal_code '{inp.postal_code}' -> '{zp_norm}'."
                    )
                normalized["zp"] = zp_norm
                hashes["zp"] = _sha256(zp_norm)

        if inp.country and not _is_sha256_hex(inp.country):
            c_raw = inp.country.strip().lower()
            if c_raw in _COUNTRY_NAME_TO_ISO:
                c_norm: Optional[str] = _COUNTRY_NAME_TO_ISO[c_raw]
            elif len(c_raw) == 2 and c_raw.isalpha():
                c_norm = c_raw
            else:
                c_norm = None
            if c_norm is None:
                findings.append(
                    f"PII_NORMALIZATION_COUNTRY: Unrecognized country '{inp.country}'; provide a 2-letter lowercase ISO-3166-1 code."
                )
            else:
                if inp.country != c_norm:
                    findings.append(
                        f"PII_NORMALIZATION_COUNTRY: Normalize country '{inp.country}' -> 2-char ISO '{c_norm}'."
                    )
                normalized["country"] = c_norm
                hashes["country"] = _sha256(c_norm)

        if inp.diagnostics_errors:
            findings.append(
                f"PII_EVENTS_MANAGER_DIAGNOSTICS: Resolve Diagnostics error(s): {list(inp.diagnostics_errors)}."
            )

        if inp.emq_score < _MIN_EMQ_SCORE:
            findings.append(
                f"PII_LOW_EMQ_SCORE: Purchase EMQ {inp.emq_score} < {_MIN_EMQ_SCORE}; audit normalization & user_data coverage."
            )

        return PiiNormalizationReport(
            normalized_fields=normalized,
            sha256_hashes=hashes,
            double_hashing_detected=double_hashing,
            emq_score=inp.emq_score,
            findings=tuple(findings),
            passed=len(findings) == 0,
        )

    def audit_event_deduplication(self, inp: EventDedupInput) -> EventDedupReport:
        findings: List[str] = []

        web_id = inp.web_event_id.strip()
        srv_id = inp.server_event_id.strip()
        key_pair_matched = bool(web_id) and bool(srv_id) and web_id == srv_id
        if not key_pair_matched:
            findings.append(
                f"DEDUP_EVENT_ID_MISMATCH: Web event_id ({web_id!r}) != Server event_id ({srv_id!r}); Meta will double-count conversions."
            )

        pascal_valid = (
            inp.event_name_web in _CANONICAL_PASCAL_EVENTS
            and inp.event_name_server in _CANONICAL_PASCAL_EVENTS
            and inp.event_name_web == inp.event_name_server
        )
        if not pascal_valid:
            findings.append(
                f"DEDUP_EVENT_NAME_MISMATCH_OR_CASE: Web ({inp.event_name_web!r}) and Server ({inp.event_name_server!r}) "
                "must be identical canonical Meta PascalCase event names."
            )

        is_purchase = (
            inp.event_name_web.strip().lower() == "purchase"
            or inp.event_name_server.strip().lower() == "purchase"
        )
        if is_purchase:
            tx_id = (inp.transaction_id or "").strip()
            if not tx_id or web_id != tx_id or srv_id != tx_id:
                findings.append(
                    f"DEDUP_PURCHASE_NON_DETERMINISTIC_ID: Purchase web_event_id ({web_id!r}) and server_event_id ({srv_id!r}) "
                    f"must both equal non-empty transaction_id ({inp.transaction_id!r}) to stay identical across page reloads."
                )

        min_side = min(inp.browser_events_48h, inp.server_events_48h)
        if min_side > 0:
            realized_dedup = _q2(
                Decimal(min(inp.deduplicated_events_48h, min_side)) / Decimal(min_side) * _HUNDRED
            )
        else:
            realized_dedup = _q2(_ZERO)

        if inp.browser_events_48h > 0 and inp.server_events_48h > 0 and inp.deduplicated_events_48h == 0:
            findings.append(
                "DEDUP_DOUBLE_COUNTING_DETECTED: Browser and Server both firing with 0 deduplicated events (2x ROAS inflation)."
            )
        elif inp.event_id_coverage_pct < _MIN_HEALTHY_DEDUP_PCT or (
            min_side > 0 and realized_dedup < _MIN_HEALTHY_DEDUP_PCT
        ):
            findings.append(
                f"DEDUP_CRITICAL_LOW_COVERAGE: 48h dedup coverage={inp.event_id_coverage_pct}% "
                f"(realized={realized_dedup}%) is below healthy floor {_MIN_HEALTHY_DEDUP_PCT}%."
            )
        elif inp.event_id_coverage_pct < _TARGET_DEDUP_PCT or (
            min_side > 0 and realized_dedup < _TARGET_DEDUP_PCT
        ):
            findings.append(
                f"DEDUP_BELOW_TARGET_COVERAGE: 48h dedup coverage={inp.event_id_coverage_pct}% "
                f"(realized={realized_dedup}%) is below 95%-100% production target."
            )

        return EventDedupReport(
            dedup_key_pair_matched=key_pair_matched,
            pascal_case_valid=pascal_valid,
            realized_dedup_rate_pct=realized_dedup,
            event_id_coverage_pct=inp.event_id_coverage_pct,
            findings=tuple(findings),
            passed=len(findings) == 0,
        )

    def audit_sgtm_preview_validation(
        self, inp: SgtmPreviewValidationInput
    ) -> SgtmPreviewValidationReport:
        findings: List[str] = []

        request_claimed = bool(inp.incoming_request_claimed_by.strip())
        if not request_claimed:
            findings.append(
                "PREVIEW_REQUEST_NOT_CLAIMED: Incoming HTTP request in sGTM Preview was not claimed by GA4 or Data Client."
            )

        capi_tag_ok = inp.meta_capi_tag_status == "Succeeded"
        if not capi_tag_ok:
            findings.append(
                f"PREVIEW_CAPI_TAG_FAILED: Meta Conversions API Tag status is '{inp.meta_capi_tag_status}' (expected Succeeded)."
            )

        event_data_complete = (
            inp.event_data_has_event_id
            and inp.event_data_has_value_currency
            and inp.event_data_has_items
            and inp.event_data_has_user_data
            and inp.event_data_has_ip_ua
        )
        if not event_data_complete:
            findings.append(
                "PREVIEW_INCOMPLETE_EVENT_DATA: sGTM Event Data tab missing one or more of "
                "(event_id, value/currency, items, user_data, ip_override/user_agent)."
            )

        outgoing_ok = (
            inp.outgoing_http_status == 200
            and inp.outgoing_events_received >= 1
            and bool(inp.outgoing_fbtrace_id.strip())
        )
        if not outgoing_ok:
            findings.append(
                f"PREVIEW_OUTGOING_HTTP_ERROR: graph.facebook.com/.../events returned status={inp.outgoing_http_status}, "
                f"events_received={inp.outgoing_events_received}, error={inp.outgoing_error_message!r}."
            )

        if inp.test_event_code_present:
            findings.append(
                "PREVIEW_PROD_TEST_EVENT_CODE_LEAK: Strip test_event_code from sGTM Meta CAPI tag before publishing to production."
            )

        if not inp.web_container_published or not inp.server_container_published:
            findings.append(
                "PREVIEW_CONTAINERS_UNPUBLISHED: Publish both Web GTM and Server GTM containers for live production traffic."
            )

        production_ready = (
            request_claimed
            and capi_tag_ok
            and event_data_complete
            and outgoing_ok
            and not inp.test_event_code_present
            and inp.web_container_published
            and inp.server_container_published
        )

        return SgtmPreviewValidationReport(
            request_claimed=request_claimed,
            capi_tag_succeeded=capi_tag_ok,
            event_data_complete=event_data_complete,
            outgoing_200_ok=outgoing_ok,
            production_ready=production_ready,
            findings=tuple(findings),
            passed=len(findings) == 0,
        )

    def audit(
        self, inp: Chapter15SgtmDatalayerDedupInput
    ) -> Chapter15SgtmDatalayerDedupReport:
        return self.run_audit(inp)

    def run_audit(
        self, inp: Chapter15SgtmDatalayerDedupInput
    ) -> Chapter15SgtmDatalayerDedupReport:
        fix_plan: List[str] = []
        warnings: List[str] = []
        scaling_blocked = False

        infra_report = None
        if inp.sgtm_infra is not None:
            infra_report = self.audit_sgtm_infra(inp.sgtm_infra)
            fix_plan.extend(infra_report.findings)
            if any(f.split(":", 1)[0] in _INFRA_BLOCK_CODES for f in infra_report.findings):
                scaling_blocked = True

        dl_report = None
        if inp.datalayer_schema is not None:
            dl_report = self.audit_datalayer_schema(inp.datalayer_schema)
            fix_plan.extend(dl_report.findings)
            if any(f.split(":", 1)[0] in _DATALAYER_BLOCK_CODES for f in dl_report.findings):
                scaling_blocked = True

        pii_report = None
        if inp.pii_normalization is not None:
            pii_report = self.audit_pii_normalization(inp.pii_normalization)
            fix_plan.extend(pii_report.findings)
            if any(f.split(":", 1)[0] in _PII_BLOCK_CODES for f in pii_report.findings):
                scaling_blocked = True

        dedup_report = None
        if inp.event_dedup is not None:
            dedup_report = self.audit_event_deduplication(inp.event_dedup)
            fix_plan.extend(dedup_report.findings)
            if any(f.split(":", 1)[0] in _DEDUP_BLOCK_CODES for f in dedup_report.findings):
                scaling_blocked = True

        preview_report = None
        if inp.sgtm_preview is not None:
            preview_report = self.audit_sgtm_preview_validation(inp.sgtm_preview)
            fix_plan.extend(preview_report.findings)
            if any(f.split(":", 1)[0] in _PREVIEW_BLOCK_CODES for f in preview_report.findings):
                scaling_blocked = True

        if all(
            r is None
            for r in (infra_report, dl_report, pii_report, dedup_report, preview_report)
        ):
            warnings.append(
                "No Chapter 15 sGTM / DataLayer / Deduplication telemetry provided; audit skipped."
            )

        return Chapter15SgtmDatalayerDedupReport(
            ad_account_id=inp.ad_account_id,
            sgtm_infra_report=infra_report,
            datalayer_schema_report=dl_report,
            pii_normalization_report=pii_report,
            event_dedup_report=dedup_report,
            sgtm_preview_report=preview_report,
            scaling_blocked=scaling_blocked,
            priority_fix_plan=tuple(fix_plan),
            warnings=tuple(warnings),
            overall_passed=len(fix_plan) == 0,
        )
