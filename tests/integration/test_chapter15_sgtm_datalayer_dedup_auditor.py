"""Integration tests for Chapter 15: sGTM Infrastructure, DataLayer Schema & 100% Deduplication."""

from __future__ import annotations

from decimal import Decimal
import hashlib
from pathlib import Path

import pytest
from pydantic import ValidationError

from cortexa.contracts.arch_gate import ArchitectureAndAntiGamingGate
from cortexa.gateways.meta_hospital_tools import MetaHospitalMcpRouter
from cortexa.gateways.meta_insights_etl import (
    CHAPTER_INPUT_MODELS,
    get_chapter_schema_resource,
)
from cortexa.gateways.sqlite_state_store import SqliteStateStore
from cortexa.session.chapter15_sgtm_datalayer_dedup_auditor import (
    Chapter15SgtmDatalayerDedupAuditor,
    Chapter15SgtmDatalayerDedupInput,
    DataLayerItemDTO,
    DataLayerSchemaInput,
    EventDedupInput,
    PiiNormalizationInput,
    SgtmInfraCnameInput,
    SgtmPreviewValidationInput,
)


def _sha256(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def test_15_1_sgtm_infra_stape_first_party_passes_and_blocks_leaks() -> None:
    auditor = Chapter15SgtmDatalayerDedupAuditor()

    ok = auditor.audit_sgtm_infra(
        SgtmInfraCnameInput(
            hosting_provider="stape",
            monthly_traffic_requests=250_000,
            monthly_infra_cost_usd=Decimal("20.00"),
            server_container_url="https://metrics.clientbrand.com",
            root_domain="clientbrand.com",
            cloudflare_proxied=False,
            ssl_valid=True,
            health_check_status_code=200,
            health_check_body="ok",
            cookie_keeper_enabled=True,
            custom_loader_enabled=True,
            target_market_region="bd",
            server_region="asia-southeast1",
        )
    )
    assert ok.passed is True
    assert ok.is_first_party_context is True
    assert ok.adblocker_safe_subdomain is True
    assert ok.dns_only_verified is True
    assert ok.health_check_ok is True

    bad = auditor.audit_sgtm_infra(
        SgtmInfraCnameInput(
            hosting_provider="cloud_run",
            monthly_traffic_requests=50_000,
            monthly_infra_cost_usd=Decimal("135.00"),
            server_container_url="https://gtm-xyz.stape.io",
            root_domain="clientbrand.com",
            cloudflare_proxied=True,
            ssl_valid=False,
            health_check_status_code=502,
            health_check_body="error",
            target_market_region="bd",
            server_region="us-central1",
            cloud_run_min_instances=0,
        )
    )
    assert bad.passed is False
    joined = " | ".join(bad.findings)
    assert "INFRA_THIRD_PARTY_DOMAIN_LEAK" in joined
    assert "INFRA_ADBLOCKER_SUBDOMAIN_KEYWORD" in joined
    assert "INFRA_CLOUDFLARE_PROXY_ENABLED" in joined
    assert "INFRA_HEALTH_CHECK_FAILED" in joined
    assert "INFRA_CLOUD_RUN_COLD_START" in joined
    assert "INFRA_CLOUD_RUN_COST_OVERPROVISIONED" in joined
    assert "INFRA_REGION_LATENCY_MISMATCH" in joined


def test_15_2_datalayer_schema_clean_and_failure_modes() -> None:
    auditor = Chapter15SgtmDatalayerDedupAuditor()

    ok = auditor.audit_datalayer_schema(
        DataLayerSchemaInput(
            event_name="purchase",
            ecommerce_reset_before_push=True,
            event_id="ORD_98452",
            transaction_id="ORD_98452",
            value=Decimal("2450.00"),
            value_is_numeric=True,
            currency="BDT",
            content_type="product",
            items=(
                DataLayerItemDTO(
                    item_id="SKU_101",
                    item_name="Leather Wallet",
                    price=Decimal("1225.00"),
                    quantity=2,
                    matches_catalog_id=True,
                ),
            ),
            user_data={"email": "rahim@gmail.com", "phone_number": "8801711000000"},
        )
    )
    assert ok.passed is True
    assert ok.catalog_match_ok is True
    assert ok.user_data_clean is True

    bad = auditor.audit_datalayer_schema(
        DataLayerSchemaInput(
            event_name="purchase",
            ecommerce_reset_before_push=False,
            transaction_id="",
            value=Decimal("0"),
            value_is_numeric=False,
            currency="TAKA",
            items=(
                DataLayerItemDTO(
                    item_id="BAD_SKU",
                    price=Decimal("100.00"),
                    quantity=1,
                    matches_catalog_id=False,
                ),
            ),
            user_data={"email": "undefined", "phone_number": None},
        )
    )
    assert bad.passed is False
    joined = " | ".join(bad.findings)
    assert "DATALAYER_MISSING_ECOMMERCE_RESET" in joined
    assert "DATALAYER_NON_NUMERIC_VALUE" in joined
    assert "DATALAYER_INVALID_CURRENCY_CODE" in joined
    assert "DATALAYER_CATALOG_ID_MISMATCH" in joined
    assert "DATALAYER_MISSING_TRANSACTION_ID" in joined
    assert "DATALAYER_USER_DATA_UNDEFINED_OR_MISSING" in joined


def test_15_3_pii_normalization_sha256_and_double_hashing_bug() -> None:
    auditor = Chapter15SgtmDatalayerDedupAuditor()

    ok = auditor.audit_pii_normalization(
        PiiNormalizationInput(
            email="rahim@gmail.com",
            phone="8801711000000",
            first_name="rahim",
            last_name="uddin",
            city="dhaka",
            postal_code="1212",
            country="bd",
            datalayer_sends_prehashed_pii=False,
            sgtm_capi_hashes_pii=True,
            outgoing_capi_em_is_sha256=True,
            outgoing_capi_ph_is_sha256=True,
            emq_score=Decimal("8.8"),
        )
    )
    assert ok.passed is True
    assert ok.double_hashing_detected is False
    assert ok.sha256_hashes["em"] == _sha256("rahim@gmail.com")
    assert ok.sha256_hashes["ph"] == _sha256("8801711000000")

    dirty = auditor.audit_pii_normalization(
        PiiNormalizationInput(
            email="Md.Rahim@Gmail.COM",
            phone="+880 01711-223344",
            first_name="Md. Rahim",
            last_name="Uddin-Jr.",
            city="New York",
            postal_code="SW1A 1AA",
            country="Bangladesh",
            datalayer_sends_prehashed_pii=True,
            sgtm_capi_hashes_pii=True,
            outgoing_capi_em_is_sha256=False,
            outgoing_capi_ph_is_sha256=False,
            emq_score=Decimal("5.8"),
            diagnostics_errors=("Invalid phone number",),
        )
    )
    assert dirty.passed is False
    assert dirty.double_hashing_detected is True
    assert dirty.normalized_fields["em"] == "md.rahim@gmail.com"
    assert dirty.normalized_fields["ph"] == "8801711223344"
    assert dirty.normalized_fields["fn"] == "mdrahim"
    assert dirty.normalized_fields["ln"] == "uddinjr"
    assert dirty.normalized_fields["ct"] == "newyork"
    assert dirty.normalized_fields["zp"] == "sw1a1aa"
    assert dirty.normalized_fields["country"] == "bd"
    joined = " | ".join(dirty.findings)
    assert "PII_DOUBLE_HASHING_BUG" in joined
    assert "PII_UNHASHED_OUTGOING_CAPI" in joined
    assert "PII_LOW_EMQ_SCORE" in joined
    assert "PII_EVENTS_MANAGER_DIAGNOSTICS" in joined


def test_15_4_event_dedup_and_double_counting_detection() -> None:
    auditor = Chapter15SgtmDatalayerDedupAuditor()

    ok = auditor.audit_event_deduplication(
        EventDedupInput(
            event_name_web="Purchase",
            event_name_server="Purchase",
            web_event_id="ORD_98452",
            server_event_id="ORD_98452",
            transaction_id="ORD_98452",
            browser_events_48h=100,
            server_events_48h=100,
            deduplicated_events_48h=98,
            event_id_coverage_pct=Decimal("98.00"),
        )
    )
    assert ok.passed is True
    assert ok.dedup_key_pair_matched is True
    assert ok.pascal_case_valid is True
    assert ok.realized_dedup_rate_pct == Decimal("98.00")

    bad = auditor.audit_event_deduplication(
        EventDedupInput(
            event_name_web="purchase",
            event_name_server="Purchase",
            web_event_id="RAND_111",
            server_event_id="RAND_222",
            transaction_id="ORD_98452",
            browser_events_48h=50,
            server_events_48h=50,
            deduplicated_events_48h=0,
            event_id_coverage_pct=Decimal("0.00"),
        )
    )
    assert bad.passed is False
    joined = " | ".join(bad.findings)
    assert "DEDUP_EVENT_ID_MISMATCH" in joined
    assert "DEDUP_EVENT_NAME_MISMATCH_OR_CASE" in joined
    assert "DEDUP_DOUBLE_COUNTING_DETECTED" in joined


def test_15_5_sgtm_preview_validation_and_prod_signoff() -> None:
    auditor = Chapter15SgtmDatalayerDedupAuditor()

    ok = auditor.audit_sgtm_preview_validation(
        SgtmPreviewValidationInput(
            incoming_request_claimed_by="GA4",
            meta_capi_tag_status="Succeeded",
            outgoing_http_status=200,
            outgoing_events_received=1,
            outgoing_fbtrace_id="AbC123Trace",
            test_event_code_present=False,
            web_container_published=True,
            server_container_published=True,
        )
    )
    assert ok.passed is True
    assert ok.production_ready is True

    bad = auditor.audit_sgtm_preview_validation(
        SgtmPreviewValidationInput(
            incoming_request_claimed_by="",
            meta_capi_tag_status="Failed",
            event_data_has_user_data=False,
            outgoing_http_status=400,
            outgoing_events_received=0,
            outgoing_fbtrace_id="",
            outgoing_error_message="Invalid parameter: em",
            test_event_code_present=True,
            web_container_published=False,
            server_container_published=False,
        )
    )
    assert bad.passed is False
    assert bad.production_ready is False
    joined = " | ".join(bad.findings)
    assert "PREVIEW_REQUEST_NOT_CLAIMED" in joined
    assert "PREVIEW_CAPI_TAG_FAILED" in joined
    assert "PREVIEW_INCOMPLETE_EVENT_DATA" in joined
    assert "PREVIEW_OUTGOING_HTTP_ERROR" in joined
    assert "PREVIEW_PROD_TEST_EVENT_CODE_LEAK" in joined
    assert "PREVIEW_CONTAINERS_UNPUBLISHED" in joined


def test_chapter15_schema_and_mcp_router_wiring(tmp_path: Path) -> None:
    assert "15" in CHAPTER_INPUT_MODELS
    schema_res = get_chapter_schema_resource("metas://schemas/chapter/15")
    assert schema_res["chapter"] == 15
    assert schema_res["model"] == "Chapter15SgtmDatalayerDedupInput"
    index_res = get_chapter_schema_resource("metas://schemas/chapter/index")
    assert "15" in index_res["chapters"]

    router = MetaHospitalMcpRouter(state_store=SqliteStateStore(tmp_path / "state.db"))
    base_args = {
        "ad_account_id": "act_15001",
        "total_spend": "1000.00",
        "total_revenue": "4000.00",
        "total_orders": 80,
        "cogs_per_order": "15.00",
        "shipping_and_fees_per_order": "3.00",
        "emq_score": "8.8",
        "dedup_rate_pct": "98.0",
        "cfs_score": "4.2",
        "max_buc_pct": "12.0",
    }

    res_fail = router.handle_tool_call(
        "meta_hospital_diagnose",
        {
            **base_args,
            "sgtm_datalayer_dedup_telemetry": {
                "pii_normalization": {
                    "email": "rahim@gmail.com",
                    "datalayer_sends_prehashed_pii": True,
                    "sgtm_capi_hashes_pii": True,
                },
                "event_dedup": {
                    "event_name_web": "Purchase",
                    "event_name_server": "Purchase",
                    "web_event_id": "EV_1",
                    "server_event_id": "EV_2",
                    "transaction_id": "ORD_1",
                    "browser_events_48h": 50,
                    "server_events_48h": 50,
                    "deduplicated_events_48h": 0,
                    "event_id_coverage_pct": "0.00",
                },
            },
        },
    )
    assert res_fail["ok"] is True
    data = res_fail["data"]
    ch15_out = data["chapter15_sgtm_datalayer_dedup_audit"]
    assert ch15_out["overall_passed"] is False
    assert ch15_out["scaling_blocked"] is True
    assert any("CH15_SGTM_DEDUP" in g for g in data["five_gate_preview"]["failed_gates"])
    assert any(
        t["action_id"].startswith("CH15_T") and t["default_status"] == "PAUSED"
        for t in data["queued_treatments"]
    )


def test_ch15_empty_telemetry_skips_with_warning() -> None:
    report = Chapter15SgtmDatalayerDedupAuditor().run_audit(
        Chapter15SgtmDatalayerDedupInput(ad_account_id="act_empty")
    )
    assert report.overall_passed is True
    assert report.scaling_blocked is False
    assert len(report.warnings) == 1
    assert "skipped" in report.warnings[0].lower()


def test_ch15_review_bug_fixes_edge_cases() -> None:
    auditor = Chapter15SgtmDatalayerDedupAuditor()

    # 1. Schemeless URL with path should not trigger false third-party leak
    infra = auditor.audit_sgtm_infra(
        SgtmInfraCnameInput(
            server_container_url="metrics.clientbrand.com/healthy",
            root_domain="clientbrand.com",
        )
    )
    assert infra.is_first_party_context is True
    assert infra.passed is True

    # 2. 00-prefix phone, unrecognized >2-char country, pre-hashed city
    prehashed_city = _sha256("dhaka")
    pii = auditor.audit_pii_normalization(
        PiiNormalizationInput(
            phone="008801711223344",
            country="Japan",
            city=prehashed_city,
            sgtm_capi_hashes_pii=True,
        )
    )
    assert pii.normalized_fields["ph"] == "8801711223344"
    assert "country" not in pii.normalized_fields
    assert pii.double_hashing_detected is True
    assert "PII_NORMALIZATION_COUNTRY" in " | ".join(pii.findings)

    # 3. Dead fields event_id & content_type enforced
    dl = auditor.audit_datalayer_schema(
        DataLayerSchemaInput(
            event_name="view_content",
            event_id="",
            content_type="",
            items=(DataLayerItemDTO(item_id="SKU_1", price=Decimal("10.00"), quantity=1),),
        )
    )
    assert dl.passed is False
    dl_joined = " | ".join(dl.findings)
    assert "DATALAYER_MISSING_EVENT_ID" in dl_joined
    assert "DATALAYER_INVALID_CONTENT_TYPE" in dl_joined

    # 4. Lowercase purchase deterministic ID & quantized 0.00 realized_dedup
    dedup = auditor.audit_event_deduplication(
        EventDedupInput(
            event_name_web="purchase",
            event_name_server="Purchase",
            web_event_id="RAND_1",
            server_event_id="RAND_1",
            transaction_id="ORD_99",
            browser_events_48h=0,
            server_events_48h=0,
            deduplicated_events_48h=0,
        )
    )
    assert dedup.realized_dedup_rate_pct == Decimal("0.00")
    assert "DEDUP_PURCHASE_NON_DETERMINISTIC_ID" in " | ".join(dedup.findings)

    # 5. production_ready must be False when event_data_complete is False
    prev = auditor.audit_sgtm_preview_validation(
        SgtmPreviewValidationInput(event_data_has_user_data=False)
    )
    assert prev.passed is False
    assert prev.production_ready is False


def test_ch15_frozen_dto_immutability() -> None:
    dto = SgtmInfraCnameInput(root_domain="example.com")
    with pytest.raises(ValidationError):
        dto.root_domain = "mutated.com"  # type: ignore[misc]


def test_chapter15_arch_gate_clean() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    src_root = repo_root / "src" / "cortexa"
    gate = ArchitectureAndAntiGamingGate(src_root)

    mod_path = src_root / "session" / "chapter15_sgtm_datalayer_dedup_auditor.py"
    violations = gate.audit_source_text(
        mod_path.read_text(encoding="utf-8"),
        virtual_rel_path="session/chapter15_sgtm_datalayer_dedup_auditor.py",
        check_mock=True,
    )
    assert violations == [], f"arch_gate violations in chapter15 auditor: {violations}"

    test_violations = gate.audit_source_text(
        Path(__file__).read_text(encoding="utf-8"),
        virtual_rel_path="tests/integration/test_chapter15_sgtm_datalayer_dedup_auditor.py",
        check_mock=True,
    )
    assert test_violations == [], f"arch_gate violations in chapter15 test: {test_violations}"
