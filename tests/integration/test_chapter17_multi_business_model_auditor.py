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
from cortexa.session.chapter17_multi_business_model_auditor import (
    Chapter17MultiBusinessModelAuditor,
    Chapter17MultiBusinessModelInput,
    ConversationalCommerceInput,
    CrmSalesFunnelCapiInput,
    LeadGenQualityInput,
    MobileAppTrackingInput,
    SaasSubscriptionTrackingInput,
)


def test_17_1_lead_gen_instant_vs_website_and_otp_logic() -> None:
    auditor = Chapter17MultiBusinessModelAuditor()

    clean_local = auditor.audit_lead_gen(
        LeadGenQualityInput(
            business_segment="local_service",
            average_deal_value_usd=Decimal("300.00"),
            lead_capture_channel="instant_form",
            instant_form_type="higher_intent",
            custom_questions_count=2,
            conditional_logic_enabled=True,
            disqualified_routed_to_close_not_a_lead=True,
            phone_otp_verification_enabled=True,
            lead_to_call_pickup_rate_pct=Decimal("78.00"),
            junk_lead_rate_pct=Decimal("8.00"),
            preview_disqualified_test_excluded=True,
            sales_contact_rate_pct=Decimal("75.00"),
            qualified_rate_pct=Decimal("38.00"),
        )
    )
    assert clean_local.passed is True
    assert clean_local.recommended_channel == "instant_form"
    assert clean_local.junk_filter_active is True
    assert clean_local.otp_verified_flow_valid is True
    assert clean_local.live_quality_targets_met is True

    junk_b2b = auditor.audit_lead_gen(
        LeadGenQualityInput(
            business_segment="high_ticket_b2b",
            average_deal_value_usd=Decimal("3500.00"),
            lead_capture_channel="instant_form",
            instant_form_type="more_volume",
            custom_questions_count=1,
            conditional_logic_enabled=False,
            disqualified_routed_to_close_not_a_lead=False,
            phone_otp_verification_enabled=False,
            lead_to_call_pickup_rate_pct=Decimal("20.00"),
            junk_lead_rate_pct=Decimal("75.00"),
            preview_disqualified_test_excluded=False,
            sales_contact_rate_pct=Decimal("25.00"),
            qualified_rate_pct=Decimal("5.00"),
        )
    )
    assert junk_b2b.passed is False
    assert junk_b2b.recommended_channel == "website_lead_form"
    joined = "\n".join(junk_b2b.findings)
    assert "LEAD_HIGH_TICKET_INSTANT_FORM_MISMATCH" in joined
    assert "LEAD_MORE_VOLUME_JUNK_RISK" in joined
    assert "LEAD_CUSTOM_QUESTIONS_INSUFFICIENT" in joined
    assert "LEAD_CONDITIONAL_LOGIC_MISSING" in joined
    assert "LEAD_OTP_VERIFICATION_MISSING" in joined
    assert "LEAD_CALL_PICKUP_RATE_CRITICAL" in joined
    assert "LEAD_JUNK_RATE_EXCEEDED" in joined
    assert "LEAD_PREVIEW_DISQUALIFIED_NOT_EXCLUDED" in joined

    premature_web = auditor.audit_lead_gen(
        LeadGenQualityInput(
            business_segment="saas_demo",
            average_deal_value_usd=Decimal("2500.00"),
            lead_capture_channel="website_lead_form",
            instant_form_type="n_a",
            phone_otp_verification_enabled=True,
            website_lead_fires_before_otp=True,
        )
    )
    assert premature_web.passed is False
    assert "LEAD_PREMATURE_PIXEL_BEFORE_OTP" in "\n".join(premature_web.findings)


