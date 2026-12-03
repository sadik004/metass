from __future__ import annotations

from decimal import Decimal

import httpx

from cortexa.session.chapter2_live_clients import (
    build_chapter3_input_from_v27,
    preflight_token_scopes,
)
from cortexa.session.meta_ads_browser_bridge import MetaAdsBrowserBridge


def test_preflight_token_scopes_uses_bearer_header_never_query_secret() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert "access_token" not in str(request.url)
        assert request.headers.get("Authorization") == "Bearer test_token_123"
        if request.url.path.endswith("/me/permissions"):
            return httpx.Response(
                200,
                json={
                    "data": [
                        {"permission": "ads_read", "status": "granted"},
                        {"permission": "business_management", "status": "declined"},
                    ]
                },
            )
        return httpx.Response(404)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        report = preflight_token_scopes(
            "test_token_123",
            required_scopes=("ads_read", "business_management"),
            http_client=client,
        )

    assert report.is_valid is True
    assert report.source == "me/permissions"
    assert report.has_ads_read is True
    assert report.has_business_management is False
    assert report.can_read_insights is True
    assert report.can_read_domains is False
    assert report.missing_scopes == ["business_management"]


def test_build_chapter3_input_from_v27_maps_decimal_and_prevents_alias_triple_count() -> None:
    adset_payload = {
        "id": "120254636633510387",
        "daily_budget": "5000",  # $50.00
        "bid_amount": "2000",    # $20.00
        "bid_strategy": "COST_CAP",
        "optimization_goal": "PURCHASE",
        "learning_stage_info": {"status": "FAIL", "conversions": 12},
    }
    ad_insights = {
        "ad_id": "ad_999",
        "spend": "200.00",
        "impressions": "10000",
        "quality_ranking": "ABOVE_AVERAGE",
        "engagement_rate_ranking": "AVERAGE",
        "conversion_rate_ranking": "BELOW_AVERAGE_20",
        # Overlapping aliases for the same 10 orders: must NOT sum to 30!
        "actions": [
            {"action_type": "purchase", "value": "10"},
            {"action_type": "offsite_conversion.fb_pixel_purchase", "value": "10"},
            {"action_type": "omni_purchase", "value": "10"},
        ],
        "action_values": [
            {"action_type": "purchase", "value": "900.00"},
            {"action_type": "omni_purchase", "value": "900.00"},
        ],
    }
    baseline = {
        "impressions": "10000",
        "spend": "200.00",
        "cpm": "20.00",
        "ctr": "2.00",
        "clicks": "200",
        "frequency": "1.5",
        "actions": [{"action_type": "purchase", "value": "10"}],
    }
    current = {
        "adset_id": "120254636633510387",
        "impressions": "10000",
        "spend": "420.00",
        "cpm": "42.00",
        "ctr": "0.95",
        "clicks": "95",
        "frequency": "3.8",
        "actions": [{"action_type": "purchase", "value": "4"}],
        "auction_overlap_pct": "32.00",
        "first_time_impression_ratio_pct": "28.00",
    }

    ch3_inp = build_chapter3_input_from_v27(
        "315927032853094",
        adset_payload=adset_payload,
        ad_insights_payload=ad_insights,
        adset_insights_baseline=baseline,
        adset_insights_current=current,
        target_cpa=Decimal("25.00"),
        target_roas=Decimal("3.00"),
    )

    assert ch3_inp.ad_account_id == "act_315927032853094"
    assert ch3_inp.learning_phase.learning_status == "LEARNING_LIMITED"
    assert ch3_inp.learning_phase.daily_budget == Decimal("50.00")
    assert ch3_inp.learning_phase.conversions_7d == 12
    assert ch3_inp.ecpm_rankings.cpa == Decimal("20.00")
    assert ch3_inp.ecpm_rankings.roas == Decimal("4.50")
    assert ch3_inp.cpm_spike.auction_overlap_pct == Decimal("32.00")

    report = MetaAdsBrowserBridge.audit_chapter3_auction(ch3_inp)
    assert report.overall_passed is False
    assert report.learning_phase.passed is False


def test_build_chapter3_input_from_v27_lowest_cost_without_cap_and_zero_spend_safe() -> None:
    adset_payload = {
        "id": "adset_zero",
        "daily_budget": "2500",
        "bid_strategy": "LOWEST_COST_WITHOUT_CAP",
        "learning_stage_info": {"status": "LEARNING", "conversions": 0},
    }
    ch3_inp = build_chapter3_input_from_v27(
        "act_315927032853094",
        adset_payload=adset_payload,
        ad_insights_payload={"ad_id": "ad_zero", "spend": "0", "impressions": "0"},
        adset_insights_baseline={"impressions": "0", "spend": "0", "clicks": "0"},
        adset_insights_current={"impressions": "100", "spend": "0", "clicks": "2"},
    )
    assert ch3_inp.total_value.is_bid_capped is False
    assert ch3_inp.total_value.estimated_action_rate == Decimal("0.0000")
    assert ch3_inp.cpm_spike.baseline_cpm == Decimal("0.01")
