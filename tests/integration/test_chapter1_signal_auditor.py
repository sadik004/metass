from __future__ import annotations

from decimal import Decimal

from cortexa.contracts.meta_ads_models import CapiDispatchRequestDTO, CapiDispatchResultDTO
from cortexa.gateways.meta_hospital_tools import MetaHospitalMcpRouter
from cortexa.session.chapter1_signal_auditor import (
    PixelEventSample,
    SignalTelemetryInput,
    StoreOrderSample,
    TestEventObservation,
)
from cortexa.session.meta_ads_browser_bridge import MetaAdsBrowserBridge


def test_chapter1_stack_paisa_anomaly_datalayer_and_test_events_audit() -> None:
    telemetry = SignalTelemetryInput(
        site_url="https://shop.example.com/checkout",
        pixel_id="1234567890",
        currency="BDT",
        script_urls=[
            "https://cdn.shopify.com/shopifycloud/checkout-web/assets/app.js",
            "https://sgtm.example.com/gtm.js",
        ],
        network_endpoints=["https://sgtm.example.com/g/collect"],
        datalayer_events=[
            {
                "event": "purchase",
                "ecommerce": {
                    "value": "bad-amount",
                    "currency": "BDT",
                    "items": [],
                },
            }
        ],
        pixel_events=[
            PixelEventSample(
                event_name="Purchase",
                event_id="ord_1001",
                value=Decimal("100000"),
                currency="BDT",
            )
        ],
        store_orders=[
            StoreOrderSample(
                order_id="1001",
                event_id="ord_1001",
                net_amount=Decimal("1000.00"),
                currency="BDT",
            )
        ],
        test_events=[
            TestEventObservation(
                event_name="Purchase",
                event_id="ord_1001",
                connection_method="browser",
                deduplicated=False,
                emq_score=Decimal("8.5"),
            ),
            TestEventObservation(
                event_name="Purchase",
                event_id="ord_1001",
                connection_method="server",
                deduplicated=True,
                emq_score=Decimal("8.8"),
                test_event_code="TEST12345",
            ),
        ],
        production_capi_payloads=[{"event_name": "Purchase", "test_event_code": "TEST12345"}],
    )

    report = MetaAdsBrowserBridge.audit_chapter1_signals(telemetry)
    assert report.overall_passed is False
    assert report.stack_detection.detected_stack in {"sgtm", "shopify_checkout_extensibility"}
    assert any("100" in a.anomaly_type or "cent" in a.anomaly_type.lower() or "paisa" in a.anomaly_type.lower() or "100x" in a.detail.lower() for a in report.value_anomalies)
    assert len(report.datalayer_breaks) == 1
    assert "transaction_id" in report.datalayer_breaks[0].missing_fields
    assert report.datalayer_breaks[0].fix_payload["ecommerce"]["value"] == "0.00"
    assert report.test_events_verification.prod_test_code_leak is True
    assert len(report.priority_fix_plan) >= 1


def test_capi_dispatch_preserves_lead_id_and_ctwa_clid() -> None:
    captured: list[CapiDispatchRequestDTO] = []

    class _StubCapi:
        def dispatch_web_events(self, req: CapiDispatchRequestDTO) -> CapiDispatchResultDTO:
            captured.append(req)
            return CapiDispatchResultDTO(
                pixel_id=req.pixel_id,
                dispatched_count=len(req.events),
                dedup_skipped_count=0,
                events_received=len(req.events),
                emq_warnings=(),
            )

    router = MetaHospitalMcpRouter(meta_access_token="dummy_test_token")
    router._client = object()  # type: ignore[assignment]
    router._capi = _StubCapi()  # type: ignore[assignment]
    router._campaign_gw = object()  # type: ignore[assignment]

    out = router.handle_tool_call(
        "meta_capi_dispatch_safe",
        {
            "pixel_id": "1234567890",
            "is_production": True,
            "events": [
                {
                    "event_name": "Lead",
                    "event_time": 1735689600,
                    "event_id": "lead_ctwa_001",
                    "action_source": "business_messaging",
                    "user_data": {
                        "ph": ["01711000000"],
                        "lead_id": 987654321,
                        "ctwa_clid": "ARAkL12345CTWA",
                    },
                    "custom_data": {
                        "currency": "USD",
                        "value": "50.00",
                    },
                }
            ],
        },
    )
    assert out["ok"] is True
    assert out["data"]["dispatched_count"] == 1
    assert len(captured) == 1
    ud = captured[0].events[0].user_data
    assert ud.lead_id == 987654321
    assert ud.ctwa_clid == "ARAkL12345CTWA"


