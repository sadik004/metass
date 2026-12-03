"""Integration tests for Chapter 7 Practical Budget Scaling, Marginal Saturation & Danger Zone Auditor."""
from __future__ import annotations

import ast
from decimal import Decimal
from pathlib import Path

from pydantic import ValidationError
import pytest

from cortexa.gateways.meta_hospital_tools import MetaHospitalMcpRouter
from cortexa.session.chapter7_budget_scaling_auditor import (
    CboAboCampaignInput,
    CboAboStrategyInput,
    Chapter7BudgetScalingAuditor,
    Chapter7BudgetScalingInput,
    HorizontalScalingCampaignInput,
    HorizontalScalingInput,
    MarginalSaturationInput,
    MarginalSaturationPeriodInput,
    PreScalingDangerZoneInput,
    VerticalScalingAuditInput,
    VerticalScalingCampaignInput,
)
from cortexa.session.meta_ads_browser_bridge import MetaAdsBrowserBridge


def test_chapter7_vertical_scaling_20pct_rule_surfing_shock_and_pullback() -> None:
    inp = Chapter7BudgetScalingInput(
        ad_account_id="act_ch7_01",
        vertical_scaling=VerticalScalingAuditInput(
            campaigns=[
                VerticalScalingCampaignInput(
                    campaign_id="camp_paused",
                    campaign_name="Paused Old",
                    effective_status="PAUSED",
                    previous_daily_budget=Decimal("100.00"),
                    new_daily_budget=Decimal("400.00"),
                ),
                VerticalScalingCampaignInput(
                    campaign_id="camp_safe_20",
                    campaign_name="Safe Midnight 20%",
                    bid_strategy="HIGHEST_VOLUME",
                    previous_daily_budget=Decimal("100.00"),
                    new_daily_budget=Decimal("120.00"),
                    hours_since_last_budget_change=72,
                    stable_days_prior=4,
                    purchases_last_3d=15,
                    roas_last_3d=Decimal("3.50"),
                    target_roas=Decimal("2.50"),
                    change_hour_local=0,
                    change_minute_local=1,
                    automated_rule_configured=True,
                    max_daily_budget_cap=Decimal("500.00"),
                ),
                VerticalScalingCampaignInput(
                    campaign_id="camp_surfing_cap",
                    campaign_name="BFCM Cost Cap Surf",
                    bid_strategy="COST_CAP",
                    previous_daily_budget=Decimal("200.00"),
                    new_daily_budget=Decimal("300.00"),
                    hours_since_last_budget_change=72,
                    stable_days_prior=3,
                    purchases_last_3d=25,
                    change_hour_local=8,
                    change_minute_local=0,
                    is_peak_event_day=True,
                    max_daily_budget_cap=Decimal("1000.00"),
                ),
                VerticalScalingCampaignInput(
                    campaign_id="camp_shock",
                    campaign_name="Shock Uncapped",
                    bid_strategy="HIGHEST_VOLUME",
                    previous_daily_budget=Decimal("200.00"),
                    new_daily_budget=Decimal("600.00"),
                    hours_since_last_budget_change=24,
                    stable_days_prior=2,
                    purchases_last_3d=8,
                    change_hour_local=15,
                    change_minute_local=30,
                    cpa_before_scale=Decimal("20.00"),
                    cpa_after_scale=Decimal("28.00"),
                    hours_post_scale=72,
                ),
                VerticalScalingCampaignInput(
                    campaign_id="camp_slash",
                    campaign_name="Abrupt Cut",
                    previous_daily_budget=Decimal("500.00"),
                    new_daily_budget=Decimal("100.00"),
                ),
            ]
        ),
    )

    rep = MetaAdsBrowserBridge.audit_chapter7_budget_scaling(inp)
    assert rep.overall_passed is False
    assert rep.scaling_blocked is True
    assert rep.vertical_scaling_report is not None
    vrep = rep.vertical_scaling_report
    assert vrep.active_campaigns_checked == 4
    assert vrep.findings[0].scaling_mode == "EXCLUDED_INACTIVE"
    assert vrep.findings[1].scaling_mode == "SAFE_VERTICAL_20_RULE"
    assert vrep.findings[1].budget_change_pct == Decimal("20.00")
    assert vrep.findings[2].scaling_mode == "SURFING_FAST_SCALE"
    assert vrep.findings[2].budget_change_pct == Decimal("50.00")
    assert "camp_shock" in vrep.shock_campaign_ids
    assert "camp_shock" in vrep.pullback_campaign_ids
    assert vrep.findings[3].scaling_mode == "PULLBACK_REQUIRED"
    assert vrep.findings[3].cpa_change_pct == Decimal("40.00")
    assert vrep.findings[4].scaling_mode == "ABRUPT_SLASH"


