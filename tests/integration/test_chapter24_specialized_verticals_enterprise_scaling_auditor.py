"""Integration tests for Chapter 24: Specialized Business Verticals & Enterprise Scaling Playbook."""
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
from cortexa.session.chapter24_specialized_verticals_enterprise_scaling_auditor import (
    B2bAbmBridgingInput,
    Chapter24SpecializedVerticalsAuditor,
    Chapter24SpecializedVerticalsInput,
    CollaborativeAdsCpasInput,
    LocalPosCapiInput,
    MmmCleanRoomInput,
    PaidRetentionFunnelInput,
    SpecializedCatalogInput,
)


def test_ch24_1_local_pos_capi_and_store_locations() -> None:
    auditor = Chapter24SpecializedVerticalsAuditor()

    ok = auditor.audit_local_pos_capi(
        LocalPosCapiInput(
            store_locations_connected=True,
            dynamic_location_extensions_enabled=True,
            pos_phone_email_required=True,
            pii_sha256_hashed=True,
            action_source="physical_store",
            event_id_invoice_present=True,
            upload_delay_hours=24,
            match_rate_pct=Decimal("78.50"),
            ad_preview_location_pin_verified=True,
        )
    )
    assert ok.passed is True
    assert ok.scaling_blocked is False

    bad = auditor.audit_local_pos_capi(
        LocalPosCapiInput(
            store_locations_connected=False,
            dynamic_location_extensions_enabled=False,
            pos_phone_email_required=False,
            pii_sha256_hashed=False,
            action_source="website",
            event_id_invoice_present=False,
            upload_delay_hours=72,
            match_rate_pct=Decimal("52.00"),
            ad_preview_location_pin_verified=False,
        )
    )
    assert bad.passed is False
    assert bad.scaling_blocked is True
    codes = {f.split(":", 1)[0] for f in bad.findings}
    assert "CH24_LOCAL_POS_UNHASHED_PII" in codes
    assert "CH24_LOCAL_POS_INVALID_ACTION_SOURCE" in codes
    assert "CH24_LOCAL_POS_MISSING_EVENT_ID" in codes
    assert "CH24_LOCAL_POS_UPLOAD_DELAY_EXCEEDS_48H" in codes
    assert "CH24_LOCAL_POS_MATCH_RATE_BELOW_70" in codes
    assert "CH24_LOCAL_POS_STORE_LOCATIONS_NOT_CONNECTED" in codes
    assert "CH24_LOCAL_POS_MISSING_PHONE_FIELD" in codes


def test_ch24_2_collaborative_ads_cpas() -> None:
    auditor = Chapter24SpecializedVerticalsAuditor()

    ok = auditor.audit_collaborative_ads_cpas(
        CollaborativeAdsCpasInput(
            sells_on_third_party_marketplace=True,
            marketplace_name="Daraz",
            shared_catalog_requested_and_accepted=True,
            catalog_assigned_to_ad_account_and_page=True,
            campaign_objective="SALES",
            catalog_sales_enabled=True,
            ad_copy_states_marketplace_callout=True,
            in_stock_sku_count=120,
            purchase_roas_recorded=True,
        )
    )
    assert ok.passed is True
    assert ok.scaling_blocked is False

    bad = auditor.audit_collaborative_ads_cpas(
        CollaborativeAdsCpasInput(
            sells_on_third_party_marketplace=True,
            marketplace_name="Amazon",
            shared_catalog_requested_and_accepted=False,
            catalog_assigned_to_ad_account_and_page=False,
            campaign_objective="TRAFFIC",
            catalog_sales_enabled=False,
            ad_copy_states_marketplace_callout=False,
            in_stock_sku_count=0,
            purchase_roas_recorded=False,
        )
    )
    assert bad.passed is False
    assert bad.scaling_blocked is True
    codes = {f.split(":", 1)[0] for f in bad.findings}
    assert "CH24_CPAS_TRAFFIC_OBJECTIVE_BLIND" in codes
    assert "CH24_CPAS_SHARED_CATALOG_NOT_ACCEPTED" in codes
    assert "CH24_CPAS_MISSING_MARKETPLACE_CALLOUT" in codes
    assert "CH24_CPAS_ZERO_IN_STOCK_SKUS" in codes
    assert "CH24_CPAS_PURCHASE_ROAS_NOT_RECORDED" in codes