def test_p0_dedup_clamped_at_100_and_48h_window_and_hybrid_stacks() -> None:
    from cortexa.session.chapter1_signal_auditor import Chapter1SignalAuditor

    telemetry = SignalTelemetryInput(
        site_url="https://shop.example.com/checkout",
        pixel_id="1234567890",
        currency="USD",
        script_urls=[
            "https://cdn.shopify.com/shopifycloud/checkout-web/assets/app.js",
            "https://sgtm.example.com/gtm.js",
        ],
        network_endpoints=["https://sgtm.example.com/g/collect"],
        test_events=[
            TestEventObservation(
                event_name="Purchase",
                event_id="p1",
                connection_method="browser",
                deduplicated=True,
                emq_score=Decimal("8.5"),
                received_at_epoch=1700000000.0,
            ),
            TestEventObservation(
                event_name="Purchase",
                event_id="p1",
                connection_method="server",
                deduplicated=True,
                emq_score=Decimal("8.9"),
                received_at_epoch=1700200000.0,  # > 48h (172800s)
            ),
        ],
    )
    report = Chapter1SignalAuditor().run_audit(telemetry)
    assert report.test_events_verification.dedup_rate_pct <= Decimal("100.00")
    assert report.test_events_verification.verified is False
    assert any("48h" in i for i in report.test_events_verification.issues)
    assert len(report.stack_detection.secondary_stacks) >= 1


def test_crm_capi_supports_ctwa_clid_without_lead_id() -> None:
    captured = []

    class _StubCapi:
        def dispatch_crm_lead_event(self, ev):
            captured.append(ev)
            return CapiDispatchResultDTO(
                pixel_id=ev.dataset_id,
                dispatched_count=1,
                dedup_skipped_count=0,
                events_received=1,
                emq_warnings=(),
            )

    router = MetaHospitalMcpRouter(meta_access_token="dummy_test_token")
    router._client = object()  # type: ignore[assignment]
    router._capi = _StubCapi()  # type: ignore[assignment]
    router._campaign_gw = object()  # type: ignore[assignment]

    out = router.handle_tool_call(
        "meta_capi_dispatch_safe",
        {
            "mode": "crm",
            "crm_event": {
                "dataset_id": "1234567890",
                "event_id": "crm_ctwa_1",
                "event_time": 1735689600,
                "stage": "SQL",
                "ctwa_clid": "ARAkL_CRM_CTWA_999",
                "lead_event_source": "WhatsApp_CRM",
                "value": "75.00",
                "currency": "USD",
            },
        },
    )
    assert out["ok"] is True
    assert captured[0].lead_id is None
    assert captured[0].ctwa_clid == "ARAkL_CRM_CTWA_999"


def test_meta_capi_dispatcher_crm_serializes_ctwa_clid_omits_none_lead_id() -> None:
    from cortexa.contracts.meta_ads_models import CrmCapiLeadEventDTO, CrmLeadStage
    from cortexa.gateways.meta_capi import MetaCapiDispatcher

    sent_bodies: list[dict] = []

    class _FakeClient:
        def request(self, method: str, path: str, *, json_body: dict, is_mutation: bool = False) -> dict:
            sent_bodies.append(json_body)
            return {"events_received": 1, "fbtrace_id": "trace_ok"}

    dispatcher = MetaCapiDispatcher(_FakeClient())  # type: ignore[arg-type]
    ev = CrmCapiLeadEventDTO(
        dataset_id="1234567890",
        event_id="crm_ctwa_only_1",
        event_time=1735689600,
        stage=CrmLeadStage.SQL,
        lead_event_source="WhatsApp_CRM",
        ctwa_clid="ARAkL_WA_ONLY_777",
    )
    res = dispatcher.dispatch_crm_lead_event(ev)
    assert res.events_received == 1
    ud = sent_bodies[0]["data"][0]["user_data"]
    assert "lead_id" not in ud
    assert ud["ctwa_clid"] == "ARAkL_WA_ONLY_777"