def test_17_2_crm_capi_sales_funnel_optimization() -> None:
    auditor = Chapter17MultiBusinessModelAuditor()

    clean = auditor.audit_crm_capi(
        CrmSalesFunnelCapiInput(
            monthly_leads=220,
            monthly_qualified_or_converted_leads=35,
            crm_provider="hubspot",
            lead_id_saved_in_crm=True,
            sample_lead_id="1234567890123456",
            action_source="system_generated",
            sends_qualified_lead_or_purchase=True,
            includes_lead_id_email_phone_match_keys=True,
            crm_data_days=14,
            sales_funnel_mapped_in_events_manager=True,
            target_conversion_event_set=True,
            performance_goal="maximize_conversion_leads",
            lead_id_match_rate_pct=Decimal("94.50"),
        )
    )
    assert clean.passed is True
    assert clean.eligible_for_conversion_leads is True
    assert clean.lead_id_match_rate_pct == Decimal("94.50")

    broken = auditor.audit_crm_capi(
        CrmSalesFunnelCapiInput(
            monthly_leads=200,
            monthly_qualified_or_converted_leads=25,
            lead_id_saved_in_crm=True,
            sample_lead_id="BAD_ID",
            action_source="website",
            sends_qualified_lead_or_purchase=False,
            includes_lead_id_email_phone_match_keys=False,
            crm_data_days=10,
            sales_funnel_mapped_in_events_manager=False,
            target_conversion_event_set=False,
            performance_goal="maximize_leads",
            lead_id_match_rate_pct=Decimal("62.00"),
        )
    )
    assert broken.passed is False
    joined = "\n".join(broken.findings)
    assert "CRM_CAPI_LEAD_ID_FORMAT_INVALID" in joined
    assert "CRM_CAPI_INVALID_ACTION_SOURCE" in joined
    assert "CRM_CAPI_MATCH_KEYS_OR_EVENTS_MISSING" in joined
    assert "CRM_CAPI_SALES_FUNNEL_UNMAPPED" in joined
    assert "CRM_CAPI_PERFORMANCE_GOAL_SUBOPTIMAL" in joined
    assert "CRM_CAPI_LEAD_ID_MATCH_RATE_LOW" in joined


def test_17_3_conversational_commerce_ctwa_and_ctm() -> None:
    auditor = Chapter17MultiBusinessModelAuditor()

    clean_pro = auditor.audit_conversational_commerce(
        ConversationalCommerceInput(
            weekly_inbox_orders=75,
            optimization_goal="maximize_purchases_through_messaging",
            tracking_mode="pro_crm",
            crm_provider="wati",
            action_source="business_messaging",
            messaging_channel="whatsapp",
            event_name="Purchase",
            purchase_value=Decimal("1850.00"),
            currency="BDT",
            has_ctwa_clid_or_psid=True,
            events_manager_business_messaging_purchase_active=True,
            ads_manager_cost_per_messaging_purchase_monitored=True,
        )
    )
    assert clean_pro.passed is True
    assert clean_pro.purchase_optimization_ready is True
    assert clean_pro.messaging_capi_valid is True

    broken_ctwa = auditor.audit_conversational_commerce(
        ConversationalCommerceInput(
            weekly_inbox_orders=65,
            optimization_goal="conversations_started",
            tracking_mode="pro_crm",
            action_source="website",
            messaging_channel="telegram",
            event_name="Lead",
            purchase_value=Decimal("0"),
            currency="bdt",
            has_ctwa_clid_or_psid=False,
            events_manager_business_messaging_purchase_active=False,
            ads_manager_cost_per_messaging_purchase_monitored=False,
        )
    )
    assert broken_ctwa.passed is False
    joined = "\n".join(broken_ctwa.findings)
    assert "CTWA_OPTIMIZING_FOR_CONVERSATIONS_INSTEAD_OF_PURCHASE" in joined
    assert "CTWA_INVALID_ACTION_SOURCE" in joined
    assert "CTWA_INVALID_MESSAGING_CHANNEL" in joined
    assert "CTWA_PURCHASE_PAYLOAD_INCOMPLETE" in joined
    assert "CTWA_MISSING_CLID_OR_PSID" in joined
    assert "CTWA_EVENTS_MANAGER_SOURCE_INACTIVE" in joined
    assert "CTWA_COST_PER_PURCHASE_UNMONITORED" in joined

    broken_mbs = auditor.audit_conversational_commerce(
        ConversationalCommerceInput(
            weekly_inbox_orders=55,
            optimization_goal="maximize_purchases_through_messaging",
            tracking_mode="meta_business_suite",
            mbs_create_order_mark_paid_used=False,
            mbs_order_value_recorded=False,
        )
    )
    assert broken_mbs.passed is False
    assert "CTWA_MBS_ORDER_VALUE_MISSING" in "\n".join(broken_mbs.findings)