def test_chapter7_horizontal_scaling_4_pillars_and_dumb_duplication() -> None:
    auditor = Chapter7BudgetScalingAuditor()
    inp = Chapter7BudgetScalingInput(
        ad_account_id="act_ch7_02",
        horizontal_scaling=HorizontalScalingInput(
            main_campaign_at_vertical_ceiling=True,
            single_hero_sku_revenue_share_pct=Decimal("82.00"),
            campaigns=[
                HorizontalScalingCampaignInput(
                    campaign_id="h_bundle",
                    pillar="NEW_OFFER_BUNDLE",
                    distinct_offer_or_landing_page=True,
                    days_running=7,
                    account_spend_before=Decimal("500.00"),
                    account_spend_after=Decimal("750.00"),
                    account_revenue_before=Decimal("1500.00"),
                    account_revenue_after=Decimal("2400.00"),
                    auction_overlap_pct=Decimal("8.00"),
                ),
                HorizontalScalingCampaignInput(
                    campaign_id="h_dumb_dup",
                    pillar="EXACT_DUPLICATE",
                    days_running=7,
                    account_spend_before=Decimal("500.00"),
                    account_spend_after=Decimal("700.00"),
                    account_revenue_before=Decimal("1500.00"),
                    account_revenue_after=Decimal("1450.00"),
                    legacy_campaign_revenue_drop_pct=Decimal("24.00"),
                    auction_overlap_pct=Decimal("29.50"),
                ),
            ],
        ),
    )

    rep = auditor.run_audit(inp)
    assert rep.overall_passed is False
    assert rep.scaling_blocked is True
    assert rep.horizontal_scaling_report is not None
    hrep = rep.horizontal_scaling_report
    assert hrep.dumb_duplication_ids == ["h_dumb_dup"]
    assert hrep.findings[0].is_true_horizontal is True
    assert hrep.findings[0].incremental_revenue_delta == Decimal("900.00")
    assert hrep.findings[1].is_true_horizontal is False
    assert hrep.findings[1].cannibalizing is True
    assert "NON_INCREMENTAL_HORIZONTAL_EXPANSION" in hrep.findings[1].codes


