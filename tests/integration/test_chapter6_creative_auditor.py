"""Integration tests for Chapter 6 Creative Fatigue, Sandbox, Diversity, Graduation & Performance Auditor."""
from __future__ import annotations

from decimal import Decimal
import pytest
from pydantic import ValidationError

from cortexa.gateways.meta_hospital_tools import MetaHospitalMcpRouter
from cortexa.session.chapter6_creative_auditor import (
    Chapter6CreativeAuditor,
    Chapter6CreativeInput,
    CreativeDiversityAdInput,
    CreativePerformanceInput,
    DiversityAuditInput,
    FatigueAdInput,
    FatigueAuditInput,
    GraduationAuditInput,
    GraduationCandidateInput,
    PerformanceChecklistInput,
    SandboxAuditInput,
    SandboxConceptInput,
)
from cortexa.session.meta_ads_browser_bridge import MetaAdsBrowserBridge


def test_chapter6_fatigue_and_paused_exclusion_with_ftir() -> None:
    inp = Chapter6CreativeInput(
        ad_account_id="act_ch6_01",
        fatigue=FatigueAuditInput(
            ads=[
                FatigueAdInput(
                    ad_id="ad_paused",
                    ad_name="Paused Old",
                    effective_status="PAUSED",
                    frequency_7d=Decimal("5.50"),
                    ftir_pct=Decimal("20.00"),
                ),
                FatigueAdInput(
                    ad_id="ad_fatigued",
                    ad_name="UGC Hook 1",
                    effective_status="ACTIVE",
                    delivery_status="NONE",
                    is_single_creative_adset=False,
                    frequency_7d=Decimal("3.60"),
                    cpa_7d=Decimal("26.00"),
                    cpa_30d_avg=Decimal("20.00"),
                    outbound_ctr_7d_pct=Decimal("0.90"),
                    outbound_ctr_prev_7d_pct=Decimal("1.30"),
                    cpm_7d=Decimal("18.00"),
                    cpm_prev_7d=Decimal("14.00"),
                    ftir_pct=Decimal("44.00"),
                ),
            ]
        ),
    )
    report = MetaAdsBrowserBridge.audit_chapter6_creative(inp)
    assert report.overall_passed is False
    assert report.fatigue_report is not None
    assert report.fatigue_report.active_ads_checked == 1
    assert report.fatigue_report.fatigued_ad_ids == ["ad_fatigued"]
    assert report.fatigue_report.findings[0].severity == "EXCLUDED_INACTIVE"
    assert report.fatigue_report.findings[1].severity == "CRITICAL"
    assert any("single-creative ad set" in w for w in report.warnings)


def test_chapter6_sandbox_dct_gate_and_winner_graduation() -> None:
    auditor = Chapter6CreativeAuditor()
    inp = Chapter6CreativeInput(
        ad_account_id="act_ch6_02",
        sandbox=SandboxAuditInput(
            budget_type="ABO",
            total_account_daily_budget=Decimal("1000.00"),
            sandbox_daily_budget=Decimal("200.00"),
            target_cpa=Decimal("25.00"),
            concepts=[
                SandboxConceptInput(
                    concept_id="c_dct_fail",
                    format_mode="DCT",
                    is_dynamic_creative_on_adset=False,
                    daily_budget=Decimal("30.00"),
                    runtime_days=4,
                    conversions=4,
                    cpa=Decimal("22.00"),
                    hook_rate_pct=Decimal("32.00"),
                    outbound_ctr_pct=Decimal("1.20"),
                ),
                SandboxConceptInput(
                    concept_id="c_win",
                    format_mode="FLEXIBLE_3_2_2",
                    daily_budget=Decimal("40.00"),
                    runtime_days=5,
                    conversions=5,
                    cpa=Decimal("21.00"),
                    hook_rate_pct=Decimal("34.00"),
                    outbound_ctr_pct=Decimal("1.35"),
                ),
            ],
        ),
        graduation=GraduationAuditInput(
            candidates=[
                GraduationCandidateInput(
                    ad_id="ad_grad_bad",
                    sandbox_days_running=4,
                    sandbox_conversions=4,
                    sandbox_cpa=Decimal("20.00"),
                    target_cpa=Decimal("25.00"),
                    graduation_method="FRESH_UPLOAD",
                    sandbox_adset_paused=True,
                    main_days_running=1,
                    main_conversions=0,
                )
            ]
        ),
    )
    rep = auditor.run_audit(inp)
    assert rep.overall_passed is False
    assert rep.sandbox_report is not None
    assert rep.sandbox_report.sandbox_budget_share_pct == Decimal("20.00")
    assert rep.sandbox_report.winner_concept_ids == ["c_win"]
    assert rep.sandbox_report.concept_findings[0].status == "FAILED_GATE"
    assert any("1885998" in msg for msg in rep.priority_fix_plan)
    assert rep.graduation_report is not None
    assert rep.graduation_report.findings[0].post_id_preserved is False
    assert rep.graduation_report.findings[0].safe_pause_ok is False


