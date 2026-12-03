from __future__ import annotations

from decimal import Decimal

from cortexa.gateways.meta_hospital_tools import MetaHospitalMcpRouter
from cortexa.session.chapter3_auction_auditor import (
    Chapter3AuctionInput,
    CpmSpikeInput,
    EcpmRankingsInput,
    LearningPhaseInput,
    TotalValueInput,
)
from cortexa.session.meta_ads_browser_bridge import MetaAdsBrowserBridge


def test_chapter3_crisis_audit_catches_total_value_rankings_learning_and_cpm_spike() -> None:
    inp = Chapter3AuctionInput(
        ad_account_id="act_315927032853094",
        total_value=TotalValueInput(
            adset_id="adset_1",
            advertiser_bid=Decimal("25.00"),
            estimated_action_rate=Decimal("0.015"),
            user_value_score=Decimal("-0.50"),
            benchmark_total_value=Decimal("2.50"),
            bid_strategy="COST_CAP",
            is_bid_capped=True,
            cfs_score=Decimal("1.8"),
        ),
        ecpm_rankings=EcpmRankingsInput(
            ad_id="ad_1",
            spend=Decimal("1000.00"),
            impressions=20000,
            quality_ranking="BELOW_AVERAGE_20",
            engagement_rate_ranking="BELOW_AVERAGE_35",
            conversion_rate_ranking="BELOW_AVERAGE_10",
            target_max_ecpm=Decimal("30.00"),
        ),
        learning_phase=LearningPhaseInput(
            adset_id="adset_1",
            learning_status="LEARNING_LIMITED",
            conversions_7d=14,
            daily_budget=Decimal("50.00"),
            target_cpa=Decimal("30.00"),
            significant_edits_7d=4,
            active_adsets_in_campaign=6,
            optimization_event="PURCHASE",
        ),
        cpm_spike=CpmSpikeInput(
            adset_id="adset_1",
            baseline_cpm=Decimal("20.00"),
            current_cpm=Decimal("50.00"),
            baseline_frequency_7d=Decimal("1.6"),
            current_frequency_7d=Decimal("4.2"),
            baseline_ctr_pct=Decimal("2.10"),
            current_ctr_pct=Decimal("0.90"),
            baseline_cvr_pct=Decimal("3.00"),
            current_cvr_pct=Decimal("1.40"),
            auction_competition_change_pct=Decimal("35.00"),
            first_time_impression_ratio_pct=Decimal("22.00"),
        ),
    )

    rep = MetaAdsBrowserBridge.audit_chapter3_auction(inp)
    assert rep.overall_passed is False
    assert rep.total_value.passed is False
    assert rep.ecpm_rankings.passed is False
    assert rep.learning_phase.passed is False
    assert rep.cpm_spike.passed is False
    assert len(rep.priority_fix_plan) >= 3


