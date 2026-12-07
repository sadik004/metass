"""Integration tests for Chapter 19: Deep Unit Economics, COD Fraud Defense & Scientific Incrementality."""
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
from cortexa.session.chapter19_unit_economics_cod_incrementality_auditor import (
    Chapter19UnitEconomicsCodIncrementalityAuditor,
    Chapter19UnitEconomicsCodIncrementalityInput,
    CodFraudDefenseInput,
    ContributionMarginInput,
    CrossChannelAttributionInput,
    IncrementalityLiftInput,
    LtvCacPaybackInput,
)


def test_ch19_1_contribution_margin_cm1_cm2_cm3_and_breakeven() -> None:
    auditor = Chapter19UnitEconomicsCodIncrementalityAuditor()

    # Exact handbook example: 2200 - 200 = 2000 Net AOV; -700 = 1300 CM1;
    # -160 - 140 = 1000 CM2 (Break-Even CPA = 1000, Break-Even ROAS = 2.00x);
    # -600 CPA = +400 CM3 (Target CPA = 600, Target ROAS = 3.33x, POAS = 1.67).
    clean = auditor.audit_contribution_margin(ContributionMarginInput())
    assert clean.passed is True
    assert clean.net_aov == Decimal("2000.00")
    assert clean.cm1 == Decimal("1300.00")
    assert clean.cm2 == Decimal("1000.00")
    assert clean.cm3 == Decimal("400.00")
    assert clean.cm1_margin_pct == Decimal("65.00")
    assert clean.cm2_margin_pct == Decimal("50.00")
    assert clean.cm3_margin_pct == Decimal("20.00")
    assert clean.break_even_cpa == Decimal("1000.00")
    assert clean.break_even_roas == Decimal("2.00")
    assert clean.poas == Decimal("1.67")
    assert clean.target_cpa == Decimal("600.00")
    assert clean.target_roas == Decimal("3.33")
    assert clean.findings == ()

    bleeding = auditor.audit_contribution_margin(
        ContributionMarginInput(
            actual_cpa=Decimal("1250.00"),
            monthly_reconciliation_verified=False,
        )
    )
    assert bleeding.passed is False
    assert bleeding.cm3 == Decimal("-250.00")
    joined = "\n".join(bleeding.findings)
    assert "CH19_CM3_NEGATIVE_BLEED" in joined
    assert "CH19_MONTHLY_RECONCILIATION_UNVERIFIED" in joined

    underwater = auditor.audit_contribution_margin(
        ContributionMarginInput(
            gross_aov=Decimal("1000.00"),
            avg_discount=Decimal("100.00"),
            cogs_plus_packing=Decimal("700.00"),
            delivery_and_gateway_fee=Decimal("150.00"),
            return_and_damage_reserve=Decimal("100.00"),
        )
    )
    assert underwater.passed is False
    assert underwater.cm2 == Decimal("-50.00")
    assert underwater.break_even_roas is None
    assert "CH19_NEGATIVE_OR_ZERO_CM2" in "\n".join(underwater.findings)


def test_ch19_2_ltv_cac_payback_and_retention_flows() -> None:
    auditor = Chapter19UnitEconomicsCodIncrementalityAuditor()

    clean = auditor.audit_ltv_cac_payback(LtvCacPaybackInput())
    assert clean.passed is True
    assert clean.ltv_cac_ratio == Decimal("3.50")
    assert clean.active_retention_flows_count == 3

    broken = auditor.audit_ltv_cac_payback(
        LtvCacPaybackInput(
            ncac=Decimal("500.00"),
            ltv=Decimal("1000.00"),
            day0_cm3_pct=Decimal("5.00"),
            payback_window_days=120,
            cash_reserve_sufficient_for_60_90d=False,
            is_repeatable_product=True,
            returning_customer_revenue_pct=Decimal("8.00"),
            post_purchase_education_flow_active=True,
            cross_sell_flow_active=False,
            replenishment_reminder_flow_active=False,
        )
    )
    assert broken.passed is False
    assert broken.ltv_cac_ratio == Decimal("2.00")
    assert broken.active_retention_flows_count == 1
    joined = "\n".join(broken.findings)
    assert "CH19_LTV_CAC_UNHEALTHY" in joined
    assert "CH19_LOW_CASH_DAY0_PROFIT_BELOW_15PCT" in joined
    assert "CH19_PAYBACK_WINDOW_EXCEEDS_90D" in joined
    assert "CH19_RETENTION_REVENUE_CRITICAL_LOW" in joined
    assert "CH19_MANDATORY_RETENTION_FLOWS_INCOMPLETE" in joined


