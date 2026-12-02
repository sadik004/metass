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
