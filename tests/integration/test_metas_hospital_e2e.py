# File: E:\Cortexa\tests\integration\test_metas_hospital_e2e.py
"""Zero-Mock End-to-End Integration Suite for Cortexa 'metas' (Meta Hospital).

Strict invariants (verified by arch_gate.py):
- Zero unittest.mock, MagicMock, AsyncMock, patch, or monkeypatch.
- Zero time.sleep or wait_for_timeout (injectable sleeper + real ThreadingHTTPServer).
- Zero silent except: pass or TODO/pass stubs.
- Real HTTP JSON serialization over loopback ThreadingHTTPServer for Meta v27.0 & Colab MCP.
"""
from __future__ import annotations

from decimal import Decimal
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import random
import threading
from typing import Any, Dict, List, Tuple
from urllib.parse import urlparse

import pytest

from cortexa.brain.catalog_auction_auditor import (
    AuctionOverlapAuditor,
    CatalogMarginAuditor,
    SeasonalityBidFloorValidator,
    SkuTelemetry,
)
from cortexa.brain.creative_stat_auditor import (
    CreativeHealthAuditor,
    NcacSignificanceAuditor,
    compute_unit_economics,
)
from cortexa.brain.five_gate_verifier import (
    FailClosedGateError,
    FiveGateIntegrityVerifier,
    has_deprecated_attribution_windows,
)
from cortexa.contracts.arch_gate import ArchitectureAndAntiGamingGate
from cortexa.contracts.meta_ads_models import (
    AdvantageState,
    BudgetScheduleSpecDTO,
    CapiCustomDataDTO,
    CapiDispatchRequestDTO,
    CapiEventDTO,
    CapiUserDataDTO,
    ColabJobType,
    CreativeVerdict,
    CrmCapiLeadEventDTO,
    CrmLeadStage,
    FiveGateAuditInputDTO,
    GateVerdict,
    OutcomeSalesSpecDTO,
    SignificanceVerdict,
    TreatmentTier,
)
from cortexa.gateways.colab_bridge import ColabEconometricsBridge, ColabMcpError
from cortexa.gateways.meta_capi import (
    BucCircuitOpenError,
    MetaCampaignGateway,
    MetaCapiDispatcher,
    MetaGraphV27Client,
    MetaSagaRollbackError,
    build_fbc,
)
from cortexa.gateways.meta_hospital_tools import (
    METAS_TOOL_DEFINITIONS,
    MetaHospitalMcpRouter,
)


# ---------------------------------------------------------------------------
# Real Loopback Recording Queue & Loopback HTTP Servers (Zero Mocks)
# ---------------------------------------------------------------------------
class _InMemoryDeferredQueue:
    """Real in-memory queue matching DeferredQueueProtocol (BaseTaskQueue.push_task)."""

    def __init__(self) -> None:
        self.items: List[Tuple[str, str, int]] = []

    def push_task(self, url: str, operation: str, priority: int = 0) -> int:
        self.items.append((url, operation, priority))
        return len(self.items)


class _LoopbackMetaState:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.requests: List[Dict[str, Any]] = []
        self.fail_adset_create: bool = False
        self.throttle_script: List[Tuple[int, Dict[str, str], Dict[str, Any]]] = []
        self.return_high_buc_header: bool = False


