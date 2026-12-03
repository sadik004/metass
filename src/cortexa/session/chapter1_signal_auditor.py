from __future__ import annotations

import hashlib
import json
import random
import re
import time
from decimal import Decimal, InvalidOperation
from typing import Any, ClassVar, Literal, Mapping

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator


CapiStackType = Literal[
    "shopify_checkout_extensibility",
    "pixelyoursite",
    "capi_gateway",
    "sgtm",
    "custom_or_unknown",
]
Severity = Literal["critical", "high", "medium", "low"]


class PixelEventSample(BaseModel):
    model_config = ConfigDict(frozen=True)

    event_name: str
    event_id: str | None = None
    value: Decimal | None = None
    currency: str | None = None
    content_ids: list[str] = Field(default_factory=list)
    content_type: str | None = None
    num_items: int | None = None


class StoreOrderSample(BaseModel):
    model_config = ConfigDict(frozen=True)

    order_id: str
    event_id: str | None = None
    net_amount: Decimal
    currency: str
    item_ids: list[str] = Field(default_factory=list)


class TestEventObservation(BaseModel):
    __test__: ClassVar[bool] = False
    model_config = ConfigDict(frozen=True)

    event_name: str
    event_id: str | None = None
    connection_method: Literal["browser", "server"]
    deduplicated: bool = False
    emq_score: Decimal | None = None
    test_event_code: str | None = None
    received_at_epoch: float | None = None


class SignalTelemetryInput(BaseModel):
    model_config = ConfigDict(frozen=True)

    site_url: str
    pixel_id: str
    currency: str = "USD"
    script_urls: list[str] = Field(default_factory=list)
    network_endpoints: list[str] = Field(default_factory=list)
    response_headers: dict[str, str] = Field(default_factory=dict)
    cookies: dict[str, str] = Field(default_factory=dict)
    datalayer_events: list[dict[str, Any]] = Field(default_factory=list)
    pixel_events: list[PixelEventSample] = Field(default_factory=list)
    store_orders: list[StoreOrderSample] = Field(default_factory=list)
    test_events: list[TestEventObservation] = Field(default_factory=list)
    production_capi_payloads: list[dict[str, Any]] = Field(default_factory=list)


class StackDetectionResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    detected_stack: CapiStackType
    secondary_stacks: list[CapiStackType] = Field(default_factory=list)
    confidence: Decimal
    evidence: list[str] = Field(default_factory=list)
    legacy_risks: list[str] = Field(default_factory=list)
    remediation_steps: list[str] = Field(default_factory=list)
    fix_snippet: str


class ValueAnomalyFinding(BaseModel):
    model_config = ConfigDict(frozen=True)

    order_id: str | None = None
    event_id: str | None = None
    event_name: str
    pixel_value: Decimal
    store_value: Decimal
    ratio: Decimal
    anomaly_type: Literal[
        "cent_paisa_100x_inflation",
        "cent_paisa_100x_deflation",
        "currency_mismatch",
        "value_drift",
    ]
    severity: Severity
    fix_code: str


class DataLayerBreakFinding(BaseModel):
    model_config = ConfigDict(frozen=True)

    event_index: int
    event_name: str
    missing_fields: list[str] = Field(default_factory=list)
    invalid_fields: list[str] = Field(default_factory=list)
    severity: Severity
    fix_payload: dict[str, Any] = Field(default_factory=dict)


class TestEventsVerificationResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    test_code_present: bool
    prod_test_code_leak: bool
    browser_events_seen: int
    server_events_seen: int
    deduplicated_pairs: int
    dedup_rate_pct: Decimal
    min_emq_score: Decimal | None = None
    verified: bool
    issues: list[str] = Field(default_factory=list)
    fix_actions: list[str] = Field(default_factory=list)


class Chapter1SignalAuditReport(BaseModel):
    model_config = ConfigDict(frozen=True)

    site_url: str
    pixel_id: str
    stack_detection: StackDetectionResult
    value_anomalies: list[ValueAnomalyFinding] = Field(default_factory=list)
    datalayer_breaks: list[DataLayerBreakFinding] = Field(default_factory=list)
    test_events_verification: TestEventsVerificationResult
    overall_passed: bool
    priority_fix_plan: list[str] = Field(default_factory=list)


SHA256_HEX_RE = re.compile(r"^[0-9a-f]{64}$")
RAW_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
RAW_PHONE_RE = re.compile(r"(?<!\w)(?:\+?\d[\d\s\-().]{7,}\d)(?!\w)")
RAW_IPV4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")

