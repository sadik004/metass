"""Integration tests for Chapter 25: Enterprise Governance, Billing Architecture & Fail-Closed Marketing API v27.0."""
from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from cortexa.contracts.arch_gate import ArchitectureAndAntiGamingGate
from cortexa.gateways.meta_hospital_tools import (
    METAS_TOOL_DEFINITIONS,
    MetaHospitalMcpRouter,
)
from cortexa.gateways.meta_insights_etl import (
    CHAPTER_INPUT_MODELS,
    get_chapter_schema_resource,
)
from cortexa.session.chapter25_enterprise_governance_billing_api_v27_auditor import (
    Chapter25EnterpriseGovernanceAuditor,
    Chapter25EnterpriseGovernanceInput,
    CrossBorderTaxBillingInput,
    MarketingApiV27FailClosedInput,
    MultiBmDatasetRoutingInput,
    NewAccountWarmupInput,
)


def test_ch25_1_new_account_14_day_warmup_and_billing_ladder() -> None:
    auditor = Chapter25EnterpriseGovernanceAuditor()

    day2_ok = auditor.audit_new_account_warmup(
        NewAccountWarmupInput(
            is_new_ad_account=True,
            account_age_days=2,
            business_info_and_2fa_completed=True,
            payment_method_type="CORPORATE_CREDIT_CARD",
            campaign_objective="ENGAGEMENT",
            policy_safe_copy_verified=True,
            daily_budget_usd=Decimal("12.00"),
            current_billing_threshold_usd=Decimal("2.00"),
            consecutive_paid_transactions=2,
            failed_payment_count=0,
        )
    )
    assert day2_ok.passed is True
    assert day2_ok.scaling_blocked is False
    assert day2_ok.warmup_phase == "DAY_1_3_TRUST_FOUNDATION"
    assert day2_ok.next_billing_threshold_usd == Decimal("10.00")

    day5_ok = auditor.audit_new_account_warmup(
        NewAccountWarmupInput(
            is_new_ad_account=True,
            account_age_days=5,
            business_info_and_2fa_completed=True,
            payment_method_type="PERSONAL_CREDIT_CARD",
            campaign_objective="OUTCOME_SALES",
            policy_safe_copy_verified=True,
            daily_budget_usd=Decimal("25.00"),
            pixel_capi_connected=True,
            manual_pay_now_executed=True,
            current_billing_threshold_usd=Decimal("10.00"),
            consecutive_paid_transactions=3,
            failed_payment_count=0,
        )
    )
    assert day5_ok.passed is True
    assert day5_ok.warmup_phase == "DAY_4_7_SIGNAL_AND_LOW_SALES"
    assert day5_ok.next_billing_threshold_usd == Decimal("25.00")

    day10_ok = auditor.audit_new_account_warmup(
        NewAccountWarmupInput(
            is_new_ad_account=True,
            account_age_days=10,
            daily_budget_usd=Decimal("36.00"),
            budget_increase_pct_48_72h=Decimal("25.00"),
            pixel_capi_connected=True,
            current_billing_threshold_usd=Decimal("50.00"),
            consecutive_paid_transactions=5,
            failed_payment_count=0,
        )
    )
    assert day10_ok.passed is True
    assert day10_ok.warmup_phase == "DAY_8_14_DSL_UNLOCK"
    assert day10_ok.next_billing_threshold_usd == Decimal("250.00")

    bad_day1 = auditor.audit_new_account_warmup(
        NewAccountWarmupInput(
            is_new_ad_account=True,
            account_age_days=1,
            business_info_and_2fa_completed=False,
            payment_method_type="PREPAID_OR_DISPOSABLE_VIRTUAL",
            campaign_objective="OUTCOME_SALES",
            policy_safe_copy_verified=False,
            daily_budget_usd=Decimal("300.00"),
            failed_payment_count=1,
        )
    )
    assert bad_day1.passed is False
    assert bad_day1.scaling_blocked is True
    codes = {f.split(":", 1)[0] for f in bad_day1.findings}
    assert {
        "CH25_WARMUP_MISSING_BUSINESS_INFO_OR_2FA",
        "CH25_WARMUP_DISPOSABLE_OR_PREPAID_CARD",
        "CH25_WARMUP_POLICY_UNSAFE_COPY",
        "CH25_WARMUP_PAYMENT_FAILURE_DETECTED",
        "CH25_WARMUP_DAY1_3_BUDGET_SPIKE",
        "CH25_WARMUP_DAY1_3_UNSAFE_OBJECTIVE",
    }.issubset(codes)