def _start_meta_loopback_server() -> Tuple[ThreadingHTTPServer, str, _LoopbackMetaState]:
    state = _LoopbackMetaState()

    class _Handler(BaseHTTPRequestHandler):
        def _write_json(
            self,
            status: int,
            payload: Dict[str, Any],
            extra_headers: Dict[str, str] | None = None,
        ) -> None:
            raw = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            if extra_headers:
                for k, v in extra_headers.items():
                    self.send_header(k, v)
            self.end_headers()
            self.wfile.write(raw)

        def _dispatch(self, method: str) -> None:
            parsed = urlparse(self.path)
            length = int(self.headers.get("Content-Length", "0") or "0")
            raw_body = self.rfile.read(length).decode("utf-8", errors="replace") if length > 0 else ""
            body = json.loads(raw_body) if raw_body.strip() else {}

            with state.lock:
                state.requests.append({"method": method, "path": parsed.path, "query": parsed.query, "body": body})
                if state.throttle_script:
                    st_code, hdrs, err_body = state.throttle_script.pop(0)
                    self._write_json(st_code, err_body, extra_headers=hdrs)
                    return
                fail_adset = state.fail_adset_create
                high_buc = state.return_high_buc_header

            extra = {}
            if high_buc:
                extra["X-Business-Use-Case-Usage"] = json.dumps(
                    {"999": [{"type": "ads_management", "call_count": 82, "estimated_time_to_regain_access": 0}]}
                )

            if method == "POST" and parsed.path.endswith("/events"):
                count = len(body.get("data", []))
                self._write_json(200, {"events_received": count, "fbtrace_id": "trace_loopback_01"}, extra)
                return

            if method == "POST" and parsed.path.endswith("/campaigns"):
                self._write_json(200, {"id": "camp_777"}, extra)
                return

            if method == "POST" and parsed.path.endswith("/adsets"):
                if fail_adset:
                    self._write_json(
                        400,
                        {"error": {"code": 100, "message": "Invalid adset targeting"}},
                        extra,
                    )
                    return
                self._write_json(200, {"id": "adset_888"}, extra)
                return

            if method == "DELETE" and parsed.path.endswith("/camp_777"):
                self._write_json(200, {"success": True}, extra)
                return

            if method == "POST" and parsed.path.endswith("/budget_schedules"):
                self._write_json(200, {"id": "sched_555"}, extra)
                return

            if method == "GET" and parsed.path.endswith("/adset_888"):
                self._write_json(
                    200,
                    {
                        "id": "adset_888",
                        "is_budget_schedule_enabled": True,
                        "budget_schedule_specs": [{"time_start": 1700000000, "time_end": 1700014400}],
                    },
                    extra,
                )
                return

            if method == "GET" and parsed.path.endswith("/camp_777"):
                self._write_json(
                    200,
                    {
                        "id": "camp_777",
                        "status": "PAUSED",
                        "objective": "OUTCOME_SALES",
                        "smart_promotion_type": "GUIDED_CREATION",
                        "advantage_state_info": {"advantage_state": "ADVANTAGE_PLUS_SALES"},
                    },
                    extra,
                )
                return

            if method == "GET" and parsed.path.endswith("/ads_archive"):
                self._write_json(
                    200,
                    {
                        "data": [{"id": "lib_101", "page_name": "CompetitorCo", "eu_total_reach": 12500}],
                        "paging": {},
                    },
                    extra,
                )
                return

            if method == "POST" and "/ad_" in parsed.path:
                self._write_json(200, {"success": True, "status": body.get("status", "PAUSED")}, extra)
                return

            self._write_json(200, {"ok": True}, extra)

        def do_GET(self) -> None:
            self._dispatch("GET")

        def do_POST(self) -> None:
            self._dispatch("POST")

        def do_DELETE(self) -> None:
            self._dispatch("DELETE")

        def log_message(self, format: str, *args: object) -> None:
            _ = (format, args)

    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    port = int(srv.server_address[1])
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    return srv, f"http://127.0.0.1:{port}", state


class _LoopbackColabState:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.tool_calls: List[str] = []
        self.fail_execute_code: bool = False


def _start_colab_loopback_server() -> Tuple[ThreadingHTTPServer, str, _LoopbackColabState]:
    state = _LoopbackColabState()

    class _Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0") or "0")
            req = json.loads(self.rfile.read(length).decode("utf-8"))
            rpc_id = req.get("id", 1)
            tool_name = req["params"]["name"]

            with state.lock:
                state.tool_calls.append(tool_name)
                fail_exec = state.fail_execute_code

            if tool_name == "list_runtimes":
                res = {"content": [{"type": "text", "text": json.dumps({"runtimes": []})}], "isError": False}
            elif tool_name == "create_runtime":
                res = {"content": [{"type": "text", "text": json.dumps({"runtime_id": "rt_colab_01"})}], "isError": False}
            elif tool_name == "create_session":
                res = {"content": [{"type": "text", "text": json.dumps({"session_id": "sess_colab_01"})}], "isError": False}
            elif tool_name == "execute_code":
                if fail_exec:
                    res = {"content": [{"type": "text", "text": "Kernel interrupted at 300s"}], "isError": True}
                else:
                    out = (
                        "CORTEXA_COLAB_RESULT_JSON:"
                        + json.dumps(
                            {
                                "incremental_roas": "2.4500",
                                "ci_low": "1.9200",
                                "ci_high": "2.9800",
                                "is_statistically_significant": True,
                            }
                        )
                    )
                    res = {"content": [{"type": "text", "text": out}], "isError": False}
            elif tool_name == "delete_runtime":
                res = {"content": [{"type": "text", "text": json.dumps({"deleted": True})}], "isError": False}
            else:
                res = {"content": [{"type": "text", "text": "{}"}], "isError": False}

            raw = json.dumps({"jsonrpc": "2.0", "id": rpc_id, "result": res}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, format: str, *args: object) -> None:
            _ = (format, args)

    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    port = int(srv.server_address[1])
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    return srv, f"http://127.0.0.1:{port}/mcp", state