HASHED_USER_DATA_FIELDS: frozenset[str] = frozenset(
    {"em", "ph", "fn", "ln", "ge", "db", "ct", "st", "zp", "country", "external_id"}
)
UNHASHED_META_TRANSPORT_FIELDS: frozenset[str] = frozenset(
    {"fbc", "fbp", "client_ip_address", "client_user_agent", "lead_id", "subscription_id", "fb_login_id"}
)


class UserDataFinding(BaseModel):
    model_config = ConfigDict(frozen=True)

    field: str
    severity: Literal["error", "warning"]
    code: str
    message: str


class UserDataAuditResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    valid: bool
    checked_fields: int
    findings: tuple[UserDataFinding, ...]


def _contains_raw_pii(value: str) -> list[str]:
    reasons: list[str] = []
    if RAW_EMAIL_RE.search(value):
        reasons.append("raw_email_detected")
    if RAW_PHONE_RE.search(value):
        reasons.append("raw_phone_detected")
    if RAW_IPV4_RE.search(value):
        reasons.append("raw_ipv4_detected")
    return reasons


def sha256_normalized(raw_value: str) -> str:
    """Normalize (trim + lowercase) and return 64-char lowercase SHA-256 hex."""
    normalized = raw_value.strip().lower()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def format_fbc(fbclid: str, epoch_ms: int | None = None) -> str:
    """Build Meta _fbc cookie value using 13-digit epoch milliseconds (fb.1.<ms>.<fbclid>)."""
    cleaned = fbclid.strip()
    if not cleaned:
        raise ValueError("fbclid must not be empty.")
    ts_ms = epoch_ms if epoch_ms is not None else int(time.time() * 1000)
    return f"fb.1.{ts_ms}.{cleaned}"


def format_fbp(random_id: int | None = None, epoch_ms: int | None = None) -> str:
    """Build Meta _fbp cookie value using 13-digit epoch milliseconds (fb.1.<ms>.<rand>)."""
    ts_ms = epoch_ms if epoch_ms is not None else int(time.time() * 1000)
    rand = random_id if random_id is not None else random.randint(1_000_000_000, 9_999_999_999)
    return f"fb.1.{ts_ms}.{rand}"


def audit_user_data_payload(user_data: Mapping[str, Any]) -> UserDataAuditResult:
    """Audit Meta CAPI user_data for valid SHA-256 hex strings and raw PII leaks."""
    findings: list[UserDataFinding] = []
    checked = 0

    for key, raw_val in user_data.items():
        if raw_val is None:
            continue

        values: list[Any] = list(raw_val) if isinstance(raw_val, (list, tuple)) else [raw_val]

        for item in values:
            checked += 1
            if key in UNHASHED_META_TRANSPORT_FIELDS:
                if key in ("lead_id", "fb_login_id") and isinstance(item, int) and not isinstance(item, bool):
                    continue
                if not isinstance(item, str):
                    findings.append(
                        UserDataFinding(
                            field=key,
                            severity="error",
                            code="non_string_value",
                            message=f"Field '{key}' contains non-string value of type {type(item).__name__}.",
                        )
                    )
                    continue
                if SHA256_HEX_RE.match(item.strip().lower()):
                    findings.append(
                        UserDataFinding(
                            field=key,
                            severity="error",
                            code="hashed_transport_field",
                            message=f"Transport field '{key}' must remain unhashed for Meta matching.",
                        )
                    )
                continue

            if not isinstance(item, str):
                findings.append(
                    UserDataFinding(
                        field=key,
                        severity="error",
                        code="non_string_value",
                        message=f"Field '{key}' contains non-string value of type {type(item).__name__}.",
                    )
                )
                continue

            if key in HASHED_USER_DATA_FIELDS and SHA256_HEX_RE.match(item):
                continue

            pii_reasons = _contains_raw_pii(item)
            if pii_reasons:
                findings.append(
                    UserDataFinding(
                        field=key,
                        severity="error",
                        code="raw_pii_leak",
                        message=f"Field '{key}' leaked unhashed data ({', '.join(pii_reasons)}).",
                    )
                )
                continue

            if key in HASHED_USER_DATA_FIELDS:
                if item != item.strip().lower():
                    findings.append(
                        UserDataFinding(
                            field=key,
                            severity="warning",
                            code="unnormalized_hash_casing",
                            message=f"Field '{key}' is not trimmed lowercase; hash must derive from strip().lower().",
                        )
                    )
                if not SHA256_HEX_RE.match(item.strip().lower()):
                    findings.append(
                        UserDataFinding(
                            field=key,
                            severity="error",
                            code="invalid_sha256_hex",
                            message=f"Field '{key}' must be a 64-character lowercase SHA-256 hex digest.",
                        )
                    )

    has_errors = any(f.severity == "error" for f in findings)
    return UserDataAuditResult(
        valid=not has_errors,
        checked_fields=checked,
        findings=tuple(findings),
    )


