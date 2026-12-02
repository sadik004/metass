"""Integration tests for Chapter 14: Annual Growth Blueprint, Career Roadmap & Mastery."""
from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from cortexa.contracts.arch_gate import ArchitectureAndAntiGamingGate
from cortexa.gateways.meta_hospital_tools import MetaHospitalMcpRouter
from cortexa.gateways.meta_insights_etl import (
    CHAPTER_INPUT_MODELS,
    get_chapter_schema_resource,
)
from cortexa.session.chapter14_annual_growth_blueprint_auditor import (
    ArchitectMindsetInput,
    Chapter14AnnualGrowthBlueprintAuditor,
    Chapter14AnnualGrowthBlueprintInput,
    ClientScalingInput,
    DiagnosticTreeInput,
    SeasonalBlueprintInput,
    ThirtyDayActionPlanInput,
)


def test_ch14_empty_telemetry_skips_with_warning() -> None:
    auditor = Chapter14AnnualGrowthBlueprintAuditor()
    report = auditor.run_audit(Chapter14AnnualGrowthBlueprintInput(ad_account_id="act_1400"))
    assert report.overall_passed is True
    assert report.scaling_blocked is False
    assert len(report.warnings) == 1
    assert "skipped" in report.warnings[0].lower()


def test_ch14_1_seasonal_blueprint_pass_and_fail() -> None:
    auditor = Chapter14AnnualGrowthBlueprintAuditor()

    ok = auditor.audit_seasonal_blueprint(
        SeasonalBlueprintInput(
            season_name="EID_PEAK",
            weeks_before_peak=4,
            cold_budget_increase_pct=Decimal("25.00"),
            sale_ended=True,
            abrupt_full_campaign_shutdown=False,
            gradual_budget_stepdown=True,
            evergreen_creatives_re_enabled=True,
        )
    )
    assert ok.passed is True
    assert ok.readiness_score_pct == Decimal("100.00")
    assert ok.findings == ()

    bad = auditor.audit_seasonal_blueprint(
        SeasonalBlueprintInput(
            season_name="BLACK_FRIDAY",
            weeks_before_peak=0,
            emq_score=Decimal("6.5"),
            card_limit_raised=False,
            cfs_score=Decimal("2.5"),
            grand_slam_offer_finalized=False,
            cold_budget_increase_pct=Decimal("60.00"),
            main_sale_ads_pre_approved_paused=False,
            launched_new_campaign_on_sale_day=True,
            bid_or_cost_cap_enabled=False,
            daily_pacing_inventory_checks=1,
            sale_ended=True,
            abrupt_full_campaign_shutdown=True,
        )
    )
    assert bad.passed is False
    assert bad.readiness_score_pct == Decimal("0.00")
    codes = "\n".join(bad.findings)
    assert "SEASONAL_INSUFFICIENT_LEAD_TIME" in codes
    assert "SEASONAL_W1_SIGNAL_AUDIT_FAILED" in codes
    assert "SEASONAL_W1_BILLING_UNPREPARED" in codes
    assert "SEASONAL_W1_CFS_RISK" in codes
    assert "SEASONAL_W2_OFFER_CREATIVE_UNREADY" in codes
    assert "SEASONAL_W3_PRIMING_BUDGET_SPIKE" in codes
    assert "SEASONAL_W3_ADS_NOT_PRE_APPROVED" in codes
    assert "SEASONAL_W4_NEW_CAMPAIGN_ON_SALE_DAY" in codes
    assert "SEASONAL_W4_GUARDRAILS_INCOMPLETE" in codes
    assert "SEASONAL_POST_SALE_ABRUPT_SHUTDOWN" in codes