# ---------------------------------------------------------------------------
# Gate 0: arch_gate.py Static AST & L0 Purity Verification
# ---------------------------------------------------------------------------
def test_arch_gate_zero_violations_across_all_metas_modules() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    src_root = repo_root / "src" / "cortexa"
    gate = ArchitectureAndAntiGamingGate(src_root)

    target_files = [
        "contracts/meta_ads_models.py",
        "brain/five_gate_verifier.py",
        "brain/creative_stat_auditor.py",
        "brain/catalog_auction_auditor.py",
        "brain/meta_hospital_engine.py",
        "gateways/meta_capi.py",
        "gateways/colab_bridge.py",
        "gateways/meta_hospital_tools.py",
    ]
    for rel in target_files:
        path = src_root / rel
        if path.is_file():
            violations = gate.audit_source_text(path.read_text(encoding="utf-8"), virtual_rel_path=rel, check_mock=True)
            assert violations == [], f"arch_gate violations in {rel}: {violations}"

    self_violations = gate.audit_source_text(
        Path(__file__).read_text(encoding="utf-8"),
        virtual_rel_path="tests/integration/test_metas_hospital_e2e.py",
        check_mock=True,
    )
    assert self_violations == [], f"arch_gate violations in E2E test: {self_violations}"


# ---------------------------------------------------------------------------
# Suite 1: 3-Tier 5-Gate Fail-Closed Verifier + Stat-Sig Gate
# ---------------------------------------------------------------------------
def test_suite1_three_tier_five_gate_verifier_and_stat_sig() -> None:
    verifier = FiveGateIntegrityVerifier()
    assert has_deprecated_attribution_windows(["7d_click", "7d_view"]) is True
    assert has_deprecated_attribution_windows(["1d_click", "7d_click", "1d_view"]) is False

    # Tier 1 Repair MUST pass even with bad EMQ/MER/CFS so account can heal
    t1_verdict = verifier.evaluate(
        FiveGateAuditInputDTO(
            tier=TreatmentTier.TIER_1_REPAIR,
            max_buc_pct=Decimal("42.00"),
            has_prod_test_event_code=False,
            uses_deprecated_view_window=False,
            emq_score=Decimal("5.10"),
            dedup_rate_pct=Decimal("70.00"),
            mer=Decimal("1.10"),
            break_even_roas=Decimal("2.50"),
            cfs_score=Decimal("1.40"),
        )
    )
    assert t1_verdict.verdict == GateVerdict.ALLOW_MUTATION
    assert len(t1_verdict.bypassed_gates) == 3

    # Tier 2 Staged Paused blocks ACTIVE status
    t2_abort = verifier.evaluate(
        FiveGateAuditInputDTO(
            tier=TreatmentTier.TIER_2_STAGED_PAUSED,
            max_buc_pct=Decimal("30.00"),
            has_prod_test_event_code=False,
            uses_deprecated_view_window=False,
            emq_score=Decimal("8.90"),
            dedup_rate_pct=Decimal("98.00"),
            mer=Decimal("3.20"),
            break_even_roas=Decimal("2.50"),
            cfs_score=Decimal("3.50"),
        ),
        target_status="ACTIVE",
        require_advantage_plus_sales=True,
        advantage_state=AdvantageState.DISABLED,
    )
    assert t2_abort.verdict == GateVerdict.FAIL_CLOSED_ABORT
    assert any("TIER_2_PAUSED_REQUIRED" in g for g in t2_abort.failed_gates)
    assert any("TIER_2_ADVANTAGE_STATE" in g for g in t2_abort.failed_gates)

    # Tier 3 Live Scale aborts on BUC >= 75%, EMQ < 8.5, Stat-Sig False, or <24h cooldown
    t3_bad = FiveGateAuditInputDTO(
        tier=TreatmentTier.TIER_3_LIVE_SCALE,
        max_buc_pct=Decimal("81.00"),
        has_prod_test_event_code=True,
        uses_deprecated_view_window=True,
        emq_score=Decimal("6.20"),
        dedup_rate_pct=Decimal("90.00"),
        mer=Decimal("1.80"),
        break_even_roas=Decimal("2.50"),
        cfs_score=Decimal("1.75"),
        stat_sig_passed=False,
        auction_overlap_pct=Decimal("24.00"),
    )
    with pytest.raises(FailClosedGateError) as exc_info:
        verifier.enforce_or_raise(
            t3_bad,
            cm2_per_order=Decimal("-2.00"),
            hitl_approved=False,
            last_mutation_epoch=1700000000,
            now_epoch=1700010000,
        )
    assert len(exc_info.value.verdict.failed_gates) >= 9

    # Tier 3 Healthy + HITL + >24h cooldown passes
    t3_good = verifier.evaluate(
        FiveGateAuditInputDTO(
            tier=TreatmentTier.TIER_3_LIVE_SCALE,
            max_buc_pct=Decimal("32.00"),
            has_prod_test_event_code=False,
            uses_deprecated_view_window=False,
            emq_score=Decimal("8.80"),
            dedup_rate_pct=Decimal("97.40"),
            mer=Decimal("3.40"),
            break_even_roas=Decimal("2.50"),
            cfs_score=Decimal("3.80"),
            stat_sig_passed=True,
            auction_overlap_pct=Decimal("8.50"),
        ),
        cm2_per_order=Decimal("33.70"),
        hitl_approved=True,
        last_mutation_epoch=1700000000,
        now_epoch=1700090000,
    )
    assert t3_good.verdict == GateVerdict.ALLOW_MUTATION