def _parse_strict_decimal(val: Any, field_name: str) -> Decimal:
    if isinstance(val, float):
        raise ValueError(f"{field_name} must not be a float; pass Decimal, int, or numeric str.")
    if isinstance(val, Decimal):
        dec = val
    elif isinstance(val, (int, str)):
        try:
            dec = Decimal(str(val).strip())
        except InvalidOperation as exc:
            raise ValueError(f"{field_name} is not a valid Decimal: {val!r}") from exc
    else:
        raise ValueError(f"{field_name} has unsupported type {type(val).__name__}.")

    if not dec.is_finite() or dec < Decimal("0"):
        raise ValueError(f"{field_name} must be finite and non-negative, got {dec}.")
    return dec


class ContentItem(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str = Field(min_length=1, max_length=128)
    quantity: int = Field(ge=1)
    item_price: Decimal | None = Field(default=None)

    @field_validator("item_price", mode="before")
    @classmethod
    def validate_item_price(cls, v: Any) -> Decimal | None:
        if v is None:
            return None
        return _parse_strict_decimal(v, "item_price")


class CustomDataPayload(BaseModel):
    model_config = ConfigDict(frozen=True, extra="allow")

    currency: str = Field(min_length=3, max_length=3)
    value: Decimal
    content_type: Literal["product", "product_group"] | None = None
    contents: list[ContentItem] | None = None
    event_source: str | None = None
    num_items: int | None = Field(default=None, ge=1)

    @field_validator("currency", mode="before")
    @classmethod
    def validate_currency(cls, v: Any) -> str:
        if not isinstance(v, str) or not re.fullmatch(r"[A-Z]{3}", v.strip().upper()):
            raise ValueError("currency must be a 3-letter ISO-4217 code.")
        return v.strip().upper()

    @field_validator("value", mode="before")
    @classmethod
    def validate_value(cls, v: Any) -> Decimal:
        return _parse_strict_decimal(v, "value")

    @model_validator(mode="after")
    def validate_contents_consistency(self) -> CustomDataPayload:
        if self.event_source != "crm":
            if self.content_type is None:
                raise ValueError("content_type is required for non-CRM custom_data payloads.")
            if not self.contents:
                raise ValueError("contents must contain at least 1 item for non-CRM custom_data payloads.")
        if not self.contents:
            return self
        computed_items = sum(item.quantity for item in self.contents)
        if self.num_items is not None and self.num_items != computed_items:
            raise ValueError(
                f"num_items ({self.num_items}) does not match sum of contents quantities ({computed_items})."
            )

        priced_items = [item for item in self.contents if item.item_price is not None]
        if priced_items:
            computed_subtotal = sum(
                (item.item_price * Decimal(item.quantity) for item in priced_items),
                start=Decimal("0"),
            )
            if computed_subtotal > self.value:
                raise ValueError(
                    f"Sum of item_price * quantity ({computed_subtotal}) exceeds total value ({self.value})."
                )
        return self


def audit_custom_data(custom_data: Mapping[str, Any]) -> tuple[bool, CustomDataPayload | None, list[str]]:
    """Validate custom_data content_type, contents, and Decimal monetary fields."""
    try:
        parsed = CustomDataPayload.model_validate(dict(custom_data))
        return True, parsed, []
    except (ValidationError, ValueError) as exc:
        return False, None, [str(exc)]


class Chapter1SignalAuditor:
    """Audits Meta CAPI stack, 100x cent/paisa & DataLayer breaks, and Events Manager Test Events."""

    _ECOM_REQUIRED_FIELDS: dict[str, tuple[str, ...]] = {
        "purchase": ("event_id", "transaction_id", "value", "currency", "items"),
        "begin_checkout": ("event_id", "value", "currency", "items"),
        "initiatecheckout": ("event_id", "value", "currency", "items"),
        "add_to_cart": ("event_id", "value", "currency", "items"),
        "addtocart": ("event_id", "value", "currency", "items"),
        "view_item": ("event_id", "value", "currency", "items"),
        "viewcontent": ("event_id", "value", "currency", "items"),
    }

    def __init__(
        self,
        *,
        min_dedup_rate_pct: Decimal = Decimal("95.00"),
        min_emq_score: Decimal = Decimal("8.50"),
        value_drift_tolerance: Decimal = Decimal("0.02"),
    ) -> None:
        self._min_dedup_rate_pct = min_dedup_rate_pct
        self._min_emq_score = min_emq_score
        self._value_drift_tolerance = value_drift_tolerance

    @staticmethod
    def _to_decimal(val: Any) -> Decimal | None:
        if val is None or isinstance(val, bool):
            return None
        try:
            return Decimal(str(val).strip().replace(",", ""))
        except (InvalidOperation, ValueError):
            return None

    def detect_capi_stack(self, telemetry: SignalTelemetryInput) -> StackDetectionResult:
        joined_urls = " ".join(telemetry.script_urls + telemetry.network_endpoints).lower()
        headers_lower = {k.lower(): v.lower() for k, v in telemetry.response_headers.items()}
        cookies_lower = {k.lower(): v for k, v in telemetry.cookies.items()}

        scores: dict[CapiStackType, int] = {
            "shopify_checkout_extensibility": 0,
            "pixelyoursite": 0,
            "capi_gateway": 0,
            "sgtm": 0,
            "custom_or_unknown": 0,
        }
        evidence: dict[CapiStackType, list[str]] = {k: [] for k in scores}
        legacy_risks: list[str] = []

        if any(tok in joined_urls for tok in ("cdn.shopify.com", "web-pixels-manager", "shopifycloud")):
            scores["shopify_checkout_extensibility"] += 45
            evidence["shopify_checkout_extensibility"].append("Shopify Web Pixels / CDN assets detected")
        if any(k in headers_lower for k in ("x-shopify-stage", "x-shopid")) or "_shopify_y" in cookies_lower:
            scores["shopify_checkout_extensibility"] += 35
            evidence["shopify_checkout_extensibility"].append("Shopify runtime headers/cookies detected")
        if "checkout.liquid" in joined_urls or "additional_scripts" in joined_urls:
            legacy_risks.append("Legacy checkout.liquid / Additional Scripts detected; deprecated by Shopify.")

        if any(tok in joined_urls for tok in ("pixelyoursite", "pys-pro", "/wp-content/plugins/pixelyoursite")):
            scores["pixelyoursite"] += 60
            evidence["pixelyoursite"].append("PixelYourSite WordPress/WooCommerce script detected")
        if any(k.startswith("pys_") for k in cookies_lower):
            scores["pixelyoursite"] += 30
            evidence["pixelyoursite"].append("PixelYourSite session/landing cookies detected")

        if any(tok in joined_urls for tok in ("capig.", "capi-gateway", "conversions-api-gateway")):
            scores["capi_gateway"] += 75
            evidence["capi_gateway"].append("Meta Conversions API Gateway endpoint detected")
        if "x-capig" in headers_lower:
            scores["capi_gateway"] += 20
            evidence["capi_gateway"].append("CAPIG response header detected")

        if any(
            re.search(r"https?://(sgtm|gtm|metrics|track|ss|collect)\.", u)
            or "stape." in u
            or "/g/collect" in u
            for u in (telemetry.script_urls + telemetry.network_endpoints)
        ):
            scores["sgtm"] += 70
            evidence["sgtm"].append("First-party sGTM / Stape server-side tagging endpoint detected")
        if any(k.startswith("x-stape") for k in headers_lower):
            scores["sgtm"] += 25
            evidence["sgtm"].append("Stape sGTM header detected")

        best_stack: CapiStackType = max(scores, key=lambda k: scores[k])
        top_score = scores[best_stack]
        if top_score == 0:
            best_stack = "custom_or_unknown"
            confidence = Decimal("0.30")
            stack_evidence = ["No standard Shopify, PixelYourSite, CAPIG, or sGTM fingerprint matched."]
        else:
            confidence = min(Decimal("0.99"), (Decimal(top_score) / Decimal("100")).quantize(Decimal("0.01")))
            stack_evidence = evidence[best_stack]

        secondary_stacks: list[CapiStackType] = [
            k for k, sc in scores.items() if k != best_stack and sc >= 40
        ]
        if secondary_stacks:
            legacy_risks.append(
                f"Hybrid/overlapping CAPI stacks detected ({best_stack} + {', '.join(secondary_stacks)}); "
                "verify single CAPI emitter to prevent double-firing."
            )

        if "_fbp" not in cookies_lower:
            legacy_risks.append("Missing first-party _fbp cookie; expect degraded EMQ and Safari ITP attrition.")

        remediation_steps, fix_snippet = self._stack_remediation(best_stack, telemetry.pixel_id, telemetry.currency)
        return StackDetectionResult(
            detected_stack=best_stack,
            secondary_stacks=secondary_stacks,
            confidence=confidence,
            evidence=stack_evidence,
            legacy_risks=legacy_risks,
            remediation_steps=remediation_steps,
            fix_snippet=fix_snippet,
        )

    @staticmethod
    def _stack_remediation(stack: CapiStackType, pixel_id: str, currency: str) -> tuple[list[str], str]:
        if stack == "shopify_checkout_extensibility":
            return (
                [
                    "Disable legacy checkout.liquid / Additional Scripts pixels to stop double-firing.",
                    "Use Shopify Facebook & Instagram channel (Maximum Data Sharing) or a sandboxed Customer Events Web Pixel emitting deterministic event_id = checkout.token.",
                    "Verify subtotal/total is in major currency units (not cents) before dispatching Purchase.",
                ],
                (
                    "// Shopify Customer Events -> Custom Web Pixel\n"
                    "analytics.subscribe('checkout_completed', (event) => {\n"
                    "  const c = event.data.checkout;\n"
                    "  fbq('track', 'Purchase', {\n"
                    f"    currency: c.currencyCode || '{currency}',\n"
                    "    value: Number(c.totalPrice.amount),\n"
                    "    content_type: 'product',\n"
                    "    content_ids: c.lineItems.map((i) => String(i.variant?.product?.id || i.id)),\n"
                    "  }, { eventID: `sh_purchase_${c.token}` });\n"
                    "});"
                ),
            )
        if stack == "pixelyoursite":
            return (
                [
                    "Disable Facebook for WooCommerce native pixel if PixelYourSite Pro CAPI is active.",
                    "Enable 'Fire server events' + deterministic event_id sharing in PYS Pro settings.",
                    "Exclude admin/shop-manager roles and verify WooCommerce order total decimals.",
                ],
                json.dumps(
                    {
                        "pixelyoursite_pro_recommended": {
                            "pixel_id": pixel_id,
                            "enable_capi": True,
                            "deduplication_event_id": True,
                            "disable_duplicate_woo_native_pixel": True,
                            "send_fbp_fbc": True,
                        }
                    },
                    indent=2,
                ),
            )
        if stack == "capi_gateway":
            return (
                [
                    "Map CAPIG to a first-party subdomain CNAME (e.g., capig.yourdomain.com) to bypass Safari ITP.",
                    "Verify automatic deduplication is enabled in CAPIG Hub and remove redundant GTM server CAPI tags.",
                ],
                (
                    "# DNS Record for Meta CAPI Gateway (First-Party Subdomain)\n"
                    "Type: CNAME | Host: capig | Target: <your-capig-distribution>.cloudfront.net | Proxy: DNS-Only"
                ),
            )
        if stack == "sgtm":
            return (
                [
                    "Route sGTM through a first-party CNAME (e.g., metrics.yourdomain.com, DNS-Only) with Cookie Keeper enabled.",
                    "Pass identical event_id from Web GTM/Pixel to sGTM Meta CAPI tag and normalize value via Decimal major units.",
                    "Map content_ids, content_type='product', and user_data.city (ct) in sGTM Meta CAPI tag overrides.",
                    "Gate firing on Google Consent Mode v2 using strict booleans (consent_state.ad_storage: true/false, never string 'denied').",
                ],
                json.dumps(
                    {
                        "sgtm_meta_capi_tag": {
                            "pixelId": pixel_id,
                            "actionSource": "website",
                            "eventId": "{{Event Data - event_id}}",
                            "customData": {
                                "currency": f"{{{{Event Data - currency}}}} || {currency}",
                                "value": "{{Event Data - value}}",
                                "content_ids": "{{Event Data - content_ids}}",
                                "content_type": "{{Event Data - content_type}} || product",
                            },
                            "userData": {
                                "ct": "{{Event Data - user_data.city}}",
                            },
                            "consentGate": {
                                "mode": "adStorageConsent",
                                "require_boolean_consent_state": True,
                                "ad_storage": True,
                                "ad_user_data": True,
                            },
                        }
                    },
                    indent=2,
                ),
            )
        return (
            [
                "Deploy either first-party sGTM (Stape/GCP) or native Shopify/CAPIG CAPI with shared event_id.",
                "Capture _fbp/_fbc cookies and SHA-256 normalized user_data (em, ph, fn, ln, ct, zp, country).",
            ],
            (
                f"// Minimum browser+CAPI shared event_id pattern (Pixel {pixel_id})\n"
                "const eventId = `evt_${crypto.randomUUID()}`;\n"
                f"fbq('track', 'Purchase', {{ value: 49.99, currency: '{currency}' }}, {{ eventID: eventId }});\n"
                "// POST same eventId + value + currency to your server CAPI endpoint."
            ),
        )

    def audit_value_anomalies(self, telemetry: SignalTelemetryInput) -> list[ValueAnomalyFinding]:
        findings: list[ValueAnomalyFinding] = []
        orders_by_eid = {o.event_id: o for o in telemetry.store_orders if o.event_id}
        purchase_pixels = [p for p in telemetry.pixel_events if p.event_name.lower() == "purchase"]

        for idx, p in enumerate(purchase_pixels):
            if p.value is None:
                continue
            order = orders_by_eid.get(p.event_id or "")
            if order is None and idx < len(telemetry.store_orders):
                order = telemetry.store_orders[idx]
            if order is None or order.net_amount <= Decimal("0"):
                continue

            ratio = (p.value / order.net_amount).quantize(Decimal("0.0001"))
            p_curr = (p.currency or telemetry.currency).upper()
            o_curr = order.currency.upper()

            if p_curr != o_curr:
                findings.append(
                    ValueAnomalyFinding(
                        order_id=order.order_id,
                        event_id=p.event_id,
                        event_name=p.event_name,
                        pixel_value=p.value,
                        store_value=order.net_amount,
                        ratio=ratio,
                        anomaly_type="currency_mismatch",
                        severity="high",
                        fix_code=(
                            f"// Fix currency mismatch: bind cd[currency] to store order currency '{o_curr}'\n"
                            f"const currency = order.currency_code || '{o_curr}';"
                        ),
                    )
                )

            if Decimal("95") <= ratio <= Decimal("105"):
                findings.append(
                    ValueAnomalyFinding(
                        order_id=order.order_id,
                        event_id=p.event_id,
                        event_name=p.event_name,
                        pixel_value=p.value,
                        store_value=order.net_amount,
                        ratio=ratio,
                        anomaly_type="cent_paisa_100x_inflation",
                        severity="critical",
                        fix_code=(
                            "// Fix 100x cent/paisa inflation (minor units sent as major units):\n"
                            "const normalizedValue = Number((rawMinorUnitAmount / 100).toFixed(2));"
                        ),
                    )
                )
            elif Decimal("0.0095") <= ratio <= Decimal("0.0105"):
                findings.append(
                    ValueAnomalyFinding(
                        order_id=order.order_id,
                        event_id=p.event_id,
                        event_name=p.event_name,
                        pixel_value=p.value,
                        store_value=order.net_amount,
                        ratio=ratio,
                        anomaly_type="cent_paisa_100x_deflation",
                        severity="critical",
                        fix_code=(
                            "// Fix 100x deflation (major-unit decimal accidentally divided by 100):\n"
                            "const normalizedValue = Number(order.total_price); // remove extra '/ 100'"
                        ),
                    )
                )
            elif abs(ratio - Decimal("1")) > self._value_drift_tolerance:
                findings.append(
                    ValueAnomalyFinding(
                        order_id=order.order_id,
                        event_id=p.event_id,
                        event_name=p.event_name,
                        pixel_value=p.value,
                        store_value=order.net_amount,
                        ratio=ratio,
                        anomaly_type="value_drift",
                        severity="medium",
                        fix_code=(
                            "// Align Pixel/CAPI Purchase value with net order subtotal (ex-tax/shipping policy):\n"
                            "const normalizedValue = Number(order.net_amount);"
                        ),
                    )
                )
        return findings

    def audit_datalayer_schema(self, telemetry: SignalTelemetryInput) -> list[DataLayerBreakFinding]:
        breaks: list[DataLayerBreakFinding] = []
        for idx, raw_event in enumerate(telemetry.datalayer_events):
            ev_name = str(raw_event.get("event") or "").strip()
            key = ev_name.lower()
            if key not in self._ECOM_REQUIRED_FIELDS:
                continue

            ecom = raw_event.get("ecommerce") if isinstance(raw_event.get("ecommerce"), dict) else {}
            merged = {**raw_event, **ecom}
            missing: list[str] = []
            invalid: list[str] = []

            for field_name in self._ECOM_REQUIRED_FIELDS[key]:
                val = merged.get(field_name)
                if val is None or val == "" or val == []:
                    missing.append(field_name)
                    continue
                if field_name == "value":
                    dec = self._to_decimal(val)
                    if dec is None or dec < Decimal("0"):
                        invalid.append(f"value={val!r} (must be non-negative decimal)")
                elif field_name == "currency":
                    if not isinstance(val, str) or len(val.strip()) != 3:
                        invalid.append(f"currency={val!r} (must be ISO-4217 3-letter code)")
                elif field_name == "items":
                    if not isinstance(val, list) or not all(
                        isinstance(it, dict) and (it.get("item_id") or it.get("id")) for it in val
                    ):
                        invalid.append("items (must be list of objects with item_id/id)")

            if isinstance(raw_event.get("consent_state"), dict):
                for ck, cv in raw_event["consent_state"].items():
                    if not isinstance(cv, bool):
                        invalid.append(
                            f"consent_state.{ck}={cv!r} (Stape sGTM truthiness trap: !!'denied'===true; must be boolean true/false)"
                        )

            if missing or invalid:
                severity: Severity = "critical" if key == "purchase" else "high"
                fix_payload = {
                    "event": ev_name,
                    "event_id": merged.get("event_id") or f"{key}_{idx}_<deterministic_uuid>",
                    "ecommerce": {
                        "transaction_id": merged.get("transaction_id") or "<order_id>",
                        "value": str((self._to_decimal(merged.get("value")) or Decimal("0.00")).quantize(Decimal("0.01"))),
                        "currency": (
                            str(merged.get("currency")).upper()
                            if isinstance(merged.get("currency"), str) and len(merged.get("currency")) == 3
                            else telemetry.currency.upper()
                        ),
                        "items": merged.get("items")
                        if isinstance(merged.get("items"), list) and merged.get("items")
                        else [{"item_id": "<sku_id>", "item_name": "<product_name>", "price": "0.00", "quantity": 1}],
                    },
                }
                if key != "purchase":
                    fix_payload["ecommerce"].pop("transaction_id", None)
                breaks.append(
                    DataLayerBreakFinding(
                        event_index=idx,
                        event_name=ev_name,
                        missing_fields=missing,
                        invalid_fields=invalid,
                        severity=severity,
                        fix_payload=fix_payload,
                    )
                )
        return breaks

    def verify_test_events(self, telemetry: SignalTelemetryInput) -> TestEventsVerificationResult:
        browser = [e for e in telemetry.test_events if e.connection_method == "browser"]
        server = [e for e in telemetry.test_events if e.connection_method == "server"]

        browser_by_key = {
            (e.event_name.lower(), e.event_id): e for e in browser if e.event_id
        }
        server_by_key = {
            (e.event_name.lower(), e.event_id): e for e in server if e.event_id
        }
        browser_ids = set(browser_by_key)
        server_ids = set(server_by_key)
        paired_ids = browser_ids & server_ids
        explicit_dedup_keys = {
            (e.event_name.lower(), e.event_id)
            for e in telemetry.test_events
            if e.deduplicated and e.event_id
        }

        union_total = len(browser_ids | server_ids) + sum(
            1 for e in telemetry.test_events if not e.event_id
        )
        deduplicated_pairs = min(union_total, len(paired_ids | explicit_dedup_keys))
        dedup_rate = (
            min(
                Decimal("100.00"),
                (Decimal(deduplicated_pairs) / Decimal(union_total) * Decimal("100")).quantize(Decimal("0.01")),
            )
            if union_total > 0
            else Decimal("0.00")
        )

        window_violations: list[str] = []
        for key in sorted(paired_ids):
            b_ts = browser_by_key[key].received_at_epoch
            s_ts = server_by_key[key].received_at_epoch
            if b_ts is not None and s_ts is not None and abs(b_ts - s_ts) > 172800.0:
                window_violations.append(f"{key[0]}:{key[1]}")

        emq_scores = [e.emq_score for e in telemetry.test_events if e.emq_score is not None]
        min_emq = min(emq_scores) if emq_scores else None
        test_code_present = any(bool(e.test_event_code) for e in telemetry.test_events)
        prod_leak = any(bool(p.get("test_event_code")) for p in telemetry.production_capi_payloads)

        issues: list[str] = []
        fix_actions: list[str] = []

        if not browser:
            issues.append("No browser Pixel events observed in Events Manager Test Events.")
            fix_actions.append("Verify Meta Pixel base code fires and ad-blocker is disabled during QA.")
        if not server:
            issues.append("No server CAPI events observed in Events Manager Test Events.")
            fix_actions.append("Attach active TESTxxxxx code in sGTM/CAPI server tag and re-trigger test checkout.")
        if dedup_rate < self._min_dedup_rate_pct:
            issues.append(f"Deduplication rate {dedup_rate}% is below {self._min_dedup_rate_pct}% threshold.")
            fix_actions.append("Ensure identical event_name and event_id are sent from both browser fbq() and CAPI.")
        if min_emq is not None and min_emq < self._min_emq_score:
            issues.append(f"Minimum EMQ {min_emq} is below {self._min_emq_score} target.")
            fix_actions.append("Add SHA-256 hashed em/ph/fn/ln/zp + _fbp/_fbc + client_ip_address/client_user_agent.")
        if prod_leak:
            issues.append("CRITICAL: test_event_code leaked into production CAPI payload.")
            fix_actions.append("Strip test_event_code from production environment variables before publishing.")
        if window_violations:
            issues.append(
                f"48h Meta dedup window exceeded (>172800s) for {len(window_violations)} pair(s): "
                f"{', '.join(window_violations[:3])}."
            )
            fix_actions.append("Send CAPI event within 48h of browser Pixel event_time to preserve deduplication.")

        verified = bool(browser) and bool(server) and not issues
        return TestEventsVerificationResult(
            test_code_present=test_code_present,
            prod_test_code_leak=prod_leak,
            browser_events_seen=len(browser),
            server_events_seen=len(server),
            deduplicated_pairs=deduplicated_pairs,
            dedup_rate_pct=dedup_rate,
            min_emq_score=min_emq,
            verified=verified,
            issues=issues,
            fix_actions=fix_actions,
        )

    def run_audit(self, telemetry: SignalTelemetryInput) -> Chapter1SignalAuditReport:
        stack = self.detect_capi_stack(telemetry)
        anomalies = self.audit_value_anomalies(telemetry)
        dl_breaks = self.audit_datalayer_schema(telemetry)
        test_ver = self.verify_test_events(telemetry)

        plan: list[str] = []
        if test_ver.prod_test_code_leak:
            plan.append("P0: Remove leaked test_event_code from production CAPI payloads immediately.")
        if any(a.anomaly_type in ("cent_paisa_100x_inflation", "cent_paisa_100x_deflation") for a in anomalies):
            plan.append("P0: Fix 100x cent/paisa value scaling bug before running value-optimized bidding.")
        if dl_breaks:
            plan.append(f"P1: Repair {len(dl_breaks)} broken ecommerce dataLayer event payload(s).")
        if not test_ver.verified:
            plan.append("P1: Complete Events Manager Test Events dual-channel (Browser + Server) deduplication QA.")
        if stack.legacy_risks:
            plan.append(f"P2: Resolve {len(stack.legacy_risks)} stack risk(s) for {stack.detected_stack}.")

        overall_passed = (
            not anomalies
            and not dl_breaks
            and test_ver.verified
            and not any("checkout.liquid" in r for r in stack.legacy_risks)
        )
        return Chapter1SignalAuditReport(
            site_url=telemetry.site_url,
            pixel_id=telemetry.pixel_id,
            stack_detection=stack,
            value_anomalies=anomalies,
            datalayer_breaks=dl_breaks,
            test_events_verification=test_ver,
            overall_passed=overall_passed,
            priority_fix_plan=plan,
        )

    @staticmethod
    def audit_user_data_payload(user_data: Mapping[str, Any]) -> UserDataAuditResult:
        """Audit Meta CAPI user_data for SHA-256 hex format and raw PII leaks."""
        return audit_user_data_payload(user_data)

    @staticmethod
    def audit_custom_data(custom_data: Mapping[str, Any]) -> tuple[bool, CustomDataPayload | None, list[str]]:
        """Validate custom_data content_type, contents, and Decimal monetary fields."""
        return audit_custom_data(custom_data)
