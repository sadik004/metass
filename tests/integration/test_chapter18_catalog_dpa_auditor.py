"""Integration tests for Chapter 18: Catalog, Feed Engineering & Dynamic Product Ads (DPA Mastery)."""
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
from cortexa.gateways.meta_insights_etl import (
    CHAPTER_INPUT_MODELS,
    get_chapter_schema_resource,
)
from cortexa.session.chapter18_catalog_dpa_auditor import (
    AdvantagePlusCatalogInput,
    CatalogCreativeOverlayInput,
    CatalogMatchRateInput,
    Chapter18CatalogDpaAuditor,
    Chapter18CatalogDpaInput,
    FeedEngineeringInput,
)


def test_ch18_1_catalog_match_rate_alignment_and_thresholds() -> None:
    auditor = Chapter18CatalogDpaAuditor()

    clean = auditor.audit_catalog_match_rate(
        CatalogMatchRateInput(
            event_source_connected=True,
            pixel_content_type="product_group",
            catalog_id_match_target="item_group_id",
            id_format_prefix_mismatch_detected=False,
            view_content_match_rate_pct=Decimal("95.00"),
            add_to_cart_match_rate_pct=Decimal("96.50"),
            purchase_match_rate_pct=Decimal("99.10"),
            pixel_helper_spot_check_passed=True,
        )
    )
    assert clean.passed is True
    assert clean.content_type_aligned is True
    assert clean.min_event_match_rate_pct == Decimal("95.00")
    assert clean.findings == ()

    broken = auditor.audit_catalog_match_rate(
        CatalogMatchRateInput(
            event_source_connected=False,
            pixel_content_type="product",
            catalog_id_match_target="item_group_id",
            id_format_prefix_mismatch_detected=True,
            view_content_match_rate_pct=Decimal("32.00"),
            add_to_cart_match_rate_pct=Decimal("88.00"),
            purchase_match_rate_pct=Decimal("94.99"),
            pixel_helper_spot_check_passed=False,
        )
    )
    assert broken.passed is False
    assert broken.content_type_aligned is False
    assert broken.min_event_match_rate_pct == Decimal("32.00")
    joined = "\n".join(broken.findings)
    assert "CH18_EVENT_SOURCE_NOT_CONNECTED" in joined
    assert "CH18_CONTENT_TYPE_ID_MISMATCH" in joined
    assert "CH18_CATALOG_ID_FORMAT_MISMATCH" in joined
    assert "CH18_VIEW_CONTENT_MATCH_RATE_LOW" in joined
    assert "CH18_ADD_TO_CART_MATCH_RATE_LOW" in joined
    assert "CH18_PURCHASE_MATCH_RATE_LOW" in joined
    assert "CH18_PIXEL_HELPER_SPOT_CHECK_FAILED" in joined


def test_ch18_2_feed_engineering_custom_labels_and_bleed() -> None:
    auditor = Chapter18CatalogDpaAuditor()

    clean = auditor.audit_feed_engineering(FeedEngineeringInput(total_skus=1200))
    assert clean.passed is True
    assert clean.mapped_custom_labels_count == 5
    assert clean.scale_product_set_ready is True

    small_store = auditor.audit_feed_engineering(
        FeedEngineeringInput(
            total_skus=25,
            supplemental_feed_connected=False,
            custom_label_2_price_bucket_mapped=False,
        )
    )
    assert small_store.passed is True

    broken = auditor.audit_feed_engineering(
        FeedEngineeringInput(
            total_skus=500,
            supplemental_feed_connected=False,
            custom_label_0_margin_mapped=True,
            custom_label_1_velocity_mapped=False,
            custom_label_2_price_bucket_mapped=False,
            custom_label_3_stock_mapped=True,
            custom_label_4_season_promo_mapped=False,
            scale_product_set_configured=False,
            out_of_stock_or_low_stock_excluded=False,
            low_margin_spend_share_pct=Decimal("45.00"),
            oos_or_low_stock_spend_share_pct=Decimal("12.50"),
        )
    )
    assert broken.passed is False
    assert broken.mapped_custom_labels_count == 2
    assert broken.scale_product_set_ready is False
    joined = "\n".join(broken.findings)
    assert "CH18_SUPPLEMENTAL_FEED_MISSING" in joined
    assert "CH18_CUSTOM_LABELS_INCOMPLETE" in joined
    assert "CH18_SCALE_PRODUCT_SET_MISSING" in joined
    assert "CH18_OOS_LOW_STOCK_NOT_EXCLUDED" in joined
    assert "CH18_LOW_MARGIN_SPEND_BLEED" in joined
    assert "CH18_OOS_LOW_STOCK_BLEED" in joined


