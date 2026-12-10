"""Integration tests for Chapter 22: Peak Season, Multi-Market Scaling, Marketing API & Crisis Playbook."""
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
from cortexa.session.chapter22_peak_season_multimarket_api_auditor import (
    AdSetMarketGroupInput,
    Chapter22PeakSeasonMultimarketApiAuditor,
    Chapter22PeakSeasonMultimarketApiInput,
    EmergencyCrisisPlaybookInput,
    MarketingApiAutomationInput,
    MultiMarketScalingInput,
    PeakSeasonEngineeringInput,
)


def test_ch22_1_peak_season_budget_scheduling_and_cap_headroom() -> None:
    auditor = Chapter22PeakSeasonMultimarketApiAuditor()

    healthy = auditor.audit_peak_season(
        PeakSeasonEngineeringInput(
            is_peak_window_active_or_upcoming=True,
            days_until_peak_start=14,
            t14_retargeting_ramp_pct=Decimal("25.00"),
            sale_ads_preapproved_paused=True,
            hours_before_sale_verified=48,
            budget_scheduling_configured=True,
            manual_sale_night_budget_spike_pct=Decimal("0.00"),
            uses_bid_or_cost_cap=True,
            cap_headroom_relaxation_pct=Decimal("20.00"),
            pacing_inventory_check_interval_hours=4,
        )
    )
    assert healthy.passed is True
    assert healthy.learning_reset_protected is True
    assert healthy.preflight_ready_48h is True
    assert healthy.cap_headroom_calibrated is True
    assert healthy.findings == ()

    broken = auditor.audit_peak_season(
        PeakSeasonEngineeringInput(
            is_peak_window_active_or_upcoming=True,
            days_until_peak_start=15,
            t14_retargeting_ramp_pct=Decimal("10.00"),
            sale_ads_preapproved_paused=False,
            hours_before_sale_verified=12,
            budget_scheduling_configured=False,
            manual_sale_night_budget_spike_pct=Decimal("300.00"),
            uses_bid_or_cost_cap=True,
            cap_headroom_relaxation_pct=Decimal("5.00"),
            pacing_inventory_check_interval_hours=12,
        )
    )
    assert broken.passed is False
    assert broken.learning_reset_protected is False
    assert broken.preflight_ready_48h is False
    assert broken.cap_headroom_calibrated is False
    joined = "\n".join(broken.findings)
    assert "CH22_PEAK_SUDDEN_BUDGET_SPIKE_LEARNING_RESET" in joined
    assert "CH22_PEAK_BUDGET_SCHEDULING_MISSING" in joined
    assert "CH22_PEAK_T14_RAMP_OUT_OF_BAND" in joined
    assert "CH22_PEAK_ADS_NOT_PREAPPROVED_48H" in joined
    assert "CH22_PEAK_BID_CAP_NOT_RELAXED" in joined
    assert "CH22_PEAK_PACING_MONITORING_STALE" in joined

    inactive = auditor.audit_peak_season(
        PeakSeasonEngineeringInput(is_peak_window_active_or_upcoming=False)
    )
    assert inactive.passed is True


