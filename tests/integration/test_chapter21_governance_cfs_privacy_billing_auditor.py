"""Integration tests for Chapter 21: System Governance, CFS, Privacy/LDU & Billing Architecture."""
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
from cortexa.session.chapter21_governance_cfs_privacy_billing_auditor import (
    BillingBmOwnershipInput,
    Chapter21GovernanceCfsPrivacyBillingAuditor,
    Chapter21GovernanceCfsPrivacyBillingInput,
    CustomerFeedbackScoreInput,
    PrivacyLduComplianceInput,
    SpecialAdCategoryInput,
)


def test_ch21_1_customer_feedback_score_tiers_and_recovery() -> None:
    auditor = Chapter21GovernanceCfsPrivacyBillingAuditor()

    healthy = auditor.audit_customer_feedback(
        CustomerFeedbackScoreInput(cfs_score=Decimal("3.60"), days_since_last_cfs_audit=15)
    )
    assert healthy.passed is True
    assert healthy.tier == "HEALTHY"
    assert healthy.cpm_multiplier == Decimal("1.00")

    warning_below_25 = auditor.audit_customer_feedback(
        CustomerFeedbackScoreInput(
            cfs_score=Decimal("2.30"),
            days_since_last_cfs_audit=20,
            happy_call_48h_enabled=False,
        )
    )
    assert warning_below_25.passed is False
    assert warning_below_25.tier == "WARNING_ZONE"
    assert warning_below_25.recovery_protocol_complete is False
    joined = "\n".join(warning_below_25.findings)
    assert "CH21_CFS_BELOW_2_5_ACTION_REQUIRED" in joined
    assert "CH21_CFS_RECOVERY_PROTOCOL_INCOMPLETE" in joined
    assert "CH21_CFS_AUDIT_STALE" in joined

    penalty = auditor.audit_customer_feedback(
        CustomerFeedbackScoreInput(
            cfs_score=Decimal("1.60"),
            cpm_current_usd=Decimal("27.00"),
            cpm_baseline_usd=Decimal("9.00"),
        )
    )
    assert penalty.passed is False
    assert penalty.tier == "DELIVERY_PENALTY"
    assert penalty.cpm_multiplier == Decimal("3.00")
    assert "CH21_CFS_DELIVERY_PENALTY" in "\n".join(penalty.findings)
    assert "CH21_CFS_CPM_INFLATION_CONFIRMED" in "\n".join(penalty.findings)

    banned = auditor.audit_customer_feedback(
        CustomerFeedbackScoreInput(cfs_score=Decimal("0.85"))
    )
    assert banned.passed is False
    assert banned.tier == "BANNED"
    assert "CH21_CFS_PAGE_BANNED" in "\n".join(banned.findings)


def test_ch21_2_gdpr_ccpa_consent_mode_and_ldu_hygiene() -> None:
    auditor = Chapter21GovernanceCfsPrivacyBillingAuditor()

    compliant = auditor.audit_privacy_ldu(
        PrivacyLduComplianceInput(
            serves_eu_uk_gdpr=True,
            serves_us_ccpa=True,
            ldu_mode="AUTO_GEO_0_0",
            ca_opt_out_sends_ldu=True,
            non_regulated_regions_ldu_active=False,
        )
    )
    assert compliant.passed is True
    assert compliant.gdpr_compliant is True
    assert compliant.ccpa_ldu_compliant is True
    assert compliant.ldu_over_applied is False

    leaking_gdpr = auditor.audit_privacy_ldu(
        PrivacyLduComplianceInput(
            serves_eu_uk_gdpr=True,
            gdpr_cmp_installed=False,
            ad_user_data_enforced=False,
            eu_reject_all_fires_events=True,
        )
    )
    assert leaking_gdpr.passed is False
    assert leaking_gdpr.gdpr_compliant is False
    joined_gdpr = "\n".join(leaking_gdpr.findings)
    assert "CH21_GDPR_CMP_OR_GTM_MISSING" in joined_gdpr
    assert "CH21_GDPR_CONSENT_SIGNALS_NOT_ENFORCED" in joined_gdpr
    assert "CH21_GDPR_CONSENT_LEAK_ON_DENIED" in joined_gdpr

    over_applied_ldu = auditor.audit_privacy_ldu(
        PrivacyLduComplianceInput(
            serves_us_ccpa=True,
            ldu_mode="GLOBAL_ALL_USERS",
            non_regulated_regions_ldu_active=True,
        )
    )
    assert over_applied_ldu.passed is False
    assert over_applied_ldu.ldu_over_applied is True
    assert "CH21_LDU_OVER_APPLIED_NON_REGULATED" in "\n".join(over_applied_ldu.findings)