def test_ch18_3_advantage_plus_catalog_and_retargeting() -> None:
    auditor = Chapter18CatalogDpaAuditor()

    clean = auditor.audit_advantage_plus_catalog(
        AdvantagePlusCatalogInput(
            total_distinct_products=80,
            retargeting_budget_share_pct=Decimal("8.00"),
            retargeting_window_days=30,
            broad_catalog_7d_cpa_usd=Decimal("18.00"),
            baseline_cpa_usd=Decimal("24.00"),
        )
    )
    assert clean.passed is True
    assert clean.cold_structure_valid is True
    assert clean.retargeting_budget_in_range is True
    assert clean.cpa_delta_pct == Decimal("-25.00")

    broken = auditor.audit_advantage_plus_catalog(
        AdvantagePlusCatalogInput(
            total_distinct_products=100,
            cold_advantage_plus_catalog_enabled=False,
            cold_promoted_product_set_is_high_margin_best_sellers=False,
            cold_broad_audience_enabled=False,
            cold_ad_format="single_image",
            dynamic_fields_name_price_enabled=False,
            retargeting_budget_share_pct=Decimal("25.00"),
            retargeting_window_days=7,
            retargeting_copy_addresses_objections=False,
            zero_price_cards_detected=True,
            missing_product_image_or_title_detected=True,
        )
    )
    assert broken.passed is False
    assert broken.cold_structure_valid is False
    assert broken.retargeting_budget_in_range is False
    joined = "\n".join(broken.findings)
    assert "CH18_COLD_ADVANTAGE_CATALOG_DISABLED" in joined
    assert "CH18_COLD_PROMOTED_SET_NOT_HIGH_MARGIN" in joined
    assert "CH18_COLD_AUDIENCE_NOT_BROAD" in joined
    assert "CH18_COLD_AD_FORMAT_SUBOPTIMAL" in joined
    assert "CH18_DYNAMIC_FIELDS_MISSING" in joined
    assert "CH18_RETARGETING_BUDGET_OUT_OF_RANGE" in joined
    assert "CH18_RETARGETING_WINDOW_INVALID" in joined
    assert "CH18_RETARGETING_OBJECTION_COPY_MISSING" in joined
    assert "CH18_ZERO_PRICE_OR_BROKEN_CARD_DETECTED" in joined


def test_ch18_4_creative_overlays_cropping_and_slideshow() -> None:
    auditor = Chapter18CatalogDpaAuditor()

    clean = auditor.audit_creative_overlays(CatalogCreativeOverlayInput())
    assert clean.passed is True
    assert clean.fit_image_pad_enforced is True
    assert clean.overlay_hygiene_passed is True

    broken = auditor.audit_creative_overlays(
        CatalogCreativeOverlayInput(
            catalog_ctr_pct=Decimal("0.50"),
            crop_mode="crop_to_fill",
            info_overlay_enabled=False,
            overlay_covers_product_detected=True,
            blank_discount_on_full_price_detected=True,
            multi_image_slideshow_enabled=False,
            placements_fit_verified=False,
        )
    )
    assert broken.passed is False
    assert broken.fit_image_pad_enforced is False
    assert broken.overlay_hygiene_passed is False
    joined = "\n".join(broken.findings)
    assert "CH18_CROP_TO_FILL_CUTOFF_RISK" in joined
    assert "CH18_CATALOG_CTR_LOW" in joined
    assert "CH18_INFO_OVERLAY_MISSING" in joined
    assert "CH18_OVERLAY_OBSTRUCTS_PRODUCT" in joined
    assert "CH18_BLANK_DISCOUNT_BADGE_LEAK" in joined
    assert "CH18_MULTI_IMAGE_SLIDESHOW_DISABLED" in joined
    assert "CH18_PLACEMENT_FIT_UNVERIFIED" in joined