def test_ch22_2_multimarket_cpm_tier_isolation_and_localization() -> None:
    auditor = Chapter22PeakSeasonMultimarketApiAuditor()

    clean = auditor.audit_multi_market(
        MultiMarketScalingInput(
            adset_groups=(
                AdSetMarketGroupInput(
                    adset_name="US_Standalone",
                    countries=("US",),
                    top_country_spend_share_pct=Decimal("100.00"),
                ),
                AdSetMarketGroupInput(
                    adset_name="Tier1B_English",
                    countries=("GB", "CA", "AU", "NZ"),
                    top_country_spend_share_pct=Decimal("42.00"),
                ),
                AdSetMarketGroupInput(
                    adset_name="Tier3_SEA_SA",
                    countries=("BD", "IN", "PK"),
                    top_country_spend_share_pct=Decimal("48.00"),
                ),
            ),
            multi_language_markets_active=True,
            multi_language_dynamic_ads_enabled=True,
            language_preview_text_truncated=False,
            localized_currency_vat_enabled=True,
            capi_currency_value_matched=True,
        )
    )
    assert clean.passed is True
    assert clean.tier_isolation_clean is True
    assert clean.localization_compliant is True
    assert clean.adset_tiers_detected["US_Standalone"] == ("TIER_1A",)
    assert clean.adset_tiers_detected["Tier1B_English"] == ("TIER_1B",)
    assert clean.adset_tiers_detected["Tier3_SEA_SA"] == ("TIER_3",)

    mixed = auditor.audit_multi_market(
        MultiMarketScalingInput(
            adset_groups=(
                AdSetMarketGroupInput(
                    adset_name="USA_Plus_India",
                    countries=("US", "IN"),
                    top_country_spend_share_pct=Decimal("95.00"),
                ),
                AdSetMarketGroupInput(
                    adset_name="UK_Plus_BD",
                    countries=("UK", "BD"),
                    top_country_spend_share_pct=Decimal("88.00"),
                ),
            ),
            multi_language_markets_active=True,
            multi_language_dynamic_ads_enabled=False,
            language_preview_text_truncated=True,
            localized_currency_vat_enabled=False,
            capi_currency_value_matched=False,
        )
    )
    assert mixed.passed is False
    assert mixed.tier_isolation_clean is False
    assert mixed.localization_compliant is False
    joined = "\n".join(mixed.findings)
    assert "CH22_MULTIMARKET_USA_NOT_STANDALONE" in joined
    assert "CH22_MULTIMARKET_TIER_MIXED_IN_ADSET" in joined
    assert "CH22_MULTIMARKET_SPEND_SKEW_DOMINANCE" in joined
    assert "CH22_MULTIMARKET_DYNAMIC_LANGUAGE_DISABLED" in joined
    assert "CH22_MULTIMARKET_LANGUAGE_TEXT_TRUNCATED" in joined
    assert "CH22_MULTIMARKET_LOCALIZED_CURRENCY_VAT_MISSING" in joined
    assert "CH22_MULTIMARKET_CAPI_CURRENCY_MISMATCH" in joined


def test_ch22_3_marketing_api_automation_and_decimal_kpis() -> None:
    auditor = Chapter22PeakSeasonMultimarketApiAuditor()

    healthy = auditor.audit_marketing_api_automation(
        MarketingApiAutomationInput(
            monthly_spend_usd=Decimal("35000.00"),
            system_user_token_configured=True,
            token_never_expires=True,
            token_has_ads_read=True,
            token_has_ads_management=True,
            inventory_auto_pause_workflow_active=True,
            low_inventory_active_ads_count=0,
            hourly_live_mer_slack_alert_active=True,
            daily_hook_hold_sheet_report_active=True,
            api_poll_interval_minutes=45,
            today_meta_spend_usd=Decimal("1000.00"),
            today_shopify_sales_usd=Decimal("3500.00"),
            video_impressions=10000,
            video_3_sec_views=3200,
            video_thruplay_views=960,
        )
    )
    assert healthy.passed is True
    assert healthy.automation_required_for_spend is True
    assert healthy.token_governance_valid is True
    assert healthy.workflows_complete is True
    assert healthy.live_mer == Decimal("3.50")
    assert healthy.hook_rate_pct == Decimal("32.00")
    assert healthy.hold_rate_pct == Decimal("30.00")

    failing = auditor.audit_marketing_api_automation(
        MarketingApiAutomationInput(
            monthly_spend_usd=Decimal("22000.00"),
            system_user_token_configured=False,
            token_never_expires=False,
            token_has_ads_read=True,
            token_has_ads_management=False,
            inventory_auto_pause_workflow_active=False,
            low_inventory_active_ads_count=3,
            hourly_live_mer_slack_alert_active=False,
            daily_hook_hold_sheet_report_active=False,
            api_poll_interval_minutes=5,
        )
    )
    assert failing.passed is False
    assert failing.token_governance_valid is False
    assert failing.workflows_complete is False
    joined = "\n".join(failing.findings)
    assert "CH22_API_SYSTEM_USER_TOKEN_MISSING" in joined
    assert "CH22_API_REQUIRED_SCOPES_MISSING" in joined
    assert "CH22_API_INVENTORY_AUTOPAUSE_MISSING" in joined
    assert "CH22_API_LOW_INVENTORY_ADS_STILL_ACTIVE" in joined
    assert "CH22_API_LIVE_MER_ALERT_MISSING" in joined
    assert "CH22_API_HOOK_HOLD_REPORT_MISSING" in joined
    assert "CH22_API_RATE_LIMIT_POLL_TOO_FAST" in joined