def test_ch19_3_cod_fraud_defense_and_two_stage_capi() -> None:
    auditor = Chapter19UnitEconomicsCodIncrementalityAuditor()

    clean = auditor.audit_cod_fraud_defense(CodFraudDefenseInput())
    assert clean.passed is True
    assert clean.two_stage_capi_compliant is True
    assert clean.fraud_gate_compliant is True

    poisoned = auditor.audit_cod_fraud_defense(
        CodFraudDefenseInput(
            cod_share_pct=Decimal("85.00"),
            cod_return_rate_pct=Decimal("35.00"),
            delivery_success_rate_pct=Decimal("65.00"),
            otp_gate_enabled=False,
            duplicate_ip_phone_block_enabled=False,
            courier_fraud_check_api_enabled=False,
            advance_payment_enforced_under_50_score=False,
            thank_you_page_fires_purchase=True,
            thank_you_page_fires_order_submitted=False,
            server_capi_purchase_on_confirm_only=False,
            fbp_fbc_persisted_in_db=False,
            confirm_webhook_latency_seconds=120,
        )
    )
    assert poisoned.passed is False
    assert poisoned.two_stage_capi_compliant is False
    assert poisoned.fraud_gate_compliant is False
    joined = "\n".join(poisoned.findings)
    assert "CH19_PIXEL_POISONING_THANK_YOU_PURCHASE" in joined
    assert "CH19_ORDER_SUBMITTED_EVENT_MISSING" in joined
    assert "CH19_SERVER_CAPI_CONFIRM_GATE_MISSING" in joined
    assert "CH19_FBP_FBC_NOT_PERSISTED" in joined
    assert "CH19_CONFIRM_WEBHOOK_LATENCY_HIGH" in joined
    assert "CH19_OTP_GATE_MISSING" in joined
    assert "CH19_DUPLICATE_IP_PHONE_BLOCK_MISSING" in joined
    assert "CH19_COURIER_FRAUD_CHECK_MISSING" in joined
    assert "CH19_COD_RETURN_RATE_HIGH" in joined
    assert "CH19_DELIVERY_SUCCESS_RATE_LOW" in joined


def test_ch19_4_incrementality_lift_and_geo_holdout() -> None:
    auditor = Chapter19UnitEconomicsCodIncrementalityAuditor()

    clean = auditor.audit_incrementality_lift(IncrementalityLiftInput())
    assert clean.passed is True
    assert clean.attribution_multiplier == Decimal("0.75")
    assert clean.statistically_powered is True

    missing_high_spend = auditor.audit_incrementality_lift(
        IncrementalityLiftInput(
            monthly_ad_spend_usd=Decimal("18000.00"),
            experiment_method="none",
        )
    )
    assert missing_high_spend.passed is False
    assert "CH19_INCREMENTALITY_TEST_MISSING" in "\n".join(missing_high_spend.findings)

    leaky_geo = auditor.audit_incrementality_lift(
        IncrementalityLiftInput(
            experiment_method="geo_holdout",
            test_duration_days=14,
            test_conversions_count=80,
            holdout_impressions_zero_verified=False,
            platform_reported_roas=Decimal("4.00"),
            incremental_roas=Decimal("1.20"),
        )
    )
    assert leaky_geo.passed is False
    assert leaky_geo.statistically_powered is False
    assert leaky_geo.attribution_multiplier == Decimal("0.30")
    joined = "\n".join(leaky_geo.findings)
    assert "CH19_TEST_DURATION_TOO_SHORT" in joined
    assert "CH19_TEST_CONVERSIONS_UNDERPOWERED" in joined
    assert "CH19_GEO_HOLDOUT_IMPRESSION_LEAK" in joined
    assert "CH19_LOW_INCREMENTALITY_MULTIPLIER" in joined


