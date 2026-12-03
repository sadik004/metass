from __future__ import annotations

from decimal import Decimal

from cortexa.gateways.meta_hospital_tools import MetaHospitalMcpRouter
from cortexa.session.chapter2_attribution_auditor import (
    AemDomainInput,
    AttributionWindowInput,
    Chapter2AttributionInput,
    IdentityGraphInput,
    LduPrivacyInput,
    OfflineCrmPipelineInput,
)
from cortexa.session.meta_ads_browser_bridge import MetaAdsBrowserBridge


def test_chapter2_crisis_audit_catches_all_six_pillars() -> None:
    inp = Chapter2AttributionInput(
        ad_account_id="act_315927032853094",
        identity_graph=IdentityGraphInput(
            total_events=1000,
            events_with_em=450,
            events_with_ph=300,
            events_with_external_id=100,
            events_with_fbp=800,
            events_with_fbc=250,
            events_with_ip_ua=900,
            hashed_fbc_or_fbp_detected=True,
        ),
        attribution_window=AttributionWindowInput(
            active_windows=["7d_click", "7d_view"],
            click_7d_conversions=100,
            click_1d_conversions=40,
            view_1d_conversions=120,
            click_7d_revenue=Decimal("10000.00"),
            view_1d_revenue=Decimal("12000.00"),
            ga4_meta_utm_conversions=50,
            ga4_meta_utm_revenue=Decimal("5000.00"),
            store_total_orders=250,
            store_total_revenue=Decimal("25000.00"),
            utm_template_present=False,
        ),
        aem_domain=AemDomainInput(
            primary_domain="shop.example.com",
            domain_verified=False,
            verification_method="none",
            configured_aem_events=["PageView", "AddToCart"],
            purchase_event_priority_rank=None,
            pixel_firing_domains=["shop.example.com", "checkout.other.com"],
        ),
        offline_crm=OfflineCrmPipelineInput(
            total_crm_leads_30d=200,
            events_uploaded_30d=150,
            matched_events_30d=45,
            median_upload_lag_hours=Decimal("48.00"),
            max_upload_lag_hours=Decimal("200.00"),
            lead_id_present_pct=Decimal("40.00"),
            ctwa_clid_present_pct=Decimal("0.00"),
            uses_conversion_leads_goal=True,
            action_source="system_generated",
        ),
        ldu_privacy=LduPrivacyInput(
            total_events=1000,
            ldu_flagged_events=950,
            us_regulated_state_events=150,
            data_processing_options=["LDU"],
            data_processing_options_country=1,
            data_processing_options_state=1000,
            geo_auto_detect_enabled=False,
        ),
    )

    rep = MetaAdsBrowserBridge.audit_chapter2_attribution(inp)
    assert rep.overall_passed is False
    assert rep.identity_graph.passed is False
    assert rep.attribution_window.passed is False
    assert rep.aem_domain.passed is False
    assert rep.offline_crm is not None and rep.offline_crm.passed is False
    assert rep.ldu_privacy.passed is False
    assert len(rep.priority_fix_plan) >= 3


def test_chapter2_clean_pass_and_mcp_diagnose_wiring() -> None:
    clean_inp = Chapter2AttributionInput(
        ad_account_id="act_315927032853094",
        identity_graph=IdentityGraphInput(
            total_events=1000,
            events_with_em=920,
            events_with_ph=880,
            events_with_external_id=950,
            events_with_fbp=960,
            events_with_fbc=780,
            events_with_ip_ua=990,
            cross_device_match_rate_pct=Decimal("82.00"),
        ),
        attribution_window=AttributionWindowInput(
            active_windows=["7d_click", "1d_view"],
            click_7d_conversions=180,
            click_1d_conversions=110,
            view_1d_conversions=20,
            click_7d_revenue=Decimal("18000.00"),
            view_1d_revenue=Decimal("2000.00"),
            ga4_meta_utm_conversions=155,
            ga4_meta_utm_revenue=Decimal("15500.00"),
            store_total_orders=300,
            store_total_revenue=Decimal("30000.00"),
            utm_template_present=True,
        ),
        aem_domain=AemDomainInput(
            primary_domain="shop.example.com",
            domain_verified=True,
            verification_method="dns_txt",
            configured_aem_events=["Purchase", "InitiateCheckout", "AddToCart", "ViewContent"],
            purchase_event_priority_rank=1,
            value_optimization_enabled=True,
            pixel_firing_domains=["shop.example.com"],
            business_manager_owner_matched=True,
        ),
        ldu_privacy=LduPrivacyInput(
            total_events=1000,
            ldu_flagged_events=140,
            us_regulated_state_events=140,
            data_processing_options=["LDU"],
            data_processing_options_country=0,
            data_processing_options_state=0,
            geo_auto_detect_enabled=True,
        ),
    )

    rep = MetaAdsBrowserBridge.audit_chapter2_attribution(clean_inp)
    assert rep.overall_passed is True

    router = MetaHospitalMcpRouter(meta_access_token="dummy_token")
    out = router.handle_tool_call(
        "meta_hospital_diagnose",
        {
            "ad_account_id": "act_315927032853094",
            "total_spend": "5000.00",
            "total_revenue": "20000.00",
            "total_orders": 200,
            "cogs_per_order": "35.00",
            "emq_score": "8.6",
            "dedup_rate_pct": "97.5",
            "cfs_score": "4.6",
            "attribution_telemetry": clean_inp.model_dump(mode="json"),
        },
    )
    assert out["ok"] is True
    assert out["data"]["chapter2_attribution_audit"]["overall_passed"] is True