def test_ch22_4_emergency_crisis_playbook_triage_and_postmortem() -> None:
    auditor = Chapter22PeakSeasonMultimarketApiAuditor()

    none_res = auditor.audit_emergency_crisis(EmergencyCrisisPlaybookInput(crisis_type="NONE"))
    assert none_res.passed is True

    broken_checkout = auditor.audit_emergency_crisis(
        EmergencyCrisisPlaybookInput(
            crisis_type="SPEND_NO_SALES",
            checkout_broken_on_mobile_test=True,
            all_ads_paused_during_outage=False,
            hours_since_crisis_resolved=25,
            post_mortem_5line_written=False,
            new_automated_guardrail_added=False,
        )
    )
    assert broken_checkout.passed is False
    assert broken_checkout.triage_complete is False
    assert broken_checkout.post_mortem_compliant is False
    joined_1 = "\n".join(broken_checkout.findings)
    assert "CH22_CRISIS_SITE_BROKEN_ADS_STILL_ACTIVE" in joined_1
    assert "CH22_CRISIS_POST_MORTEM_GUARDRAIL_MISSING" in joined_1

    cpm_spike = auditor.audit_emergency_crisis(
        EmergencyCrisisPlaybookInput(
            crisis_type="CPM_3X_SPIKE",
            cpm_spike_multiplier=Decimal("3.10"),
            auction_competition_increase_pct=Decimal("25.00"),
            cost_cap_applied_on_recovery=False,
            toxic_comments_hidden=False,
            overlapping_adsets_consolidated=False,
        )
    )
    assert cpm_spike.passed is False
    joined_2 = "\n".join(cpm_spike.findings)
    assert "CH22_CRISIS_UNRESOLVED_ACTIVE_BLEED" in joined_2
    assert "CH22_CRISIS_TOXIC_COMMENTS_UNHIDDEN" in joined_2
    assert "CH22_CRISIS_OVERLAPPING_ADSETS_ACTIVE" in joined_2

    domain_flag = auditor.audit_emergency_crisis(
        EmergencyCrisisPlaybookInput(
            crisis_type="DOMAIN_OR_PIXEL_FLAG",
            flagged_url_ads_paused=False,
            sensitive_health_or_personal_attr_removed=False,
            clean_domain_and_backup_pixel_ready=False,
            support_case_id_opened=False,
        )
    )
    assert domain_flag.passed is False
    joined_3 = "\n".join(domain_flag.findings)
    assert "CH22_CRISIS_FLAGGED_URL_ADS_ACTIVE" in joined_3
    assert "CH22_CRISIS_SENSITIVE_URL_PARAMS_PRESENT" in joined_3
    assert "CH22_CRISIS_RECOVERY_LAUNCH_INCOMPLETE" in joined_3


def test_ch22_unified_auditor_immutability_nan_guard_and_schema_resource() -> None:
    auditor = Chapter22PeakSeasonMultimarketApiAuditor()

    empty_rep = auditor.run_audit(Chapter22PeakSeasonMultimarketApiInput(ad_account_id="act_22_empty"))
    assert empty_rep.overall_passed is True
    assert empty_rep.scaling_blocked is False
    assert len(empty_rep.warnings) == 1

    with pytest.raises(ValidationError):
        PeakSeasonEngineeringInput(t14_retargeting_ramp_pct=Decimal("NaN"))

    with pytest.raises(ValidationError):
        empty_rep.overall_passed = False  # type: ignore[misc]

    schema_res = get_chapter_schema_resource("metas://schemas/chapter/22")
    assert schema_res["chapter"] == 22
    assert schema_res["model"] == "Chapter22PeakSeasonMultimarketApiInput"
    assert "peak_season" in schema_res["schema"]["properties"]