def test_chapter7_marginal_saturation_handbook_math() -> None:
    auditor = Chapter7BudgetScalingAuditor()
    inp = Chapter7BudgetScalingInput(
        ad_account_id="act_ch7_03",
        marginal_saturation=MarginalSaturationInput(
            periods=[
                # Exact handbook example: $1,000->$1,500 spend, $4,000->$4,600 rev => Marginal ROAS = 1.20
                MarginalSaturationPeriodInput(
                    campaign_or_account_id="camp_sat",
                    baseline_spend=Decimal("1000.00"),
                    scaled_spend=Decimal("1500.00"),
                    baseline_revenue=Decimal("4000.00"),
                    scaled_revenue=Decimal("4600.00"),
                    baseline_conversions=80,
                    scaled_conversions=90,
                    break_even_roas=Decimal("2.00"),
                    break_even_cpa=Decimal("30.00"),
                    days_since_scale=7,
                ),
                # Healthy marginal scale: +$200 spend, +$700 rev => Marginal ROAS = 3.50 >= 2.00
                MarginalSaturationPeriodInput(
                    campaign_or_account_id="camp_profitable",
                    baseline_spend=Decimal("1000.00"),
                    scaled_spend=Decimal("1200.00"),
                    baseline_revenue=Decimal("4000.00"),
                    scaled_revenue=Decimal("4700.00"),
                    baseline_conversions=80,
                    scaled_conversions=94,
                    break_even_roas=Decimal("2.00"),
                    break_even_cpa=Decimal("30.00"),
                    days_since_scale=7,
                ),
            ]
        ),
    )

    rep = auditor.run_audit(inp)
    assert rep.overall_passed is False
    assert rep.scaling_blocked is True
    assert rep.marginal_saturation_report is not None
    mrep = rep.marginal_saturation_report
    assert mrep.saturated_ids == ["camp_sat"]

    sat_f = mrep.findings[0]
    assert sat_f.baseline_roas == Decimal("4.00")
    assert sat_f.blended_roas_after == Decimal("3.07")
    assert sat_f.incremental_spend == Decimal("500.00")
    assert sat_f.incremental_revenue == Decimal("600.00")
    assert sat_f.marginal_roas == Decimal("1.20")
    assert sat_f.marginal_cpa == Decimal("50.00")
    assert sat_f.saturation_hit is True
    assert sat_f.scaling_forbidden is True

    ok_f = mrep.findings[1]
    assert ok_f.marginal_roas == Decimal("3.50")
    assert ok_f.marginal_cpa == Decimal("14.29")
    assert ok_f.saturation_hit is False
    assert ok_f.scaling_forbidden is False


def test_chapter7_cbo_abo_strategy_and_5_gate_danger_zone() -> None:
    auditor = Chapter7BudgetScalingAuditor()
    inp = Chapter7BudgetScalingInput(
        ad_account_id="act_ch7_04",
        cbo_abo_strategy=CboAboStrategyInput(
            campaigns=[
                CboAboCampaignInput(
                    campaign_id="c_sandbox_bad",
                    role="SANDBOX_TEST",
                    budget_optimization="CBO",
                    permanent_adset_spend_limits_count=2,
                    starved_new_adset_present=True,
                    temp_min_spend_pct=Decimal("15.00"),
                    temp_min_spend_days=5,
                ),
                CboAboCampaignInput(
                    campaign_id="c_scale_bad",
                    role="MAIN_SCALE",
                    budget_optimization="ABO",
                ),
                CboAboCampaignInput(
                    campaign_id="c_cbo_breakdown",
                    role="MAIN_SCALE",
                    budget_optimization="CBO",
                    campaign_roas=Decimal("3.20"),
                    target_roas=Decimal("2.50"),
                    evaluated_by_single_low_spend_adset=True,
                ),
            ]
        ),
        danger_zone=PreScalingDangerZoneInput(
            planned_scale_increase_pct=Decimal("60.00"),
            card_balance_healthy=True,
            backup_credit_card_added=False,
            payment_decline_hold=True,
            asl_limit=Decimal("5000.00"),
            asl_spent=Decimal("4200.00"),
            planned_30d_spend=Decimal("3000.00"),
            inventory_days_available=Decimal("18"),
            mobile_pagespeed_load_seconds=Decimal("3.85"),
            ready_tested_creatives_count=1,
            purchase_emq_score=Decimal("6.80"),
            tracking_errors_count=2,
            browser_and_server_green=False,
            stop_loss_rule_configured=False,
            post_scale_hours=56,
            current_cpa=Decimal("35.00"),
            break_even_cpa=Decimal("25.00"),
            campaign_turned_off_instead_of_pullback=True,
        ),
    )

    rep = auditor.run_audit(inp)
    assert rep.overall_passed is False
    assert rep.scaling_blocked is True
    assert rep.cbo_abo_report is not None
    assert "SANDBOX_OR_GEO_REQUIRES_ABO" in rep.cbo_abo_report.findings[0].codes
    assert "PERMANENT_CBO_SPEND_LIMITS_THROTTLE" in rep.cbo_abo_report.findings[0].codes
    assert "TEMP_MIN_SPEND_EXCEEDED_3_DAYS" in rep.cbo_abo_report.findings[0].codes
    assert "MAIN_SCALE_REQUIRES_CBO" in rep.cbo_abo_report.findings[1].codes
    assert any("The Breakdown Effect" in w for w in rep.warnings)

    dz = rep.danger_zone_report
    assert dz is not None
    assert dz.asl_remaining == Decimal("800.00")
    assert dz.pullback_required is True
    assert dz.scaling_blocked is True
    assert all(g.passed is False for g in dz.gates)