def test_ch24_3_specialized_catalog_schemas() -> None:
    auditor = Chapter24SpecializedVerticalsAuditor()

    travel_ok = auditor.audit_specialized_catalog(
        SpecializedCatalogInput(
            vertical_type="TRAVEL",
            catalog_schema_type="TRAVEL",
            feed_columns=(
                "hotel_id",
                "name",
                "address",
                "latitude",
                "longitude",
                "base_price",
                "image[0].url",
                "url",
            ),
            pixel_content_type="hotel",
            has_checkin_checkout_dates=True,
        )
    )
    assert travel_ok.passed is True

    auto_ok = auditor.audit_specialized_catalog(
        SpecializedCatalogInput(
            vertical_type="AUTOMOTIVE",
            catalog_schema_type="AUTOMOTIVE",
            feed_columns=(
                "vehicle_id",
                "vin",
                "title",
                "make",
                "model",
                "year",
                "mileage.value",
                "price",
                "exterior_color",
                "address",
            ),
            pixel_content_type="vehicle",
        )
    )
    assert auto_ok.passed is True

    re_ok = auditor.audit_specialized_catalog(
        SpecializedCatalogInput(
            vertical_type="REAL_ESTATE",
            catalog_schema_type="REAL_ESTATE",
            feed_columns=(
                "home_listing_id",
                "name",
                "availability",
                "address",
                "latitude",
                "longitude",
                "price",
                "num_beds",
                "num_baths",
                "property_type",
            ),
            pixel_content_type="home_listing",
            special_ad_category="HOUSING",
        )
    )
    assert re_ok.passed is True

    re_bad = auditor.audit_specialized_catalog(
        SpecializedCatalogInput(
            vertical_type="REAL_ESTATE",
            catalog_schema_type="PRODUCT",
            feed_columns=("home_listing_id", "name"),
            pixel_content_type="product",
            special_ad_category="NONE",
            commerce_manager_red_errors=4,
        )
    )
    assert re_bad.passed is False
    assert re_bad.scaling_blocked is True
    codes = {f.split(":", 1)[0] for f in re_bad.findings}
    assert "CH24_VERTICAL_CATALOG_GENERIC_PRODUCT_SCHEMA" in codes
    assert "CH24_VERTICAL_CATALOG_MISSING_REQUIRED_COLUMNS" in codes
    assert "CH24_VERTICAL_CATALOG_PIXEL_CONTENT_TYPE_MISMATCH" in codes
    assert "CH24_VERTICAL_REAL_ESTATE_MISSING_HOUSING_CATEGORY" in codes
    assert "CH24_VERTICAL_CATALOG_DIAGNOSTICS_ERRORS" in codes


def test_ch24_4_b2b_abm_and_linkedin_meta_bridging() -> None:
    auditor = Chapter24SpecializedVerticalsAuditor()

    ok = auditor.audit_b2b_abm_bridging(
        B2bAbmBridgingInput(
            annual_contract_value_usd=Decimal("12000.00"),
            broad_targeting_without_abm_or_bridge=False,
            personal_email_phone_enriched=True,
            seed_match_rate_pct=Decimal("74.00"),
            utm_bridge_audience_active=True,
            executive_callout_seconds=Decimal("1.50"),
            offer_type="EXECUTIVE_DEMO",
        )
    )
    assert ok.passed is True

    bad = auditor.audit_b2b_abm_bridging(
        B2bAbmBridgingInput(
            annual_contract_value_usd=Decimal("5000.00"),
            broad_targeting_without_abm_or_bridge=True,
            personal_email_phone_enriched=False,
            seed_match_rate_pct=Decimal("25.00"),
            utm_bridge_audience_active=False,
            executive_callout_seconds=Decimal("6.00"),
            offer_type="DIRECT_BUY",
        )
    )
    assert bad.passed is False
    assert bad.scaling_blocked is True
    codes = {f.split(":", 1)[0] for f in bad.findings}
    assert "CH24_B2B_ABM_BROAD_NO_FILTERING" in codes
    assert "CH24_B2B_ABM_CORPORATE_EMAIL_ONLY_LOW_MATCH" in codes
    assert "CH24_B2B_ABM_MISSING_UTM_BRIDGE_AUDIENCE" in codes
    assert "CH24_B2B_ABM_MISSING_EXECUTIVE_HOOK_2S" in codes