def test_ch18_empty_telemetry_skips_with_warning_and_frozen_immutability() -> None:
    auditor = Chapter18CatalogDpaAuditor()
    inp = Chapter18CatalogDpaInput(ad_account_id="act_180000")
    report = auditor.run_audit(inp)
    assert report.overall_passed is True
    assert report.scaling_blocked is False
    assert len(report.warnings) == 1
    assert "skipped" in report.warnings[0].lower()

    with pytest.raises(ValidationError):
        inp.ad_account_id = "mutated"  # type: ignore[misc]
    with pytest.raises(ValidationError):
        report.scaling_blocked = True  # type: ignore[misc]


def test_ch18_schema_resource_and_mcp_router_wiring(tmp_path: Path) -> None:
    assert "18" in CHAPTER_INPUT_MODELS
    res = get_chapter_schema_resource("metas://schemas/chapter/18")
    assert res["chapter"] == 18
    assert res["model"] == "Chapter18CatalogDpaInput"
    assert "catalog_match_rate" in res["schema"]["properties"]
    assert "feed_engineering" in res["schema"]["properties"]
    assert "advantage_plus_catalog" in res["schema"]["properties"]
    assert "creative_overlays" in res["schema"]["properties"]

    idx = MetaHospitalMcpRouter.read_resource("metas://schemas/chapter/index")
    assert "18" in idx["chapters"]
    diagnose_props = METAS_TOOL_DEFINITIONS[0]["inputSchema"]["properties"]
    assert "catalog_dpa_telemetry" in diagnose_props

    router = MetaHospitalMcpRouter(state_db_path=tmp_path / "ch18_state.db")
    base_args = {
        "ad_account_id": "act_180001",
        "total_spend": "2000.00",
        "total_revenue": "7500.00",
        "total_orders": 60,
        "cogs_per_order": "35.00",
        "shipping_and_fees_per_order": "5.00",
        "emq_score": "9.0",
        "dedup_rate_pct": "98.0",
        "cfs_score": "4.3",
        "max_buc_pct": "10.0",
    }

    res_fail = router.handle_tool_call(
        "meta_hospital_diagnose",
        {
            **base_args,
            "catalog_dpa_telemetry": {
                "catalog_match_rate": {
                    "view_content_match_rate_pct": "32.00",
                    "id_format_prefix_mismatch_detected": True,
                },
                "creative_overlays": {
                    "crop_mode": "crop_to_fill",
                    "catalog_ctr_pct": "0.50",
                },
            },
        },
    )
    assert res_fail["ok"] is True
    data = res_fail["data"]
    ch18_out = data["chapter18_catalog_dpa_audit"]
    assert ch18_out["overall_passed"] is False
    assert ch18_out["scaling_blocked"] is True

    blockers = data["five_gate_preview"]["failed_gates"]
    assert any("GATE_5_CHAPTER_BLOCKER" in g and "CH18_CATALOG_DPA" in g for g in blockers)

    treatments = data["queued_treatments"]
    assert any(t["action_id"].startswith("CH18_T") for t in treatments)
    assert all(t["default_status"] == "PAUSED" for t in treatments)

    res_pass = router.handle_tool_call(
        "meta_hospital_diagnose",
        {
            **base_args,
            "catalog_dpa_telemetry": {
                "catalog_match_rate": {},
                "feed_engineering": {},
                "advantage_plus_catalog": {},
                "creative_overlays": {},
            },
        },
    )
    assert res_pass["ok"] is True
    assert res_pass["data"]["chapter18_catalog_dpa_audit"]["overall_passed"] is True
    assert res_pass["data"]["chapter18_catalog_dpa_audit"]["scaling_blocked"] is False


