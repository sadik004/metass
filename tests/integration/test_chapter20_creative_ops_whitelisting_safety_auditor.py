"""Integration tests for Chapter 20: Creative Ops, Creator Whitelisting, Exclusion Hygiene & Brand Safety."""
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
from cortexa.session.chapter20_creative_ops_whitelisting_safety_auditor import (
    AudienceExclusionHygieneInput,
    Chapter20CreativeOpsWhitelistingSafetyAuditor,
    Chapter20CreativeOpsWhitelistingSafetyInput,
    CommentModerationInput,
    ModularCreativeMatrixInput,
    PartnershipAdsInput,
    PlacementBrandSafetyInput,
    PostIdStackingInput,
)


def test_ch20_1_modular_creative_production_matrix() -> None:
    auditor = Chapter20CreativeOpsWhitelistingSafetyAuditor()

    healthy = auditor.audit_modular_creative_matrix(ModularCreativeMatrixInput())
    assert healthy.passed is True
    assert healthy.expected_combinations == 12
    assert healthy.matrix_compliant is True

    bad = auditor.audit_modular_creative_matrix(
        ModularCreativeMatrixInput(
            hooks_count=2,
            bodies_count=2,
            ctas_count=1,
            exported_combinations_count=3,
            naming_convention_compliant=False,
            sandbox_hook_isolated_first=False,
            best_hook_rate_pct=Decimal("24.00"),
        )
    )
    assert bad.passed is False
    assert bad.expected_combinations == 4
    joined = "\n".join(bad.findings)
    assert "CH20_MODULAR_MATRIX_INCOMPLETE" in joined
    assert "CH20_MODULAR_COMBINATIONS_UNDER_EXPORTED" in joined
    assert "CH20_MODULAR_NAMING_NON_COMPLIANT" in joined
    assert "CH20_SANDBOX_HOOK_NOT_ISOLATED" in joined
    assert "CH20_HOOK_RATE_BELOW_30PCT" in joined


def test_ch20_2_partnership_ads_creator_whitelisting() -> None:
    auditor = Chapter20CreativeOpsWhitelistingSafetyAuditor()

    healthy = auditor.audit_partnership_ads(PartnershipAdsInput())
    assert healthy.passed is True
    assert healthy.cpa_reduction_pct == Decimal("30.00")
    assert healthy.ctr_lift_pct == Decimal("62.50")

    bad_auth = auditor.audit_partnership_ads(
        PartnershipAdsInput(
            authorization_method="none",
            ad_code_or_permission_verified=False,
            paid_partnership_label_visible=False,
            brand_page_cpa=Decimal("20.00"),
            creator_profile_cpa=Decimal("18.00"),
        )
    )
    assert bad_auth.passed is False
    joined = "\n".join(bad_auth.findings)
    assert "CH20_PARTNERSHIP_AUTH_MISSING" in joined
    assert "CH20_PAID_PARTNERSHIP_LABEL_MISSING" in joined
    assert "CH20_PARTNERSHIP_CPA_LIFT_BELOW_20PCT" in joined

    disabled = auditor.audit_partnership_ads(
        PartnershipAdsInput(partnership_ads_enabled=False)
    )
    assert disabled.passed is False
    assert "CH20_PARTNERSHIP_ADS_DISABLED" in "\n".join(disabled.findings)


def test_ch20_3_post_id_stacking_and_flexible_conflict() -> None:
    auditor = Chapter20CreativeOpsWhitelistingSafetyAuditor()

    healthy = auditor.audit_post_id_stacking(PostIdStackingInput())
    assert healthy.passed is True
    assert healthy.total_preserved_engagement == 1285
    assert healthy.stacking_compatible is True

    bad = auditor.audit_post_id_stacking(
        PostIdStackingInput(
            use_existing_post_enabled=False,
            post_id="   ",
            flexible_ad_enabled=True,
            engagement_accumulating_across_campaigns=False,
        )
    )
    assert bad.passed is False
    assert bad.stacking_compatible is False
    joined = "\n".join(bad.findings)
    assert "CH20_POST_ID_STACKING_MISSING" in joined
    assert "CH20_POST_ID_FLEXIBLE_OR_MULTIPLACEMENT_CONFLICT" in joined
    assert "CH20_SOCIAL_PROOF_NOT_ACCUMULATING" in joined


