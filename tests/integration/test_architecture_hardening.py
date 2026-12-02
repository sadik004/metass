"""Integration tests verifying fixes for the 5 Web Gemini architectural & security findings."""

from __future__ import annotations

import io
import json
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from cortexa.contracts.meta_ads_models import (
    BidStrategy,
    CapiEventDTO,
    CapiUserDataDTO,
    CapiDispatchRequestDTO,
    OutcomeSalesSpecDTO,
)
from cortexa.gateways.meta_capi import (
    MetaCampaignGateway,
    MetaCapiDispatcher,
    MetaGraphV27Client,
)
from cortexa.gateways.meta_hospital_tools import MetaHospitalMcpRouter
from cortexa.gateways.sqlite_state_store import SqliteStateStore
from cortexa.session.meta_ads_browser_bridge import MetaAdsBrowserBridge


class _FakeHttpResponse:
    def __init__(self, status: int, body: Dict[str, Any]) -> None:
        self.status = status
        self.headers = {"content-type": "application/json"}
        self._raw = json.dumps(body).encode("utf-8")

    def read(self) -> bytes:
        return self._raw

    def __enter__(self) -> "_FakeHttpResponse":
        return self

    def __exit__(self, *args: Any) -> None:
        return None


def test_bearer_header_no_query_token_and_roas_bid_constraints() -> None:
    captured: List[Dict[str, Any]] = []

    def fake_urlopen(req: Any, timeout: float = 10.0) -> _FakeHttpResponse:
        body_raw = req.data.decode("utf-8") if req.data else None
        captured.append(
            {
                "url": req.full_url,
                "method": req.get_method(),
                "headers": dict(req.header_items()),
                "body": json.loads(body_raw) if body_raw else None,
            }
        )
        if req.full_url.endswith("/campaigns"):
            return _FakeHttpResponse(200, {"id": "camp_9001"})
        if req.full_url.endswith("/adsets"):
            return _FakeHttpResponse(200, {"id": "adset_9001"})
        return _FakeHttpResponse(
            200,
            {
                "id": "camp_9001",
                "status": "PAUSED",
                "advantage_state_info": {"advantage_state": "ADVANTAGE_PLUS_SALES"},
            },
        )

    client = MetaGraphV27Client("EAAB_SECRET_TOKEN", sleeper=lambda _: None)
    gw = MetaCampaignGateway(client)
    spec = OutcomeSalesSpecDTO(
        ad_account_id="123456",
        campaign_name="Test ROAS Floor",
        adset_name="Broad",
        pixel_id="px_1",
        daily_budget=Decimal("50.00"),
        bid_strategy=BidStrategy.LOWEST_COST_WITH_MIN_ROAS,
        roas_average_floor=Decimal("2.50"),
        special_ad_categories=("HOUSING",),
    )

    with patch("urllib.request.urlopen", side_effect=fake_urlopen):
        res = gw.create_outcome_sales_campaign(spec)

    assert res.campaign_id == "camp_9001"
    for call in captured:
        qs = parse_qs(urlsplit(call["url"]).query)
        assert "access_token" not in qs
        auth_val = call["headers"].get("Authorization") or call["headers"].get("authorization")
        assert auth_val == "Bearer EAAB_SECRET_TOKEN"

    camp_body = captured[0]["body"]
    assert camp_body["special_ad_categories"] == ["HOUSING"]
    adset_body = captured[1]["body"]
    assert "roas_average_floor" not in adset_body
    assert adset_body["bid_constraints"] == {"roas_average_floor": 25000}


