"""Graph API v27.0 Read/ETL Gateway and on-demand MCP schema resources for Meta Hospital."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple
from urllib.parse import parse_qs, urlsplit

from cortexa.gateways.meta_capi import MetaGraphV27Client
from cortexa.session.chapter1_signal_auditor import SignalTelemetryInput
from cortexa.session.chapter2_attribution_auditor import Chapter2AttributionInput
from cortexa.session.chapter3_auction_auditor import Chapter3AuctionInput
from cortexa.session.chapter4_bidding_pacing_auditor import Chapter4BiddingPacingInput
from cortexa.session.chapter5_consolidation_auditor import Chapter5StructureInput
from cortexa.session.chapter6_creative_auditor import Chapter6CreativeInput
from cortexa.session.chapter7_budget_scaling_auditor import Chapter7BudgetScalingInput
from cortexa.session.chapter8_incrementality_mer_auditor import Chapter8IncrementalityMerInput
from cortexa.session.chapter9_ops_dashboard_auditor import Chapter9OpsDashboardInput
from cortexa.session.chapter10_security_recovery_auditor import Chapter10SecurityRecoveryInput
from cortexa.session.chapter11_mobile_checkout_utm_speed_auditor import (
    Chapter11MobileCheckoutUtmSpeedInput,
)
from cortexa.session.chapter12_offer_copy_cro_auditor import (
    Chapter12OfferCopyCroInput,
)
from cortexa.session.chapter13_automation_velocity_guardrail_auditor import (
    Chapter13AutomationVelocityInput,
)
from cortexa.session.chapter14_annual_growth_blueprint_auditor import (
    Chapter14AnnualGrowthBlueprintInput,
)
from cortexa.session.chapter15_sgtm_datalayer_dedup_auditor import (
    Chapter15SgtmDatalayerDedupInput,
)
from cortexa.session.chapter16_itp_bot_crm_emq_auditor import (
    Chapter16ItpBotCrmEmqInput,
)
from cortexa.session.chapter17_multi_business_model_auditor import (
    Chapter17MultiBusinessModelInput,
)
from cortexa.session.chapter18_catalog_dpa_auditor import (
    Chapter18CatalogDpaInput,
)
from cortexa.session.chapter19_unit_economics_cod_incrementality_auditor import (
    Chapter19UnitEconomicsCodIncrementalityInput,
)
from cortexa.session.chapter20_creative_ops_whitelisting_safety_auditor import (
    Chapter20CreativeOpsWhitelistingSafetyInput,
)
from cortexa.session.chapter21_governance_cfs_privacy_billing_auditor import (
    Chapter21GovernanceCfsPrivacyBillingInput,
)
from cortexa.session.chapter22_peak_season_multimarket_api_auditor import (
    Chapter22PeakSeasonMultimarketApiInput,
)
from cortexa.session.chapter23_modern_ai_attribution_creative_auditor import (
    Chapter23ModernAiAttributionCreativeInput,
)
from cortexa.session.chapter24_specialized_verticals_enterprise_scaling_auditor import (
    Chapter24SpecializedVerticalsInput,
)
from cortexa.session.chapter25_enterprise_governance_billing_api_v27_auditor import (
    Chapter25EnterpriseGovernanceInput,
)

_ZERO = Decimal("0")
_Q2 = Decimal("0.01")
_MINOR_DIVISOR = Decimal("100")

CHAPTER_INPUT_MODELS: Dict[str, Any] = {
    "1": SignalTelemetryInput,
    "2": Chapter2AttributionInput,
    "3": Chapter3AuctionInput,
    "4": Chapter4BiddingPacingInput,
    "5": Chapter5StructureInput,
    "6": Chapter6CreativeInput,
    "7": Chapter7BudgetScalingInput,
    "8": Chapter8IncrementalityMerInput,
    "9": Chapter9OpsDashboardInput,
    "10": Chapter10SecurityRecoveryInput,
    "11": Chapter11MobileCheckoutUtmSpeedInput,
    "12": Chapter12OfferCopyCroInput,
    "13": Chapter13AutomationVelocityInput,
    "14": Chapter14AnnualGrowthBlueprintInput,
    "15": Chapter15SgtmDatalayerDedupInput,
    "16": Chapter16ItpBotCrmEmqInput,
    "17": Chapter17MultiBusinessModelInput,
    "18": Chapter18CatalogDpaInput,
    "19": Chapter19UnitEconomicsCodIncrementalityInput,
    "20": Chapter20CreativeOpsWhitelistingSafetyInput,
    "21": Chapter21GovernanceCfsPrivacyBillingInput,
    "22": Chapter22PeakSeasonMultimarketApiInput,
    "23": Chapter23ModernAiAttributionCreativeInput,
    "24": Chapter24SpecializedVerticalsInput,
    "25": Chapter25EnterpriseGovernanceInput,
}


def _d(val: Any, default: str = "0") -> Decimal:
    if val is None or val == "":
        return Decimal(default)
    try:
        d = Decimal(str(val))
        return d if d.is_finite() else Decimal(default)
    except (InvalidOperation, ValueError, TypeError):
        return Decimal(default)


def _minor_to_major(raw_minor: Any) -> Decimal:
    return (_d(raw_minor) / _MINOR_DIVISOR).quantize(_Q2, rounding=ROUND_HALF_UP)


def _extract_purchase_metrics(
    actions: Sequence[Mapping[str, Any]],
    action_values: Sequence[Mapping[str, Any]],
) -> Tuple[int, Decimal]:
    """Deduplicate omni_purchase vs purchase; strictly prefer omni_purchase when present."""
    action_map: Dict[str, int] = {}
    for row in actions:
        atype = str(row.get("action_type", "")).strip()
        if atype:
            action_map[atype] = int(_d(row.get("value", 0)))

    val_map: Dict[str, Decimal] = {}
    for row in action_values:
        atype = str(row.get("action_type", "")).strip()
        if atype:
            val_map[atype] = _d(row.get("value", "0"))

    if "omni_purchase" in action_map or "omni_purchase" in val_map:
        orders = action_map.get("omni_purchase", 0)
        revenue = val_map.get("omni_purchase", _ZERO)
        return orders, revenue.quantize(_Q2, rounding=ROUND_HALF_UP)

    if "purchase" in action_map or "purchase" in val_map:
        orders = action_map.get("purchase", 0)
        revenue = val_map.get("purchase", _ZERO)
        return orders, revenue.quantize(_Q2, rounding=ROUND_HALF_UP)

    orders = action_map.get("offsite_conversion.fb_pixel_purchase", 0)
    revenue = val_map.get("offsite_conversion.fb_pixel_purchase", _ZERO)
    return orders, revenue.quantize(_Q2, rounding=ROUND_HALF_UP)


def get_chapter_schema_resource(uri: str) -> Dict[str, Any]:
    """Return Pydantic v2 JSON schema on demand for metas://schemas/chapter/{1..25}."""
    prefix = "metas://schemas/chapter/"
    if not uri.startswith(prefix):
        raise ValueError(f"Unsupported schema resource URI: {uri!r}")
    chapter_key = uri[len(prefix):].strip().lower()
    if chapter_key == "index":
        return {
            "uri": uri,
            "chapters": {k: f"{prefix}{k}" for k in sorted(CHAPTER_INPUT_MODELS.keys(), key=int)},
        }
    model_cls = CHAPTER_INPUT_MODELS.get(chapter_key)
    if model_cls is None:
        raise ValueError(f"Unknown chapter schema '{chapter_key}'; valid chapters: 1..25")
    return {
        "uri": uri,
        "chapter": int(chapter_key),
        "model": model_cls.__name__,
        "schema": model_cls.model_json_schema(),
    }