def test_ch21_3_special_ad_categories_compliance_and_pro_techniques() -> None:
    auditor = Chapter21GovernanceCfsPrivacyBillingAuditor()

    non_regulated = auditor.audit_special_ad_category(
        SpecialAdCategoryInput(declared_vertical="NONE")
    )
    assert non_regulated.passed is True
    assert non_regulated.category_required is False

    compliant_housing = auditor.audit_special_ad_category(
        SpecialAdCategoryInput(
            declared_vertical="HOUSING",
            selected_special_ad_category="HOUSING",
            age_18_65_gender_all_locked=True,
            targeting_radius_miles=Decimal("15.00"),
            uses_standard_lookalike=False,
            uses_special_ad_audience=True,
            special_ad_audience_seeded_with_qualified=True,
            creative_led_filtering_enabled=True,
            instant_form_conditional_logic_enabled=True,
            cpql_actual_usd=Decimal("18.00"),
            cpql_target_usd=Decimal("25.00"),
        )
    )
    assert compliant_housing.passed is True
    assert compliant_housing.pro_techniques_score == 3

    non_compliant = auditor.audit_special_ad_category(
        SpecialAdCategoryInput(
            declared_vertical="EMPLOYMENT",
            selected_special_ad_category="NONE",
            age_18_65_gender_all_locked=False,
            targeting_radius_km=Decimal("10.00"),
            uses_standard_lookalike=True,
            creative_led_filtering_enabled=False,
        )
    )
    assert non_compliant.passed is False
    joined = "\n".join(non_compliant.findings)
    assert "CH21_SPECIAL_AD_CATEGORY_MISSING" in joined
    assert "CH21_SPECIAL_AD_DEMOGRAPHIC_UNLOCKED" in joined
    assert "CH21_SPECIAL_AD_RADIUS_TOO_SMALL" in joined
    assert "CH21_SPECIAL_AD_STANDARD_LOOKALIKE_USED" in joined
    assert "CH21_SPECIAL_AD_CREATIVE_FILTER_MISSING" in joined


def test_ch21_4_billing_credit_line_and_bm_ownership() -> None:
    auditor = Chapter21GovernanceCfsPrivacyBillingAuditor()

    healthy = auditor.audit_billing_bm_ownership(
        BillingBmOwnershipInput(
            monthly_spend_usd=Decimal("15000.00"),
            consecutive_months_10k_plus=4,
            has_meta_credit_line=True,
            ad_account_timezone="Asia/Dhaka",
            store_backend_timezone="Asia/Dhaka",
            ad_account_currency="USD",
            store_backend_currency="USD",
        )
    )
    assert healthy.passed is True
    assert healthy.bm_ownership_sound is True
    assert healthy.billing_resilient is True
    assert healthy.credit_line_eligible is True
    assert healthy.timezone_matched is True
    assert healthy.currency_matched is True

    broken = auditor.audit_billing_bm_ownership(
        BillingBmOwnershipInput(
            client_owns_verified_bm=False,
            assets_in_client_bm=False,
            valid_payment_methods_count=1,
            backup_card_different_bank=False,
            payment_failed_last_30d=True,
            ad_account_timezone="America/Los_Angeles",
            store_backend_timezone="Asia/Dhaka",
            ad_account_currency="EUR",
            store_backend_currency="USD",
        )
    )
    assert broken.passed is False
    joined = "\n".join(broken.findings)
    assert "CH21_BM_NOT_CLIENT_OWNED" in joined
    assert "CH21_ASSETS_NOT_IN_CLIENT_BM" in joined
    assert "CH21_PAYMENT_FAILED_ACTIVE_DISRUPTION" in joined
    assert "CH21_BACKUP_PAYMENT_METHOD_MISSING" in joined
    assert "CH21_TIMEZONE_MISMATCH" in joined
    assert "CH21_CURRENCY_MISMATCH" in joined


