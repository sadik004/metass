"""Integration tests for Chapter 23: 2026 Modern Meta AI, Advanced Attribution & Creative Engineering."""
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
from cortexa.gateways.meta_insights_etl import get_chapter_schema_resource
from cortexa.session.chapter23_modern_ai_attribution_creative_auditor import (
    AdLibraryIntelInput,
    AndromedaCreativeLibraryInput,
    Chapter23ModernAiAttributionCreativeAuditor,
    Chapter23ModernAiAttributionCreativeInput,
    CompetitorEvergreenAdInput,
    DestinationRoutingInput,
    GenAiAndOpportunityScoreInput,
    IncrementalAttributionInput,
    ReelsAssetSpecInput,
    ReservationAndSequencingInput,
    SegmentPerformanceInput,
    ValueRulesAndVblInput,
)


def test_ch23_1_incremental_attribution_and_first_vs_all_conversions() -> None:
    auditor = Chapter23ModernAiAttributionCreativeAuditor()

    bad = auditor.audit_incremental_attribution(
        IncrementalAttributionInput(
            campaign_objective="SALES",
            monthly_account_spend_usd=Decimal("22000.00"),
            incremental_attribution_eligible=True,
            incremental_attribution_enabled=False,
            incremental_ab_test_running=False,
            repeat_customer_share_pct=Decimal("42.00"),
            conversion_event_type="Purchase",
            conversion_count_setting="FIRST_CONVERSION",
        )
    )
    assert bad.passed is False
    assert bad.incremental_recommended is True
    assert bad.conversion_count_valid is False
    codes = {f.split(":", 1)[0] for f in bad.findings}
    assert "CH23_ATTRIBUTION_INCREMENTAL_NOT_ENABLED_OR_TESTED" in codes
    assert "CH23_ATTRIBUTION_HIGH_REPEAT_CANNIBALIZATION_RISK" in codes
    assert "CH23_ATTRIBUTION_PURCHASE_FIRST_CONVERSION_UNDERCOUNT" in codes

    bad_lead = auditor.audit_incremental_attribution(
        IncrementalAttributionInput(
            campaign_objective="LEADS",
            conversion_event_type="Lead",
            conversion_count_setting="ALL_CONVERSIONS",
            crm_unique_leads=100,
            ads_manager_reported_leads=112,
        )
    )
    assert bad_lead.passed is False
    assert bad_lead.lead_discrepancy_pct == Decimal("12.00")
    lead_codes = {f.split(":", 1)[0] for f in bad_lead.findings}
    assert "CH23_ATTRIBUTION_LEAD_ALL_CONVERSIONS_INFLATION" in lead_codes
    assert "CH23_ATTRIBUTION_CRM_LEAD_DISCREPANCY_EXCEEDS_5PCT" in lead_codes

    good = auditor.audit_incremental_attribution(
        IncrementalAttributionInput(
            campaign_objective="LEADS",
            conversion_event_type="Lead",
            conversion_count_setting="FIRST_CONVERSION",
            crm_unique_leads=100,
            ads_manager_reported_leads=103,
        )
    )
    assert good.passed is True
    assert good.lead_discrepancy_pct == Decimal("3.00")


