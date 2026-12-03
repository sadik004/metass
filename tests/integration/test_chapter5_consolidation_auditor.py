from __future__ import annotations

from decimal import Decimal
import pytest

from cortexa.gateways.meta_hospital_tools import MetaHospitalMcpRouter
from cortexa.session.chapter5_consolidation_auditor import (
    AdvantageSalesAuditInput,
    BroadTargetingAuditInput,
    Chapter5StructureAuditor,
    Chapter5StructureInput,
    ConsolidationAdSetInput,
    ConsolidationAuditInput,
    OverlapPairAuditInput,
    SurgicalCleanupInput,
    UserSegmentBreakdownInput,
)
from cortexa.session.meta_ads_browser_bridge import MetaAdsBrowserBridge


def test_chapter5_healthy_consolidated_account_passes() -> None:
    inp = Chapter5StructureInput(
        consolidation=ConsolidationAuditInput(
            active_campaigns_count=3,
            active_adsets=(
                ConsolidationAdSetInput(
                    adset_id="as_scale",
                    campaign_id="camp_scale",
                    campaign_name="US_SALES_SCALE_2026Q4",
                    campaign_role="SCALE",
                    status="ACTIVE",
                    spend_7d=Decimal("8000.00"),
                    weekly_budget=Decimal("8000.00"),
                    spend_14_30d=Decimal("24000.00"),
                    purchases_14_30d=400,
                    cm2_14_30d=Decimal("6000.00"),
                    cpa_7d=Decimal("50.00"),
                    target_cpa=Decimal("60.00"),
                    days_active=30,
                    impressions=200000,
                    winning_post_ids=("post_1", "post_2"),
                ),
                ConsolidationAdSetInput(
                    adset_id="as_test",
                    campaign_id="camp_test",
                    campaign_name="US_SALES_TEST_2026Q4",
                    campaign_role="TEST",
                    status="ACTIVE",
                    spend_7d=Decimal("2000.00"),
                    weekly_budget=Decimal("3000.00"),
                    spend_14_30d=Decimal("5000.00"),
                    purchases_14_30d=90,
                    cm2_14_30d=Decimal("800.00"),
                    cpa_7d=Decimal("55.00"),
                    target_cpa=Decimal("60.00"),
                    days_active=14,
                    impressions=50000,
                ),
            ),
            new_consolidated_campaign_days_active=10,
            has_scale_campaign=True,
            has_test_sandbox_campaign=True,
        ),
        advantage_sales=AdvantageSalesAuditInput(
            campaign_id="camp_scale",
            objective="OUTCOME_SALES",
            smart_promotion_type="GUIDED_CREATION",
            advantage_state="ADVANTAGE_PLUS_SALES",
            advantage_budget_state="ENABLED",
            advantage_audience_state="ENABLED",
            advantage_placement_state="ENABLED",
            pixel_purchases_30d=400,
            engaged_audience_mapped=True,
            existing_customers_mapped=True,
            uses_two_adset_customer_cap_split=True,
            target_existing_cap_pct=Decimal("10.00"),
            segment_breakdowns_7d=(
                UserSegmentBreakdownInput(
                    user_segment_key="new",
                    spend=Decimal("6800.00"),
                    omni_purchase_value=Decimal("20400.00"),
                ),
                UserSegmentBreakdownInput(
                    user_segment_key="engaged",
                    spend=Decimal("700.00"),
                    omni_purchase_value=Decimal("2100.00"),
                ),
                UserSegmentBreakdownInput(
                    user_segment_key="existing",
                    spend=Decimal("500.00"),
                    omni_purchase_value=Decimal("2500.00"),
                ),
            ),
        ),
        overlap_pairs=(
            OverlapPairAuditInput(
                adset_a_id="as_scale",
                adset_b_id="as_test",
                auction_overlap_rate_pct=Decimal("8.50"),
                prelaunch_audience_overlap_pct=Decimal("10.00"),
                adset_a_days_active=30,
                adset_a_impressions=200000,
                adset_b_days_active=14,
                adset_b_impressions=50000,
                weaker_adset_status="ACTIVE",
                weaker_adset_cpa=Decimal("55.00"),
                target_cpa=Decimal("60.00"),
            ),
        ),
        broad_targeting=(
            BroadTargetingAuditInput(
                adset_id="as_scale",
                targeting_mode="TRUE_BROAD",
                advantage_audience=1,
                advantage_placements_enabled=True,
                frequency_7d=Decimal("1.45"),
            ),
        ),
        cleanup=SurgicalCleanupInput(
            attribution_verified=True,
            dynamic_utm_enabled=True,
            campaign_names=("US_SALES_SCALE_2026Q4", "US_SALES_TEST_2026Q4"),
            ad_names=("UGC_VIDEO_HOOK1_V1",),
        ),
    )

    report = MetaAdsBrowserBridge.audit_chapter5_structure(inp)
    assert report.passed is True
    assert report.findings == ()
    assert report.consolidation is not None
    assert report.consolidation.account_hhi == Decimal("0.6800")
    assert report.advantage_sales is not None
    assert report.advantage_sales.is_unified_advantage_plus is True
    assert report.advantage_sales.existing_customer_spend_pct == Decimal("6.25")
    assert report.advantage_sales.new_customer_roas == Decimal("3.00")