def test_ch21_mcp_router_schema_and_end_to_end_wiring() -> None:
    index = get_chapter_schema_resource("metas://schemas/chapter/index")
    assert "21" in index["chapters"]

    schema_21 = get_chapter_schema_resource("metas://schemas/chapter/21")
    assert schema_21["chapter"] == 21
    assert schema_21["model"] == "Chapter21GovernanceCfsPrivacyBillingInput"

    diagnose_props = METAS_TOOL_DEFINITIONS[0]["inputSchema"]["properties"]
    assert "governance_cfs_privacy_billing_telemetry" in diagnose_props

    router = MetaHospitalMcpRouter()
    res = router.handle_tool_call(
        "meta_hospital_diagnose",
        {
            "ad_account_id": "act_ch21_test",
            "total_spend": "5000",
            "total_revenue": "20000",
            "total_orders": 200,
            "cogs_per_order": "30",
            "emq_score": "8.5",
            "dedup_rate_pct": "97.0",
            "cfs_score": "1.6",
            "governance_cfs_privacy_billing_telemetry": {
                "customer_feedback": {
                    "cfs_score": "1.60",
                    "cpm_current_usd": "27.00",
                    "cpm_baseline_usd": "9.00",
                },
                "billing_bm_ownership": {
                    "ad_account_timezone": "America/Los_Angeles",
                    "store_backend_timezone": "Asia/Dhaka",
                },
            },
        },
    )
    assert res["ok"] is True
    data = res["data"]
    audit = data["chapter21_governance_cfs_privacy_billing_audit"]
    assert audit["overall_passed"] is False
    assert audit["scaling_blocked"] is True
    assert any("CH21_CFS_DELIVERY_PENALTY" in f for f in audit["priority_fix_plan"])
    assert any("CH21_TIMEZONE_MISMATCH" in f for f in audit["priority_fix_plan"])

    blockers = data["five_gate_preview"]["failed_gates"]
    assert any(
        "GATE_5_CHAPTER_BLOCKER" in g and "CH21_GOVERNANCE_CFS_PRIVACY_BILLING" in g
        for g in blockers
    )
    treatments = data["queued_treatments"]
    ch21_treatments = [t for t in treatments if t["action_id"].startswith("CH21_T")]
    assert len(ch21_treatments) >= 2
    assert all(t["default_status"] == "PAUSED" for t in ch21_treatments)
    assert all(t["requires_hitl_approval"] is True for t in ch21_treatments)