# ---------------------------------------------------------------------------
# Suite 2: v27.0 Web+CRM CAPI + 48h Dedup + BUC>=75% Breaker + 17/80004/613 Backoff
# ---------------------------------------------------------------------------
def test_suite2_capi_dedup_buc_breaker_and_full_jitter_backoff() -> None:
    srv, base_url, state = _start_meta_loopback_server()
    sleeps: List[float] = []
    queue = _InMemoryDeferredQueue()
    try:
        client = MetaGraphV27Client(
            "EAAB_TEST_TOKEN_123456",
            base_url=base_url,
            max_retries=4,
            base_backoff_sec=1.0,
            cap_backoff_sec=8.0,
            sleeper=sleeps.append,
            rng=random.Random(42),
        )
        capi = MetaCapiDispatcher(client, task_queue=queue, clock_epoch=lambda: 1700000100)

        # Script 17, 80004, and 613 throttles before 200 OK
        state.throttle_script.extend(
            [
                (
                    400,
                    {"X-App-Usage": json.dumps({"call_count": 100, "total_cputime": 20, "total_time": 20})},
                    {"error": {"code": 17, "error_subcode": 2446079, "message": "User limit"}},
                ),
                (
                    429,
                    {
                        "X-Business-Use-Case-Usage": json.dumps(
                            {"999": [{"type": "ads_management", "call_count": 100, "estimated_time_to_regain_access": 1}]}
                        )
                    },
                    {"error": {"code": 80004, "message": "BUC limit"}},
                ),
                (429, {}, {"error": {"code": 613, "message": "Calls exceeded"}}),
            ]
        )

        fbc_val = build_fbc("IwAR_CaseSensitive_AbC", creation_time_ms=1700000000000)
        ev = CapiEventDTO(
            event_name="Purchase",
            event_time=1700000050,
            event_id="order_5001",
            user_data=CapiUserDataDTO(
                em=("  Buyer@Example.COM ",),
                ph=("+1 (555) 234-5678",),
                zp=("94035-1234",),
                country=("US",),
                fbc=fbc_val,
                fbp="fb.1.1700000000000.987654321",
                client_ip_address="203.0.113.5",
                client_user_agent="Mozilla/5.0",
            ),
            custom_data=CapiCustomDataDTO(currency="usd", value=Decimal("79.99")),
        )
        # Duplicate event in same batch must be deduplicated
        res = capi.dispatch_web_events(CapiDispatchRequestDTO(pixel_id="111222", events=(ev, ev)))
        assert res.dispatched_count == 1
        assert res.dedup_skipped_count == 1
        assert res.events_received == 1
        assert len(sleeps) == 3

        sent_ud = state.requests[-1]["body"]["data"][0]["user_data"]
        assert sent_ud["em"] == [hashlib.sha256(b"buyer@example.com").hexdigest()]
        assert sent_ud["ph"] == [hashlib.sha256(b"15552345678").hexdigest()]
        assert sent_ud["zp"] == [hashlib.sha256(b"94035").hexdigest()]
        assert sent_ud["fbc"] == fbc_val  # unhashed & case-preserved

        # CRM CAPI (MQL -> SQL -> Won) with unhashed lead_id
        crm_res = capi.dispatch_crm_lead_event(
            CrmCapiLeadEventDTO(
                dataset_id="111222",
                event_id="crm_won_01",
                event_time=1700000080,
                stage=CrmLeadStage.CLOSED_WON,
                lead_id=9988776655,
                lead_event_source="GoHighLevel",
                value=Decimal("450.00"),
            )
        )
        assert crm_res.dispatched_count == 1
        crm_payload = state.requests[-1]["body"]["data"][0]
        assert crm_payload["action_source"] == "system_generated"
        assert crm_payload["user_data"]["lead_id"] == 9988776655
        assert crm_payload["custom_data"]["event_source"] == "crm"

        # Trigger BUC >= 75% header, then verify circuit breaker defers next CAPI event to queue
        state.return_high_buc_header = True
        client.request("GET", "camp_777")
        assert client.last_rate_limit is not None
        assert client.last_rate_limit.max_utilization_pct == Decimal("82.00")

        ev2 = CapiEventDTO(
            event_name="Purchase",
            event_time=1700000090,
            event_id="order_5002",
            user_data=CapiUserDataDTO(em=("queued@example.com",), fbp="fb.1.1700000000000.111"),
        )
        deferred = capi.dispatch_web_events(CapiDispatchRequestDTO(pixel_id="111222", events=(ev2,)))
        assert deferred.deferred_to_queue is True
        assert len(queue.items) == 1

        # Direct mutation without queue raises BucCircuitOpenError
        with pytest.raises(BucCircuitOpenError):
            client.request("POST", "ad_1", json_body={"status": "PAUSED"}, is_mutation=True)
    finally:
        srv.shutdown()
        srv.server_close()