def test_chapter6_diversity_andromeda_and_4metric_performance() -> None:
    auditor = Chapter6CreativeAuditor()
    inp = Chapter6CreativeInput(
        ad_account_id="act_ch6_03",
        diversity=DiversityAuditInput(
            monthly_spend=Decimal("25000.00"),
            similarity_score_pct=Decimal("68.50"),
            ads=[
                CreativeDiversityAdInput(ad_id="a1", creative_format="STATIC", angle="OFFER", visual_style="STUDIO"),
                CreativeDiversityAdInput(ad_id="a2", creative_format="STATIC", angle="OFFER", visual_style="STUDIO"),
            ],
        ),
        performance=PerformanceChecklistInput(
            ads=[
                CreativePerformanceInput(
                    ad_id="p_hook",
                    ad_name="Weak Hook",
                    impressions=10000,
                    video_3s_plays=2000,
                    thruplays=600,
                    outbound_clicks=120,
                    purchases=4,
                ),
                CreativePerformanceInput(
                    ad_id="p_cro",
                    ad_name="Weak LP",
                    impressions=10000,
                    video_3s_plays=3500,
                    thruplays=1050,
                    outbound_clicks=150,
                    landing_page_views=100,
                    purchases=1,
                ),
            ]
        ),
    )
    rep = auditor.run_audit(inp)
    assert rep.overall_passed is False
    assert rep.diversity_report is not None
    assert rep.diversity_report.redundant_cluster_count == 1
    assert rep.performance_report is not None
    assert rep.performance_report.findings[0].primary_bottleneck == "HOOK"
    assert rep.performance_report.findings[1].primary_bottleneck == "LANDING_PAGE_OFFER"


def test_chapter6_mcp_router_diagnose_integration() -> None:
    router = MetaHospitalMcpRouter()
    payload = router.handle_tool_call(
        "meta_hospital_diagnose",
        {
            "ad_account_id": "act_601",
            "total_spend": "5000.00",
            "total_revenue": "20000.00",
            "total_orders": 200,
            "cogs_per_order": "30.00",
            "emq_score": "8.8",
            "dedup_rate_pct": "97.0",
            "cfs_score": "3.2",
            "creative_telemetry": {
                "diversity": {
                    "monthly_spend": "10000.00",
                    "similarity_score_pct": "35.00",
                    "ads": [
                        {"ad_id": "d1", "creative_format": "STATIC", "angle": "OFFER", "persona": "P1", "visual_style": "STUDIO"},
                        {"ad_id": "d2", "creative_format": "REELS_9_16", "angle": "PROBLEM_SOLUTION", "persona": "P2", "visual_style": "LOFI_UGC"},
                        {"ad_id": "d3", "creative_format": "CAROUSEL", "angle": "SOCIAL_PROOF", "persona": "P1", "visual_style": "GRAPHICS"},
                        {"ad_id": "d4", "creative_format": "PARTNERSHIP", "angle": "US_VS_THEM", "persona": "P2", "visual_style": "FOUNDER"},
                    ],
                },
                "graduation": {
                    "candidates": [
                        {
                            "ad_id": "g1",
                            "sandbox_days_running": 4,
                            "sandbox_conversions": 4,
                            "sandbox_cpa": "20.00",
                            "target_cpa": "25.00",
                            "graduation_method": "USE_EXISTING_POST",
                            "sandbox_effective_object_story_id": "123_456",
                            "main_effective_object_story_id": "123_456",
                            "main_days_running": 3,
                            "main_conversions": 5,
                            "sandbox_adset_paused": True,
                        }
                    ]
                },
            },
        },
    )
    assert payload["ok"] is True
    ch6 = payload["data"]["chapter6_creative_audit"]
    assert ch6["ad_account_id"] == "act_601"
    assert ch6["overall_passed"] is True


def test_chapter6_edge_cases_inf_nan_zero_impressions_lpv_not_graduated() -> None:
    with pytest.raises(ValidationError):
        FatigueAdInput(ad_id="bad_inf", frequency_7d=Decimal("Infinity"))
    with pytest.raises(ValidationError):
        SandboxAuditInput(target_cpa=Decimal("NaN"))

    auditor = Chapter6CreativeAuditor()
    rep = auditor.run_audit(
        Chapter6CreativeInput(
            ad_account_id="act_edge",
            fatigue=FatigueAuditInput(
                ads=[
                    FatigueAdInput(
                        ad_id="zero_cpa",
                        cpa_7d=Decimal("0"),
                        cpa_30d_avg=Decimal("25.00"),
                    )
                ]
            ),
            graduation=GraduationAuditInput(
                candidates=[
                    GraduationCandidateInput(
                        ad_id="not_grad",
                        sandbox_days_running=4,
                        sandbox_conversions=4,
                        sandbox_cpa=Decimal("20.00"),
                        target_cpa=Decimal("25.00"),
                        graduation_method="NOT_GRADUATED",
                    )
                ]
            ),
            performance=PerformanceChecklistInput(
                ads=[
                    CreativePerformanceInput(
                        ad_id="zero_imp",
                        ad_name="New Ad",
                        impressions=0,
                    ),
                    CreativePerformanceInput(
                        ad_id="zero_lpv",
                        ad_name="Broken Pixel",
                        impressions=10000,
                        video_3s_plays=3500,
                        thruplays=1000,
                        outbound_clicks=120,
                        landing_page_views=0,
                        purchases=3,
                    ),
                ]
            ),
        )
    )
    assert rep.overall_passed is True
    assert rep.fatigue_report is not None
    assert rep.fatigue_report.findings[0].cpa_surge_pct == Decimal("0.00")
    assert rep.graduation_report is not None
    assert rep.graduation_report.findings[0].post_id_preserved is False
    assert rep.performance_report is not None
    assert rep.performance_report.findings[0].primary_bottleneck == "NONE"
    assert rep.performance_report.findings[0].hook_grade is None
    assert any("landing_page_views=0" in w for w in rep.warnings)
    assert any("insufficient data" in w for w in rep.warnings)