def test_chapter5_flags_fragmentation_legacy_asc_bleeders_and_duplicate_leak() -> None:
    adsets = tuple(
        ConsolidationAdSetInput(
            adset_id=f"as_{i}",
            campaign_id=f"camp_{i}",
            campaign_role="LEGACY" if i == 1 else "OTHER",
            status="LEARNING_LIMITED",
            spend_7d=Decimal("100.00"),
            weekly_budget=Decimal("100.00"),
            spend_14_30d=Decimal("200.00") if i == 2 else Decimal("100.00"),
            purchases_14_30d=0 if i == 2 else 5,
            target_cpa=Decimal("50.00"),
            winning_post_ids=("post_win_1",) if i == 1 else (),
        )
        for i in range(1, 6)
    )
    inp = Chapter5StructureInput(
        consolidation=ConsolidationAuditInput(
            active_campaigns_count=6,
            active_adsets=adsets,
            new_consolidated_campaign_days_active=1,
            has_scale_campaign=False,
            has_test_sandbox_campaign=False,
        ),
        advantage_sales=AdvantageSalesAuditInput(
            campaign_id="camp_legacy_asc",
            smart_promotion_type="AUTOMATED_SHOPPING_ADS",
            advantage_state="DISABLED",
            advantage_audience_state="DISABLED",
            legacy_existing_customer_budget_percentage=Decimal("15.00"),
            pixel_purchases_30d=25,
            engaged_audience_mapped=False,
            existing_customers_mapped=False,
            segment_breakdowns_7d=(
                UserSegmentBreakdownInput(
                    user_segment_key="new",
                    spend=Decimal("500.00"),
                    omni_purchase_value=Decimal("750.00"),
                ),
                UserSegmentBreakdownInput(
                    user_segment_key="existing",
                    spend=Decimal("500.00"),
                    omni_purchase_value=Decimal("3000.00"),
                ),
            ),
        ),
        overlap_pairs=(
            OverlapPairAuditInput(
                adset_a_id="as_scale",
                adset_b_id="as_sandbox",
                auction_overlap_rate_pct=Decimal("32.00"),
                prelaunch_audience_overlap_pct=Decimal("28.00"),
                adset_a_days_active=10,
                adset_a_impressions=5000,
                adset_b_days_active=7,
                adset_b_impressions=2000,
                weaker_adset_status="LEARNING_LIMITED",
                weaker_adset_cpa=Decimal("90.00"),
                target_cpa=Decimal("50.00"),
                shared_active_post_ids_in_sandbox_and_scale=("post_win_1",),
            ),
        ),
        broad_targeting=(
            BroadTargetingAuditInput(
                adset_id="as_housing",
                targeting_mode="LEGACY_INTEREST_STACK",
                advantage_audience=None,
                advantage_placements_enabled=False,
                uses_detailed_targeting_exclusions=True,
                uses_legacy_detailed_interests=True,
                special_ad_category="HOUSING",
                has_constrained_targeting=True,
                frequency_7d=Decimal("2.50"),
            ),
        ),
        cleanup=SurgicalCleanupInput(
            attribution_verified=False,
            dynamic_utm_enabled=False,
            campaign_names=("bad_name",),
            ad_names=("bad_ad",),
        ),
    )

    report = Chapter5StructureAuditor().audit(inp)
    codes = {f.code for f in report.findings}
    assert report.passed is False
    assert "ACCOUNT_FRAGMENTATION_SEVERE" in codes
    assert "ADSET_UNDERFUNDED_FOR_50_CONV" in codes
    assert "BUDGET_BLEEDERS_DETECTED" in codes
    assert "PREMATURE_LEGACY_WINNER_PAUSE_RISK" in codes
    assert "LEGACY_ASC_AAC_DEPRECATED" in codes
    assert "DEPRECATED_EXISTING_CUSTOMER_BUDGET_PERCENTAGE" in codes
    assert "EXISTING_CUSTOMER_SPEND_BLOAT" in codes
    assert "SANDBOX_TO_SCALE_DUPLICATE_LEAK" in codes
    assert "PRELAUNCH_AUDIENCE_OVERLAP_BLOCK" in codes
    assert "AUCTION_OVERLAP_CRITICAL_MERGE" in codes
    assert "DEPRECATED_DETAILED_TARGETING_EXCLUSIONS" in codes
    assert "SPECIAL_AD_CATEGORY_EXPLICIT_ADVANTAGE_AUDIENCE_REQUIRED" in codes
    assert "STEP3_SETTINGS_HYGIENE_INCOMPLETE" in codes
    assert "NAMING_TAXONOMY_VIOLATION" in codes
    assert report.consolidation is not None
    assert report.consolidation.day1_winner_pause_blocked is True
    assert report.consolidation.bleeder_adset_ids == ("as_2",)
    assert report.consolidation.preserved_winning_post_ids == ("post_win_1",)