def test_ch25_2_cross_border_tax_vat_bin_and_fx_spread() -> None:
    auditor = Chapter25EnterpriseGovernanceAuditor()

    ok_bd = auditor.audit_cross_border_tax_billing(
        CrossBorderTaxBillingInput(
            country_code="BD",
            tax_id_registered=True,
            tax_id_value="0012345670103",
            ad_account_currency="USD",
            card_billing_currency="USD",
            using_international_card=True,
            meta_spend_usd=Decimal("1000.00"),
            bank_charged_usd=Decimal("1000.00"),
            invoice_shows_company_and_tax_id=True,
        )
    )
    assert ok_bd.passed is True
    assert ok_bd.scaling_blocked is False
    assert ok_bd.unexplained_leakage_usd == Decimal("0.00")

    ok_partner = auditor.audit_cross_border_tax_billing(
        CrossBorderTaxBillingInput(
            country_code="BD",
            tax_id_registered=False,
            tax_id_value="",
            ad_account_currency="USD",
            card_billing_currency="BDT",
            using_international_card=False,
            uses_partner_credit_line=True,
            meta_spend_usd=Decimal("2500.00"),
            bank_charged_usd=Decimal("2500.00"),
            invoice_shows_company_and_tax_id=False,
        )
    )
    assert ok_partner.passed is True
    assert ok_partner.scaling_blocked is False

    bad_leak = auditor.audit_cross_border_tax_billing(
        CrossBorderTaxBillingInput(
            country_code="BD",
            tax_id_registered=True,
            tax_id_value="12345",
            ad_account_currency="BDT",
            card_billing_currency="USD",
            using_international_card=True,
            uses_partner_credit_line=False,
            meta_spend_usd=Decimal("1000.00"),
            bank_charged_usd=Decimal("1190.00"),
            invoice_shows_company_and_tax_id=False,
        )
    )
    assert bad_leak.passed is False
    assert bad_leak.scaling_blocked is True
    assert bad_leak.unexplained_leakage_usd == Decimal("190.00")
    assert bad_leak.unexplained_leakage_pct == Decimal("19.00")
    codes = {f.split(":", 1)[0] for f in bad_leak.findings}
    assert {
        "CH25_BILLING_INVALID_BD_13_DIGIT_BIN",
        "CH25_BILLING_NON_USD_CURRENCY_FX_LEAK",
        "CH25_BILLING_DCC_CURRENCY_MISMATCH",
        "CH25_BILLING_UNEXPLAINED_VAT_OR_FX_SURCHARGE",
        "CH25_BILLING_INVOICE_MISSING_TAX_ID",
    }.issubset(codes)