def test_ch23_2_value_rules_and_vbl_seed_engineering() -> None:
    auditor = Chapter23ModernAiAttributionCreativeAuditor()

    bad = auditor.audit_value_rules_and_vbl(
        ValueRulesAndVblInput(
            is_special_ad_category=True,
            separate_adsets_created_for_segments=True,
            segments=(
                SegmentPerformanceInput(
                    segment_name="Age_25_44",
                    segment_type="AGE",
                    segment_cm2_roas_delta_pct=Decimal("40.00"),
                    value_rule_applied=True,
                ),
                SegmentPerformanceInput(
                    segment_name="Dhaka",
                    segment_type="LOCATION",
                    segment_cm2_roas_delta_pct=Decimal("35.00"),
                    value_rule_applied=False,
                ),
                SegmentPerformanceInput(
                    segment_name="LowMarginCity",
                    segment_type="LOCATION",
                    segment_cm2_roas_delta_pct=Decimal("-25.00"),
                    value_rule_applied=False,
                ),
            ),
            vbl_enabled=True,
            vbl_seed_lookback_days=90,
            vbl_seed_uses_net_ltv_or_cm2=False,
            vbl_seed_excludes_refunds=False,
        )
    )
    assert bad.passed is False
    assert bad.liquidity_preserved is False
    assert bad.vbl_seed_compliant is False
    codes = {f.split(":", 1)[0] for f in bad.findings}
    assert "CH23_VBL_SEPARATE_ADSETS_LIQUIDITY_FRAGMENTED" in codes
    assert "CH23_VALUE_RULE_INVALID_FOR_SPECIAL_AD_CATEGORY" in codes
    assert "CH23_VALUE_RULE_HIGH_LTV_SEGMENT_MISSING_BOOST" in codes
    assert "CH23_VALUE_RULE_LOW_MARGIN_SEGMENT_NOT_THROTTLED" in codes
    assert "CH23_VBL_SEED_LOOKBACK_OUT_OF_RANGE" in codes
    assert "CH23_VBL_SEED_MISSING_NET_LTV_OR_CM2" in codes
    assert "CH23_VBL_SEED_INCLUDES_REFUNDS" in codes

    good = auditor.audit_value_rules_and_vbl(
        ValueRulesAndVblInput(
            is_special_ad_category=False,
            separate_adsets_created_for_segments=False,
            segments=(
                SegmentPerformanceInput(
                    segment_name="Dhaka",
                    segment_type="LOCATION",
                    segment_cm2_roas_delta_pct=Decimal("35.00"),
                    value_rule_applied=True,
                    value_rule_multiplier_pct=Decimal("25.00"),
                ),
            ),
            vbl_enabled=True,
            vbl_seed_lookback_days=270,
            vbl_seed_uses_net_ltv_or_cm2=True,
            vbl_seed_excludes_refunds=True,
        )
    )
    assert good.passed is True


def test_ch23_3_andromeda_library_and_reels_safe_zones() -> None:
    auditor = Chapter23ModernAiAttributionCreativeAuditor()

    bad = auditor.audit_andromeda_creative_library(
        AndromedaCreativeLibraryInput(
            distinct_psychological_concepts=5,
            has_short_copy=True,
            has_medium_bullet_copy=False,
            has_long_story_copy=False,
            uses_flexible_or_dynamic_ad=True,
            media_asset_breakdown_checked=False,
            is_scaling_winning_ad=True,
            pac_enabled_on_scaling_ad=True,
            reels_assets=(
                ReelsAssetSpecInput(
                    asset_id="reel_hero_1",
                    aspect_ratio="9:16",
                    top_margin_px=120,
                    bottom_margin_px=200,
                    right_margin_px=80,
                ),
            ),
        )
    )
    assert bad.passed is False
    assert bad.reels_safe_zones_valid is False
    assert bad.post_id_preserved is False
    codes = {f.split(":", 1)[0] for f in bad.findings}
    assert "CH23_ANDROMEDA_CREATIVE_DIVERSITY_LOW" in codes
    assert "CH23_ANDROMEDA_COPY_LENGTH_MIX_INCOMPLETE" in codes
    assert "CH23_ANDROMEDA_MEDIA_BREAKDOWN_UNCHECKED" in codes
    assert "CH23_ANDROMEDA_PAC_BREAKS_SCALING_POST_ID" in codes
    assert "CH23_REELS_SAFE_ZONE_VIOLATION" in codes

    good = auditor.audit_andromeda_creative_library(
        AndromedaCreativeLibraryInput(
            distinct_psychological_concepts=18,
            has_short_copy=True,
            has_medium_bullet_copy=True,
            has_long_story_copy=True,
            uses_flexible_or_dynamic_ad=True,
            media_asset_breakdown_checked=True,
            is_scaling_winning_ad=True,
            pac_enabled_on_scaling_ad=False,
            reels_assets=(
                ReelsAssetSpecInput(
                    asset_id="reel_hero_ok",
                    aspect_ratio="9:16",
                    top_margin_px=260,
                    bottom_margin_px=390,
                    right_margin_px=130,
                ),
            ),
        )
    )
    assert good.passed is True