def test_chapter3_clean_pass_and_mcp_diagnose_wiring() -> None:
    clean = Chapter3AuctionInput(
        ad_account_id="act_315927032853094",
        total_value=TotalValueInput(
            adset_id="adset_clean",
            advertiser_bid=Decimal("40.00"),
            estimated_action_rate=Decimal("0.045"),
            user_value_score=Decimal("0.40"),
            benchmark_total_value=Decimal("1.80"),
            cfs_score=Decimal("4.7"),
        ),
        ecpm_rankings=EcpmRankingsInput(
            ad_id="ad_clean",
            spend=Decimal("500.00"),
            impressions=25000,
            quality_ranking="ABOVE_AVERAGE",
            engagement_rate_ranking="AVERAGE",
            conversion_rate_ranking="ABOVE_AVERAGE",
            target_max_ecpm=Decimal("25.00"),
        ),
        learning_phase=LearningPhaseInput(
            adset_id="adset_clean",
            learning_status="ACTIVE",
            conversions_7d=65,
            daily_budget=Decimal("300.00"),
            target_cpa=Decimal("25.00"),
            significant_edits_7d=0,
            active_adsets_in_campaign=1,
            optimization_event="PURCHASE",
        ),
        cpm_spike=CpmSpikeInput(
            adset_id="adset_clean",
            baseline_cpm=Decimal("19.00"),
            current_cpm=Decimal("20.00"),
            baseline_frequency_7d=Decimal("1.5"),
            current_frequency_7d=Decimal("1.7"),
            baseline_ctr_pct=Decimal("2.00"),
            current_ctr_pct=Decimal("2.05"),
            baseline_cvr_pct=Decimal("3.00"),
            current_cvr_pct=Decimal("3.10"),
            auction_competition_change_pct=Decimal("3.00"),
            first_time_impression_ratio_pct=Decimal("68.00"),
        ),
    )

    rep = MetaAdsBrowserBridge.audit_chapter3_auction(clean)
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
            "auction_telemetry": payload,
        },
    )
    assert out["ok"] is True
    assert out["data"]["chapter3_auction_audit"]["ad_account_id"] == "act_315927032853094"
    assert out["data"]["chapter3_auction_audit"]["overall_passed"] is True


def test_bug_fixes_inf_nan_learning_active_unattributed_and_router_errors() -> None:
    import pytest
    from pydantic import ValidationError
    from cortexa.session.chapter3_auction_auditor import Chapter3AuctionAuditor

    # Bug #1: Infinity/NaN Decimal rejected cleanly
    with pytest.raises(ValidationError):
        TotalValueInput(
            adset_id="bad",
            advertiser_bid=Decimal("Infinity"),
            estimated_action_rate=Decimal("0.05"),
        )

    aud = Chapter3AuctionAuditor()

    # Bug #2: ACTIVE with 48/50 conversions -> medium warning, still passed=True
    lr = aud.audit_learning_phase(
        LearningPhaseInput(
            adset_id="active_48",
            learning_status="ACTIVE",
            conversions_7d=48,
            daily_budget=Decimal("300.00"),
            target_cpa=Decimal("25.00"),
        )
    )
    assert lr.passed is True
    assert lr.findings[0].code == "ACTIVE_VOLUME_DIP_BELOW_50"
    assert lr.findings[0].severity == "medium"

    # Bug #6: Unattributed CPM spike -> root_cause == "unattributed"
    cs = aud.audit_cpm_spike(
        CpmSpikeInput(
            adset_id="unattr",
            baseline_cpm=Decimal("20.00"),
            current_cpm=Decimal("40.00"),
            baseline_frequency_7d=Decimal("1.5"),
            current_frequency_7d=Decimal("1.6"),
            baseline_ctr_pct=Decimal("2.00"),
            current_ctr_pct=Decimal("2.10"),
            baseline_cvr_pct=Decimal("3.00"),
            current_cvr_pct=Decimal("3.10"),
            auction_competition_change_pct=Decimal("5.00"),
            first_time_impression_ratio_pct=Decimal("65.00"),
        )
    )
    assert cs.root_cause == "unattributed"

    # Bug #7: Negative user_value_score clamps implied_ecpm >= 0, spend>0 & imp==0 flagged
    tv = aud.audit_total_value(
        TotalValueInput(
            adset_id="neg_uv",
            advertiser_bid=Decimal("10.00"),
            estimated_action_rate=Decimal("0.01"),
            user_value_score=Decimal("-5.00"),
        )
    )
    assert tv.implied_ecpm == Decimal("0.00")

    ec = aud.audit_ecpm_rankings(
        EcpmRankingsInput(ad_id="corrupt_0", spend=Decimal("50.00"), impressions=0)
    )
    assert ec.passed is False
    assert ec.findings[0].code == "CORRUPT_SPEND_ZERO_IMPRESSIONS"

    # Bug #3 & #4: Missing MCP args return ok=False; signal_telemetry test_code leak trips Gate 2
    router = MetaHospitalMcpRouter(meta_access_token="dummy_token")
    bad_out = router.handle_tool_call("meta_hospital_diagnose", {})
    assert bad_out["ok"] is False

    leak_out = router.handle_tool_call(
        "meta_hospital_diagnose",
        {
            "ad_account_id": "act_leak",
            "total_spend": "5000.00",
            "total_revenue": "20000.00",
            "total_orders": 200,
            "cogs_per_order": "35.00",
            "emq_score": "8.6",
            "dedup_rate_pct": "97.5",
            "cfs_score": "4.6",
            "signal_telemetry": {
                "site_url": "https://shop.example.com",
                "pixel_id": "123",
                "production_capi_payloads": [{"event_name": "Purchase", "test_event_code": "TEST999"}],
            },
        },
    )
    assert leak_out["ok"] is True
    assert len(leak_out["data"]["five_gate_preview"]["failed_gates"]) >= 1


