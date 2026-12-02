"""Integration tests for Chapter 16: Safari ITP, Bot Filtering, CRM Webhook & EMQ 9.0+."""
from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from pydantic import ValidationError
import pytest

from cortexa.contracts.arch_gate import ArchitectureAndAntiGamingGate
from cortexa.gateways.meta_hospital_tools import MetaHospitalMcpRouter
from cortexa.gateways.meta_insights_etl import (
    CHAPTER_INPUT_MODELS,
    get_chapter_schema_resource,
)
from cortexa.gateways.sqlite_state_store import SqliteStateStore
from cortexa.session.chapter16_itp_bot_crm_emq_auditor import (
    BotTrafficFilterInput,
    Chapter16ItpBotCrmEmqAuditor,
    Chapter16ItpBotCrmEmqInput,
    CrmWebhookPipelineInput,
    EmqEngineeringInput,
    LiveThreeTabDebugInput,
    SafariItpCookieInput,
)


def test_16_1_safari_itp_cookie_restoration_passes_and_blocks_leaks() -> None:
    auditor = Chapter16ItpBotCrmEmqAuditor()

    clean = auditor.audit_safari_itp(
        SafariItpCookieInput(
            ios_safari_traffic_pct=Decimal("70.00"),
            consideration_window_days=10,
            hosting_provider="stape",
            stape_cookie_keeper_enabled=True,
            generate_fbc_if_missing=True,
            extend_meta_cookies=True,
            cookie_domain="auto",
            httponly_flag=True,
            secure_flag=True,
            set_cookie_header_present=True,
            fbp_ttl_seconds=15_552_000,
            fbc_ttl_seconds=15_552_000,
            test_fbclid_fbp_present=True,
            test_fbclid_fbc_present=True,
        )
    )
    assert clean.passed is True
    assert clean.itp_high_risk is True
    assert clean.cookie_restoration_active is True
    assert clean.httponly_and_secure_valid is True
    assert clean.ttl_180d_valid is True
    assert clean.live_fbclid_verified is True

    # GCP/manual path passes with cookie_extender_enabled
    gcp_clean = auditor.audit_safari_itp(
        SafariItpCookieInput(
            ios_safari_traffic_pct=Decimal("25.00"),
            consideration_window_days=5,
            hosting_provider="gcp",
            cookie_extender_enabled=True,
            cookie_domain="auto",
            httponly_flag=True,
            secure_flag=True,
            set_cookie_header_present=True,
            fbp_ttl_seconds=15_552_000,
            fbc_ttl_seconds=15_552_000,
            test_fbclid_fbp_present=True,
            test_fbclid_fbc_present=True,
        )
    )
    assert gcp_clean.passed is True

    broken = auditor.audit_safari_itp(
        SafariItpCookieInput(
            ios_safari_traffic_pct=Decimal("70.00"),
            consideration_window_days=12,
            hosting_provider="stape",
            stape_cookie_keeper_enabled=False,
            generate_fbc_if_missing=False,
            extend_meta_cookies=False,
            httponly_flag=False,
            secure_flag=False,
            set_cookie_header_present=False,
            fbp_ttl_seconds=86_400,
            fbc_ttl_seconds=604_800,
            test_fbclid_fbp_present=True,
            test_fbclid_fbc_present=False,
        )
    )
    assert broken.passed is False
    joined = "\n".join(broken.findings)
    assert "ITP_COOKIE_KEEPER_DISABLED" in joined
    assert "ITP_MISSING_HTTPONLY_SERVER_COOKIE" in joined
    assert "ITP_INSECURE_COOKIE_FLAG" in joined
    assert "ITP_SET_COOKIE_HEADER_MISSING" in joined
    assert "ITP_COOKIE_TTL_UNDER_180_DAYS" in joined
    assert "ITP_FBC_MISSING_AFTER_FBCLID" in joined