def test_chapter7_mcp_router_five_gate_blocking_and_schema_resource() -> None:
    router = MetaHospitalMcpRouter(meta_access_token="dummy_token")

    # 1. Verify on-demand schema resource for chapter 7 & index
    idx = router.read_resource("metas://schemas/chapter/index")
    assert "7" in idx["chapters"]
    schema_res = router.read_resource("metas://schemas/chapter/7")
    assert schema_res["chapter"] == 7
    assert schema_res["model"] == "Chapter7BudgetScalingInput"

    # 2. Verify saturated Chapter 7 blocks Tier 3 in Five-Gate preview & Phase 2 treat
    diag_blocked = router.handle_tool_call(
        "meta_hospital_diagnose",
        {
            "ad_account_id": "act_ch7_mcp_1",
            "total_spend": "1000.00",
            "total_revenue": "4000.00",
            "total_orders": 100,
            "cogs_per_order": "10.00",
            "emq_score": "9.1",
            "dedup_rate_pct": "98.0",
            "cfs_score": "4.2",
            "ncac_campaigns": [
                {
                    "campaign_id": "camp_win_1",
                    "total_spend": "1000.00",
                    "new_customer_orders": 80,
                    "returning_customer_orders": 20,
                    "new_customer_revenue": "3200.00",
                    "returning_customer_revenue": "800.00",
                    "control_conversions": 50,
                    "control_trials": 1000,
                    "variant_conversions": 90,
                    "variant_trials": 1000,
                }
            ],
            "budget_scaling_telemetry": {
                "marginal_saturation": {
                    "periods": [
                        {
                            "campaign_or_account_id": "camp_win_1",
                            "baseline_spend": "1000.00",
                            "scaled_spend": "1500.00",
                            "baseline_revenue": "4000.00",
                            "scaled_revenue": "4600.00",
                            "break_even_roas": "2.00",
                        }
                    ]
                }
            },
        },
    )
    assert diag_blocked["ok"] is True
    data = diag_blocked["data"]
    assert data["chapter7_budget_scaling_audit"]["scaling_blocked"] is True
    assert any(
        "GATE_5_CHAPTER_BLOCKER: CH7_SCALING:" in g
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
            "ad_account_id": "act_ch7_mcp_1",
            "approved_action_ids": [scale_action_id],
            "hitl_approved": True,
        },
    )
    assert treat_resp["ok"] is True
    assert treat_resp["data"]["aborted_count"] == 1
    assert treat_resp["data"]["executed_count"] == 0

    # 3. Clean Chapter 7 pass
    diag_clean = router.handle_tool_call(
        "meta_hospital_diagnose",
        {
            "ad_account_id": "act_ch7_mcp_clean",
            "total_spend": "1000.00",
            "total_revenue": "4000.00",
            "total_orders": 100,
            "cogs_per_order": "10.00",
            "emq_score": "9.1",
            "dedup_rate_pct": "98.0",
            "cfs_score": "4.2",
            "budget_scaling_telemetry": {
                "vertical_scaling": {
                    "campaigns": [
                        {
                            "campaign_id": "c_clean",
                            "previous_daily_budget": "100.00",
                            "new_daily_budget": "120.00",
                            "hours_since_last_budget_change": 72,
                            "stable_days_prior": 4,
                            "purchases_last_3d": 15,
                            "change_hour_local": 0,
                            "change_minute_local": 1,
                            "max_daily_budget_cap": "500.00",
                        }
                    ]
                },
                "danger_zone": {
                    "planned_scale_increase_pct": "20.00",
                    "inventory_days_available": "45",
                    "mobile_pagespeed_load_seconds": "1.90",
                    "ready_tested_creatives_count": 5,
                    "purchase_emq_score": "9.00",
                    "stop_loss_rule_configured": True,
                },
            },
        },
    )
    assert diag_clean["ok"] is True
    ch7 = diag_clean["data"]["chapter7_budget_scaling_audit"]
    assert ch7["overall_passed"] is True
    assert ch7["scaling_blocked"] is False


