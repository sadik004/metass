"""Integration tests for Chapter 12: Offer Psychology, Copywriting & CRO."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from cortexa.contracts.arch_gate import ArchitectureAndAntiGamingGate
from cortexa.gateways.meta_hospital_tools import METAS_TOOL_DEFINITIONS, MetaHospitalMcpRouter
from cortexa.gateways.meta_insights_etl import get_chapter_schema_resource
from cortexa.session.chapter12_offer_copy_cro_auditor import (
    AdCopyFrameworkInput,
    Chapter12OfferCopyCroAuditor,
    Chapter12OfferCopyCroInput,
    GrandSlamOfferInput,
    LandingPageCroInput,
    ObjectionPreemptionInput,
    PROVEN_HOOK_FORMULAS,
    VideoHookInput,
)


def test_chapter12_grand_slam_offer_tiers_and_margin() -> None:
    auditor = Chapter12OfferCopyCroAuditor()

    weak = auditor.audit_grand_slam_offer(
        GrandSlamOfferInput(
            base_price=Decimal("4000.00"),
            bonus_perceived_value=Decimal("0.00"),
            discount_pct=Decimal("20.00"),
            named_core_outcome=False,
            high_margin_bonus_count=0,
            has_unconditional_risk_reversal=False,
            has_real_urgency=False,
            free_delivery_included=False,
            add_to_cart_rate_pct=Decimal("3.20"),
            cvr_pct=Decimal("0.95"),
        )
    )
    assert weak.passed is False
    assert weak.redesign_required is True
    assert weak.four_tier_score == 0
    assert weak.value_to_price_ratio == Decimal("1.00")
    assert any("OFFER_MISSING_NAMED_OUTCOME" in i for i in weak.issues)
    assert any("OFFER_INSUFFICIENT_BONUSES" in i for i in weak.issues)
    assert any("OFFER_MISSING_RISK_REVERSAL" in i for i in weak.issues)
    assert any("OFFER_MISSING_REAL_URGENCY" in i for i in weak.issues)
    assert any("OFFER_DISCOUNT_MARGIN_TRAP" in i for i in weak.issues)
    assert any("OFFER_LOW_ADD_TO_CART_RATE" in i for i in weak.issues)
    assert any("OFFER_LOW_CVR_REDESIGN_REQUIRED" in i for i in weak.issues)
    assert any("OFFER_NO_FREE_DELIVERY" in w for w in weak.warnings)

    strong = auditor.audit_grand_slam_offer(
        GrandSlamOfferInput(
            base_price=Decimal("4500.00"),
            bonus_perceived_value=Decimal("2200.00"),
            bonus_cogs=Decimal("250.00"),
            discount_pct=Decimal("0.00"),
            named_core_outcome=True,
            high_margin_bonus_count=2,
            has_unconditional_risk_reversal=True,
            has_real_urgency=True,
            free_delivery_included=True,
            add_to_cart_rate_pct=Decimal("6.50"),
            cvr_pct=Decimal("2.40"),
            flat_discount_contribution_margin=Decimal("800.00"),
            grand_slam_contribution_margin=Decimal("1350.00"),
        )
    )
    assert strong.passed is True
    assert strong.redesign_required is False
    assert strong.four_tier_score == 4
    assert strong.total_perceived_value == Decimal("6700.00")
    assert strong.value_to_price_ratio == Decimal("1.49")
    assert strong.warnings == []


def test_chapter12_video_hook_and_proven_formulas() -> None:
    auditor = Chapter12OfferCopyCroAuditor()
    assert len(PROVEN_HOOK_FORMULAS) == 5

    bad = auditor.audit_video_hook(
        VideoHookInput(
            three_second_video_views=150,
            impressions=1000,
            hook_formulas_used=["UNKNOWN_STYLE"],
            hook_variants_tested=1,
            visual_audio_text_sync=False,
        )
    )
    assert bad.passed is False
    assert bad.hook_rate_pct == Decimal("15.00")
    assert bad.hook_status == "REDESIGN_FIRST_3S"
    assert bad.valid_proven_formulas_count == 0
    assert bad.unrecognized_formulas == ["UNKNOWN_STYLE"]
    assert any("HOOK_RATE_BELOW_25_PCT" in i for i in bad.issues)
    assert any("HOOK_MISSING_VISUAL_AUDIO_TEXT_SYNC" in i for i in bad.issues)
    assert any("HOOK_FEWER_THAN_3_VARIANTS" in w for w in bad.warnings)

    good = auditor.audit_video_hook(
        VideoHookInput(
            three_second_video_views=360,
            impressions=1000,
            hook_formulas_used=[
                "DIRECT_PAIN_CALLOUT",
                "VISUAL_SHOCK_DEMO",
                "SPECIFIC_NUMBER_PROOF",
            ],
            hook_variants_tested=3,
            visual_audio_text_sync=True,
        )
    )
    assert good.passed is True
    assert good.hook_rate_pct == Decimal("36.00")
    assert good.hook_status == "TARGET_MET"
    assert good.valid_proven_formulas_count == 3


def test_chapter12_ad_copy_and_headline_framework() -> None:
    auditor = Chapter12OfferCopyCroAuditor()

    bad = auditor.audit_ad_copy(
        AdCopyFrameworkInput(
            outbound_clicks=6,
            impressions=1000,
            above_fold_hook_within_125_chars=False,
            uses_pas_or_storytelling=False,
            benefit_first_copy=False,
            headline="Buy Now",
            headline_variants_tested=1,
        )
    )
    assert bad.passed is False
    assert bad.outbound_ctr_pct == Decimal("0.60")
    assert bad.ctr_status == "REDESIGN_COPY"
    assert bad.headline_word_count == 2
    assert any("COPY_OUTBOUND_CTR_BELOW_1_PCT" in i for i in bad.issues)
    assert any("COPY_MISSING_ABOVE_FOLD_HOOK" in i for i in bad.issues)
    assert any("COPY_MISSING_PAS_OR_STORYTELLING" in i for i in bad.issues)
    assert any("COPY_SPEC_DUMPING_DETECTED" in i for i in bad.issues)
    assert any("COPY_HEADLINE_WORD_COUNT" in w for w in bad.warnings)
    assert any("COPY_SINGLE_HEADLINE" in w for w in bad.warnings)

    good = auditor.audit_ad_copy(
        AdCopyFrameworkInput(
            outbound_clicks=18,
            impressions=1000,
            above_fold_hook_within_125_chars=True,
            uses_pas_or_storytelling=True,
            benefit_first_copy=True,
            headline="Today Only Buy 1 Get 1",
            headline_variants_tested=2,
        )
    )
    assert good.passed is True
    assert good.outbound_ctr_pct == Decimal("1.80")
    assert good.ctr_status == "TARGET_MET"
    assert good.headline_word_count == 6


def test_chapter12_objection_preemption_and_landing_page_cro() -> None:
    auditor = Chapter12OfferCopyCroAuditor()

    weak_obj = auditor.audit_objection_preemption(
        ObjectionPreemptionInput(
            initiate_checkouts=100,
            purchases=18,
            mined_comments_count=40,
            has_daylight_unboxing_video=False,
            has_delivery_cod_banner=True,
            has_price_comparison_logic=False,
            has_free_exchange_refund_guarantee=True,
            has_dedicated_objection_buster_ad=False,
        )
    )
    assert weak_obj.passed is False
    assert weak_obj.checkout_to_purchase_pct == Decimal("18.00")
    assert weak_obj.conversion_status == "WEAK_CONVERSION"
    assert weak_obj.objection_pillars_active == 2
    assert any("OBJECTION_WEAK_CHECKOUT_TO_PURCHASE" in i for i in weak_obj.issues)
    assert any("OBJECTION_MISSING_PREEMPTION_PILLARS" in i for i in weak_obj.issues)
    assert any("OBJECTION_MISSING_BUSTER_AD" in i for i in weak_obj.issues)
    assert any("OBJECTION_LOW_COMMENT_MINING" in w for w in weak_obj.warnings)

    weak_lp = auditor.audit_landing_page_cro(
        LandingPageCroInput(
            above_the_fold_complete=True,
            trust_badges_below_cta=False,
            scannable_benefits_and_usage_visual=True,
            real_photo_reviews_count=2,
            prominent_risk_free_guarantee_box=False,
            top5_objection_accordion_faq=False,
            ad_to_page_message_match_verified=False,
            clarity_heatmap_active=False,
            landing_page_cvr_pct=Decimal("0.75"),
        )
    )
    assert weak_lp.passed is False
    assert weak_lp.passed_blocks_count == 2
    assert weak_lp.total_blocks == 6
    assert any("LP_AD_TO_PAGE_MESSAGE_MISMATCH" in i for i in weak_lp.issues)
    assert any("LP_CRITICAL_LOW_CVR_BELOW_1_PCT" in i for i in weak_lp.issues)
    assert any("LP_CLARITY_HEATMAP_INACTIVE" in w for w in weak_lp.warnings)


def test_chapter12_empty_telemetry_and_decimal_immutability() -> None:
    auditor = Chapter12OfferCopyCroAuditor()
    clean = auditor.audit(Chapter12OfferCopyCroInput())
    assert clean.ad_account_id == "unknown"
    assert clean.overall_passed is True
    assert clean.scaling_blocked is False
    assert len(clean.warnings) == 1

    # Zero-base precision & >100% clamping guards
    hook_zero = auditor.audit_video_hook(VideoHookInput())
    assert str(hook_zero.hook_rate_pct) == "0.00"
    hook_inflated = auditor.audit_video_hook(
        VideoHookInput(three_second_video_views=120, impressions=100)
    )
    assert hook_inflated.hook_rate_pct == Decimal("100.00")
    assert any("HOOK_VIEWS_EXCEED_IMPRESSIONS" in w for w in hook_inflated.warnings)

    copy_inflated = auditor.audit_ad_copy(
        AdCopyFrameworkInput(outbound_clicks=150, impressions=100)
    )
    assert copy_inflated.outbound_ctr_pct == Decimal("100.00")
    assert any("COPY_CLICKS_EXCEED_IMPRESSIONS" in w for w in copy_inflated.warnings)

    obj_inflated = auditor.audit_objection_preemption(
        ObjectionPreemptionInput(initiate_checkouts=10, purchases=12)
    )
    assert obj_inflated.checkout_to_purchase_pct == Decimal("100.00")
    assert any("OBJECTION_PURCHASES_EXCEED_CHECKOUTS" in w for w in obj_inflated.warnings)

    offer_diag = auditor.audit_grand_slam_offer(
        GrandSlamOfferInput(
            base_price=Decimal("1000.00"),
            bonus_perceived_value=Decimal("500.00"),
            bonus_cogs=Decimal("400.00"),
            ctr_pct=Decimal("2.10"),
            add_to_cart_rate_pct=Decimal("2.50"),
        )
    )
    assert any("OFFER_HIGH_BONUS_COGS_EROSION" in i for i in offer_diag.issues)
    assert any("OFFER_CONFIRMED_OVER_CREATIVE" in w for w in offer_diag.warnings)

    with pytest.raises(ValidationError):
        GrandSlamOfferInput(base_price=Decimal("NaN"))

    dto = GrandSlamOfferInput(base_price=Decimal("1000.00"))
    with pytest.raises(ValidationError):
        dto.base_price = Decimal("2000.00")  # type: ignore[misc]


def test_chapter12_schema_resource_and_mcp_router_wiring() -> None:
    diagnose_props = METAS_TOOL_DEFINITIONS[0]["inputSchema"]["properties"]
    assert "offer_copy_cro_telemetry" in diagnose_props
    schema_res = get_chapter_schema_resource("metas://schemas/chapter/12")
    assert schema_res["chapter"] == 12
    assert schema_res["model"] == "Chapter12OfferCopyCroInput"

    index_res = get_chapter_schema_resource("metas://schemas/chapter/index")
    assert "12" in index_res["chapters"]

    router = MetaHospitalMcpRouter()
    resp = router.handle_tool_call(
        "meta_hospital_diagnose",
        {
            "ad_account_id": "act_1200",
            "total_spend": "5000.00",
            "total_revenue": "15000.00",
            "total_orders": 150,
            "cogs_per_order": "35.00",
            "shipping_and_fees_per_order": "5.00",
            "emq_score": "8.8",
            "dedup_rate_pct": "97.0",
            "cfs_score": "4.6",
            "offer_copy_cro_telemetry": {
                "video_hook": {
                    "three_second_video_views": 180,
                    "impressions": 1000,
                },
                "landing_page_cro": {
                    "ad_to_page_message_match_verified": False,
                    "landing_page_cvr_pct": "0.80",
                },
            },
        },
    )
    assert resp["ok"] is True
    data = resp["data"]
    assert "chapter12_offer_copy_cro_audit" in data
    ch12 = data["chapter12_offer_copy_cro_audit"]
    assert ch12["overall_passed"] is False
    assert ch12["scaling_blocked"] is True

    assert any(
        "CH12_OFFER_COPY_CRO:" in g
        for g in data["five_gate_preview"]["failed_gates"]
    )
    assert any(t["action_id"].startswith("CH12_T") for t in data["queued_treatments"])


def test_chapter12_arch_gate_clean() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    src_root = repo_root / "src" / "cortexa"
    gate = ArchitectureAndAntiGamingGate(src_root)

    mod_path = src_root / "session" / "chapter12_offer_copy_cro_auditor.py"
    violations = gate.audit_source_text(
        mod_path.read_text(encoding="utf-8"),
        virtual_rel_path="session/chapter12_offer_copy_cro_auditor.py",
        check_mock=True,
    )
    assert violations == [], f"arch_gate violations in chapter12 auditor: {violations}"

    test_violations = gate.audit_source_text(
        Path(__file__).read_text(encoding="utf-8"),
        virtual_rel_path="tests/integration/test_chapter12_offer_copy_cro_auditor.py",
        check_mock=True,
    )
    assert test_violations == [], f"arch_gate violations in chapter12 test: {test_violations}"
