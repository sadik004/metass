from __future__ import annotations

import json
import re
import time
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from typing import TYPE_CHECKING, Any, Literal, Sequence
from urllib.parse import parse_qs, urlsplit

from pydantic import BaseModel, ConfigDict, Field

if TYPE_CHECKING:
    from playwright.async_api import Page, Request


_MULTIPART_FIELD_RE = re.compile(
    r'Content-Disposition:\s*form-data;\s*name="(?P<name>[^"]+)"\r?\n\r?\n(?P<value>.*?)(?=\r?\n--|\Z)',
    re.DOTALL,
)


class PixelTrEvent(BaseModel):
    """Parsed Meta Pixel /tr/ network event captured from Playwright."""

    model_config = ConfigDict(frozen=True)

    timestamp: float
    method: str
    request_url: str
    page_url: str | None = None
    pixel_id: str | None = None
    ev: str | None = None
    eid: str | None = None
    event_id: str | None = None
    resolved_event_id: str | None = None
    fbp: str | None = None
    fbc: str | None = None
    value: Decimal | None = None
    currency: str | None = None
    raw_params: dict[str, str] = Field(default_factory=dict)


class CapiEventRecord(BaseModel):
    """Server-side Meta CAPI event record used for Pixel+CAPI dedup comparison."""

    model_config = ConfigDict(frozen=True)

    event_name: str
    event_id: str | None = None
    pixel_id: str | None = None
    event_time: float | None = None
    fbp: str | None = None
    fbc: str | None = None
    value: Decimal | None = None
    currency: str | None = None


class DuplicateEventFinding(BaseModel):
    """Detected same-page duplicate Pixel firing (double-counting risk)."""

    model_config = ConfigDict(frozen=True)

    pixel_id: str | None
    ev: str
    page_url: str | None
    count: int
    event_ids: list[str | None]
    distinct_event_ids: int
    time_span_sec: float
    reason: Literal[
        "duplicate_same_event_id",
        "duplicate_distinct_event_ids",
        "duplicate_missing_event_id",
    ]


class CapiDedupMismatch(BaseModel):
    """Detected mismatch between browser Pixel event and server CAPI event."""

    model_config = ConfigDict(frozen=True)

    mismatch_type: Literal[
        "pixel_only",
        "capi_only",
        "event_name_mismatch",
        "value_currency_mismatch",
        "pixel_missing_event_id",
        "capi_missing_event_id",
        "dedup_window_exceeded",
    ]
    event_id: str | None = None
    pixel_ev: str | None = None
    capi_event_name: str | None = None
    pixel_value: Decimal | None = None
    capi_value: Decimal | None = None
    pixel_currency: str | None = None
    capi_currency: str | None = None
    detail: str