def test_ch20_4_comment_moderation_and_toxicity_defense() -> None:
    auditor = Chapter20CreativeOpsWhitelistingSafetyAuditor()

    healthy = auditor.audit_comment_moderation(CommentModerationInput())
    assert healthy.passed is True
    assert healthy.missing_required_keywords == ()
    assert healthy.overblocked_generic_keywords == ()

    bad = auditor.audit_comment_moderation(
        CommentModerationInput(
            configured_blocklist_keywords=("scam", "price", "dam"),
            profanity_filter_level="off",
            block_links_enabled=False,
            troll_action_policy="delete",
            polite_reply_for_genuine_complaints=False,
            daily_inbox_audit_active=False,
            unmoderated_toxic_comments_count=4,
        )
    )
    assert bad.passed is False
    assert bad.overblocked_generic_keywords == ("dam", "price")
    assert len(bad.missing_required_keywords) > 0
    joined = "\n".join(bad.findings)
    assert "CH20_OVERBLOCKED_GENERIC_KEYWORD" in joined
    assert "CH20_MODERATION_KEYWORDS_INCOMPLETE" in joined
    assert "CH20_PROFANITY_FILTER_OFF" in joined
    assert "CH20_COMMENT_LINK_BLOCKING_DISABLED" in joined
    assert "CH20_TROLL_POLICY_NOT_HIDE" in joined
    assert "CH20_GENUINE_COMPLAINT_REPLY_MISSING" in joined
    assert "CH20_DAILY_INBOX_AUDIT_INACTIVE" in joined
    assert "CH20_UNMODERATED_TOXIC_COMMENTS" in joined


def test_ch20_5_audience_exclusion_hygiene_and_asc_cap() -> None:
    auditor = Chapter20CreativeOpsWhitelistingSafetyAuditor()

    healthy_onetime = auditor.audit_audience_exclusion_hygiene(
        AudienceExclusionHygieneInput()
    )
    assert healthy_onetime.passed is True

    healthy_repeat = auditor.audit_audience_exclusion_hygiene(
        AudienceExclusionHygieneInput(
            product_repurchase_type="repeatable",
            asc_existing_customer_budget_cap_pct=Decimal("15.00"),
            asc_new_audience_spend_share_pct=Decimal("85.00"),
        )
    )
    assert healthy_repeat.passed is True

    bad_onetime = auditor.audit_audience_exclusion_hygiene(
        AudienceExclusionHygieneInput(
            audience_segments_mapped=False,
            product_repurchase_type="one_time",
            asc_existing_customer_budget_cap_pct=Decimal("12.00"),
            manual_cold_excludes_180d_purchasers=False,
            asc_new_audience_spend_share_pct=Decimal("68.00"),
            days_since_customer_list_refresh=45,
        )
    )
    assert bad_onetime.passed is False
    joined = "\n".join(bad_onetime.findings)
    assert "CH20_AUDIENCE_SEGMENTS_NOT_MAPPED" in joined
    assert "CH20_ASC_EXISTING_CAP_TOO_HIGH_ONETIME" in joined
    assert "CH20_MANUAL_COLD_EXCLUSIONS_MISSING" in joined
    assert "CH20_NEW_AUDIENCE_SHARE_BELOW_80PCT" in joined
    assert "CH20_CUSTOMER_LIST_STALE_OVER_30D" in joined

    bad_repeat_low = auditor.audit_audience_exclusion_hygiene(
        AudienceExclusionHygieneInput(
            product_repurchase_type="repeatable",
            asc_existing_customer_budget_cap_pct=Decimal("5.00"),
        )
    )
    assert bad_repeat_low.passed is False
    assert "CH20_ASC_EXISTING_CAP_BELOW_10PCT_REPEATABLE" in "\n".join(
        bad_repeat_low.findings
    )


