# File: E:\Cortexa\src\cortexa\gateways\meta_capi.py
"""L2 Meta Graph/Marketing API v27.0 Gateway: Web+CRM CAPI, Rate-Limit Client, OUTCOME_SALES & Saga Rollback.

Strict engineering invariants (arch_gate.py compliant):
- Python stdlib + Decimal + cortexa.contracts ONLY (urllib.request, injectable base_url/sleeper/clock).
- Zero unittest.mock, zero time.sleep, zero silent except: pass, zero placeholder stubs.
- Parses X-Business-Use-Case-Usage, X-Ad-Account-Usage, and X-App-Usage on EVERY response (2xx/4xx/429).
- Enforces BUC >= 75% circuit breaker, AWS Full-Jitter backoff (4/17/613/80000/80003/80004),
  30-second per-object edit spacing, PAUSED defaults, and Saga DELETE/ARCHIVE rollback on partial failures.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import hashlib
import json
import logging
import random
import re
import threading
import time
from typing import Any, Callable, Dict, List, Mapping, Optional, Protocol, Tuple
import urllib.error
from urllib.parse import urlencode
import urllib.request

from cortexa.contracts.meta_ads_models import (
    RATE_LIMIT_ERROR_CODES,
    AdAccountUsageHeaderDTO,
    AdvantageState,
    AppUsageHeaderDTO,
    BucUsageEntryDTO,
    BudgetScheduleSpecDTO,
    CapiDispatchRequestDTO,
    CapiDispatchResultDTO,
    CapiEventDTO,
    CapiUserDataDTO,
    CrmCapiLeadEventDTO,
    OutcomeSalesResultDTO,
    OutcomeSalesSpecDTO,
    RateLimitSnapshotDTO,
    SagaRollbackReceiptDTO,
)
from cortexa.contracts.sanitized_logger import SanitizedLogFormatter


_logger = logging.getLogger(__name__)
_SANITIZER = SanitizedLogFormatter(tag_mode=True)

_SHA256_HEX_RE = re.compile(r"^[a-f0-9]{64}$")
_NON_DIGITS_RE = re.compile(r"\D+")
_NON_ALNUM_RE = re.compile(r"[^a-z0-9]")
_PUNCT_RE = re.compile(r"[^\w\s]", re.UNICODE)

_ZERO = Decimal("0")
_ONE = Decimal("1")
_HUNDRED = Decimal("100")
_Q2 = Decimal("0.01")
_Q4 = Decimal("0.0001")


def _default_wait(seconds: float) -> None:
    """Interruptible wait avoiding forbidden time.sleep calls."""
    if seconds > 0.0:
        threading.Event().wait(seconds)


def to_minor_units(amount: Decimal) -> int:
    """Convert a Decimal currency amount to integer minor units (e.g. USD cents)."""
    return int((amount * _HUNDRED).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def sha256_hex(value: str) -> str:
    """Idempotent SHA-256 lowercase hex digest (never double-hashes 64-char lowercase hex)."""
    if _SHA256_HEX_RE.match(value):
        return value
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def build_fbc(fbclid: str, creation_time_ms: Optional[int] = None) -> str:
    """Construct Meta fbc click identifier while preserving exact fbclid case sensitivity."""
    cleaned = fbclid.strip()
    if not cleaned:
        raise ValueError("fbclid cannot be empty")
    ts = creation_time_ms if creation_time_ms is not None else int(time.time() * 1000)
    return f"fb.1.{ts}.{cleaned}"


class DeferredQueueProtocol(Protocol):
    """Minimal duck-typed contract matching cortexa.infra.task_queue.BaseTaskQueue."""

    def push_task(self, url: str, operation: str, priority: int = 0) -> Any:
        ...


class MetaApiError(RuntimeError):
    """Structured Meta Graph/Marketing API error carrying parsed rate-limit telemetry."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int,
        error_code: Optional[int] = None,
        error_subcode: Optional[int] = None,
        rate_limit: Optional[RateLimitSnapshotDTO] = None,
    ) -> None:
        safe_msg = _SANITIZER.sanitize_message(message)
        super().__init__(safe_msg)
        self.status_code = status_code
        self.error_code = error_code
        self.error_subcode = error_subcode
        self.rate_limit = rate_limit


class BucCircuitOpenError(MetaApiError):
    """Raised fail-closed when X-Business-Use-Case-Usage utilization >= 75%."""