# ---------------------------------------------------------------------------
# Suite 3: OUTCOME_SALES Builder + Saga DELETE Rollback on Partial Failure
# ---------------------------------------------------------------------------
def test_suite3_outcome_sales_and_saga_delete_rollback() -> None:
    srv, base_url, state = _start_meta_loopback_server()
    try:
        client = MetaGraphV27Client("EAAB_SAGA_TOKEN", base_url=base_url, sleeper=lambda _: None)
        gw = MetaCampaignGateway(client)

        spec = OutcomeSalesSpecDTO(
            ad_account_id="999",
            campaign_name="Advantage+ Sales Q4",
            adset_name="Broad US",
            pixel_id="111222",
            daily_budget=Decimal("75.50"),
        )
        ok_res = gw.create_outcome_sales_campaign(spec, gross_margin_ratio=Decimal("0.40"))
        assert ok_res.status == "PAUSED"
        assert ok_res.is_advantage_plus_sales is True
        assert ok_res.daily_budget_minor_units == 7550
        assert ok_res.break_even_roas_estimate == Decimal("2.5000")

        # Partial failure: campaign succeeds, adset fails -> Saga DELETE /camp_777
        state.fail_adset_create = True
        with pytest.raises(MetaSagaRollbackError) as exc_info:
            gw.create_outcome_sales_campaign(spec)
        receipt = exc_info.value.receipt
        assert receipt.failed_step == "create_adset"
        assert receipt.rolled_back_ids == ("camp_777",)
        assert receipt.rollback_succeeded is True
        assert any(r["method"] == "DELETE" and r["path"].endswith("/camp_777") for r in state.requests)
    finally:
        srv.shutdown()
        srv.server_close()