def test_17_4_mobile_app_and_saas_delayed_conversion() -> None:
    auditor = Chapter17MultiBusinessModelAuditor()

    clean_app = auditor.audit_mobile_app(MobileAppTrackingInput())
    assert clean_app.passed is True
    assert clean_app.mmp_bridge_valid is True
    assert clean_app.skan_4_ready is True
    assert clean_app.live_status_green is True

    broken_app = auditor.audit_mobile_app(
        MobileAppTrackingInput(
            meta_app_id_configured=False,
            mmp_provider="custom_sdk",
            mmp_meta_partner_activated=False,
            in_app_events_mapped=False,
            skan_4_enabled=False,
            skan_conversion_studio_24h_mapped=False,
            aem_for_apps_enabled=False,
            events_manager_app_installs_purchases_green=False,
            skan_status_green=False,
        )
    )
    assert broken_app.passed is False
    joined_app = "\n".join(broken_app.findings)
    assert "APP_META_APP_ID_MISSING" in joined_app
    assert "APP_MMP_PARTNER_NOT_ACTIVATED" in joined_app
    assert "APP_IN_APP_EVENTS_UNMAPPED" in joined_app
    assert "APP_SKAN4_CONVERSION_STUDIO_UNCONFIGURED" in joined_app
    assert "APP_AEM_DISABLED" in joined_app
    assert "APP_EVENTS_MANAGER_OR_SKAN_RED" in joined_app

    clean_saas = auditor.audit_saas_subscription(SaasSubscriptionTrackingInput())
    assert clean_saas.passed is True
    assert clean_saas.delayed_attribution_persisted is True
    assert clean_saas.webhook_pipeline_verified is True

    broken_saas = auditor.audit_saas_subscription(
        SaasSubscriptionTrackingInput(
            day0_db_persists_fbp_fbc_email_external_id=False,
            activation_proxy_within_48h_enabled=False,
            delayed_billing_webhook_configured=False,
            stripe_test_mode_webhook_capi_200_ok=False,
            trial_to_paid_conversion_rate_pct=Decimal("3.00"),
        )
    )
    assert broken_saas.passed is False
    joined_saas = "\n".join(broken_saas.findings)
    assert "SAAS_DAY0_ATTRIBUTION_KEYS_NOT_PERSISTED" in joined_saas
    assert "SAAS_ACTIVATION_PROXY_MISSING" in joined_saas
    assert "SAAS_DELAYED_WEBHOOK_MISSING" in joined_saas
    assert "SAAS_STRIPE_TEST_WEBHOOK_FAILED" in joined_saas
    assert "SAAS_TRIAL_TO_PAID_CONVERSION_LOW" in joined_saas


def test_chapter17_schema_and_mcp_router_wiring(tmp_path: Path) -> None:
    assert "17" in CHAPTER_INPUT_MODELS
    res = get_chapter_schema_resource("metas://schemas/chapter/17")
    assert res["chapter"] == 17
    assert res["model"] == "Chapter17MultiBusinessModelInput"
    assert "lead_gen" in res["schema"]["properties"]
    assert "saas_subscription" in res["schema"]["properties"]

    idx = MetaHospitalMcpRouter.read_resource("metas://schemas/chapter/index")
    assert "17" in idx["chapters"]

    router = MetaHospitalMcpRouter(state_db_path=tmp_path / "ch17_state.db")
    base_args = {
        "ad_account_id": "act_170001",
        "total_spend": "2000.00",
        "total_revenue": "7500.00",
        "total_orders": 60,
        "cogs_per_order": "35.00",
        "shipping_and_fees_per_order": "5.00",
        "emq_score": "9.0",
        "dedup_rate_pct": "98.0",
        "cfs_score": "4.3",
        "max_buc_pct": "10.0",
    }

    res_fail = router.handle_tool_call(
        "meta_hospital_diagnose",
        {
            **base_args,
            "multi_business_model_telemetry": {
                "lead_gen": {
                    "business_segment": "high_ticket_b2b",
                    "average_deal_value_usd": "3000.00",
                    "lead_capture_channel": "instant_form",
                    "instant_form_type": "more_volume",
                    "custom_questions_count": 1,
                    "conditional_logic_enabled": False,
                    "disqualified_routed_to_close_not_a_lead": False,
                    "phone_otp_verification_enabled": False,
                },
                "saas_subscription": {
                    "day0_db_persists_fbp_fbc_email_external_id": False,
                    "trial_to_paid_conversion_rate_pct": "3.00",
                },
            },
        },
    )
    assert res_fail["ok"] is True
    data = res_fail["data"]
    ch17_out = data["chapter17_multi_business_model_audit"]
    assert ch17_out["overall_passed"] is False
    assert ch17_out["scaling_blocked"] is True
    assert any(
        "CH17_MULTI_BUSINESS_MODEL" in g for g in data["five_gate_preview"]["failed_gates"]
    )
    assert any(
        t["action_id"].startswith("CH17_T") and t["default_status"] == "PAUSED"
        for t in data["queued_treatments"]
    )


def test_ch17_empty_telemetry_skips_with_warning() -> None:
    report = Chapter17MultiBusinessModelAuditor().run_audit(
        Chapter17MultiBusinessModelInput(ad_account_id="act_empty_17")
    )
    assert report.ad_account_id == "act_empty_17"
    assert report.overall_passed is True
    assert report.scaling_blocked is False
    assert len(report.warnings) == 1
    assert "skipped" in report.warnings[0].lower()