def test_ch14_2_five_tier_diagnostic_root_cause_tree() -> None:
    auditor = Chapter14AnnualGrowthBlueprintAuditor()

    healthy = auditor.audit_diagnostic_tree(DiagnosticTreeInput())
    assert healthy.passed is True
    assert healthy.primary_root_cause_tier == "HEALTHY"
    assert healthy.triggered_tiers == ()

    # Tier 1: Tracking / Data (100 backend orders, 60 Ads Manager purchases -> 40% gap)
    t1 = auditor.audit_diagnostic_tree(
        DiagnosticTreeInput(backend_orders=100, ads_manager_purchases=60)
    )
    assert t1.passed is False
    assert t1.primary_root_cause_tier == "TIER_1_TRACKING_DATA"
    assert t1.tracking_discrepancy_pct == Decimal("40.00")
    assert "Chapter 1" in t1.recommended_chapter_refs

    # Tier 2: Auction / CPM (+65% CPM spike)
    t2 = auditor.audit_diagnostic_tree(
        DiagnosticTreeInput(cpm_spike_pct=Decimal("65.00"))
    )
    assert t2.passed is False
    assert t2.primary_root_cause_tier == "TIER_2_AUCTION_CPM"

    # Tier 3: Creative / Attention (normal CPM, Hook Rate 18% < 25%)
    t3 = auditor.audit_diagnostic_tree(
        DiagnosticTreeInput(cpm_spike_pct=Decimal("5.00"), hook_rate_pct=Decimal("18.00"))
    )
    assert t3.passed is False
    assert t3.primary_root_cause_tier == "TIER_3_CREATIVE_ATTENTION"

    # Tier 4: Post-Click / Website (Outbound CTR 1.8% good, Connect Rate 55% < 70%)
    t4 = auditor.audit_diagnostic_tree(
        DiagnosticTreeInput(outbound_ctr_pct=Decimal("1.80"), connect_rate_pct=Decimal("55.00"))
    )
    assert t4.passed is False
    assert t4.primary_root_cause_tier == "TIER_4_POST_CLICK_WEBSITE"

    # Tier 5: Offer / Trust / Checkout (LPV good 82%, ATC 4% < 6%, Checkout->Purchase 22% < 30%)
    t5 = auditor.audit_diagnostic_tree(
        DiagnosticTreeInput(
            connect_rate_pct=Decimal("82.00"),
            add_to_cart_rate_pct=Decimal("4.00"),
            checkout_to_purchase_pct=Decimal("22.00"),
        )
    )
    assert t5.passed is False
    assert t5.primary_root_cause_tier == "TIER_5_OFFER_TRUST_CHECKOUT"

    # Gemini review edge cases:
    # 1. Double-counting (100 backend orders vs 180 Ads Manager purchases -> 80.00% gap)
    t1_double = auditor.audit_diagnostic_tree(
        DiagnosticTreeInput(backend_orders=100, ads_manager_purchases=180)
    )
    assert t1_double.passed is False
    assert t1_double.primary_root_cause_tier == "TIER_1_TRACKING_DATA"
    assert t1_double.tracking_discrepancy_pct == Decimal("80.00")

    # 2. Phantom Pixel fires (0 backend orders, 5 Ads Manager purchases -> 100.00% gap)
    t1_phantom = auditor.audit_diagnostic_tree(
        DiagnosticTreeInput(backend_orders=0, ads_manager_purchases=5)
    )
    assert t1_phantom.passed is False
    assert t1_phantom.primary_root_cause_tier == "TIER_1_TRACKING_DATA"
    assert t1_phantom.tracking_discrepancy_pct == Decimal("100.00")

    # 3. Tier 3->4 boundary (1.20% Outbound CTR + 40% Connect Rate -> Tier 4, no dead zone)
    t4_boundary = auditor.audit_diagnostic_tree(
        DiagnosticTreeInput(outbound_ctr_pct=Decimal("1.20"), connect_rate_pct=Decimal("40.00"))
    )
    assert t4_boundary.passed is False
    assert t4_boundary.primary_root_cause_tier == "TIER_4_POST_CLICK_WEBSITE"


def test_ch14_3_client_scaling_pricing_and_governance() -> None:
    auditor = Chapter14AnnualGrowthBlueprintAuditor()

    # Model A: max($2000, $50,000 * 10% = $5,000)
    ok_a = auditor.audit_client_scaling(
        ClientScalingInput(
            monthly_ad_spend_usd=Decimal("50000.00"),
            pricing_model="FLAT_RETAINER_OR_PCT_SPEND",
            flat_retainer_usd=Decimal("2000.00"),
            spend_share_pct=Decimal("10.00"),
        )
    )
    assert ok_a.passed is True
    assert ok_a.recommended_monthly_fee_usd == Decimal("5000.00")

    # Model B: Hybrid Performance
    ok_b = auditor.audit_client_scaling(
        ClientScalingInput(
            monthly_ad_spend_usd=Decimal("80000.00"),
            pricing_model="HYBRID_PERFORMANCE",
            flat_retainer_usd=Decimal("2500.00"),
            performance_bonus_usd=Decimal("1500.00"),
        )
    )
    assert ok_b.passed is True
    assert ok_b.recommended_monthly_fee_usd == Decimal("4000.00")

    bad = auditor.audit_client_scaling(
        ClientScalingInput(
            monthly_ad_spend_usd=Decimal("10000.00"),
            flat_retainer_usd=Decimal("800.00"),
            spend_share_pct=Decimal("5.00"),
            expectation_7_14_day_set=False,
            magical_roas_promised=True,
            client_owns_bm_pixel_domain=False,
            weekly_proactive_report_enabled=False,
        )
    )
    assert bad.passed is False
    joined = "\n".join(bad.findings)
    assert "CLIENT_PRICING_RETAINER_BELOW_MIN" in joined
    assert "CLIENT_PRICING_SPEND_PCT_OUT_OF_BAND" in joined
    assert "CLIENT_ONBOARDING_EXPECTATION_MISSING" in joined
    assert "CLIENT_MAGICAL_ROAS_GUARANTEE_RISK" in joined
    assert "CLIENT_ASSET_OWNERSHIP_VIOLATION" in joined
    assert "CLIENT_WEEKLY_REPORT_INCOMPLETE" in joined