# ---------------------------------------------------------------------------
# Suite 4: Creative, NCAC/Stat-Test, Catalog BCG, Overlap/HHI & Budget Schedule
# ---------------------------------------------------------------------------
def test_suite4_advanced_analyzers_and_budget_schedule_readback() -> None:
    srv, base_url, _ = _start_meta_loopback_server()
    try:
        econ = compute_unit_economics(
            spend=Decimal("1000.00"),
            revenue=Decimal("3600.00"),
            orders=60,
            cogs_per_order=Decimal("19.00"),
            shipping_and_fees_per_order=Decimal("7.30"),
        )
        assert econ.aov == Decimal("60.00")
        assert econ.cm2_per_order == Decimal("33.70")
        assert econ.mer == Decimal("3.6000")

        cr_aud = CreativeHealthAuditor()
        fatigued = cr_aud.audit_creative(
            ad_id="ad_1",
            ad_name="UGC Hook A",
            impressions=10000,
            video_3s_views=3000,
            thruplay_views=600,
            link_clicks=70,
            spend=Decimal("250.00"),
            frequency_7d=Decimal("4.10"),
            cfs_score=Decimal("3.80"),
        )
        assert fatigued.thumbstop_rate_pct == Decimal("30.00")
        assert fatigued.hold_rate_pct == Decimal("20.00")
        assert fatigued.verdict == CreativeVerdict.FATIGUED

        ncac_aud = NcacSignificanceAuditor()
        sig_win = ncac_aud.audit_campaign(
            campaign_id="camp_win",
            total_spend=Decimal("2000.00"),
            new_customer_orders=80,
            returning_customer_orders=20,
            new_customer_revenue=Decimal("6400.00"),
            returning_customer_revenue=Decimal("1600.00"),
            control_conversions=60,
            control_trials=2000,
            variant_conversions=110,
            variant_trials=2000,
        )
        assert sig_win.ncac == Decimal("25.00")
        assert sig_win.returning_cannibalization_pct == Decimal("20.00")
        assert sig_win.verdict == SignificanceVerdict.SIGNIFICANT_WINNER

        cat_aud = CatalogMarginAuditor()
        cat_dto, labels = cat_aud.audit_catalog(
            catalog_id="cat_1",
            skus=[
                SkuTelemetry("sku_hero", True, True, Decimal("100"), Decimal("500"), Decimal("0.50"), 5000, 15),
                SkuTelemetry("sku_zombie", False, True, Decimal("120"), Decimal("0"), Decimal("0.20"), 4000, 0),
            ],
        )
        assert labels["sku_hero"] == "Hero"
        assert labels["sku_zombie"] == "Zombie"
        assert cat_dto.out_of_stock_waste_spend == Decimal("120.00")

        ov_dto = AuctionOverlapAuditor().audit_pair(
            adset_a_id="as_1",
            adset_b_id="as_2",
            overlap_rate_pct=Decimal("28.50"),
            adset_spends=[Decimal("100"), Decimal("100"), Decimal("100"), Decimal("100"), Decimal("100")],
        )
        assert ov_dto.account_hhi == Decimal("0.2000")
        assert ov_dto.is_self_bidding_risk is True
        assert ov_dto.recommended_action == "CONSOLIDATE_INTO_ADVANTAGE_SALES"

        val = SeasonalityBidFloorValidator()
        sched = val.build_budget_schedule(
            target_object_id="adset_888",
            budget_value=200,
            budget_value_type="MULTIPLIER",
            time_start=1700000000,
            time_end=1700014400,
            min_roas_floor=Decimal("2.5000"),
        )
        client = MetaGraphV27Client("EAAB_SCHED", base_url=base_url, sleeper=lambda _: None)
        verified = MetaCampaignGateway(client).attach_budget_schedule(sched)
        assert verified.verified_in_readback is True
    finally:
        srv.shutdown()
        srv.server_close()