def test_chapter7_edge_cases_inf_nan_empty_and_zero_float_ast() -> None:
    with pytest.raises(ValidationError):
        VerticalScalingCampaignInput(
            campaign_id="bad_inf",
            previous_daily_budget=Decimal("100"),
            new_daily_budget=Decimal("Infinity"),
        )
    with pytest.raises(ValidationError):
        MarginalSaturationPeriodInput(
            campaign_or_account_id="bad_nan",
            baseline_spend=Decimal("100"),
            scaled_spend=Decimal("200"),
            baseline_revenue=Decimal("300"),
            scaled_revenue=Decimal("400"),
            break_even_roas=Decimal("NaN"),
        )

    empty_rep = Chapter7BudgetScalingAuditor().run_audit(
        Chapter7BudgetScalingInput(ad_account_id="act_empty")
    )
    assert empty_rep.overall_passed is True
    assert empty_rep.scaling_blocked is False
    assert empty_rep.warnings

    # Verify zero binary float literals or float annotations inside chapter7_budget_scaling_auditor.py
    ch7_path = (
        Path(__file__).resolve().parents[2]
        / "src"
        / "cortexa"
        / "session"
        / "chapter7_budget_scaling_auditor.py"
    )
    source = ch7_path.read_text(encoding="utf-8")
    assert "Decimal" in source
    tree = ast.parse(source, filename=str(ch7_path))
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, float):
            raise AssertionError(f"Forbidden binary float constant {node.value!r} at line {node.lineno}")
        if isinstance(node, ast.Name) and node.id == "float":
            raise AssertionError(f"Forbidden float reference at line {node.lineno}")