def test_ch23_4_genai_guardrails_and_opportunity_score() -> None:
    auditor = Chapter23ModernAiAttributionCreativeAuditor()

    bad = auditor.audit_genai_and_opportunity_score(
        GenAiAndOpportunityScoreInput(
            image_background_generation_enabled=True,
            text_improvements_ai_copy_swap_enabled=True,
            auto_music_enabled=True,
            has_custom_voiceover_or_audio=True,
            opportunity_score=65,
            auto_apply_all_recommendations_enabled=True,
            unfiltered_spend_or_sandbox_recs_applied=True,
            preview_all_variations_verified=False,
        )
    )
    assert bad.passed is False
    assert bad.genai_guardrails_intact is False
    codes = {f.split(":", 1)[0] for f in bad.findings}
    assert "CH23_GENAI_IMAGE_BACKGROUND_ENABLED" in codes
    assert "CH23_GENAI_TEXT_COPY_SWAP_ENABLED" in codes
    assert "CH23_GENAI_AUTO_MUSIC_CLASHES_WITH_VOICEOVER" in codes
    assert "CH23_OPPORTUNITY_SCORE_AUTO_APPLY_ALL_TRAP" in codes
    assert "CH23_OPPORTUNITY_SCORE_SPEND_SANDBOX_REC_APPLIED" in codes
    assert "CH23_GENAI_PREVIEW_VARIATIONS_UNVERIFIED" in codes

    good = auditor.audit_genai_and_opportunity_score(
        GenAiAndOpportunityScoreInput(
            image_background_generation_enabled=False,
            text_improvements_ai_copy_swap_enabled=False,
            auto_music_enabled=False,
            has_custom_voiceover_or_audio=True,
            relevant_comments_or_visual_touchups_enabled=True,
            opportunity_score=92,
            auto_apply_all_recommendations_enabled=False,
            unfiltered_spend_or_sandbox_recs_applied=False,
            preview_all_variations_verified=True,
        )
    )
    assert good.passed is True


def test_ch23_5_6_7_routing_reservation_and_ad_library() -> None:
    auditor = Chapter23ModernAiAttributionCreativeAuditor()

    routing_bad = auditor.audit_destination_routing(
        DestinationRoutingInput(
            market_region="US",
            uses_website_and_shop_destination=False,
            threads_placement_enabled=True,
            has_4x5_and_1x1_assets=False,
            is_product_drop_or_launch=True,
            reminder_ad_configured=False,
            has_active_promo_code=True,
            promo_code_attached_to_ad=True,
            promo_code_checkout_verified=False,
            mobile_page_load_seconds=Decimal("4.80"),
            instant_experience_enabled=False,
        )
    )
    assert routing_bad.passed is False
    r_codes = {f.split(":", 1)[0] for f in routing_bad.findings}
    assert "CH23_ROUTING_US_SHOPS_INAPP_CHECKOUT_DISABLED" in r_codes
    assert "CH23_ROUTING_THREADS_MISSING_4X5_OR_1X1_ASSETS" in r_codes
    assert "CH23_ROUTING_LAUNCH_REMINDER_AD_MISSING" in r_codes
    assert "CH23_ROUTING_PROMO_CODE_CHECKOUT_UNVERIFIED" in r_codes
    assert "CH23_ROUTING_SLOW_MOBILE_MISSING_INSTANT_EXPERIENCE" in r_codes

    res_bad = auditor.audit_reservation_and_sequencing(
        ReservationAndSequencingInput(
            buying_type="RESERVATION",
            campaign_objective="SALES",
            target_audience_size=120000,
            frequency_cap_impressions=None,
            ad_sequencing_enabled=True,
            sequence_steps_count=1,
            locked_cpm_verified=False,
        )
    )
    assert res_bad.passed is False
    res_codes = {f.split(":", 1)[0] for f in res_bad.findings}
    assert "CH23_RESERVATION_INVALID_OBJECTIVE" in res_codes
    assert "CH23_RESERVATION_AUDIENCE_BELOW_200K" in res_codes
    assert "CH23_RESERVATION_FREQUENCY_CAP_MISSING" in res_codes
    assert "CH23_RESERVATION_LOCKED_CPM_UNVERIFIED" in res_codes
    assert "CH23_RESERVATION_SEQUENCE_NEEDS_MIN_2_ADS" in res_codes

    ad_lib_bad = auditor.audit_ad_library_intel(
        AdLibraryIntelInput(
            competitors_analyzed_count=3,
            verbatim_copy_detected=True,
            modular_concepts_created_for_sandbox=1,
            evergreen_winners=(
                CompetitorEvergreenAdInput(
                    competitor_name="CompA",
                    ad_id="ad_999",
                    days_active=95,
                    hook_3s_noted=True,
                    format_noted=True,
                    offer_structure_noted=False,
                    landing_page_url_noted=True,
                    eu_uk_target=True,
                    eu_dsa_reach_noted=False,
                ),
            ),
        )
    )
    assert ad_lib_bad.passed is False
    assert ad_lib_bad.evergreen_winner_count == 1
    lib_codes = {f.split(":", 1)[0] for f in ad_lib_bad.findings}
    assert "CH23_AD_LIBRARY_COMPETITORS_BELOW_5" in lib_codes
    assert "CH23_AD_LIBRARY_VERBATIM_COPY_VIOLATION" in lib_codes
    assert "CH23_AD_LIBRARY_EVERGREEN_5POINT_XRAY_INCOMPLETE" in lib_codes
    assert "CH23_AD_LIBRARY_MODULAR_SANDBOX_CONCEPTS_BELOW_3" in lib_codes