def test_ch18_edge_cases_inf_nan_and_arch_gate() -> None:
    auditor = Chapter18CatalogDpaAuditor()

    for bad in ("NaN", "Infinity", "-Infinity"):
        with pytest.raises(ValidationError):
            CatalogMatchRateInput(view_content_match_rate_pct=bad)  # type: ignore[arg-type]
        with pytest.raises(ValidationError):
            CatalogCreativeOverlayInput(catalog_ctr_pct=bad)  # type: ignore[arg-type]

    # < 20 products exempt from cold ASC+Catalog: passed and cold_structure_valid must agree
    small_catalog = auditor.audit_advantage_plus_catalog(
        AdvantagePlusCatalogInput(
            total_distinct_products=10,
            cold_advantage_plus_catalog_enabled=False,
        )
    )
    assert small_catalog.passed is True
    assert small_catalog.cold_structure_valid is True

    # 0% retargeting budget must fail consistently with retargeting_budget_in_range=False
    zero_retarg = auditor.audit_advantage_plus_catalog(
        AdvantagePlusCatalogInput(retargeting_budget_share_pct=Decimal("0.00"))
    )
    assert zero_retarg.passed is False
    assert zero_retarg.retargeting_budget_in_range is False
    assert "CH18_RETARGETING_BUDGET_OUT_OF_RANGE" in "\n".join(zero_retarg.findings)

    # Worse 7d CPA than baseline must emit finding
    worse_cpa = auditor.audit_advantage_plus_catalog(
        AdvantagePlusCatalogInput(
            broad_catalog_7d_cpa_usd=Decimal("30.00"),
            baseline_cpa_usd=Decimal("24.00"),
        )
    )
    assert worse_cpa.passed is False
    assert worse_cpa.cpa_delta_pct == Decimal("25.00")
    assert "CH18_BROAD_CATALOG_CPA_WORSE_THAN_BASELINE" in "\n".join(worse_cpa.findings)

    # Zero 7d CPA must NOT pass as -100.00% improvement
    zero_cpa = auditor.audit_advantage_plus_catalog(
        AdvantagePlusCatalogInput(
            broad_catalog_7d_cpa_usd=Decimal("0.00"),
            baseline_cpa_usd=Decimal("25.00"),
        )
    )
    assert zero_cpa.passed is False
    assert zero_cpa.cpa_delta_pct is None
    assert "CH18_BROAD_CATALOG_ZERO_CPA_TELEMETRY" in "\n".join(zero_cpa.findings)

    repo_root = Path(__file__).resolve().parents[2]
    src_root = repo_root / "src" / "cortexa"
    gate = ArchitectureAndAntiGamingGate(src_root)

    mod_path = src_root / "session" / "chapter18_catalog_dpa_auditor.py"
    violations = gate.audit_source_text(
        mod_path.read_text(encoding="utf-8"),
        virtual_rel_path="session/chapter18_catalog_dpa_auditor.py",
        check_mock=True,
    )
    assert violations == [], f"arch_gate violations in chapter18 auditor: {violations}"

    test_violations = gate.audit_source_text(
        Path(__file__).read_text(encoding="utf-8"),
        virtual_rel_path="tests/integration/test_chapter18_catalog_dpa_auditor.py",
        check_mock=True,
    )
    assert test_violations == [], f"arch_gate violations in chapter18 test: {test_violations}"
