# File: e:\Automata\src\cortexa\brain\executive_report.py
"""L1 30-Minute Executive Diagnosis & HITL Approval Markdown Report Formatter.

Strict engineering invariants (arch_gate.py compliant):
- Python stdlib + Decimal + cortexa.contracts ONLY (zero external drivers).
- Pure Decimal formatting for ROAS, MER, CM2, POAS, EMQ, Dedup%, CFS, BUC%, and budget deltas.
- Redacts any accidental credentials/tokens via SanitizedLogFormatter before output.
- Zero unittest.mock, zero time.sleep, zero silent except: pass, zero stub placeholders.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

from cortexa.contracts.meta_ads_models import (
    FiveGateVerdictDTO,
    GateVerdict,
    HospitalDiagnosisDTO,
    TreatmentActionDTO,
    TreatmentTier,
    _SerializableDTO,
)
from cortexa.contracts.sanitized_logger import SanitizedLogFormatter


# Ergonomic aliases matching executive reporting terminology
MetaHospitalDiagnosis = HospitalDiagnosisDTO
MetaHospitalTreatmentPlan = Sequence[TreatmentActionDTO]

_SANITIZER = SanitizedLogFormatter(tag_mode=True)
_Q2 = Decimal("0.01")
_Q4 = Decimal("0.0001")
_ZERO = Decimal("0")
_TARGET_EMQ = Decimal("8.50")
_TARGET_DEDUP = Decimal("95.00")
_FLOOR_CFS = Decimal("2.00")
_CAP_BUC = Decimal("75.00")


def _fmt_dec(value: Optional[Decimal], places: int = 2) -> str:
    if value is None:
        return "N/A"
    q = _Q4 if places == 4 else _Q2
    return str(value.quantize(q, rounding=ROUND_HALF_UP))


def _fmt_signed_delta(value: Decimal, *, suffix: str = "", places: int = 2) -> str:
    q = _Q4 if places == 4 else _Q2
    quant = value.quantize(q, rounding=ROUND_HALF_UP)
    sign = "+" if quant > _ZERO else ""
    return f"{sign}{quant}{suffix}"


def _format_epoch_utc(epoch: int) -> str:
    return datetime.fromtimestamp(epoch, tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


@dataclass(frozen=True)
class BudgetDeltaProposal(_SerializableDTO):
    """Decimal-safe proposed daily budget delta for a Phase 2 Treatment action."""

    action_id: str
    current_daily_budget: Decimal
    proposed_daily_budget: Decimal

    @property
    def delta_amount(self) -> Decimal:
        return (self.proposed_daily_budget - self.current_daily_budget).quantize(_Q2, rounding=ROUND_HALF_UP)

    @property
    def delta_pct(self) -> Decimal:
        if self.current_daily_budget <= _ZERO:
            return _ZERO.quantize(_Q2)
        return (
            ((self.proposed_daily_budget - self.current_daily_budget) / self.current_daily_budget)
            * Decimal("100")
        ).quantize(_Q2, rounding=ROUND_HALF_UP)


class ExecutiveReportFormatter:
    """Renders a decision-ready Markdown Executive Health Report for a non-coding Meta Ads Expert."""

    @staticmethod
    def _compute_overall_status(diagnosis: HospitalDiagnosisDTO) -> str:
        ue = diagnosis.unit_economics
        critical = (
            diagnosis.cfs_score < _FLOOR_CFS
            or diagnosis.max_buc_pct >= _CAP_BUC
            or ue.cm2_per_order <= _ZERO
            or diagnosis.emq_score < Decimal("6.00")
        )
        if critical:
            return "RED (CRITICAL - REPAIRS REQUIRED BEFORE SCALING)"
        warning = (
            ue.mer < ue.break_even_roas
            or diagnosis.emq_score < _TARGET_EMQ
            or diagnosis.dedup_rate_pct < _TARGET_DEDUP
            or (
                diagnosis.five_gate_preview is not None
                and diagnosis.five_gate_preview.verdict == GateVerdict.FAIL_CLOSED_ABORT
            )
        )
        if warning:
            return "YELLOW (ACTION NEEDED - TIER 1/2 ONLY)"
        return "GREEN (HEALTHY - READY FOR HITL SCALING)"

    def format_diagnosis_report(
        self,
        diagnosis: HospitalDiagnosisDTO,
        *,
        treatment_plan: Optional[MetaHospitalTreatmentPlan] = None,
        budget_deltas: Optional[Mapping[str, BudgetDeltaProposal]] = None,
        five_gate_verdict: Optional[FiveGateVerdictDTO] = None,
        currency_symbol: str = "$",
    ) -> str:
        """Build a concise, Decimal-safe Markdown report for 30-min executive review & HITL sign-off."""
        ue = diagnosis.unit_economics
        treatments = tuple(treatment_plan) if treatment_plan is not None else diagnosis.queued_treatments
        gate = five_gate_verdict or diagnosis.five_gate_preview
        deltas = budget_deltas or {}

        status_banner = self._compute_overall_status(diagnosis)
        mer_delta = ue.mer - ue.break_even_roas
        emq_delta = diagnosis.emq_score - _TARGET_EMQ
        dedup_delta = diagnosis.dedup_rate_pct - _TARGET_DEDUP
        cfs_delta = diagnosis.cfs_score - _FLOOR_CFS
        buc_headroom = _CAP_BUC - diagnosis.max_buc_pct

        lines: List[str] = [
            f"# Meta Hospital Executive Diagnosis — `{diagnosis.ad_account_id}`",
            f"**Generated:** {_format_epoch_utc(diagnosis.generated_at_epoch)} | **Health Status:** {status_banner}",
            "",
            "## 1. Executive Scorecard (Decimal-Exact)",
            "| Metric | Current | Benchmark / Floor | Delta | Status |",
            "| :--- | :---: | :---: | :---: | :---: |",
            f"| **Spend / Revenue** | {currency_symbol}{_fmt_dec(ue.spend)} / {currency_symbol}{_fmt_dec(ue.revenue)} | {ue.orders} orders (AOV {currency_symbol}{_fmt_dec(ue.aov)}) | — | INFO |",
            f"| **MER vs Break-Even ROAS** | {_fmt_dec(ue.mer, 4)}x | >= {_fmt_dec(ue.break_even_roas, 4)}x | {_fmt_signed_delta(mer_delta, suffix='x', places=4)} | {'PASS' if mer_delta >= _ZERO else 'FAIL'} |",
            f"| **CM2 / Order & POAS** | {currency_symbol}{_fmt_dec(ue.cm2_per_order)} ({_fmt_dec(ue.poas, 4)}x) | > {currency_symbol}0.00 / >= 1.00x | — | {'PASS' if ue.cm2_per_order > _ZERO else 'FAIL'} |",
            f"| **CAPI EMQ Score** | {_fmt_dec(diagnosis.emq_score)} / 10 | >= {_fmt_dec(_TARGET_EMQ)} | {_fmt_signed_delta(emq_delta)} | {'PASS' if emq_delta >= _ZERO else 'FAIL'} |",
            f"| **Pixel/CAPI Dedup** | {_fmt_dec(diagnosis.dedup_rate_pct)}% | >= {_fmt_dec(_TARGET_DEDUP)}% | {_fmt_signed_delta(dedup_delta, suffix='%')} | {'PASS' if dedup_delta >= _ZERO else 'FAIL'} |",
            f"| **Customer Feedback (CFS)** | {_fmt_dec(diagnosis.cfs_score)} / 5 | >= {_fmt_dec(_FLOOR_CFS)} | {_fmt_signed_delta(cfs_delta)} | {'PASS' if cfs_delta >= _ZERO else 'CRITICAL'} |",
            f"| **API BUC Utilization** | {_fmt_dec(diagnosis.max_buc_pct)}% | < {_fmt_dec(_CAP_BUC)}% | {_fmt_signed_delta(buc_headroom, suffix='%')} headroom | {'PASS' if buc_headroom > _ZERO else 'ABORT'} |",
            "",
        ]

        # Section 2: 5-Gate Fail-Closed Integrity Verifier
        lines.append("## 2. 5-Gate Fail-Closed Integrity Verifier")
        if gate is None:
            lines.append("- **Verdict:** Not evaluated yet.")
        else:
            lines.append(f"- **Tier Evaluated:** `{gate.tier.value}` → **Verdict:** `{gate.verdict.value}`")
            if gate.failed_gates:
                lines.append("- **Failed Gates:**")
                for fg in gate.failed_gates:
                    lines.append(f"  - {fg}")
            if gate.bypassed_gates:
                lines.append("- **Bypassed Gates (Tier Policy):**")
                for bg in gate.bypassed_gates:
                    lines.append(f"  - {bg}")
            if gate.remediation_hints:
                lines.append("- **Remediation Path:**")
                for hint in gate.remediation_hints:
                    lines.append(f"  - {hint}")
        lines.append("")

        # Section 3: Phase 1 Forensic Findings
        lines.append("## 3. Phase 1 Forensic Findings")

        if diagnosis.creative_audits:
            lines.extend(
                [
                    "### Creative Health (Thumbstop / Hold / CTR / Fatigue)",
                    "| Ad | Spend | Freq 7d | Thumbstop | Hold | CTR | Verdict |",
                    "| :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
                ]
            )
            for cr in diagnosis.creative_audits:
                lines.append(
                    f"| `{cr.ad_id}` ({cr.ad_name}) | {currency_symbol}{_fmt_dec(cr.spend)} | "
                    f"{_fmt_dec(cr.frequency_7d)} | {_fmt_dec(cr.thumbstop_rate_pct)}% | "
                    f"{_fmt_dec(cr.hold_rate_pct)}% | {_fmt_dec(cr.ctr_pct)}% | `{cr.verdict.value}` |"
                )
            lines.append("")

        if diagnosis.ncac_audits:
            lines.extend(
                [
                    "### NCAC New-vs-Returning & Statistical Significance",
                    "| Campaign | NCAC | N-ROAS | Returning % | Z-Score / p-Value | Verdict |",
                    "| :--- | :---: | :---: | :---: | :---: | :---: |",
                ]
            )
            for nc in diagnosis.ncac_audits:
                ncac_str = f"{currency_symbol}{_fmt_dec(nc.ncac)}" if nc.ncac is not None else "N/A"
                lines.append(
                    f"| `{nc.campaign_id}` | {ncac_str} | {_fmt_dec(nc.n_roas, 4)}x | "
                    f"{_fmt_dec(nc.returning_cannibalization_pct)}% | "
                    f"{_fmt_dec(nc.z_score, 4)} / {_fmt_dec(nc.p_value, 4)} | `{nc.verdict.value}` |"
                )
            lines.append("")

        if diagnosis.catalog_audits:
            lines.extend(
                [
                    "### DPA Catalog BCG 2x2 Margin Audit",
                    "| Catalog | Match % | Hero / Cow / Gem / Zombie | OOS Waste |",
                    "| :--- | :---: | :---: | :---: |",
                ]
            )
            for cat in diagnosis.catalog_audits:
                lines.append(
                    f"| `{cat.catalog_id}` (`{cat.label_slot}`) | {_fmt_dec(cat.catalog_match_rate_pct)}% | "
                    f"{cat.hero_skus} / {cat.cash_cow_skus} / {cat.hidden_gem_skus} / {cat.zombie_skus} | "
                    f"{currency_symbol}{_fmt_dec(cat.out_of_stock_waste_spend)} |"
                )
            lines.append("")

        if diagnosis.overlap_audits:
            lines.extend(
                [
                    "### Auction Overlap & Account HHI",
                    "| Ad Set Pair | Overlap % | Account HHI | Recommendation |",
                    "| :--- | :---: | :---: | :---: |",
                ]
            )
            for ov in diagnosis.overlap_audits:
                lines.append(
                    f"| `{ov.adset_a_id}` vs `{ov.adset_b_id}` | {_fmt_dec(ov.overlap_rate_pct)}% | "
                    f"{_fmt_dec(ov.account_hhi, 4)} | `{ov.recommended_action}` |"
                )
            lines.append("")

        # Section 4: Phase 2 HITL Treatment Queue
        lines.append("## 4. Phase 2 Queued Treatments (HITL Approval Required — Default `PAUSED`)")
        if not treatments:
            lines.append("- No automated treatments queued; account requires no immediate mutations.")
        else:
            lines.extend(
                [
                    "| Approve | Action ID | Tier | Action Type | Budget Delta | Summary |",
                    "| :---: | :--- | :---: | :--- | :---: | :--- |",
                ]
            )
            tier_order: Dict[TreatmentTier, int] = {
                TreatmentTier.TIER_1_REPAIR: 1,
                TreatmentTier.TIER_2_STAGED_PAUSED: 2,
                TreatmentTier.TIER_3_LIVE_SCALE: 3,
            }
            ordered = sorted(treatments, key=lambda t: (tier_order.get(t.tier, 9), t.action_id))
            for act in ordered:
                delta_obj = deltas.get(act.action_id)
                if delta_obj is not None:
                    delta_str = (
                        f"{_fmt_signed_delta(delta_obj.delta_amount, suffix='')}"
                        f" ({_fmt_signed_delta(delta_obj.delta_pct, suffix='%')})"
                    )
                else:
                    delta_str = f"0.00 (`{act.default_status}`)"
                lines.append(
                    f"| [ ] | `{act.action_id}` | `{act.tier.value}` | `{act.action_type.value}` | "
                    f"{delta_str} | {act.summary} |"
                )
            lines.append("")
            lines.append(
                "**Next Step:** Reply with the Action IDs you approve (e.g., `Approve T01, T02; skip T03`). "
                "All new objects default strictly to `status=PAUSED`."
            )

        raw_md = "\n".join(lines).strip() + "\n"
        return _SANITIZER.sanitize_message(raw_md)