def test_ch19_5_cross_channel_attribution_dedup() -> None:
    auditor = Chapter19UnitEconomicsCodIncrementalityAuditor()

    clean = auditor.audit_cross_channel_attribution(CrossChannelAttributionInput())
    assert clean.passed is True
    assert clean.over_attribution_ratio == Decimal("1.05")
    assert clean.triangulation_compliant is True

    # Handbook example: Meta 80 + Google 60 + TikTok 40 = 180 vs 100 Shopify orders
    over_claimed = auditor.audit_cross_channel_attribution(
        CrossChannelAttributionInput(
            paid_channels_count=3,
            platform_claimed_orders_sum=180,
            backend_actual_orders=100,
            hdyhau_survey_enabled=True,
            hdyhau_options_randomized=False,
            hdyhau_response_rate_pct=Decimal("22.00"),
            google_branded_search_isolated=False,
            triangulation_sheet_active=False,
        )
    )
    assert over_claimed.passed is False
    assert over_claimed.over_attribution_ratio == Decimal("1.80")
    assert over_claimed.over_attribution_pct == Decimal("80.00")
    joined = "\n".join(over_claimed.findings)
    assert "CH19_CROSS_CHANNEL_OVER_ATTRIBUTION" in joined
    assert "CH19_HDYHAU_OPTIONS_NOT_RANDOMIZED" in joined
    assert "CH19_HDYHAU_RESPONSE_RATE_LOW" in joined
    assert "CH19_BRANDED_SEARCH_NOT_ISOLATED" in joined
    assert "CH19_TRIANGULATION_MISSING" in joined


def test_ch19_mcp_router_schema_and_end_to_end_wiring(tmp_path: Path) -> None:
    assert "19" in CHAPTER_INPUT_MODELS
    schema_res = get_chapter_schema_resource("metas://schemas/chapter/19")
    assert schema_res["chapter"] == 19
    assert schema_res["model"] == "Chapter19UnitEconomicsCodIncrementalityInput"
    assert "unit_economics_cod_incrementality_telemetry" in (
        METAS_TOOL_DEFINITIONS[0]["inputSchema"]["properties"]
    )

    router = MetaHospitalMcpRouter(state_db_path=tmp_path / "ch19_test.db")
    base_args = {
        "ad_account_id": "act_ch19_test",
        "total_spend": "1000.00",
        "total_revenue": "3500.00",
        "total_orders": 50,
        "cogs_per_order": "25.00",
        "shipping_and_fees_per_order": "5.00",
        "emq_score": "9.0",
        "dedup_rate_pct": "97.0",
        "cfs_score": "4.3",
        "max_buc_pct": "10.0",
    }

    res_fail = router.handle_tool_call(
        "meta_hospital_diagnose",
        {
            **base_args,
            "unit_economics_cod_incrementality_telemetry": {
                "contribution_margin": {"actual_cpa": "1200.00"},
                "cod_fraud_defense": {"thank_you_page_fires_purchase": True},
            },
        },
    )
    assert res_fail["ok"] is True
    data = res_fail["data"]
    ch19_out = data["chapter19_unit_economics_cod_incrementality_audit"]
    assert ch19_out["overall_passed"] is False
    assert ch19_out["scaling_blocked"] is True

    blockers = data["five_gate_preview"]["failed_gates"]
    assert any(
        "GATE_5_CHAPTER_BLOCKER" in g and "CH19_UNIT_ECON_COD_INCREMENTALITY" in g
        for g in blockers
    )

    treatments = data["queued_treatments"]
    assert any(t["action_id"].startswith("CH19_T") for t in treatments)
    assert all(t["default_status"] == "PAUSED" for t in treatments)

    res_pass = router.handle_tool_call(
        "meta_hospital_diagnose",
        {
            **base_args,
            "unit_economics_cod_incrementality_telemetry": {
                "contribution_margin": {},
                "ltv_cac_payback": {},
                "cod_fraud_defense": {},
                "incrementality_lift": {},
                "cross_channel_attribution": {},
            },
        },
    )
    assert res_pass["ok"] is True
    assert (
        res_pass["data"]["chapter19_unit_economics_cod_incrementality_audit"]["overall_passed"]
        is True
    )
    assert (
        res_pass["data"]["chapter19_unit_economics_cod_incrementality_audit"]["scaling_blocked"]
        is False
    )


