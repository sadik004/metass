# File: E:\Cortexa\src\cortexa\gateways\meta_hospital_tools.py
"""L2 MCP Boundary exposing the 5 coarse-grained 'metas' (Meta Hospital) JSON-RPC 2.0 tools.

Designed for CORTEXA_MCP_PROFILE=metas (and direct tools/call dispatch under core) without
breaching Cortexa's core_chars <= 9500 schema budget.

Tools exposed:
1. meta_hospital_diagnose      - Phase 1 read-only Health Report + 3-Tier Treatment Plan
2. meta_hospital_treat         - Phase 2 5-Gate Fail-Closed executor (status="PAUSED" default)
3. meta_capi_dispatch_safe     - Web + CRM CAPI SHA-256 normalizer & 48h event_id deduplicator
4. meta_ad_library_xray        - v27.0 /ads_archive query + EU/UK coverage-gap escalation hint
5. meta_run_econometrics_colab - Hosted Colab MCP (Robyn MMM / GeoLift / EWMA-CUSUM) runner
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
import json
import logging
import os
from typing import Any, Callable, Dict, FrozenSet, List, Mapping, Optional, Sequence, Tuple

from cortexa.brain.catalog_auction_auditor import SkuTelemetry
from cortexa.brain.meta_hospital_engine import (
    CatalogAuditInput,
    CreativeAuditInput,
    DiagnosisInput,
    MetaHospitalEngine,
    NcacAuditInput,
    OverlapAuditInput,
)
from cortexa.session.chapter1_signal_auditor import Chapter1SignalAuditor, SignalTelemetryInput
from cortexa.session.chapter2_attribution_auditor import (
    Chapter2AttributionAuditor,
    Chapter2AttributionInput,
)
from cortexa.session.chapter3_auction_auditor import (
    Chapter3AuctionAuditor,
    Chapter3AuctionInput,
)
from cortexa.session.chapter4_bidding_pacing_auditor import (
    Chapter4BiddingPacingAuditor,
    Chapter4BiddingPacingInput,
)
from cortexa.session.chapter5_consolidation_auditor import (
    Chapter5StructureAuditor,
    Chapter5StructureInput,
)
from cortexa.session.chapter6_creative_auditor import (
    Chapter6CreativeAuditor,
    Chapter6CreativeInput,
)
from cortexa.session.chapter7_budget_scaling_auditor import (
    Chapter7BudgetScalingAuditor,
    Chapter7BudgetScalingInput,
)
from cortexa.session.chapter8_incrementality_mer_auditor import (
    Chapter8IncrementalityMerAuditor,
    Chapter8IncrementalityMerInput,
)
from cortexa.session.chapter9_ops_dashboard_auditor import (
    Chapter9OpsDashboardAuditor,
    Chapter9OpsDashboardInput,
)
from cortexa.session.chapter10_security_recovery_auditor import (
    Chapter10SecurityRecoveryAuditor,
    Chapter10SecurityRecoveryInput,
)
from cortexa.session.chapter11_mobile_checkout_utm_speed_auditor import (
    Chapter11MobileCheckoutUtmSpeedAuditor,
    Chapter11MobileCheckoutUtmSpeedInput,
)
from cortexa.session.chapter12_offer_copy_cro_auditor import (
    Chapter12OfferCopyCroAuditor,
    Chapter12OfferCopyCroInput,
)
from cortexa.session.chapter13_automation_velocity_guardrail_auditor import (
    Chapter13AutomationVelocityAuditor,
    Chapter13AutomationVelocityInput,
)
from cortexa.session.chapter14_annual_growth_blueprint_auditor import (
    Chapter14AnnualGrowthBlueprintAuditor,
    Chapter14AnnualGrowthBlueprintInput,
)
from cortexa.session.chapter15_sgtm_datalayer_dedup_auditor import (
    Chapter15SgtmDatalayerDedupAuditor,
    Chapter15SgtmDatalayerDedupInput,
)
from cortexa.session.chapter16_itp_bot_crm_emq_auditor import (
    Chapter16ItpBotCrmEmqAuditor,
    Chapter16ItpBotCrmEmqInput,
)
from cortexa.session.chapter17_multi_business_model_auditor import (
    Chapter17MultiBusinessModelAuditor,
    Chapter17MultiBusinessModelInput,
)
from cortexa.session.chapter18_catalog_dpa_auditor import (
    Chapter18CatalogDpaAuditor,
    Chapter18CatalogDpaInput,
)
from cortexa.session.chapter19_unit_economics_cod_incrementality_auditor import (
    Chapter19UnitEconomicsCodIncrementalityAuditor,
    Chapter19UnitEconomicsCodIncrementalityInput,
)
from cortexa.session.chapter20_creative_ops_whitelisting_safety_auditor import (
    Chapter20CreativeOpsWhitelistingSafetyAuditor,
    Chapter20CreativeOpsWhitelistingSafetyInput,
)
from cortexa.session.chapter21_governance_cfs_privacy_billing_auditor import (
    Chapter21GovernanceCfsPrivacyBillingAuditor,
    Chapter21GovernanceCfsPrivacyBillingInput,
)
from cortexa.session.chapter22_peak_season_multimarket_api_auditor import (
    Chapter22PeakSeasonMultimarketApiAuditor,
    Chapter22PeakSeasonMultimarketApiInput,
)
from cortexa.session.chapter23_modern_ai_attribution_creative_auditor import (
    Chapter23ModernAiAttributionCreativeAuditor,
    Chapter23ModernAiAttributionCreativeInput,
)
from cortexa.session.chapter24_specialized_verticals_enterprise_scaling_auditor import (
    Chapter24SpecializedVerticalsAuditor,
    Chapter24SpecializedVerticalsInput,
)
from cortexa.session.chapter25_enterprise_governance_billing_api_v27_auditor import (
    Chapter25EnterpriseGovernanceAuditor,
    Chapter25EnterpriseGovernanceInput,
)
from cortexa.contracts.meta_ads_models import (
    BidStrategy,
    BudgetScheduleSpecDTO,
    CapiCustomDataDTO,
    CapiDispatchRequestDTO,
    CapiDispatchResultDTO,
    CapiEventDTO,
    CapiUserDataDTO,
    ColabJobType,
    CrmCapiLeadEventDTO,
    CrmLeadStage,
    HospitalDiagnosisDTO,
    OutcomeSalesResultDTO,
    OutcomeSalesSpecDTO,
    TreatmentActionDTO,
    TreatmentActionType,
    TreatmentTier,
)
from cortexa.contracts.sanitized_logger import SanitizedLogFormatter
from cortexa.gateways.colab_bridge import ColabEconometricsBridge, ColabMcpError
from cortexa.gateways.meta_capi import (
    DeferredQueueProtocol,
    MetaApiError,
    MetaCampaignGateway,
    MetaCapiDispatcher,
    MetaGraphV27Client,
    MetaSagaRollbackError,
)
from cortexa.gateways.meta_insights_etl import (
    MetaInsightsReadGateway,
    get_chapter_schema_resource,
)
from cortexa.gateways.sqlite_state_store import SqliteStateStore, StateStoreProtocol


_logger = logging.getLogger(__name__)
_SANITIZER = SanitizedLogFormatter(tag_mode=True)

_EU_UK_ISO_CODES: FrozenSet[str] = frozenset(
    {
        "AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR", "DE", "GR", "HU",
        "IE", "IT", "LV", "LT", "LU", "MT", "NL", "PL", "PT", "RO", "SK", "SI", "ES",
        "SE", "GB", "UK",
    }
)

METAS_TOOL_NAMES: FrozenSet[str] = frozenset(
    {
        "meta_hospital_diagnose",
        "meta_hospital_treat",
        "meta_capi_dispatch_safe",
        "meta_ad_library_xray",
        "meta_run_econometrics_colab",
    }
)

# Ultra-slim MCP schemas for CORTEXA_MCP_PROFILE=metas
METAS_TOOL_DEFINITIONS: List[Dict[str, Any]] = [
    {
        "name": "meta_hospital_diagnose",
        "description": "Phase 1 Meta Hospital diagnosis: CM2/MER/POAS, Creative Hook/Hold/CFS, NCAC/Stat-Sig, Catalog BCG, Overlap & 3-Tier Treatment Plan.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ad_account_id": {"type": "string"},
                "total_spend": {"type": "string"},
                "total_revenue": {"type": "string"},
                "total_orders": {"type": "integer"},
                "cogs_per_order": {"type": "string"},
                "shipping_and_fees_per_order": {"type": "string", "default": "0"},
                "emq_score": {"type": "string"},
                "dedup_rate_pct": {"type": "string"},
                "cfs_score": {"type": "string"},
                "max_buc_pct": {"type": "string", "default": "0"},
                "creatives": {"type": "array"},
                "ncac_campaigns": {"type": "array"},
                "catalogs": {"type": "array"},
                "overlap_pairs": {"type": "array"},
                "signal_telemetry": {"type": "object"},
                "attribution_telemetry": {"type": "object"},
                "auction_telemetry": {"type": "object"},
                "bidding_telemetry": {"type": "object"},
                "structure_telemetry": {"type": "object"},
                "creative_telemetry": {"type": "object"},
                "budget_scaling_telemetry": {"type": "object"},
                "incrementality_mer_telemetry": {"type": "object"},
                "ops_dashboard_telemetry": {"type": "object"},
                "security_recovery_telemetry": {"type": "object"},
                "mobile_checkout_utm_speed_telemetry": {"type": "object"},
                "offer_copy_cro_telemetry": {"type": "object"},
                "automation_velocity_telemetry": {"type": "object"},
                "annual_growth_blueprint_telemetry": {"type": "object"},
                "sgtm_datalayer_dedup_telemetry": {"type": "object"},
                "itp_bot_crm_emq_telemetry": {"type": "object"},
                "multi_business_model_telemetry": {"type": "object"},
                "catalog_dpa_telemetry": {"type": "object"},
                "unit_economics_cod_incrementality_telemetry": {"type": "object"},
                "creative_ops_whitelisting_safety_telemetry": {"type": "object"},
                "governance_cfs_privacy_billing_telemetry": {"type": "object"},
                "peak_season_multimarket_api_telemetry": {"type": "object"},
                "modern_ai_attribution_creative_telemetry": {"type": "object"},
                "specialized_verticals_enterprise_scaling_telemetry": {"type": "object"},
                "enterprise_governance_billing_api_v27_telemetry": {"type": "object"},
                "auto_fetch_live": {"type": "boolean", "default": False},
                "date_preset": {"type": "string", "default": "last_7d"},
            },
            "required": ["ad_account_id"],
        },
    },
    {
        "name": "meta_hospital_treat",
        "description": "Phase 2 Meta Hospital executor: enforces 3-Tier 5-Gate Fail-Closed Verifier, PAUSED defaults & Saga rollback.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ad_account_id": {"type": "string"},
                "approved_action_ids": {"type": "array", "items": {"type": "string"}},
                "hitl_approved": {"type": "boolean", "default": False},
                "has_prod_test_event_code": {"type": "boolean", "default": False},
                "uses_deprecated_view_window": {"type": "boolean", "default": False},
                "last_mutation_epoch": {"type": "integer"},
                "campaign_specs": {"type": "object"},
                "budget_schedules": {"type": "object"},
            },
            "required": ["ad_account_id", "approved_action_ids"],
        },
    },
    {
        "name": "meta_capi_dispatch_safe",
        "description": "Dispatch Web or CRM (MQL/SQL/Won) CAPI v27.0 events with SHA-256 PII normalization, unhashed fbc/fbp/lead_id & 48h event_id dedup.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mode": {"type": "string", "enum": ["web", "crm"], "default": "web"},
                "pixel_id": {"type": "string"},
                "is_production": {"type": "boolean", "default": True},
                "test_event_code": {"type": "string"},
                "events": {"type": "array"},
                "crm_event": {"type": "object"},
            },
            "required": ["mode"],
        },
    },
    {
        "name": "meta_ad_library_xray",
        "description": "Query v27.0 /ads_archive with explicit fields and flag non-EU/UK commercial coverage gaps for Mode A stealth fallback.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ad_reached_countries": {"type": "array", "items": {"type": "string"}},
                "ad_type": {"type": "string", "default": "ALL"},
                "ad_active_status": {"type": "string", "default": "ACTIVE"},
                "search_terms": {"type": "string"},
                "search_page_ids": {"type": "array", "items": {"type": "string"}},
                "limit": {"type": "integer", "default": 25},
            },
            "required": ["ad_reached_countries"],
        },
    },
    {
        "name": "meta_run_econometrics_colab",
        "description": "Run Robyn MMM, GeoLift incrementality, or EWMA/CUSUM backtests on Colab MCP (<300s cell, guaranteed delete_runtime).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "job_type": {
                    "type": "string",
                    "enum": ["ROBYN_MMM", "GEOLIFT_INCREMENTALITY", "EWMA_CUSUM_BACKTEST"],
                },
                "dataset": {"type": "object"},
                "always_delete_runtime": {"type": "boolean", "default": True},
            },
            "required": ["job_type", "dataset"],
        },
    },
]


def _dec(raw: Any, default: str = "0") -> Decimal:
    val = default if raw is None or raw == "" else str(raw).strip()
    try:
        d = Decimal(val)
    except InvalidOperation as exc:
        raise ValueError(f"Invalid Decimal input: {raw!r}") from exc
    if not d.is_finite():
        raise ValueError(f"Non-finite Decimal input: {raw!r}")
    return d


class MetaAdsExecutionAdapter:
    """Composite L2 adapter satisfying MetaExecutionGatewayProtocol for MetaHospitalEngine."""

    def __init__(self, campaign_gw: MetaCampaignGateway, capi_dispatcher: MetaCapiDispatcher) -> None:
        self._campaign = campaign_gw
        self._capi = capi_dispatcher

    def pause_object(self, object_id: str) -> Dict[str, Any]:
        return self._campaign.pause_object(object_id)

    def create_outcome_sales_campaign(
        self,
        spec: OutcomeSalesSpecDTO,
        *,
        gross_margin_ratio: Optional[Decimal] = None,
    ) -> OutcomeSalesResultDTO:
        return self._campaign.create_outcome_sales_campaign(spec, gross_margin_ratio=gross_margin_ratio)

    def attach_budget_schedule(self, spec: BudgetScheduleSpecDTO) -> BudgetScheduleSpecDTO:
        return self._campaign.attach_budget_schedule(spec)

    def dispatch_web_events(self, req: CapiDispatchRequestDTO) -> CapiDispatchResultDTO:
        return self._capi.dispatch_web_events(req)

    def dispatch_crm_lead_event(self, ev: CrmCapiLeadEventDTO) -> CapiDispatchResultDTO:
        return self._capi.dispatch_crm_lead_event(ev)


class MetaHospitalMcpRouter:
    """JSON-RPC 2.0 router for the 5 'metas' tools inside CortexaMCPServer."""

    def __init__(
        self,
        *,
        meta_access_token: Optional[str] = None,
        meta_base_url: str = MetaGraphV27Client.DEFAULT_BASE_URL,
        colab_oauth_token: Optional[str] = None,
        colab_quota_project: Optional[str] = None,
        colab_base_url: str = ColabEconometricsBridge.DEFAULT_MCP_URL,
        task_queue: Optional[DeferredQueueProtocol] = None,
        sleeper: Optional[Callable[[float], None]] = None,
        engine: Optional[MetaHospitalEngine] = None,
        state_store: Optional[StateStoreProtocol] = None,
        state_db_path: Optional[str] = None,
        browser_bridge: Optional[Any] = None,
    ) -> None:
        self._meta_token = meta_access_token or os.environ.get("META_ACCESS_TOKEN", "")
        self._meta_base_url = meta_base_url
        self._colab_token = colab_oauth_token or os.environ.get("COLAB_OAUTH_TOKEN", "")
        self._colab_project = colab_quota_project or os.environ.get("COLAB_QUOTA_PROJECT", "")
        self._colab_base_url = colab_base_url
        self._task_queue = task_queue
        self._sleeper = sleeper
        self._engine = engine or MetaHospitalEngine()
        resolved_db = state_db_path or os.environ.get("METAS_STATE_DB_PATH", ":memory:")
        self._state_store: StateStoreProtocol = state_store or SqliteStateStore(resolved_db)
        self._browser_bridge = browser_bridge

        self._client: Optional[MetaGraphV27Client] = None
        self._capi: Optional[MetaCapiDispatcher] = None
        self._campaign_gw: Optional[MetaCampaignGateway] = None
        self._colab: Optional[ColabEconometricsBridge] = None
        self._diagnoses: Dict[str, HospitalDiagnosisDTO] = {}

    def _get_meta_stack(self) -> Tuple[MetaGraphV27Client, MetaCapiDispatcher, MetaCampaignGateway]:
        if self._client is None:
            if not self._meta_token.strip():
                raise ValueError("META_ACCESS_TOKEN is not configured")
            kwargs: Dict[str, Any] = {"base_url": self._meta_base_url}
            if self._sleeper is not None:
                kwargs["sleeper"] = self._sleeper
            self._client = MetaGraphV27Client(self._meta_token, **kwargs)
            self._capi = MetaCapiDispatcher(
                self._client,
                task_queue=self._task_queue,
                state_store=self._state_store,
            )
            self._campaign_gw = MetaCampaignGateway(self._client)
        assert self._capi is not None and self._campaign_gw is not None
        return self._client, self._capi, self._campaign_gw

    @staticmethod
    def read_resource(uri: str) -> Dict[str, Any]:
        """Resolve on-demand MCP schema resources (metas://schemas/chapter/{1..25})."""
        return get_chapter_schema_resource(uri)

    def _get_colab_bridge(self) -> ColabEconometricsBridge:
        if self._colab is None:
            self._colab = ColabEconometricsBridge(
                oauth_access_token=self._colab_token,
                quota_project_id=self._colab_project,
                base_url=self._colab_base_url,
            )
        return self._colab

    @staticmethod
    def format_mcp_text_result(payload: Mapping[str, Any], *, is_error: bool = False) -> Dict[str, Any]:
        """Return an MCP-compliant content block matching CortexaMCPServer._text_result."""
        raw = json.dumps(payload, ensure_ascii=False)
        safe = _SANITIZER.sanitize_message(raw)
        return {"content": [{"type": "text", "text": safe}], "isError": is_error}

    def handle_tool_call(self, name: str, arguments: Mapping[str, Any]) -> Dict[str, Any]:
        """Dispatch any of the 5 metas MCP tools and return a structured JSON-RPC response dict."""
        handlers: Dict[str, Callable[[Mapping[str, Any]], Dict[str, Any]]] = {
            "meta_hospital_diagnose": self._handle_diagnose,
            "meta_hospital_treat": self._handle_treat,
            "meta_capi_dispatch_safe": self._handle_capi_dispatch,
            "meta_ad_library_xray": self._handle_ad_library_xray,
            "meta_run_econometrics_colab": self._handle_colab_econometrics,
        }
        handler = handlers.get(name)
        if handler is None:
            return {
                "ok": False,
                "tool": name,
                "error": f"Unknown metas tool: {name}",
                "warnings": [],
            }
        try:
            data, warnings = handler(arguments)
            return {"ok": True, "tool": name, "data": data, "warnings": warnings}
        except MetaSagaRollbackError as exc:
            _logger.warning("Metas MCP tool %s triggered Saga rollback: %s", name, exc)
            return {
                "ok": False,
                "tool": name,
                "error": _SANITIZER.sanitize_message(str(exc)),
                "rollback_receipt": exc.receipt.to_dict(),
                "warnings": [f"{name} rolled back via Saga"],
            }
        except (ValueError, KeyError, TypeError, MetaApiError, ColabMcpError) as exc:
            _logger.warning("Metas MCP tool %s failed: %s", name, exc)
            return {
                "ok": False,
                "tool": name,
                "error": _SANITIZER.sanitize_message(str(exc)),
                "warnings": [f"{name} aborted cleanly"],
            }

    def _handle_diagnose(self, args: Mapping[str, Any]) -> Tuple[Dict[str, Any], List[str]]:
        merged_args: Dict[str, Any] = dict(args)
        etl_warnings: List[str] = []
        etl_summary: Optional[Dict[str, Any]] = None
        if bool(merged_args.get("auto_fetch_live", False)):
            client, _, _ = self._get_meta_stack()
            etl = MetaInsightsReadGateway(client)
            fetched, etl_warnings = etl.fetch_account_telemetry(
                str(merged_args["ad_account_id"]),
                date_preset=str(merged_args.get("date_preset", "last_7d")),
                cogs_per_order=_dec(merged_args.get("cogs_per_order", "0")),
                shipping_and_fees_per_order=_dec(merged_args.get("shipping_and_fees_per_order", "0")),
            )
            etl_summary = fetched.pop("etl_summary", None)
            for k, v in fetched.items():
                if k not in merged_args or merged_args[k] is None:
                    merged_args[k] = v
            merged_args.setdefault("emq_score", "0")
            merged_args.setdefault("dedup_rate_pct", "0")
            merged_args.setdefault("cfs_score", "0")

        args = merged_args
        creatives = tuple(
            CreativeAuditInput(
                ad_id=str(c["ad_id"]),
                ad_name=str(c.get("ad_name", c["ad_id"])),
                impressions=int(c["impressions"]),
                video_3s_views=int(c.get("video_3s_views", 0)),
                thruplay_views=int(c.get("thruplay_views", 0)),
                link_clicks=int(c.get("link_clicks", 0)),
                spend=_dec(c.get("spend", "0")),
                frequency_7d=_dec(c.get("frequency_7d", "0")),
                is_retargeting=bool(c.get("is_retargeting", False)),
                prior_ctr_pct=_dec(c["prior_ctr_pct"]) if c.get("prior_ctr_pct") is not None else None,
            )
            for c in (args.get("creatives") or ())
        )
        ncac_campaigns = tuple(
            NcacAuditInput(
                campaign_id=str(n["campaign_id"]),
                total_spend=_dec(n["total_spend"]),
                new_customer_orders=int(n["new_customer_orders"]),
                returning_customer_orders=int(n["returning_customer_orders"]),
                new_customer_revenue=_dec(n["new_customer_revenue"]),
                returning_customer_revenue=_dec(n["returning_customer_revenue"]),
                control_conversions=int(n["control_conversions"]),
                control_trials=int(n["control_trials"]),
                variant_conversions=int(n["variant_conversions"]),
                variant_trials=int(n["variant_trials"]),
            )
            for n in (args.get("ncac_campaigns") or ())
        )
        catalogs = tuple(
            CatalogAuditInput(
                catalog_id=str(cat["catalog_id"]),
                label_slot=str(cat.get("label_slot", "custom_label_0")),
                curated_product_set_id=cat.get("curated_product_set_id"),
                skus=tuple(
                    SkuTelemetry(
                        sku_id=str(s["sku_id"]),
                        in_stock=bool(s.get("in_stock", True)),
                        catalog_matched=bool(s.get("catalog_matched", True)),
                        spend=_dec(s.get("spend", "0")),
                        revenue=_dec(s.get("revenue", "0")),
                        cm2_margin_ratio=_dec(s.get("cm2_margin_ratio", "0")),
                        impressions=int(s.get("impressions", 0)),
                        conversions=int(s.get("conversions", 0)),
                    )
                    for s in (cat.get("skus") or ())
                ),
            )
            for cat in (args.get("catalogs") or ())
        )
        overlap_pairs = tuple(
            OverlapAuditInput(
                adset_a_id=str(ov["adset_a_id"]),
                adset_b_id=str(ov["adset_b_id"]),
                overlap_rate_pct=_dec(ov["overlap_rate_pct"]),
                adset_spends=tuple(_dec(x) for x in (ov.get("adset_spends") or ())),
            )
            for ov in (args.get("overlap_pairs") or ())
        )

        ch1_report = None
        raw_sig = args.get("signal_telemetry")
        if isinstance(raw_sig, Mapping):
            ch1_report = Chapter1SignalAuditor().run_audit(
                SignalTelemetryInput.model_validate(dict(raw_sig))
            )

        ch2_report = None
        raw_attr = args.get("attribution_telemetry")
        if isinstance(raw_attr, Mapping):
            attr_payload = {"ad_account_id": str(args["ad_account_id"]), **dict(raw_attr)}
            ch2_report = Chapter2AttributionAuditor().run_audit(
                Chapter2AttributionInput.model_validate(attr_payload)
            )

        has_prod_test_code_leak = bool(args.get("has_prod_test_event_code", False)) or (
            ch1_report is not None and bool(ch1_report.test_events_verification.prod_test_code_leak)
        )
        uses_deprecated_view = bool(args.get("uses_deprecated_view_window", False)) or (
            ch2_report is not None and bool(ch2_report.attribution_window.deprecated_windows_detected)
        )

        ch3_report = None
        raw_auc = args.get("auction_telemetry")
        if isinstance(raw_auc, Mapping):
            auc_payload = {"ad_account_id": str(args["ad_account_id"]), **dict(raw_auc)}
            ch3_report = Chapter3AuctionAuditor().run_audit(
                Chapter3AuctionInput.model_validate(auc_payload)
            )

        ch4_report = None
        raw_bid = args.get("bidding_telemetry")
        if isinstance(raw_bid, Mapping):
            bid_payload = {"ad_account_id": str(args["ad_account_id"]), **dict(raw_bid)}
            ch4_report = Chapter4BiddingPacingAuditor().run_audit(
                Chapter4BiddingPacingInput.model_validate(bid_payload)
            )

        ch5_report = None
        raw_struct = args.get("structure_telemetry")
        if isinstance(raw_struct, Mapping):
            struct_payload = {"ad_account_id": str(args["ad_account_id"]), **dict(raw_struct)}
            ch5_report = Chapter5StructureAuditor().run_audit(
                Chapter5StructureInput.model_validate(struct_payload)
            )
            if not overlap_pairs and ch5_report.overlap_results:
                raw_ov_map = {
                    (str(ov.get("adset_a_id", "")), str(ov.get("adset_b_id", ""))): ov
                    for ov in (raw_struct.get("overlap_pairs") or ())
                }
                overlap_pairs = tuple(
                    OverlapAuditInput(
                        adset_a_id=r.adset_a_id,
                        adset_b_id=r.adset_b_id,
                        overlap_rate_pct=_dec(
                            raw_ov_map[(r.adset_a_id, r.adset_b_id)].get("auction_overlap_rate_pct")
                            or raw_ov_map[(r.adset_a_id, r.adset_b_id)].get("overlap_rate_pct")
                            or "0"
                        ),
                        adset_spends=(),
                    )
                    for r in ch5_report.overlap_results
                    if r.status != "ineligible" and (r.adset_a_id, r.adset_b_id) in raw_ov_map
                )

        ch6_report = None
        raw_creative = args.get("creative_telemetry")
        if isinstance(raw_creative, Mapping):
            creative_payload = {"ad_account_id": str(args["ad_account_id"]), **dict(raw_creative)}
            ch6_report = Chapter6CreativeAuditor().run_audit(
                Chapter6CreativeInput.model_validate(creative_payload)
            )

        ch7_report = None
        raw_scaling = args.get("budget_scaling_telemetry")
        if isinstance(raw_scaling, Mapping):
            scaling_payload = {"ad_account_id": str(args["ad_account_id"]), **dict(raw_scaling)}
            ch7_report = Chapter7BudgetScalingAuditor().run_audit(
                Chapter7BudgetScalingInput.model_validate(scaling_payload)
            )

        ch8_report = None
        raw_inc_mer = args.get("incrementality_mer_telemetry")
        if isinstance(raw_inc_mer, Mapping):
            inc_mer_payload = {"ad_account_id": str(args["ad_account_id"]), **dict(raw_inc_mer)}
            ch8_report = Chapter8IncrementalityMerAuditor().run_audit(
                Chapter8IncrementalityMerInput.model_validate(inc_mer_payload)
            )

        ch9_report = None
        raw_ops = args.get("ops_dashboard_telemetry")
        if isinstance(raw_ops, Mapping):
            ops_payload = {"ad_account_id": str(args["ad_account_id"]), **dict(raw_ops)}
            ch9_report = Chapter9OpsDashboardAuditor().run_audit(
                Chapter9OpsDashboardInput.model_validate(ops_payload)
            )

        ch10_report = None
        raw_sec = args.get("security_recovery_telemetry")
        if isinstance(raw_sec, Mapping):
            sec_payload = {"ad_account_id": str(args["ad_account_id"]), **dict(raw_sec)}
            ch10_report = Chapter10SecurityRecoveryAuditor().run_audit(
                Chapter10SecurityRecoveryInput.model_validate(sec_payload)
            )

        ch11_report = None
        raw_ch11 = args.get("mobile_checkout_utm_speed_telemetry")
        if isinstance(raw_ch11, Mapping):
            ch11_payload = {"ad_account_id": str(args["ad_account_id"]), **dict(raw_ch11)}
            ch11_report = Chapter11MobileCheckoutUtmSpeedAuditor().run_audit(
                Chapter11MobileCheckoutUtmSpeedInput.model_validate(ch11_payload)
            )

        ch12_report = None
        raw_ch12 = args.get("offer_copy_cro_telemetry")
        if isinstance(raw_ch12, Mapping):
            ch12_payload = {"ad_account_id": str(args["ad_account_id"]), **dict(raw_ch12)}
            ch12_report = Chapter12OfferCopyCroAuditor().run_audit(
                Chapter12OfferCopyCroInput.model_validate(ch12_payload)
            )

        ch13_report = None
        raw_ch13 = args.get("automation_velocity_telemetry")
        if isinstance(raw_ch13, Mapping):
            ch13_payload = {"ad_account_id": str(args["ad_account_id"]), **dict(raw_ch13)}
            ch13_report = Chapter13AutomationVelocityAuditor().run_audit(
                Chapter13AutomationVelocityInput.model_validate(ch13_payload)
            )

        ch14_report = None
        raw_ch14 = args.get("annual_growth_blueprint_telemetry")
        if isinstance(raw_ch14, Mapping):
            ch14_payload = {"ad_account_id": str(args["ad_account_id"]), **dict(raw_ch14)}
            ch14_report = Chapter14AnnualGrowthBlueprintAuditor().run_audit(
                Chapter14AnnualGrowthBlueprintInput.model_validate(ch14_payload)
            )

        ch15_report = None
        raw_ch15 = args.get("sgtm_datalayer_dedup_telemetry")
        if isinstance(raw_ch15, Mapping):
            ch15_payload = {"ad_account_id": str(args["ad_account_id"]), **dict(raw_ch15)}
            ch15_report = Chapter15SgtmDatalayerDedupAuditor().run_audit(
                Chapter15SgtmDatalayerDedupInput.model_validate(ch15_payload)
            )

        ch16_report = None
        raw_ch16 = args.get("itp_bot_crm_emq_telemetry")
        if isinstance(raw_ch16, Mapping):
            ch16_payload = {"ad_account_id": str(args["ad_account_id"]), **dict(raw_ch16)}
            ch16_report = Chapter16ItpBotCrmEmqAuditor().run_audit(
                Chapter16ItpBotCrmEmqInput.model_validate(ch16_payload)
            )

        ch17_report = None
        raw_ch17 = args.get("multi_business_model_telemetry")
        if isinstance(raw_ch17, Mapping):
            ch17_payload = {"ad_account_id": str(args["ad_account_id"]), **dict(raw_ch17)}
            ch17_report = Chapter17MultiBusinessModelAuditor().run_audit(
                Chapter17MultiBusinessModelInput.model_validate(ch17_payload)
            )

        ch18_report = None
        raw_ch18 = args.get("catalog_dpa_telemetry")
        if isinstance(raw_ch18, Mapping):
            ch18_payload = {"ad_account_id": str(args["ad_account_id"]), **dict(raw_ch18)}
            ch18_report = Chapter18CatalogDpaAuditor().run_audit(
                Chapter18CatalogDpaInput.model_validate(ch18_payload)
            )

        ch19_report = None
        raw_ch19 = args.get("unit_economics_cod_incrementality_telemetry")
        if isinstance(raw_ch19, Mapping):
            ch19_payload = {"ad_account_id": str(args["ad_account_id"]), **dict(raw_ch19)}
            ch19_report = Chapter19UnitEconomicsCodIncrementalityAuditor().run_audit(
                Chapter19UnitEconomicsCodIncrementalityInput.model_validate(ch19_payload)
            )

        ch20_report = None
        raw_ch20 = args.get("creative_ops_whitelisting_safety_telemetry")
        if isinstance(raw_ch20, Mapping):
            ch20_payload = {"ad_account_id": str(args["ad_account_id"]), **dict(raw_ch20)}
            ch20_report = Chapter20CreativeOpsWhitelistingSafetyAuditor().run_audit(
                Chapter20CreativeOpsWhitelistingSafetyInput.model_validate(ch20_payload)
            )

        ch21_report = None
        raw_ch21 = args.get("governance_cfs_privacy_billing_telemetry")
        if isinstance(raw_ch21, Mapping):
            ch21_payload = {"ad_account_id": str(args["ad_account_id"]), **dict(raw_ch21)}
            ch21_report = Chapter21GovernanceCfsPrivacyBillingAuditor().run_audit(
                Chapter21GovernanceCfsPrivacyBillingInput.model_validate(ch21_payload)
            )

        ch22_report = None
        raw_ch22 = args.get("peak_season_multimarket_api_telemetry")
        if isinstance(raw_ch22, Mapping):
            ch22_payload = {"ad_account_id": str(args["ad_account_id"]), **dict(raw_ch22)}
            ch22_report = Chapter22PeakSeasonMultimarketApiAuditor().run_audit(
                Chapter22PeakSeasonMultimarketApiInput.model_validate(ch22_payload)
            )

        ch23_report = None
        raw_ch23 = args.get("modern_ai_attribution_creative_telemetry")
        if isinstance(raw_ch23, Mapping):
            ch23_payload = {"ad_account_id": str(args["ad_account_id"]), **dict(raw_ch23)}
            ch23_report = Chapter23ModernAiAttributionCreativeAuditor().run_audit(
                Chapter23ModernAiAttributionCreativeInput.model_validate(ch23_payload)
            )

        ch24_report = None
        raw_ch24 = args.get("specialized_verticals_enterprise_scaling_telemetry")
        if isinstance(raw_ch24, Mapping):
            ch24_payload = {"ad_account_id": str(args["ad_account_id"]), **dict(raw_ch24)}
            ch24_report = Chapter24SpecializedVerticalsAuditor().run_audit(
                Chapter24SpecializedVerticalsInput.model_validate(ch24_payload)
            )

        ch25_report = None
        raw_ch25 = args.get("enterprise_governance_billing_api_v27_telemetry")
        if isinstance(raw_ch25, Mapping):
            ch25_payload = {"ad_account_id": str(args["ad_account_id"]), **dict(raw_ch25)}
            ch25_report = Chapter25EnterpriseGovernanceAuditor().run_audit(
                Chapter25EnterpriseGovernanceInput.model_validate(ch25_payload)
            )

        extra_blockers: List[str] = []
        extra_treatments: List[TreatmentActionDTO] = []
        act_id_str = str(args["ad_account_id"])
        if ch3_report is not None and not ch3_report.overall_passed:
            for item in ch3_report.priority_fix_plan:
                if any(k in item.upper() for k in ("QUALITY_RANKING", "BID_CAP", "AUCTION_OVERLAP", "BELOW_AVERAGE")):
                    extra_blockers.append(f"CH3_AUCTION: {item[:80]}")
        if ch4_report is not None and not ch4_report.overall_passed:
            for item in ch4_report.priority_fix_plan:
                if any(k in item.upper() for k in ("SPENDING_LIMIT", "LEARNING_LIMITED", "PACING")):
                    extra_blockers.append(f"CH4_BIDDING_PACING: {item[:80]}")
        if ch5_report is not None and not ch5_report.overall_passed:
            for idx, item in enumerate(ch5_report.priority_fix_plan, start=1):
                extra_blockers.append(f"CH5_STRUCTURE: {item[:80]}")
                extra_treatments.append(
                    TreatmentActionDTO(
                        action_id=f"CH5_T{idx:02d}_STRUCTURE",
                        action_type=TreatmentActionType.CREATE_PAUSED_OUTCOME_SALES,
                        tier=TreatmentTier.TIER_2_STAGED_PAUSED,
                        target_id=act_id_str,
                        summary=f"Ch5 Structure Fix: {item[:120]}",
                        parameters={"status": "PAUSED"},
                        default_status="PAUSED",
                        requires_hitl_approval=True,
                    )
                )
        if ch6_report is not None and not ch6_report.overall_passed:
            for idx, item in enumerate(ch6_report.priority_fix_plan, start=1):
                if "FATIGUE" in item.upper():
                    extra_blockers.append(f"CH6_CREATIVE_FATIGUE: {item[:80]}")
                extra_treatments.append(
                    TreatmentActionDTO(
                        action_id=f"CH6_T{idx:02d}_CREATIVE",
                        action_type=TreatmentActionType.PAUSE_BLEEDING_AD,
                        tier=TreatmentTier.TIER_1_REPAIR,
                        target_id=act_id_str,
                        summary=f"Ch6 Creative Fix: {item[:120]}",
                        parameters={"status": "PAUSED"},
                        default_status="PAUSED",
                        requires_hitl_approval=True,
                    )
                )
        if ch7_report is not None and (not ch7_report.overall_passed or ch7_report.scaling_blocked):
            _ch7_block_keywords = (
                "SATURATION",
                "BUDGET_SHOCK",
                "BUDGET SHOCK",
                "PULLBACK",
                "PULL BACK",
                "DUMB DUPLICATION",
                "GATE 1",
                "GATE 4",
                "GATE 5",
                "COOLDOWN",
                "< 48H MINIMUM",
                "SCALED AGAIN AFTER",
                "SLASH",
                "CANNIBALIZATION",
                "THROTTLE",
            )
            for idx, item in enumerate(ch7_report.priority_fix_plan, start=1):
                upper_item = item.upper()
                if ch7_report.scaling_blocked or any(k in upper_item for k in _ch7_block_keywords):
                    extra_blockers.append(f"CH7_SCALING: {item[:80]}")
                is_pullback = "PULLBACK" in upper_item
                extra_treatments.append(
                    TreatmentActionDTO(
                        action_id=f"CH7_T{idx:02d}_{'PULLBACK' if is_pullback else 'SCALING'}",
                        action_type=TreatmentActionType.SCALE_BUDGET_OR_BID,
                        tier=(
                            TreatmentTier.TIER_1_REPAIR
                            if is_pullback
                            else TreatmentTier.TIER_2_STAGED_PAUSED
                        ),
                        target_id=act_id_str,
                        summary=f"Ch7 Budget Scaling Fix: {item[:120]}",
                        parameters={
                            "status": "PAUSED",
                            "protocol": "MIDNIGHT_PULLBACK" if is_pullback else "SCALING_GUARDRAIL",
                        },
                        default_status="PAUSED",
                        requires_hitl_approval=True,
                    )
                )
        if ch8_report is not None and (not ch8_report.overall_passed or ch8_report.scaling_blocked):
            _ch8_block_keywords = (
                "DISCREPANCY",
                "BELOW_FLOOR",
                "MER FLOOR",
                "NCAC",
                "BREAK-EVEN",
                "PRE-AD",
                "WORKING CAPITAL",
                "CASH CONVERSION",
                "CANNIBAL",
                "RETARGETING TRAP",
                "ASC CAP",
                "ASC SEGMENT",
                "EXCLUSION",
                "INCREMENTALITY",
                "ORGANIC BASELINE",
            )
            for idx, item in enumerate(ch8_report.priority_fix_plan, start=1):
                upper_item = item.upper()
                if ch8_report.scaling_blocked or any(k in upper_item for k in _ch8_block_keywords):
                    extra_blockers.append(f"CH8_INC_MER: {item[:80]}")
                extra_treatments.append(
                    TreatmentActionDTO(
                        action_id=f"CH8_T{idx:02d}_INC_MER",
                        action_type=TreatmentActionType.SCALE_BUDGET_OR_BID,
                        tier=TreatmentTier.TIER_2_STAGED_PAUSED,
                        target_id=act_id_str,
                        summary=f"Ch8 Incrementality/MER Fix: {item[:120]}",
                        parameters={"status": "PAUSED", "protocol": "INCREMENTALITY_MER_GUARDRAIL"},
                        default_status="PAUSED",
                        requires_hitl_approval=True,
                    )
                )
        if ch9_report is not None and (not ch9_report.overall_passed or ch9_report.scaling_blocked):
            _ch9_block_keywords = (
                "PAYMENT",
                "BILLING",
                "PIXEL",
                "SIGNAL DROP",
                "RUNAWAY",
                "OUTAGE",
                "SCORECARD CRITICAL",
                "BLEEDING AD",
                "OVER-OPTIMIZING",
            )
            for idx, item in enumerate(ch9_report.priority_fix_plan, start=1):
                upper_item = item.upper()
                if ch9_report.scaling_blocked or any(k in upper_item for k in _ch9_block_keywords):
                    extra_blockers.append(f"CH9_OPS_AUDIT: {item[:80]}")
                extra_treatments.append(
                    TreatmentActionDTO(
                        action_id=f"CH9_T{idx:02d}_OPS_AUDIT",
                        action_type=TreatmentActionType.PAUSE_FATIGUED_AD,
                        tier=TreatmentTier.TIER_1_REPAIR,
                        target_id=act_id_str,
                        summary=f"Ch9 Ops/Audit Fix: {item[:120]}",
                        parameters={"status": "PAUSED", "protocol": "OPS_DASHBOARD_GUARDRAIL"},
                        default_status="PAUSED",
                        requires_hitl_approval=True,
                    )
                )
        if ch10_report is not None and (not ch10_report.overall_passed or ch10_report.scaling_blocked):
            _ch10_block_keywords = (
                "CIRCUMVENTING_SYSTEMS",
                "CFS_DELIVERY_PENALTY",
                "CFS_PERMANENT_BAN_RISK",
                "DR_FLAGGED_CARD_REUSED",
                "DR_PAGE_BANNED",
                "BM_SINGLE_ADMIN_SPOF",
                "BM_RESTRICTED_ADMIN",
                "APPEAL_TICKET_SPAM",
            )
            if ch10_report.scaling_blocked and not ch10_report.priority_fix_plan:
                extra_blockers.append(
                    "CH10_SECURITY_RECOVERY: Scaling blocked by active security/recovery guardrail"
                )
            for idx, item in enumerate(ch10_report.priority_fix_plan, start=1):
                upper_item = item.upper()
                if ch10_report.scaling_blocked or any(k in upper_item for k in _ch10_block_keywords):
                    extra_blockers.append(f"CH10_SECURITY_RECOVERY: {item[:80]}")
                extra_treatments.append(
                    TreatmentActionDTO(
                        action_id=f"CH10_T{idx:02d}_SECURITY_RECOVERY",
                        action_type=TreatmentActionType.PAUSE_FATIGUED_AD,
                        tier=TreatmentTier.TIER_1_REPAIR,
                        target_id=act_id_str,
                        summary=f"Ch10 Security/Recovery Fix: {item[:120]}",
                        parameters={"status": "PAUSED", "protocol": "SECURITY_RECOVERY_GUARDRAIL"},
                        default_status="PAUSED",
                        requires_hitl_approval=True,
                    )
                )
        if ch11_report is not None and (not ch11_report.overall_passed or ch11_report.scaling_blocked):
            _ch11_block_keywords = (
                "IAB_LOW_CONNECT_RATE",
                "IAB_SEVERE_LOAD_LATENCY",
                "UTM_MISSING_DYNAMIC_ID_LOCK",
                "UTM_UNRESOLVED_DYNAMIC_MACROS",
                "CHECKOUT_HIGH_ABANDONMENT",
                "CHECKOUT_FORCED_REGISTRATION",
                "GATEWAY_SELF_REFERRAL_HIJACKING",
                "GATEWAY_MISSING_WEBHOOK_CAPI_PURCHASE",
                "UX_PAGESPEED_",
            )
            if ch11_report.scaling_blocked and not ch11_report.priority_fix_plan:
                extra_blockers.append(
                    "CH11_MOBILE_CHECKOUT_UTM_SPEED: Scaling blocked by active mobile/UTM/speed guardrail"
                )
            for idx, item in enumerate(ch11_report.priority_fix_plan, start=1):
                upper_item = item.upper()
                if ch11_report.scaling_blocked or any(k in upper_item for k in _ch11_block_keywords):
                    extra_blockers.append(f"CH11_MOBILE_CHECKOUT_UTM_SPEED: {item[:80]}")
                extra_treatments.append(
                    TreatmentActionDTO(
                        action_id=f"CH11_T{idx:02d}_MOBILE_CHECKOUT_UTM_SPEED",
                        action_type=TreatmentActionType.PAUSE_FATIGUED_AD,
                        tier=TreatmentTier.TIER_1_REPAIR,
                        target_id=act_id_str,
                        summary=f"Ch11 Mobile/UTM/Speed Fix: {item[:120]}",
                        parameters={"status": "PAUSED", "protocol": "MOBILE_CHECKOUT_UTM_SPEED_GUARDRAIL"},
                        default_status="PAUSED",
                        requires_hitl_approval=True,
                    )
                )
        if ch12_report is not None and (not ch12_report.overall_passed or ch12_report.scaling_blocked):
            _ch12_block_keywords = (
                "OFFER_LOW_CVR_REDESIGN_REQUIRED",
                "OFFER_MISSING_RISK_REVERSAL",
                "HOOK_RATE_BELOW_25_PCT",
                "COPY_OUTBOUND_CTR_BELOW_1_PCT",
                "OBJECTION_WEAK_CHECKOUT_TO_PURCHASE",
                "LP_AD_TO_PAGE_MESSAGE_MISMATCH",
                "LP_CRITICAL_LOW_CVR_BELOW_1_PCT",
                "LP_MISSING_MANDATORY_BLOCK_",
            )
            if ch12_report.scaling_blocked and not ch12_report.priority_fix_plan:
                extra_blockers.append(
                    "CH12_OFFER_COPY_CRO: Scaling blocked by active offer/copy/CRO guardrail"
                )
            for idx, item in enumerate(ch12_report.priority_fix_plan, start=1):
                upper_item = item.upper()
                if ch12_report.scaling_blocked or any(k in upper_item for k in _ch12_block_keywords):
                    extra_blockers.append(f"CH12_OFFER_COPY_CRO: {item[:80]}")
                extra_treatments.append(
                    TreatmentActionDTO(
                        action_id=f"CH12_T{idx:02d}_OFFER_COPY_CRO",
                        action_type=TreatmentActionType.PAUSE_FATIGUED_AD,
                        tier=TreatmentTier.TIER_1_REPAIR,
                        target_id=act_id_str,
                        summary=f"Ch12 Offer/Copy/CRO Fix: {item[:120]}",
                        parameters={"status": "PAUSED", "protocol": "OFFER_COPY_CRO_GUARDRAIL"},
                        default_status="PAUSED",
                        requires_hitl_approval=True,
                    )
                )

        if ch13_report is not None and (not ch13_report.overall_passed or ch13_report.scaling_blocked):
            _ch13_block_keywords = (
                "SCALING_CONTINUOUS_INFINITE_LOOP_RISK",
                "SCALING_MISSING_MAX_BUDGET_CAP",
                "VELOCITY_BREAKER_SITE_DOWN_TRIGGERED",
                "VELOCITY_BREAKER_BUDGET_TYPO_TRIGGERED",
                "STOP_LOSS_TOO_TIGHT_ATTRIBUTION_LAG_RISK",
                "MONITORING_RULE_CONFLICT_DETECTED",
            )
            if ch13_report.scaling_blocked and not ch13_report.priority_fix_plan:
                extra_blockers.append(
                    "CH13_AUTOMATION_VELOCITY: Scaling blocked by active automation/velocity guardrail"
                )
            for idx, item in enumerate(ch13_report.priority_fix_plan, start=1):
                upper_item = item.upper()
                if ch13_report.scaling_blocked or any(k in upper_item for k in _ch13_block_keywords):
                    extra_blockers.append(f"CH13_AUTOMATION_VELOCITY: {item[:80]}")
                extra_treatments.append(
                    TreatmentActionDTO(
                        action_id=f"CH13_T{idx:02d}_AUTOMATION_VELOCITY",
                        action_type=TreatmentActionType.PAUSE_FATIGUED_AD,
                        tier=TreatmentTier.TIER_1_REPAIR,
                        target_id=act_id_str,
                        summary=f"Ch13 Automation/Velocity Guardrail Fix: {item[:120]}",
                        parameters={"status": "PAUSED", "protocol": "AUTOMATION_VELOCITY_GUARDRAIL"},
                        default_status="PAUSED",
                        requires_hitl_approval=True,
                    )
                )

        if ch14_report is not None and (not ch14_report.overall_passed or ch14_report.scaling_blocked):
            _ch14_block_keywords = (
                "SEASONAL_INSUFFICIENT_LEAD_TIME",
                "SEASONAL_W1_BILLING_UNPREPARED",
                "SEASONAL_W1_CFS_RISK",
                "SEASONAL_W4_NEW_CAMPAIGN_ON_SALE_DAY",
                "SEASONAL_POST_SALE_ABRUPT_SHUTDOWN",
                "DIAG_TIER_1_TRACKING_DATA",
                "DIAG_TIER_2_AUCTION_CPM",
                "DIAG_TIER_4_POST_CLICK_WEBSITE",
                "CLIENT_ASSET_OWNERSHIP_VIOLATION",
                "CLIENT_MAGICAL_ROAS_GUARANTEE_RISK",
                "MINDSET_EMOTIONAL_DECISION_VIOLATION",
            )
            if ch14_report.scaling_blocked and not ch14_report.priority_fix_plan:
                extra_blockers.append(
                    "CH14_ANNUAL_BLUEPRINT: Scaling blocked by annual growth blueprint guardrail"
                )
            for idx, item in enumerate(ch14_report.priority_fix_plan, start=1):
                upper_item = item.upper()
                if ch14_report.scaling_blocked or any(k in upper_item for k in _ch14_block_keywords):
                    extra_blockers.append(f"CH14_ANNUAL_BLUEPRINT: {item[:80]}")
                extra_treatments.append(
                    TreatmentActionDTO(
                        action_id=f"CH14_T{idx:02d}_ANNUAL_BLUEPRINT",
                        action_type=TreatmentActionType.PAUSE_FATIGUED_AD,
                        tier=TreatmentTier.TIER_1_REPAIR,
                        target_id=act_id_str,
                        summary=f"Ch14 Annual Growth Blueprint Fix: {item[:120]}",
                        parameters={"status": "PAUSED", "protocol": "ANNUAL_GROWTH_BLUEPRINT_GUARDRAIL"},
                        default_status="PAUSED",
                        requires_hitl_approval=True,
                    )
                )

        if ch15_report is not None and (not ch15_report.overall_passed or ch15_report.scaling_blocked):
            _ch15_block_keywords = (
                "INFRA_THIRD_PARTY_DOMAIN_LEAK",
                "INFRA_ADBLOCKER_SUBDOMAIN_KEYWORD",
                "INFRA_CLOUDFLARE_PROXY_ENABLED",
                "INFRA_HEALTH_CHECK_FAILED",
                "DATALAYER_NON_NUMERIC_VALUE",
                "DATALAYER_INVALID_CURRENCY_CODE",
                "DATALAYER_MISSING_CONTENT_IDS",
                "DATALAYER_CATALOG_ID_MISMATCH",
                "DATALAYER_USER_DATA_UNDEFINED_OR_MISSING",
                "DATALAYER_MISSING_EVENT_ID",
                "DATALAYER_INVALID_CONTENT_TYPE",
                "PII_DOUBLE_HASHING_BUG",
                "PII_UNHASHED_OUTGOING_CAPI",
                "DEDUP_EVENT_ID_MISMATCH",
                "DEDUP_EVENT_NAME_MISMATCH_OR_CASE",
                "DEDUP_PURCHASE_NON_DETERMINISTIC_ID",
                "DEDUP_DOUBLE_COUNTING_DETECTED",
                "DEDUP_CRITICAL_LOW_COVERAGE",
                "PREVIEW_REQUEST_NOT_CLAIMED",
                "PREVIEW_CAPI_TAG_FAILED",
                "PREVIEW_INCOMPLETE_EVENT_DATA",
                "PREVIEW_OUTGOING_HTTP_ERROR",
                "PREVIEW_PROD_TEST_EVENT_CODE_LEAK",
                "PREVIEW_CONTAINERS_UNPUBLISHED",
            )
            if ch15_report.scaling_blocked and not ch15_report.priority_fix_plan:
                extra_blockers.append(
                    "CH15_SGTM_DEDUP: Scaling blocked by sGTM/DataLayer/Dedup guardrail"
                )
            for idx, item in enumerate(ch15_report.priority_fix_plan, start=1):
                upper_item = item.upper()
                if ch15_report.scaling_blocked or any(k in upper_item for k in _ch15_block_keywords):
                    extra_blockers.append(f"CH15_SGTM_DEDUP: {item[:80]}")
                extra_treatments.append(
                    TreatmentActionDTO(
                        action_id=f"CH15_T{idx:02d}_SGTM_DEDUP",
                        action_type=TreatmentActionType.PAUSE_FATIGUED_AD,
                        tier=TreatmentTier.TIER_1_REPAIR,
                        target_id=act_id_str,
                        summary=f"Ch15 sGTM/DataLayer/Dedup Fix: {item[:120]}",
                        parameters={"status": "PAUSED", "protocol": "SGTM_DATALAYER_DEDUP_GUARDRAIL"},
                        default_status="PAUSED",
                        requires_hitl_approval=True,
                    )
                )

        if ch16_report is not None and (not ch16_report.overall_passed or ch16_report.scaling_blocked):
            _ch16_block_keywords = (
                "ITP_MISSING_HTTPONLY_SERVER_COOKIE",
                "ITP_INSECURE_COOKIE_FLAG",
                "ITP_COOKIE_TTL_UNDER_180_DAYS",
                "ITP_SET_COOKIE_HEADER_MISSING",
                "ITP_FBC_MISSING_AFTER_FBCLID",
                "ITP_COOKIE_KEEPER_DISABLED",
                "BOT_WEB_CONTAINER_EXCEPTION_MISSING",
                "BOT_WEBDRIVER_CHECK_MISSING",
                "BOT_SERVER_UA_FILTER_MISSING",
                "BOT_LIVE_TEST_NOT_BLOCKED",
                "BOT_PIXEL_POISONING_SPIKE",
                "CRM_DB_ATTRIBUTION_KEYS_MISSING",
                "CRM_WEBHOOK_ENDPOINT_MISSING",
                "CRM_PAYLOAD_INCOMPLETE",
                "CRM_INVALID_ACTION_SOURCE",
                "CRM_COD_PREMATURE_WEB_PURCHASE",
                "CRM_WEBHOOK_LIVE_TEST_FAILED",
                "CRM_DATA_FRESHNESS_EXPIRED",
                "EMQ_PURCHASE_BELOW_TARGET",
                "EMQ_LEAD_BELOW_TARGET",
                "EMQ_SERVER_IP_LEAK_INSTEAD_OF_CLIENT_IP",
                "EMQ_MANDATORY_PARAM_COVERAGE_LOW",
                "DEBUG_TAB1_DEVTOOLS_FAILED",
                "DEBUG_TAB2_SGTM_FAILED",
                "DEBUG_TAB3_TEST_EVENTS_FAILED",
                "DEBUG_CROSS_TAB_EVENT_ID_MISMATCH",
                "DEBUG_CROSS_TAB_VALUE_MISMATCH",
                "DEBUG_CREDENTIAL_WHITESPACE_BUG",
                "DEBUG_PROD_TEST_CODE_LEAK",
                "DEBUG_ALLOW_LIST_DOMAIN_MISSING",
                "DEBUG_CLOUDFLARE_IP_COLLAPSE",
                "DEBUG_CONTAINERS_UNPUBLISHED",
            )
            if ch16_report.scaling_blocked and not ch16_report.priority_fix_plan:
                extra_blockers.append(
                    "CH16_ITP_BOT_CRM_EMQ: Scaling blocked by ITP/Bot/CRM/EMQ guardrail"
                )
            for idx, item in enumerate(ch16_report.priority_fix_plan, start=1):
                upper_item = item.upper()
                if ch16_report.scaling_blocked or any(k in upper_item for k in _ch16_block_keywords):
                    extra_blockers.append(f"CH16_ITP_BOT_CRM_EMQ: {item[:80]}")
                extra_treatments.append(
                    TreatmentActionDTO(
                        action_id=f"CH16_T{idx:02d}_ITP_BOT_CRM_EMQ",
                        action_type=TreatmentActionType.PAUSE_FATIGUED_AD,
                        tier=TreatmentTier.TIER_1_REPAIR,
                        target_id=act_id_str,
                        summary=f"Ch16 ITP/Bot/CRM/EMQ Fix: {item[:120]}",
                        parameters={"status": "PAUSED", "protocol": "ITP_BOT_CRM_EMQ_GUARDRAIL"},
                        default_status="PAUSED",
                        requires_hitl_approval=True,
                    )
                )

        if ch17_report is not None and (not ch17_report.overall_passed or ch17_report.scaling_blocked):
            _ch17_block_keywords = (
                "LEAD_MORE_VOLUME_JUNK_RISK",
                "LEAD_HIGH_TICKET_INSTANT_FORM_MISMATCH",
                "LEAD_CUSTOM_QUESTIONS_INSUFFICIENT",
                "LEAD_CONDITIONAL_LOGIC_MISSING",
                "LEAD_OTP_VERIFICATION_MISSING",
                "LEAD_PREMATURE_PIXEL_BEFORE_OTP",
                "LEAD_CALL_PICKUP_RATE_CRITICAL",
                "LEAD_JUNK_RATE_EXCEEDED",
                "LEAD_PREVIEW_DISQUALIFIED_NOT_EXCLUDED",
                "CRM_CAPI_LEAD_ID_MISSING",
                "CRM_CAPI_LEAD_ID_FORMAT_INVALID",
                "CRM_CAPI_INVALID_ACTION_SOURCE",
                "CRM_CAPI_MATCH_KEYS_OR_EVENTS_MISSING",
                "CRM_CAPI_SALES_FUNNEL_UNMAPPED",
                "CRM_CAPI_PERFORMANCE_GOAL_SUBOPTIMAL",
                "CRM_CAPI_LEAD_ID_MATCH_RATE_LOW",
                "CTWA_OPTIMIZING_FOR_CONVERSATIONS_INSTEAD_OF_PURCHASE",
                "CTWA_INVALID_ACTION_SOURCE",
                "CTWA_INVALID_MESSAGING_CHANNEL",
                "CTWA_PURCHASE_PAYLOAD_INCOMPLETE",
                "CTWA_MISSING_CLID_OR_PSID",
                "CTWA_MBS_ORDER_VALUE_MISSING",
                "CTWA_EVENTS_MANAGER_SOURCE_INACTIVE",
                "CTWA_COST_PER_PURCHASE_UNMONITORED",
                "APP_META_APP_ID_MISSING",
                "APP_MMP_PARTNER_NOT_ACTIVATED",
                "APP_IN_APP_EVENTS_UNMAPPED",
                "APP_SKAN4_CONVERSION_STUDIO_UNCONFIGURED",
                "APP_AEM_DISABLED",
                "APP_EVENTS_MANAGER_OR_SKAN_RED",
                "SAAS_DAY0_ATTRIBUTION_KEYS_NOT_PERSISTED",
                "SAAS_ACTIVATION_PROXY_MISSING",
                "SAAS_DELAYED_WEBHOOK_MISSING",
                "SAAS_STRIPE_TEST_WEBHOOK_FAILED",
                "SAAS_TRIAL_TO_PAID_CONVERSION_LOW",
            )
            if ch17_report.scaling_blocked and not ch17_report.priority_fix_plan:
                extra_blockers.append(
                    "CH17_MULTI_BUSINESS_MODEL: Scaling blocked by multi-business model guardrail"
                )
            for idx, item in enumerate(ch17_report.priority_fix_plan, start=1):
                upper_item = item.upper()
                if ch17_report.scaling_blocked or any(k in upper_item for k in _ch17_block_keywords):
                    extra_blockers.append(f"CH17_MULTI_BUSINESS_MODEL: {item[:80]}")
                extra_treatments.append(
                    TreatmentActionDTO(
                        action_id=f"CH17_T{idx:02d}_MULTI_BUSINESS_MODEL",
                        action_type=TreatmentActionType.PAUSE_FATIGUED_AD,
                        tier=TreatmentTier.TIER_1_REPAIR,
                        target_id=act_id_str,
                        summary=f"Ch17 Multi-Business Model Fix: {item[:120]}",
                        parameters={"status": "PAUSED", "protocol": "MULTI_BUSINESS_MODEL_GUARDRAIL"},
                        default_status="PAUSED",
                        requires_hitl_approval=True,
                    )
                )

        if ch18_report is not None and (not ch18_report.overall_passed or ch18_report.scaling_blocked):
            _ch18_block_keywords = (
                "CH18_EVENT_SOURCE_NOT_CONNECTED",
                "CH18_CONTENT_TYPE_ID_MISMATCH",
                "CH18_CATALOG_ID_FORMAT_MISMATCH",
                "CH18_VIEW_CONTENT_MATCH_RATE_LOW",
                "CH18_ADD_TO_CART_MATCH_RATE_LOW",
                "CH18_PURCHASE_MATCH_RATE_LOW",
                "CH18_PIXEL_HELPER_SPOT_CHECK_FAILED",
                "CH18_SUPPLEMENTAL_FEED_MISSING",
                "CH18_CUSTOM_LABELS_INCOMPLETE",
                "CH18_SCALE_PRODUCT_SET_MISSING",
                "CH18_OOS_LOW_STOCK_NOT_EXCLUDED",
                "CH18_LOW_MARGIN_SPEND_BLEED",
                "CH18_OOS_LOW_STOCK_BLEED",
                "CH18_COLD_ADVANTAGE_CATALOG_DISABLED",
                "CH18_COLD_PROMOTED_SET_NOT_HIGH_MARGIN",
                "CH18_ZERO_PRICE_OR_BROKEN_CARD_DETECTED",
                "CH18_CROP_TO_FILL_CUTOFF_RISK",
                "CH18_OVERLAY_OBSTRUCTS_PRODUCT",
                "CH18_BLANK_DISCOUNT_BADGE_LEAK",
            )
            if ch18_report.scaling_blocked and not ch18_report.priority_fix_plan:
                extra_blockers.append(
                    "CH18_CATALOG_DPA: Scaling blocked by catalog & DPA guardrail"
                )
            for idx, item in enumerate(ch18_report.priority_fix_plan, start=1):
                upper_item = item.upper()
                if ch18_report.scaling_blocked or any(k in upper_item for k in _ch18_block_keywords):
                    extra_blockers.append(f"CH18_CATALOG_DPA: {item[:80]}")
                extra_treatments.append(
                    TreatmentActionDTO(
                        action_id=f"CH18_T{idx:02d}_CATALOG_DPA",
                        action_type=TreatmentActionType.PAUSE_FATIGUED_AD,
                        tier=TreatmentTier.TIER_1_REPAIR,
                        target_id=act_id_str,
                        summary=f"Ch18 Catalog & DPA Fix: {item[:120]}",
                        parameters={"status": "PAUSED", "protocol": "CATALOG_DPA_GUARDRAIL"},
                        default_status="PAUSED",
                        requires_hitl_approval=True,
                    )
                )

        if ch19_report is not None and (not ch19_report.overall_passed or ch19_report.scaling_blocked):
            _ch19_block_keywords = (
                "CH19_NET_AOV_NON_POSITIVE",
                "CH19_NEGATIVE_OR_ZERO_CM2",
                "CH19_CM3_NEGATIVE_BLEED",
                "CH19_LTV_CAC_UNHEALTHY",
                "CH19_LOW_CASH_DAY0_PROFIT_BELOW_15PCT",
                "CH19_PAYBACK_WINDOW_EXCEEDS_90D",
                "CH19_RETENTION_REVENUE_CRITICAL_LOW",
                "CH19_PIXEL_POISONING_THANK_YOU_PURCHASE",
                "CH19_SERVER_CAPI_CONFIRM_GATE_MISSING",
                "CH19_FBP_FBC_NOT_PERSISTED",
                "CH19_COD_RETURN_RATE_HIGH",
                "CH19_DELIVERY_SUCCESS_RATE_LOW",
                "CH19_OTP_GATE_MISSING",
                "CH19_COURIER_FRAUD_CHECK_MISSING",
                "CH19_INCREMENTALITY_TEST_MISSING",
                "CH19_GEO_HOLDOUT_IMPRESSION_LEAK",
                "CH19_LOW_INCREMENTALITY_MULTIPLIER",
                "CH19_CROSS_CHANNEL_OVER_ATTRIBUTION",
                "CH19_BRANDED_SEARCH_NOT_ISOLATED",
            )
            if ch19_report.scaling_blocked and not ch19_report.priority_fix_plan:
                extra_blockers.append(
                    "CH19_UNIT_ECON_COD_INCREMENTALITY: Scaling blocked by unit economics, COD or incrementality guardrail"
                )
            for idx, item in enumerate(ch19_report.priority_fix_plan, start=1):
                upper_item = item.upper()
                if ch19_report.scaling_blocked or any(k in upper_item for k in _ch19_block_keywords):
                    extra_blockers.append(f"CH19_UNIT_ECON_COD_INCREMENTALITY: {item[:80]}")
                extra_treatments.append(
                    TreatmentActionDTO(
                        action_id=f"CH19_T{idx:02d}_UNIT_ECON_COD_INCREMENTALITY",
                        action_type=TreatmentActionType.PAUSE_FATIGUED_AD,
                        tier=TreatmentTier.TIER_1_REPAIR,
                        target_id=act_id_str,
                        summary=f"Ch19 Unit Econ / COD / Incrementality Fix: {item[:120]}",
                        parameters={"status": "PAUSED", "protocol": "UNIT_ECON_COD_INCREMENTALITY_GUARDRAIL"},
                        default_status="PAUSED",
                        requires_hitl_approval=True,
                    )
                )

        if ch20_report is not None and (not ch20_report.overall_passed or ch20_report.scaling_blocked):
            _ch20_block_keywords = (
                "CH20_POST_ID_STACKING_MISSING",
                "CH20_COMMENT_LINK_BLOCKING_DISABLED",
                "CH20_UNMODERATED_TOXIC_COMMENTS",
                "CH20_AUDIENCE_SEGMENTS_NOT_MAPPED",
                "CH20_ASC_EXISTING_CAP_TOO_HIGH_ONETIME",
                "CH20_ASC_EXISTING_CAP_TOO_HIGH_REPEATABLE",
                "CH20_MANUAL_COLD_EXCLUSIONS_MISSING",
                "CH20_NEW_AUDIENCE_SHARE_BELOW_80PCT",
                "CH20_INVENTORY_FILTER_EXPANDED",
                "CH20_PUBLISHER_BLOCKLIST_MISSING",
                "CH20_AUDIENCE_NETWORK_BOT_CLICK_BLEED",
            )
            if ch20_report.scaling_blocked and not ch20_report.priority_fix_plan:
                extra_blockers.append(
                    "CH20_CREATIVE_OPS_SAFETY: Scaling blocked by creative ops, exclusion hygiene or brand safety guardrail"
                )
            for idx, item in enumerate(ch20_report.priority_fix_plan, start=1):
                upper_item = item.upper()
                if ch20_report.scaling_blocked or any(k in upper_item for k in _ch20_block_keywords):
                    extra_blockers.append(f"CH20_CREATIVE_OPS_SAFETY: {item[:80]}")
                extra_treatments.append(
                    TreatmentActionDTO(
                        action_id=f"CH20_T{idx:02d}_CREATIVE_OPS_SAFETY",
                        action_type=TreatmentActionType.PAUSE_FATIGUED_AD,
                        tier=TreatmentTier.TIER_1_REPAIR,
                        target_id=act_id_str,
                        summary=f"Ch20 Creative Ops / Whitelisting / Safety Fix: {item[:120]}",
                        parameters={"status": "PAUSED", "protocol": "CREATIVE_OPS_WHITELISTING_SAFETY_GUARDRAIL"},
                        default_status="PAUSED",
                        requires_hitl_approval=True,
                    )
                )

        if ch21_report is not None and (not ch21_report.overall_passed or ch21_report.scaling_blocked):
            _ch21_block_keywords = (
                "CH21_CFS_PAGE_BANNED",
                "CH21_CFS_DELIVERY_PENALTY",
                "CH21_CFS_BELOW_2_5_ACTION_REQUIRED",
                "CH21_CFS_RECOVERY_PROTOCOL_INCOMPLETE",
                "CH21_GDPR_CONSENT_LEAK_ON_DENIED",
                "CH21_GDPR_CMP_OR_GTM_MISSING",
                "CH21_GDPR_CONSENT_SIGNALS_NOT_ENFORCED",
                "CH21_CCPA_LDU_MISSING_ON_OPTOUT",
                "CH21_LDU_OVER_APPLIED_NON_REGULATED",
                "CH21_SPECIAL_AD_CATEGORY_MISSING",
                "CH21_SPECIAL_AD_STANDARD_LOOKALIKE_USED",
                "CH21_SPECIAL_AD_DEMOGRAPHIC_UNLOCKED",
                "CH21_SPECIAL_AD_RADIUS_TOO_SMALL",
                "CH21_BM_NOT_CLIENT_OWNED",
                "CH21_ASSETS_NOT_IN_CLIENT_BM",
                "CH21_PAYMENT_FAILED_ACTIVE_DISRUPTION",
                "CH21_BACKUP_PAYMENT_METHOD_MISSING",
                "CH21_TIMEZONE_MISMATCH",
                "CH21_CURRENCY_MISMATCH",
            )
            if ch21_report.scaling_blocked and not ch21_report.priority_fix_plan:
                extra_blockers.append(
                    "CH21_GOVERNANCE_CFS_PRIVACY_BILLING: Scaling blocked by governance, CFS, privacy/LDU, Special Ad or billing guardrail"
                )
            for idx, item in enumerate(ch21_report.priority_fix_plan, start=1):
                upper_item = item.upper()
                if ch21_report.scaling_blocked or any(k in upper_item for k in _ch21_block_keywords):
                    extra_blockers.append(f"CH21_GOVERNANCE_CFS_PRIVACY_BILLING: {item[:80]}")
                extra_treatments.append(
                    TreatmentActionDTO(
                        action_id=f"CH21_T{idx:02d}_GOVERNANCE_CFS_PRIVACY_BILLING",
                        action_type=TreatmentActionType.PAUSE_FATIGUED_AD,
                        tier=TreatmentTier.TIER_1_REPAIR,
                        target_id=act_id_str,
                        summary=f"Ch21 Governance / CFS / Privacy / Billing Fix: {item[:120]}",
                        parameters={"status": "PAUSED", "protocol": "GOVERNANCE_CFS_PRIVACY_BILLING_GUARDRAIL"},
                        default_status="PAUSED",
                        requires_hitl_approval=True,
                    )
                )

        if ch22_report is not None and (not ch22_report.overall_passed or ch22_report.scaling_blocked):
            _ch22_block_keywords = (
                "CH22_PEAK_SUDDEN_BUDGET_SPIKE_LEARNING_RESET",
                "CH22_PEAK_BUDGET_SCHEDULING_MISSING",
                "CH22_PEAK_ADS_NOT_PREAPPROVED_48H",
                "CH22_PEAK_BID_CAP_NOT_RELAXED",
                "CH22_PEAK_PACING_MONITORING_STALE",
                "CH22_MULTIMARKET_TIER_MIXED_IN_ADSET",
                "CH22_MULTIMARKET_USA_NOT_STANDALONE",
                "CH22_MULTIMARKET_SPEND_SKEW_DOMINANCE",
                "CH22_MULTIMARKET_CAPI_CURRENCY_MISMATCH",
                "CH22_MULTIMARKET_LANGUAGE_TEXT_TRUNCATED",
                "CH22_API_SYSTEM_USER_TOKEN_MISSING",
                "CH22_API_REQUIRED_SCOPES_MISSING",
                "CH22_API_LOW_INVENTORY_ADS_STILL_ACTIVE",
                "CH22_API_RATE_LIMIT_POLL_TOO_FAST",
                "CH22_CRISIS_SITE_BROKEN_ADS_STILL_ACTIVE",
                "CH22_CRISIS_FLAGGED_URL_ADS_ACTIVE",
                "CH22_CRISIS_UNRESOLVED_ACTIVE_BLEED",
                "CH22_CRISIS_POST_MORTEM_GUARDRAIL_MISSING",
            )
            if ch22_report.scaling_blocked and not ch22_report.priority_fix_plan:
                extra_blockers.append(
                    "CH22_PEAK_MULTIMARKET_API_CRISIS: Scaling blocked by peak season, multi-market, API automation, or crisis guardrail"
                )
            for idx, item in enumerate(ch22_report.priority_fix_plan, start=1):
                upper_item = item.upper()
                if ch22_report.scaling_blocked or any(k in upper_item for k in _ch22_block_keywords):
                    extra_blockers.append(f"CH22_PEAK_MULTIMARKET_API_CRISIS: {item[:80]}")
                extra_treatments.append(
                    TreatmentActionDTO(
                        action_id=f"CH22_T{idx:02d}_PEAK_MULTIMARKET_API_CRISIS",
                        action_type=TreatmentActionType.PAUSE_FATIGUED_AD,
                        tier=TreatmentTier.TIER_1_REPAIR,
                        target_id=act_id_str,
                        summary=f"Ch22 Peak / Multi-Market / API / Crisis Fix: {item[:120]}",
                        parameters={"status": "PAUSED", "protocol": "PEAK_MULTIMARKET_API_CRISIS_GUARDRAIL"},
                        default_status="PAUSED",
                        requires_hitl_approval=True,
                    )
                )

        if ch23_report is not None and (not ch23_report.overall_passed or ch23_report.scaling_blocked):
            _ch23_block_keywords = (
                "CH23_ATTRIBUTION_LEAD_ALL_CONVERSIONS_INFLATION",
                "CH23_ATTRIBUTION_PURCHASE_FIRST_CONVERSION_UNDERCOUNT",
                "CH23_VBL_SEPARATE_ADSETS_LIQUIDITY_FRAGMENTED",
                "CH23_VALUE_RULE_INVALID_FOR_SPECIAL_AD_CATEGORY",
                "CH23_VBL_SEED_MISSING_NET_LTV_OR_CM2",
                "CH23_ANDROMEDA_PAC_BREAKS_SCALING_POST_ID",
                "CH23_REELS_SAFE_ZONE_VIOLATION",
                "CH23_GENAI_IMAGE_BACKGROUND_ENABLED",
                "CH23_GENAI_TEXT_COPY_SWAP_ENABLED",
                "CH23_OPPORTUNITY_SCORE_AUTO_APPLY_ALL_TRAP",
                "CH23_ROUTING_PROMO_CODE_CHECKOUT_UNVERIFIED",
                "CH23_RESERVATION_INVALID_OBJECTIVE",
                "CH23_RESERVATION_AUDIENCE_BELOW_200K",
                "CH23_RESERVATION_SEQUENCING_REQUIRES_RESERVATION_BUYING",
                "CH23_AD_LIBRARY_VERBATIM_COPY_VIOLATION",
            )
            if ch23_report.scaling_blocked and not ch23_report.priority_fix_plan:
                extra_blockers.append(
                    "CH23_MODERN_AI_ATTRIBUTION_CREATIVE: Scaling blocked by modern AI, attribution, GenAI, or creative guardrail"
                )
            for idx, item in enumerate(ch23_report.priority_fix_plan, start=1):
                upper_item = item.upper()
                if ch23_report.scaling_blocked or any(k in upper_item for k in _ch23_block_keywords):
                    extra_blockers.append(f"CH23_MODERN_AI_ATTRIBUTION_CREATIVE: {item[:80]}")
                extra_treatments.append(
                    TreatmentActionDTO(
                        action_id=f"CH23_T{idx:02d}_MODERN_AI_ATTRIBUTION_CREATIVE",
                        action_type=TreatmentActionType.PAUSE_FATIGUED_AD,
                        tier=TreatmentTier.TIER_1_REPAIR,
                        target_id=act_id_str,
                        summary=f"Ch23 Modern AI / Attribution / Creative Fix: {item[:120]}",
                        parameters={"status": "PAUSED", "protocol": "MODERN_AI_ATTRIBUTION_CREATIVE_GUARDRAIL"},
                        default_status="PAUSED",
                        requires_hitl_approval=True,
                    )
                )

        if ch24_report is not None and (not ch24_report.overall_passed or ch24_report.scaling_blocked):
            _ch24_block_keywords = (
                "CH24_LOCAL_POS_UNHASHED_PII",
                "CH24_LOCAL_POS_INVALID_ACTION_SOURCE",
                "CH24_LOCAL_POS_MISSING_EVENT_ID",
                "CH24_CPAS_TRAFFIC_OBJECTIVE_BLIND",
                "CH24_CPAS_SHARED_CATALOG_NOT_ACCEPTED",
                "CH24_VERTICAL_CATALOG_GENERIC_PRODUCT_SCHEMA",
                "CH24_VERTICAL_CATALOG_MISSING_REQUIRED_COLUMNS",
                "CH24_VERTICAL_CATALOG_PIXEL_CONTENT_TYPE_MISMATCH",
                "CH24_VERTICAL_REAL_ESTATE_MISSING_HOUSING_CATEGORY",
                "CH24_B2B_ABM_BROAD_NO_FILTERING",
                "CH24_RETENTION_COHORT_OVERLAP_EXCLUSION_MISSING",
                "CH24_MMM_MISSING_REQUIRED_COLUMNS",
                "CH24_MMM_ROBYN_NRMSE_HIGH",
                "CH24_MMM_ROBYN_DECOMP_RSSD_HIGH",
                "CH24_CLEAN_ROOM_RAW_PII_EXPOSED",
                "CH24_CLEAN_ROOM_NOT_ENROLLED",
            )
            if ch24_report.scaling_blocked and not ch24_report.priority_fix_plan:
                extra_blockers.append(
                    "CH24_SPECIALIZED_VERTICALS: Scaling blocked by specialized vertical or enterprise scaling guardrail"
                )
            for idx, item in enumerate(ch24_report.priority_fix_plan, start=1):
                upper_item = item.upper()
                if ch24_report.scaling_blocked or any(k in upper_item for k in _ch24_block_keywords):
                    extra_blockers.append(f"CH24_SPECIALIZED_VERTICALS: {item[:80]}")
                extra_treatments.append(
                    TreatmentActionDTO(
                        action_id=f"CH24_T{idx:02d}_SPECIALIZED_VERTICALS",
                        action_type=TreatmentActionType.PAUSE_FATIGUED_AD,
                        tier=TreatmentTier.TIER_1_REPAIR,
                        target_id=act_id_str,
                        summary=f"Ch24 Specialized Verticals / Enterprise Scaling Fix: {item[:120]}",
                        parameters={"status": "PAUSED", "protocol": "SPECIALIZED_VERTICALS_ENTERPRISE_SCALING_GUARDRAIL"},
                        default_status="PAUSED",
                        requires_hitl_approval=True,
                    )
                )

        if ch25_report is not None and (not ch25_report.overall_passed or ch25_report.scaling_blocked):
            _ch25_block_keywords = (
                "CH25_WARMUP_MISSING_BUSINESS_INFO_OR_2FA",
                "CH25_WARMUP_DISPOSABLE_OR_PREPAID_CARD",
                "CH25_WARMUP_POLICY_UNSAFE_COPY",
                "CH25_WARMUP_PAYMENT_FAILURE_DETECTED",
                "CH25_WARMUP_DAY1_3_BUDGET_SPIKE",
                "CH25_WARMUP_DAY1_3_UNSAFE_OBJECTIVE",
                "CH25_WARMUP_DAY4_7_BUDGET_SPIKE",
                "CH25_WARMUP_VELOCITY_EXCEEDS_30PCT",
                "CH25_BILLING_TAX_ID_NOT_REGISTERED",
                "CH25_BILLING_INVALID_BD_13_DIGIT_BIN",
                "CH25_BILLING_NON_USD_CURRENCY_FX_LEAK",
                "CH25_BILLING_UNEXPLAINED_VAT_OR_FX_SURCHARGE",
                "CH25_DATASET_FRAGMENTED_MULTI_PIXEL",
                "CH25_DATASET_MISSING_PARTNER_ASSIGNMENT",
                "CH25_CUSTOM_CONVERSION_UNMAPPED_EVENTS",
                "CH25_CUSTOM_CONVERSION_NOT_ACTIVE",
                "CH25_API_NON_V27_VERSION",
                "CH25_API_INVALID_CAMPAIGN_OBJECTIVE",
                "CH25_API_MISSING_GUIDED_CREATION",
                "CH25_API_DEPRECATED_FIELD_SENT",
                "CH25_API_SILENT_GENAI_DEFAULT_ENABLED",
                "CH25_API_BUC_CIRCUIT_BREAKER_OPEN",
                "CH25_API_MISSING_FULL_JITTER_BACKOFF",
                "CH25_API_FAIL_OPEN_ACTIVE_DEFAULT",
                "CH25_API_MISSING_SAGA_ROLLBACK",
                "CH25_API_ORPHANED_OBJECTS_PRESENT",
            )
            if ch25_report.scaling_blocked and not ch25_report.priority_fix_plan:
                extra_blockers.append(
                    "CH25_ENTERPRISE_GOVERNANCE: Scaling blocked by enterprise governance, billing, or API v27.0 guardrail"
                )
            for idx, item in enumerate(ch25_report.priority_fix_plan, start=1):
                upper_item = item.upper()
                if ch25_report.scaling_blocked or any(k in upper_item for k in _ch25_block_keywords):
                    extra_blockers.append(f"CH25_ENTERPRISE_GOVERNANCE: {item[:80]}")
                extra_treatments.append(
                    TreatmentActionDTO(
                        action_id=f"CH25_T{idx:02d}_ENTERPRISE_GOVERNANCE_API_V27",
                        action_type=TreatmentActionType.PAUSE_FATIGUED_AD,
                        tier=TreatmentTier.TIER_1_REPAIR,
                        target_id=act_id_str,
                        summary=f"Ch25 Enterprise Governance / Billing / API v27.0 Fix: {item[:120]}",
                        parameters={"status": "PAUSED", "protocol": "ENTERPRISE_GOVERNANCE_BILLING_API_V27_GUARDRAIL"},
                        default_status="PAUSED",
                        requires_hitl_approval=True,
                    )
                )

        inp = DiagnosisInput(
            ad_account_id=act_id_str,
            total_spend=_dec(args["total_spend"]),
            total_revenue=_dec(args["total_revenue"]),
            total_orders=int(args["total_orders"]),
            cogs_per_order=_dec(args["cogs_per_order"]),
            shipping_and_fees_per_order=_dec(args.get("shipping_and_fees_per_order", "0")),
            emq_score=_dec(args["emq_score"]),
            dedup_rate_pct=_dec(args["dedup_rate_pct"]),
            cfs_score=_dec(args["cfs_score"]),
            max_buc_pct=_dec(args.get("max_buc_pct", "0")),
            has_prod_test_event_code=has_prod_test_code_leak,
            uses_deprecated_view_window=uses_deprecated_view,
            creatives=creatives,
            ncac_campaigns=ncac_campaigns,
            catalogs=catalogs,
            overlap_pairs=overlap_pairs,
            extra_gate_blockers=tuple(extra_blockers),
            extra_treatments=tuple(extra_treatments),
        )
        report = self._engine.diagnose(inp)
        self._diagnoses[report.ad_account_id] = report
        self._state_store.save_diagnosis(report.ad_account_id, report)
        warnings: List[str] = list(etl_warnings)
        if report.five_gate_preview and report.five_gate_preview.failed_gates:
            warnings.append(
                f"Tier 3 scaling currently gated by: {', '.join(report.five_gate_preview.failed_gates)}"
            )
        out = report.to_dict()
        if etl_summary is not None:
            out["etl_summary"] = etl_summary
        if ch1_report is not None:
            out["chapter1_signal_audit"] = ch1_report.model_dump(mode="json")
            if not ch1_report.overall_passed:
                warnings.append(
                    f"Chapter 1 Signal Audit failed: {len(ch1_report.priority_fix_plan)} priority fix(es)."
                )
        if ch2_report is not None:
            out["chapter2_attribution_audit"] = ch2_report.model_dump(mode="json")
            if not ch2_report.overall_passed:
                warnings.append(
                    f"Chapter 2 Attribution Audit failed: {len(ch2_report.priority_fix_plan)} priority fix(es)."
                )
        if ch3_report is not None:
            out["chapter3_auction_audit"] = ch3_report.model_dump(mode="json")
            if not ch3_report.overall_passed:
                warnings.append(
                    f"Chapter 3 Auction Audit failed: {len(ch3_report.priority_fix_plan)} priority fix(es)."
                )
        if ch4_report is not None:
            out["chapter4_bidding_pacing_audit"] = ch4_report.model_dump(mode="json")
            if not ch4_report.overall_passed:
                warnings.append(
                    f"Chapter 4 Bidding/Pacing Audit failed: {len(ch4_report.priority_fix_plan)} priority fix(es)."
                )
        if ch5_report is not None:
            out["chapter5_structure_audit"] = ch5_report.model_dump(mode="json")
            if not ch5_report.overall_passed:
                warnings.append(
                    f"Chapter 5 Structure Audit failed: {len(ch5_report.priority_fix_plan)} finding(s)."
                )
            warnings.extend(ch5_report.warnings)
        if ch6_report is not None:
            out["chapter6_creative_audit"] = ch6_report.model_dump(mode="json")
            if not ch6_report.overall_passed:
                warnings.append(
                    f"Chapter 6 Creative Audit failed: {len(ch6_report.priority_fix_plan)} finding(s)."
                )
            warnings.extend(ch6_report.warnings)
        if ch7_report is not None:
            out["chapter7_budget_scaling_audit"] = ch7_report.model_dump(mode="json")
            if not ch7_report.overall_passed:
                warnings.append(
                    f"Chapter 7 Budget Scaling Audit failed: {len(ch7_report.priority_fix_plan)} finding(s)."
                )
            warnings.extend(ch7_report.warnings)
        if ch8_report is not None:
            out["chapter8_incrementality_mer_audit"] = ch8_report.model_dump(mode="json")
            if not ch8_report.overall_passed:
                warnings.append(
                    f"Chapter 8 Incrementality & MER Audit failed: {len(ch8_report.priority_fix_plan)} finding(s)."
                )
            warnings.extend(ch8_report.warnings)
        if ch9_report is not None:
            out["chapter9_ops_dashboard_audit"] = ch9_report.model_dump(mode="json")
            if not ch9_report.overall_passed:
                warnings.append(
                    f"Chapter 9 Ops & Dashboard Audit failed: {len(ch9_report.priority_fix_plan)} finding(s)."
                )
            warnings.extend(ch9_report.warnings)
        if ch10_report is not None:
            out["chapter10_security_recovery_audit"] = ch10_report.model_dump(mode="json")
            if not ch10_report.overall_passed:
                warnings.append(
                    f"Chapter 10 Security & Recovery Audit failed: {len(ch10_report.priority_fix_plan)} finding(s)."
                )
            warnings.extend(ch10_report.warnings)
        if ch11_report is not None:
            out["chapter11_mobile_checkout_utm_speed_audit"] = ch11_report.model_dump(mode="json")
            if not ch11_report.overall_passed:
                warnings.append(
                    f"Chapter 11 Mobile Checkout, UTM & Speed Audit failed: {len(ch11_report.priority_fix_plan)} finding(s)."
                )
            warnings.extend(ch11_report.warnings)
        if ch12_report is not None:
            out["chapter12_offer_copy_cro_audit"] = ch12_report.model_dump(mode="json")
            if not ch12_report.overall_passed:
                warnings.append(
                    f"Chapter 12 Offer, Copywriting & CRO Audit failed: {len(ch12_report.priority_fix_plan)} finding(s)."
                )
            warnings.extend(ch12_report.warnings)
        if ch13_report is not None:
            out["chapter13_automation_velocity_audit"] = ch13_report.model_dump(mode="json")
            if not ch13_report.overall_passed:
                warnings.append(
                    f"Chapter 13 Automation & Velocity Guardrail Audit failed: {len(ch13_report.priority_fix_plan)} finding(s)."
                )
            warnings.extend(ch13_report.warnings)
        if ch14_report is not None:
            out["chapter14_annual_growth_blueprint_audit"] = ch14_report.model_dump(mode="json")
            if not ch14_report.overall_passed:
                warnings.append(
                    f"Chapter 14 Annual Growth Blueprint Audit failed: {len(ch14_report.priority_fix_plan)} finding(s)."
                )
            warnings.extend(ch14_report.warnings)
        if ch15_report is not None:
            out["chapter15_sgtm_datalayer_dedup_audit"] = ch15_report.model_dump(mode="json")
            if not ch15_report.overall_passed:
                warnings.append(
                    f"Chapter 15 sGTM/DataLayer/Dedup Audit failed: {len(ch15_report.priority_fix_plan)} finding(s)."
                )
            warnings.extend(ch15_report.warnings)
        if ch16_report is not None:
            out["chapter16_itp_bot_crm_emq_audit"] = ch16_report.model_dump(mode="json")
            if not ch16_report.overall_passed:
                warnings.append(
                    f"Chapter 16 ITP/Bot/CRM/EMQ Audit failed: {len(ch16_report.priority_fix_plan)} finding(s)."
                )
            warnings.extend(ch16_report.warnings)
        if ch17_report is not None:
            out["chapter17_multi_business_model_audit"] = ch17_report.model_dump(mode="json")
            if not ch17_report.overall_passed:
                warnings.append(
                    f"Chapter 17 Multi-Business Model Audit failed: {len(ch17_report.priority_fix_plan)} finding(s)."
                )
            warnings.extend(ch17_report.warnings)
        if ch18_report is not None:
            out["chapter18_catalog_dpa_audit"] = ch18_report.model_dump(mode="json")
            if not ch18_report.overall_passed:
                warnings.append(
                    f"Chapter 18 Catalog & DPA Audit failed: {len(ch18_report.priority_fix_plan)} finding(s)."
                )
            warnings.extend(ch18_report.warnings)
        if ch19_report is not None:
            out["chapter19_unit_economics_cod_incrementality_audit"] = ch19_report.model_dump(mode="json")
            if not ch19_report.overall_passed:
                warnings.append(
                    f"Chapter 19 Unit Economics, COD & Incrementality Audit failed: {len(ch19_report.priority_fix_plan)} finding(s)."
                )
            warnings.extend(ch19_report.warnings)
        if ch20_report is not None:
            out["chapter20_creative_ops_whitelisting_safety_audit"] = ch20_report.model_dump(mode="json")
            if not ch20_report.overall_passed:
                warnings.append(
                    f"Chapter 20 Creative Ops, Whitelisting & Brand Safety Audit failed: {len(ch20_report.priority_fix_plan)} finding(s)."
                )
            warnings.extend(ch20_report.warnings)
        if ch21_report is not None:
            out["chapter21_governance_cfs_privacy_billing_audit"] = ch21_report.model_dump(mode="json")
            if not ch21_report.overall_passed:
                warnings.append(
                    f"Chapter 21 Governance, CFS, Privacy/LDU & Billing Audit failed: {len(ch21_report.priority_fix_plan)} finding(s)."
                )
            warnings.extend(ch21_report.warnings)
        if ch22_report is not None:
            out["chapter22_peak_season_multimarket_api_audit"] = ch22_report.model_dump(mode="json")
            if not ch22_report.overall_passed:
                warnings.append(
                    f"Chapter 22 Peak Season, Multi-Market, Marketing API & Crisis Audit failed: {len(ch22_report.priority_fix_plan)} finding(s)."
                )
            warnings.extend(ch22_report.warnings)
        if ch23_report is not None:
            out["chapter23_modern_ai_attribution_creative_audit"] = ch23_report.model_dump(mode="json")
            if not ch23_report.overall_passed:
                warnings.append(
                    f"Chapter 23 Modern Meta AI, Attribution & Creative Audit failed: {len(ch23_report.priority_fix_plan)} finding(s)."
                )
            warnings.extend(ch23_report.warnings)
        if ch24_report is not None:
            out["chapter24_specialized_verticals_audit"] = ch24_report.model_dump(mode="json")
            if not ch24_report.overall_passed:
                warnings.append(
                    f"Chapter 24 Specialized Verticals & Enterprise Scaling Audit failed: {len(ch24_report.priority_fix_plan)} finding(s)."
                )
            warnings.extend(ch24_report.warnings)
        if ch25_report is not None:
            out["chapter25_enterprise_governance_audit"] = ch25_report.model_dump(mode="json")
            if not ch25_report.overall_passed:
                warnings.append(
                    f"Chapter 25 Enterprise Governance, Billing & API v27.0 Audit failed: {len(ch25_report.priority_fix_plan)} finding(s)."
                )
            warnings.extend(ch25_report.warnings)
        return out, warnings

    def _handle_treat(self, args: Mapping[str, Any]) -> Tuple[Dict[str, Any], List[str]]:
        ad_account_id = str(args["ad_account_id"])
        diagnosis = self._diagnoses.get(ad_account_id) or self._state_store.load_diagnosis(ad_account_id)
        if diagnosis is None:
            raise ValueError(
                f"No Phase 1 diagnosis cached for ad_account_id={ad_account_id!r}; run meta_hospital_diagnose first"
            )

        _, capi, camp_gw = self._get_meta_stack()
        adapter = MetaAdsExecutionAdapter(camp_gw, capi)

        parsed_specs: Dict[str, OutcomeSalesSpecDTO] = {}
        for act_id, raw_spec in (args.get("campaign_specs") or {}).items():
            parsed_specs[str(act_id)] = OutcomeSalesSpecDTO(
                ad_account_id=str(raw_spec.get("ad_account_id", ad_account_id)),
                campaign_name=str(raw_spec["campaign_name"]),
                adset_name=str(raw_spec["adset_name"]),
                pixel_id=str(raw_spec["pixel_id"]),
                custom_event_type=str(raw_spec.get("custom_event_type", "PURCHASE")),
                status=str(raw_spec.get("status", "PAUSED")),
                confirm_active_spend=bool(raw_spec.get("confirm_active_spend", False)),
                daily_budget=_dec(raw_spec["daily_budget"]) if raw_spec.get("daily_budget") is not None else None,
                lifetime_budget=(
                    _dec(raw_spec["lifetime_budget"]) if raw_spec.get("lifetime_budget") is not None else None
                ),
                bid_strategy=BidStrategy(str(raw_spec.get("bid_strategy", BidStrategy.LOWEST_COST_WITHOUT_CAP.value))),
                bid_amount=_dec(raw_spec["bid_amount"]) if raw_spec.get("bid_amount") is not None else None,
                roas_average_floor=(
                    _dec(raw_spec["roas_average_floor"]) if raw_spec.get("roas_average_floor") is not None else None
                ),
                special_ad_categories=tuple(str(c) for c in (raw_spec.get("special_ad_categories") or ())),
                countries=tuple(str(c) for c in (raw_spec.get("countries") or ("US",))),
                advantage_audience=int(raw_spec.get("advantage_audience", 1)),
                restrict_mobile_devices_v27=bool(raw_spec.get("restrict_mobile_devices_v27", False)),
                excluded_custom_audience_ids=tuple(
                    str(x) for x in (raw_spec.get("excluded_custom_audience_ids") or ())
                ),
                start_time=raw_spec.get("start_time"),
                end_time=raw_spec.get("end_time"),
                extra_params=dict(raw_spec.get("extra_params") or {}),
            )

        parsed_schedules: Dict[str, BudgetScheduleSpecDTO] = {}
        for act_id, raw_s in (args.get("budget_schedules") or {}).items():
            parsed_schedules[str(act_id)] = BudgetScheduleSpecDTO(
                target_object_id=str(raw_s["target_object_id"]),
                budget_value=int(raw_s["budget_value"]),
                budget_value_type=str(raw_s["budget_value_type"]),
                time_start=int(raw_s["time_start"]),
                time_end=int(raw_s["time_end"]),
                min_roas_floor=_dec(raw_s["min_roas_floor"]),
            )

        exec_report = self._engine.treat(
            diagnosis=diagnosis,
            approved_action_ids=[str(x) for x in (args.get("approved_action_ids") or ())],
            gateway=adapter,
            hitl_approved=bool(args.get("hitl_approved", False)),
            has_prod_test_event_code=bool(args.get("has_prod_test_event_code", False)),
            uses_deprecated_view_window=bool(args.get("uses_deprecated_view_window", False)),
            last_mutation_epoch=(
                int(args["last_mutation_epoch"]) if args.get("last_mutation_epoch") is not None else None
            ),
            campaign_specs=parsed_specs,
            budget_schedules=parsed_schedules,
        )
        return exec_report.to_dict(), list(exec_report.warnings)

    def _handle_capi_dispatch(self, args: Mapping[str, Any]) -> Tuple[Dict[str, Any], List[str]]:
        _, capi, _ = self._get_meta_stack()
        mode = str(args.get("mode", "web")).strip().lower()

        if mode == "crm":
            raw_ev = args.get("crm_event")
            if not isinstance(raw_ev, Mapping):
                raise ValueError("crm_event object is required when mode='crm'")
            crm_dto = CrmCapiLeadEventDTO(
                dataset_id=str(raw_ev["dataset_id"]),
                event_id=str(raw_ev["event_id"]),
                event_time=int(raw_ev["event_time"]),
                stage=CrmLeadStage(str(raw_ev["stage"])),
                lead_id=int(raw_ev["lead_id"]) if raw_ev.get("lead_id") is not None else None,
                ctwa_clid=str(raw_ev["ctwa_clid"]) if raw_ev.get("ctwa_clid") is not None else None,
                lead_event_source=str(raw_ev["lead_event_source"]),
                value=_dec(raw_ev["value"]) if raw_ev.get("value") is not None else None,
                currency=str(raw_ev.get("currency", "USD")),
                external_id_sha256=raw_ev.get("external_id_sha256"),
            )
            res = capi.dispatch_crm_lead_event(crm_dto)
            return res.to_dict(), list(res.emq_warnings)

        pixel_id = str(args.get("pixel_id", "")).strip()
        raw_events = args.get("events") or ()
        event_dtos: List[CapiEventDTO] = []
        for ev in raw_events:
            ud = ev.get("user_data") or {}
            cd = ev.get("custom_data")
            custom_dto = (
                CapiCustomDataDTO(
                    currency=str(cd.get("currency", "USD")),
                    value=_dec(cd.get("value", "0")),
                    content_ids=tuple(str(x) for x in (cd.get("content_ids") or ())),
                    content_type=cd.get("content_type"),
                    num_items=int(cd["num_items"]) if cd.get("num_items") is not None else None,
                    order_id=cd.get("order_id"),
                )
                if isinstance(cd, Mapping)
                else None
            )
            event_dtos.append(
                CapiEventDTO(
                    event_name=str(ev["event_name"]),
                    event_time=int(ev["event_time"]),
                    event_id=str(ev["event_id"]),
                    action_source=str(ev.get("action_source", "website")),
                    event_source_url=ev.get("event_source_url"),
                    opt_out=bool(ev.get("opt_out", False)),
                    user_data=CapiUserDataDTO(
                        em=tuple(str(x) for x in (ud.get("em") or ())),
                        ph=tuple(str(x) for x in (ud.get("ph") or ())),
                        fn=tuple(str(x) for x in (ud.get("fn") or ())),
                        ln=tuple(str(x) for x in (ud.get("ln") or ())),
                        ct=tuple(str(x) for x in (ud.get("ct") or ())),
                        st=tuple(str(x) for x in (ud.get("st") or ())),
                        zp=tuple(str(x) for x in (ud.get("zp") or ())),
                        country=tuple(str(x) for x in (ud.get("country") or ())),
                        db=tuple(str(x) for x in (ud.get("db") or ())),
                        ge=tuple(str(x) for x in (ud.get("ge") or ())),
                        external_id=tuple(str(x) for x in (ud.get("external_id") or ())),
                        fbc=ud.get("fbc"),
                        fbp=ud.get("fbp"),
                        client_ip_address=ud.get("client_ip_address"),
                        client_user_agent=ud.get("client_user_agent"),
                        fb_login_id=int(ud["fb_login_id"]) if ud.get("fb_login_id") is not None else None,
                        lead_id=int(ud["lead_id"]) if ud.get("lead_id") is not None else None,
                        ctwa_clid=str(ud["ctwa_clid"]) if ud.get("ctwa_clid") is not None else None,
                    ),
                    custom_data=custom_dto,
                )
            )

        req_dto = CapiDispatchRequestDTO(
            pixel_id=pixel_id,
            events=tuple(event_dtos),
            test_event_code=args.get("test_event_code"),
            is_production=bool(args.get("is_production", True)),
        )
        res = capi.dispatch_web_events(req_dto)
        return res.to_dict(), list(res.emq_warnings)

    def _handle_ad_library_xray(self, args: Mapping[str, Any]) -> Tuple[Dict[str, Any], List[str]]:
        client, _, _ = self._get_meta_stack()
        countries = [str(c).strip().upper() for c in (args.get("ad_reached_countries") or ()) if str(c).strip()]
        if not countries:
            raise ValueError("ad_reached_countries must include at least one ISO country code")

        ad_type = str(args.get("ad_type", "ALL")).strip().upper()
        ad_active_status = str(args.get("ad_active_status", "ACTIVE")).strip().upper()
        warnings: List[str] = []

        if ad_type != "POLITICAL_AND_ISSUE_ADS" and not any(c in _EU_UK_ISO_CODES for c in countries):
            if self._browser_bridge is not None and bool(args.get("use_browser_bridge", False)):
                xray = self._browser_bridge.scrape_non_eu_ad_library(
                    session_id=str(args.get("session_id", "xray_default")),
                    query=str(args.get("search_terms", "")),
                    country=countries[0],
                    reuse_existing=True,
                )
                return xray.to_dict(), list(xray.warnings)
            warnings.append(
                "Non-EU/UK commercial query detected: Meta /ads_archive API returns empty for US/non-EU "
                "commercial ads; escalate to Mode A stealth_open_page + stealth_get_snapshot."
            )

        params: Dict[str, Any] = {
            "ad_reached_countries": json.dumps(countries),
            "ad_type": ad_type,
            "ad_active_status": ad_active_status,
            "limit": int(args.get("limit", 25)),
            "fields": (
                "id,page_id,page_name,ad_delivery_start_time,ad_delivery_stop_time,"
                "ad_creative_bodies,ad_creative_link_titles,ad_snapshot_url,"
                "publisher_platforms,eu_total_reach"
            ),
        }
        if args.get("search_terms"):
            params["search_terms"] = str(args["search_terms"])[:100]
        if args.get("search_page_ids"):
            params["search_page_ids"] = json.dumps([str(p) for p in args["search_page_ids"][:10]])

        resp = client.request("GET", "ads_archive", params=params)
        ads = resp.get("data", []) if isinstance(resp.get("data"), list) else []
        return {
            "count": len(ads),
            "ads": ads,
            "has_next_page": bool((resp.get("paging") or {}).get("next")),
        }, warnings

    def _handle_colab_econometrics(self, args: Mapping[str, Any]) -> Tuple[Dict[str, Any], List[str]]:
        bridge = self._get_colab_bridge()
        job_type = ColabJobType(str(args["job_type"]))
        dataset = args.get("dataset")
        if not isinstance(dataset, Mapping):
            raise ValueError("dataset object is required for Colab econometrics job")
        job_dto = bridge.run_econometrics_job(
            job_type=job_type,
            dataset=dataset,
            always_delete_runtime=bool(args.get("always_delete_runtime", True)),
        )
        return job_dto.to_dict(), list(job_dto.warnings)