def test_ch22_router_integration_and_arch_gate(tmp_path: Path) -> None:
    diag_tool = next(t for t in METAS_TOOL_DEFINITIONS if t["name"] == "meta_hospital_diagnose")
    assert "peak_season_multimarket_api_telemetry" in diag_tool["inputSchema"]["properties"]

    db_file = str(tmp_path / "ch22_state.sqlite3")
    router = MetaHospitalMcpRouter(meta_access_token="dummy", state_db_path=db_file)

    resp_fail = router.handle_tool_call(
        "meta_hospital_diagnose",
        {
            "ad_account_id": "act_ch22_block",
            "total_spend": "1000.00",
            "total_revenue": "4000.00",
            "total_orders": 80,
            "cogs_per_order": "12.00",
            "emq_score": "9.0",
            "dedup_rate_pct": "98.0",
            "cfs_score": "4.2",
            "peak_season_multimarket_api_telemetry": {
                "peak_season": {
                    "is_peak_window_active_or_upcoming": True,
                    "budget_scheduling_configured": False,
                    "manual_sale_night_budget_spike_pct": "200.00",
                },
                "multi_market": {
                    "adset_groups": [
                        {
                            "adset_name": "Mixed_US_BD",
                            "countries": ["US", "BD"],
                            "top_country_spend_share_pct": "92.00",
                        }
                    ]
                },
            },
        },
    )
    assert resp_fail["ok"] is True
    data = resp_fail["data"]
    ch22_out = data["chapter22_peak_season_multimarket_api_audit"]
    assert ch22_out["overall_passed"] is False
    assert ch22_out["scaling_blocked"] is True
    blockers = data["five_gate_preview"]["failed_gates"]
    assert any(
        "GATE_5_CHAPTER_BLOCKER" in b and "CH22_PEAK_MULTIMARKET_API_CRISIS" in b
        for b in blockers
    )
    treatments = data["queued_treatments"]
    ch22_treatments = [t for t in treatments if t["action_id"].startswith("CH22_T")]
    assert len(ch22_treatments) >= 2
    assert all(t["default_status"] == "PAUSED" for t in ch22_treatments)
    assert all(t["requires_hitl_approval"] is True for t in ch22_treatments)

    # Verify Architecture & Anti-Gaming Gate on Chapter 22 module and test file
    repo_root = Path(__file__).resolve().parents[2]
    src_root = repo_root / "src" / "cortexa"
    gate = ArchitectureAndAntiGamingGate(src_root)
    ch22_path = src_root / "session" / "chapter22_peak_season_multimarket_api_auditor.py"
    violations = gate.audit_source_text(
        ch22_path.read_text(encoding="utf-8"),
        virtual_rel_path="session/chapter22_peak_season_multimarket_api_auditor.py",
        check_mock=True,
    )
    assert violations == [], f"Arch gate violations: {violations}"
    test_violations = gate.audit_source_text(
        Path(__file__).read_text(encoding="utf-8"),
        virtual_rel_path="tests/integration/test_chapter22_peak_season_multimarket_api_auditor.py",
        check_mock=True,
    )
    assert test_violations == [], f"Arch gate violations in test: {test_violations}"