def test_diagnose_injects_ad_account_id_and_propagates_deprecated_view_gate() -> None:
    router = MetaHospitalMcpRouter(meta_access_token="dummy_token")
    out = router.handle_tool_call(
        "meta_hospital_diagnose",
        {
            "ad_account_id": "act_999",
            "total_spend": "5000.00",
            "total_revenue": "20000.00",
            "total_orders": 200,
            "cogs_per_order": "35.00",
            "emq_score": "8.6",
            "dedup_rate_pct": "97.5",
            "cfs_score": "4.6",
            "attribution_telemetry": {
                "identity_graph": {"total_events": 100, "events_with_em": 90, "events_with_ph": 90, "events_with_external_id": 90, "events_with_fbp": 95, "events_with_ip_ua": 95},
                "attribution_window": {"active_windows": ["7d_click", "7d_view"], "click_7d_conversions": 80, "view_1d_conversions": 10},
                "aem_domain": {"primary_domain": "shop.example.com", "domain_verified": True, "verification_method": "dns_txt", "configured_aem_events": ["Purchase"], "purchase_event_priority_rank": 1, "pixel_firing_domains": ["shop.example.com"]},
                "ldu_privacy": {"total_events": 100, "ldu_flagged_events": 10, "us_regulated_state_events": 10, "data_processing_options": ["LDU"], "geo_auto_detect_enabled": True},
            },
        },
    )
    assert out["ok"] is True
    assert out["data"]["chapter2_attribution_audit"]["ad_account_id"] == "act_999"
    assert len(out["data"]["five_gate_preview"]["failed_gates"]) >= 1


def test_aem_domain_traffic_permissions_allowlist_and_rogue_domain_fail() -> None:
    from cortexa.session.chapter2_attribution_auditor import AemDomainInput, Chapter2AttributionAuditor

    auditor = Chapter2AttributionAuditor()
    # Allowlist disabled -> TRAFFIC_PERMISSIONS_ALLOWLIST_MISSING (high) -> passed=False
    res_no_allowlist = auditor.audit_aem_domain(
        AemDomainInput(
            primary_domain="shop.example.com",
            domain_verified=True,
            verification_method="dns_txt",
            configured_aem_events=["Purchase"],
            purchase_event_priority_rank=1,
            pixel_firing_domains=["shop.example.com"],
            traffic_permissions_allowlist_enabled=False,
        )
    )
    assert res_no_allowlist.passed is False
    assert any(f.code == "TRAFFIC_PERMISSIONS_ALLOWLIST_MISSING" for f in res_no_allowlist.findings)

    # Rogue domain not in allowed_domains -> UNVERIFIED_FIRING_DOMAINS (high) -> passed=False
    res_rogue = auditor.audit_aem_domain(
        AemDomainInput(
            primary_domain="shop.example.com",
            domain_verified=True,
            verification_method="dns_txt",
            configured_aem_events=["Purchase"],
            purchase_event_priority_rank=1,
            pixel_firing_domains=["shop.example.com", "rogue-staging.example.com"],
            traffic_permissions_allowlist_enabled=True,
            allowed_domains=["shop.example.com"],
        )
    )
    assert res_rogue.passed is False
    assert res_rogue.unauthorized_firing_domains == ["rogue-staging.example.com"]
    assert any(f.code == "UNVERIFIED_FIRING_DOMAINS" and f.severity == "high" for f in res_rogue.findings)


def test_meta_marketing_api_client_retry_fast_fail_pagination_and_windows() -> None:
    import httpx
    import pytest
    from cortexa.session.chapter2_live_clients import ExternalApiError, MetaMarketingApiClient

    attempts = {"insights": 0, "adsets": 0}
    slept: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/insights"):
            attempts["insights"] += 1
            if attempts["insights"] == 1:
                return httpx.Response(429, json={"error": {"code": 4, "message": "Rate limit", "fbtrace_id": "T1"}})
            if attempts["insights"] == 2:
                return httpx.Response(
                    200,
                    json={
                        "data": [{"spend": "100.50", "actions": []}],
                        "paging": {"cursors": {"after": "CUR2"}, "next": "https://graph.facebook.com/next"},
                    },
                )
            return httpx.Response(200, json={"data": [{"spend": "200.25", "actions": []}]})
        if request.url.path.endswith("/owned_domains"):
            return httpx.Response(403, json={"error": {"code": 200, "message": "Missing permission", "fbtrace_id": "T403"}})
        if request.url.path.endswith("/adsets"):
            attempts["adsets"] += 1
            return httpx.Response(200, json={"data": [{"id": "1", "name": "AdSet1", "status": "PAUSED", "attribution_spec": []}]})
        return httpx.Response(404)

    client = MetaMarketingApiClient(
        access_token="EAATest",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        max_retries=2,
        sleep_ms_fn=slept.append,
    )
    rows = client.get_account_insights("315927032853094")
    assert [r.spend for r in rows] == [Decimal("100.50"), Decimal("200.25")]
    assert len(slept) == 1

    with pytest.raises(ExternalApiError) as exc_info:
        client.get_owned_domains("1681207548938914")
    assert exc_info.value.status_code == 403
    assert exc_info.value.fbtrace_id == "T403"

    with pytest.raises(ValueError, match="Deprecated Meta attribution windows"):
        client.get_account_insights("315927032853094", attribution_windows=["7d_click", "7d_view"])

    adsets = client.get_adsets_attribution("act_315927032853094")
    assert len(adsets) == 1 and adsets[0].status == "PAUSED"
