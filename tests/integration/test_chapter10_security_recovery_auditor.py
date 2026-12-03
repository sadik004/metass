"""Integration tests for Chapter 10: BM Security, Policy Protection & Restriction Recovery."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from cortexa.contracts.arch_gate import ArchitectureAndAntiGamingGate
from cortexa.gateways.meta_hospital_tools import MetaHospitalMcpRouter
from cortexa.gateways.meta_insights_etl import get_chapter_schema_resource
from cortexa.session.chapter10_security_recovery_auditor import (
    AdCreativePolicySample,
    AppealSopInput,
    BmSecurityInput,
    CfsHealthInput,
    Chapter10SecurityRecoveryAuditor,
    Chapter10SecurityRecoveryInput,
    DisasterRecoveryInput,
    PolicyFirewallInput,
)


def test_chapter10_policy_firewall_catches_traps_circumvention_and_clean_pass() -> None:
    auditor = Chapter10SecurityRecoveryAuditor()

    bad = auditor.audit_policy_firewall(
        PolicyFirewallInput(
            ads=[
                AdCreativePolicySample(
                    ad_id="ad_pa_bn",
                    ad_copy="আপনার কি মুখে ব্রণ আছে? ৭ দিনে গ্যারান্টিড সমাধান! নিচের বাটনে ক্লিক করুন।",
                    has_before_after_split_image=True,
                ),
                AdCreativePolicySample(
                    ad_id="ad_dup_rej",
                    ad_copy="Clean lifestyle routine",
                    is_rejected_ad=True,
                    was_duplicated_after_rejection=True,
                ),
                AdCreativePolicySample(
                    ad_id="ad_fp",
                    ad_copy="Thousands use this daily routine.",
                    is_rejected_ad=True,
                    is_false_positive=True,
                ),
            ],
            has_privacy_policy=False,
            has_terms_of_service=True,
            has_refund_policy=False,
            has_real_contact_info=False,
            rejected_ads_pending_deletion=2,
        )
    )
    assert bad.passed is False
    assert bad.circumventing_systems_risk is True
    assert bad.landing_page_compliant is False
    assert bad.risk_level == "CRITICAL"
    assert set(bad.flagged_ad_ids) == {"ad_pa_bn", "ad_dup_rej"}
    assert any("PERSONAL_ATTRIBUTES" in i for i in bad.issues)
    assert any("BEFORE_AFTER_SPLIT_IMAGE" in i for i in bad.issues)
    assert any("UNREALISTIC_CLAIMS" in i for i in bad.issues)
    assert any("ENGAGEMENT_BAIT" in i for i in bad.issues)
    assert any("CIRCUMVENTING_SYSTEMS" in i for i in bad.issues)
    assert any("LANDING_PAGE_NON_COMPLIANCE" in i for i in bad.issues)
    assert any("FALSE_POSITIVE_CANDIDATE" in w for w in bad.warnings)
    assert len(bad.safe_alternatives) >= 4

    good = auditor.audit_policy_firewall(
        PolicyFirewallInput(
            ads=[
                AdCreativePolicySample(
                    ad_id="ad_clean",
                    ad_copy="Thousands now use this routine for clearer skin. Visit the link for today's 20% offer.",
                )
            ],
            has_privacy_policy=True,
            has_terms_of_service=True,
            has_refund_policy=True,
            has_real_contact_info=True,
            rejected_ads_pending_deletion=0,
        )
    )
    assert good.passed is True
    assert good.risk_level == "LOW"
    assert good.circumventing_systems_risk is False
    assert good.landing_page_compliant is True
    assert good.flagged_ad_ids == []


def test_chapter10_bm_security_spof_vault_and_restricted_admin() -> None:
    auditor = Chapter10SecurityRecoveryAuditor()

    vulnerable = auditor.audit_bm_security(
        BmSecurityInput(
            monthly_spend=Decimal("3500.00"),
            two_factor_auth_enforced=False,
            business_verified=False,
            full_control_admin_count=1,
            uses_holding_bm_vault=False,
            operational_bm_separated=False,
            ad_account_count=1,
            backup_pixel_ready=False,
            restricted_admin_ids=["usr_999"],
        )
    )
    assert vulnerable.passed is False
    assert vulnerable.spof_risk_detected is True
    assert vulnerable.redundancy_mandatory is True
    assert vulnerable.redundancy_score_pct == Decimal("0.00")
    assert any("BM_2FA_DISABLED" in i for i in vulnerable.issues)
    assert any("BM_SINGLE_ADMIN_SPOF" in i for i in vulnerable.issues)
    assert any("BM_NO_HOLDING_VAULT" in i for i in vulnerable.issues)
    assert any("BM_RESTRICTED_ADMIN" in i for i in vulnerable.issues)

    hardened = auditor.audit_bm_security(
        BmSecurityInput(
            monthly_spend=Decimal("10000.00"),
            two_factor_auth_enforced=True,
            business_verified=True,
            full_control_admin_count=3,
            uses_holding_bm_vault=True,
            operational_bm_separated=True,
            ad_account_count=2,
            backup_pixel_ready=True,
            restricted_admin_ids=[],
        )
    )
    assert hardened.passed is True
    assert hardened.spof_risk_detected is False
    assert hardened.redundancy_score_pct == Decimal("100.00")


def test_chapter10_appeal_sop_and_cfs_health_tiers() -> None:
    auditor = Chapter10SecurityRecoveryAuditor()

    bad_appeal = auditor.audit_appeal_sop(
        AppealSopInput(
            ad_account_id="act_123",
            brand_name="KayaGlow",
            website_url="https://kayaglow.example",
            product_summary="skincare serums",
            restriction_detected=True,
            is_false_positive=False,
            rejected_ads_deleted_before_appeal=False,
            landing_page_cleaned_before_appeal=False,
            tickets_opened_last_24h=3,
            case_id_saved=False,
        )
    )
    assert bad_appeal.passed is False
    assert bad_appeal.appeal_ready is False
    assert bad_appeal.cooldown_violation is True
    assert any("APPEAL_SOP_REJECTED_ADS_PRESENT" in i for i in bad_appeal.issues)
    assert any("APPEAL_SOP_TRUE_VIOLATION" in i for i in bad_appeal.issues)
    assert any("APPEAL_TICKET_SPAM" in i for i in bad_appeal.issues)
    assert any("APPEAL_CASE_ID_MISSING" in w for w in bad_appeal.warnings)

    ready_appeal = auditor.audit_appeal_sop(
        AppealSopInput(
            ad_account_id="act_123",
            brand_name="KayaGlow",
            website_url="https://kayaglow.example",
            product_summary="skincare serums",
            restriction_detected=True,
            is_false_positive=True,
            rejected_ads_deleted_before_appeal=True,
            landing_page_cleaned_before_appeal=True,
            tickets_opened_last_24h=1,
            hours_since_last_appeal=Decimal("30"),
            case_id_saved=True,
        )
    )
    assert ready_appeal.passed is True
    assert ready_appeal.appeal_ready is True
    assert "act_123" in ready_appeal.generated_appeal_message
    assert "KayaGlow" in ready_appeal.generated_appeal_message

    cfs_healthy = auditor.audit_cfs_health(CfsHealthInput(cfs_score=Decimal("3.80")))
    assert cfs_healthy.cfs_tier == "HEALTHY"
    assert cfs_healthy.scaling_blocked is False

    cfs_warn = auditor.audit_cfs_health(CfsHealthInput(cfs_score=Decimal("2.40")))
    assert cfs_warn.cfs_tier == "WARNING"
    assert cfs_warn.scaling_blocked is False
    assert cfs_warn.warnings

    cfs_penalty = auditor.audit_cfs_health(
        CfsHealthInput(
            cfs_score=Decimal("1.50"),
            accurate_delivery_promises=False,
            tracking_sent_on_order=False,
        )
    )
    assert cfs_penalty.cfs_tier == "DELIVERY_PENALTY"
    assert cfs_penalty.delivery_penalty_active is True
    assert cfs_penalty.scaling_blocked is True
    assert cfs_penalty.passed is False

    cfs_ban = auditor.audit_cfs_health(CfsHealthInput(cfs_score=Decimal("0.80")))
    assert cfs_ban.cfs_tier == "PERMANENT_BAN_RISK"
    assert cfs_ban.scaling_blocked is True


def test_chapter10_disaster_recovery_2h_checklist_and_card_rule() -> None:
    auditor = Chapter10SecurityRecoveryAuditor()

    failed_dr = auditor.audit_disaster_recovery(
        DisasterRecoveryInput(
            main_account_disabled=True,
            step1_account_quality_checked_and_flagged_deleted=True,
            step2_appeal_and_support_ticket_opened=True,
            step3_backup_account_activated_with_new_card=False,
            step4_clean_winning_creatives_launched=False,
            step5_delivery_and_events_manager_green=False,
            reused_flagged_payment_card=True,
            page_banned=True,
            monthly_creative_copy_drive_backup=False,
            recovery_elapsed_minutes=Decimal("145"),
        )
    )
    assert failed_dr.passed is False
    assert failed_dr.completed_steps_count == 2
    assert failed_dr.failover_completed is False
    assert failed_dr.sla_120m_met is False
    assert failed_dr.pixel_reusable_on_backup is False
    assert any("DR_FLAGGED_CARD_REUSED" in i for i in failed_dr.issues)
    assert any("DR_PAGE_BANNED" in i for i in failed_dr.issues)
    assert any("DR_SLA_BREACHED" in i for i in failed_dr.issues)
    assert any("DR_DRIVE_BACKUP_MISSING" in w for w in failed_dr.warnings)

    clean_dr = auditor.audit_disaster_recovery(
        DisasterRecoveryInput(
            main_account_disabled=True,
            step1_account_quality_checked_and_flagged_deleted=True,
            step2_appeal_and_support_ticket_opened=True,
            step3_backup_account_activated_with_new_card=True,
            step4_clean_winning_creatives_launched=True,
            step5_delivery_and_events_manager_green=True,
            reused_flagged_payment_card=False,
            page_banned=False,
            monthly_creative_copy_drive_backup=True,
            recovery_elapsed_minutes=Decimal("95"),
        )
    )
    assert clean_dr.passed is True
    assert clean_dr.completed_steps_count == 5
    assert clean_dr.failover_completed is True
    assert clean_dr.sla_120m_met is True
    assert clean_dr.pixel_reusable_on_backup is True


def test_chapter10_mcp_router_five_gate_blocking_and_schema_resource(tmp_path: Path) -> None:
    router = MetaHospitalMcpRouter(
        meta_access_token="dummy_token",
        state_db_path=str(tmp_path / "ch10_state.sqlite3"),
    )

    schema_idx = get_chapter_schema_resource("metas://schemas/chapter/index")
    assert "10" in schema_idx["chapters"]

    schema_10 = router.read_resource("metas://schemas/chapter/10")
    assert schema_10["chapter"] == 10
    assert schema_10["model"] == "Chapter10SecurityRecoveryInput"

    diag_res = router.handle_tool_call(
        "meta_hospital_diagnose",
        {
            "ad_account_id": "act_ch10_block",
            "total_spend": "5000.00",
            "total_revenue": "20000.00",
            "total_orders": 200,
            "cogs_per_order": "30.00",
            "shipping_and_fees_per_order": "10.00",
            "emq_score": "8.80",
            "dedup_rate_pct": "97.00",
            "cfs_score": "4.20",
            "ncac_campaigns": [
                {
                    "campaign_id": "camp_win_10",
                    "total_spend": "5000.00",
                    "new_customer_orders": 150,
                    "returning_customer_orders": 50,
                    "new_customer_revenue": "15000.00",
                    "returning_customer_revenue": "5000.00",
                    "control_conversions": 50,
                    "control_trials": 1000,
                    "variant_conversions": 90,
                    "variant_trials": 1000,
                }
            ],
            "security_recovery_telemetry": {
                "policy_firewall": {
                    "ads": [
                        {
                            "ad_id": "ad_bad_10",
                            "ad_copy": "Do you have acne?",
                            "is_rejected_ad": True,
                            "was_duplicated_after_rejection": True,
                        }
                    ]
                },
                "cfs_health": {"cfs_score": "1.40"},
            },
        },
    )
    assert diag_res["ok"] is True
    data = diag_res["data"]
    ch10_out = data["chapter10_security_recovery_audit"]
    assert ch10_out["overall_passed"] is False
    assert ch10_out["scaling_blocked"] is True
    assert any(
        "GATE_5_CHAPTER_BLOCKER: CH10_SECURITY_RECOVERY:" in g
        for g in data["five_gate_preview"]["failed_gates"]
    )

    scale_action_id = next(
        t["action_id"]
        for t in data["queued_treatments"]
        if t["tier"] == "TIER_3_LIVE_SCALE"
    )
    treat_resp = router.handle_tool_call(
        "meta_hospital_treat",
        {
            "ad_account_id": "act_ch10_block",
            "approved_action_ids": [scale_action_id],
            "hitl_approved": True,
        },
    )
    assert treat_resp["ok"] is True
    assert treat_resp["data"]["aborted_count"] == 1
    assert treat_resp["data"]["executed_count"] == 0


def test_chapter10_edge_cases_inf_nan_empty_and_arch_gate(tmp_path: Path) -> None:
    auditor = Chapter10SecurityRecoveryAuditor()

    empty_rep = auditor.audit(Chapter10SecurityRecoveryInput())
    assert empty_rep.passed is True
    assert empty_rep.scaling_blocked is False
    assert empty_rep.warnings

    # Policy-violating ad marked is_false_positive=True must NOT emit FALSE_POSITIVE_CANDIDATE
    contradict = auditor.audit_policy_firewall(
        PolicyFirewallInput(
            ads=[
                AdCreativePolicySample(
                    ad_id="ad_viol_fp",
                    ad_copy="Do you have acne?",
                    is_rejected_ad=True,
                    is_false_positive=True,
                )
            ]
        )
    )
    assert contradict.passed is False
    assert not any("FALSE_POSITIVE_CANDIDATE" in w for w in contradict.warnings)

    # Active appeal cooldown (overall_passed=True, scaling_blocked=True) must still block Tier 3
    router = MetaHospitalMcpRouter(
        meta_access_token="dummy_token",
        state_db_path=str(tmp_path / "ch10_cooldown.sqlite3"),
    )
    cooldown_diag = router.handle_tool_call(
        "meta_hospital_diagnose",
        {
            "ad_account_id": "act_ch10_cooldown",
            "total_spend": "1000.00",
            "total_revenue": "5000.00",
            "total_orders": 50,
            "cogs_per_order": "20.00",
            "emq_score": "9.00",
            "dedup_rate_pct": "98.00",
            "cfs_score": "4.50",
            "security_recovery_telemetry": {
                "appeal_sop": {
                    "restriction_detected": True,
                    "is_false_positive": True,
                    "rejected_ads_deleted_before_appeal": True,
                    "landing_page_cleaned_before_appeal": True,
                    "tickets_opened_last_24h": 1,
                    "hours_since_last_appeal": "10",
                }
            },
        },
    )
    assert cooldown_diag["ok"] is True
    assert cooldown_diag["data"]["chapter10_security_recovery_audit"]["overall_passed"] is True
    assert cooldown_diag["data"]["chapter10_security_recovery_audit"]["scaling_blocked"] is True
    assert any(
        "CH10_SECURITY_RECOVERY:" in g
        for g in cooldown_diag["data"]["five_gate_preview"]["failed_gates"]
    )
    idx_keys = list(get_chapter_schema_resource("metas://schemas/chapter/index")["chapters"].keys())
    assert set(str(i) for i in range(1, 11)).issubset(idx_keys)

    with pytest.raises(ValidationError):
        BmSecurityInput(monthly_spend=Decimal("NaN"))
    with pytest.raises(ValidationError):
        CfsHealthInput(cfs_score=Decimal("Infinity"))
    with pytest.raises(ValidationError):
        CfsHealthInput(cfs_score=Decimal("5.50"))

    repo_root = Path(__file__).resolve().parents[2]
    src_root = repo_root / "src" / "cortexa"
    gate = ArchitectureAndAntiGamingGate(src_root)

    mod_path = src_root / "session" / "chapter10_security_recovery_auditor.py"
    violations = gate.audit_source_text(
        mod_path.read_text(encoding="utf-8"),
        virtual_rel_path="session/chapter10_security_recovery_auditor.py",
        check_mock=True,
    )
    assert violations == [], f"arch_gate violations in chapter10 auditor: {violations}"

    test_violations = gate.audit_source_text(
        Path(__file__).read_text(encoding="utf-8"),
        virtual_rel_path="tests/integration/test_chapter10_security_recovery_auditor.py",
        check_mock=True,
    )
    assert test_violations == [], f"arch_gate violations in chapter10 test: {test_violations}"


def test_chapter10_live_lab_edge_case_regressions() -> None:
    """Permanent regressions for Chapter 10 Gate C edge-case fixes."""
    auditor = Chapter10SecurityRecoveryAuditor()

    # 1. 10.3 appeal_ready requires real account/brand/website identity (no template placeholders)
    blank_appeal = auditor.audit_appeal_sop(
        AppealSopInput(
            restriction_detected=True,
            is_false_positive=True,
            rejected_ads_deleted_before_appeal=True,
            landing_page_cleaned_before_appeal=True,
        )
    )
    assert blank_appeal.appeal_ready is False
    assert any("APPEAL_IDENTITY_INCOMPLETE" in w for w in blank_appeal.warnings)

    # 2. 10.5 failover_completed is False when page_banned=True, and SLA breach blocks scaling
    dr_banned = auditor.run_audit(
        Chapter10SecurityRecoveryInput(
            ad_account_id="act_ch10_ban",
            disaster_recovery=DisasterRecoveryInput(
                main_account_disabled=False,
                page_banned=True,
                recovery_elapsed_minutes=Decimal("150"),
            ),
        )
    )
    assert dr_banned.disaster_recovery is not None
    assert dr_banned.disaster_recovery.failover_completed is False
    assert dr_banned.disaster_recovery.sla_120m_met is False
    assert dr_banned.scaling_blocked is True