def test_16_2_bot_filtering_3_layers_and_pixel_poisoning() -> None:
    auditor = Chapter16ItpBotCrmEmqAuditor()

    clean = auditor.audit_bot_filter(
        BotTrafficFilterInput(
            viewcontent_spike_multiplier=Decimal("1.10"),
            orders_in_spike_window=12,
            estimated_bot_traffic_share_pct=Decimal("1.50"),
            web_js_bot_variable_configured=True,
            web_checks_webdriver=True,
            web_blocking_exception_on_pixel_ga4=True,
            server_ua_header_filter_enabled=True,
            viewcontent_delay_ms=1500,
            viewcontent_scroll_trigger_enabled=False,
            test_bot_ua_sample="Googlebot/2.1",
            test_bot_blocked_in_sgtm_preview=True,
        )
    )
    assert clean.passed is True
    assert clean.pixel_poisoning_detected is False
    assert clean.layer1_web_filter_valid is True
    assert clean.layer2_server_ua_valid is True
    assert clean.layer3_behavioral_valid is True
    assert clean.live_bot_block_verified is True

    poisoned = auditor.audit_bot_filter(
        BotTrafficFilterInput(
            viewcontent_spike_multiplier=Decimal("3.40"),
            orders_in_spike_window=0,
            estimated_bot_traffic_share_pct=Decimal("32.00"),
            web_js_bot_variable_configured=False,
            web_checks_webdriver=False,
            web_blocking_exception_on_pixel_ga4=False,
            server_ua_header_filter_enabled=False,
            viewcontent_delay_ms=0,
            viewcontent_scroll_trigger_enabled=False,
            test_bot_ua_sample="curl/8.4.0",
            test_bot_blocked_in_sgtm_preview=False,
        )
    )
    assert poisoned.passed is False
    assert poisoned.pixel_poisoning_detected is True
    joined = "\n".join(poisoned.findings)
    assert "BOT_PIXEL_POISONING_SPIKE" in joined
    assert "BOT_WEBDRIVER_CHECK_MISSING" in joined
    assert "BOT_WEB_CONTAINER_EXCEPTION_MISSING" in joined
    assert "BOT_SERVER_UA_FILTER_MISSING" in joined
    assert "BOT_BEHAVIORAL_TRIGGER_MISSING" in joined
    assert "BOT_LIVE_TEST_NOT_BLOCKED" in joined


def test_16_3_crm_webhook_pipeline_and_cod_separation() -> None:
    auditor = Chapter16ItpBotCrmEmqAuditor()

    clean_cod = auditor.audit_crm_webhook(
        CrmWebhookPipelineInput(
            business_model="cod",
            cod_return_rate_pct=Decimal("28.00"),
            web_fires_purchase_on_unconfirmed_cod=False,
            persists_fbp_fbc_ip_in_db=True,
            webhook_endpoint_configured=True,
            action_source="system_generated",
            event_name="Purchase",
            event_id="ORD_99102",
            value=Decimal("1850.00"),
            currency="BDT",
            has_email=True,
            has_phone=True,
            has_fbp=True,
            has_fbc=True,
            webhook_latency_hours=Decimal("6.50"),
            live_test_http_status=200,
            events_manager_server_pii_verified=True,
        )
    )
    assert clean_cod.passed is True
    assert clean_cod.cod_separation_valid is True
    assert clean_cod.live_webhook_verified is True

    broken_cod = auditor.audit_crm_webhook(
        CrmWebhookPipelineInput(
            business_model="cod",
            cod_return_rate_pct=Decimal("30.00"),
            web_fires_purchase_on_unconfirmed_cod=True,
            persists_fbp_fbc_ip_in_db=False,
            webhook_endpoint_configured=False,
            action_source="website",
            event_name="Purchase",
            event_id="",
            value=Decimal("0"),
            currency="US",
            has_email=False,
            has_phone=True,
            has_fbp=False,
            has_fbc=False,
            webhook_latency_hours=Decimal("200.00"),
            live_test_http_status=500,
            events_manager_server_pii_verified=False,
        )
    )
    assert broken_cod.passed is False
    joined = "\n".join(broken_cod.findings)
    assert "CRM_COD_PREMATURE_WEB_PURCHASE" in joined
    assert "CRM_DB_ATTRIBUTION_KEYS_MISSING" in joined
    assert "CRM_WEBHOOK_ENDPOINT_MISSING" in joined
    assert "CRM_INVALID_ACTION_SOURCE" in joined
    assert "CRM_PAYLOAD_INCOMPLETE" in joined
    assert "CRM_DATA_FRESHNESS_EXPIRED" in joined
    assert "CRM_WEBHOOK_LIVE_TEST_FAILED" in joined