class MetaInsightsReadGateway:
    """Paginated Graph API v27.0 read/ETL gateway for live Meta Hospital diagnosis."""

    def __init__(self, client: MetaGraphV27Client, *, max_pages: int = 25) -> None:
        self._client = client
        self._max_pages = max(1, int(max_pages))

    def _paginate(self, path: str, params: Mapping[str, Any]) -> List[Dict[str, Any]]:
        rows: List[Dict[str, Any]] = []
        current_path = path
        current_params: Dict[str, Any] = dict(params)

        for _ in range(self._max_pages):
            resp = self._client.request("GET", current_path, params=current_params)
            data = resp.get("data")
            if isinstance(data, list):
                rows.extend(item for item in data if isinstance(item, dict))
            next_url = ((resp.get("paging") or {}).get("next") or "").strip()
            if not next_url:
                break
            parsed = urlsplit(next_url)
            rel_path = parsed.path.lstrip("/")
            # Strip version prefix like v27.0/ if present in paging.next
            parts = rel_path.split("/", 1)
            if len(parts) == 2 and parts[0].startswith("v") and "." in parts[0]:
                rel_path = parts[1]
            current_path = rel_path
            qs = parse_qs(parsed.query)
            qs.pop("access_token", None)
            current_params = {k: v[0] if len(v) == 1 else v for k, v in qs.items()}
        return rows

    def fetch_account_telemetry(
        self,
        ad_account_id: str,
        *,
        date_preset: str = "last_7d",
        cogs_per_order: Decimal = _ZERO,
        shipping_and_fees_per_order: Decimal = _ZERO,
    ) -> Tuple[Dict[str, Any], List[str]]:
        """Fetch and normalize live Graph API v27.0 telemetry for DiagnosisInput + Ch 4/5/6."""
        clean_id = ad_account_id.strip().removeprefix("act_")
        act_path = f"act_{clean_id}"
        warnings: List[str] = []

        account_info = self._client.request(
            "GET",
            act_path,
            params={"fields": "id,amount_spent,spend_cap,account_status"},
        )
        insights_rows = self._paginate(
            f"{act_path}/insights",
            {
                "fields": "spend,impressions,clicks,actions,action_values,frequency,ctr",
                "date_preset": date_preset,
            },
        )
        campaigns = self._paginate(
            f"{act_path}/campaigns",
            {
                "fields": "id,name,objective,status,effective_status,daily_budget,lifetime_budget,smart_promotion_type,bid_strategy",
                "limit": 100,
            },
        )
        adsets = self._paginate(
            f"{act_path}/adsets",
            {
                "fields": "id,name,campaign_id,status,effective_status,daily_budget,learning_stage_info,optimization_goal",
                "limit": 100,
            },
        )

        total_spend = _ZERO
        total_revenue = _ZERO
        total_orders = 0
        for row in insights_rows:
            total_spend += _d(row.get("spend"))
            orders, rev = _extract_purchase_metrics(
                row.get("actions") or (),
                row.get("action_values") or (),
            )
            total_orders += orders
            total_revenue += rev

        spend_cap_major = _minor_to_major(account_info.get("spend_cap"))
        amount_spent_major = _minor_to_major(account_info.get("amount_spent"))

        active_campaigns = [
            c for c in campaigns if str(c.get("effective_status") or c.get("status") or "").upper() == "ACTIVE"
        ]
        active_adsets = [
            a for a in adsets if str(a.get("effective_status") or a.get("status") or "").upper() == "ACTIVE"
        ]
        learning_limited_count = sum(
            1
            for a in active_adsets
            if str(((a.get("learning_stage_info") or {}).get("status") or "")).upper() == "LEARNING_LIMITED"
        )

        if not insights_rows:
            warnings.append(f"Graph API returned 0 insights rows for {act_path} ({date_preset}).")
        warnings.append(
            "Graph API ETL cannot read COGS, EMQ, Dedup%, or CFS directly; supply overrides or Mode A bridge."
        )

        hydrated: Dict[str, Any] = {
            "ad_account_id": ad_account_id,
            "total_spend": str(total_spend.quantize(_Q2, rounding=ROUND_HALF_UP)),
            "total_revenue": str(total_revenue.quantize(_Q2, rounding=ROUND_HALF_UP)),
            "total_orders": total_orders,
            "cogs_per_order": str(cogs_per_order),
            "shipping_and_fees_per_order": str(shipping_and_fees_per_order),
            "etl_summary": {
                "date_preset": date_preset,
                "active_campaigns_count": len(active_campaigns),
                "active_adsets_count": len(active_adsets),
                "learning_limited_adsets_count": learning_limited_count,
                "account_spend_cap": str(spend_cap_major),
                "account_amount_spent": str(amount_spent_major),
            },
        }
        return hydrated, warnings
