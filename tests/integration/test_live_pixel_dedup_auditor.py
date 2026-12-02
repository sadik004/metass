from __future__ import annotations

import asyncio
from decimal import Decimal
from typing import Any, Callable

from cortexa.session.live_pixel_dedup_auditor import (
    CapiEventRecord,
    LivePixelDedupAuditor,
)
from cortexa.session.meta_ads_browser_bridge import MetaAdsBrowserBridge


class _FakeRequest:
    def __init__(
        self,
        url: str,
        *,
        method: str = "GET",
        post_data: str | None = None,
        headers: dict[str, str] | None = None,
        raise_on_post_data: bool = False,
    ) -> None:
        self.url = url
        self.method = method
        self._post_data = post_data
        self.headers = headers or {}
        self._raise_on_post_data = raise_on_post_data

    @property
    def post_data(self) -> str | None:
        if self._raise_on_post_data:
            raise RuntimeError("binary body unreadable")
        return self._post_data


class _FakePage:
    def __init__(self, url: str = "https://shop.example.com/checkout") -> None:
        self.url = url
        self._listeners: dict[str, list[Callable[[Any], None]]] = {}
        self.goto_calls: list[tuple[str, str, int]] = []

    def on(self, event: str, handler: Callable[[Any], None]) -> None:
        self._listeners.setdefault(event, []).append(handler)

    def remove_listener(self, event: str, handler: Callable[[Any], None]) -> None:
        handlers = self._listeners.get(event, [])
        if handler in handlers:
            handlers.remove(handler)

    def emit_request(self, req: _FakeRequest) -> None:
        for handler in list(self._listeners.get("request", [])):
            handler(req)

    async def goto(self, url: str, wait_until: str = "networkidle", timeout: int = 30000) -> None:
        self.goto_calls.append((url, wait_until, timeout))
        self.url = url


def test_get_and_post_tr_parsing_and_perfect_capi_dedup() -> None:
    async def _run() -> None:
        page = _FakePage()
        auditor = MetaAdsBrowserBridge.create_pixel_dedup_auditor(page)
        async with auditor:
            page.emit_request(
                _FakeRequest(
                    "https://www.facebook.com/tr/?id=1234567890&ev=PageView&eid=pv_001"
                    "&fbp=fb.1.1700000000.111&fbc=fb.1.1700000000.AbCd",
                    method="GET",
                )
            )
            page.emit_request(
                _FakeRequest(
                    "https://www.facebook.com/tr/",
                    method="POST",
                    headers={"content-type": "application/x-www-form-urlencoded"},
                    post_data="id=1234567890&ev=Purchase&event_id=pur_001&cd[value]=149.95&cd[currency]=usd",
                )
            )
            # Non-Meta URL should be ignored
            page.emit_request(_FakeRequest("https://analytics.google.com/g/collect?v=2", method="POST"))

        report = auditor.build_report(
            capi_events=[
                CapiEventRecord(event_name="PageView", event_id="pv_001", pixel_id="1234567890"),
                CapiEventRecord(
                    event_name="Purchase",
                    event_id="pur_001",
                    pixel_id="1234567890",
                    value=Decimal("149.95"),
                    currency="USD",
                ),
            ]
        )
        assert report.total_tr_requests == 2
        assert report.audited_events == 2
        assert report.unique_pixel_ids == ["1234567890"]
        assert report.matched_pixel_capi_pairs == 2
        assert report.dedup_rate_pct == Decimal("100.00")
        assert report.passed is True
        assert report.summary_flags == []
        assert report.events[1].value == Decimal("149.95")
        assert report.events[1].currency == "USD"

    asyncio.run(_run())


def test_duplicate_firing_and_missing_eid_detection() -> None:
    async def _run() -> None:
        page = _FakePage("https://shop.example.com/thank-you")
        auditor = LivePixelDedupAuditor(page)
        async with auditor:
            # Double-fire with distinct event_ids -> double-counting risk!
            page.emit_request(
                _FakeRequest("https://www.facebook.com/tr/?id=111&ev=Purchase&eid=e1&cd[value]=50&cd[currency]=USD")
            )
            page.emit_request(
                _FakeRequest("https://www.facebook.com/tr/?id=111&ev=Purchase&eid=e2&cd[value]=50&cd[currency]=USD")
            )
            # Missing eid on AddToCart
            page.emit_request(
                _FakeRequest("https://www.facebook.com/tr/?id=111&ev=AddToCart&cd[value]=25&cd[currency]=USD")
            )

        report = auditor.build_report()
        assert report.passed is False
        assert len(report.missing_eid_events) == 1
        assert len(report.duplicate_findings) == 1
        assert report.duplicate_findings[0].reason == "duplicate_distinct_event_ids"
        assert report.duplicate_findings[0].count == 2
        assert "MISSING_EVENT_ID:1" in report.summary_flags
        assert "DUPLICATE_EVENTS:1" in report.summary_flags

    asyncio.run(_run())


def test_capi_mismatches_and_post_data_warning_audit_trail() -> None:
    async def _run() -> None:
        page = _FakePage("https://shop.example.com/cart")
        async def _post_load(p: _FakePage) -> None:
            p.emit_request(
                _FakeRequest(
                    "https://www.facebook.com/tr/?id=222&ev=InitiateCheckout&eid=ic_1&cd[value]=100.00&cd[currency]=USD"
                )
            )
            p.emit_request(
                _FakeRequest(
                    "https://www.facebook.com/tr/?id=222&ev=ViewContent",
                    method="POST",
                    raise_on_post_data=True,
                )
            )

        report = await MetaAdsBrowserBridge.audit_playwright_pixel_dedup(
            page,
            "https://shop.example.com/cart",
            post_load_action=_post_load,
            capi_events=[
                CapiEventRecord(
                    event_name="InitiateCheckout",
                    event_id="ic_1",
                    value=Decimal("90.00"),
                    currency="USD",
                ),
                CapiEventRecord(
                    event_name="Purchase",
                    event_id="capi_only_1",
                    value=Decimal("100.00"),
                    currency="USD",
                ),
            ],
        )
        assert report.passed is False
        assert any("tr_post_data_read_failed" in w for w in report.warnings)
        mismatch_types = {m.mismatch_type for m in report.capi_mismatches}
        assert "value_currency_mismatch" in mismatch_types
        assert "capi_only" in mismatch_types
        assert "pixel_missing_event_id" in mismatch_types

    asyncio.run(_run())