def test_16_4_emq_9_plus_engineering_and_server_ip_leak() -> None:
    auditor = Chapter16ItpBotCrmEmqAuditor()

    elite = auditor.audit_emq_engineering(
        EmqEngineeringInput(
            purchase_emq=Decimal("9.30"),
            lead_emq=Decimal("8.90"),
            initiate_checkout_emq=Decimal("7.80"),
            view_content_emq=Decimal("6.40"),
            add_to_cart_emq=Decimal("6.80"),
            em_coverage_pct=Decimal("98.50"),
            ph_coverage_pct=Decimal("99.00"),
            fbp_fbc_coverage_pct=Decimal("97.20"),
            client_ip_ua_coverage_pct=Decimal("99.50"),
            name_geo_zip_coverage_pct=Decimal("96.00"),
            external_id_coverage_pct=Decimal("95.50"),
            server_ip_forwarded_as_client_ip=False,
            persist_user_data_in_cookies=True,
        )
    )
    assert elite.passed is True
    assert elite.purchase_emq_elite is True
    assert elite.all_mandatory_params_green is True
    assert elite.all_mandatory_params_95_plus is True
    assert elite.min_mandatory_coverage_pct == Decimal("95.50")

    degraded = auditor.audit_emq_engineering(
        EmqEngineeringInput(
            purchase_emq=Decimal("6.20"),
            lead_emq=Decimal("6.80"),
            initiate_checkout_emq=Decimal("5.40"),
            view_content_emq=Decimal("4.10"),
            add_to_cart_emq=Decimal("4.50"),
            em_coverage_pct=Decimal("72.00"),
            ph_coverage_pct=Decimal("81.00"),
            fbp_fbc_coverage_pct=Decimal("65.00"),
            client_ip_ua_coverage_pct=Decimal("95.00"),
            name_geo_zip_coverage_pct=Decimal("60.00"),
            external_id_coverage_pct=Decimal("40.00"),
            server_ip_forwarded_as_client_ip=True,
            persist_user_data_in_cookies=False,
        )
    )
    assert degraded.passed is False
    joined = "\n".join(degraded.findings)
    assert "EMQ_PURCHASE_BELOW_TARGET" in joined
    assert "EMQ_LEAD_BELOW_TARGET" in joined
    assert "EMQ_INITIATE_CHECKOUT_BELOW_TARGET" in joined
    assert "EMQ_MID_FUNNEL_BELOW_TARGET" in joined
    assert "EMQ_SERVER_IP_LEAK_INSTEAD_OF_CLIENT_IP" in joined
    assert "EMQ_MANDATORY_PARAM_COVERAGE_LOW" in joined
    assert "EMQ_USER_DATA_COOKIE_PERSISTENCE_MISSING" in joined


def test_16_5_live_three_tab_debug_and_hidden_bugs() -> None:
    auditor = Chapter16ItpBotCrmEmqAuditor()

    clean = auditor.audit_three_tab_debug(
        LiveThreeTabDebugInput(
            tab1_first_party_http_status=200,
            tab1_ep_event_id="evt_Purchase_1001",
            tab1_ep_value=Decimal("249.50"),
            tab1_tr_event_name="Purchase",
            tab1_tr_eid="evt_Purchase_1001",
            tab2_event_in_left_column=True,
            tab2_capi_tag_succeeded=True,
            tab2_outgoing_http_status=200,
            tab2_events_received=1,
            tab2_outgoing_event_id="evt_Purchase_1001",
            tab2_outgoing_value=Decimal("249.50"),
            tab3_browser_and_server_received=True,
            tab3_second_event_deduplicated=True,
            tab3_parameters_complete=True,
            tab3_fbtrace_id_present=True,
            pixel_id_raw="123456789012345",
            access_token_raw="EAAG_CLEAN_TOKEN",
            prod_test_event_code_present=False,
            domain_in_traffic_allow_list=True,
            cloudflare_orange_cloud_ip_collapse=False,
            web_and_server_containers_published=True,
        )
    )
    assert clean.passed is True
    assert clean.production_signed_off is True
    assert clean.zero_hidden_bugs is True

    buggy = auditor.audit_three_tab_debug(
        LiveThreeTabDebugInput(
            tab1_first_party_http_status=502,
            tab1_ep_event_id="EVT_1001",
            tab1_ep_value=Decimal("100.00"),
            tab1_tr_event_name="PageView",
            tab1_tr_eid="evt_1001",
            tab2_event_in_left_column=True,
            tab2_capi_tag_succeeded=False,
            tab2_outgoing_http_status=400,
            tab2_events_received=0,
            tab2_outgoing_event_id="evt_1001",
            tab2_outgoing_value=Decimal("90.00"),
            tab3_browser_and_server_received=False,
            tab3_second_event_deduplicated=False,
            tab3_parameters_complete=False,
            tab3_fbtrace_id_present=False,
            pixel_id_raw="123456789012345 ",
            access_token_raw=" EAAG_TOKEN",
            prod_test_event_code_present=True,
            domain_in_traffic_allow_list=False,
            cloudflare_orange_cloud_ip_collapse=True,
            web_and_server_containers_published=False,
        )
    )
    assert buggy.passed is False
    assert buggy.production_signed_off is False
    joined = "\n".join(buggy.findings)
    assert "DEBUG_TAB1_DEVTOOLS_FAILED" in joined
    assert "DEBUG_TAB2_SGTM_FAILED" in joined
    assert "DEBUG_TAB3_TEST_EVENTS_FAILED" in joined
    assert "DEBUG_CROSS_TAB_EVENT_ID_MISMATCH" in joined
    assert "DEBUG_CROSS_TAB_VALUE_MISMATCH" in joined
    assert "DEBUG_CREDENTIAL_WHITESPACE_BUG" in joined
    assert "DEBUG_PROD_TEST_CODE_LEAK" in joined
    assert "DEBUG_ALLOW_LIST_DOMAIN_MISSING" in joined
    assert "DEBUG_CLOUDFLARE_IP_COLLAPSE" in joined
    assert "DEBUG_CONTAINERS_UNPUBLISHED" in joined