def test_ch24_5_paid_retention_and_churn_prevention() -> None:
    auditor = Chapter24SpecializedVerticalsAuditor()

    ok = auditor.audit_paid_retention_funnel(
        PaidRetentionFunnelInput(
            retention_budget_share_pct=Decimal("6.50"),
            cohort1_include_days=45,
            cohort1_exclude_days=14,
            cohort1_uses_hard_sales_pitch=False,
            cohort2_include_days=150,
            cohort2_exclude_days=60,
            frequency_cap_7d=Decimal("2.50"),
        )
    )
    assert ok.passed is True

    bad = auditor.audit_paid_retention_funnel(
        PaidRetentionFunnelInput(
            retention_budget_share_pct=Decimal("15.00"),
            cohort1_include_days=60,
            cohort1_exclude_days=0,
            cohort1_uses_hard_sales_pitch=True,
            cohort2_include_days=120,
            cohort2_exclude_days=45,
            frequency_cap_7d=Decimal("5.50"),
        )
    )
    assert bad.passed is False
    assert bad.scaling_blocked is True
    codes = {f.split(":", 1)[0] for f in bad.findings}
    assert "CH24_RETENTION_COHORT_OVERLAP_EXCLUSION_MISSING" in codes
    assert "CH24_RETENTION_COHORT1_HARD_SALES_PITCH" in codes
    assert "CH24_RETENTION_FREQUENCY_CAP_EXCEEDED" in codes
    assert "CH24_RETENTION_BUDGET_SHARE_OUT_OF_BAND" in codes


def test_ch24_6_mmm_robyn_and_data_clean_room() -> None:
    auditor = Chapter24SpecializedVerticalsAuditor()

    ok = auditor.audit_mmm_clean_room(
        MmmCleanRoomInput(
            mmm_enabled=True,
            historical_weeks=104,
            robyn_nrmse=Decimal("0.07"),
            robyn_decomp_rssd=Decimal("0.06"),
            budget_allocator_cross_validated_30d_mer=True,
            is_privacy_regulated_enterprise=True,
            data_clean_room_enrolled=True,
            raw_pii_shared_directly_with_meta=False,
        )
    )
    assert ok.passed is True

    bad = auditor.audit_mmm_clean_room(
        MmmCleanRoomInput(
            mmm_enabled=True,
            historical_weeks=52,
            mmm_columns=("DATE", "net_revenue", "meta_spend"),
            robyn_nrmse=Decimal("0.14"),
            robyn_decomp_rssd=Decimal("0.12"),
            budget_allocator_cross_validated_30d_mer=False,
            is_privacy_regulated_enterprise=True,
            data_clean_room_enrolled=False,
            raw_pii_shared_directly_with_meta=True,
        )
    )
    assert bad.passed is False
    assert bad.scaling_blocked is True
    codes = {f.split(":", 1)[0] for f in bad.findings}
    assert "CH24_MMM_INSUFFICIENT_HISTORICAL_WEEKS" in codes
    assert "CH24_MMM_MISSING_REQUIRED_COLUMNS" in codes
    assert "CH24_MMM_ROBYN_NRMSE_HIGH" in codes
    assert "CH24_MMM_ROBYN_DECOMP_RSSD_HIGH" in codes
    assert "CH24_MMM_BUDGET_ALLOCATOR_NOT_CROSS_VALIDATED" in codes
    assert "CH24_CLEAN_ROOM_RAW_PII_EXPOSED" in codes


def test_ch24_unified_auditor_immutability_guards_and_schema_resource() -> None:
    auditor = Chapter24SpecializedVerticalsAuditor()

    empty_report = auditor.run_audit(Chapter24SpecializedVerticalsInput(ad_account_id="act_ch24_empty"))
    assert empty_report.overall_passed is True
    assert empty_report.scaling_blocked is False
    assert len(empty_report.warnings) == 1

    with pytest.raises(ValidationError):
        empty_report.overall_passed = False  # type: ignore[misc]

    with pytest.raises(ValidationError):
        LocalPosCapiInput(match_rate_pct=Decimal("NaN"))
    with pytest.raises(ValidationError):
        LocalPosCapiInput(match_rate_pct=True)  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        Chapter24SpecializedVerticalsInput(ad_account_id="   ")

    assert "24" in CHAPTER_INPUT_MODELS
    schema_res = get_chapter_schema_resource("metas://schemas/chapter/24")
    assert schema_res["chapter"] == 24
    assert schema_res["model"] == "Chapter24SpecializedVerticalsInput"
    assert "local_pos_capi" in schema_res["schema"]["properties"]