def test_chapter7_review_bug_fixes_asl_zero_cpa_zero_cooldown_and_etl() -> None:
    from cortexa.gateways.meta_insights_etl import _extract_purchase_metrics

    auditor = Chapter7BudgetScalingAuditor()

    # 1. asl_limit=Decimal("0.00") means no ASL set on Meta — must NOT block scaling
    dz_no_asl = auditor.audit_danger_zone(
        PreScalingDangerZoneInput(
            asl_limit=Decimal("0.00"),
            asl_spent=Decimal("0.00"),
            planned_30d_spend=Decimal("5000.00"),
        )
    )
    assert dz_no_asl.passed is True
    assert dz_no_asl.scaling_blocked is False
    assert dz_no_asl.asl_remaining is None

    # 2. cpa_after_scale == 0 must NOT report -100.00% improvement; >=72h triggers pullback
    v_zero_cpa = auditor.audit_vertical_scaling(
        VerticalScalingAuditInput(
            campaigns=[
                VerticalScalingCampaignInput(
                    campaign_id="c_zero_cpa",
                    previous_daily_budget=Decimal("100.00"),
                    new_daily_budget=Decimal("120.00"),
                    cpa_before_scale=Decimal("15.00"),
                    cpa_after_scale=Decimal("0.00"),
                    hours_post_scale=72,
                )
            ]
        )
    )
    assert v_zero_cpa.passed is False
    assert v_zero_cpa.findings[0].cpa_change_pct is None
    assert v_zero_cpa.findings[0].pullback_required is True
    assert "ZERO_CONVERSION_POST_SCALE_PULLBACK" in v_zero_cpa.findings[0].codes

    # 3. Cooldown-only violation in meta_hospital_diagnose must propagate to GATE_5_CHAPTER_BLOCKER
    router = MetaHospitalMcpRouter(meta_access_token="dummy_token", sleeper=lambda _: None)
    diag_cooldown = router.handle_tool_call(
        "meta_hospital_diagnose",
        {
            "ad_account_id": "act_ch7_cooldown",
            "total_spend": "1000.00",
            "total_revenue": "4000.00",
            "total_orders": 100,
            "cogs_per_order": "10.00",
            "emq_score": "9.1",
            "dedup_rate_pct": "98.0",
            "cfs_score": "4.2",
            "budget_scaling_telemetry": {
                "vertical_scaling": {
                    "campaigns": [
                        {
                            "campaign_id": "c_cool",
                            "previous_daily_budget": "100.00",
                            "new_daily_budget": "120.00",
                            "hours_since_last_budget_change": 12,
                            "stable_days_prior": 4,
                            "purchases_last_3d": 15,
                            "change_hour_local": 0,
                            "change_minute_local": 1,
                        }
                    ]
                }
            },
        },
    )
    assert diag_cooldown["ok"] is True
    assert any(
        "GATE_5_CHAPTER_BLOCKER: CH7_SCALING:" in g
        for g in diag_cooldown["data"]["five_gate_preview"]["failed_gates"]
    )

    # 4. ETL fallback for offsite_conversion.fb_pixel_purchase when omni_purchase/purchase absent
    orders, rev = _extract_purchase_metrics(
        actions=[{"action_type": "offsite_conversion.fb_pixel_purchase", "value": "7"}],
        action_values=[{"action_type": "offsite_conversion.fb_pixel_purchase", "value": "350.50"}],
    )
    assert orders == 7
    assert rev == Decimal("350.50")


