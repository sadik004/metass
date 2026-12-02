# File: E:\Cortexa\src\cortexa\brain\meta_hospital_engine.py
"""L1 Meta Hospital 2-Phase Orchestrator (Phase 1 Diagnosis -> HITL -> Phase 2 Treatment).

Strict DAG & engineering invariants (arch_gate.py compliant):
- Zero upward imports from cortexa.gateways (L2 injected via MetaExecutionGatewayProtocol).
- Pure Python stdlib + Decimal + L0 contracts + sibling L1 brain auditors.
- Zero unittest.mock, zero time.sleep, zero silent except: pass, zero placeholder stubs.
- Enforces 3-Tier 5-Gate Fail-Closed Integrity Verifier, status="PAUSED" defaults,
  duck-typed Saga Rollback capture, and explicit warnings audit trail.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
import logging
import time
from typing import Any, Callable, Dict, List, Mapping, Optional, Protocol, Sequence, Tuple

from cortexa.brain.catalog_auction_auditor import (
    AuctionOverlapAuditor,
    CatalogMarginAuditor,
    SeasonalityBidFloorValidator,
    SkuTelemetry,
)
from cortexa.brain.creative_stat_auditor import (
    CreativeHealthAuditor,
    NcacSignificanceAuditor,
    compute_unit_economics,
)
from cortexa.brain.five_gate_verifier import FiveGateIntegrityVerifier
from cortexa.contracts.meta_ads_models import (
    AdvantageState,
    AuctionOverlapDTO,
    BudgetScheduleSpecDTO,
    CapiDispatchRequestDTO,
    CapiDispatchResultDTO,
    CatalogCustomLabelAuditDTO,
    CreativeMetricsDTO,
    CreativeVerdict,
    CrmCapiLeadEventDTO,
    FiveGateAuditInputDTO,
    FiveGateVerdictDTO,
    GateVerdict,
    HospitalDiagnosisDTO,
    NcacSignificanceDTO,
    OutcomeSalesResultDTO,
    OutcomeSalesSpecDTO,
    SagaRollbackReceiptDTO,
    SignificanceVerdict,
    TreatmentActionDTO,
    TreatmentActionType,
    TreatmentTier,
    _SerializableDTO,
)


_logger = logging.getLogger(__name__)
_ZERO = Decimal("0")
_MIN_EMQ = Decimal("8.50")
_MIN_DEDUP = Decimal("95.00")
_MAX_CANNIBALIZATION_PCT = Decimal("25.00")


# ---------------------------------------------------------------------------
# L2 Dependency-Inversion Protocols (Zero Upward Imports)
# ---------------------------------------------------------------------------
class MetaExecutionGatewayProtocol(Protocol):
    """Protocol implemented by L2 gateways (e.g., meta_capi.py) for Phase 2 execution."""

    def pause_object(self, object_id: str) -> Dict[str, Any]:
        ...

    def create_outcome_sales_campaign(
        self,
        spec: OutcomeSalesSpecDTO,
        *,
        gross_margin_ratio: Optional[Decimal] = None,
    ) -> OutcomeSalesResultDTO:
        ...

    def attach_budget_schedule(self, spec: BudgetScheduleSpecDTO) -> BudgetScheduleSpecDTO:
        ...

    def dispatch_web_events(self, req: CapiDispatchRequestDTO) -> CapiDispatchResultDTO:
        ...

    def dispatch_crm_lead_event(self, ev: CrmCapiLeadEventDTO) -> CapiDispatchResultDTO:
        ...


# ---------------------------------------------------------------------------
# Phase 1 Diagnosis Input & Phase 2 Execution Report DTOs
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class CreativeAuditInput:
    ad_id: str
    ad_name: str
    impressions: int
    video_3s_views: int
    thruplay_views: int
    link_clicks: int
    spend: Decimal
    frequency_7d: Decimal
    is_retargeting: bool = False
    prior_ctr_pct: Optional[Decimal] = None


@dataclass(frozen=True)
class NcacAuditInput:
    campaign_id: str
    total_spend: Decimal
    new_customer_orders: int
    returning_customer_orders: int
    new_customer_revenue: Decimal
    returning_customer_revenue: Decimal
    control_conversions: int
    control_trials: int
    variant_conversions: int
    variant_trials: int


@dataclass(frozen=True)
class CatalogAuditInput:
    catalog_id: str
    skus: Tuple[SkuTelemetry, ...]
    label_slot: str = "custom_label_0"
    curated_product_set_id: Optional[str] = None


@dataclass(frozen=True)
class OverlapAuditInput:
    adset_a_id: str
    adset_b_id: str
    overlap_rate_pct: Decimal
    adset_spends: Tuple[Decimal, ...]


@dataclass(frozen=True)
class DiagnosisInput:
    ad_account_id: str
    total_spend: Decimal
    total_revenue: Decimal
    total_orders: int
    cogs_per_order: Decimal
    shipping_and_fees_per_order: Decimal
    emq_score: Decimal
    dedup_rate_pct: Decimal
    cfs_score: Decimal
    max_buc_pct: Decimal
    has_prod_test_event_code: bool = False
    uses_deprecated_view_window: bool = False
    creatives: Tuple[CreativeAuditInput, ...] = ()
    ncac_campaigns: Tuple[NcacAuditInput, ...] = ()
    catalogs: Tuple[CatalogAuditInput, ...] = ()
    overlap_pairs: Tuple[OverlapAuditInput, ...] = ()
    extra_gate_blockers: Tuple[str, ...] = ()
    extra_treatments: Tuple[TreatmentActionDTO, ...] = ()


@dataclass(frozen=True)
class TreatmentActionOutcome(_SerializableDTO):
    action_id: str
    action_type: TreatmentActionType
    tier: TreatmentTier
    executed: bool
    gate_verdict: FiveGateVerdictDTO
    result_payload: Dict[str, Any] = field(default_factory=dict)
    rollback_receipt: Optional[SagaRollbackReceiptDTO] = None
    error_message: Optional[str] = None


@dataclass(frozen=True)
class TreatmentExecutionReport(_SerializableDTO):
    ad_account_id: str
    executed_at_epoch: int
    total_requested: int
    executed_count: int
    aborted_count: int
    failed_count: int
    outcomes: Tuple[TreatmentActionOutcome, ...] = ()
    warnings: Tuple[str, ...] = ()


# ---------------------------------------------------------------------------
# Meta Hospital 2-Phase Orchestrator
# ---------------------------------------------------------------------------
class MetaHospitalEngine:
    """Orchestrates Phase 1 Diagnosis and Phase 2 Fail-Closed Treatments."""

    def __init__(
        self,
        *,
        verifier: Optional[FiveGateIntegrityVerifier] = None,
        creative_auditor: Optional[CreativeHealthAuditor] = None,
        ncac_auditor: Optional[NcacSignificanceAuditor] = None,
        catalog_auditor: Optional[CatalogMarginAuditor] = None,
        overlap_auditor: Optional[AuctionOverlapAuditor] = None,
        seasonality_validator: Optional[SeasonalityBidFloorValidator] = None,
        clock_epoch: Callable[[], int] = lambda: int(time.time()),
    ) -> None:
        self._verifier = verifier or FiveGateIntegrityVerifier()
        self._creative = creative_auditor or CreativeHealthAuditor()
        self._ncac = ncac_auditor or NcacSignificanceAuditor()
        self._catalog = catalog_auditor or CatalogMarginAuditor()
        self._overlap = overlap_auditor or AuctionOverlapAuditor()
        self._seasonality = seasonality_validator or SeasonalityBidFloorValidator()
        self._clock_epoch = clock_epoch

    def diagnose(self, inp: DiagnosisInput) -> HospitalDiagnosisDTO:
        """Phase 1: Compute unit economics, run all domain auditors, and queue 3-Tier treatments."""
        unit_econ = compute_unit_economics(
            spend=inp.total_spend,
            revenue=inp.total_revenue,
            orders=inp.total_orders,
            cogs_per_order=inp.cogs_per_order,
            shipping_and_fees_per_order=inp.shipping_and_fees_per_order,
        )

        creative_results: List[CreativeMetricsDTO] = [
            self._creative.audit_creative(
                ad_id=c.ad_id,
                ad_name=c.ad_name,
                impressions=c.impressions,
                video_3s_views=c.video_3s_views,
                thruplay_views=c.thruplay_views,
                link_clicks=c.link_clicks,
                spend=c.spend,
                frequency_7d=c.frequency_7d,
                cfs_score=inp.cfs_score,
                is_retargeting=c.is_retargeting,
                prior_ctr_pct=c.prior_ctr_pct,
            )
            for c in inp.creatives
        ]

        ncac_results: List[NcacSignificanceDTO] = [
            self._ncac.audit_campaign(
                campaign_id=n.campaign_id,
                total_spend=n.total_spend,
                new_customer_orders=n.new_customer_orders,
                returning_customer_orders=n.returning_customer_orders,
                new_customer_revenue=n.new_customer_revenue,
                returning_customer_revenue=n.returning_customer_revenue,
                control_conversions=n.control_conversions,
                control_trials=n.control_trials,
                variant_conversions=n.variant_conversions,
                variant_trials=n.variant_trials,
            )
            for n in inp.ncac_campaigns
        ]

        catalog_results: List[CatalogCustomLabelAuditDTO] = []
        for cat in inp.catalogs:
            dto, _ = self._catalog.audit_catalog(
                catalog_id=cat.catalog_id,
                skus=cat.skus,
                label_slot=cat.label_slot,
                curated_product_set_id=cat.curated_product_set_id,
            )
            catalog_results.append(dto)

        overlap_results: List[AuctionOverlapDTO] = [
            self._overlap.audit_pair(
                adset_a_id=ov.adset_a_id,
                adset_b_id=ov.adset_b_id,
                overlap_rate_pct=ov.overlap_rate_pct,
                adset_spends=ov.adset_spends,
            )
            for ov in inp.overlap_pairs
        ]

        # Build prioritized 3-Tier Treatment Plan (PAUSED by default)
        treatments: List[TreatmentActionDTO] = []
        seq = 1

        # Tier 1: Repairs & Defensive Pauses
        if inp.emq_score < _MIN_EMQ or inp.dedup_rate_pct < _MIN_DEDUP:
            treatments.append(
                TreatmentActionDTO(
                    action_id=f"T{seq:02d}_CAPI_REPAIR",
                    action_type=TreatmentActionType.FIX_CAPI_TRACKING,
                    tier=TreatmentTier.TIER_1_REPAIR,
                    target_id=inp.ad_account_id,
                    summary=f"Repair CAPI/EMQ (EMQ={inp.emq_score}, Dedup={inp.dedup_rate_pct}%)",
                    parameters={"emq": str(inp.emq_score), "dedup_pct": str(inp.dedup_rate_pct)},
                    default_status="PAUSED",
                    requires_hitl_approval=True,
                )
            )
            seq += 1

        for cr in creative_results:
            if cr.verdict in (CreativeVerdict.FATIGUED, CreativeVerdict.CFS_RISK):
                treatments.append(
                    TreatmentActionDTO(
                        action_id=f"T{seq:02d}_PAUSE_{cr.ad_id}",
                        action_type=TreatmentActionType.PAUSE_FATIGUED_AD,
                        tier=TreatmentTier.TIER_1_REPAIR,
                        target_id=cr.ad_id,
                        summary=f"Pause ad {cr.ad_name} ({cr.verdict.value}, freq={cr.frequency_7d})",
                        parameters={"ad_id": cr.ad_id, "reason": cr.verdict.value},
                        default_status="PAUSED",
                        requires_hitl_approval=True,
                    )
                )
                seq += 1

        for nc in ncac_results:
            if nc.returning_cannibalization_pct > _MAX_CANNIBALIZATION_PCT:
                treatments.append(
                    TreatmentActionDTO(
                        action_id=f"T{seq:02d}_EXCLUDE_BUYERS_{nc.campaign_id}",
                        action_type=TreatmentActionType.ADD_BUYER_EXCLUSION,
                        tier=TreatmentTier.TIER_1_REPAIR,
                        target_id=nc.campaign_id,
                        summary=(
                            f"Add 180d buyer exclusion on {nc.campaign_id} "
                            f"(returning={nc.returning_cannibalization_pct}%)"
                        ),
                        parameters={"campaign_id": nc.campaign_id},
                        default_status="PAUSED",
                        requires_hitl_approval=True,
                    )
                )
                seq += 1

        # Tier 2: Staged PAUSED Launches & Catalog Curation
        for cat_dto in catalog_results:
            if cat_dto.zombie_skus > 0 or cat_dto.out_of_stock_waste_spend > _ZERO:
                treatments.append(
                    TreatmentActionDTO(
                        action_id=f"T{seq:02d}_CURATE_CATALOG_{cat_dto.catalog_id}",
                        action_type=TreatmentActionType.CREATE_CURATED_PRODUCT_SET,
                        tier=TreatmentTier.TIER_2_STAGED_PAUSED,
                        target_id=cat_dto.catalog_id,
                        summary=(
                            f"Create curated product set excluding {cat_dto.zombie_skus} Zombies "
                            f"& ${cat_dto.out_of_stock_waste_spend} OOS waste"
                        ),
                        parameters={
                            "catalog_id": cat_dto.catalog_id,
                            "filter": self._catalog.build_curated_product_set_filter(cat_dto.label_slot),
                        },
                        default_status="PAUSED",
                        requires_hitl_approval=True,
                    )
                )
                seq += 1

        max_overlap = max((ov.overlap_rate_pct for ov in overlap_results), default=_ZERO)
        if any(ov.is_self_bidding_risk for ov in overlap_results):
            treatments.append(
                TreatmentActionDTO(
                    action_id=f"T{seq:02d}_CONSOLIDATE_OUTCOME_SALES",
                    action_type=TreatmentActionType.CREATE_PAUSED_OUTCOME_SALES,
                    tier=TreatmentTier.TIER_2_STAGED_PAUSED,
                    target_id=inp.ad_account_id,
                    summary=f"Stage PAUSED unified OUTCOME_SALES campaign (max overlap={max_overlap}%)",
                    parameters={"status": "PAUSED"},
                    default_status="PAUSED",
                    requires_hitl_approval=True,
                )
            )
            seq += 1

        # Tier 3: Live Scaling Candidate (gated by Stat-Sig & Unit Economics)
        any_sig_winner = any(n.verdict == SignificanceVerdict.SIGNIFICANT_WINNER for n in ncac_results)
        if any_sig_winner and unit_econ.mer >= unit_econ.break_even_roas and unit_econ.cm2_per_order > _ZERO:
            winner_camp = next(
                n.campaign_id for n in ncac_results if n.verdict == SignificanceVerdict.SIGNIFICANT_WINNER
            )
            treatments.append(
                TreatmentActionDTO(
                    action_id=f"T{seq:02d}_SCALE_{winner_camp}",
                    action_type=TreatmentActionType.SCALE_BUDGET_OR_BID,
                    tier=TreatmentTier.TIER_3_LIVE_SCALE,
                    target_id=winner_camp,
                    summary=f"Scale statistically significant winner {winner_camp} (MER={unit_econ.mer})",
                    parameters={"campaign_id": winner_camp, "safe_scale_pct": "20"},
                    default_status="PAUSED",
                    requires_hitl_approval=True,
                )
            )
            seq += 1

        if inp.extra_treatments:
            treatments.extend(inp.extra_treatments)

        # Read-only Tier 3 5-Gate Preview
        preview_audit = FiveGateAuditInputDTO(
            tier=TreatmentTier.TIER_3_LIVE_SCALE,
            max_buc_pct=inp.max_buc_pct,
            has_prod_test_event_code=inp.has_prod_test_event_code,
            uses_deprecated_view_window=inp.uses_deprecated_view_window,
            emq_score=inp.emq_score,
            dedup_rate_pct=inp.dedup_rate_pct,
            mer=unit_econ.mer,
            break_even_roas=unit_econ.break_even_roas,
            cfs_score=inp.cfs_score,
            stat_sig_passed=(any_sig_winner if ncac_results else True),
            auction_overlap_pct=max_overlap,
            extra_blockers=inp.extra_gate_blockers,
        )
        five_gate_preview = self._verifier.evaluate(
            preview_audit,
            cm2_per_order=unit_econ.cm2_per_order,
            hitl_approved=False,
        )

        return HospitalDiagnosisDTO(
            ad_account_id=inp.ad_account_id,
            generated_at_epoch=self._clock_epoch(),
            unit_economics=unit_econ,
            emq_score=inp.emq_score,
            dedup_rate_pct=inp.dedup_rate_pct,
            cfs_score=inp.cfs_score,
            max_buc_pct=inp.max_buc_pct,
            creative_audits=tuple(creative_results),
            ncac_audits=tuple(ncac_results),
            catalog_audits=tuple(catalog_results),
            overlap_audits=tuple(overlap_results),
            queued_treatments=tuple(treatments),
            five_gate_preview=five_gate_preview,
        )

    def treat(
        self,
        *,
        diagnosis: HospitalDiagnosisDTO,
        approved_action_ids: Sequence[str],
        gateway: MetaExecutionGatewayProtocol,
        hitl_approved: bool = False,
        has_prod_test_event_code: bool = False,
        uses_deprecated_view_window: bool = False,
        last_mutation_epoch: Optional[int] = None,
        campaign_specs: Optional[Mapping[str, OutcomeSalesSpecDTO]] = None,
        budget_schedules: Optional[Mapping[str, BudgetScheduleSpecDTO]] = None,
        capi_requests: Optional[Mapping[str, CapiDispatchRequestDTO]] = None,
    ) -> TreatmentExecutionReport:
        """Phase 2: Enforce 3-Tier 5-Gate Verifier and execute HITL-approved treatments."""
        now_ts = self._clock_epoch()
        approved_set = set(approved_action_ids)
        by_id = {t.action_id: t for t in diagnosis.queued_treatments}
        max_overlap = max((ov.overlap_rate_pct for ov in diagnosis.overlap_audits), default=_ZERO)
        stat_sig_ok = (
            any(n.verdict == SignificanceVerdict.SIGNIFICANT_WINNER for n in diagnosis.ncac_audits)
            if diagnosis.ncac_audits
            else True
        )
        prefix = "GATE_5_CHAPTER_BLOCKER: "
        chapter_blockers = tuple(
            g[len(prefix):]
            for g in (diagnosis.five_gate_preview.failed_gates if diagnosis.five_gate_preview else ())
            if g.startswith(prefix)
        )

        outcomes: List[TreatmentActionOutcome] = []
        warnings: List[str] = []
        executed_count = 0
        aborted_count = 0
        failed_count = 0

        for action_id in approved_action_ids:
            action = by_id.get(action_id)
            if action is None:
                warnings.append(f"Unknown action_id requested: {action_id}")
                continue

            audit_input = FiveGateAuditInputDTO(
                tier=action.tier,
                max_buc_pct=diagnosis.max_buc_pct,
                has_prod_test_event_code=has_prod_test_event_code,
                uses_deprecated_view_window=uses_deprecated_view_window,
                emq_score=diagnosis.emq_score,
                dedup_rate_pct=diagnosis.dedup_rate_pct,
                mer=diagnosis.unit_economics.mer,
                break_even_roas=diagnosis.unit_economics.break_even_roas,
                cfs_score=diagnosis.cfs_score,
                stat_sig_passed=stat_sig_ok,
                auction_overlap_pct=max_overlap,
                extra_blockers=chapter_blockers,
            )

            spec_for_action = (campaign_specs or {}).get(action_id)
            target_status = spec_for_action.status if spec_for_action is not None else action.default_status
            verdict = self._verifier.evaluate(
                audit_input,
                target_status=target_status,
                advantage_state=AdvantageState.ADVANTAGE_PLUS_SALES,
                require_advantage_plus_sales=(
                    action.action_type == TreatmentActionType.CREATE_PAUSED_OUTCOME_SALES
                ),
                cm2_per_order=diagnosis.unit_economics.cm2_per_order,
                hitl_approved=(hitl_approved and action_id in approved_set),
                last_mutation_epoch=last_mutation_epoch,
                now_epoch=now_ts,
            )

            if verdict.verdict == GateVerdict.FAIL_CLOSED_ABORT:
                aborted_count += 1
                warnings.append(f"Aborted {action_id}: {'; '.join(verdict.failed_gates)}")
                outcomes.append(
                    TreatmentActionOutcome(
                        action_id=action.action_id,
                        action_type=action.action_type,
                        tier=action.tier,
                        executed=False,
                        gate_verdict=verdict,
                    )
                )
                continue

            # Execute approved action through injected L2 gateway Protocol
            try:
                payload = self._dispatch_action(
                    action=action,
                    gateway=gateway,
                    gross_margin_ratio=diagnosis.unit_economics.gross_margin_ratio,
                    campaign_specs=campaign_specs or {},
                    budget_schedules=budget_schedules or {},
                    capi_requests=capi_requests or {},
                )
                executed_count += 1
                outcomes.append(
                    TreatmentActionOutcome(
                        action_id=action.action_id,
                        action_type=action.action_type,
                        tier=action.tier,
                        executed=True,
                        gate_verdict=verdict,
                        result_payload=payload,
                    )
                )
            except Exception as exc:
                failed_count += 1
                receipt = getattr(exc, "receipt", None)
                rollback_dto = receipt if isinstance(receipt, SagaRollbackReceiptDTO) else None
                _logger.warning("Treatment %s failed: %s", action.action_id, exc)
                warnings.append(f"Execution failed for {action.action_id}: {exc}")
                outcomes.append(
                    TreatmentActionOutcome(
                        action_id=action.action_id,
                        action_type=action.action_type,
                        tier=action.tier,
                        executed=False,
                        gate_verdict=verdict,
                        rollback_receipt=rollback_dto,
                        error_message=str(exc),
                    )
                )

        return TreatmentExecutionReport(
            ad_account_id=diagnosis.ad_account_id,
            executed_at_epoch=now_ts,
            total_requested=len(approved_action_ids),
            executed_count=executed_count,
            aborted_count=aborted_count,
            failed_count=failed_count,
            outcomes=tuple(outcomes),
            warnings=tuple(warnings),
        )

    @staticmethod
    def _dispatch_action(
        *,
        action: TreatmentActionDTO,
        gateway: MetaExecutionGatewayProtocol,
        gross_margin_ratio: Decimal,
        campaign_specs: Mapping[str, OutcomeSalesSpecDTO],
        budget_schedules: Mapping[str, BudgetScheduleSpecDTO],
        capi_requests: Mapping[str, CapiDispatchRequestDTO],
    ) -> Dict[str, Any]:
        if action.action_type == TreatmentActionType.PAUSE_FATIGUED_AD:
            return gateway.pause_object(action.target_id)

        if action.action_type == TreatmentActionType.CREATE_PAUSED_OUTCOME_SALES:
            spec = campaign_specs.get(action.action_id)
            if spec is None:
                raise ValueError(f"Missing OutcomeSalesSpecDTO for {action.action_id}")
            res = gateway.create_outcome_sales_campaign(spec, gross_margin_ratio=gross_margin_ratio)
            return res.to_dict()

        if action.action_type == TreatmentActionType.SCHEDULE_PEAK_BUDGET:
            sched = budget_schedules.get(action.action_id)
            if sched is None:
                raise ValueError(f"Missing BudgetScheduleSpecDTO for {action.action_id}")
            verified_sched = gateway.attach_budget_schedule(sched)
            return verified_sched.to_dict()

        if action.action_type == TreatmentActionType.FIX_CAPI_TRACKING:
            capi_req = capi_requests.get(action.action_id)
            if capi_req is None:
                raise ValueError(f"Missing CapiDispatchRequestDTO for {action.action_id}")
            res = gateway.dispatch_web_events(capi_req)
            return res.to_dict()

        return {"status": "QUEUED_MANUAL_REVIEW", "action_id": action.action_id, "target_id": action.target_id}