def test_ch20_6_placement_brand_safety_and_bot_click_blocklist() -> None:
    auditor = Chapter20CreativeOpsWhitelistingSafetyAuditor()

    healthy = auditor.audit_placement_brand_safety(PlacementBrandSafetyInput())
    assert healthy.passed is True
    assert healthy.bot_click_bleed_detected is False

    bad = auditor.audit_placement_brand_safety(
        PlacementBrandSafetyInput(
            inventory_filter="expanded",
            publisher_report_reviewed=False,
            publisher_blocklist_applied=False,
            blocked_domains_or_apps_count=0,
            traffic_leads_audience_network_excluded=False,
            audience_network_cpc_usd=Decimal("0.02"),
            audience_network_bounce_rate_pct=Decimal("95.00"),
            audience_network_spend_share_pct=Decimal("22.00"),
            audience_network_purchases=0,
        )
    )
    assert bad.passed is False
    assert bad.bot_click_bleed_detected is True
    joined = "\n".join(bad.findings)
    assert "CH20_INVENTORY_FILTER_EXPANDED" in joined
    assert "CH20_PUBLISHER_REPORT_NOT_REVIEWED" in joined
    assert "CH20_PUBLISHER_BLOCKLIST_MISSING" in joined
    assert "CH20_TRAFFIC_LEADS_AUDIENCE_NETWORK_ENABLED" in joined
    assert "CH20_AUDIENCE_NETWORK_BOT_CLICK_BLEED" in joined


def test_ch20_mcp_router_schema_and_end_to_end_wiring(tmp_path: Path) -> None:
    schema_res = get_chapter_schema_resource("metas://schemas/chapter/20")
    assert schema_res["chapter"] == 20
    assert schema_res["model"] == "Chapter20CreativeOpsWhitelistingSafetyInput"
    assert "modular_creative_matrix" in schema_res["schema"]["properties"]
    assert "creative_ops_whitelisting_safety_telemetry" in (
        METAS_TOOL_DEFINITIONS[0]["inputSchema"]["properties"]
    )

    index_res = get_chapter_schema_resource("metas://schemas/chapter/index")
    assert index_res["chapters"]["20"] == "metas://schemas/chapter/20"

    router = MetaHospitalMcpRouter(state_db_path=tmp_path / "ch20_test.db")
    base_args = {
        "ad_account_id": "act_ch20_test",
        "total_spend": "1000.00",
        "total_revenue": "3500.00",
        "total_orders": 50,
        "cogs_per_order": "25.00",
        "shipping_and_fees_per_order": "5.00",
        "emq_score": "9.0",
        "dedup_rate_pct": "97.0",
        "cfs_score": "4.3",
        "max_buc_pct": "10.0",
    }

    res_fail = router.handle_tool_call(
        "meta_hospital_diagnose",
        {
            **base_args,
            "creative_ops_whitelisting_safety_telemetry": {
                "placement_brand_safety": {
                    "inventory_filter": "expanded",
                    "publisher_blocklist_applied": False,
                    "blocked_domains_or_apps_count": 0,
                },
            },
        },
    )
    assert res_fail["ok"] is True
    data = res_fail["data"]
    ch20_out = data["chapter20_creative_ops_whitelisting_safety_audit"]
    assert ch20_out["overall_passed"] is False
    assert ch20_out["scaling_blocked"] is True

    blockers = data["five_gate_preview"]["failed_gates"]
    assert any(
        "GATE_5_CHAPTER_BLOCKER" in g and "CH20_CREATIVE_OPS_SAFETY" in g
        for g in blockers
    )

    treatments = data["queued_treatments"]
    assert any(t["action_id"].startswith("CH20_T") for t in treatments)
    assert all(t["default_status"] == "PAUSED" for t in treatments)

    res_pass = router.handle_tool_call(
        "meta_hospital_diagnose",
        {
            **base_args,
            "creative_ops_whitelisting_safety_telemetry": {
                "modular_creative_matrix": {},
                "partnership_ads": {},
                "post_id_stacking": {},
                "comment_moderation": {},
                "audience_exclusion_hygiene": {},
                "placement_brand_safety": {},
            },
        },
    )
    assert res_pass["ok"] is True
    assert (
        res_pass["data"]["chapter20_creative_ops_whitelisting_safety_audit"]["overall_passed"]
        is True
    )
    assert (
        res_pass["data"]["chapter20_creative_ops_whitelisting_safety_audit"]["scaling_blocked"]
        is False
    )