def test_ch23_unified_auditor_immutability_nan_guard_and_schema_resource() -> None:
    auditor = Chapter23ModernAiAttributionCreativeAuditor()

    empty_report = auditor.run_audit(Chapter23ModernAiAttributionCreativeInput(ad_account_id="act_ch23_empty"))
    assert empty_report.overall_passed is True
    assert empty_report.scaling_blocked is False
    assert len(empty_report.warnings) == 1

    with pytest.raises(ValidationError):
        empty_report.overall_passed = False  # type: ignore[misc]

    with pytest.raises(ValidationError):
        IncrementalAttributionInput(monthly_account_spend_usd=Decimal("NaN"))

    schema_res = get_chapter_schema_resource("metas://schemas/chapter/23")
    assert schema_res["chapter"] == 23
    assert schema_res["model"] == "Chapter23ModernAiAttributionCreativeInput"
    assert "incremental_attribution" in schema_res["schema"]["properties"]


def test_ch23_router_integration_and_arch_gate(tmp_path: Path) -> None:
    diag_tool = next(t for t in METAS_TOOL_DEFINITIONS if t["name"] == "meta_hospital_diagnose")
    assert "modern_ai_attribution_creative_telemetry" in diag_tool["inputSchema"]["properties"]

    db_file = str(tmp_path / "ch23_state.sqlite3")
    router = MetaHospitalMcpRouter(meta_access_token="dummy", state_db_path=db_file)

    resp_fail = router.handle_tool_call(
        "meta_hospital_diagnose",
        {
            "ad_account_id": "act_ch23_block",
            "total_spend": "1000.00",
            "total_revenue": "4000.00",
            "total_orders": 80,
            "cogs_per_order": "12.00",
            "emq_score": "9.0",
            "dedup_rate_pct": "98.0",
            "cfs_score": "4.2",
            "modern_ai_attribution_creative_telemetry": {
                "genai_and_opportunity_score": {
                    "image_background_generation_enabled": True,
                    "auto_apply_all_recommendations_enabled": True,
                },
                "andromeda_creative_library": {
                    "distinct_psychological_concepts": 15,
                    "has_short_copy": True,
                    "has_medium_bullet_copy": True,
                    "has_long_story_copy": True,
                    "is_scaling_winning_ad": True,
                    "pac_enabled_on_scaling_ad": True,
                },
            },
        },
    )
    assert resp_fail["ok"] is True
    data = resp_fail["data"]
    ch23_out = data["chapter23_modern_ai_attribution_creative_audit"]
    assert ch23_out["overall_passed"] is False
    assert ch23_out["scaling_blocked"] is True
    blockers = data["five_gate_preview"]["failed_gates"]
    assert any(
        "GATE_5_CHAPTER_BLOCKER" in b and "CH23_MODERN_AI_ATTRIBUTION_CREATIVE" in b
        for b in blockers
    )
    treatments = data["queued_treatments"]
    ch23_treatments = [t for t in treatments if t["action_id"].startswith("CH23_T")]
    assert len(ch23_treatments) >= 3
    assert all(t["default_status"] == "PAUSED" for t in ch23_treatments)
    assert all(t["requires_hitl_approval"] is True for t in ch23_treatments)

    # Verify Architecture & Anti-Gaming Gate on Chapter 23 module and test file
    repo_root = Path(__file__).resolve().parents[2]
    src_root = repo_root / "src" / "cortexa"
    gate = ArchitectureAndAntiGamingGate(src_root)
    ch23_path = src_root / "session" / "chapter23_modern_ai_attribution_creative_auditor.py"
    violations = gate.audit_source_text(
        ch23_path.read_text(encoding="utf-8"),
        virtual_rel_path="session/chapter23_modern_ai_attribution_creative_auditor.py",
        check_mock=True,
    )
    assert violations == [], f"Arch gate violations: {violations}"
    test_violations = gate.audit_source_text(
        Path(__file__).read_text(encoding="utf-8"),
        virtual_rel_path="tests/integration/test_chapter23_modern_ai_attribution_creative_auditor.py",
        check_mock=True,
    )
    assert test_violations == [], f"Test arch gate violations: {test_violations}"


