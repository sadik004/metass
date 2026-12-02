"""Integration tests for Chapter 8: Incrementality, Blended ROAS, MER & P&L Cash-Flow Auditor."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from cortexa.contracts.arch_gate import ArchitectureAndAntiGamingGate
from cortexa.gateways.meta_hospital_tools import MetaHospitalMcpRouter
from cortexa.gateways.meta_insights_etl import get_chapter_schema_resource
from cortexa.session.chapter8_incrementality_mer_auditor import (
    CannibalizationAuditInput,
    CannibalizationCampaignInput,
    Chapter8IncrementalityMerAuditor,
    Chapter8IncrementalityMerInput,
    IncrementalityAuditInput,
    IncrementalityObservationInput,
    LiftExperimentAuditInput,
    LiftExperimentInput,
    MerAuditInput,
    MerLedgerDayInput,
    PnlCashflowInput,
)


def test_chapter8_incrementality_1dv_inflation_decoupling_and_holdout() -> None:
    auditor = Chapter8IncrementalityMerAuditor()
    bad_rep = auditor.audit_incrementality(
        IncrementalityAuditInput(
            observations=[
                IncrementalityObservationInput(
                    period_label="week_1",
                    meta_spend=Decimal("5000.00"),
                    reported_revenue_7dc=Decimal("6000.00"),
                    reported_revenue_1dv=Decimal("4000.00"),
                    total_store_revenue=Decimal("9000.00"),
                    new_customer_revenue=Decimal("4000.00"),
                ),
                IncrementalityObservationInput(
                    period_label="week_2",
                    meta_spend=Decimal("2000.00"),
                    reported_revenue_7dc=Decimal("3000.00"),
                    reported_revenue_1dv=Decimal("1000.00"),
                    total_store_revenue=Decimal("8800.00"),
                    new_customer_revenue=Decimal("3900.00"),
                    retargeting_holdout_city_revenue_drop_pct=Decimal("1.50"),
                ),
            ]
        )
    )
    assert bad_rep.passed is False
    assert "week_1" in bad_rep.flagged_periods
    assert "week_2" in bad_rep.flagged_periods
    assert any("HIGH_VIEW_THROUGH_INFLATION" in f.codes for f in bad_rep.findings)
    assert any("PLATFORM_REVENUE_EXCEEDS_STORE_REVENUE" in f.codes for f in bad_rep.findings)
    assert any("RETARGETING_NON_INCREMENTAL" in f.codes for f in bad_rep.findings)
    assert any("Organic Baseline" in issue for issue in bad_rep.issues)

    clean_rep = auditor.audit_incrementality(
        IncrementalityAuditInput(
            observations=[
                IncrementalityObservationInput(
                    period_label="week_1",
                    meta_spend=Decimal("3000.00"),
                    reported_revenue_7dc=Decimal("7500.00"),
                    reported_revenue_1dv=Decimal("1500.00"),
                    total_store_revenue=Decimal("15000.00"),
                    new_customer_revenue=Decimal("8000.00"),
                ),
                IncrementalityObservationInput(
                    period_label="week_2",
                    meta_spend=Decimal("4200.00"),
                    reported_revenue_7dc=Decimal("10500.00"),
                    reported_revenue_1dv=Decimal("2000.00"),
                    total_store_revenue=Decimal("20500.00"),
                    new_customer_revenue=Decimal("11200.00"),
                    retargeting_holdout_city_revenue_drop_pct=Decimal("8.50"),
                ),
            ]
        )
    )
    assert clean_rep.passed is True
    assert clean_rep.flagged_periods == []


def test_chapter8_mer_ledger_scale_vs_audit_discrepancy() -> None:
    auditor = Chapter8IncrementalityMerAuditor()
    healthy = auditor.audit_mer_ledger(
        MerAuditInput(
            days=[
                MerLedgerDayInput(
                    date_label="2026-12-01",
                    total_net_revenue=Decimal("22500.00"),
                    new_customer_revenue=Decimal("13000.00"),
                    total_ad_spend=Decimal("5000.00"),
                    new_customers_count=200,
                    platform_reported_roas=Decimal("2.00"),
                )
            ],
            target_ncac=Decimal("30.00"),
        )
    )
    assert healthy.passed is True
    assert healthy.blended_mer == Decimal("4.50")
    assert healthy.blended_amer == Decimal("2.60")
    assert healthy.blended_ncac == Decimal("25.00")
    assert healthy.overall_verdict == "SCALE_ECOSYSTEM_HEALTHY"

    mirage = auditor.audit_mer_ledger(
        MerAuditInput(
            days=[
                MerLedgerDayInput(
                    date_label="2026-12-02",
                    total_net_revenue=Decimal("9000.00"),
                    new_customer_revenue=Decimal("3000.00"),
                    total_ad_spend=Decimal("5000.00"),
                    new_customers_count=50,
                    platform_reported_roas=Decimal("5.20"),
                )
            ],
            target_ncac=Decimal("60.00"),
        )
    )
    assert mirage.passed is False
    assert mirage.blended_mer == Decimal("1.80")
    assert mirage.overall_verdict == "AUDIT_DISCREPANCY"
    assert mirage.discrepancy_days == ["2026-12-02"]
    assert any("nCAC Breach" in issue for issue in mirage.issues)


def test_chapter8_cannibalization_prevention_rules() -> None:
    auditor = Chapter8IncrementalityMerAuditor()
    bad = auditor.audit_cannibalization(
        CannibalizationAuditInput(
            campaigns=[
                CannibalizationCampaignInput(
                    campaign_id="c_cold",
                    campaign_role="COLD_PROSPECTING",
                    daily_budget=Decimal("400.00"),
                    excludes_180d_purchasers=False,
                ),
                CannibalizationCampaignInput(
                    campaign_id="c_asc",
                    campaign_role="ASC",
                    daily_budget=Decimal("300.00"),
                    existing_customer_budget_cap_pct=Decimal("25.00"),
                    asc_new_audience_spend_pct=Decimal("70.00"),
                ),
                CannibalizationCampaignInput(
                    campaign_id="c_retarg",
                    campaign_role="RETARGETING",
                    daily_budget=Decimal("300.00"),
                    has_social_proof_or_guarantee_creative=False,
                ),
                CannibalizationCampaignInput(
                    campaign_id="c_paused",
                    effective_status="PAUSED",
                    campaign_role="RETARGETING",
                    daily_budget=Decimal("5000.00"),
                ),
            ]
        )
    )
    assert bad.passed is False
    assert bad.active_campaigns_checked == 3
    assert bad.retargeting_budget_share_pct == Decimal("30.00")
    assert set(bad.cannibalizing_campaign_ids) == {"c_cold", "c_asc"}
    assert any("Retargeting Trap" in i for i in bad.issues)

    clean = auditor.audit_cannibalization(
        CannibalizationAuditInput(
            campaigns=[
                CannibalizationCampaignInput(
                    campaign_id="c_cold",
                    campaign_role="COLD_PROSPECTING",
                    daily_budget=Decimal("400.00"),
                    excludes_180d_purchasers=True,
                ),
                CannibalizationCampaignInput(
                    campaign_id="c_asc",
                    campaign_role="ASC",
                    daily_budget=Decimal("500.00"),
                    existing_customer_budget_cap_pct=None,
                    asc_new_audience_spend_pct=Decimal("92.00"),
                ),
                CannibalizationCampaignInput(
                    campaign_id="c_retarg",
                    campaign_role="RETARGETING",
                    daily_budget=Decimal("100.00"),
                    has_social_proof_or_guarantee_creative=True,
                ),
            ]
        )
    )
    assert clean.passed is True
    assert clean.retargeting_budget_share_pct == Decimal("10.00")
    assert clean.cannibalizing_campaign_ids == []

    trap_only = auditor.run_audit(
        Chapter8IncrementalityMerInput(
            ad_account_id="act_trap",
            cannibalization=CannibalizationAuditInput(
                campaigns=[
                    CannibalizationCampaignInput(
                        campaign_id="c_cold_ok",
                        campaign_role="COLD_PROSPECTING",
                        daily_budget=Decimal("800.00"),
                        excludes_180d_purchasers=True,
                    ),
                    CannibalizationCampaignInput(
                        campaign_id="c_retarg_heavy",
                        campaign_role="RETARGETING",
                        daily_budget=Decimal("200.00"),
                    ),
                ]
            ),
        )
    )
    assert trap_only.overall_passed is False
    assert trap_only.scaling_blocked is True


def test_chapter8_lift_experiments_and_pnl_handbook_math() -> None:
    auditor = Chapter8IncrementalityMerAuditor()
    lift_bad = auditor.audit_lift_experiments(
        LiftExperimentAuditInput(
            monthly_ad_spend=Decimal("20000.00"),
            experiments=[],
        )
    )
    assert lift_bad.passed is False

    lift_good = auditor.audit_lift_experiments(
        LiftExperimentAuditInput(
            monthly_ad_spend=Decimal("20000.00"),
            experiments=[
                LiftExperimentInput(
                    experiment_id="exp_1",
                    method="META_CONVERSION_LIFT",
                    holdout_pct=Decimal("10.00"),
                    duration_days=21,
                    statistical_confidence_pct=Decimal("92.00"),
                    incremental_roas=Decimal("2.40"),
                    platform_roas=Decimal("3.00"),
                )
            ],
        )
    )
    assert lift_good.passed is True
    assert lift_good.avg_attribution_multiplier == Decimal("0.80")

    # Exact Handbook 8.5 example: AOV=2000, COGS=600, Shipping/Return=200, 2% fee=40
    pnl = auditor.audit_pnl_cashflow(
        PnlCashflowInput(
            aov=Decimal("2000.00"),
            cogs_and_packaging=Decimal("600.00"),
            shipping_and_return_loss=Decimal("200.00"),
            gateway_or_cod_fee_pct=Decimal("2.00"),
            desired_net_profit_per_order=Decimal("400.00"),
            delivery_success_rate=Decimal("1.00"),
            working_capital_days=21,
            courier_payout_cycle_days=7,
            current_cpa=Decimal("700.00"),
            current_roas=Decimal("2.85"),
        )
    )
    assert pnl.passed is True
    assert pnl.gateway_fee_amount == Decimal("40.00")
    assert pnl.pre_ad_margin == Decimal("1160.00")
    assert pnl.gross_margin_pct == Decimal("58.00")
    assert pnl.break_even_cpa == Decimal("1160.00")
    assert pnl.break_even_roas == Decimal("1.72")
    assert pnl.target_cpa == Decimal("760.00")
    assert pnl.target_roas == Decimal("2.63")
    assert pnl.delivery_adjusted_margin == Decimal("1160.00")

    # COD delivery_success_rate=0.75: pre_ad_margin=400 -> delivery_adjusted=300 -> CPA 350 fails
    pnl_cod = auditor.audit_pnl_cashflow(
        PnlCashflowInput(
            aov=Decimal("1000.00"),
            cogs_and_packaging=Decimal("480.00"),
            shipping_and_return_loss=Decimal("100.00"),
            gateway_or_cod_fee_pct=Decimal("2.00"),
            delivery_success_rate=Decimal("0.75"),
            working_capital_days=21,
            courier_payout_cycle_days=7,
            current_cpa=Decimal("350.00"),
        )
    )
    assert pnl_cod.passed is False
    assert pnl_cod.pre_ad_margin == Decimal("400.00")
    assert pnl_cod.delivery_adjusted_margin == Decimal("300.00")
    assert pnl_cod.break_even_cpa == Decimal("300.00")
    assert any("Break-Even CPA" in i for i in pnl_cod.issues)

    pnl_squeeze = auditor.audit_pnl_cashflow(
        PnlCashflowInput(
            aov=Decimal("1000.00"),
            cogs_and_packaging=Decimal("700.00"),
            shipping_and_return_loss=Decimal("250.00"),
            gateway_or_cod_fee_pct=Decimal("2.00"),
            working_capital_days=10,
            courier_payout_cycle_days=15,
            current_cpa=Decimal("150.00"),
        )
    )
    assert pnl_squeeze.passed is False
    assert any("Working capital" in i for i in pnl_squeeze.issues)
    assert any("Cash Conversion Cycle" in i for i in pnl_squeeze.issues)


def test_chapter8_mcp_router_five_gate_blocking_and_schema_resource(tmp_path: Path) -> None:
    router = MetaHospitalMcpRouter(
        meta_access_token="dummy_token",
        state_db_path=str(tmp_path / "ch8_state.db"),
    )
    schema_ch8 = router.read_resource("metas://schemas/chapter/8")
    assert schema_ch8["chapter"] == 8
    assert schema_ch8["model"] == "Chapter8IncrementalityMerInput"
    index = get_chapter_schema_resource("metas://schemas/chapter/index")
    assert "8" in index["chapters"]

    diag_res = router.handle_tool_call(
        "meta_hospital_diagnose",
        {
            "ad_account_id": "act_800",
            "total_spend": "5000.00",
            "total_revenue": "20000.00",
            "total_orders": 200,
            "cogs_per_order": "30.00",
            "shipping_and_fees_per_order": "10.00",
            "emq_score": "8.80",
            "dedup_rate_pct": "97.00",
            "cfs_score": "4.20",
            "ncac_campaigns": [
                {
                    "campaign_id": "camp_win_8",
                    "total_spend": "5000.00",
                    "new_customer_orders": 150,
                    "returning_customer_orders": 50,
                    "new_customer_revenue": "15000.00",
                    "returning_customer_revenue": "5000.00",
                    "control_conversions": 50,
                    "control_trials": 1000,
                    "variant_conversions": 90,
                    "variant_trials": 1000,
                }
            ],
            "incrementality_mer_telemetry": {
                "mer_ledger": {
                    "days": [
                        {
                            "date_label": "2026-12-01",
                            "total_net_revenue": "9000.00",
                            "new_customer_revenue": "3000.00",
                            "total_ad_spend": "5000.00",
                            "new_customers_count": 50,
                            "platform_reported_roas": "5.50",
                        }
                    ]
                }
            },
        },
    )
    assert diag_res["ok"] is True
    data = diag_res["data"]
    ch8_out = data["chapter8_incrementality_mer_audit"]
    assert ch8_out["overall_passed"] is False
    assert ch8_out["scaling_blocked"] is True
    assert any(
        "GATE_5_CHAPTER_BLOCKER: CH8_INC_MER:" in g
        for g in data["five_gate_preview"]["failed_gates"]
    )

    scale_action_id = next(
        t["action_id"]
        for t in data["queued_treatments"]
        if t["tier"] == "TIER_3_LIVE_SCALE"
    )
    treat_resp = router.handle_tool_call(
        "meta_hospital_treat",
        {
            "ad_account_id": "act_800",
            "approved_action_ids": [scale_action_id],
            "hitl_approved": True,
        },
    )
    assert treat_resp["ok"] is True
    assert treat_resp["data"]["aborted_count"] == 1
    assert treat_resp["data"]["executed_count"] == 0


def test_chapter8_edge_cases_inf_nan_empty_and_arch_gate() -> None:
    with pytest.raises(ValidationError):
        MerLedgerDayInput(
            date_label="bad",
            total_net_revenue=Decimal("NaN"),
            new_customer_revenue=Decimal("0"),
            total_ad_spend=Decimal("100"),
        )

    with pytest.raises(ValidationError):
        PnlCashflowInput(
            aov=Decimal("Infinity"),
            cogs_and_packaging=Decimal("100"),
            shipping_and_return_loss=Decimal("50"),
        )

    auditor = Chapter8IncrementalityMerAuditor()
    empty_rep = auditor.audit(Chapter8IncrementalityMerInput(ad_account_id="act_empty"))
    assert empty_rep.overall_passed is True
    assert empty_rep.scaling_blocked is False
    assert len(empty_rep.warnings) == 1

    repo_root = Path(__file__).resolve().parents[2]
    src_root = repo_root / "src" / "cortexa"
    gate = ArchitectureAndAntiGamingGate(src_root)

    mod_path = src_root / "session" / "chapter8_incrementality_mer_auditor.py"
    violations = gate.audit_source_text(
        mod_path.read_text(encoding="utf-8"),
        virtual_rel_path="session/chapter8_incrementality_mer_auditor.py",
        check_mock=True,
    )
    assert violations == [], f"arch_gate violations in chapter8 auditor: {violations}"

    test_violations = gate.audit_source_text(
        Path(__file__).read_text(encoding="utf-8"),
        virtual_rel_path="tests/integration/test_chapter8_incrementality_mer_auditor.py",
        check_mock=True,
    )
    assert test_violations == [], f"arch_gate violations in chapter8 test: {test_violations}"