def test_ch25_3_multi_bm_master_dataset_routing_and_custom_conversions() -> None:
    auditor = Chapter25EnterpriseGovernanceAuditor()

    ok = auditor.audit_multi_bm_dataset_routing(
        MultiBmDatasetRoutingInput(
            multi_account_or_brand_setup=True,
            master_dataset_id="ds_holding_master_99",
            separate_pixels_created_per_account=False,
            partner_asset_assignment_verified=True,
            partner_permission_level="MANAGE_DATASET",
            sgtm_conditional_routing_enabled=True,
            sgtm_lookup_table_key="PAGE_HOSTNAME",
            custom_events_sent=("OrderSubmitted", "ConfirmedPurchase", "ActivatedTrial"),
            mapped_custom_conversions=("OrderSubmitted", "ConfirmedPurchase", "ActivatedTrial"),
            custom_conversion_status_active=True,
            adset_dropdown_selectable=True,
        )
    )
    assert ok.passed is True
    assert ok.scaling_blocked is False
    assert ok.unmapped_custom_events == ()

    bad = auditor.audit_multi_bm_dataset_routing(
        MultiBmDatasetRoutingInput(
            multi_account_or_brand_setup=True,
            master_dataset_id="ds_holding_master_99",
            separate_pixels_created_per_account=True,
            partner_asset_assignment_verified=False,
            partner_permission_level="NONE",
            sgtm_conditional_routing_enabled=True,
            sgtm_lookup_table_key="NONE",
            custom_events_sent=("ConfirmedPurchase", "ActivatedTrial"),
            mapped_custom_conversions=("ConfirmedPurchase",),
            custom_conversion_status_active=False,
            adset_dropdown_selectable=False,
        )
    )
    assert bad.passed is False
    assert bad.scaling_blocked is True
    assert bad.unmapped_custom_events == ("ActivatedTrial",)
    codes = {f.split(":", 1)[0] for f in bad.findings}
    assert {
        "CH25_DATASET_FRAGMENTED_MULTI_PIXEL",
        "CH25_DATASET_MISSING_PARTNER_ASSIGNMENT",
        "CH25_SGTM_ROUTING_MISSING_LOOKUP_KEY",
        "CH25_CUSTOM_CONVERSION_UNMAPPED_EVENTS",
        "CH25_CUSTOM_CONVERSION_NOT_ACTIVE",
        "CH25_CUSTOM_CONVERSION_NOT_SELECTABLE_IN_ADSET",
    }.issubset(codes)


def test_ch25_4_marketing_api_v27_silent_defaults_buc_and_fail_closed_rollback() -> None:
    auditor = Chapter25EnterpriseGovernanceAuditor()

    ok = auditor.audit_marketing_api_v27_fail_closed(
        MarketingApiV27FailClosedInput(
            api_version="v27.0",
            campaign_objective="OUTCOME_SALES",
            smart_promotion_type="GUIDED_CREATION",
            advantage_audience_flag=1,
            deprecated_existing_customer_budget_pct_sent=False,
            genai_enhancements_opted_out=True,
            buc_call_count_pct=Decimal("40.00"),
            buc_total_cputime_pct=Decimal("35.00"),
            buc_total_time_pct=Decimal("20.00"),
            last_api_error_code=None,
            full_jitter_backoff_enabled=True,
            create_payload_status="PAUSED",
            saga_rollback_on_failure_enabled=True,
            orphaned_objects_detected=0,
        )
    )
    assert ok.passed is True
    assert ok.scaling_blocked is False
    assert ok.circuit_breaker_open is False
    assert ok.max_buc_utilization_pct == Decimal("40.00")

    bad = auditor.audit_marketing_api_v27_fail_closed(
        MarketingApiV27FailClosedInput(
            api_version="v24.0",
            campaign_objective="CONVERSIONS",
            smart_promotion_type="AUTOMATED_SHOPPING_ADS",
            advantage_audience_flag=None,
            deprecated_existing_customer_budget_pct_sent=True,
            genai_enhancements_opted_out=False,
            buc_call_count_pct=Decimal("78.50"),
            buc_total_cputime_pct=Decimal("62.00"),
            buc_total_time_pct=Decimal("55.00"),
            last_api_error_code=80004,
            full_jitter_backoff_enabled=False,
            create_payload_status="ACTIVE",
            saga_rollback_on_failure_enabled=False,
            orphaned_objects_detected=2,
        )
    )
    assert bad.passed is False
    assert bad.scaling_blocked is True
    assert bad.circuit_breaker_open is True
    assert bad.max_buc_utilization_pct == Decimal("78.50")
    codes = {f.split(":", 1)[0] for f in bad.findings}
    assert {
        "CH25_API_NON_V27_VERSION",
        "CH25_API_INVALID_CAMPAIGN_OBJECTIVE",
        "CH25_API_MISSING_GUIDED_CREATION",
        "CH25_API_MISSING_ADVANTAGE_AUDIENCE_EXPLICIT",
        "CH25_API_DEPRECATED_FIELD_SENT",
        "CH25_API_SILENT_GENAI_DEFAULT_ENABLED",
        "CH25_API_BUC_CIRCUIT_BREAKER_OPEN",
        "CH25_API_MISSING_FULL_JITTER_BACKOFF",
        "CH25_API_FAIL_OPEN_ACTIVE_DEFAULT",
        "CH25_API_MISSING_SAGA_ROLLBACK",
        "CH25_API_ORPHANED_OBJECTS_PRESENT",
    }.issubset(codes)