def test_chapter5_ineligible_overlap_and_mcp_router_wiring() -> None:
    router = MetaHospitalMcpRouter()
    resp = router.handle_tool_call(
        "meta_hospital_diagnose",
        {
            "ad_account_id": "act_ch5_test",
            "total_spend": "1000.00",
            "total_revenue": "3000.00",
            "total_orders": 50,
            "cogs_per_order": "15.00",
            "emq_score": "8.50",
            "dedup_rate_pct": "98.00",
            "cfs_score": "3.00",
            "structure_telemetry": {
                "overlap_pairs": [
                    {
                        "adset_a_id": "as_new_a",
                        "adset_b_id": "as_new_b",
                        "auction_overlap_rate_pct": "26.00",
                        "adset_a_days_active": 2,
                        "adset_a_impressions": 300,
                        "adset_b_days_active": 10,
                        "adset_b_impressions": 2000,
                        "target_cpa": "40.00",
                    }
                ]
            },
        },
    )
    assert resp["ok"] is True
    ch5 = resp["data"]["chapter5_structure_audit"]
    assert ch5["overlap_results"][0]["status"] == "ineligible"
    assert ch5["overlap_results"][0]["should_merge"] is False
    assert resp["data"]["chapter5_structure_audit"]["ad_account_id"] == "act_ch5_test"
    assert any("ineligible" in w for w in resp["warnings"])


def test_chapter5_v27_edge_case_fixes_paused_flex_broad_and_parity() -> None:
    inp = Chapter5StructureInput(
        ad_account_id="act_fixes",
        consolidation=ConsolidationAuditInput(
            active_campaigns_count=3,
            active_adsets=(
                ConsolidationAdSetInput(
                    adset_id="as_paused_old",
                    campaign_id="camp_scale",
                    status="PAUSED",
                    spend_7d=Decimal("500.00"),
                    weekly_budget=Decimal("50.00"),
                    spend_14_30d=Decimal("500.00"),
                    purchases_14_30d=0,
                    target_cpa=Decimal("40.00"),
                ),
                ConsolidationAdSetInput(
                    adset_id="as_live_1",
                    campaign_id="camp_scale",
                    status="ACTIVE",
                    spend_7d=Decimal("2500.00"),
                    weekly_budget=Decimal("2500.00"),
                    budget_utilization_pct=Decimal("210.00"),
                    target_cpa=Decimal("40.00"),
                ),
            ),
            has_scale_campaign=True,
            has_test_sandbox_campaign=True,
            scale_spend_share_pct=Decimal("55.00"),
            test_spend_share_pct=Decimal("35.00"),
        ),
        advantage_sales=AdvantageSalesAuditInput(
            campaign_id="camp_wrong_obj",
            objective="conversions",
            advantage_state="ADVANTAGE_PLUS_LEADS",
            pixel_purchases_30d=120,
            engaged_audience_mapped=True,
            existing_customers_mapped=True,
        ),
        overlap_pairs=(
            OverlapPairAuditInput(
                adset_a_id="as_live_1",
                adset_b_id="as_live_2",
                auction_overlap_rate_pct=Decimal("35.00"),
                adset_a_days_active=10,
                adset_a_impressions=5000,
                adset_b_days_active=10,
                adset_b_impressions=5000,
                weaker_adset_status="ACTIVE",
                weaker_adset_cpa=Decimal("30.00"),
                target_cpa=Decimal("40.00"),
                weaker_adset_budget_utilization_pct=Decimal("210.00"),
            ),
        ),
        broad_targeting=(
            BroadTargetingAuditInput(
                adset_id="as_broad_zero",
                targeting_mode="TRUE_BROAD",
                advantage_audience=0,
            ),
        ),
    )

    report = Chapter5StructureAuditor().run_audit(inp)
    codes = {f.code for f in report.findings}
    assert report.ad_account_id == "act_fixes"
    assert report.overall_passed is False
    assert len(report.priority_fix_plan) == len(report.findings)
    assert report.consolidation is not None
    assert report.consolidation.active_adset_count == 1
    assert report.consolidation.bleeder_adset_ids == ()
    assert "SCALE_CAMPAIGN_SPEND_SHARE_LOW" in codes
    assert "TEST_SANDBOX_SPEND_SHARE_HIGH" in codes
    assert "NON_OUTCOME_SALES_OR_WRONG_ADVANTAGE_STATE" in codes
    assert "AUCTION_OVERLAP_HIGH_HEALTHY_MONITOR" in codes
    assert "TRUE_BROAD_MISSING_ADVANTAGE_AUDIENCE" in codes