def test_ch24_router_integration_and_arch_gate(tmp_path: Path) -> None:
    diag_tool = next(t for t in METAS_TOOL_DEFINITIONS if t["name"] == "meta_hospital_diagnose")
    assert "specialized_verticals_enterprise_scaling_telemetry" in diag_tool["inputSchema"]["properties"]

    db_file = str(tmp_path / "ch24_state.sqlite3")
    router = MetaHospitalMcpRouter(meta_access_token="dummy", state_db_path=db_file)

    resp_fail = router.handle_tool_call(
        "meta_hospital_diagnose",
        {
            "ad_account_id": "act_ch24_block",
            "total_spend": "1000.00",
            "total_revenue": "4000.00",
            "total_orders": 80,
            "cogs_per_order": "12.00",
            "emq_score": "9.0",
            "dedup_rate_pct": "98.0",
            "cfs_score": "4.2",
            "specialized_verticals_enterprise_scaling_telemetry": {
                "local_pos_capi": {
                    "pii_sha256_hashed": False,
                    "action_source": "website",
                    "event_id_invoice_present": False,
                },
                "mmm_clean_room": {
                    "mmm_enabled": True,
                    "robyn_nrmse": "0.15",
                    "is_privacy_regulated_enterprise": True,
                    "data_clean_room_enrolled": False,
                    "raw_pii_shared_directly_with_meta": True,
                },
            },
        },
    )
    assert resp_fail["ok"] is True
    data = resp_fail["data"]
    ch24_out = data["chapter24_specialized_verticals_audit"]
    assert ch24_out["overall_passed"] is False
    assert ch24_out["scaling_blocked"] is True
    blockers = data["five_gate_preview"]["failed_gates"]
    assert any(
        "GATE_5_CHAPTER_BLOCKER" in b and "CH24_SPECIALIZED_VERTICALS" in b
        for b in blockers
    )
    treatments = data["queued_treatments"]
    ch24_treatments = [t for t in treatments if t["action_id"].startswith("CH24_T")]
    assert len(ch24_treatments) >= 4
    assert all(t["default_status"] == "PAUSED" for t in ch24_treatments)
    assert all(t["requires_hitl_approval"] is True for t in ch24_treatments)

    repo_root = Path(__file__).resolve().parents[2]
    src_root = repo_root / "src" / "cortexa"
    gate = ArchitectureAndAntiGamingGate(src_root)
    ch24_path = src_root / "session" / "chapter24_specialized_verticals_enterprise_scaling_auditor.py"
    violations = gate.audit_source_text(
        ch24_path.read_text(encoding="utf-8"),
        virtual_rel_path="session/chapter24_specialized_verticals_enterprise_scaling_auditor.py",
        check_mock=True,
    )
    assert violations == [], f"Arch gate violations: {violations}"
    test_violations = gate.audit_source_text(
        Path(__file__).read_text(encoding="utf-8"),
        virtual_rel_path="tests/integration/test_chapter24_specialized_verticals_enterprise_scaling_auditor.py",
        check_mock=True,
    )
    assert test_violations == [], f"Test arch gate violations: {test_violations}"