def test_ch25_unified_auditor_immutability_guards_and_schema_resource() -> None:
    auditor = Chapter25EnterpriseGovernanceAuditor()

    empty_rep = auditor.run_audit(Chapter25EnterpriseGovernanceInput(ad_account_id="act_ch25_empty"))
    assert empty_rep.overall_passed is True
    assert empty_rep.scaling_blocked is False
    assert len(empty_rep.warnings) == 1

    with pytest.raises(ValidationError):
        empty_rep.overall_passed = False  # type: ignore[misc]

    with pytest.raises(ValidationError):
        NewAccountWarmupInput(daily_budget_usd=10.5)  # type: ignore[arg-type]

    with pytest.raises(ValidationError):
        NewAccountWarmupInput(daily_budget_usd=Decimal("NaN"))

    with pytest.raises(ValidationError):
        CrossBorderTaxBillingInput(meta_spend_usd=True)  # type: ignore[arg-type]

    with pytest.raises(ValidationError):
        Chapter25EnterpriseGovernanceInput(ad_account_id="   ")

    assert "25" in CHAPTER_INPUT_MODELS
    schema_res = get_chapter_schema_resource("metas://schemas/chapter/25")
    assert schema_res["chapter"] == 25
    assert schema_res["model"] == "Chapter25EnterpriseGovernanceInput"
    assert "marketing_api_v27_fail_closed" in schema_res["schema"]["properties"]

    index_res = get_chapter_schema_resource("metas://schemas/chapter/index")
    assert "25" in index_res["chapters"]


def test_ch25_router_integration_and_arch_gate(tmp_path: Path) -> None:
    diag_tool = next(t for t in METAS_TOOL_DEFINITIONS if t["name"] == "meta_hospital_diagnose")
    assert "enterprise_governance_billing_api_v27_telemetry" in diag_tool["inputSchema"]["properties"]

    db_file = str(tmp_path / "ch25_state.sqlite3")
    router = MetaHospitalMcpRouter(meta_access_token="dummy", state_db_path=db_file)

    resp_fail = router.handle_tool_call(
        "meta_hospital_diagnose",
        {
            "ad_account_id": "act_ch25_block",
            "total_spend": "1000.00",
            "total_revenue": "4000.00",
            "total_orders": 80,
            "cogs_per_order": "12.00",
            "emq_score": "9.0",
            "dedup_rate_pct": "98.0",
            "cfs_score": "4.2",
            "enterprise_governance_billing_api_v27_telemetry": {
                "new_account_warmup": {
                    "is_new_ad_account": True,
                    "account_age_days": 1,
                    "payment_method_type": "PREPAID_OR_DISPOSABLE_VIRTUAL",
                    "daily_budget_usd": "500.00",
                },
                "cross_border_tax_billing": {
                    "country_code": "BD",
                    "tax_id_registered": False,
                    "meta_spend_usd": "1000.00",
                    "bank_charged_usd": "1190.00",
                },
                "marketing_api_v27_fail_closed": {
                    "api_version": "v27.0",
                    "buc_call_count_pct": "82.00",
                    "create_payload_status": "ACTIVE",
                    "saga_rollback_on_failure_enabled": False,
                },
            },
        },
    )
    assert resp_fail["ok"] is True
    data = resp_fail["data"]
    ch25_out = data["chapter25_enterprise_governance_audit"]
    assert ch25_out["overall_passed"] is False
    assert ch25_out["scaling_blocked"] is True
    blockers = data["five_gate_preview"]["failed_gates"]
    assert any(
        "GATE_5_CHAPTER_BLOCKER" in b and "CH25_ENTERPRISE_GOVERNANCE" in b
        for b in blockers
    )
    treatments = data["queued_treatments"]
    ch25_treatments = [t for t in treatments if t["action_id"].startswith("CH25_T")]
    assert len(ch25_treatments) >= 5
    assert all(t["default_status"] == "PAUSED" for t in ch25_treatments)
    assert all(t["requires_hitl_approval"] is True for t in ch25_treatments)

    repo_root = Path(__file__).resolve().parents[2]
    src_root = repo_root / "src" / "cortexa"
    gate = ArchitectureAndAntiGamingGate(src_root)
    ch25_path = src_root / "session" / "chapter25_enterprise_governance_billing_api_v27_auditor.py"
    violations = gate.audit_source_text(
        ch25_path.read_text(encoding="utf-8"),
        virtual_rel_path="session/chapter25_enterprise_governance_billing_api_v27_auditor.py",
        check_mock=True,
    )
    assert violations == [], f"Arch gate violations: {violations}"
    test_violations = gate.audit_source_text(
        Path(__file__).read_text(encoding="utf-8"),
        virtual_rel_path="tests/integration/test_chapter25_enterprise_governance_billing_api_v27_auditor.py",
        check_mock=True,
    )
    assert test_violations == [], f"Test arch gate violations: {test_violations}"