def test_ch21_edge_cases_inf_nan_empty_and_arch_gate() -> None:
    auditor = Chapter21GovernanceCfsPrivacyBillingAuditor()

    for bad in (Decimal("NaN"), Decimal("Infinity"), Decimal("-Infinity")):
        with pytest.raises(ValidationError):
            CustomerFeedbackScoreInput(cfs_score=bad)  # type: ignore[arg-type]
        with pytest.raises(ValidationError):
            SpecialAdCategoryInput(targeting_radius_miles=bad)  # type: ignore[arg-type]
        with pytest.raises(ValidationError):
            BillingBmOwnershipInput(monthly_spend_usd=bad)  # type: ignore[arg-type]

    empty_report = auditor.audit(
        Chapter21GovernanceCfsPrivacyBillingInput(ad_account_id="act_empty")
    )
    assert empty_report.overall_passed is True
    assert empty_report.scaling_blocked is False
    assert len(empty_report.warnings) == 1

    # Web Gemini review fixes:
    # 1. Empty/whitespace timezone or currency rejected
    with pytest.raises(ValidationError):
        BillingBmOwnershipInput(ad_account_timezone="   ")
    with pytest.raises(ValidationError):
        BillingBmOwnershipInput(store_backend_currency="")

    # 2. Zero baseline CPM returns quantized Decimal("0.00")
    zero_base = auditor.audit_customer_feedback(
        CustomerFeedbackScoreInput(cpm_baseline_usd=Decimal("0"))
    )
    assert str(zero_base.cpm_multiplier) == "0.00"

    # 3. Over-declared Special Ad Category on NONE vertical fails
    over_declared = auditor.audit_special_ad_category(
        SpecialAdCategoryInput(declared_vertical="NONE", selected_special_ad_category="HOUSING")
    )
    assert over_declared.passed is False
    assert "CH21_SPECIAL_AD_CATEGORY_UNNECESSARILY_ENABLED" in "\n".join(over_declared.findings)

    # 4. Adversarial probes (21.1 rounding & CPM inflation, 21.2 CCPA region privacy,
    #    21.3 None radius, 21.4 unverified BM & bank pre-approval) must all fail-closed & block scaling
    r_cfs_round = auditor.run_audit(
        Chapter21GovernanceCfsPrivacyBillingInput(
            ad_account_id="act_315927032853094",
            customer_feedback=CustomerFeedbackScoreInput(
                cfs_score=Decimal("2.995"),
                days_since_last_cfs_audit=10,
                exaggerated_claims_removed=True,
                high_complaint_products_paused=True,
                tracking_notifications_enabled=True,
                happy_call_48h_enabled=True,
            ),
        )
    )
    assert r_cfs_round.overall_passed is False
    assert r_cfs_round.customer_feedback_audit is not None
    assert r_cfs_round.customer_feedback_audit.tier == "WARNING_ZONE"
    assert str(r_cfs_round.customer_feedback_audit.cfs_score) == "2.99"

    r_cfs_cpm = auditor.run_audit(
        Chapter21GovernanceCfsPrivacyBillingInput(
            ad_account_id="act_315927032853094",
            customer_feedback=CustomerFeedbackScoreInput(
                cfs_score=Decimal("2.75"),
                days_since_last_cfs_audit=10,
                cpm_current_usd=Decimal("24.00"),
                cpm_baseline_usd=Decimal("10.00"),
                exaggerated_claims_removed=True,
                high_complaint_products_paused=True,
                tracking_notifications_enabled=True,
                happy_call_48h_enabled=True,
            ),
        )
    )
    assert r_cfs_cpm.scaling_blocked is True

    r_ccpa = auditor.run_audit(
        Chapter21GovernanceCfsPrivacyBillingInput(
            ad_account_id="act_315927032853094",
            privacy_ldu=PrivacyLduComplianceInput(
                serves_eu_uk_gdpr=False,
                serves_us_ccpa=True,
                shopify_region_privacy_enabled=False,
                ldu_mode="AUTO_GEO_0_0",
                ca_opt_out_sends_ldu=True,
                non_regulated_regions_ldu_active=False,
            ),
        )
    )
    assert r_ccpa.overall_passed is False
    assert r_ccpa.scaling_blocked is True

    r_radius_none = auditor.run_audit(
        Chapter21GovernanceCfsPrivacyBillingInput(
            ad_account_id="act_315927032853094",
            special_ad_category=SpecialAdCategoryInput(
                declared_vertical="HOUSING",
                selected_special_ad_category="CREDIT",
                targeting_radius_miles=None,
                targeting_radius_km=None,
                age_18_65_gender_all_locked=True,
                uses_standard_lookalike=False,
                uses_special_ad_audience=True,
                special_ad_audience_seeded_with_qualified=True,
                creative_led_filtering_enabled=True,
                instant_form_conditional_logic_enabled=True,
            ),
        )
    )
    assert r_radius_none.overall_passed is False
    assert r_radius_none.scaling_blocked is True
    assert r_radius_none.special_ad_category_audit is not None
    assert "CH21_SPECIAL_AD_RADIUS_MISSING" in "\n".join(r_radius_none.special_ad_category_audit.findings)

    r_bank = auditor.run_audit(
        Chapter21GovernanceCfsPrivacyBillingInput(
            ad_account_id="act_315927032853094",
            billing_bm_ownership=BillingBmOwnershipInput(
                client_owns_verified_bm=True,
                assets_in_client_bm=True,
                agency_uses_partner_access=True,
                business_info_verified=False,
                valid_payment_methods_count=2,
                backup_card_different_bank=True,
                bank_preapproved_facebk_charges=False,
                payment_failed_last_30d=False,
                ad_account_timezone="Asia/Dhaka",
                store_backend_timezone="Asia/Dhaka",
                ad_account_currency="USD",
                store_backend_currency="USD",
            ),
        )
    )
    assert r_bank.overall_passed is False
    assert r_bank.scaling_blocked is True

    repo_root = Path(__file__).resolve().parents[2]
    src_root = repo_root / "src" / "cortexa"
    gate = ArchitectureAndAntiGamingGate(src_root)

    mod_path = src_root / "session" / "chapter21_governance_cfs_privacy_billing_auditor.py"
    violations = gate.audit_source_text(
        mod_path.read_text(encoding="utf-8"),
        virtual_rel_path="session/chapter21_governance_cfs_privacy_billing_auditor.py",
        check_mock=True,
    )
    assert violations == [], f"arch_gate violations in chapter21 auditor: {violations}"

    test_violations = gate.audit_source_text(
        Path(__file__).read_text(encoding="utf-8"),
        virtual_rel_path="tests/integration/test_chapter21_governance_cfs_privacy_billing_auditor.py",
        check_mock=True,
    )
    assert test_violations == [], f"arch_gate violations in chapter21 test: {test_violations}"