def test_sqlite_state_persistence_and_capi_dedup_across_restarts(tmp_path: Path) -> None:
    db_file = str(tmp_path / "metas_state.sqlite3")

    router1 = MetaHospitalMcpRouter(meta_access_token="dummy", state_db_path=db_file)
    diag_resp = router1.handle_tool_call(
        "meta_hospital_diagnose",
        {
            "ad_account_id": "act_persist_1",
            "total_spend": "500.00",
            "total_revenue": "2500.00",
            "total_orders": 50,
            "cogs_per_order": "10.00",
            "emq_score": "9.0",
            "dedup_rate_pct": "98.0",
            "cfs_score": "4.0",
        },
    )
    assert diag_resp["ok"] is True

    # Simulate fresh process restart with a brand new router instance pointing to same SQLite file
    router2 = MetaHospitalMcpRouter(meta_access_token="dummy", state_db_path=db_file)
    loaded = router2._state_store.load_diagnosis("act_persist_1")
    assert loaded is not None
    assert loaded.ad_account_id == "act_persist_1"
    assert loaded.unit_economics.mer == Decimal("5.00")

    # Test 48h CAPI dedup persistence across dispatcher restarts
    store1 = SqliteStateStore(db_file)
    client = MetaGraphV27Client("dummy_token", sleeper=lambda _: None)
    ev = CapiEventDTO(
        event_name="Purchase",
        event_time=1700000100,
        event_id="evt_persist_001",
        action_source="website",
        user_data=CapiUserDataDTO(em=("buyer@example.com",), fbp="fb.1.1700000000.1234"),
    )
    req = CapiDispatchRequestDTO(pixel_id="px_1", events=(ev,), is_production=True)
    with patch("urllib.request.urlopen", return_value=_FakeHttpResponse(200, {"events_received": 1})):
        d1 = MetaCapiDispatcher(client, state_store=store1, clock_epoch=lambda: 1700000200).dispatch_web_events(req)
    assert d1.dispatched_count == 1

    store2 = SqliteStateStore(db_file)
    d2 = MetaCapiDispatcher(client, state_store=store2, clock_epoch=lambda: 1700000300).dispatch_web_events(req)
    assert d2.dispatched_count == 0
    assert d2.dedup_skipped_count == 1
    store1.close()
    store2.close()


def test_saga_rollback_error_caught_cleanly_by_mcp_router() -> None:
    def fake_urlopen(req: Any, timeout: float = 10.0) -> _FakeHttpResponse:
        if req.full_url.endswith("/campaigns") and req.get_method() == "POST":
            return _FakeHttpResponse(200, {"id": "camp_rollback_1"})
        if req.full_url.endswith("/adsets") and req.get_method() == "POST":
            import urllib.error
            raise urllib.error.HTTPError(
                req.full_url,
                400,
                "Bad Request",
                hdrs={},
                fp=io.BytesIO(json.dumps({"error": {"message": "Invalid adset", "code": 100}}).encode("utf-8")),
            )
        return _FakeHttpResponse(200, {"success": True})

    router = MetaHospitalMcpRouter(meta_access_token="dummy_token", sleeper=lambda _: None)
    router.handle_tool_call(
        "meta_hospital_diagnose",
        {
            "ad_account_id": "act_saga_1",
            "total_spend": "1000.00",
            "total_revenue": "3000.00",
            "total_orders": 60,
            "cogs_per_order": "10.00",
            "emq_score": "9.0",
            "dedup_rate_pct": "98.0",
            "cfs_score": "4.0",
            "overlap_pairs": [
                {"adset_a_id": "a1", "adset_b_id": "a2", "overlap_rate_pct": "35.0", "adset_spends": ["500", "500"]}
            ],
        },
    )
    diag = router._state_store.load_diagnosis("act_saga_1")
    assert diag is not None
    consolidate_id = next(t.action_id for t in diag.queued_treatments if "CONSOLIDATE" in t.action_id)

    with patch("urllib.request.urlopen", side_effect=fake_urlopen):
        treat_resp = router.handle_tool_call(
            "meta_hospital_treat",
            {
                "ad_account_id": "act_saga_1",
                "approved_action_ids": [consolidate_id],
                "hitl_approved": True,
                "campaign_specs": {
                    consolidate_id: {
                        "campaign_name": "Unified Sales",
                        "adset_name": "Broad",
                        "pixel_id": "px_1",
                        "daily_budget": "100.00",
                    }
                },
            },
        )
    assert treat_resp["ok"] is True
    assert treat_resp["data"]["failed_count"] == 1
    receipt = treat_resp["data"]["outcomes"][0]["rollback_receipt"]
    assert receipt["failed_step"] == "create_adset"
    assert receipt["rolled_back_ids"] == ["camp_rollback_1"]

    # Also verify handle_tool_call catches direct MetaSagaRollbackError cleanly
    from unittest.mock import MagicMock
    from cortexa.contracts.meta_ads_models import SagaRollbackReceiptDTO
    from cortexa.gateways.meta_capi import MetaSagaRollbackError

    direct_receipt = SagaRollbackReceiptDTO(
        failed_step="direct_test",
        error_message="boom",
        created_object_ids=("obj_1",),
        rolled_back_ids=("obj_1",),
        rollback_succeeded=True,
    )
    with patch.object(router, "_handle_treat", side_effect=MetaSagaRollbackError(direct_receipt)):
        direct_resp = router.handle_tool_call("meta_hospital_treat", {"ad_account_id": "act_saga_1"})
    assert direct_resp["ok"] is False
    assert direct_resp["rollback_receipt"]["failed_step"] == "direct_test"