def test_chapter6_live_lab_edge_case_regressions() -> None:
    """Lock all Gate 1C-5C live-lab regression fixes in Chapter6CreativeAuditor."""
    rep = Chapter6CreativeAuditor().run_audit(
        Chapter6CreativeInput(
            ad_account_id="act_ch6_regressions",
            fatigue=FatigueAuditInput(
                ads=[
                    FatigueAdInput(ad_id="ad_draft", effective_status="DRAFT"),
                    FatigueAdInput(
                        ad_id="ad_zero_conv_7d",
                        effective_status="ACTIVE",
                        cpa_7d=Decimal("0.00"),
                        cpa_30d_avg=Decimal("20.00"),
                        frequency_7d=Decimal("2.10"),
                    ),
                    FatigueAdInput(
                        ad_id="ad_ret_550",
                        effective_status="ACTIVE",
                        is_retargeting=True,
                        frequency_7d=Decimal("5.50"),
                        cpa_7d=Decimal("20.00"),
                        cpa_30d_avg=Decimal("20.00"),
                    ),
                ]
            ),
            sandbox=SandboxAuditInput(
                budget_type="ABO",
                target_cpa=Decimal("25.00"),
                concepts=[
                    SandboxConceptInput(
                        concept_id="c_zero_conv_loser",
                        daily_budget=Decimal("30.00"),
                        runtime_days=4,
                        spend=Decimal("120.00"),
                        conversions=0,
                        cpa=Decimal("0.00"),
                    )
                ],
            ),
            diversity=DiversityAuditInput(
                monthly_spend=Decimal("25000.00"),
                ads=[],
            ),
            graduation=GraduationAuditInput(
                candidates=[
                    GraduationCandidateInput(
                        ad_id="ad_zero_target_cpa",
                        sandbox_days_running=4,
                        sandbox_conversions=5,
                        sandbox_cpa=Decimal("999.00"),
                        target_cpa=Decimal("0.00"),
                        graduation_method="NOT_GRADUATED",
                        is_instagram_only_placement=True,
                    ),
                    GraduationCandidateInput(
                        ad_id="ad_malformed_postid",
                        sandbox_days_running=4,
                        sandbox_conversions=5,
                        sandbox_cpa=Decimal("20.00"),
                        target_cpa=Decimal("25.00"),
                        graduation_method="USE_EXISTING_POST",
                        sandbox_effective_object_story_id="987654321",
                        main_effective_object_story_id="987654321",
                    ),
                ]
            ),
            performance=PerformanceChecklistInput(
                ads=[
                    CreativePerformanceInput(
                        ad_id="ad_low_vol_25imp",
                        is_video=True,
                        impressions=25,
                        video_3s_plays=2,
                    ),
                    CreativePerformanceInput(
                        ad_id="ad_corrupt_thruplay",
                        is_video=True,
                        impressions=10000,
                        video_3s_plays=100,
                        thruplays=150,
                        outbound_clicks=150,
                        landing_page_views=120,
                        purchases=4,
                    ),
                ]
            ),
        )
    )

    assert rep.overall_passed is False
    assert rep.fatigue_report is not None
    assert rep.fatigue_report.active_ads_checked == 2
    assert rep.fatigue_report.findings[0].severity == "EXCLUDED_INACTIVE"
    assert rep.fatigue_report.findings[1].severity == "WARNING"
    assert rep.fatigue_report.findings[2].severity == "WARNING"

    assert rep.sandbox_report is not None
    assert rep.sandbox_report.concept_findings[0].status == "FAILED_GATE"

    assert rep.diversity_report is not None
    assert rep.diversity_report.passed is False

    assert rep.graduation_report is not None
    assert rep.graduation_report.findings[0].qualified_for_graduation is False
    assert rep.graduation_report.findings[1].post_id_preserved is False
    assert any("Instagram-only" in w for w in rep.warnings)

    assert rep.performance_report is not None
    assert rep.performance_report.findings[0].primary_bottleneck == "NONE"
    assert rep.performance_report.findings[1].hold_rate_pct == Decimal("100.00")
    assert any("telemetry anomaly thruplays" in w for w in rep.warnings)