def test_chapter1_stape_consent_boolean_guard() -> None:
    from cortexa.session.chapter1_signal_auditor import Chapter1SignalAuditor

    auditor = Chapter1SignalAuditor()
    bad_telemetry = SignalTelemetryInput(
        site_url="https://shop.example.com",
        pixel_id="1174315501626270",
        datalayer_events=[
            {
                "event": "Purchase",
                "event_id": "sh_purchase_1",
                "consent_state": {"ad_storage": "denied", "ad_user_data": False},
                "ecommerce": {
                    "transaction_id": "ord_1",
                    "value": "99.00",
                    "currency": "USD",
                    "items": [{"item_id": "sku_1"}],
                },
            }
        ],
    )
    breaks = auditor.audit_datalayer_schema(bad_telemetry)
    assert len(breaks) == 1
    assert any("truthiness trap" in msg for msg in breaks[0].invalid_fields)

    good_telemetry = SignalTelemetryInput(
        site_url="https://shop.example.com",
        pixel_id="1174315501626270",
        datalayer_events=[
            {
                "event": "Purchase",
                "event_id": "sh_purchase_1",
                "consent_state": {"ad_storage": False, "ad_user_data": False},
                "ecommerce": {
                    "transaction_id": "ord_1",
                    "value": "99.00",
                    "currency": "USD",
                    "items": [{"item_id": "sku_1"}],
                },
            }
        ],
    )
    assert auditor.audit_datalayer_schema(good_telemetry) == []


def test_chapter1_user_data_sha256_and_raw_pii_leak() -> None:
    from cortexa.session.chapter1_signal_auditor import Chapter1SignalAuditor, sha256_normalized

    auditor = Chapter1SignalAuditor()
    valid_payload = {
        "em": sha256_normalized("  Alice@Example.com "),
        "ph": sha256_normalized("+15550109999"),
        "ct": sha256_normalized("Dhaka"),
        "client_user_agent": "Mozilla/5.0",
    }
    res_ok = auditor.audit_user_data_payload(valid_payload)
    assert res_ok.valid is True
    assert res_ok.checked_fields == 4
    assert res_ok.findings == ()

    leaked = {
        "em": "alice@example.com",
        "ph": "not_a_sha256_hex",
    }
    res_bad = auditor.audit_user_data_payload(leaked)
    assert res_bad.valid is False
    codes = {f.code for f in res_bad.findings}
    assert "raw_pii_leak" in codes
    assert "invalid_sha256_hex" in codes


def test_chapter1_custom_data_content_type_and_decimal_strictness() -> None:
    from cortexa.session.chapter1_signal_auditor import Chapter1SignalAuditor

    auditor = Chapter1SignalAuditor()
    ok, parsed, errs = auditor.audit_custom_data(
        {
            "currency": "usd",
            "value": Decimal("1399.90"),
            "content_type": "product",
            "contents": [{"id": "51923888275681", "quantity": 2, "item_price": Decimal("699.95")}],
            "num_items": 2,
        }
    )
    assert ok is True
    assert errs == []
    assert parsed is not None
    assert parsed.currency == "USD"

    ok_float, _, errs_float = auditor.audit_custom_data(
        {
            "currency": "USD",
            "value": 99.95,
            "content_type": "product",
            "contents": [{"id": "sku_1", "quantity": 1}],
        }
    )
    assert ok_float is False
    assert any("float" in e for e in errs_float)