def test_chapter5_live_lab_edge_case_regressions() -> None:
    """Lock all Gate 1C-5C live-lab regression fixes in Chapter5StructureAuditor."""
    learning_adsets = tuple(
        ConsolidationAdSetInput(
            adset_id=f"as_learn_{i}",
            campaign_id=f"c_{i}",
            campaign_name=f"Camp {i}",
            campaign_role="OTHER",
            status="LEARNING",
            spend_7d=Decimal("100.00"),
            weekly_budget=Decimal("1000.00"),
            target_cpa=Decimal("20.00"),
        )
        for i in range(1, 6)
    )
    inp = Chapter5StructureInput(
        ad_account_id="act_ch5_regressions",
        consolidation=ConsolidationAuditInput(
            active_campaigns_count=5,
            active_adsets=learning_adsets,
            has_scale_campaign=True,
            has_test_sandbox_campaign=True,
            scale_spend_share_pct=Decimal("0.00"),
            test_spend_share_pct=Decimal("20.00"),
        ),
        advantage_sales=AdvantageSalesAuditInput(
            campaign_id="camp_cap_and_unknown",
            objective="OUTCOME_SALES",
            smart_promotion_type="GUIDED_CREATION",
            advantage_state="ADVANTAGE_PLUS_SALES",
            advantage_budget_state="ENABLED",
            advantage_audience_state="ENABLED",
            advantage_placement_state="ENABLED",
            pixel_purchases_30d=120,
            engaged_audience_mapped=True,
            existing_customers_mapped=True,
            uses_two_adset_customer_cap_split=True,
            target_existing_cap_pct=Decimal("10.00"),
            segment_breakdowns_7d=(
                UserSegmentBreakdownInput(
                    user_segment_key="unknown",
                    spend=Decimal("600.00"),
                    omni_purchase_value=Decimal("1800.00"),
                ),
                UserSegmentBreakdownInput(
                    user_segment_key="existing",
                    spend=Decimal("280.00"),
                    omni_purchase_value=Decimal("1680.00"),
                ),
                UserSegmentBreakdownInput(
                    user_segment_key="new",
                    spend=Decimal("120.00"),
                    omni_purchase_value=Decimal("360.00"),
                ),
            ),
        ),
        overlap_pairs=(
            OverlapPairAuditInput(
                adset_a_id="as_zero_a",
                adset_b_id="as_zero_b",
                auction_overlap_rate_pct=Decimal("38.00"),
                adset_a_days_active=7,
                adset_a_impressions=2500,
                adset_b_days_active=7,
                adset_b_impressions=2500,
                weaker_adset_status="LEARNING",
                weaker_adset_cpa=Decimal("0.00"),
                target_cpa=Decimal("30.00"),
                weaker_adset_budget_utilization_pct=Decimal("85.00"),
            ),
        ),
        broad_targeting=(
            BroadTargetingAuditInput(
                adset_id="as_fin_sac",
                special_ad_category="FINANCIAL_PRODUCTS_AND_SERVICES",
                has_constrained_targeting=True,
                advantage_audience=None,
                targeting_mode="TRUE_BROAD",
                audience_suggestion_count=4,
                frequency_7d=Decimal("2.50"),
            ),
        ),
        cleanup=SurgicalCleanupInput(
            attribution_verified=True,
            dynamic_utm_enabled=True,
            campaign_names=(" BD_SALES_SCALE_2026Q4 ",),
            ad_names=("UGC_REEL_HOOK1_v1",),
        ),
    )

    report = Chapter5StructureAuditor().run_audit(inp)
    codes = {f.code for f in report.findings}
    assert "ACCOUNT_FRAGMENTATION_SEVERE" in codes
    assert "SCALE_CAMPAIGN_SPEND_SHARE_LOW" in codes
    assert "AUDIENCE_SEGMENT_UNKNOWN_DOMINANT" in codes
    assert "EXISTING_CUSTOMER_SPEND_BLOAT" in codes
    assert "AUCTION_OVERLAP_CRITICAL_MERGE" in codes
    assert "SPECIAL_AD_CATEGORY_EXPLICIT_ADVANTAGE_AUDIENCE_REQUIRED" in codes
    assert "OVER_CONSTRAINED_TARGETING_CPM_INFLATION" in codes
    assert report.taxonomy_violations == ("AD:UGC_REEL_HOOK1_v1",)
    assert report.overall_passed is False