class MetaSagaRollbackError(RuntimeError):
    """Raised when a multi-step campaign creation fails and triggers compensating Saga rollback."""

    def __init__(self, receipt: SagaRollbackReceiptDTO) -> None:
        self.receipt = receipt
        super().__init__(
            f"Saga rollback at {receipt.failed_step}: {receipt.error_message} "
            f"(rolled_back={receipt.rolled_back_ids}, ok={receipt.rollback_succeeded})"
        )


class MetaGraphV27Client:
    """Stdlib urllib Meta Graph/Marketing API v27.0 client with Full-Jitter backoff & BUC breaker."""

    DEFAULT_BASE_URL = "https://graph.facebook.com/v27.0"

    def __init__(
        self,
        access_token: str,
        *,
        base_url: str = DEFAULT_BASE_URL,
        max_retries: int = 5,
        base_backoff_sec: float = 2.0,
        cap_backoff_sec: float = 64.0,
        buc_breaker_pct: Decimal = Decimal("75.00"),
        object_edit_spacing_sec: float = 30.0,
        timeout_sec: float = 30.0,
        sleeper: Callable[[float], None] = _default_wait,
        clock: Callable[[], float] = time.monotonic,
        rng: Optional[random.Random] = None,
    ) -> None:
        if not access_token.strip():
            raise ValueError("access_token is required")
        self._access_token = access_token.strip()
        self._base_url = base_url.rstrip("/")
        self._max_retries = max_retries
        self._base_backoff_sec = base_backoff_sec
        self._cap_backoff_sec = cap_backoff_sec
        self._buc_breaker_pct = buc_breaker_pct
        self._object_edit_spacing_sec = object_edit_spacing_sec
        self._timeout_sec = timeout_sec
        self._sleeper = sleeper
        self._clock = clock
        self._rng = rng or random.Random()
        self._lock = threading.Lock()
        self._last_edit_ts: Dict[str, float] = {}
        self.last_rate_limit: Optional[RateLimitSnapshotDTO] = None

    @staticmethod
    def _header_get(headers: Mapping[str, str], key: str) -> Optional[str]:
        target = key.lower()
        for k, v in headers.items():
            if k.lower() == target:
                return v
        return None

    @classmethod
    def parse_rate_limit_headers(cls, headers: Mapping[str, str]) -> RateLimitSnapshotDTO:
        """Parse X-App-Usage, X-Business-Use-Case-Usage, and X-Ad-Account-Usage headers."""
        app_usage: Optional[AppUsageHeaderDTO] = None
        buc_usage: Dict[str, Tuple[BucUsageEntryDTO, ...]] = {}
        ad_acct_usage: Optional[AdAccountUsageHeaderDTO] = None
        max_pct = _ZERO
        regain_seconds = 0

        raw_app = cls._header_get(headers, "x-app-usage")
        if raw_app:
            try:
                parsed = json.loads(raw_app)
                app_usage = AppUsageHeaderDTO(
                    call_count=int(parsed.get("call_count", 0)),
                    total_cputime=int(parsed.get("total_cputime", 0)),
                    total_time=int(parsed.get("total_time", 0)),
                )
                max_pct = max(max_pct, app_usage.max_pct)
            except (json.JSONDecodeError, TypeError, ValueError) as exc:
                _logger.warning("Malformed X-App-Usage header ignored: %s", exc)

        raw_buc = cls._header_get(headers, "x-business-use-case-usage")
        if raw_buc:
            try:
                parsed_buc = json.loads(raw_buc)
                if isinstance(parsed_buc, dict):
                    for obj_id, entries in parsed_buc.items():
                        if not isinstance(entries, list):
                            continue
                        dto_entries: List[BucUsageEntryDTO] = []
                        for item in entries:
                            if not isinstance(item, dict):
                                continue
                            entry = BucUsageEntryDTO(
                                usage_type=str(item.get("type", "unknown")),
                                call_count=int(item.get("call_count", 0)),
                                total_cputime=int(item.get("total_cputime", 0)),
                                total_time=int(item.get("total_time", 0)),
                                estimated_time_to_regain_access=int(
                                    item.get("estimated_time_to_regain_access", 0)
                                ),
                            )
                            dto_entries.append(entry)
                            max_pct = max(max_pct, entry.max_pct)
                            if entry.estimated_time_to_regain_access > 0:
                                regain_seconds = max(
                                    regain_seconds,
                                    entry.estimated_time_to_regain_access * 60,
                                )
                        buc_usage[str(obj_id)] = tuple(dto_entries)
            except (json.JSONDecodeError, TypeError, ValueError) as exc:
                _logger.warning("Malformed X-Business-Use-Case-Usage header ignored: %s", exc)

        raw_acct = cls._header_get(headers, "x-ad-account-usage")
        if raw_acct:
            try:
                parsed_acct = json.loads(raw_acct)
                util = Decimal(str(parsed_acct.get("acc_id_util_pct", "0")))
                reset_dur = int(parsed_acct.get("reset_time_duration", 0))
                tier = str(parsed_acct.get("ads_api_access_tier", "unknown"))
                ad_acct_usage = AdAccountUsageHeaderDTO(
                    acc_id_util_pct=util,
                    reset_time_duration=reset_dur,
                    ads_api_access_tier=tier,
                )
                max_pct = max(max_pct, util)
                if util >= _HUNDRED and reset_dur > 0:
                    regain_seconds = max(regain_seconds, reset_dur)
            except (json.JSONDecodeError, InvalidOperation, TypeError, ValueError) as exc:
                _logger.warning("Malformed X-Ad-Account-Usage header ignored: %s", exc)

        return RateLimitSnapshotDTO(
            app_usage=app_usage,
            buc_usage=buc_usage,
            ad_account_usage=ad_acct_usage,
            max_utilization_pct=max_pct.quantize(_Q2, rounding=ROUND_HALF_UP),
            regain_access_seconds=regain_seconds,
        )

    def _compute_full_jitter_delay(self, attempt: int, snapshot: RateLimitSnapshotDTO) -> float:
        """AWS Full-Jitter backoff: Uniform(0, min(cap, base * 2^attempt)) bounded by regain ETA."""
        ceiling = min(self._cap_backoff_sec, self._base_backoff_sec * (2**attempt))
        jitter = self._rng.uniform(0.0, ceiling)
        if snapshot.regain_access_seconds > 0:
            return max(jitter, min(float(snapshot.regain_access_seconds), self._cap_backoff_sec))
        return jitter

    def _enforce_object_edit_spacing(self, object_id: Optional[str]) -> None:
        """Enforce Meta's 30-second per-object concurrent edit cap to prevent error 613."""
        if not object_id or self._object_edit_spacing_sec <= 0.0:
            return
        with self._lock:
            now = self._clock()
            last_ts = self._last_edit_ts.get(object_id)
            if last_ts is not None:
                elapsed = now - last_ts
                if elapsed < self._object_edit_spacing_sec:
                    self._sleeper(self._object_edit_spacing_sec - elapsed)
            self._last_edit_ts[object_id] = self._clock()

    def _check_buc_circuit_breaker(self, *, is_mutation: bool) -> None:
        if (
            is_mutation
            and self.last_rate_limit is not None
            and self.last_rate_limit.max_utilization_pct >= self._buc_breaker_pct
        ):
            raise BucCircuitOpenError(
                f"BUC circuit open: utilization={self.last_rate_limit.max_utilization_pct}% "
                f">= {self._buc_breaker_pct}%",
                status_code=429,
                error_code=80004,
                rate_limit=self.last_rate_limit,
            )

    def request(
        self,
        method: str,
        path: str,
        *,
        params: Optional[Mapping[str, Any]] = None,
        json_body: Optional[Mapping[str, Any]] = None,
        is_mutation: bool = False,
        edit_object_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Execute a Graph API v27.0 request with header parsing and Full-Jitter retry."""
        self._check_buc_circuit_breaker(is_mutation=is_mutation)
        if is_mutation and edit_object_id:
            self._enforce_object_edit_spacing(edit_object_id)

        query_map: Dict[str, Any] = dict(params or {})
        base_endpoint = f"{self._base_url}/{path.lstrip('/')}"
        full_url = f"{base_endpoint}?{urlencode(query_map)}" if query_map else base_endpoint

        body_bytes = json.dumps(json_body).encode("utf-8") if json_body is not None else None
        req_headers = {
            "Accept": "application/json",
            "Authorization": f"Bearer {self._access_token}",
        }
        if body_bytes is not None:
            req_headers["Content-Type"] = "application/json"

        for attempt in range(self._max_retries + 1):
            req = urllib.request.Request(
                full_url,
                data=body_bytes,
                headers=req_headers,
                method=method.upper(),
            )
            status_code = 0
            resp_headers: Dict[str, str] = {}
            raw_text = ""
            try:
                with urllib.request.urlopen(req, timeout=self._timeout_sec) as resp:
                    status_code = int(resp.status)
                    resp_headers = dict(resp.headers.items())
                    raw_text = resp.read().decode("utf-8", errors="replace")
            except urllib.error.HTTPError as http_err:
                status_code = int(http_err.code)
                resp_headers = dict(http_err.headers.items()) if http_err.headers else {}
                raw_text = http_err.read().decode("utf-8", errors="replace") if http_err.fp else ""
            except urllib.error.URLError as url_err:
                if attempt < self._max_retries:
                    delay = self._compute_full_jitter_delay(attempt, RateLimitSnapshotDTO())
                    self._sleeper(delay)
                    continue
                raise MetaApiError(f"Network error: {url_err.reason}", status_code=0) from url_err

            snapshot = self.parse_rate_limit_headers(resp_headers)
            self.last_rate_limit = snapshot

            payload: Dict[str, Any] = {}
            if raw_text.strip():
                try:
                    decoded = json.loads(raw_text)
                    payload = decoded if isinstance(decoded, dict) else {"data": decoded}
                except json.JSONDecodeError as exc:
                    raise MetaApiError(
                        f"Non-JSON response (HTTP {status_code}): {exc}",
                        status_code=status_code,
                        rate_limit=snapshot,
                    ) from exc

            if 200 <= status_code < 300:
                return payload

            err_obj = payload.get("error", {}) if isinstance(payload.get("error"), dict) else {}
            err_code = int(err_obj["code"]) if str(err_obj.get("code", "")).lstrip("-").isdigit() else None
            err_subcode = (
                int(err_obj["error_subcode"])
                if str(err_obj.get("error_subcode", "")).lstrip("-").isdigit()
                else None
            )
            is_rate_limited = (status_code == 429) or (err_code in RATE_LIMIT_ERROR_CODES)

            if is_rate_limited and attempt < self._max_retries:
                delay = self._compute_full_jitter_delay(attempt, snapshot)
                self._sleeper(delay)
                continue

            raise MetaApiError(
                str(err_obj.get("message", f"Meta Graph API HTTP {status_code}")),
                status_code=status_code,
                error_code=err_code,
                error_subcode=err_subcode,
                rate_limit=snapshot,
            )

        raise MetaApiError(
            "Exhausted Meta Graph API retries",
            status_code=429,
            rate_limit=self.last_rate_limit,
        )


class MetaCapiDispatcher:
    """Web & CRM Conversions API v27.0 normalizer, SHA-256 hasher, and 48-hour deduplicator."""

    DEDUP_WINDOW_SECONDS = 48 * 3600

    def __init__(
        self,
        client: MetaGraphV27Client,
        *,
        task_queue: Optional[DeferredQueueProtocol] = None,
        state_store: Optional[Any] = None,
        clock_epoch: Callable[[], int] = lambda: int(time.time()),
    ) -> None:
        self._client = client
        self._task_queue = task_queue
        self._state_store = state_store
        self._clock_epoch = clock_epoch
        self._seen_events: Dict[Tuple[str, str, str], int] = {}

    def _evict_expired(self, now_ts: int) -> None:
        cutoff = now_ts - self.DEDUP_WINDOW_SECONDS
        expired = [k for k, ts in self._seen_events.items() if ts < cutoff]
        for key in expired:
            del self._seen_events[key]
        if self._state_store is not None:
            self._state_store.evict_expired_events(now_ts, self.DEDUP_WINDOW_SECONDS)

    @staticmethod
    def normalize_and_hash_user_data(user_data: CapiUserDataDTO) -> Tuple[Dict[str, Any], Tuple[str, ...]]:
        """Normalize and SHA-256 hash the 11 PII fields; strictly preserve unhashed identifiers."""
        out: Dict[str, Any] = {}
        warnings: List[str] = []

        if user_data.em:
            emails = [sha256_hex(v.strip().lower()) for v in user_data.em if v.strip()]
            if emails:
                out["em"] = emails
        else:
            warnings.append("Missing em (hashed email): highest-impact EMQ signal")

        if user_data.ph:
            phones: List[str] = []
            for raw in user_data.ph:
                digits = _NON_DIGITS_RE.sub("", raw).lstrip("0")
                if digits:
                    phones.append(sha256_hex(digits))
            if phones:
                out["ph"] = phones

        for field_name in ("fn", "ln"):
            vals = getattr(user_data, field_name)
            if vals:
                cleaned = [
                    sha256_hex(_PUNCT_RE.sub("", v.strip().lower()).replace(" ", ""))
                    for v in vals
                    if v.strip()
                ]
                if cleaned:
                    out[field_name] = cleaned

        for field_name in ("ct", "st"):
            vals = getattr(user_data, field_name)
            if vals:
                cleaned = [sha256_hex(_NON_ALNUM_RE.sub("", v.lower())) for v in vals if v.strip()]
                if cleaned:
                    out[field_name] = cleaned

        if user_data.zp:
            zips: List[str] = []
            for raw_z in user_data.zp:
                z = raw_z.strip().lower().replace(" ", "").replace("-", "")
                if z.isdigit() and len(z) == 9:
                    z = z[:5]
                if z:
                    zips.append(sha256_hex(z))
            if zips:
                out["zp"] = zips

        if user_data.country:
            countries = [sha256_hex(v.strip().lower()) for v in user_data.country if len(v.strip()) == 2]
            if countries:
                out["country"] = countries

        if user_data.db:
            dobs = [
                sha256_hex(_NON_DIGITS_RE.sub("", v))
                for v in user_data.db
                if len(_NON_DIGITS_RE.sub("", v)) == 8
            ]
            if dobs:
                out["db"] = dobs

        if user_data.ge:
            genders = [
                sha256_hex(v.strip().lower()[0])
                for v in user_data.ge
                if v.strip() and v.strip().lower()[0] in ("f", "m")
            ]
            if genders:
                out["ge"] = genders

        if user_data.external_id:
            ext_ids = [sha256_hex(v.strip()) for v in user_data.external_id if v.strip()]
            if ext_ids:
                out["external_id"] = ext_ids

        # Strictly unhashed identifiers
        if user_data.fbc is not None:
            if _SHA256_HEX_RE.match(user_data.fbc):
                raise ValueError("fbc must not be SHA-256 hashed")
            out["fbc"] = user_data.fbc
        if user_data.fbp is not None:
            if _SHA256_HEX_RE.match(user_data.fbp):
                raise ValueError("fbp must not be SHA-256 hashed")
            out["fbp"] = user_data.fbp
        if user_data.client_ip_address:
            out["client_ip_address"] = user_data.client_ip_address.strip()
        if user_data.client_user_agent:
            out["client_user_agent"] = user_data.client_user_agent.strip()
        if user_data.fb_login_id is not None:
            out["fb_login_id"] = user_data.fb_login_id
        if user_data.lead_id is not None:
            out["lead_id"] = user_data.lead_id
        if user_data.ctwa_clid:
            out["ctwa_clid"] = user_data.ctwa_clid.strip()

        if not user_data.fbc and not user_data.fbp and user_data.lead_id is None:
            warnings.append("Missing fbc and fbp: browser-to-server match rate degraded")

        return out, tuple(warnings)

    def _serialize_event(self, ev: CapiEventDTO) -> Tuple[Dict[str, Any], Tuple[str, ...]]:
        ud, warnings = self.normalize_and_hash_user_data(ev.user_data)
        payload: Dict[str, Any] = {
            "event_name": ev.event_name,
            "event_time": ev.event_time,
            "event_id": ev.event_id,
            "action_source": ev.action_source,
            "user_data": ud,
            "opt_out": ev.opt_out,
        }
        if ev.event_source_url:
            payload["event_source_url"] = ev.event_source_url
        if ev.data_processing_options:
            payload["data_processing_options"] = list(ev.data_processing_options)
            if ev.data_processing_options_country is not None:
                payload["data_processing_options_country"] = ev.data_processing_options_country
            if ev.data_processing_options_state is not None:
                payload["data_processing_options_state"] = ev.data_processing_options_state
        if ev.custom_data is not None:
            cd: Dict[str, Any] = {
                "currency": ev.custom_data.currency.strip().upper(),
                "value": float(ev.custom_data.value.quantize(_Q2, rounding=ROUND_HALF_UP)),
            }
            if ev.custom_data.content_ids:
                cd["content_ids"] = list(ev.custom_data.content_ids)
            if ev.custom_data.content_type:
                cd["content_type"] = ev.custom_data.content_type
            if ev.custom_data.num_items is not None:
                cd["num_items"] = ev.custom_data.num_items
            if ev.custom_data.order_id:
                cd["order_id"] = ev.custom_data.order_id
            if ev.custom_data.event_source:
                cd["event_source"] = ev.custom_data.event_source
            if ev.custom_data.lead_event_source:
                cd["lead_event_source"] = ev.custom_data.lead_event_source
            payload["custom_data"] = cd
        return payload, warnings

    def dispatch_web_events(self, req: CapiDispatchRequestDTO) -> CapiDispatchResultDTO:
        """Normalize, deduplicate (48h window), and dispatch web CAPI events."""
        if req.is_production and (req.test_event_code or "").strip():
            raise ValueError(
                "PREVIEW_PROD_TEST_EVENT_CODE_LEAK: test_event_code is forbidden when is_production=True."
            )
        now_ts = self._clock_epoch()
        self._evict_expired(now_ts)
        outbound: List[Dict[str, Any]] = []
        warnings: List[str] = []
        skipped = 0

        for ev in req.events:
            dedup_key = (req.pixel_id, ev.event_name, ev.event_id)
            already_seen = dedup_key in self._seen_events or (
                self._state_store is not None
                and self._state_store.is_event_seen(
                    req.pixel_id,
                    ev.event_name,
                    ev.event_id,
                    now_ts,
                    self.DEDUP_WINDOW_SECONDS,
                )
            )
            if already_seen:
                skipped += 1
                continue
            self._seen_events[dedup_key] = ev.event_time
            if self._state_store is not None:
                self._state_store.mark_event_seen(req.pixel_id, ev.event_name, ev.event_id, ev.event_time)
            serialized, ev_warnings = self._serialize_event(ev)
            outbound.append(serialized)
            warnings.extend(ev_warnings)

        if not outbound:
            return CapiDispatchResultDTO(
                pixel_id=req.pixel_id,
                dispatched_count=0,
                dedup_skipped_count=skipped,
                events_received=0,
                emq_warnings=tuple(sorted(set(warnings))),
            )

        body: Dict[str, Any] = {"data": outbound}
        if req.test_event_code and not req.is_production:
            body["test_event_code"] = req.test_event_code

        try:
            resp = self._client.request(
                "POST",
                f"{req.pixel_id}/events",
                json_body=body,
                is_mutation=True,
            )
        except BucCircuitOpenError:
            if self._task_queue is not None:
                self._task_queue.push_task(
                    f"{req.pixel_id}/events",
                    json.dumps(body),
                    priority=10,
                )
                return CapiDispatchResultDTO(
                    pixel_id=req.pixel_id,
                    dispatched_count=0,
                    dedup_skipped_count=skipped,
                    events_received=0,
                    deferred_to_queue=True,
                    emq_warnings=tuple(sorted(set(warnings))),
                )
            raise

        return CapiDispatchResultDTO(
            pixel_id=req.pixel_id,
            dispatched_count=len(outbound),
            dedup_skipped_count=skipped,
            events_received=int(resp.get("events_received", 0)),
            fbtrace_id=str(resp["fbtrace_id"]) if resp.get("fbtrace_id") else None,
            deferred_to_queue=False,
            emq_warnings=tuple(sorted(set(warnings))),
        )

    def dispatch_crm_lead_event(self, ev: CrmCapiLeadEventDTO) -> CapiDispatchResultDTO:
        """Dispatch a Conversion Leads CRM event (MQL -> SQL -> ClosedWon) with unhashed lead_id."""
        if getattr(ev, "is_production", False) and (getattr(ev, "test_event_code", "") or "").strip():
            raise ValueError(
                "PREVIEW_PROD_TEST_EVENT_CODE_LEAK: test_event_code is forbidden on production CRM CAPI events."
            )
        self._evict_expired(self._clock_epoch())
        dedup_key = (ev.dataset_id, ev.stage.value, ev.event_id)
        if dedup_key in self._seen_events:
            return CapiDispatchResultDTO(
                pixel_id=ev.dataset_id,
                dispatched_count=0,
                dedup_skipped_count=1,
                events_received=0,
            )
        self._seen_events[dedup_key] = ev.event_time

        user_data: Dict[str, Any] = {}
        if ev.lead_id is not None:
            user_data["lead_id"] = ev.lead_id
        if ev.ctwa_clid:
            user_data["ctwa_clid"] = ev.ctwa_clid
        if ev.external_id_sha256:
            user_data["external_id"] = [sha256_hex(ev.external_id_sha256)]

        custom_data: Dict[str, Any] = {
            "event_source": ev.event_source,
            "lead_event_source": ev.lead_event_source,
        }
        if ev.value is not None:
            custom_data["value"] = float(ev.value.quantize(_Q2, rounding=ROUND_HALF_UP))
            custom_data["currency"] = ev.currency.strip().upper()

        body = {
            "data": [
                {
                    "event_name": ev.stage.value,
                    "event_time": ev.event_time,
                    "event_id": ev.event_id,
                    "action_source": ev.action_source,
                    "user_data": user_data,
                    "custom_data": custom_data,
                }
            ]
        }
        resp = self._client.request(
            "POST",
            f"{ev.dataset_id}/events",
            json_body=body,
            is_mutation=True,
        )
        return CapiDispatchResultDTO(
            pixel_id=ev.dataset_id,
            dispatched_count=1,
            dedup_skipped_count=0,
            events_received=int(resp.get("events_received", 0)),
            fbtrace_id=str(resp["fbtrace_id"]) if resp.get("fbtrace_id") else None,
        )


class MetaCampaignGateway:
    """Marketing API v27.0 OUTCOME_SALES builder, budget_schedules & Saga rollback gateway."""

    def __init__(self, client: MetaGraphV27Client) -> None:
        self._client = client

    def _rollback_objects(
        self,
        created_ids: List[str],
        *,
        failed_step: str,
        error_message: str,
    ) -> SagaRollbackReceiptDTO:
        """Compensating Saga rollback: DELETE each created object with ARCHIVED fallback."""
        rolled_back: List[str] = []
        all_ok = True
        for obj_id in reversed(created_ids):
            try:
                self._client.request("DELETE", obj_id, is_mutation=True)
                rolled_back.append(obj_id)
            except MetaApiError as del_err:
                _logger.warning("Saga DELETE failed for %s (%s); trying ARCHIVED fallback", obj_id, del_err)
                try:
                    self._client.request(
                        "POST",
                        obj_id,
                        json_body={"status": "ARCHIVED"},
                        is_mutation=True,
                    )
                    rolled_back.append(obj_id)
                except MetaApiError as arch_err:
                    _logger.error("Saga ARCHIVED fallback failed for %s: %s", obj_id, arch_err)
                    all_ok = False
        return SagaRollbackReceiptDTO(
            failed_step=failed_step,
            error_message=error_message,
            created_object_ids=tuple(created_ids),
            rolled_back_ids=tuple(rolled_back),
            rollback_succeeded=all_ok,
        )

    def create_outcome_sales_campaign(
        self,
        spec: OutcomeSalesSpecDTO,
        *,
        gross_margin_ratio: Optional[Decimal] = None,
    ) -> OutcomeSalesResultDTO:
        """Create unified OUTCOME_SALES campaign + Advantage+ ad set with Saga rollback on failure."""
        created_ids: List[str] = []
        daily_minor = to_minor_units(spec.daily_budget) if spec.daily_budget is not None else None
        lifetime_minor = to_minor_units(spec.lifetime_budget) if spec.lifetime_budget is not None else None

        campaign_payload: Dict[str, Any] = {
            "name": spec.campaign_name,
            "objective": "OUTCOME_SALES",
            "status": spec.status,
            "special_ad_categories": list(spec.special_ad_categories),
            "bid_strategy": spec.bid_strategy.value,
        }
        if daily_minor is not None:
            campaign_payload["daily_budget"] = daily_minor
        if lifetime_minor is not None:
            campaign_payload["lifetime_budget"] = lifetime_minor

        camp_resp = self._client.request(
            "POST",
            f"act_{spec.ad_account_id}/campaigns",
            json_body=campaign_payload,
            is_mutation=True,
        )
        campaign_id = str(camp_resp["id"])
        created_ids.append(campaign_id)

        targeting_automation: Dict[str, Any] = {"advantage_audience": spec.advantage_audience}
        if spec.restrict_mobile_devices_v27:
            targeting_automation["individual_setting"] = {"device": 0}

        targeting: Dict[str, Any] = {
            "geo_locations": {"countries": [c.upper() for c in spec.countries]},
            "targeting_automation": targeting_automation,
        }
        if spec.excluded_custom_audience_ids:
            targeting["excluded_custom_audiences"] = [
                {"id": cid} for cid in spec.excluded_custom_audience_ids
            ]

        adset_payload: Dict[str, Any] = {
            "name": spec.adset_name,
            "campaign_id": campaign_id,
            "status": spec.status,
            "billing_event": "IMPRESSIONS",
            "optimization_goal": "OFFSITE_CONVERSIONS",
            "promoted_object": {
                "pixel_id": spec.pixel_id,
                "custom_event_type": spec.custom_event_type,
            },
            "targeting": targeting,
        }
        if spec.bid_amount is not None:
            adset_payload["bid_amount"] = to_minor_units(spec.bid_amount)
        if spec.roas_average_floor is not None:
            roas_bps = int((spec.roas_average_floor * Decimal("10000")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
            adset_payload["bid_constraints"] = {"roas_average_floor": roas_bps}
        if spec.start_time:
            adset_payload["start_time"] = spec.start_time
        if spec.end_time:
            adset_payload["end_time"] = spec.end_time

        try:
            adset_resp = self._client.request(
                "POST",
                f"act_{spec.ad_account_id}/adsets",
                json_body=adset_payload,
                is_mutation=True,
            )
            adset_id = str(adset_resp["id"])
            created_ids.append(adset_id)
        except MetaApiError as exc:
            receipt = self._rollback_objects(
                created_ids,
                failed_step="create_adset",
                error_message=str(exc),
            )
            raise MetaSagaRollbackError(receipt) from exc

        try:
            verify_resp = self._client.request(
                "GET",
                campaign_id,
                params={"fields": "id,status,objective,smart_promotion_type,advantage_state_info"},
            )
        except MetaApiError as exc:
            receipt = self._rollback_objects(
                created_ids,
                failed_step="verify_advantage_state",
                error_message=str(exc),
            )
            raise MetaSagaRollbackError(receipt) from exc

        state_raw = str(
            (verify_resp.get("advantage_state_info") or {}).get(
                "advantage_state", AdvantageState.DISABLED.value
            )
        )
        try:
            adv_state = AdvantageState(state_raw)
        except ValueError:
            adv_state = AdvantageState.DISABLED

        break_even: Optional[Decimal] = None
        if gross_margin_ratio is not None and gross_margin_ratio > _ZERO:
            break_even = (_ONE / gross_margin_ratio).quantize(_Q4, rounding=ROUND_HALF_UP)

        return OutcomeSalesResultDTO(
            campaign_id=campaign_id,
            adset_id=adset_id,
            status=str(verify_resp.get("status", spec.status)),
            advantage_state=adv_state,
            is_advantage_plus_sales=(adv_state == AdvantageState.ADVANTAGE_PLUS_SALES),
            daily_budget_minor_units=daily_minor,
            lifetime_budget_minor_units=lifetime_minor,
            break_even_roas_estimate=break_even,
        )

    def attach_budget_schedule(self, spec: BudgetScheduleSpecDTO) -> BudgetScheduleSpecDTO:
        """POST /{target_object_id}/budget_schedules and verify via GET read-back."""
        payload = {
            "budget_value": spec.budget_value,
            "budget_value_type": spec.budget_value_type,
            "time_start": spec.time_start,
            "time_end": spec.time_end,
        }
        self._client.request(
            "POST",
            f"{spec.target_object_id}/budget_schedules",
            json_body=payload,
            is_mutation=True,
            edit_object_id=spec.target_object_id,
        )
        readback = self._client.request(
            "GET",
            spec.target_object_id,
            params={"fields": "id,is_budget_schedule_enabled,budget_schedule_specs"},
        )
        specs_list = readback.get("budget_schedule_specs")
        matched = False
        if isinstance(specs_list, list):
            for entry in specs_list:
                if (
                    isinstance(entry, Mapping)
                    and int(entry.get("time_start", -1)) == spec.time_start
                    and int(entry.get("time_end", -1)) == spec.time_end
                ):
                    matched = True
                    break
        verified = bool(readback.get("is_budget_schedule_enabled", False)) and matched
        return BudgetScheduleSpecDTO(
            target_object_id=spec.target_object_id,
            budget_value=spec.budget_value,
            budget_value_type=spec.budget_value_type,
            time_start=spec.time_start,
            time_end=spec.time_end,
            min_roas_floor=spec.min_roas_floor,
            verified_in_readback=verified,
        )

    def pause_object(self, object_id: str) -> Dict[str, Any]:
        """Pause any campaign, ad set, or ad with 30-second per-object edit spacing."""
        return self._client.request(
            "POST",
            object_id,
            json_body={"status": "PAUSED"},
            is_mutation=True,
            edit_object_id=object_id,
        )