def test_chapter1_gtm_api_v2_client_and_live_signal_probe() -> None:
    import httpx
    from cortexa.session.chapter1_live_clients import GtmApiV2Client, LiveSignalProbe

    def gtm_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/tags"):
            return httpx.Response(
                200,
                json={"tag": [{"tagId": "1", "name": "FB CAPI", "blockingTriggerId": ["99"]}]},
            )
        if request.url.path.endswith("/triggers"):
            return httpx.Response(
                200,
                json={"trigger": [{"triggerId": "99", "name": "Consent Denied", "type": "customEvent"}]},
            )
        return httpx.Response(404)

    gtm_client = GtmApiV2Client(
        access_token="test-token",
        client=httpx.Client(base_url="https://tagmanager.googleapis.com/tagmanager/v2", transport=httpx.MockTransport(gtm_handler)),
    )
    snap = gtm_client.audit_container_workspace("acc1", "cont1", "ws1")
    assert "99" in snap.blocking_trigger_ids
    assert len(snap.tags) == 1

    def probe_handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(200, text="<script>gtag('consent','default',{'ad_storage':'denied'});</script>")
        if "facebook.net" in str(request.url):
            return httpx.Response(403)
        return httpx.Response(200)

    probe = LiveSignalProbe(
        tracker_urls=[
            "https://connect.facebook.net/en_US/fbevents.js",
            "https://ijzjdzko.usw.stape.io/data",
        ],
        client=httpx.Client(transport=httpx.MockTransport(probe_handler)),
    )
    probe_res = probe.probe("https://shop.example.com/?fbclid=IwAR2Test123")
    assert probe_res.fbclid_present is True
    assert probe_res.fbclid_value == "IwAR2Test123"
    assert probe_res.consent_signals["ad_storage"] == "denied"
    assert probe_res.block_ratio == Decimal("0.5")