def test_ch17_review_bug_fixes_edge_cases() -> None:
    auditor = Chapter17MultiBusinessModelAuditor()

    # 1. instant_form with form_type="n_a" must fail (cannot pass with junk_filter_active=False)
    na_form = auditor.audit_lead_gen(
        LeadGenQualityInput(
            lead_capture_channel="instant_form",
            instant_form_type="n_a",
        )
    )
    assert na_form.passed is False
    assert na_form.junk_filter_active is False
    assert "LEAD_MORE_VOLUME_JUNK_RISK" in "\n".join(na_form.findings)

    # 2. High-ticket B2B instant_form with OTP=True but conditional_logic=False must fail mismatch
    b2b_no_logic = auditor.audit_lead_gen(
        LeadGenQualityInput(
            business_segment="high_ticket_b2b",
            average_deal_value_usd=Decimal("3000.00"),
            lead_capture_channel="instant_form",
            instant_form_type="higher_intent",
            phone_otp_verification_enabled=True,
            conditional_logic_enabled=False,
        )
    )
    assert b2b_no_logic.passed is False
    assert "LEAD_HIGH_TICKET_INSTANT_FORM_MISMATCH" in "\n".join(b2b_no_logic.findings)

    # 3. CRM CAPI: lead_id_saved_in_crm=False & below-threshold volume (eligible=False)
    crm_missing_id = auditor.audit_crm_capi(
        CrmSalesFunnelCapiInput(
            monthly_leads=80,
            monthly_qualified_or_converted_leads=10,
            lead_id_saved_in_crm=False,
            performance_goal="maximize_leads",
        )
    )
    assert crm_missing_id.eligible_for_conversion_leads is False
    assert crm_missing_id.passed is False
    assert "CRM_CAPI_LEAD_ID_MISSING" in "\n".join(crm_missing_id.findings)
    assert "CRM_CAPI_PERFORMANCE_GOAL_SUBOPTIMAL" not in "\n".join(crm_missing_id.findings)

    # 4. Hybrid checkout mode: valid passes without messaging EM flags; invalid payload fails
    hybrid_ok = auditor.audit_conversational_commerce(
        ConversationalCommerceInput(
            weekly_inbox_orders=60,
            optimization_goal="hybrid_website_purchase",
            tracking_mode="hybrid_checkout",
            event_name="Purchase",
            purchase_value=Decimal("990.00"),
            currency="BDT",
            events_manager_business_messaging_purchase_active=False,
            ads_manager_cost_per_messaging_purchase_monitored=False,
        )
    )
    assert hybrid_ok.passed is True
    assert hybrid_ok.events_manager_verified is True

    hybrid_bad = auditor.audit_conversational_commerce(
        ConversationalCommerceInput(
            tracking_mode="hybrid_checkout",
            purchase_value=Decimal("0"),
            currency="bd",
        )
    )
    assert hybrid_bad.passed is False
    assert "CTWA_PURCHASE_PAYLOAD_INCOMPLETE" in "\n".join(hybrid_bad.findings)

    # 5. SaaS 0.00% trial-to-paid must trigger SAAS_TRIAL_TO_PAID_CONVERSION_LOW
    saas_zero = auditor.audit_saas_subscription(
        SaasSubscriptionTrackingInput(trial_to_paid_conversion_rate_pct=Decimal("0.00"))
    )
    assert saas_zero.passed is False
    assert "SAAS_TRIAL_TO_PAID_CONVERSION_LOW" in "\n".join(saas_zero.findings)

    # 6. Blank/whitespace sample_lead_id when lead_id_saved_in_crm=True must fail closed
    blank_lead_id = auditor.audit_crm_capi(
        CrmSalesFunnelCapiInput(lead_id_saved_in_crm=True, sample_lead_id="   ")
    )
    assert blank_lead_id.passed is False
    assert "CRM_CAPI_LEAD_ID_FORMAT_INVALID" in "\n".join(blank_lead_id.findings)


def test_ch17_frozen_dto_immutability() -> None:
    dto = LeadGenQualityInput()
    with pytest.raises(ValidationError):
        dto.instant_form_type = "more_volume"  # type: ignore[misc]


def test_chapter17_arch_gate_clean() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    src_root = repo_root / "src" / "cortexa"
    gate = ArchitectureAndAntiGamingGate(src_root)

    mod_path = src_root / "session" / "chapter17_multi_business_model_auditor.py"
    violations = gate.audit_source_text(
        mod_path.read_text(encoding="utf-8"),
        virtual_rel_path="session/chapter17_multi_business_model_auditor.py",
        check_mock=True,
    )
    assert violations == [], f"arch_gate violations in chapter17 auditor: {violations}"

    test_violations = gate.audit_source_text(
        Path(__file__).read_text(encoding="utf-8"),
        virtual_rel_path="tests/integration/test_chapter17_multi_business_model_auditor.py",
        check_mock=True,
    )
    assert test_violations == [], f"arch_gate violations in chapter17 test: {test_violations}"