def test_ch5_ch6_gate_propagation_and_auto_fetch_etl_and_schema_resource() -> None:
    def fake_etl_urlopen(req: Any, timeout: float = 10.0) -> _FakeHttpResponse:
        url = req.full_url
        if "/insights" in url:
            if "after=page2" in url:
                return _FakeHttpResponse(
                    200,
                    {
                        "data": [
                            {
                                "spend": "200.00",
                                "actions": [{"action_type": "omni_purchase", "value": "5"}],
                                "action_values": [{"action_type": "omni_purchase", "value": "800.00"}],
                            }
                        ]
                    },
                )
            return _FakeHttpResponse(
                200,
                {
                    "data": [
                        {
                            "spend": "300.00",
                            "actions": [
                                {"action_type": "omni_purchase", "value": "10"},
                                {"action_type": "purchase", "value": "10"},
                            ],
                            "action_values": [
                                {"action_type": "omni_purchase", "value": "1200.00"},
                                {"action_type": "purchase", "value": "1200.00"},
                            ],
                        }
                    ],
                    "paging": {"next": "https://graph.facebook.com/v27.0/act_99/insights?after=page2"},
                },
            )
        if "/campaigns" in url:
            return _FakeHttpResponse(200, {"data": [{"id": "c1", "status": "ACTIVE"}]})
        if "/adsets" in url:
            return _FakeHttpResponse(
                200,
                {"data": [{"id": "as1", "status": "ACTIVE", "learning_stage_info": {"status": "LEARNING_LIMITED"}}]},
            )
        return _FakeHttpResponse(200, {"id": "act_99", "amount_spent": "50000", "spend_cap": "100000"})

    router = MetaHospitalMcpRouter(meta_access_token="dummy_token", sleeper=lambda _: None)
    with patch("urllib.request.urlopen", side_effect=fake_etl_urlopen):
        resp = router.handle_tool_call(
            "meta_hospital_diagnose",
            {
                "ad_account_id": "act_99",
                "auto_fetch_live": True,
                "cogs_per_order": "10.00",
                "emq_score": "9.0",
                "dedup_rate_pct": "98.0",
                "cfs_score": "4.0",
                "structure_telemetry": {
                    "consolidation": {
                        "active_campaigns_count": 10,
                        "active_adsets": [
                            {
                                "adset_id": f"as_{i}",
                                "campaign_id": f"c_{i}",
                                "weekly_budget": "200.00",
                                "target_cpa": "20.00",
                                "weekly_conversions": 10,
                            }
                            for i in range(10)
                        ],
                    }
                },
            },
        )

    assert resp["ok"] is True
    data = resp["data"]
    assert data["unit_economics"]["spend"] == "500.00"
    assert data["unit_economics"]["revenue"] == "2000.00"
    assert data["unit_economics"]["orders"] == 15
    assert data["etl_summary"]["account_spend_cap"] == "1000.00"
    assert data["etl_summary"]["learning_limited_adsets_count"] == 1
    assert any("GATE_5_CHAPTER_BLOCKER: CH5_STRUCTURE" in g for g in data["five_gate_preview"]["failed_gates"])

    schema_res = router.read_resource("metas://schemas/chapter/6")
    assert schema_res["chapter"] == 6
    assert schema_res["model"] == "Chapter6CreativeInput"
    assert "properties" in schema_res["schema"]


def test_browser_bridge_parses_ftir_percentage() -> None:
    class _FakeSession:
        def open_session(self, url: str, *, session_id: str | None = None, headless: bool = False) -> Dict[str, Any]:
            return {"session_id": session_id or "s1", "url": url}

        def navigate(self, session_id: str, url: str) -> Dict[str, Any]:
            return {"session_id": session_id, "url": url}

        def get_snapshot(self, session_id: str, **kwargs: Any) -> Dict[str, Any]:
            return {
                "url": "https://adsmanager.facebook.com/delivery_insights",
                "markdown": "Auction Overlap Rate: 18.50%\nFirst-Time Impression Ratio: 42.25%",
                "indexed_summary": "",
            }

    class _FakeAuth:
        def detect_challenge(self, url: str, page_text: str) -> str | None:
            return None

    bridge = MetaAdsBrowserBridge(_FakeSession(), auth_mgr=_FakeAuth())
    snap = bridge.extract_delivery_insights_overlap(
        session_id="s_ftir",
        adset_id="as_1",
        delivery_insights_url="https://adsmanager.facebook.com/delivery_insights",
    )
    assert snap.overlap_rate_pct == Decimal("18.50")
    assert snap.ftir_pct == Decimal("42.25")