def test_ch3_post_exam_polish_profit_guard_overlap_status_mapper_and_decimal_00() -> None:
    import pytest
    from cortexa.session.chapter3_auction_auditor import (
        Chapter3AuctionAuditor,
        map_v27_learning_status,
    )

    aud = Chapter3AuctionAuditor()

    # 1. Decimal("0.00") floor formatting on implied_ecpm & daily_budget_shortfall
    tv = aud.audit_total_value(
        TotalValueInput(
            adset_id="neg",
            advertiser_bid=Decimal("10.00"),
            estimated_action_rate=Decimal("0.01"),
            user_value_score=Decimal("-5.00"),
        )
    )
    assert str(tv.implied_ecpm) == "0.00"
    lr = aud.audit_learning_phase(
        LearningPhaseInput(
            adset_id="ok",
            learning_status="ACTIVE",
            conversions_7d=60,
            daily_budget=Decimal("300.00"),
            target_cpa=Decimal("25.00"),
        )
    )
    assert str(lr.daily_budget_shortfall) == "0.00"

    # 2. Profit Guard: profitable BELOW_AVERAGE_35 ad stays passed=True (low severity)
    ec = aud.audit_ecpm_rankings(
        EcpmRankingsInput(
            ad_id="profitable_below_35",
            spend=Decimal("400.00"),
            impressions=20000,
            quality_ranking="BELOW_AVERAGE_35",
            roas=Decimal("4.50"),
            target_roas=Decimal("3.00"),
            cpa=Decimal("18.00"),
            target_cpa=Decimal("30.00"),
        )
    )
    assert ec.passed is True
    assert ec.findings[0].severity == "low"

    # 3. v27.0 learning_stage_info.status mapper
    assert map_v27_learning_status("SUCCESS") == "ACTIVE"
    assert map_v27_learning_status("FAIL") == "LEARNING_LIMITED"
    assert map_v27_learning_status("LEARNING") == "LEARNING"
    with pytest.raises(ValueError):
        map_v27_learning_status("INVALID_STATE")

    # 4. Step 3 Auction Overlap >= 20% flagged on CPM spike
    cs = aud.audit_cpm_spike(
        CpmSpikeInput(
            adset_id="overlap_high",
            baseline_cpm=Decimal("18.00"),
            current_cpm=Decimal("26.00"),
            baseline_frequency_7d=Decimal("1.5"),
            current_frequency_7d=Decimal("1.7"),
            baseline_ctr_pct=Decimal("2.00"),
            current_ctr_pct=Decimal("1.95"),
            baseline_cvr_pct=Decimal("3.00"),
            current_cvr_pct=Decimal("2.95"),
            auction_competition_change_pct=Decimal("10.00"),
            auction_overlap_pct=Decimal("28.50"),
            first_time_impression_ratio_pct=Decimal("65.00"),
        )
    )
    assert any(f.code == "CPM_SPIKE_AUCTION_OVERLAP" for f in cs.findings)
