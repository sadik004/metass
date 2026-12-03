"""Integration tests for Chapter 11: Mobile Checkout, UTM Tracking & Landing Page Speed."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from cortexa.contracts.arch_gate import ArchitectureAndAntiGamingGate
from cortexa.gateways.meta_hospital_tools import MetaHospitalMcpRouter
from cortexa.gateways.meta_insights_etl import get_chapter_schema_resource
from cortexa.session.chapter11_mobile_checkout_utm_speed_auditor import (
    Chapter11MobileCheckoutUtmSpeedAuditor,
    Chapter11MobileCheckoutUtmSpeedInput,
    DynamicUtmInput,
    GatewayAttributionInput,
    IabSpeedInput,
    MobileCheckoutInput,
    MobileUxChecklistInput,
    STANDARD_DYNAMIC_UTM_TEMPLATE,
)


def test_chapter11_iab_speed_connect_rate_and_latency() -> None:
    auditor = Chapter11MobileCheckoutUtmSpeedAuditor()

    bad = auditor.audit_iab_speed(
        IabSpeedInput(
            outbound_clicks=500,
            landing_page_views=220,
            lcp_seconds=Decimal("3.40"),
            has_redirect_chain=True,
            hero_image_kb=Decimal("240.00"),
            hero_image_is_webp=False,
            below_fold_lazy_load_enabled=False,
            chat_popup_delay_seconds=Decimal("1.00"),
        )
    )
    assert bad.passed is False
    assert bad.connect_rate_pct == Decimal("44.00")
    assert bad.connect_rate_status == "CRITICAL_DROP_OFF"
    assert bad.bounce_back_tax_risk is True
    assert any("IAB_LOW_CONNECT_RATE" in i for i in bad.issues)
    assert any("IAB_SEVERE_LOAD_LATENCY" in i for i in bad.issues)
    assert any("IAB_REDIRECT_CHAIN_DETECTED" in i for i in bad.issues)
    assert any("IAB_HERO_IMAGE_TOO_LARGE" in i for i in bad.issues)
    assert any("IAB_EARLY_POPUP_OR_CHAT_WIDGET" in i for i in bad.issues)
    assert any("IAB_HERO_IMAGE_NOT_WEBP" in w for w in bad.warnings)
    assert any("IAB_LAZY_LOAD_DISABLED" in w for w in bad.warnings)

    good = auditor.audit_iab_speed(
        IabSpeedInput(
            outbound_clicks=500,
            landing_page_views=450,
            lcp_seconds=Decimal("2.10"),
            has_redirect_chain=False,
            hero_image_kb=Decimal("110.00"),
            hero_image_is_webp=True,
            below_fold_lazy_load_enabled=True,
            chat_popup_delay_seconds=Decimal("8.00"),
        )
    )
    assert good.passed is True
    assert good.connect_rate_pct == Decimal("90.00")
    assert good.connect_rate_status == "OPTIMAL"
    assert good.bounce_back_tax_risk is False


def test_chapter11_dynamic_utm_id_lock_and_macro_resolution() -> None:
    auditor = Chapter11MobileCheckoutUtmSpeedAuditor()

    bad = auditor.audit_dynamic_utm(
        DynamicUtmInput(
            url_parameters_raw=(
                "?utm_source=fb_custom&utm_medium=cpc"
                "&utm_campaign={{campaign.name}}&utm_content={{adset.name}}"
            ),
            observed_live_url="https://shop.example.com/?utm_campaign={{campaign.name}}",
        )
    )
    assert bad.passed is False
    assert bad.has_leading_question_mark is True
    assert "utm_term" in bad.missing_required_params
    assert bad.id_lock_verified is False
    assert bad.unresolved_macros_detected is True
    assert any("UTM_LEADING_QUESTION_MARK" in i for i in bad.issues)
    assert any("UTM_MISSING_REQUIRED_PARAMS" in i for i in bad.issues)
    assert any("UTM_MISSING_DYNAMIC_ID_LOCK" in i for i in bad.issues)
    assert any("UTM_UNRESOLVED_DYNAMIC_MACROS" in i for i in bad.issues)
    assert any("UTM_NON_STANDARD_SOURCE" in w for w in bad.warnings)
    assert any("UTM_NON_STANDARD_MEDIUM" in w for w in bad.warnings)

    good = auditor.audit_dynamic_utm(
        DynamicUtmInput(
            url_parameters_raw=STANDARD_DYNAMIC_UTM_TEMPLATE,
            observed_live_url=(
                "https://shop.example.com/?utm_source=meta&utm_medium=paid_social"
                "&utm_campaign=Eid_Sale_120210&utm_content=Broad_120211&utm_term=Video1_120212"
            ),
        )
    )
    assert good.passed is True
    assert good.id_lock_verified is True
    assert good.unresolved_macros_detected is False
    assert good.missing_required_params == []


def test_chapter11_mobile_checkout_and_gateway_attribution() -> None:
    auditor = Chapter11MobileCheckoutUtmSpeedAuditor()

    bad_checkout = auditor.audit_mobile_checkout(
        MobileCheckoutInput(
            initiate_checkouts=60,
            purchases=8,
            guest_checkout_enabled=False,
            one_page_checkout_enabled=False,
            express_checkout_enabled=False,
            checkout_form_field_count=15,
            has_surprise_shipping_cost=True,
            has_cod_return_trust_badge=False,
            phone_field_numeric_keypad=False,
            checkout_completion_seconds=Decimal("115.00"),
        )
    )
    assert bad_checkout.passed is False
    assert bad_checkout.checkout_to_purchase_rate_pct == Decimal("13.33")
    assert bad_checkout.checkout_abandonment_rate_pct == Decimal("86.67")
    assert bad_checkout.high_friction_detected is True
    assert any("CHECKOUT_HIGH_ABANDONMENT" in i for i in bad_checkout.issues)
    assert any("CHECKOUT_FORCED_REGISTRATION" in i for i in bad_checkout.issues)
    assert any("CHECKOUT_EXCESSIVE_FORM_FIELDS" in i for i in bad_checkout.issues)
    assert any("CHECKOUT_SURPRISE_SHIPPING_COST" in i for i in bad_checkout.issues)
    assert any("CHECKOUT_SLOW_COMPLETION_TIME" in i for i in bad_checkout.issues)

    bad_gateway = auditor.audit_gateway_attribution(
        GatewayAttributionInput(
            uses_redirect_gateway=True,
            configured_redirect_gateways=["https://www.bkash.com/", "sslcommerz.com"],
            ga4_unwanted_referrals=["paypal.com"],
            saves_utm_fbp_fbc_in_pending_order=False,
            fires_capi_purchase_on_payment_webhook=False,
            gateway_referral_share_pct=Decimal("80.00"),
        )
    )
    assert bad_gateway.passed is False
    assert bad_gateway.missing_unwanted_referrals == ["bkash.com", "sslcommerz.com"]
    assert bad_gateway.self_referral_hijacking_detected is True
    assert bad_gateway.server_side_webhook_ready is False
    assert any("GATEWAY_REFERRAL_EXCLUSION_MISSING" in i for i in bad_gateway.issues)
    assert any("GATEWAY_MISSING_PENDING_ORDER_METADATA" in i for i in bad_gateway.issues)
    assert any("GATEWAY_MISSING_WEBHOOK_CAPI_PURCHASE" in i for i in bad_gateway.issues)
    assert any("GATEWAY_SELF_REFERRAL_HIJACKING" in i for i in bad_gateway.issues)

    good_gateway = auditor.audit_gateway_attribution(
        GatewayAttributionInput(
            uses_redirect_gateway=True,
            configured_redirect_gateways=["checkout.bkash.com", "securepay.sslcommerz.com"],
            ga4_unwanted_referrals=["bkash.com", "sslcommerz.com"],
            saves_utm_fbp_fbc_in_pending_order=True,
            fires_capi_purchase_on_payment_webhook=True,
            gateway_referral_share_pct=Decimal("1.20"),
        )
    )
    assert good_gateway.passed is True
    assert good_gateway.missing_unwanted_referrals == []
    assert good_gateway.server_side_webhook_ready is True

    implicit_redirect = auditor.audit_gateway_attribution(
        GatewayAttributionInput(
            configured_redirect_gateways=["bkash.com"],
            ga4_unwanted_referrals=[],
        )
    )
    assert implicit_redirect.passed is False
    assert implicit_redirect.missing_unwanted_referrals == ["bkash.com"]

    ic_mismatch = auditor.audit_mobile_checkout(
        MobileCheckoutInput(initiate_checkouts=10, purchases=15)
    )
    assert any("CHECKOUT_PURCHASES_EXCEED_IC" in w for w in ic_mismatch.warnings)

    hardcoded_placement = auditor.audit_dynamic_utm(
        DynamicUtmInput(
            url_parameters_raw=(
                "utm_source=meta&utm_medium=paid_social"
                "&utm_campaign={{campaign.name}}_{{campaign.id}}"
                "&utm_content={{adset.name}}_{{adset.id}}"
                "&utm_term={{ad.name}}_{{ad.id}}&fb_placement=feed"
            )
        )
    )
    assert any("UTM_MISSING_FB_PLACEMENT" in w for w in hardcoded_placement.warnings)


def test_chapter11_mobile_ux_checklist_and_router_e2e(tmp_path: Path) -> None:
    auditor = Chapter11MobileCheckoutUtmSpeedAuditor()
    ux_bad = auditor.audit_mobile_ux_checklist(
        MobileUxChecklistInput(
            above_the_fold_clear=False,
            sticky_cta_enabled=False,
            pagespeed_lcp_seconds=Decimal("2.90"),
            pagespeed_cls=Decimal("0.18"),
            mobile_cvr_pct=Decimal("1.10"),
        )
    )
    assert ux_bad.passed is False
    assert ux_bad.passed_checks_count == 8
    assert ux_bad.total_checks == 10
    assert ux_bad.pagespeed_core_vitals_passed is False
    assert any("UX_PAGESPEED_LCP_EXCEEDED" in i for i in ux_bad.issues)
    assert any("UX_PAGESPEED_CLS_EXCEEDED" in i for i in ux_bad.issues)
    assert any("MOBILE_LOW_CVR_AUDIT_TRIGGERED" in w for w in ux_bad.warnings)

    router = MetaHospitalMcpRouter(
        meta_access_token="dummy_token",
        state_db_path=str(tmp_path / "ch11_router.sqlite3"),
    )
    schema_11 = router.read_resource("metas://schemas/chapter/11")
    assert schema_11["chapter"] == 11
    assert schema_11["model"] == "Chapter11MobileCheckoutUtmSpeedInput"
    idx = get_chapter_schema_resource("metas://schemas/chapter/index")["chapters"]
    assert "11" in idx
    from cortexa.gateways.meta_hospital_tools import METAS_TOOL_DEFINITIONS

    assert "mobile_checkout_utm_speed_telemetry" in (
        METAS_TOOL_DEFINITIONS[0]["inputSchema"]["properties"]
    )

    diag = router.handle_tool_call(
        "meta_hospital_diagnose",
        {
            "ad_account_id": "act_ch11_fail",
            "total_spend": "1000.00",
            "total_revenue": "5000.00",
            "total_orders": 50,
            "cogs_per_order": "20.00",
            "emq_score": "9.00",
            "dedup_rate_pct": "98.00",
            "cfs_score": "4.50",
            "mobile_checkout_utm_speed_telemetry": {
                "iab_speed": {"outbound_clicks": 500, "landing_page_views": 200, "lcp_seconds": "3.50"},
                "dynamic_utm": {"url_parameters_raw": "utm_source=meta&utm_medium=paid_social"},
                "mobile_checkout": {"initiate_checkouts": 60, "purchases": 8, "guest_checkout_enabled": False},
                "gateway_attribution": {
                    "uses_redirect_gateway": True,
                    "configured_redirect_gateways": ["bkash.com"],
                    "ga4_unwanted_referrals": [],
                    "gateway_referral_share_pct": "75.00",
                },
            },
        },
    )
    assert diag["ok"] is True
    ch11_out = diag["data"]["chapter11_mobile_checkout_utm_speed_audit"]
    assert ch11_out["overall_passed"] is False
    assert ch11_out["scaling_blocked"] is True
    assert any(
        "CH11_MOBILE_CHECKOUT_UTM_SPEED:" in g
        for g in diag["data"]["five_gate_preview"]["failed_gates"]
    )


def test_chapter11_edge_cases_inf_nan_empty_and_arch_gate() -> None:
    auditor = Chapter11MobileCheckoutUtmSpeedAuditor()
    empty_rep = auditor.audit(Chapter11MobileCheckoutUtmSpeedInput())
    assert empty_rep.passed is True
    assert empty_rep.scaling_blocked is False
    assert empty_rep.warnings

    with pytest.raises(ValidationError):
        IabSpeedInput(lcp_seconds=Decimal("NaN"))
    with pytest.raises(ValidationError):
        MobileCheckoutInput(checkout_completion_seconds=Decimal("Infinity"))

    repo_root = Path(__file__).resolve().parents[2]
    src_root = repo_root / "src" / "cortexa"
    gate = ArchitectureAndAntiGamingGate(src_root)

    mod_path = src_root / "session" / "chapter11_mobile_checkout_utm_speed_auditor.py"
    violations = gate.audit_source_text(
        mod_path.read_text(encoding="utf-8"),
        virtual_rel_path="session/chapter11_mobile_checkout_utm_speed_auditor.py",
        check_mock=True,
    )
    assert violations == [], f"arch_gate violations in chapter11 auditor: {violations}"

    test_violations = gate.audit_source_text(
        Path(__file__).read_text(encoding="utf-8"),
        virtual_rel_path="tests/integration/test_chapter11_mobile_checkout_utm_speed_auditor.py",
        check_mock=True,
    )
    assert test_violations == [], f"arch_gate violations in chapter11 test: {test_violations}"


def test_chapter11_live_lab_edge_case_regressions() -> None:
    """Permanent regressions for Chapter 11 Gate C edge-case fixes."""
    auditor = Chapter11MobileCheckoutUtmSpeedAuditor()

    # 1. 11.2 Full URL accidentally pasted into Meta Ads Manager URL parameters box
    utm_full = auditor.audit_dynamic_utm(
        DynamicUtmInput(url_parameters_raw="https://store.example/?utm_source=meta&utm_medium=paid_social")
    )
    assert utm_full.passed is False
    assert any("UTM_FULL_URL_IN_PARAMS_BOX" in iss for iss in utm_full.issues)

    # 2. 11.5 <7/10 UX checklist pass blocks scaling even when pagespeed_lcp_seconds is None
    ux_blocked = auditor.run_audit(
        Chapter11MobileCheckoutUtmSpeedInput(
            ad_account_id="act_ch11_ux",
            mobile_ux_checklist=MobileUxChecklistInput(
                connect_rate_ok=False,
                mobile_4g_load_under_3s=False,
                above_the_fold_clear=False,
                sticky_cta_enabled=False,
            ),
        )
    )
    assert ux_blocked.overall_passed is False
    assert ux_blocked.scaling_blocked is True
