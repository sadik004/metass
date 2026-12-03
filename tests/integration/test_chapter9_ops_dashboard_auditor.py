"""Integration tests for Chapter 9: Daily Admin Checklist, Executive Dashboard & 50-Point Audit."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from cortexa.contracts.arch_gate import ArchitectureAndAntiGamingGate
from cortexa.gateways.meta_hospital_tools import MetaHospitalMcpRouter
from cortexa.gateways.meta_insights_etl import get_chapter_schema_resource
from cortexa.session.chapter9_ops_dashboard_auditor import (
    CadenceAdEvaluation,
    Chapter9OpsDashboardAuditor,
    Chapter9OpsDashboardInput,
    ExecutiveDashboardInput,
    MorningTriageInput,
    OptimizationCadenceInput,
    PanicHandlingInput,
    Scorecard50Input,
    TriageAdObservation,
)


_ALL_12_EXEC_COLUMNS = [
    "Delivery",
    "Budget",
    "Amount Spent",
    "Purchases",
    "Cost per Purchase",
    "Purchase Value",
    "ROAS",
    "CPM",
    "Outbound CTR",
    "Cost per Outbound Click",
    "Hook Rate",
    "Frequency",
]


def test_chapter9_morning_triage_billing_bleeding_runaway_and_changelog() -> None:
    auditor = Chapter9OpsDashboardAuditor()

    bad = auditor.audit_morning_triage(
        MorningTriageInput(
            payment_failed_or_disabled=True,
            pixel_capi_active=False,
            yesterday_purchases=0,
            yesterday_total_spend=Decimal("500.00"),
            yesterday_backend_revenue=Decimal("800.00"),
            yesterday_new_customer_revenue=Decimal("400.00"),
            target_min_mer=Decimal("2.50"),
            target_cpa=Decimal("50.00"),
            daily_budget=Decimal("500.00"),
            today_spend_so_far=Decimal("450.00"),
            hours_elapsed_today=Decimal("6"),
            unmoderated_negative_or_spam_comments=3,
            edits_made_today=2,
            change_log_entries_today=0,
            ads=[
                TriageAdObservation(
                    ad_id="ad_bleed",
                    spend_last_3d=Decimal("160.00"),
                    purchases_last_3d=0,
                    spend_last_7d=Decimal("300.00"),
                    purchases_last_7d=0,
                ),
                TriageAdObservation(
                    ad_id="ad_watch",
                    spend_last_3d=Decimal("110.00"),
                    purchases_last_3d=0,
                    spend_last_7d=Decimal("250.00"),
                    purchases_last_7d=4,
                ),
            ],
        )
    )
    assert bad.passed is False
    assert bad.yesterday_mer == Decimal("1.60")
    assert bad.yesterday_amer == Decimal("0.80")
    assert bad.runaway_spend_detected is True
    assert bad.bleeding_ad_ids == ["ad_bleed"]
    assert bad.watchlist_ad_ids == ["ad_watch"]
    assert any("Billing" in i for i in bad.issues)
    assert any("Pixel" in i for i in bad.issues)
    assert any("Signal Drop" in i for i in bad.issues)
    assert any("Bleeding Ad" in i for i in bad.issues)
    assert any("Change Log" in i for i in bad.issues)
    assert any("Comment Hygiene" in w for w in bad.warnings)
    assert any("Watchlist Ad" in w for w in bad.warnings)

    good = auditor.audit_morning_triage(
        MorningTriageInput(
            payment_failed_or_disabled=False,
            pixel_capi_active=True,
            yesterday_purchases=18,
            yesterday_total_spend=Decimal("400.00"),
            yesterday_backend_revenue=Decimal("1600.00"),
            yesterday_new_customer_revenue=Decimal("1100.00"),
            target_min_mer=Decimal("2.50"),
            target_cpa=Decimal("30.00"),
            daily_budget=Decimal("400.00"),
            today_spend_so_far=Decimal("180.00"),
            hours_elapsed_today=Decimal("12"),
            unmoderated_negative_or_spam_comments=0,
            edits_made_today=1,
            change_log_entries_today=1,
        )
    )
    assert good.passed is True
    assert good.yesterday_mer == Decimal("4.00")
    assert good.runaway_spend_detected is False


def test_chapter9_optimization_cadence_kill_scale_post_id_and_monthly() -> None:
    auditor = Chapter9OpsDashboardAuditor()

    bad = auditor.audit_optimization_cadence(
        OptimizationCadenceInput(
            weekly_edit_days_count=6,
            change_log_entries_this_week=1,
            is_monthly_review_due=True,
            monthly_reconciliation_completed=False,
            ads=[
                CadenceAdEvaluation(
                    ad_id="sb_loser",
                    zone="SANDBOX",
                    spend_7d=Decimal("120.00"),
                    purchases_7d=1,
                    target_cpa=Decimal("50.00"),
                    hook_rate_pct=Decimal("18.00"),
                    outbound_ctr_pct=Decimal("0.70"),
                ),
                CadenceAdEvaluation(
                    ad_id="sb_winner_no_postid",
                    zone="SANDBOX",
                    spend_7d=Decimal("200.00"),
                    purchases_7d=8,
                    target_cpa=Decimal("50.00"),
                    is_winner_in_sandbox=True,
                    graduated_with_post_id=False,
                ),
                CadenceAdEvaluation(
                    ad_id="main_bleeder",
                    zone="MAIN",
                    spend_7d=Decimal("500.00"),
                    purchases_7d=5,
                    break_even_cpa=Decimal("60.00"),
                    frequency_7d=Decimal("3.10"),
                    consecutive_profitable_days=4,
                    proposed_budget_increase_pct=Decimal("15.00"),
                ),
                CadenceAdEvaluation(
                    ad_id="main_bad_scale",
                    zone="MAIN",
                    spend_7d=Decimal("300.00"),
                    purchases_7d=10,
                    break_even_cpa=Decimal("60.00"),
                    consecutive_profitable_days=4,
                    proposed_budget_increase_pct=Decimal("35.00"),
                    proposed_budget_change_hour_local=14,
                ),
            ],
        )
    )
    assert bad.passed is False
    assert "sb_loser" in bad.pause_candidates
    assert "main_bleeder" in bad.pause_candidates
    assert "main_bleeder" in bad.hook_refresh_candidates
    assert any("Over-Optimizing" in i for i in bad.issues)
    assert any("Change Log" in i for i in bad.issues)
    assert any("Scale Conflict" in i for i in bad.issues)
    bleeder_finding = next(f for f in bad.findings if f.ad_id == "main_bleeder")
    assert bleeder_finding.action == "PAUSE"
    assert any("Monthly Routine" in i for i in bad.issues)
    assert any("Post ID" in i for i in bad.issues)
    assert any("20% limit" in i for i in bad.issues)
    assert any("Midnight Rule" in w for w in bad.warnings)

    good = auditor.audit_optimization_cadence(
        OptimizationCadenceInput(
            weekly_edit_days_count=2,
            is_monthly_review_due=True,
            monthly_reconciliation_completed=True,
            ads=[
                CadenceAdEvaluation(
                    ad_id="main_clean_scale",
                    zone="MAIN",
                    spend_7d=Decimal("400.00"),
                    purchases_7d=16,
                    break_even_cpa=Decimal("50.00"),
                    frequency_7d=Decimal("2.10"),
                    consecutive_profitable_days=4,
                    proposed_budget_increase_pct=Decimal("20.00"),
                    proposed_budget_change_hour_local=0,
                )
            ],
        )
    )
    assert good.passed is True
    assert good.findings[0].action == "SCALE_20PCT"


def test_chapter9_executive_dashboard_and_panic_handling() -> None:
    auditor = Chapter9OpsDashboardAuditor()

    dash_bad = auditor.audit_executive_dashboard(
        ExecutiveDashboardInput(
            ads_manager_preset_columns=["Delivery", "Budget", "ROAS"],
            has_top_kpi_cards=True,
            has_spend_vs_revenue_trend_chart=False,
            has_top5_winning_creatives_thumbnails=False,
            has_weekly_action_notes_3lines=True,
            date_range_comparison_on=False,
            currency_matches_store=False,
            connector_sync_healthy=False,
        )
    )
    assert dash_bad.passed is False
    assert len(dash_bad.missing_preset_columns) == 9
    assert dash_bad.looker_blocks_present == 2

    dash_good = auditor.audit_executive_dashboard(
        ExecutiveDashboardInput(
            ads_manager_preset_columns=_ALL_12_EXEC_COLUMNS,
            has_top_kpi_cards=True,
            has_spend_vs_revenue_trend_chart=True,
            has_top5_winning_creatives_thumbnails=True,
            has_weekly_action_notes_3lines=True,
            date_range_comparison_on=True,
            currency_matches_store=True,
            connector_sync_healthy=True,
        )
    )
    assert dash_good.passed is True
    assert dash_good.missing_preset_columns == []
    assert dash_good.looker_blocks_present == 4

    panic_calm = auditor.evaluate_panic_handling(
        PanicHandlingInput(
            website_and_checkout_live=True,
            events_manager_atc_vc_flowing=True,
            today_cpm=Decimal("12.50"),
            avg_7d_cpm=Decimal("11.80"),
            today_outbound_ctr_pct=Decimal("1.45"),
            avg_7d_outbound_ctr_pct=Decimal("1.50"),
            today_cpc=Decimal("0.86"),
            avg_7d_cpc=Decimal("0.82"),
            rolling_7d_roas=Decimal("3.40"),
            target_roas=Decimal("2.80"),
            automated_stop_loss_active=True,
            client_requested_emergency_pause=True,
        )
    )
    assert panic_calm.passed is True
    assert panic_calm.verdict == "CALM_CLIENT_HOLD_STEADY"
    assert panic_calm.recommend_pause_now is False

    panic_outage = auditor.evaluate_panic_handling(
        PanicHandlingInput(
            website_and_checkout_live=False,
            events_manager_atc_vc_flowing=True,
            today_cpm=Decimal("12.00"),
            avg_7d_cpm=Decimal("12.00"),
            today_outbound_ctr_pct=Decimal("1.20"),
            avg_7d_outbound_ctr_pct=Decimal("1.20"),
            today_cpc=Decimal("1.00"),
            avg_7d_cpc=Decimal("1.00"),
            rolling_7d_roas=Decimal("3.40"),
            target_roas=Decimal("2.80"),
        )
    )
    assert panic_outage.passed is False
    assert panic_outage.verdict == "REAL_OUTAGE_INTERVENE"
    assert panic_outage.recommend_pause_now is True


def test_chapter9_50_point_scorecard_tiers() -> None:
    auditor = Chapter9OpsDashboardAuditor()

    critical = auditor.audit_50_point_scorecard(
        Scorecard50Input(point_results={i: True for i in range(1, 21)})
    )
    assert critical.total_score == Decimal("40.00")
    assert critical.tier == "CRITICAL"
    assert critical.passed is False
    assert len(critical.failed_point_ids) == 30

    growth = auditor.audit_50_point_scorecard(
        Scorecard50Input(point_results={i: True for i in range(1, 31)})
    )
    assert growth.total_score == Decimal("60.00")
    assert growth.tier == "GROWTH_READY"
    assert growth.passed is False

    elite_80 = auditor.audit_50_point_scorecard(
        Scorecard50Input(point_results={i: True for i in range(1, 41)})
    )
    assert elite_80.total_score == Decimal("80.00")
    assert elite_80.tier == "ELITE"
    assert elite_80.passed is True
    assert len(elite_80.failed_point_ids) == 10

    elite = auditor.audit_50_point_scorecard(
        Scorecard50Input(point_results={i: True for i in range(1, 51)})
    )
    assert elite.total_score == Decimal("100.00")
    assert elite.tier == "ELITE"
    assert elite.passed is True
    assert elite.failed_point_ids == []


def test_chapter9_mcp_router_five_gate_blocking_and_schema_resource(tmp_path: Path) -> None:
    router = MetaHospitalMcpRouter(
        meta_access_token="dummy_token",
        state_db_path=str(tmp_path / "ch9_state.db"),
    )
    schema_idx = get_chapter_schema_resource("metas://schemas/chapter/index")
    assert "9" in schema_idx["chapters"]

    schema_9 = router.read_resource("metas://schemas/chapter/9")
    assert schema_9["chapter"] == 9
    assert schema_9["model"] == "Chapter9OpsDashboardInput"

    diag_res = router.handle_tool_call(
        "meta_hospital_diagnose",
        {
            "ad_account_id": "act_ch9_block",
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
                    "campaign_id": "camp_win_9",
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
            "ops_dashboard_telemetry": {
                "morning_triage": {
                    "payment_failed_or_disabled": True,
                    "yesterday_total_spend": "500.00",
                    "yesterday_backend_revenue": "1500.00",
                },
                "scorecard_50": {
                    "point_results": {str(i): True for i in range(1, 15)},
                },
            },
        },
    )
    assert diag_res["ok"] is True
    data = diag_res["data"]
    ch9_out = data["chapter9_ops_dashboard_audit"]
    assert ch9_out["overall_passed"] is False
    assert ch9_out["scaling_blocked"] is True
    assert any(
        "GATE_5_CHAPTER_BLOCKER: CH9_OPS_AUDIT:" in g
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
            "ad_account_id": "act_ch9_block",
            "approved_action_ids": [scale_action_id],
            "hitl_approved": True,
        },
    )
    assert treat_resp["ok"] is True
    assert treat_resp["data"]["aborted_count"] == 1
    assert treat_resp["data"]["executed_count"] == 0


def test_chapter9_edge_cases_inf_nan_empty_and_arch_gate() -> None:
    auditor = Chapter9OpsDashboardAuditor()

    empty_rep = auditor.run_audit(Chapter9OpsDashboardInput(ad_account_id="act_empty"))
    assert empty_rep.passed is True
    assert empty_rep.scaling_blocked is False
    assert empty_rep.warnings

    with pytest.raises(ValidationError):
        MorningTriageInput(yesterday_total_spend=Decimal("NaN"))
    with pytest.raises(ValidationError):
        PanicHandlingInput(
            today_cpm=Decimal("Infinity"),
            avg_7d_cpm=Decimal("10"),
            today_outbound_ctr_pct=Decimal("1"),
            avg_7d_outbound_ctr_pct=Decimal("1"),
            today_cpc=Decimal("1"),
            avg_7d_cpc=Decimal("1"),
            rolling_7d_roas=Decimal("3"),
            target_roas=Decimal("2"),
        )

    repo_root = Path(__file__).resolve().parents[2]
    src_root = repo_root / "src" / "cortexa"
    gate = ArchitectureAndAntiGamingGate(src_root)

    mod_path = src_root / "session" / "chapter9_ops_dashboard_auditor.py"
    violations = gate.audit_source_text(
        mod_path.read_text(encoding="utf-8"),
        virtual_rel_path="session/chapter9_ops_dashboard_auditor.py",
        check_mock=True,
    )
    assert violations == [], f"arch_gate violations in chapter9 auditor: {violations}"

    test_violations = gate.audit_source_text(
        Path(__file__).read_text(encoding="utf-8"),
        virtual_rel_path="tests/integration/test_chapter9_ops_dashboard_auditor.py",
        check_mock=True,
    )
    assert test_violations == [], f"arch_gate violations in chapter9 test: {test_violations}"


def test_chapter9_live_lab_edge_case_regressions() -> None:
    """Permanent regressions for Chapter 9 Gate C & expert edge-case probes."""
    auditor = Chapter9OpsDashboardAuditor()

    # 1. 9.1 new_customer_revenue > backend_revenue, zero target_cpa warning, and 3d > 7d telemetry warning
    triage_bad = auditor.audit_morning_triage(
        MorningTriageInput(
            yesterday_total_spend=Decimal("100.00"),
            yesterday_purchases=5,
            yesterday_backend_revenue=Decimal("500.00"),
            yesterday_new_customer_revenue=Decimal("800.00"),
            target_cpa=Decimal("0.00"),
            ads=[
                TriageAdObservation(
                    ad_id="ad_corrupt",
                    spend_last_3d=Decimal("90.00"),
                    purchases_last_3d=0,
                    spend_last_7d=Decimal("40.00"),
                    purchases_last_7d=0,
                )
            ],
        )
    )
    assert triage_bad.passed is False
    assert any("Revenue Integrity" in iss for iss in triage_bad.issues)
    assert any("Telemetry Integrity" in w for w in triage_bad.warnings)
    assert any("Target CPA Missing" in w for w in triage_bad.warnings)

    # 2. 9.2 unprofitable MAIN ad blocked from SCALE_20PCT, 0-conv SANDBOX killed despite high hook, non-midnight held
    cad_rep = auditor.audit_optimization_cadence(
        OptimizationCadenceInput(
            ads=[
                CadenceAdEvaluation(
                    ad_id="main_u",
                    zone="MAIN",
                    spend_7d=Decimal("345.00"),
                    purchases_7d=10,
                    break_even_cpa=Decimal("30.00"),
                    consecutive_profitable_days=3,
                    proposed_budget_increase_pct=Decimal("20.00"),
                    proposed_budget_change_hour_local=0,
                ),
                CadenceAdEvaluation(
                    ad_id="sbx_0",
                    zone="SANDBOX",
                    spend_7d=Decimal("75.00"),
                    purchases_7d=0,
                    target_cpa=Decimal("25.00"),
                    hook_rate_pct=Decimal("30.00"),
                    outbound_ctr_pct=Decimal("1.40"),
                ),
                CadenceAdEvaluation(
                    ad_id="ad_15h",
                    zone="MAIN",
                    spend_7d=Decimal("200.00"),
                    purchases_7d=10,
                    break_even_cpa=Decimal("30.00"),
                    consecutive_profitable_days=4,
                    proposed_budget_increase_pct=Decimal("20.00"),
                    proposed_budget_change_hour_local=15,
                ),
            ]
        )
    )
    assert cad_rep.passed is False
    assert cad_rep.findings[0].action == "HOLD"
    assert "UNPROFITABLE_CPA_CANNOT_SCALE" in cad_rep.findings[0].codes
    assert cad_rep.findings[1].action == "PAUSE"
    assert "PAUSE_SANDBOX_LOSER" in cad_rep.findings[1].codes
    assert cad_rep.findings[2].action == "HOLD"
    assert "BUDGET_CHANGE_NOT_AT_MIDNIGHT" in cad_rep.findings[2].codes

    # 3. 9.4 zero target_roas & zero rolling_7d_roas fails, and anomaly keeps inactive stop-loss warning
    panic_zero = auditor.evaluate_panic_handling(
        PanicHandlingInput(
            today_cpm=Decimal("10.00"),
            avg_7d_cpm=Decimal("10.00"),
            today_outbound_ctr_pct=Decimal("1.20"),
            avg_7d_outbound_ctr_pct=Decimal("1.20"),
            today_cpc=Decimal("0.80"),
            avg_7d_cpc=Decimal("0.80"),
            rolling_7d_roas=Decimal("0.00"),
            target_roas=Decimal("0.00"),
        )
    )
    assert panic_zero.passed is False
    assert panic_zero.verdict == "ROLLING_7D_UNDERPERFORMING_REVIEW"

    panic_anom = auditor.evaluate_panic_handling(
        PanicHandlingInput(
            today_cpm=Decimal("22.00"),
            avg_7d_cpm=Decimal("11.00"),
            today_outbound_ctr_pct=Decimal("1.20"),
            avg_7d_outbound_ctr_pct=Decimal("1.20"),
            today_cpc=Decimal("0.80"),
            avg_7d_cpc=Decimal("0.80"),
            rolling_7d_roas=Decimal("3.50"),
            target_roas=Decimal("3.00"),
            automated_stop_loss_active=False,
        )
    )
    assert panic_anom.verdict == "METRIC_ANOMALY_INVESTIGATE"
    assert any("Stop-Loss" in w for w in panic_anom.warnings)

    # 4. 9.5 omitted scorecard points emit warning & run_audit propagates cadence failure to scaling_blocked
    sc_partial = auditor.audit_50_point_scorecard(Scorecard50Input(point_results={1: True, 2: True}))
    assert any("48 point ID(s) omitted" in w for w in sc_partial.warnings)

    unified_cad = auditor.run_audit(
        Chapter9OpsDashboardInput(
            ad_account_id="act_c9_cad",
            optimization_cadence=OptimizationCadenceInput(
                ads=[
                    CadenceAdEvaluation(
                        ad_id="b1",
                        zone="MAIN",
                        spend_7d=Decimal("200.00"),
                        purchases_7d=2,
                        break_even_cpa=Decimal("30.00"),
                        proposed_budget_increase_pct=Decimal("20.00"),
                    )
                ]
            ),
        )
    )
    assert unified_cad.overall_passed is False
    assert unified_cad.scaling_blocked is True