def test_chapter16_schema_and_mcp_router_wiring(tmp_path: Path) -> None:
    assert "16" in CHAPTER_INPUT_MODELS
    schema_res = get_chapter_schema_resource("metas://schemas/chapter/16")
    assert schema_res["chapter"] == 16
    assert schema_res["model"] == "Chapter16ItpBotCrmEmqInput"
    index_res = get_chapter_schema_resource("metas://schemas/chapter/index")
    assert "16" in index_res["chapters"]

    router = MetaHospitalMcpRouter(state_store=SqliteStateStore(tmp_path / "state.db"))
    base_args = {
        "ad_account_id": "act_16001",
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
            "itp_bot_crm_emq_telemetry": {
                "emq_engineering": {
                    "purchase_emq": "6.20",
                    "em_coverage_pct": "70.00",
                    "ph_coverage_pct": "75.00",
                    "fbp_fbc_coverage_pct": "60.00",
                    "client_ip_ua_coverage_pct": "95.00",
                    "name_geo_zip_coverage_pct": "60.00",
                    "external_id_coverage_pct": "50.00",
                    "server_ip_forwarded_as_client_ip": True,
                    "persist_user_data_in_cookies": False,
                },
                "live_three_tab_debug": {
                    "tab1_first_party_http_status": 200,
                    "tab1_ep_event_id": "EV_1",
                    "tab1_ep_value": "100.00",
                    "tab1_tr_event_name": "Purchase",
                    "tab1_tr_eid": "EV_1",
                    "tab2_event_in_left_column": True,
                    "tab2_capi_tag_succeeded": True,
                    "tab2_outgoing_http_status": 200,
                    "tab2_events_received": 1,
                    "tab2_outgoing_event_id": "ev_1",
                    "tab2_outgoing_value": "100.00",
                    "tab3_browser_and_server_received": True,
                    "tab3_second_event_deduplicated": True,
                    "tab3_parameters_complete": True,
                    "tab3_fbtrace_id_present": True,
                    "prod_test_event_code_present": True,
                    "web_and_server_containers_published": True,
                },
            },
        },
    )
    assert res_fail["ok"] is True
    data = res_fail["data"]
    ch16_out = data["chapter16_itp_bot_crm_emq_audit"]
    assert ch16_out["overall_passed"] is False
    assert ch16_out["scaling_blocked"] is True
    assert any("CH16_ITP_BOT_CRM_EMQ" in g for g in data["five_gate_preview"]["failed_gates"])
    assert any(
        t["action_id"].startswith("CH16_T") and t["default_status"] == "PAUSED"
        for t in data["queued_treatments"]
    )


def test_ch16_empty_telemetry_skips_with_warning() -> None:
    report = Chapter16ItpBotCrmEmqAuditor().run_audit(
        Chapter16ItpBotCrmEmqInput()
    )
    assert report.ad_account_id == "act_default"
    assert report.overall_passed is True
    assert report.scaling_blocked is False
    assert len(report.warnings) == 1
    assert "skipped" in report.warnings[0].lower()