def test_chapter7_live_lab_edge_case_regressions() -> None:
    """Permanent regressions for Chapter 7 Gate C & hard-probe edge cases."""
    auditor = Chapter7BudgetScalingAuditor()

    # 1. 7.1 DRAFT status excluded as inactive
    v_rep = auditor.audit_vertical_scaling(
        VerticalScalingAuditInput(
            campaigns=[
                VerticalScalingCampaignInput(
                    campaign_id="c_draft",
                    effective_status="DRAFT",
                    previous_daily_budget=Decimal("100.00"),
                    new_daily_budget=Decimal("400.00"),
                )
            ]
        )
    )
    assert v_rep.passed is True
    assert v_rep.findings[0].scaling_mode == "EXCLUDED_INACTIVE"

    # 2. 7.2 Strict pillar-to-flag match & cannibalizing campaign excluded from valid count
    h_geo = auditor.audit_horizontal_scaling(
        HorizontalScalingInput(
            main_campaign_at_vertical_ceiling=True,
            campaigns=[
                HorizontalScalingCampaignInput(
                    campaign_id="h_geo",
                    pillar="NEW_GEO",
                    distinct_geo=False,
                    distinct_offer_or_landing_page=True,
                    days_running=7,
                    account_spend_before=Decimal("500.00"),
                    account_spend_after=Decimal("700.00"),
                    account_revenue_before=Decimal("1500.00"),
                    account_revenue_after=Decimal("2200.00"),
                    auction_overlap_pct=Decimal("5.00"),
                )
            ],
        )
    )
    assert h_geo.passed is False
    assert "DUMB_DUPLICATION" in h_geo.findings[0].codes

    h_cannib = auditor.audit_horizontal_scaling(
        HorizontalScalingInput(
            main_campaign_at_vertical_ceiling=True,
            single_hero_sku_revenue_share_pct=Decimal("80.00"),
            campaigns=[
                HorizontalScalingCampaignInput(
                    campaign_id="h_cannib",
                    pillar="NEW_OFFER_BUNDLE",
                    distinct_offer_or_landing_page=True,
                    days_running=7,
                    account_spend_before=Decimal("500.00"),
                    account_spend_after=Decimal("700.00"),
                    account_revenue_before=Decimal("1500.00"),
                    account_revenue_after=Decimal("2200.00"),
                    legacy_campaign_revenue_drop_pct=Decimal("25.00"),
                    auction_overlap_pct=Decimal("25.00"),
                )
            ],
        )
    )
    assert h_cannib.passed is False
    assert any("0 True Horizontal expansion pillars" in iss for iss in h_cannib.issues)

    # 3. 7.3 Zero incremental conversions flagged even when break_even_cpa is None
    m_inf = auditor.audit_marginal_saturation(
        MarginalSaturationInput(
            periods=[
                MarginalSaturationPeriodInput(
                    campaign_or_account_id="c_inf",
                    baseline_spend=Decimal("500.00"),
                    scaled_spend=Decimal("700.00"),
                    baseline_revenue=Decimal("1500.00"),
                    scaled_revenue=Decimal("1500.00"),
                    baseline_conversions=30,
                    scaled_conversions=30,
                    break_even_roas=Decimal("2.00"),
                    break_even_cpa=None,
                    days_since_scale=7,
                )
            ]
        )
    )
    assert m_inf.passed is False
    assert any("infinite Marginal CPA" in iss for iss in m_inf.issues)

    # 4. 7.4 temp_min_spend_pct > 25% warned without starved flag; zero-ROAS breakdown avoids false 'meets target'
    cbo_rep = auditor.audit_cbo_abo_strategy(
        CboAboStrategyInput(
            campaigns=[
                CboAboCampaignInput(
                    campaign_id="c_t40",
                    role="MAIN_SCALE",
                    budget_optimization="CBO",
                    starved_new_adset_present=False,
                    temp_min_spend_pct=Decimal("40.00"),
                    temp_min_spend_days=2,
                ),
                CboAboCampaignInput(
                    campaign_id="c_bd0",
                    role="ASC",
                    budget_optimization="CBO",
                    campaign_roas=Decimal("0.00"),
                    target_roas=None,
                    target_cpa=None,
                    evaluated_by_single_low_spend_adset=True,
                ),
            ]
        )
    )
    assert any("40.00% > 15%-25%" in w for w in cbo_rep.warnings)
    assert not any("campaign-level ROAS/CPA meets target" in w for w in cbo_rep.warnings)

    # 5. 7.5 Total stockout (0d), 0 backup creatives, and 48h 0-conversion pullback all block & trigger
    dz_stockout = auditor.audit_danger_zone(
        PreScalingDangerZoneInput(
            planned_scale_increase_pct=Decimal("20.00"),
            asl_limit=Decimal("10000.00"),
            asl_spent=Decimal("1000.00"),
            planned_30d_spend=Decimal("3000.00"),
            inventory_days_available=Decimal("0"),
            mobile_pagespeed_load_seconds=Decimal("1.90"),
            ready_tested_creatives_count=0,
            purchase_emq_score=Decimal("8.50"),
            stop_loss_rule_configured=True,
            post_scale_hours=48,
            current_cpa=Decimal("0.00"),
            break_even_cpa=Decimal("30.00"),
        )
    )
    assert dz_stockout.passed is False
    assert dz_stockout.scaling_blocked is True
    assert dz_stockout.pullback_required is True
