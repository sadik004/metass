from __future__ import annotations

from decimal import Decimal
import pytest
from pydantic import ValidationError

from cortexa.gateways.meta_hospital_tools import MetaHospitalMcpRouter
from cortexa.session.chapter4_bidding_pacing_auditor import (
    BidStrategyInput,
    BudgetScheduleAuditInput,
    Chapter4BiddingPacingInput,
    PacingMidnightInput,
    ValueRuleItem,
    ValueRulesInput,
)
from cortexa.session.meta_ads_browser_bridge import MetaAdsBrowserBridge


def test_chapter4_crisis_audit_catches_bid_freeze_value_rules_midnight_spike_and_schedule() -> None:
    inp = Chapter4BiddingPacingInput(
        ad_account_id="act_315927032853094",
        bid_strategy=BidStrategyInput(
            adset_id="adset_frozen",
            bid_strategy="ROAS_GOAL",
            daily_budget=Decimal("500.00"),
            actual_daily_spend=Decimal("35.00"),
            conversions_7d=8,
            days_since_last_bid_edit=1,
            roas_goal=Decimal("4.50"),
            recent_avg_roas=Decimal("2.10"),
            break_even_roas=Decimal("2.20"),
            is_bid_limited_flag=True,
        ),
        value_rules=ValueRulesInput(
            campaign_id="camp_vr",
            rules=[ValueRuleItem(rule_name="HighLTV", dimensions=["age", "gender"], adjustment_pct=Decimal("85.00"))],
            weekly_purchases=15,
            segment_roas_variance_pct=Decimal("40.00"),
            is_special_ad_category=True,
            base_cost_cap_or_cpa=Decimal("30.00"),
            break_even_cpa=Decimal("32.00"),
        ),
        pacing_midnight=PacingMidnightInput(
            adset_id="adset_frozen",
            budget_type="DAILY",
            delivery_type="ACCELERATED",
            daily_budget=Decimal("200.00"),
            today_spend=Decimal("180.00"),
            first_4h_midnight_spend=Decimal("110.00"),
            week_sun_sat_spend=Decimal("1390.00"),
            adset_budget_sharing_enabled=True,
            mid_week_budget_edited=True,
            account_spending_limit=Decimal("5000.00"),
            account_spend_towards_asl=Decimal("4900.00"),
        ),
        budget_schedule=BudgetScheduleAuditInput(
            target_object_id="camp_vr",
            budget_type="DAILY",
            base_daily_budget=Decimal("200.00"),
            peak_budget_multiplier=Decimal("12.00"),
            duration_hours=2,
            total_scheduled_periods=60,
            has_roas_or_cost_floor=False,
        ),
    )

    rep = MetaAdsBrowserBridge.audit_chapter4_bidding_pacing(inp)
    assert rep.overall_passed is False
    assert rep.bid_strategy.passed is False
    assert rep.value_rules is not None and rep.value_rules.passed is False
    assert rep.pacing_midnight.passed is False
    assert rep.budget_schedule is not None and rep.budget_schedule.passed is False
    assert len(rep.priority_fix_plan) >= 3


def test_chapter4_clean_pass_inf_nan_guard_and_mcp_diagnose_wiring() -> None:
    with pytest.raises(ValidationError):
        BidStrategyInput(
            adset_id="bad_inf",
            daily_budget=Decimal("Infinity"),
            actual_daily_spend=Decimal("10.00"),
            conversions_7d=10,
        )

    clean = Chapter4BiddingPacingInput(
        ad_account_id="act_315927032853094",
        bid_strategy=BidStrategyInput(
            adset_id="adset_ok",
            bid_strategy="COST_PER_RESULT_GOAL",
            daily_budget=Decimal("300.00"),
            actual_daily_spend=Decimal("285.00"),
            conversions_7d=65,
            days_since_last_bid_edit=7,
            recent_avg_cpa=Decimal("24.00"),
            break_even_cpa=Decimal("30.00"),
            cost_goal_or_bid_cap=Decimal("26.00"),
            is_bid_limited_flag=False,
        ),
        pacing_midnight=PacingMidnightInput(
            adset_id="adset_ok",
            budget_type="DAILY",
            delivery_type="STANDARD",
            daily_budget=Decimal("300.00"),
            today_spend=Decimal("270.00"),
            first_4h_midnight_spend=Decimal("45.00"),
            week_sun_sat_spend=Decimal("1890.00"),
        ),
    )

    rep = MetaAdsBrowserBridge.audit_chapter4_bidding_pacing(clean)
    assert rep.overall_passed is True

    payload = clean.model_dump(mode="json")
    payload.pop("ad_account_id")
    router = MetaHospitalMcpRouter(meta_access_token="dummy_token")
    out = router.handle_tool_call(
        "meta_hospital_diagnose",
        {
            "ad_account_id": "act_315927032853094",
            "total_spend": "5000.00",
            "total_revenue": "20000.00",
            "total_orders": 200,
            "cogs_per_order": "35.00",
            "emq_score": "8.6",
            "dedup_rate_pct": "97.5",
            "cfs_score": "4.6",
            "bidding_telemetry": payload,
        },
    )
    assert out["ok"] is True
    assert out["data"]["chapter4_bidding_pacing_audit"]["ad_account_id"] == "act_315927032853094"
    assert out["data"]["chapter4_bidding_pacing_audit"]["overall_passed"] is True


def test_chapter4_edge_case_fixes_flex_lifetime_and_missing_bid_cap() -> None:
    from cortexa.session.chapter4_bidding_pacing_auditor import Chapter4BiddingPacingAuditor

    aud = Chapter4BiddingPacingAuditor()

    # Bug #1: daily_ratio > allowed_flex -> pacing_health == "daily_flex_exceeded"
    p_flex = aud.audit_pacing_and_midnight_spike(
        PacingMidnightInput(
            adset_id="flex_breach",
            budget_type="DAILY",
            daily_budget=Decimal("100.00"),
            today_spend=Decimal("190.00"),
            first_4h_midnight_spend=Decimal("20.00"),
            week_sun_sat_spend=Decimal("650.00"),
        )
    )
    assert p_flex.passed is False
    assert p_flex.pacing_health == "daily_flex_exceeded"

    # Bug #2: LIFETIME budget does NOT trigger DAILY_FLEX_LIMIT_EXCEEDED or WEEKLY_7X_CAP_BREACHED
    p_life = aud.audit_pacing_and_midnight_spike(
        PacingMidnightInput(
            adset_id="lifetime_ok",
            budget_type="LIFETIME",
            daily_budget=Decimal("100.00"),
            today_spend=Decimal("250.00"),
            first_4h_midnight_spend=Decimal("20.00"),
            week_sun_sat_spend=Decimal("900.00"),
        )
    )
    assert p_life.passed is True
    assert p_life.findings == []

    # Bug #3: BID_CAP with None cap -> critical MISSING_BID_CAP_AMOUNT
    b_res = aud.audit_bid_strategy(
        BidStrategyInput(
            adset_id="bid_cap_none",
            bid_strategy="BID_CAP",
            daily_budget=Decimal("200.00"),
            actual_daily_spend=Decimal("180.00"),
            conversions_7d=55,
            cost_goal_or_bid_cap=None,
        )
    )
    assert b_res.passed is False
    assert any(f.code == "MISSING_BID_CAP_AMOUNT" and f.severity == "critical" for f in b_res.findings)