def test_ch24_web_gemini_review_bug_fixes() -> None:
    auditor = Chapter24SpecializedVerticalsAuditor()

    # 1. Unrounded Decimal comparison: 0.098 < 0.10 must pass without premature _q2 rounding to 0.10
    robyn_edge = auditor.audit_mmm_clean_room(
        MmmCleanRoomInput(
            mmm_enabled=True,
            historical_weeks=104,
            mmm_columns=(
                "date",
                "net_revenue",
                "meta_spend",
                "meta_impressions",
                "google_spend",
                "tiktok_spend",
                "organic_promo_flag",
            ),
            robyn_nrmse=Decimal("0.0980"),
            robyn_decomp_rssd=Decimal("0.0960"),
            budget_allocator_cross_validated_30d_mer=True,
        )
    )
    assert robyn_edge.passed is True
    assert robyn_edge.scaling_blocked is False
    assert robyn_edge.missing_mmm_columns == ()

    # 2. Raw PII exposed blocked even when is_privacy_regulated_enterprise=False
    pii_leak = auditor.audit_mmm_clean_room(
        MmmCleanRoomInput(
            mmm_enabled=False,
            mmm_columns=(),
            is_privacy_regulated_enterprise=False,
            raw_pii_shared_directly_with_meta=True,
        )
    )
    assert pii_leak.passed is False
    assert pii_leak.scaling_blocked is True
    assert pii_leak.missing_mmm_columns == ()
    assert any(f.startswith("CH24_CLEAN_ROOM_RAW_PII_EXPOSED:") for f in pii_leak.findings)

    # 3. Mismatched vertical catalog schema caught via allowlist
    mismatched_cat = auditor.audit_specialized_catalog(
        SpecializedCatalogInput(
            vertical_type="REAL_ESTATE",
            catalog_schema_type="TRAVEL",
            feed_columns=(
                "home_listing_id",
                "name",
                "availability",
                "address",
                "latitude",
                "longitude",
                "price",
                "num_beds",
                "num_baths",
                "property_type",
            ),
            pixel_content_type="home_listing",
            special_ad_category="HOUSING",
        )
    )
    assert mismatched_cat.passed is False
    assert mismatched_cat.scaling_blocked is True

    # 4. Zero frequency cap flagged
    zero_freq = auditor.audit_paid_retention_funnel(
        PaidRetentionFunnelInput(frequency_cap_7d=Decimal("0"))
    )
    assert zero_freq.passed is False

    # 5. audit() alias parity
    rep = auditor.audit(Chapter24SpecializedVerticalsInput(ad_account_id="act_ch24_alias"))
    assert rep.overall_passed is True

    # 6. Adversarial fail-closed probes (24.1–24.6)
    r_pos = auditor.run_audit(
        Chapter24SpecializedVerticalsInput(
            ad_account_id="act_315927032853094",
            local_pos_capi=LocalPosCapiInput(
                upload_delay_hours=48,
                match_rate_pct=Decimal("69.995"),
            ),
        )
    )
    assert r_pos.overall_passed is False
    assert r_pos.scaling_blocked is True
    assert r_pos.local_pos_capi is not None
    assert "69.99%" in "\n".join(r_pos.local_pos_capi.findings)

    r_cpas = auditor.run_audit(
        Chapter24SpecializedVerticalsInput(
            ad_account_id="act_315927032853094",
            collaborative_ads_cpas=CollaborativeAdsCpasInput(
                sells_on_third_party_marketplace=True,
                in_stock_sku_count=0,
                purchase_roas_recorded=False,
            ),
        )
    )
    assert r_cpas.scaling_blocked is True

    r_travel = auditor.run_audit(
        Chapter24SpecializedVerticalsInput(
            ad_account_id="act_315927032853094",
            specialized_catalog=SpecializedCatalogInput(
                vertical_type="TRAVEL",
                catalog_schema_type="TRAVEL",
                pixel_content_type="hotel",
                has_checkin_checkout_dates=False,
                commerce_manager_red_errors=4,
            ),
        )
    )
    assert r_travel.scaling_blocked is True

    r_b2b = auditor.run_audit(
        Chapter24SpecializedVerticalsInput(
            ad_account_id="act_315927032853094",
            b2b_abm_bridging=B2bAbmBridgingInput(
                annual_contract_value_usd=Decimal("3000.00"),
                broad_targeting_without_abm_or_bridge=False,
                personal_email_phone_enriched=True,
                seed_match_rate_pct=Decimal("64.995"),
                utm_bridge_audience_active=False,
            ),
        )
    )
    assert r_b2b.scaling_blocked is True
    assert r_b2b.b2b_abm_bridging is not None
    assert "64.99%" in "\n".join(r_b2b.b2b_abm_bridging.findings)

    r_ret = auditor.run_audit(
        Chapter24SpecializedVerticalsInput(
            ad_account_id="act_315927032853094",
            paid_retention_funnel=PaidRetentionFunnelInput(
                cohort1_uses_hard_sales_pitch=True,
                frequency_cap_7d=Decimal("5.50"),
            ),
        )
    )
    assert r_ret.scaling_blocked is True

    r_mmm = auditor.run_audit(
        Chapter24SpecializedVerticalsInput(
            ad_account_id="act_315927032853094",
            mmm_clean_room=MmmCleanRoomInput(
                mmm_enabled=True,
                historical_weeks=52,
                is_privacy_regulated_enterprise=True,
                data_clean_room_enrolled=False,
                raw_pii_shared_directly_with_meta=True,
            ),
        )
    )
    assert r_mmm.scaling_blocked is True
    assert r_mmm.mmm_clean_room is not None
    mmm_codes = {f.split(":", 1)[0] for f in r_mmm.mmm_clean_room.findings}
    assert "CH24_CLEAN_ROOM_RAW_PII_EXPOSED" in mmm_codes
    assert "CH24_CLEAN_ROOM_NOT_ENROLLED" in mmm_codes
    assert "CH24_MMM_INSUFFICIENT_HISTORICAL_WEEKS" in mmm_codes