class PixelDedupAuditReport(BaseModel):
    """Structured audit report for Meta Pixel /tr/ eid & CAPI deduplication."""

    model_config = ConfigDict(frozen=True)

    total_tr_requests: int
    audited_events: int
    unique_pixel_ids: list[str]
    events: list[PixelTrEvent]
    missing_eid_events: list[PixelTrEvent]
    duplicate_findings: list[DuplicateEventFinding]
    capi_mismatches: list[CapiDedupMismatch]
    matched_pixel_capi_pairs: int
    dedup_rate_pct: Decimal | None = None
    passed: bool
    summary_flags: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class LivePixelDedupAuditor:
    """Async Playwright auditor for Meta Pixel facebook.com/tr interception & CAPI deduplication."""

    def __init__(
        self,
        page: Page | Any,
        *,
        duplicate_window_sec: float = 5.0,
        dedup_pass_threshold_pct: Decimal = Decimal("95.00"),
        ignored_events: frozenset[str] = frozenset({"Microdata", "SubscribedButtonClick"}),
        extra_tr_hosts: frozenset[str] = frozenset(),
    ) -> None:
        self._page = page
        self._duplicate_window_sec = duplicate_window_sec
        self._dedup_pass_threshold_pct = dedup_pass_threshold_pct
        self._ignored_events = ignored_events
        self._extra_tr_hosts = frozenset(h.lower() for h in extra_tr_hosts)
        self._events: list[PixelTrEvent] = []
        self._warnings: list[str] = []
        self._attached: bool = False

    async def start(self) -> None:
        if not self._attached:
            self._page.on("request", self._handle_request)
            self._attached = True

    async def stop(self) -> None:
        if self._attached:
            self._page.remove_listener("request", self._handle_request)
            self._attached = False

    async def __aenter__(self) -> LivePixelDedupAuditor:
        await self.start()
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        await self.stop()

    def clear(self) -> None:
        self._events.clear()
        self._warnings.clear()

    @property
    def events(self) -> tuple[PixelTrEvent, ...]:
        return tuple(self._events)

    def _is_meta_tr_url(self, url: str) -> bool:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower()
        path = parts.path or ""
        host_match = (
            host == "facebook.com"
            or host.endswith(".facebook.com")
            or host in self._extra_tr_hosts
        )
        return host_match and (path == "/tr" or path.startswith("/tr/"))

    @staticmethod
    def _parse_decimal(raw: str | None) -> Decimal | None:
        if raw is None:
            return None
        cleaned = raw.strip().replace(",", "")
        if not cleaned:
            return None
        try:
            return Decimal(cleaned)
        except InvalidOperation:
            return None

    @staticmethod
    def _flatten_qs(raw_qs: str) -> dict[str, str]:
        parsed = parse_qs(raw_qs, keep_blank_values=False)
        return {k: vals[-1].strip() for k, vals in parsed.items() if vals and vals[-1].strip()}

    @classmethod
    def _parse_post_body(
        cls,
        body: str | None,
        content_type: str,
        warnings: list[str] | None = None,
    ) -> dict[str, str]:
        if not body:
            return {}
        ct = content_type.lower()
        if "application/json" in ct or body.lstrip().startswith("{"):
            try:
                loaded = json.loads(body)
                if isinstance(loaded, dict):
                    return cls._flatten_json(loaded)
            except json.JSONDecodeError as exc:
                if warnings is not None:
                    warnings.append(f"tr_post_json_decode_fallback: {exc}")
        if "multipart/form-data" in ct or "Content-Disposition:" in body:
            extracted: dict[str, str] = {}
            for match in _MULTIPART_FIELD_RE.finditer(body):
                name = match.group("name").strip()
                val = match.group("value").strip()
                if name and val:
                    extracted[name] = val
            if extracted:
                return extracted
        return cls._flatten_qs(body)

    @classmethod
    def _flatten_json(cls, data: dict[str, Any], prefix: str = "") -> dict[str, str]:
        out: dict[str, str] = {}
        for k, v in data.items():
            key = f"{prefix}[{k}]" if prefix else str(k)
            if isinstance(v, dict):
                out.update(cls._flatten_json(v, prefix=key))
            elif v is not None:
                text = str(v).strip()
                if text:
                    out[key] = text
        return out

    def _handle_request(self, request: Request | Any) -> None:
        url = request.url
        if not self._is_meta_tr_url(url):
            return

        parts = urlsplit(url)
        params = self._flatten_qs(parts.query)

        if request.method.upper() == "POST":
            post_data: str | None = None
            try:
                post_data = request.post_data
            except Exception as exc:
                self._warnings.append(f"tr_post_data_read_failed: {type(exc).__name__}: {exc}")
            content_type = request.headers.get("content-type", "")
            params.update(self._parse_post_body(post_data, content_type, self._warnings))

        eid = params.get("eid")
        event_id = params.get("event_id")
        resolved_eid = eid or event_id
        cookie_hdr = request.headers.get("cookie", "") if hasattr(request, "headers") else ""
        cookies_map: dict[str, str] = {}
        if cookie_hdr:
            for part in cookie_hdr.split(";"):
                if "=" in part:
                    ck, cv = part.split("=", 1)
                    cookies_map[ck.strip()] = cv.strip()
        fbp = params.get("fbp") or params.get("ud[fbp]") or cookies_map.get("_fbp")
        fbc = params.get("fbc") or params.get("ud[fbc]") or cookies_map.get("_fbc")
        value = self._parse_decimal(params.get("cd[value]") or params.get("value"))
        currency_raw = params.get("cd[currency]") or params.get("currency")
        currency = currency_raw.upper() if currency_raw else None

        self._events.append(
            PixelTrEvent(
                timestamp=time.time(),
                method=request.method.upper(),
                request_url=url,
                page_url=params.get("dl") or self._page.url,
                pixel_id=params.get("id"),
                ev=params.get("ev"),
                eid=eid,
                event_id=event_id,
                resolved_event_id=resolved_eid,
                fbp=fbp,
                fbc=fbc,
                value=value,
                currency=currency,
                raw_params=params,
            )
        )

    def _detect_duplicates(self, audited: list[PixelTrEvent]) -> list[DuplicateEventFinding]:
        grouped: dict[tuple[str | None, str, str | None], list[PixelTrEvent]] = defaultdict(list)
        for ev in audited:
            if ev.ev:
                grouped[(ev.pixel_id, ev.ev, ev.page_url)].append(ev)

        findings: list[DuplicateEventFinding] = []
        for (pixel_id, ev_name, page_url), items in grouped.items():
            items.sort(key=lambda e: e.timestamp)
            cluster: list[PixelTrEvent] = []
            for item in items:
                if not cluster or (item.timestamp - cluster[0].timestamp) <= self._duplicate_window_sec:
                    cluster.append(item)
                else:
                    if len(cluster) > 1:
                        findings.append(self._make_duplicate_finding(pixel_id, ev_name, page_url, cluster))
                    cluster = [item]
            if len(cluster) > 1:
                findings.append(self._make_duplicate_finding(pixel_id, ev_name, page_url, cluster))
        return findings

    @staticmethod
    def _make_duplicate_finding(
        pixel_id: str | None,
        ev_name: str,
        page_url: str | None,
        cluster: list[PixelTrEvent],
    ) -> DuplicateEventFinding:
        eids = [e.resolved_event_id for e in cluster]
        non_null = {eid for eid in eids if eid}
        if not non_null or any(not eid for eid in eids):
            reason: Literal[
                "duplicate_same_event_id",
                "duplicate_distinct_event_ids",
                "duplicate_missing_event_id",
            ] = "duplicate_missing_event_id"
        elif len(non_null) == 1:
            reason = "duplicate_same_event_id"
        else:
            reason = "duplicate_distinct_event_ids"

        return DuplicateEventFinding(
            pixel_id=pixel_id,
            ev=ev_name,
            page_url=page_url,
            count=len(cluster),
            event_ids=eids,
            distinct_event_ids=len(non_null),
            time_span_sec=round(cluster[-1].timestamp - cluster[0].timestamp, 3),
            reason=reason,
        )

    def _compare_capi(
        self,
        audited: list[PixelTrEvent],
        capi_events: Sequence[CapiEventRecord],
    ) -> tuple[list[CapiDedupMismatch], int, Decimal | None]:
        if not capi_events:
            return [], 0, None

        mismatches: list[CapiDedupMismatch] = []
        scoped_by_pixel = any(p.pixel_id for p in audited) and any(c.pixel_id for c in capi_events)
        pixel_by_id: dict[tuple[str | None, str], PixelTrEvent] = {}
        for p in audited:
            if not p.resolved_event_id:
                mismatches.append(
                    CapiDedupMismatch(
                        mismatch_type="pixel_missing_event_id",
                        pixel_ev=p.ev,
                        pixel_value=p.value,
                        pixel_currency=p.currency,
                        detail=f"Browser Pixel event '{p.ev}' missing eid/event_id; cannot deduplicate with CAPI.",
                    )
                )
            else:
                pkey = (p.pixel_id if scoped_by_pixel else None, p.resolved_event_id)
                if pkey not in pixel_by_id:
                    pixel_by_id[pkey] = p

        capi_by_id: dict[tuple[str | None, str], CapiEventRecord] = {}
        for c in capi_events:
            if not c.event_id:
                mismatches.append(
                    CapiDedupMismatch(
                        mismatch_type="capi_missing_event_id",
                        capi_event_name=c.event_name,
                        capi_value=c.value,
                        capi_currency=c.currency.upper() if c.currency else None,
                        detail=f"CAPI event '{c.event_name}' missing event_id; cannot deduplicate with Pixel.",
                    )
                )
            else:
                ckey = (c.pixel_id if scoped_by_pixel else None, c.event_id)
                if ckey not in capi_by_id:
                    capi_by_id[ckey] = c

        matched_pairs = 0
        all_ids = set(pixel_by_id) | set(capi_by_id)
        for key in sorted(all_ids, key=lambda k: (k[0] or "", k[1])):
            _, eid = key
            p = pixel_by_id.get(key)
            c = capi_by_id.get(key)
            if p and not c:
                mismatches.append(
                    CapiDedupMismatch(
                        mismatch_type="pixel_only",
                        event_id=eid,
                        pixel_ev=p.ev,
                        pixel_value=p.value,
                        pixel_currency=p.currency,
                        detail=f"Pixel event '{p.ev}' (event_id={eid}) has no matching CAPI event.",
                    )
                )
            elif c and not p:
                mismatches.append(
                    CapiDedupMismatch(
                        mismatch_type="capi_only",
                        event_id=eid,
                        capi_event_name=c.event_name,
                        capi_value=c.value,
                        capi_currency=c.currency.upper() if c.currency else None,
                        detail=f"CAPI event '{c.event_name}' (event_id={eid}) has no matching browser Pixel event.",
                    )
                )
            elif p and c:
                c_curr = c.currency.upper() if c.currency else None
                if (p.ev or "").strip() != c.event_name.strip():
                    mismatches.append(
                        CapiDedupMismatch(
                            mismatch_type="event_name_mismatch",
                            event_id=eid,
                            pixel_ev=p.ev,
                            capi_event_name=c.event_name,
                            detail=f"Shared event_id={eid} has Pixel ev='{p.ev}' vs CAPI event_name='{c.event_name}'.",
                        )
                    )
                    continue

                if c.event_time is not None and abs(p.timestamp - c.event_time) > 172800.0:
                    mismatches.append(
                        CapiDedupMismatch(
                            mismatch_type="dedup_window_exceeded",
                            event_id=eid,
                            pixel_ev=p.ev,
                            capi_event_name=c.event_name,
                            detail=(
                                f"Matched {p.ev} (event_id={eid}) exceeds Meta's 48h (172800s) dedup window: "
                                f"delta={round(abs(p.timestamp - c.event_time), 1)}s."
                            ),
                        )
                    )
                    continue

                matched_pairs += 1
                if p.value != c.value or p.currency != c_curr:
                    mismatches.append(
                        CapiDedupMismatch(
                            mismatch_type="value_currency_mismatch",
                            event_id=eid,
                            pixel_ev=p.ev,
                            capi_event_name=c.event_name,
                            pixel_value=p.value,
                            capi_value=c.value,
                            pixel_currency=p.currency,
                            capi_currency=c_curr,
                            detail=(
                                f"Matched {p.ev} (event_id={eid}) has payload drift: "
                                f"Pixel=({p.value} {p.currency}) vs CAPI=({c.value} {c_curr})."
                            ),
                        )
                    )

        total_expected = (
            len(all_ids)
            + sum(1 for p in audited if not p.resolved_event_id)
            + sum(1 for c in capi_events if not c.event_id)
        )
        dedup_rate = (
            (Decimal(matched_pairs) / Decimal(total_expected) * Decimal("100")).quantize(Decimal("0.01"))
            if total_expected > 0
            else Decimal("0.00")
        )
        return mismatches, matched_pairs, dedup_rate

    def build_report(
        self,
        capi_events: Sequence[CapiEventRecord] | None = None,
    ) -> PixelDedupAuditReport:
        audited = [e for e in self._events if (e.ev or "") not in self._ignored_events]
        missing_eid = [e for e in audited if not e.resolved_event_id]
        duplicates = self._detect_duplicates(audited)
        capi_mismatches, matched_pairs, dedup_rate = self._compare_capi(audited, capi_events or ())

        flags: list[str] = []
        if not audited:
            flags.append("NO_PIXEL_EVENTS_CAPTURED")
        if missing_eid:
            flags.append(f"MISSING_EVENT_ID:{len(missing_eid)}")
        if duplicates:
            flags.append(f"DUPLICATE_EVENTS:{len(duplicates)}")
        if capi_mismatches:
            flags.append(f"CAPI_DEDUP_MISMATCHES:{len(capi_mismatches)}")
        if dedup_rate is not None and dedup_rate < self._dedup_pass_threshold_pct:
            flags.append(f"DEDUP_BELOW_THRESHOLD:{dedup_rate}%")

        passed = (
            bool(audited)
            and not missing_eid
            and not duplicates
            and not capi_mismatches
            and (dedup_rate is None or dedup_rate >= self._dedup_pass_threshold_pct)
        )

        return PixelDedupAuditReport(
            total_tr_requests=len(self._events),
            audited_events=len(audited),
            unique_pixel_ids=sorted({e.pixel_id for e in self._events if e.pixel_id}),
            events=list(self._events),
            missing_eid_events=missing_eid,
            duplicate_findings=duplicates,
            capi_mismatches=capi_mismatches,
            matched_pixel_capi_pairs=matched_pairs,
            dedup_rate_pct=dedup_rate,
            passed=passed,
            summary_flags=flags,
            warnings=list(self._warnings),
        )