def test_ch25_web_gemini_review_bug_fixes() -> None:
    auditor = Chapter25EnterpriseGovernanceAuditor()

    # 1. Zero-spend surcharge bypass & quantized zero leakage_pct
    zero_spend_charge = auditor.audit_cross_border_tax_billing(
        CrossBorderTaxBillingInput(
            country_code="US",
            tax_id_registered=True,
            tax_id_value="US-EIN-123456789",
            meta_spend_usd=Decimal("0.00"),
            bank_charged_usd=Decimal("15.00"),
            invoice_shows_company_and_tax_id=True,
        )
    )
    assert zero_spend_charge.passed is False
    assert zero_spend_charge.scaling_blocked is True
    assert zero_spend_charge.unexplained_leakage_pct == Decimal("0.00")
    assert any(
        f.startswith("CH25_BILLING_UNEXPLAINED_VAT_OR_FX_SURCHARGE:")
        for f in zero_spend_charge.findings
    )

    # 2. Non-BD empty tax_id_value & BD non-ASCII digit rejection
    non_bd_empty = auditor.audit_cross_border_tax_billing(
        CrossBorderTaxBillingInput(
            country_code="GB",
            tax_id_registered=True,
            tax_id_value="   ",
        )
    )
    assert non_bd_empty.passed is False
    assert non_bd_empty.scaling_blocked is True

    bd_non_ascii = auditor.audit_cross_border_tax_billing(
        CrossBorderTaxBillingInput(
            country_code="BD",
            tax_id_registered=True,
            tax_id_value="১২৩৪৫৬৭৮৯০১২৩",
        )
    )
    assert bd_non_ascii.passed is False
    assert bd_non_ascii.scaling_blocked is True
    assert any(
        f.startswith("CH25_BILLING_INVALID_BD_13_DIGIT_BIN:")
        for f in bd_non_ascii.findings
    )

    # 3. Unrounded Decimal comparisons before _q2 quantization
    buc_edge = auditor.audit_marketing_api_v27_fail_closed(
        MarketingApiV27FailClosedInput(
            buc_call_count_pct=Decimal("74.995"),
            buc_total_cputime_pct=Decimal("10.00"),
            buc_total_time_pct=Decimal("10.00"),
        )
    )
    assert buc_edge.circuit_breaker_open is False
    assert buc_edge.passed is True

    budget_edge = auditor.audit_new_account_warmup(
        NewAccountWarmupInput(
            is_new_ad_account=True,
            account_age_days=2,
            daily_budget_usd=Decimal("15.004"),
        )
    )
    assert budget_edge.passed is False
    assert budget_edge.scaling_blocked is True
    assert any(
        f.startswith("CH25_WARMUP_DAY1_3_BUDGET_SPIKE:")
        for f in budget_edge.findings
    )

    # 4. Adversarial fail-closed probes (25.1–25.4)
    r_wu_sig = auditor.run_audit(
        Chapter25EnterpriseGovernanceInput(
            ad_account_id="act_315927032853094",
            new_account_warmup=NewAccountWarmupInput(
                is_new_ad_account=True,
                account_age_days=5,
                daily_budget_usd=Decimal("25.00"),
                pixel_capi_connected=False,
                manual_pay_now_executed=True,
            ),
        )
    )
    assert r_wu_sig.scaling_blocked is True

    r_wu_paid = auditor.run_audit(
        Chapter25EnterpriseGovernanceInput(
            ad_account_id="act_315927032853094",
            new_account_warmup=NewAccountWarmupInput(
                is_new_ad_account=True,
                account_age_days=14,
                daily_budget_usd=Decimal("50.00"),
                budget_increase_pct_48_72h=Decimal("20.00"),
                pixel_capi_connected=True,
                consecutive_paid_transactions=2,
            ),
        )
    )
    assert r_wu_paid.scaling_blocked is True

    r_dcc = auditor.run_audit(
        Chapter25EnterpriseGovernanceInput(
            ad_account_id="act_315927032853094",
            cross_border_tax_billing=CrossBorderTaxBillingInput(
                country_code="BD",
                tax_id_registered=True,
                tax_id_value="0012345670103",
                using_international_card=False,
                uses_partner_credit_line=False,
                ad_account_currency="ARS",
                card_billing_currency="USD",
                meta_spend_usd=Decimal("1000.00"),
                bank_charged_usd=Decimal("1000.00"),
                invoice_shows_company_and_tax_id=True,
            ),
        )
    )
    assert r_dcc.scaling_blocked is True

    r_sgtm_key = auditor.run_audit(
        Chapter25EnterpriseGovernanceInput(
            ad_account_id="act_315927032853094",
            multi_bm_dataset_routing=MultiBmDatasetRoutingInput(
                multi_account_or_brand_setup=True,
                separate_pixels_created_per_account=False,
                partner_asset_assignment_verified=True,
                partner_permission_level="MANAGE_DATASET",
                sgtm_conditional_routing_enabled=True,
                sgtm_lookup_table_key="NONE",
            ),
        )
    )
    assert r_sgtm_key.scaling_blocked is True

    r_cc_drop = auditor.run_audit(
        Chapter25EnterpriseGovernanceInput(
            ad_account_id="act_315927032853094",
            multi_bm_dataset_routing=MultiBmDatasetRoutingInput(
                custom_events_sent=("ConfirmedPurchase",),
                mapped_custom_conversions=("ConfirmedPurchase",),
                custom_conversion_status_active=True,
                adset_dropdown_selectable=False,
            ),
        )
    )
    assert r_cc_drop.scaling_blocked is True

    r_adv_flag = auditor.run_audit(
        Chapter25EnterpriseGovernanceInput(
            ad_account_id="act_315927032853094",
            marketing_api_v27_fail_closed=MarketingApiV27FailClosedInput(
                buc_call_count_pct=Decimal("74.99"),
                advantage_audience_flag=0,
            ),
        )
    )
    assert r_adv_flag.scaling_blocked is True

    r_backoff = auditor.run_audit(
        Chapter25EnterpriseGovernanceInput(
            ad_account_id="act_315927032853094",
            marketing_api_v27_fail_closed=MarketingApiV27FailClosedInput(
                last_api_error_code=None,
                full_jitter_backoff_enabled=False,
            ),
        )
    )
    assert r_backoff.scaling_blocked is True

    # 4. Case-insensitive campaign_objective & smart_promotion_type
    case_ok = auditor.audit_marketing_api_v27_fail_closed(
        MarketingApiV27FailClosedInput(
            api_version="V27.0",
            campaign_objective="outcome_sales",
            smart_promotion_type="guided_creation",
            create_payload_status="paused",
        )
    )
    assert case_ok.passed is True
    assert case_ok.scaling_blocked is False