def test_ch19_edge_cases_inf_nan_and_arch_gate() -> None:
    auditor = Chapter19UnitEconomicsCodIncrementalityAuditor()

    for bad in ("NaN", "Infinity", "-Infinity"):
        with pytest.raises(ValidationError):
            ContributionMarginInput(gross_aov=bad)  # type: ignore[arg-type]
        with pytest.raises(ValidationError):
            CodFraudDefenseInput(cod_return_rate_pct=bad)  # type: ignore[arg-type]
        with pytest.raises(ValidationError):
            IncrementalityLiftInput(incremental_roas=bad)  # type: ignore[arg-type]

    # Empty input must emit warning and not block scaling
    empty_report = auditor.run_audit(
        Chapter19UnitEconomicsCodIncrementalityInput(ad_account_id="act_empty")
    )
    assert empty_report.overall_passed is True
    assert empty_report.scaling_blocked is False
    assert len(empty_report.warnings) == 1

    # Gemini review fix 1: 100% prepaid store (cod_share_pct=0) must not fail COD two-stage gate
    prepaid = auditor.audit_cod_fraud_defense(
        CodFraudDefenseInput(
            cod_share_pct=Decimal("0.00"),
            thank_you_page_fires_purchase=True,
            server_capi_purchase_on_confirm_only=False,
        )
    )
    assert prepaid.passed is True
    assert prepaid.two_stage_capi_compliant is True
    assert prepaid.fraud_gate_compliant is True

    # Gemini review fix 2: channel_shares_pct rejects NaN/Inf; single-channel aligns triangulation_compliant
    for bad in ("NaN", "Infinity"):
        with pytest.raises(ValidationError):
            CrossChannelAttributionInput(channel_shares_pct={"meta": bad})  # type: ignore[dict-item]
    single_ch = auditor.audit_cross_channel_attribution(
        CrossChannelAttributionInput(
            paid_channels_count=1,
            hdyhau_survey_enabled=False,
            triangulation_sheet_active=False,
        )
    )
    assert single_ch.passed is True
    assert single_ch.triangulation_compliant is True

    # Gemini review fix 3: target_cm3 >= cm2 flags CH19_TARGET_CM3_EXCEEDS_CM2 & quantized zero margins
    target_exceeds = auditor.audit_contribution_margin(
        ContributionMarginInput(
            actual_cpa=Decimal("900.00"),
            target_cm3_profit_per_order=Decimal("1200.00"),
            sgtm_profit_value_enabled=False,
        )
    )
    assert "CH19_TARGET_CM3_EXCEEDS_CM2" in "\n".join(target_exceeds.findings)
    assert "CH19_SGTM_PROFIT_VALUE_DISABLED" in "\n".join(target_exceeds.findings)

    # Gemini review fix 4: experiment_method="none" returns attribution_multiplier=None; invalid holdout -> not powered
    no_exp = auditor.audit_incrementality_lift(
        IncrementalityLiftInput(
            monthly_ad_spend_usd=Decimal("5000.00"),
            experiment_method="none",
        )
    )
    assert no_exp.passed is True
    assert no_exp.attribution_multiplier is None
    assert no_exp.statistically_powered is False

    under_holdout = auditor.audit_incrementality_lift(
        IncrementalityLiftInput(
            experiment_method="conversion_lift_rct",
            holdout_pct=Decimal("5.00"),
        )
    )
    assert under_holdout.statistically_powered is False

    zero_geo_holdout = auditor.audit_incrementality_lift(
        IncrementalityLiftInput(
            experiment_method="geo_holdout",
            holdout_pct=Decimal("0.00"),
            test_duration_days=21,
        )
    )
    assert zero_geo_holdout.passed is False
    assert zero_geo_holdout.statistically_powered is False
    assert "CH19_HOLDOUT_PCT_INVALID" in "\n".join(zero_geo_holdout.findings)

    under_sum_shares = auditor.audit_cross_channel_attribution(
        CrossChannelAttributionInput(
            channel_shares_pct={"meta": Decimal("30.00"), "google": Decimal("20.00")}
        )
    )
    assert under_sum_shares.passed is False
    assert "CH19_HDYHAU_SHARES_SUM_INVALID" in "\n".join(under_sum_shares.findings)

    repo_root = Path(__file__).resolve().parents[2]
    src_root = repo_root / "src" / "cortexa"
    gate = ArchitectureAndAntiGamingGate(src_root)

    mod_path = src_root / "session" / "chapter19_unit_economics_cod_incrementality_auditor.py"
    violations = gate.audit_source_text(
        mod_path.read_text(encoding="utf-8"),
        virtual_rel_path="session/chapter19_unit_economics_cod_incrementality_auditor.py",
        check_mock=True,
    )
    assert violations == [], f"arch_gate violations in chapter19 auditor: {violations}"

    test_violations = gate.audit_source_text(
        Path(__file__).read_text(encoding="utf-8"),
        virtual_rel_path="tests/integration/test_chapter19_unit_economics_cod_incrementality_auditor.py",
        check_mock=True,
    )
    assert test_violations == [], f"arch_gate violations in chapter19 test: {test_violations}"