def test_ch16_review_bug_fixes_edge_cases() -> None:
    auditor = Chapter16ItpBotCrmEmqAuditor()

    # 1. Lead-gen account without purchase_emq should not fail EMQ_PURCHASE_BELOW_TARGET
    lead_only = auditor.audit_emq_engineering(
        EmqEngineeringInput(
            purchase_emq=None,
            lead_emq=Decimal("8.90"),
            em_coverage_pct=Decimal("97.00"),
            ph_coverage_pct=Decimal("96.00"),
            fbp_fbc_coverage_pct=Decimal("95.50"),
            client_ip_ua_coverage_pct=Decimal("99.00"),
            name_geo_zip_coverage_pct=Decimal("95.00"),
            external_id_coverage_pct=Decimal("95.00"),
            server_ip_forwarded_as_client_ip=False,
            persist_user_data_in_cookies=True,
        )
    )
    assert lead_only.passed is True
    assert lead_only.purchase_emq_elite is False

    # 2. Raw event_id whitespace mismatch and internal token newline must be caught
    dbg = auditor.audit_three_tab_debug(
        LiveThreeTabDebugInput(
            tab1_first_party_http_status=200,
            tab1_ep_event_id=" ORD_100 ",
            tab1_ep_value=Decimal("100.00"),
            tab1_tr_event_name="Purchase",
            tab1_tr_eid="ORD_100",
            tab2_event_in_left_column=True,
            tab2_capi_tag_succeeded=True,
            tab2_outgoing_http_status=200,
            tab2_events_received=1,
            tab2_outgoing_event_id="ORD_100",
            tab2_outgoing_value=Decimal("100.00"),
            tab3_browser_and_server_received=True,
            tab3_second_event_deduplicated=True,
            tab3_parameters_complete=True,
            tab3_fbtrace_id_present=True,
            pixel_id_raw="123456789012345",
            access_token_raw="EAAG\nTOKEN",
            prod_test_event_code_present=False,
            domain_in_traffic_allow_list=True,
            cloudflare_orange_cloud_ip_collapse=False,
            web_and_server_containers_published=True,
        )
    )
    assert dbg.passed is False
    assert dbg.cross_tab_event_id_match is False
    assert dbg.zero_hidden_bugs is False
    joined_dbg = "\n".join(dbg.findings)
    assert "DEBUG_CROSS_TAB_EVENT_ID_MISMATCH" in joined_dbg
    assert "DEBUG_CREDENTIAL_WHITESPACE_BUG" in joined_dbg

    # 3. Lowercase currency fails strict 3-char uppercase ISO check
    crm_lower = auditor.audit_crm_webhook(
        CrmWebhookPipelineInput(
            persists_fbp_fbc_ip_in_db=True,
            webhook_endpoint_configured=True,
            action_source="system_generated",
            event_name="Purchase",
            event_id="ORD_1",
            value=Decimal("500.00"),
            currency="bdt",
            has_email=True,
            has_phone=True,
            has_fbp=True,
            has_fbc=True,
            live_test_http_status=200,
            events_manager_server_pii_verified=True,
        )
    )
    assert crm_lower.passed is False
    assert "CRM_PAYLOAD_INCOMPLETE" in "\n".join(crm_lower.findings)


def test_ch16_frozen_dto_immutability() -> None:
    dto = SafariItpCookieInput(ios_safari_traffic_pct=Decimal("50.00"))
    with pytest.raises(ValidationError):
        dto.cookie_domain = "mutated.com"  # type: ignore[misc]


def test_chapter16_arch_gate_clean() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    src_root = repo_root / "src" / "cortexa"
    gate = ArchitectureAndAntiGamingGate(src_root)

    mod_path = src_root / "session" / "chapter16_itp_bot_crm_emq_auditor.py"
    violations = gate.audit_source_text(
        mod_path.read_text(encoding="utf-8"),
        virtual_rel_path="session/chapter16_itp_bot_crm_emq_auditor.py",
        check_mock=True,
    )
    assert violations == [], f"arch_gate violations in chapter16 auditor: {violations}"

    test_violations = gate.audit_source_text(
        Path(__file__).read_text(encoding="utf-8"),
        virtual_rel_path="tests/integration/test_chapter16_itp_bot_crm_emq_auditor.py",
        check_mock=True,
    )
    assert test_violations == [], f"arch_gate violations in chapter16 test: {test_violations}"