def test_ch23_web_gemini_review_bug_fixes() -> None:
    auditor = Chapter23ModernAiAttributionCreativeAuditor()

    # 1. Bool & invalid string rejected with ValidationError (not unhandled InvalidOperation)
    with pytest.raises(ValidationError):
        IncrementalAttributionInput(monthly_account_spend_usd=True)  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        IncrementalAttributionInput(monthly_account_spend_usd="not_a_number")  # type: ignore[arg-type]

    # 2. Whitespace-only strings rejected
    with pytest.raises(ValidationError):
        Chapter23ModernAiAttributionCreativeInput(ad_account_id="   ")
    with pytest.raises(ValidationError):
        DestinationRoutingInput(market_region="   ")

    # 3. CompleteRegistration + ALL_CONVERSIONS caught, and engage_through_1d_enabled evaluated
    reg_bad = auditor.audit_incremental_attribution(
        IncrementalAttributionInput(
            campaign_objective="SALES",
            monthly_account_spend_usd=Decimal("20000.00"),
            incremental_attribution_eligible=True,
            incremental_attribution_enabled=True,
            repeat_customer_share_pct=Decimal("45.00"),
            engage_through_1d_enabled=False,
            conversion_event_type="CompleteRegistration",
            conversion_count_setting="ALL_CONVERSIONS",
        )
    )
    reg_codes = {f.split(":", 1)[0] for f in reg_bad.findings}
    assert "CH23_ATTRIBUTION_LEAD_ALL_CONVERSIONS_INFLATION" in reg_codes
    assert "CH23_ATTRIBUTION_ENGAGE_THROUGH_1D_DISABLED" in reg_codes
    assert "CH23_ATTRIBUTION_HIGH_REPEAT_CANNIBALIZATION_RISK" not in reg_codes

    # 4. Value Rule multiplier sign enforced & vbl_percentages_configured checked
    vr_bad = auditor.audit_value_rules_and_vbl(
        ValueRulesAndVblInput(
            segments=(
                SegmentPerformanceInput(
                    segment_name="Dhaka",
                    segment_type="LOCATION",
                    segment_cm2_roas_delta_pct=Decimal("35.00"),
                    value_rule_applied=True,
                    value_rule_multiplier_pct=Decimal("-10.00"),
                ),
                SegmentPerformanceInput(
                    segment_name="LowMargin",
                    segment_type="LOCATION",
                    segment_cm2_roas_delta_pct=Decimal("-25.00"),
                    value_rule_applied=True,
                    value_rule_multiplier_pct=Decimal("10.00"),
                ),
            ),
            vbl_enabled=True,
            vbl_percentages_configured=(),
        )
    )
    vr_codes = {f.split(":", 1)[0] for f in vr_bad.findings}
    assert "CH23_VALUE_RULE_HIGH_LTV_SEGMENT_MISSING_BOOST" in vr_codes
    assert "CH23_VALUE_RULE_LOW_MARGIN_SEGMENT_NOT_THROTTLED" in vr_codes
    assert "CH23_VBL_PERCENTAGES_MISSING" in vr_codes

    # 5. Ad Sequencing under AUCTION flagged as blocker
    seq_bad = auditor.audit_reservation_and_sequencing(
        ReservationAndSequencingInput(
            buying_type="AUCTION",
            ad_sequencing_enabled=True,
            sequence_steps_count=3,
        )
    )
    assert seq_bad.passed is False
    assert "CH23_RESERVATION_SEQUENCING_REQUIRES_RESERVATION_BUYING" in {
        f.split(":", 1)[0] for f in seq_bad.findings
    }

    # 6. USA / United States aliases normalized to US in DestinationRouting
    us_alias = auditor.audit_destination_routing(
        DestinationRoutingInput(market_region="  United States ", uses_website_and_shop_destination=False)
    )
    assert us_alias.market_region == "US"
    assert "CH23_ROUTING_US_SHOPS_INAPP_CHECKOUT_DISABLED" in {
        f.split(":", 1)[0] for f in us_alias.findings
    }

    # 7. Ad Library sandbox concepts < 3 checked even when evergreen_winners is empty
    lib_no_evergreen = auditor.audit_ad_library_intel(
        AdLibraryIntelInput(
            competitors_analyzed_count=5,
            evergreen_winners=(),
            modular_concepts_created_for_sandbox=1,
        )
    )
    assert lib_no_evergreen.passed is False
    assert "CH23_AD_LIBRARY_MODULAR_SANDBOX_CONCEPTS_BELOW_3" in {
        f.split(":", 1)[0] for f in lib_no_evergreen.findings
    }
    assert "CH23_AD_LIBRARY_NO_EVERGREEN_WINNERS_ANALYZED" in {
        f.split(":", 1)[0] for f in lib_no_evergreen.findings
    }

    # 8. Adversarial fail-closed probes (23.1–23.7)
    r_lead_drift = auditor.audit(
        Chapter23ModernAiAttributionCreativeInput(
            ad_account_id="act_315927032853094",
            incremental_attribution=IncrementalAttributionInput(
                campaign_objective="LEADS",
                conversion_event_type="Lead",
                conversion_count_setting="FIRST_CONVERSION",
                crm_unique_leads=100000,
                ads_manager_reported_leads=105001,
            ),
        )
    )
    assert r_lead_drift.overall_passed is False
    assert r_lead_drift.scaling_blocked is True

    r_vbl_refund = auditor.audit(
        Chapter23ModernAiAttributionCreativeInput(
            ad_account_id="act_315927032853094",
            value_rules_and_vbl=ValueRulesAndVblInput(
                vbl_enabled=True,
                vbl_seed_lookback_days=180,
                vbl_seed_uses_net_ltv_or_cm2=True,
                vbl_seed_excludes_refunds=False,
            ),
        )
    )
    assert r_vbl_refund.scaling_blocked is True

    r_bloat = auditor.audit_andromeda_creative_library(
        AndromedaCreativeLibraryInput(
            distinct_psychological_concepts=40,
            has_short_copy=True,
            has_medium_bullet_copy=True,
            has_long_story_copy=True,
        )
    )
    assert r_bloat.passed is False
    assert any("CH23_ANDROMEDA_CREATIVE_BLOAT_EXCEEDS_25" in f for f in r_bloat.findings)

    r_genai = auditor.audit(
        Chapter23ModernAiAttributionCreativeInput(
            ad_account_id="act_315927032853094",
            genai_and_opportunity_score=GenAiAndOpportunityScoreInput(
                auto_music_enabled=True,
                has_custom_voiceover_or_audio=True,
                unfiltered_spend_or_sandbox_recs_applied=True,
            ),
        )
    )
    assert r_genai.scaling_blocked is True

    r_promo = auditor.audit(
        Chapter23ModernAiAttributionCreativeInput(
            ad_account_id="act_315927032853094",
            destination_routing=DestinationRoutingInput(
                market_region="BD",
                has_active_promo_code=True,
                promo_code_attached_to_ad=False,
                promo_code_checkout_verified=False,
            ),
        )
    )
    assert r_promo.scaling_blocked is True

    r_res = auditor.audit(
        Chapter23ModernAiAttributionCreativeInput(
            ad_account_id="act_315927032853094",
            reservation_and_sequencing=ReservationAndSequencingInput(
                buying_type="RESERVATION",
                campaign_objective="ENGAGEMENT",
                target_audience_size=350_000,
                frequency_cap_impressions=2,
                frequency_cap_days=7,
                actual_frequency=Decimal("3.20"),
                ad_sequencing_enabled=True,
                sequence_steps_count=1,
            ),
        )
    )
    assert r_res.scaling_blocked is True
