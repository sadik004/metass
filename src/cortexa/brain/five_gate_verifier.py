# File: E:\Cortexa\src\cortexa\brain\five_gate_verifier.py
"""3-Tier 5-Gate Fail-Closed Integrity Verifier for Cortexa 'metas' (Meta Hospital).

Enforces fail-closed mutation safety without deadlocking emergency repairs:
- Tier 1 (TIER_1_REPAIR): Gate 1 (BUC < 75%) + Gate 2 (zero prod test_event_code & zero 7d_view/28d_view).
- Tier 2 (TIER_2_STAGED_PAUSED): Gate 1 + Gate 2 + status=="PAUSED" + 3-lever ADVANTAGE_PLUS_SALES check.
- Tier 3 (TIER_3_LIVE_SCALE): All 5 Gates (BUC < 75%, prod hygiene, EMQ >= 8.5 & Dedup >= 95%,
  MER >= Break-Even & CM2 > 0, CFS >= 2.0) + 24h cooldown + HITL approval + Stat-Sig + Overlap < 20%.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
import time
from typing import Iterable, List, Optional, Tuple

from cortexa.contracts.meta_ads_models import (
    DEPRECATED_VIEW_WINDOWS,
    AdvantageState,
    FiveGateAuditInputDTO,
    FiveGateVerdictDTO,
    GateVerdict,
    TreatmentTier,
)


MAX_BUC_UTILIZATION_PCT = Decimal("75.00")
MIN_EMQ_SCORE = Decimal("8.50")
MIN_DEDUP_RATE_PCT = Decimal("95.00")
MIN_CFS_SCORE = Decimal("2.00")
MAX_AUCTION_OVERLAP_PCT = Decimal("20.00")
MIN_COOLDOWN_SECONDS = 24 * 3600
ZERO = Decimal("0")


class FailClosedGateError(ValueError):
    """Raised when fail-closed enforcement aborts a blocked Phase 2 mutation."""

    def __init__(self, verdict: FiveGateVerdictDTO) -> None:
        self.verdict = verdict
        summary = "; ".join(verdict.failed_gates)
        super().__init__(f"FAIL_CLOSED_ABORT ({verdict.tier.value}): {summary}")


def _assert_finite_decimal(name: str, value: Decimal) -> Decimal:
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ValueError(f"{name} must be a finite Decimal, got {value!r}")
    return value


def has_deprecated_attribution_windows(windows: Iterable[str]) -> bool:
    """Return True if any window uses 2026-deprecated 7d_view or 28d_view."""
    normalized = {str(w).strip().lower() for w in windows if str(w).strip()}
    return bool(DEPRECATED_VIEW_WINDOWS.intersection(normalized))


@dataclass(frozen=True)
class FiveGateThresholds:
    max_buc_pct: Decimal = MAX_BUC_UTILIZATION_PCT
    min_emq_score: Decimal = MIN_EMQ_SCORE
    min_dedup_rate_pct: Decimal = MIN_DEDUP_RATE_PCT
    min_cfs_score: Decimal = MIN_CFS_SCORE
    max_overlap_pct: Decimal = MAX_AUCTION_OVERLAP_PCT
    min_cooldown_seconds: int = MIN_COOLDOWN_SECONDS


class FiveGateIntegrityVerifier:
    """Stateless 3-Tier Fail-Closed Integrity Verifier for Phase 2 Meta Hospital Treatments."""

    def __init__(self, thresholds: Optional[FiveGateThresholds] = None) -> None:
        self._t = thresholds or FiveGateThresholds()

    def evaluate(
        self,
        audit: FiveGateAuditInputDTO,
        *,
        target_status: str = "PAUSED",
        advantage_state: AdvantageState = AdvantageState.ADVANTAGE_PLUS_SALES,
        require_advantage_plus_sales: bool = False,
        cm2_per_order: Optional[Decimal] = None,
        hitl_approved: bool = False,
        last_mutation_epoch: Optional[int] = None,
        now_epoch: Optional[int] = None,
    ) -> FiveGateVerdictDTO:
        """Evaluate an account snapshot against tier-appropriate fail-closed gates."""
        max_buc = _assert_finite_decimal("max_buc_pct", audit.max_buc_pct)
        emq = _assert_finite_decimal("emq_score", audit.emq_score)
        dedup = _assert_finite_decimal("dedup_rate_pct", audit.dedup_rate_pct)
        mer = _assert_finite_decimal("mer", audit.mer)
        be_roas = _assert_finite_decimal("break_even_roas", audit.break_even_roas)
        cfs = _assert_finite_decimal("cfs_score", audit.cfs_score)
        overlap = _assert_finite_decimal("auction_overlap_pct", audit.auction_overlap_pct)

        failed: List[str] = []
        bypassed: List[str] = []
        hints: List[str] = []

        # ------------------------------------------------------------------
        # Gate 1 (All Tiers): API Business Use Case Utilization < 75%
        # ------------------------------------------------------------------
        if max_buc >= self._t.max_buc_pct:
            failed.append(f"GATE_1_BUC_LIMIT: max_buc_pct={max_buc}% >= {self._t.max_buc_pct}%")
            hints.append("Defer non-urgent mutations to BaseTaskQueue and wait for BUC recovery.")

        # ------------------------------------------------------------------
        # Gate 2 (All Tiers): Production & 2026 Attribution Window Hygiene
        # ------------------------------------------------------------------
        if audit.has_prod_test_event_code:
            failed.append("GATE_2_PROD_TEST_CODE_LEAK: test_event_code present in production")
            hints.append("Strip test_event_code from production CAPI payloads before dispatch.")
        if audit.uses_deprecated_view_window:
            failed.append("GATE_2_DEPRECATED_VIEW_WINDOW: 7d_view/28d_view rejected in 2026 API")
            hints.append("Restrict action_attribution_windows to ['1d_click', '7d_click', '1d_view'].")

        # ------------------------------------------------------------------
        # Tier 1: Repair & Defensive Actions (Bypass Gates 3-5 intentionally)
        # ------------------------------------------------------------------
        if audit.tier == TreatmentTier.TIER_1_REPAIR:
            bypassed.extend(
                (
                    "GATE_3_SIGNAL_EMQ_DEDUP (bypassed for Tier 1 repair)",
                    "GATE_4_UNIT_ECONOMICS (bypassed for Tier 1 repair)",
                    "GATE_5_CFS_AND_SCALE_GUARDS (bypassed for Tier 1 repair)",
                )
            )
            return self._build_verdict(audit.tier, failed, bypassed, hints)

        # ------------------------------------------------------------------
        # Tier 2: Staged Paused Launches (Zero Live Spend)
        # ------------------------------------------------------------------
        if audit.tier == TreatmentTier.TIER_2_STAGED_PAUSED:
            if target_status.strip().upper() != "PAUSED":
                failed.append(f"TIER_2_PAUSED_REQUIRED: target_status={target_status!r} != 'PAUSED'")
                hints.append("Tier 2 staged launches must default strictly to status='PAUSED'.")
            if require_advantage_plus_sales and advantage_state != AdvantageState.ADVANTAGE_PLUS_SALES:
                failed.append(
                    f"TIER_2_ADVANTAGE_STATE: advantage_state={advantage_state.value} != 'ADVANTAGE_PLUS_SALES'"
                )
                hints.append(
                    "Enable all 3 Advantage+ levers (campaign budget, advantage_audience=1, zero placement exclusions)."
                )
            bypassed.extend(
                (
                    "GATE_3_SIGNAL_EMQ_DEDUP (bypassed for zero-spend PAUSED staging)",
                    "GATE_4_UNIT_ECONOMICS (bypassed for zero-spend PAUSED staging)",
                    "GATE_5_CFS_AND_SCALE_GUARDS (bypassed for zero-spend PAUSED staging)",
                )
            )
            return self._build_verdict(audit.tier, failed, bypassed, hints)

        # ------------------------------------------------------------------
        # Tier 3: Live Launch & Scale (All 5 Gates + Cooldown + HITL + Stat-Sig)
        # ------------------------------------------------------------------
        # Gate 3: Signal Integrity (EMQ >= 8.5 & Dedup >= 95%)
        if emq < self._t.min_emq_score:
            failed.append(f"GATE_3_EMQ_LOW: emq_score={emq} < {self._t.min_emq_score}")
            hints.append("Run Tier 1 CAPI repair: restore em/ph SHA-256 and unhashed fbc/fbp/IP/UA.")
        if dedup < self._t.min_dedup_rate_pct:
            failed.append(f"GATE_3_DEDUP_LOW: dedup_rate_pct={dedup}% < {self._t.min_dedup_rate_pct}%")
            hints.append("Align browser Pixel eventID with server CAPI event_id within 48h window.")

        # Gate 4: Unit Economics (MER >= Break-Even ROAS & CM2 > 0)
        if mer < be_roas:
            failed.append(f"GATE_4_MER_BELOW_BREAKEVEN: mer={mer} < break_even_roas={be_roas}")
            hints.append("Pause bleeding ads (Tier 1) and improve creative/offer before scaling spend.")
        if cm2_per_order is None:
            failed.append("GATE_4_CM2_MISSING: cm2_per_order is required for Tier 3 live scaling")
            hints.append("Supply verified Decimal CM2 per order from UnitEconomicsDTO.")
        else:
            cm2_val = _assert_finite_decimal("cm2_per_order", cm2_per_order)
            if cm2_val <= ZERO:
                failed.append(f"GATE_4_CM2_NON_POSITIVE: cm2_per_order={cm2_val} <= 0")
                hints.append("Contribution margin CM2 must be strictly positive before scaling.")

        # Gate 5: Account Safety (CFS >= 2.0), Cooldown, HITL, Stat-Sig & Overlap
        if cfs < self._t.min_cfs_score:
            failed.append(f"GATE_5_CFS_CRITICAL: cfs_score={cfs} < {self._t.min_cfs_score}")
            hints.append("Resolve fulfillment/product quality issues to recover CFS >= 2.0 before scaling.")
        if not audit.stat_sig_passed:
            failed.append("GATE_5_STAT_SIG_UNMET: experiment underpowered or not statistically significant")
            hints.append("Wait for >= 50 conversions per arm and p_value < alpha before scaling.")
        if overlap >= self._t.max_overlap_pct:
            failed.append(f"GATE_5_AUCTION_OVERLAP: overlap={overlap}% >= {self._t.max_overlap_pct}%")
            hints.append("Consolidate overlapping ad sets into unified Advantage+ Sales before scaling.")
        if not hitl_approved:
            failed.append("GATE_5_HITL_APPROVAL_REQUIRED: explicit operator approval missing for Tier 3")
            hints.append("Obtain explicit Human-in-the-Loop confirmation before live spend mutation.")

        if last_mutation_epoch is not None:
            current_ts = now_epoch if now_epoch is not None else int(time.time())
            elapsed_sec = current_ts - last_mutation_epoch
            if elapsed_sec < self._t.min_cooldown_seconds:
                remaining_h = (
                    Decimal(self._t.min_cooldown_seconds - elapsed_sec) / Decimal("3600")
                ).quantize(Decimal("0.01"))
                failed.append(
                    f"GATE_5_COOLDOWN_ACTIVE: elapsed={elapsed_sec}s < {self._t.min_cooldown_seconds}s "
                    f"({remaining_h}h remaining)"
                )
                hints.append("Respect the 24-hour bid/budget cooldown lock to avoid resetting learning phase.")

        for blocker in audit.extra_blockers:
            failed.append(f"GATE_5_CHAPTER_BLOCKER: {blocker}")
            hints.append(f"Resolve chapter blocker '{blocker}' before Tier 3 live scaling.")

        return self._build_verdict(audit.tier, failed, bypassed, hints)

    def enforce_or_raise(
        self,
        audit: FiveGateAuditInputDTO,
        *,
        target_status: str = "PAUSED",
        advantage_state: AdvantageState = AdvantageState.ADVANTAGE_PLUS_SALES,
        require_advantage_plus_sales: bool = False,
        cm2_per_order: Optional[Decimal] = None,
        hitl_approved: bool = False,
        last_mutation_epoch: Optional[int] = None,
        now_epoch: Optional[int] = None,
    ) -> FiveGateVerdictDTO:
        """Evaluate gates and raise FailClosedGateError immediately on abort."""
        result = self.evaluate(
            audit,
            target_status=target_status,
            advantage_state=advantage_state,
            require_advantage_plus_sales=require_advantage_plus_sales,
            cm2_per_order=cm2_per_order,
            hitl_approved=hitl_approved,
            last_mutation_epoch=last_mutation_epoch,
            now_epoch=now_epoch,
        )
        if result.verdict == GateVerdict.FAIL_CLOSED_ABORT:
            raise FailClosedGateError(result)
        return result

    @staticmethod
    def _build_verdict(
        tier: TreatmentTier,
        failed: List[str],
        bypassed: List[str],
        hints: List[str],
    ) -> FiveGateVerdictDTO:
        verdict = GateVerdict.FAIL_CLOSED_ABORT if failed else GateVerdict.ALLOW_MUTATION
        return FiveGateVerdictDTO(
            verdict=verdict,
            tier=tier,
            failed_gates=tuple(failed),
            bypassed_gates=tuple(bypassed),
            remediation_hints=tuple(hints),
        )