# ---------------------------------------------------------------------------
# Suite 5: Colab MCP Lifecycle + All 5 MetaHospitalMcpRouter Tools Dispatch
# ---------------------------------------------------------------------------
def test_suite5_colab_mcp_lifecycle_and_five_mcp_tools_dispatch() -> None:
    meta_srv, meta_url, _ = _start_meta_loopback_server()
    colab_srv, colab_url, colab_state = _start_colab_loopback_server()
    try:
        assert len(METAS_TOOL_DEFINITIONS) == 5

        router = MetaHospitalMcpRouter(
            meta_access_token="EAAB_ROUTER_TOKEN",
            meta_base_url=meta_url,
            colab_oauth_token="ya29.colab_scope_token",
            colab_quota_project="cortexa-gcp-proj",
            colab_base_url=colab_url,
            sleeper=lambda _: None,
        )

        # 1. meta_hospital_diagnose
        diag = router.handle_tool_call(
            "meta_hospital_diagnose",
            {
                "ad_account_id": "999",
                "total_spend": "1000.00",
                "total_revenue": "3600.00",
                "total_orders": 60,
                "cogs_per_order": "19.00",
                "shipping_and_fees_per_order": "7.30",
                "emq_score": "8.90",
                "dedup_rate_pct": "97.50",
                "cfs_score": "3.90",
                "max_buc_pct": "25.00",
                "creatives": [
                    {
                        "ad_id": "ad_fatigued_1",
                        "ad_name": "Fatigued Creative",
                        "impressions": 10000,
                        "video_3s_views": 3000,
                        "thruplay_views": 500,
                        "link_clicks": 50,
                        "spend": "300.00",
                        "frequency_7d": "4.50",
                    }
                ],
            },
        )
        assert diag["ok"] is True
        queued_ids = [t["action_id"] for t in diag["data"]["queued_treatments"]]
        assert "T01_PAUSE_ad_fatigued_1" in queued_ids

        # 2. meta_hospital_treat (Tier 1 pause succeeds)
        treat = router.handle_tool_call(
            "meta_hospital_treat",
            {
                "ad_account_id": "999",
                "approved_action_ids": ["T01_PAUSE_ad_fatigued_1"],
                "hitl_approved": True,
            },
        )
        assert treat["ok"] is True
        assert treat["data"]["executed_count"] == 1

        # 3. meta_capi_dispatch_safe
        capi_out = router.handle_tool_call(
            "meta_capi_dispatch_safe",
            {
                "mode": "web",
                "pixel_id": "111222",
                "events": [
                    {
                        "event_name": "Purchase",
                        "event_time": 1700000200,
                        "event_id": "mcp_ord_1",
                        "user_data": {"em": ["test@shop.com"], "fbp": "fb.1.1700000000000.555"},
                        "custom_data": {"currency": "USD", "value": "99.00"},
                    }
                ],
            },
        )
        assert capi_out["ok"] is True
        assert capi_out["data"]["events_received"] == 1

        # 4. meta_ad_library_xray (US commercial triggers non-EU coverage-gap warning)
        xray_out = router.handle_tool_call(
            "meta_ad_library_xray",
            {"ad_reached_countries": ["US"], "ad_type": "ALL", "search_terms": "shoes"},
        )
        assert xray_out["ok"] is True
        assert any("Non-EU/UK" in w for w in xray_out["warnings"])

        # 5. meta_run_econometrics_colab (verify full lifecycle + delete_runtime in finally)
        colab_out = router.handle_tool_call(
            "meta_run_econometrics_colab",
            {
                "job_type": "ROBYN_MMM",
                "dataset": {"meta_spend": [100, 120, 140], "revenue": [300, 360, 410]},
            },
        )
        assert colab_out["ok"] is True
        assert colab_out["data"]["incremental_roas"] == "2.4500"
        assert colab_out["data"]["runtime_deleted_in_finally"] is True
        assert colab_state.tool_calls == [
            "list_runtimes",
            "create_runtime",
            "create_session",
            "execute_code",
            "delete_runtime",
        ]

        # Verify delete_runtime still fires in finally when execute_code fails
        colab_state.tool_calls.clear()
        colab_state.fail_execute_code = True
        bridge = ColabEconometricsBridge("ya29.tok", "proj", base_url=colab_url)
        with pytest.raises(ColabMcpError):
            bridge.run_econometrics_job(job_type=ColabJobType.GEOLIFT_INCREMENTALITY, dataset={})
        assert colab_state.tool_calls[-1] == "delete_runtime"
    finally:
        meta_srv.shutdown()
        meta_srv.server_close()
        colab_srv.shutdown()
        colab_srv.server_close()