def test_chapter1_live_v27_capi_verifier_retries_and_dedup() -> None:
    import httpx
    from cortexa.session.chapter1_live_clients import CapiEventPayload, LiveV27CapiVerifier
    from cortexa.session.chapter1_signal_auditor import sha256_normalized

    attempts = {"count": 0}

    def capi_handler(request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        if attempts["count"] == 1:
            return httpx.Response(429, text="rate limited")
        return httpx.Response(200, json={"events_received": 1, "fbtrace_id": "TRACE_OK"})

    verifier = LiveV27CapiVerifier(
        pixel_id="1174315501626270",
        access_token="EAATest",
        max_retries=3,
        client=httpx.Client(base_url="https://graph.facebook.com/v27.0", transport=httpx.MockTransport(capi_handler)),
        sleep_fn=lambda _: None,
    )
    payload = CapiEventPayload(
        event_name="Purchase",
        event_time=1700000000,
        event_id="sh_purchase_999",
        action_source="website",
        user_data={"em": sha256_normalized("buyer@example.com")},
        custom_data={
            "currency": "USD",
            "value": Decimal("49.99"),
            "content_type": "product",
            "contents": [{"id": "sku_1", "quantity": 1, "item_price": Decimal("49.99")}],
        },
    )
    first = verifier.send_and_verify(payload, browser_event_ids=["sh_purchase_999"], test_event_code="TEST62789")
    assert first.attempts_used == 2
    assert first.accepted_count == 1
    assert first.deduplicated_ok is True

    second = verifier.send_and_verify(payload, browser_event_ids=["sh_purchase_999"], test_event_code="TEST62789")
    assert second.deduplicated_ok is False


def test_chapter1_review_edge_cases_4xx_pagination_nan_and_hex_digits() -> None:
    import httpx
    import pytest
    from cortexa.session.chapter1_live_clients import (
        CapiEventPayload,
        ExternalApiError,
        GtmApiV2Client,
        LiveV27CapiVerifier,
    )
    from cortexa.session.chapter1_signal_auditor import Chapter1SignalAuditor

    auditor = Chapter1SignalAuditor()
    # All-digit 64-char SHA-256 hex must not false-positive as raw_phone_detected
    res_hex = auditor.audit_user_data_payload({"ph": "0" * 64})
    assert res_hex.valid is True

    # Decimal NaN / Infinity must be rejected
    for bad_val in (Decimal("NaN"), Decimal("Infinity")):
        ok_bad, _, _ = auditor.audit_custom_data(
            {
                "currency": "USD",
                "value": bad_val,
                "content_type": "product",
                "contents": [{"id": "sku_1", "quantity": 1}],
            }
        )
        assert ok_bad is False

    # GTM API v2 pagination via nextPageToken
    def gtm_paginated_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/tags"):
            token = request.url.params.get("pageToken")
            if token is None:
                return httpx.Response(200, json={"tag": [{"tagId": "1"}], "nextPageToken": "p2"})
            return httpx.Response(200, json={"tag": [{"tagId": "2"}]})
        return httpx.Response(200, json={"trigger": []})

    gtm = GtmApiV2Client(
        access_token="tok",
        client=httpx.Client(
            base_url="https://tagmanager.googleapis.com/tagmanager/v2",
            transport=httpx.MockTransport(gtm_paginated_handler),
        ),
    )
    snap = gtm.audit_container_workspace("a", "c", "w")
    assert [t["tagId"] for t in snap.tags] == ["1", "2"]

    # 400 Bad Request must NOT retry
    calls = {"n": 0}

    def bad_req_handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(400, text="bad payload")

    verifier = LiveV27CapiVerifier(
        pixel_id="1174315501626270",
        access_token="EAATest",
        max_retries=3,
        client=httpx.Client(
            base_url="https://graph.facebook.com/v27.0",
            transport=httpx.MockTransport(bad_req_handler),
        ),
        sleep_fn=lambda _: None,
    )
    payload = CapiEventPayload(
        event_name="Purchase",
        event_time=1700000000,
        event_id="sh_purchase_400",
        action_source="website",
        user_data={"em": "a" * 64},
    )
    with pytest.raises(ExternalApiError) as exc_info:
        verifier.send_and_verify(payload)
    assert exc_info.value.status_code == 400
    assert calls["n"] == 1


def test_chapter1_unhashed_meta_transport_fields_allowed() -> None:
    from cortexa.session.chapter1_signal_auditor import Chapter1SignalAuditor, sha256_normalized

    auditor = Chapter1SignalAuditor()
    ok_res = auditor.audit_user_data_payload(
        {
            "em": sha256_normalized("buyer@example.com"),
            "fbc": "fb.1.1796264093.IwAR2ExamCh2Graph99",
            "fbp": "fb.1.1796264093.9988776655",
            "client_ip_address": "103.108.140.1",
            "client_user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0.0.0",
        }
    )
    assert ok_res.valid is True

    bad_res = auditor.audit_user_data_payload({"fbc": sha256_normalized("fb.1.1796264093.IwAR2")})
    assert bad_res.valid is False
    assert bad_res.findings[0].code == "hashed_transport_field"


def test_chapter1_format_fbc_fbp_13_digit_milliseconds() -> None:
    from cortexa.session.chapter1_signal_auditor import format_fbc, format_fbp

    fbc = format_fbc("IwAR2ExamCh2Graph99", epoch_ms=1796264093123)
    fbp = format_fbp(random_id=9988776655, epoch_ms=1796264093123)
    assert fbc == "fb.1.1796264093123.IwAR2ExamCh2Graph99"
    assert fbp == "fb.1.1796264093123.9988776655"
    assert len(fbc.split(".")[2]) == 13
    assert len(fbp.split(".")[2]) == 13


def test_chapter1_wire_event_numeric_value_and_crm_custom_data() -> None:
    from cortexa.session.chapter1_live_clients import CapiEventPayload, LiveV27CapiVerifier
    from cortexa.session.chapter1_signal_auditor import sha256_normalized

    ev = CapiEventPayload(
        event_name="QualifiedLead",
        event_time=1796265800,
        event_id="crm_sql_wire_001",
        action_source="system_generated",
        user_data={"em": [sha256_normalized("lead@example.com")]},
        custom_data={
            "event_source": "crm",
            "lead_event_source": "Cortexa_CRM",
            "currency": "USD",
            "value": Decimal("150.00"),
        },
    )
    wire = LiveV27CapiVerifier._serialize_wire_event(ev)
    assert wire["custom_data"]["value"] == 150.0
    assert isinstance(wire["custom_data"]["value"], float)