def test_ch20_edge_cases_inf_nan_and_arch_gate() -> None:
    auditor = Chapter20CreativeOpsWhitelistingSafetyAuditor()

    for bad in ("NaN", "Infinity", "-Infinity"):
        with pytest.raises(ValidationError):
            ModularCreativeMatrixInput(best_hook_rate_pct=bad)  # type: ignore[arg-type]
        with pytest.raises(ValidationError):
            PartnershipAdsInput(brand_page_cpa=bad)  # type: ignore[arg-type]
        with pytest.raises(ValidationError):
            AudienceExclusionHygieneInput(asc_new_audience_spend_share_pct=bad)  # type: ignore[arg-type]
        with pytest.raises(ValidationError):
            PlacementBrandSafetyInput(audience_network_cpc_usd=bad)  # type: ignore[arg-type]

    # Empty input must emit warning and not block scaling
    empty_report = auditor.run_audit(
        Chapter20CreativeOpsWhitelistingSafetyInput(ad_account_id="act_empty")
    )
    assert empty_report.overall_passed is True
    assert empty_report.scaling_blocked is False
    assert len(empty_report.warnings) == 1

    # Web Gemini review fixes:
    # 1. NFD Bangla normalization + "দাম" in over-block guard
    import unicodedata

    nfd_keywords = tuple(
        unicodedata.normalize("NFD", k) for k in CommentModerationInput().configured_blocklist_keywords
    )
    nfd_ok = auditor.audit_comment_moderation(
        CommentModerationInput(configured_blocklist_keywords=nfd_keywords)
    )
    assert nfd_ok.passed is True
    assert nfd_ok.missing_required_keywords == ()

    bangla_overblock = auditor.audit_comment_moderation(
        CommentModerationInput(
            configured_blocklist_keywords=(
                *CommentModerationInput().configured_blocklist_keywords,
                "দাম",
            )
        )
    )
    assert bangla_overblock.passed is False
    assert "দাম" in bangla_overblock.overblocked_generic_keywords

    # 2. Zero Audience Network spend share must not falsely trigger bot_bleed
    zero_an_spend = auditor.audit_placement_brand_safety(
        PlacementBrandSafetyInput(
            audience_network_spend_share_pct=Decimal("0.00"),
            audience_network_bounce_rate_pct=Decimal("95.00"),
            audience_network_purchases=0,
        )
    )
    assert zero_an_spend.passed is True
    assert zero_an_spend.bot_click_bleed_detected is False

    # 3. Partnership disabled -> quantized 0.00 lift; zero brand CTR -> quantized 0.00
    disabled_partner = auditor.audit_partnership_ads(
        PartnershipAdsInput(partnership_ads_enabled=False)
    )
    assert str(disabled_partner.cpa_reduction_pct) == "0.00"
    assert str(disabled_partner.ctr_lift_pct) == "0.00"

    zero_ctr_partner = auditor.audit_partnership_ads(
        PartnershipAdsInput(brand_page_ctr_pct=Decimal("0"))
    )
    assert str(zero_ctr_partner.ctr_lift_pct) == "0.00"

    # 4. Non-numeric Post ID rejected; Flexible Ad conflict blocks scaling
    bad_post_id = auditor.audit_post_id_stacking(
        PostIdStackingInput(post_id="not_a_numeric_id")
    )
    assert bad_post_id.passed is False
    assert bad_post_id.post_id_present is False
    assert "CH20_POST_ID_STACKING_MISSING" in "\n".join(bad_post_id.findings)

    flex_conflict = auditor.run_audit(
        Chapter20CreativeOpsWhitelistingSafetyInput(
            ad_account_id="act_315927032853094",
            post_id_stacking=PostIdStackingInput(flexible_ad_enabled=True),
        )
    )
    assert flex_conflict.overall_passed is False
    assert flex_conflict.scaling_blocked is True
    assert "CH20_POST_ID_FLEXIBLE_OR_MULTIPLACEMENT_CONFLICT" in "\n".join(
        flex_conflict.priority_fix_plan
    )

    repo_root = Path(__file__).resolve().parents[2]
    src_root = repo_root / "src" / "cortexa"
    gate = ArchitectureAndAntiGamingGate(src_root)

    mod_path = src_root / "session" / "chapter20_creative_ops_whitelisting_safety_auditor.py"
    violations = gate.audit_source_text(
        mod_path.read_text(encoding="utf-8"),
        virtual_rel_path="session/chapter20_creative_ops_whitelisting_safety_auditor.py",
        check_mock=True,
    )
    assert violations == [], f"arch_gate violations in chapter20 auditor: {violations}"

    test_violations = gate.audit_source_text(
        Path(__file__).read_text(encoding="utf-8"),
        virtual_rel_path="tests/integration/test_chapter20_creative_ops_whitelisting_safety_auditor.py",
        check_mock=True,
    )
    assert test_violations == [], f"arch_gate violations in chapter20 test: {test_violations}"