def test_ch22_web_gemini_review_bug_fixes() -> None:
    auditor = Chapter22PeakSeasonMultimarketApiAuditor()

    # 1. Zero denominators return Decimal("0.00"); <$20k/mo does not require enterprise token;
    #    and video_3_sec_views > video_impressions triggers CH22_API_VIDEO_METRIC_ANOMALY.
    low_spend_clean = auditor.audit_marketing_api_automation(
        MarketingApiAutomationInput(
            monthly_spend_usd=Decimal("3000.00"),
            system_user_token_configured=False,
            token_never_expires=False,
            inventory_auto_pause_workflow_active=False,
            hourly_live_mer_slack_alert_active=False,
            daily_hook_hold_sheet_report_active=False,
            today_meta_spend_usd=Decimal("0.00"),
            video_impressions=0,
            video_3_sec_views=0,
            video_thruplay_views=0,
        )
    )
    assert low_spend_clean.passed is True
    assert str(low_spend_clean.live_mer) == "0.00"
    assert str(low_spend_clean.hook_rate_pct) == "0.00"
    assert str(low_spend_clean.hold_rate_pct) == "0.00"

    video_anomaly = auditor.audit_marketing_api_automation(
        MarketingApiAutomationInput(
            video_impressions=100,
            video_3_sec_views=150,
            video_thruplay_views=50,
        )
    )
    assert video_anomaly.passed is False
    assert any("CH22_API_VIDEO_METRIC_ANOMALY" in f for f in video_anomaly.findings)

    # 2. Alias/duplicate country codes ("US", "USA") deduplicate cleanly; whitespace fails validation
    alias_us = auditor.audit_multi_market(
        MultiMarketScalingInput(
            adset_groups=(
                AdSetMarketGroupInput(
                    adset_name="US_Aliases",
                    countries=("US", "USA"),
                    top_country_spend_share_pct=Decimal("100.00"),
                ),
            )
        )
    )
    assert alias_us.passed is True
    assert alias_us.tier_isolation_clean is True

    with pytest.raises(ValidationError):
        AdSetMarketGroupInput(adset_name="Bad_Empty", countries=("US", " "))

    # 3. CPM_3X_SPIKE runs triage checks even when cpm_spike_multiplier is at default 1.00
    cpm_default = auditor.audit_emergency_crisis(
        EmergencyCrisisPlaybookInput(
            crisis_type="CPM_3X_SPIKE",
            toxic_comments_hidden=False,
            overlapping_adsets_consolidated=False,
        )
    )
    assert cpm_default.passed is False
    assert cpm_default.triage_complete is False

    # 4. Over-relaxed cap headroom sets cap_headroom_calibrated=False & blocks scaling
    over_relaxed = auditor.audit_peak_season(
        PeakSeasonEngineeringInput(
            uses_bid_or_cost_cap=True,
            cap_headroom_relaxation_pct=Decimal("35.00"),
        )
    )
    assert over_relaxed.passed is False
    assert over_relaxed.cap_headroom_calibrated is False

    # 5. Adversarial fail-closed probes (22.1–22.4)
    r_cap_50 = auditor.run_audit(
        Chapter22PeakSeasonMultimarketApiInput(
            ad_account_id="act_315927032853094",
            peak_season=PeakSeasonEngineeringInput(
                is_peak_window_active_or_upcoming=True,
                uses_bid_or_cost_cap=True,
                cap_headroom_relaxation_pct=Decimal("50.00"),
                sale_ads_preapproved_paused=True,
                hours_before_sale_verified=48,
                budget_scheduling_configured=True,
                t14_retargeting_ramp_pct=Decimal("25.00"),
                pacing_inventory_check_interval_hours=4,
            ),
        )
    )
    assert r_cap_50.scaling_blocked is True

    r_unknown_mix = auditor.run_audit(
        Chapter22PeakSeasonMultimarketApiInput(
            ad_account_id="act_315927032853094",
            multi_market=MultiMarketScalingInput(
                adset_groups=(
                    AdSetMarketGroupInput(
                        adset_name="Unmapped_Mix",
                        countries=("JP", "BR"),
                        top_country_spend_share_pct=Decimal("60.00"),
                    ),
                ),
            ),
        )
    )
    assert r_unknown_mix.overall_passed is False
    assert r_unknown_mix.scaling_blocked is True

    r_clamp = auditor.audit_marketing_api_automation(
        MarketingApiAutomationInput(
            monthly_spend_usd=Decimal("25000.00"),
            video_impressions=1000,
            video_3_sec_views=1500,
            video_thruplay_views=2000,
        )
    )
    assert r_clamp.hook_rate_pct == Decimal("100")
    assert r_clamp.hold_rate_pct == Decimal("100")

    r_api_missing = auditor.run_audit(
        Chapter22PeakSeasonMultimarketApiInput(
            ad_account_id="act_315927032853094",
            marketing_api_automation=MarketingApiAutomationInput(
                monthly_spend_usd=Decimal("25000.00"),
                system_user_token_configured=True,
                token_never_expires=True,
                token_has_ads_read=True,
                token_has_ads_management=True,
                inventory_auto_pause_workflow_active=False,
                api_poll_interval_minutes=120,
            ),
        )
    )
    assert r_api_missing.scaling_blocked is True

    r_connect_low = auditor.run_audit(
        Chapter22PeakSeasonMultimarketApiInput(
            ad_account_id="act_315927032853094",
            emergency_crisis=EmergencyCrisisPlaybookInput(
                crisis_type="SPEND_NO_SALES",
                checkout_broken_on_mobile_test=False,
                testing_ads_paused_or_cut_50pct=True,
                connect_rate_pct=Decimal("55.00"),
                cost_cap_applied_on_recovery=True,
            ),
        )
    )
    assert r_connect_low.scaling_blocked is True
    assert r_connect_low.emergency_crisis_audit is not None
    assert r_connect_low.emergency_crisis_audit.triage_complete is False
