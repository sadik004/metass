"""Integration tests for Chapter 13: Automated Rules, Alerts & Spend Velocity Guardrails."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
import pytest
from pydantic import ValidationError

from cortexa.contracts.arch_gate import ArchitectureAndAntiGamingGate

from cortexa.gateways.meta_hospital_tools import MetaHospitalMcpRouter
from cortexa.gateways.meta_insights_etl import (
    CHAPTER_INPUT_MODELS,
    get_chapter_schema_resource,
)
from cortexa.session.chapter13_automation_velocity_guardrail_auditor import (
    AdSetVelocityTelemetry,
    AutomatedRuleSpec,
    AutomatedRulesArchitectureInput,
    CampaignTypoTelemetry,
    Chapter13AutomationVelocityAuditor,
    Chapter13AutomationVelocityInput,
    MonitoringChecklistInput,
    ScalingCampaignTelemetry,
    ScalingRuleConfig,
    ScalingRulesInput,
    StopLossCandidateInput,
    StopLossInput,
    VelocityBreakerInput,
)


def test_ch13_empty_telemetry_skips_with_warning() -> None:
    report = Chapter13AutomationVelocityAuditor().run_audit(
        Chapter13AutomationVelocityInput(ad_account_id="act_1300")
    )
    assert report.overall_passed is True
    assert report.scaling_blocked is False
    assert len(report.warnings) == 1
    assert "skipped" in report.warnings[0].lower()


def test_ch13_1_automated_rules_architecture_pass_and_fail() -> None:
    auditor = Chapter13AutomationVelocityAuditor()

    # Spend >= $100 with 0 rules -> fail
    no_rules = auditor.audit_rules_architecture(
        AutomatedRulesArchitectureInput(daily_spend_usd=Decimal("125.00"), rules=())
    )
    assert no_rules.automation_required is True
    assert no_rules.passed is False
    assert any("RULES_REQUIRED_FOR_SPEND_OVER_100" in f for f in no_rules.findings)

    # Untested destructive rule + attribution mismatch + missing prefix + disabled email
    bad_rules = auditor.audit_rules_architecture(
        AutomatedRulesArchitectureInput(
            daily_spend_usd=Decimal("250.00"),
            rules=(
                AutomatedRuleSpec(
                    rule_name="Kill Bad Ads",
                    level="AD",
                    action="TURN_OFF",
                    schedule="CONTINUOUSLY",
                    attribution_window="1D_CLICK",
                    dry_run_days_completed=1,
                    email_notification_enabled=False,
                ),
            ),
        )
    )
    assert bad_rules.passed is False
    assert "Kill Bad Ads" in bad_rules.untested_destructive_rules
    assert "Kill Bad Ads" in bad_rules.attribution_mismatch_rules
    assert "Kill Bad Ads" in bad_rules.untagged_rules
    assert "Kill Bad Ads" in bad_rules.notification_disabled_rules

    # Healthy rule
    good_rules = auditor.audit_rules_architecture(
        AutomatedRulesArchitectureInput(
            daily_spend_usd=Decimal("250.00"),
            rules=(
                AutomatedRuleSpec(
                    rule_name="[GUARDRAIL] Intraday Stop-Loss",
                    level="AD",
                    action="TURN_OFF",
                    schedule="CONTINUOUSLY",
                    attribution_window="ACCOUNT_DEFAULT",
                    dry_run_days_completed=4,
                    email_notification_enabled=True,
                ),
            ),
        )
    )
    assert good_rules.passed is True
    assert good_rules.active_rule_count == 1


def test_ch13_2_stop_loss_attribution_lag_and_bleeder_detection() -> None:
    auditor = Chapter13AutomationVelocityAuditor()

    report = auditor.audit_stop_loss(
        StopLossInput(
            target_cpa_usd=Decimal("20.00"),
            break_even_cpa_usd=Decimal("30.00"),
            target_roas=Decimal("3.00"),
            intraday_cpa_multiplier=Decimal("1.00"),  # Too tight!
            candidates=(
                StopLossCandidateInput(
                    ad_id="ad_test_bleed",
                    campaign_tag="TEST",
                    is_active=True,
                    today_spend_usd=Decimal("25.00"),  # > 1.0 * 20 = $20
                    today_purchases=0,
                ),
                StopLossCandidateInput(
                    ad_id="ad_scale_bleed",
                    campaign_tag="SCALE",
                    is_active=True,
                    last_3d_spend_usd=Decimal("120.00"),  # > 3 * 20 = $60
                    last_3d_purchases=3,  # CPA = $40 > $30 break-even
                ),
                StopLossCandidateInput(
                    ad_id="ad_revive_winner",
                    campaign_tag="SCALE",
                    is_active=False,
                    last_7d_roas=Decimal("3.80"),
                ),
            ),
        )
    )
    assert report.passed is False
    assert "ad_test_bleed" in report.intraday_bleeder_ids
    assert "ad_scale_bleed" in report.trailing_bleeder_ids
    assert "ad_revive_winner" in report.auto_revive_candidate_ids
    assert any("STOP_LOSS_TOO_TIGHT_ATTRIBUTION_LAG_RISK" in f for f in report.findings)


def test_ch13_3_scaling_infinite_loop_and_capped_decisions() -> None:
    auditor = Chapter13AutomationVelocityAuditor()

    # Dangerous CONTINUOUSLY scaling + missing cap
    bad_report = auditor.run_audit(
        Chapter13AutomationVelocityInput(
            ad_account_id="act_1303",
            scaling_rules=ScalingRulesInput(
                scaling_rules=(
                    ScalingRuleConfig(
                        rule_name="[GUARDRAIL] Runaway Scaler",
                        mode="SURFING_3PM",
                        schedule="CONTINUOUSLY",
                        budget_increase_pct=Decimal("15.00"),
                        max_daily_budget_cap_usd=None,
                    ),
                )
            ),
        )
    )
    assert bad_report.overall_passed is False
    assert bad_report.scaling_blocked is True
    assert any("SCALING_CONTINUOUS_INFINITE_LOOP_RISK" in f for f in bad_report.priority_fix_plan)
    assert any("SCALING_MISSING_MAX_BUDGET_CAP" in f for f in bad_report.priority_fix_plan)

    # Safe Surfing & Midnight scaling with exact Decimal cap math
    good_report = auditor.audit_scaling_rules(
        ScalingRulesInput(
            scaling_rules=(
                ScalingRuleConfig(
                    rule_name="[GUARDRAIL] 3PM Surfing",
                    mode="SURFING_3PM",
                    schedule="ONCE_DAILY",
                    budget_increase_pct=Decimal("15.00"),
                    max_daily_budget_cap_usd=Decimal("1000.00"),
                ),
                ScalingRuleConfig(
                    rule_name="[GUARDRAIL] Midnight 20%",
                    mode="MIDNIGHT_3D",
                    schedule="ONCE_EVERY_3_DAYS",
                    budget_increase_pct=Decimal("20.00"),
                    max_daily_budget_cap_usd=Decimal("1500.00"),
                ),
            ),
            campaigns=(
                ScalingCampaignTelemetry(
                    campaign_id="camp_surf",
                    is_proven_scale=True,
                    current_daily_budget_usd=Decimal("900.00"),
                    max_daily_budget_cap_usd=Decimal("1000.00"),
                    today_spend_usd=Decimal("120.00"),
                    today_purchases=5,
                    today_roas=Decimal("4.10"),
                ),
                ScalingCampaignTelemetry(
                    campaign_id="camp_midnight",
                    is_proven_scale=True,
                    current_daily_budget_usd=Decimal("500.00"),
                    max_daily_budget_cap_usd=Decimal("1500.00"),
                    today_spend_usd=Decimal("20.00"),
                    today_purchases=1,
                    today_roas=Decimal("2.00"),
                    last_3d_purchases=14,
                    last_3d_roas=Decimal("3.40"),
                ),
            ),
        )
    )
    assert good_report.passed is True
    assert len(good_report.scaling_decisions) == 2
    surf_dec, mid_dec = good_report.scaling_decisions
    assert surf_dec.proposed_budget_usd == Decimal("1035.00")
    assert surf_dec.capped_budget_usd == Decimal("1000.00")
    assert surf_dec.was_capped is True
    assert mid_dec.proposed_budget_usd == Decimal("600.00")
    assert mid_dec.capped_budget_usd == Decimal("600.00")
    assert mid_dec.was_capped is False


def test_ch13_4_velocity_breakers_site_down_cpm_spike_and_budget_typo() -> None:
    auditor = Chapter13AutomationVelocityAuditor()
    report = auditor.run_audit(
        Chapter13AutomationVelocityInput(
            ad_account_id="act_1304",
            velocity_breakers=VelocityBreakerInput(
                baseline_cpm_usd=Decimal("10.00"),  # ceiling = $30.00
                account_spending_limit_configured=False,
                slack_email_alert_configured=False,
                dummy_alert_tested=False,
                adsets=(
                    AdSetVelocityTelemetry(
                        adset_id="adset_site_down",
                        today_spend_usd=Decimal("55.00"),
                        today_link_clicks=45,
                        today_landing_page_views=1,
                        today_impressions=1500,
                        today_cpm_usd=Decimal("12.00"),
                    ),
                    AdSetVelocityTelemetry(
                        adset_id="adset_cpm_spike",
                        today_spend_usd=Decimal("90.00"),
                        today_link_clicks=50,
                        today_landing_page_views=42,
                        today_impressions=2500,
                        today_cpm_usd=Decimal("36.00"),
                    ),
                ),
                campaigns=(
                    CampaignTypoTelemetry(
                        campaign_id="camp_typo_10k",
                        daily_budget_usd=Decimal("10000.00"),
                        today_spend_usd=Decimal("1200.00"),
                        today_roas=Decimal("0.40"),
                    ),
                ),
            ),
        )
    )
    assert report.overall_passed is False
    assert report.scaling_blocked is True
    vb = report.velocity_breaker_report
    assert vb is not None
    assert vb.cpm_ceiling_usd == Decimal("30.00")
    assert vb.site_down_triggered_adsets == ("adset_site_down",)
    assert vb.cpm_spike_triggered_adsets == ("adset_cpm_spike",)
    assert vb.budget_typo_triggered_campaigns == ("camp_typo_10k",)


def test_ch13_5_monitoring_checklist_conflicts_and_bloat() -> None:
    auditor = Chapter13AutomationVelocityAuditor()
    report = auditor.run_audit(
        Chapter13AutomationVelocityInput(
            ad_account_id="act_1305",
            rules_architecture=AutomatedRulesArchitectureInput(
                daily_spend_usd=Decimal("300.00"),
                rules=(
                    AutomatedRuleSpec(
                        rule_name="[GUARDRAIL] Kill Test",
                        level="AD",
                        action="TURN_OFF",
                        target_tag="TEST",
                        dry_run_days_completed=5,
                    ),
                    AutomatedRuleSpec(
                        rule_name="[GUARDRAIL] Revive Test",
                        level="AD",
                        action="TURN_ON",
                        target_tag="TEST",
                        dry_run_days_completed=5,
                    ),
                ),
            ),
            monitoring_checklist=MonitoringChecklistInput(
                active_core_rules=("SITE_DOWN_BREAKER", "INTRADAY_STOP_LOSS"),
                total_rule_count=22,
                stale_seasonal_rules_paused=False,
                weekly_activity_log_audited=False,
                billing_asl_manually_verified=False,
            ),
        )
    )
    assert report.overall_passed is False
    assert report.scaling_blocked is True
    mc = report.monitoring_checklist_report
    assert mc is not None
    assert mc.rule_bloat_detected is True
    assert "CPM_SPIKE_WATCHDOG" in mc.missing_core_rules
    assert "AD:TEST[CONTINUOUSLY](TURN_ON vs TURN_OFF)" in mc.conflicting_rule_pairs


def test_ch13_gemini_review_fixes_edge_cases() -> None:
    auditor = Chapter13AutomationVelocityAuditor()

    # 1. MIDNIGHT_3D with ONCE_DAILY must fail
    midnight_daily = auditor.audit_scaling_rules(
        ScalingRulesInput(
            scaling_rules=(
                ScalingRuleConfig(
                    rule_name="[GUARDRAIL] Bad Daily Midnight",
                    mode="MIDNIGHT_3D",
                    schedule="ONCE_DAILY",
                    budget_increase_pct=Decimal("20.00"),
                    max_daily_budget_cap_usd=Decimal("1000.00"),
                ),
            ),
            campaigns=(
                # Zero budget & already over-cap campaigns must be skipped
                ScalingCampaignTelemetry(
                    campaign_id="camp_zero",
                    current_daily_budget_usd=Decimal("0"),
                    today_spend_usd=Decimal("100"),
                    today_purchases=5,
                    today_roas=Decimal("4.00"),
                ),
                ScalingCampaignTelemetry(
                    campaign_id="camp_over_cap",
                    current_daily_budget_usd=Decimal("1200"),
                    max_daily_budget_cap_usd=Decimal("1000"),
                    today_spend_usd=Decimal("100"),
                    today_purchases=5,
                    today_roas=Decimal("4.00"),
                ),
            ),
        )
    )
    assert midnight_daily.passed is False
    assert any("SCALING_MIDNIGHT_SCHEDULE_INVALID" in f for f in midnight_daily.findings)
    assert midnight_daily.scaling_decisions == ()

    # 2. Auto-Revive (DAILY TURN_ON) + Intraday Stop-Loss (CONTINUOUSLY TURN_OFF) -> no conflict
    revive_ok = auditor.audit_monitoring_checklist(
        MonitoringChecklistInput(),
        arch_rules=(
            AutomatedRuleSpec(
                rule_name="[GUARDRAIL] Intraday Stop-Loss",
                level="AD",
                action="TURN_OFF",
                schedule="CONTINUOUSLY",
                target_tag="TEST",
            ),
            AutomatedRuleSpec(
                rule_name="[GUARDRAIL] Auto-Revive",
                level="AD",
                action="TURN_ON",
                schedule="DAILY",
                target_tag="TEST",
            ),
        ),
    )
    assert revive_ok.passed is True
    assert revive_ok.conflicting_rule_pairs == ()

    # 3. Wildcard target_tag="" vs tagged "TEST" on same schedule -> conflict
    wildcard_conflict = auditor.audit_monitoring_checklist(
        MonitoringChecklistInput(),
        arch_rules=(
            AutomatedRuleSpec(
                rule_name="[GUARDRAIL] Kill All",
                level="AD",
                action="TURN_OFF",
                schedule="CONTINUOUSLY",
                target_tag="",
            ),
            AutomatedRuleSpec(
                rule_name="[GUARDRAIL] Revive Test",
                level="AD",
                action="TURN_ON",
                schedule="CONTINUOUSLY",
                target_tag="TEST",
            ),
        ),
    )
    assert wildcard_conflict.passed is False
    assert len(wildcard_conflict.conflicting_rule_pairs) == 1

    # 4. Derived CPM when today_cpm_usd is omitted (None)
    derived_cpm = auditor.audit_velocity_breakers(
        VelocityBreakerInput(
            adsets=(
                AdSetVelocityTelemetry(
                    adset_id="adset_derived_cpm",
                    today_spend_usd=Decimal("100.00"),
                    today_impressions=2500,  # $40.00 CPM > $35.00 default ceiling
                    today_cpm_usd=None,
                ),
            )
        )
    )
    assert derived_cpm.passed is False
    assert derived_cpm.cpm_spike_triggered_adsets == ("adset_derived_cpm",)


def test_ch13_schema_resource_and_mcp_router_wiring(tmp_path) -> None:
    assert "13" in CHAPTER_INPUT_MODELS
    idx = get_chapter_schema_resource("metas://schemas/chapter/index")
    assert idx["chapters"]["13"] == "metas://schemas/chapter/13"
    ch13_schema = get_chapter_schema_resource("metas://schemas/chapter/13")
    assert ch13_schema["chapter"] == 13
    assert ch13_schema["model"] == "Chapter13AutomationVelocityInput"

    router = MetaHospitalMcpRouter(
        meta_access_token="dummy", state_db_path=str(tmp_path / "ch13.sqlite3")
    )
    resp = router.handle_tool_call(
        "meta_hospital_diagnose",
        {
            "ad_account_id": "act_1399",
            "total_spend": "500.00",
            "total_revenue": "2500.00",
            "total_orders": 50,
            "cogs_per_order": "10.00",
            "emq_score": "9.0",
            "dedup_rate_pct": "98.0",
            "cfs_score": "4.0",
            "automation_velocity_telemetry": {
                "velocity_breakers": {
                    "adsets": [
                        {
                            "adset_id": "adset_gateway_down",
                            "today_spend_usd": "85.00",
                            "today_link_clicks": 60,
                            "today_landing_page_views": 0,
                        }
                    ]
                }
            },
        },
    )
    assert resp["ok"] is True
    data = resp["data"]
    assert "chapter13_automation_velocity_audit" in data
    assert data["chapter13_automation_velocity_audit"]["scaling_blocked"] is True
    assert any(
        "CH13_AUTOMATION_VELOCITY" in g for g in data["five_gate_preview"]["failed_gates"]
    )
    assert any(t["action_id"].startswith("CH13_T") for t in data["queued_treatments"])


def test_ch13_frozen_dto_immutability() -> None:
    dto = AutomatedRuleSpec(rule_name="[GUARDRAIL] Test")
    with pytest.raises(ValidationError):
        dto.rule_name = "Mutated"  # type: ignore[misc]


def test_chapter13_arch_gate_clean() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    src_root = repo_root / "src" / "cortexa"
    gate = ArchitectureAndAntiGamingGate(src_root)

    mod_path = src_root / "session" / "chapter13_automation_velocity_guardrail_auditor.py"
    violations = gate.audit_source_text(
        mod_path.read_text(encoding="utf-8"),
        virtual_rel_path="session/chapter13_automation_velocity_guardrail_auditor.py",
        check_mock=True,
    )
    assert violations == [], f"arch_gate violations in chapter13 auditor: {violations}"

    test_violations = gate.audit_source_text(
        Path(__file__).read_text(encoding="utf-8"),
        virtual_rel_path="tests/integration/test_chapter13_automation_velocity_guardrail_auditor.py",
        check_mock=True,
    )
    assert test_violations == [], f"arch_gate violations in chapter13 test: {test_violations}"