def test_ch14_4_mindset_and_14_5_thirty_day_action_plan() -> None:
    auditor = Chapter14AnnualGrowthBlueprintAuditor()

    ok_mindset = auditor.audit_architect_mindset(ArchitectMindsetInput())
    assert ok_mindset.passed is True
    assert ok_mindset.discipline_score_pct == Decimal("100.00")

    bad_mindset = auditor.audit_architect_mindset(
        ArchitectMindsetInput(
            panic_killed_good_ad=True,
            blind_secret_trick_usage=True,
            tracks_margin_inventory_returns_cashflow=False,
            radical_simplicity_enforced=False,
            change_log_maintained=False,
        )
    )
    assert bad_mindset.passed is False
    assert bad_mindset.discipline_score_pct == Decimal("0.00")

    ok_plan = auditor.audit_thirty_day_plan(ThirtyDayActionPlanInput())
    assert ok_plan.passed is True
    assert ok_plan.completed_milestones == 12
    assert ok_plan.completion_pct == Decimal("100.00")

    partial_plan = auditor.audit_thirty_day_plan(
        ThirtyDayActionPlanInput(
            pixel_capi_dedup_emq_fixed=False,
            grand_slam_offer_launched=False,
            looker_studio_month1_mer_pnl_presented=False,
        )
    )
    assert partial_plan.passed is False
    assert partial_plan.completed_milestones == 9
    assert partial_plan.completion_pct == Decimal("75.00")
    assert partial_plan.incomplete_weeks == (
        "WEEK_1_DAYS_1_7",
        "WEEK_3_DAYS_15_21",
        "WEEK_4_DAYS_22_30",
    )


def test_ch14_schema_resource_and_mcp_router_wiring(tmp_path: Path) -> None:
    assert "14" in CHAPTER_INPUT_MODELS
    idx = get_chapter_schema_resource("metas://schemas/chapter/index")
    assert idx["chapters"]["14"] == "metas://schemas/chapter/14"
    ch14_schema = get_chapter_schema_resource("metas://schemas/chapter/14")
    assert ch14_schema["chapter"] == 14
    assert ch14_schema["model"] == "Chapter14AnnualGrowthBlueprintInput"

    router = MetaHospitalMcpRouter(
        meta_access_token="dummy", state_db_path=str(tmp_path / "ch14.sqlite3")
    )
    resp = router.handle_tool_call(
        "meta_hospital_diagnose",
        {
            "ad_account_id": "act_1499",
            "total_spend": "500.00",
            "total_revenue": "2500.00",
            "total_orders": 50,
            "cogs_per_order": "10.00",
            "emq_score": "9.0",
            "dedup_rate_pct": "98.0",
            "cfs_score": "4.0",
            "annual_growth_blueprint_telemetry": {
                "seasonal_blueprint": {
                    "season_name": "Q4_PEAK",
                    "weeks_before_peak": 1,
                    "launched_new_campaign_on_sale_day": True,
                },
                "diagnostic_tree": {
                    "backend_orders": 100,
                    "ads_manager_purchases": 50,
                },
            },
        },
    )
    assert resp["ok"] is True
    data = resp["data"]
    assert "chapter14_annual_growth_blueprint_audit" in data
    assert data["chapter14_annual_growth_blueprint_audit"]["scaling_blocked"] is True
    assert any(
        "CH14_ANNUAL_BLUEPRINT" in g for g in data["five_gate_preview"]["failed_gates"]
    )
    assert any(t["action_id"].startswith("CH14_T") for t in data["queued_treatments"])


def test_ch14_frozen_dto_immutability() -> None:
    dto = SeasonalBlueprintInput(season_name="EID")
    with pytest.raises(ValidationError):
        dto.season_name = "MUTATED"  # type: ignore[misc]


def test_chapter14_arch_gate_clean() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    src_root = repo_root / "src" / "cortexa"
    gate = ArchitectureAndAntiGamingGate(src_root)

    mod_path = src_root / "session" / "chapter14_annual_growth_blueprint_auditor.py"
    violations = gate.audit_source_text(
        mod_path.read_text(encoding="utf-8"),
        virtual_rel_path="session/chapter14_annual_growth_blueprint_auditor.py",
        check_mock=True,
    )
    assert violations == [], f"arch_gate violations in chapter14 auditor: {violations}"

    test_violations = gate.audit_source_text(
        Path(__file__).read_text(encoding="utf-8"),
        virtual_rel_path="tests/integration/test_chapter14_annual_growth_blueprint_auditor.py",
        check_mock=True,
    )
    assert test_violations == [], f"arch_gate violations in chapter14 test: {test_violations}"
