"""Chapter 6: Creative Fatigue, Sandbox Testing, Diversity, Graduation & Performance Auditor.

Implements Master Meta Ads Engineering Handbook Chapter 6 (Sections 6.1 - 6.5)
with Meta Marketing API v27.0 (2025/2026) mechanics:
- 6.1 Creative Fatigue & FTIR early-warning detection (before native 2x CPA label)
- 6.2 Dynamic Creative Testing (DCT) / Flexible Ad Format & Creative Sandbox (ABO)
- 6.3 Creative Diversity & Andromeda AI Similarity (>60% retrieval suppression guard)
- 6.4 Winning Creative Scaling & Post ID Graduation Protocol (effective_object_story_id)
- 6.5 4-Metric Creative Performance Diagnostic Matrix (Hook, Hold, Outbound CTR, CVR)

Strict engineering invariants:
- Pure Decimal arithmetic (allow_inf_nan=False, ROUND_HALF_UP), zero binary float.
- Pydantic v2 DTOs with ConfigDict(extra="ignore", frozen=True).
- Zero silent exception masking; structured warnings trail.
"""
from __future__ import annotations

import re
from decimal import Decimal, ROUND_HALF_UP
from typing import Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


_ZERO = Decimal("0")
_HUNDRED = Decimal("100")
_Q2 = Decimal("0.01")

_ACTIVE_STATUSES = frozenset({"ACTIVE", "LEARNING", "LEARNING_LIMITED", "UNKNOWN"})
_INACTIVE_STATUSES = frozenset(
    {
        "PAUSED",
        "CAMPAIGN_PAUSED",
        "ADSET_PAUSED",
        "ARCHIVED",
        "DELETED",
        "DRAFT",
        "IN_PROCESS",
        "PENDING_REVIEW",
        "PREAPPROVED",
        "DISAPPROVED",
    }
)


def _q2(value: Decimal) -> Decimal:
    return value.quantize(_Q2, rounding=ROUND_HALF_UP)


def _pct(num: Decimal, den: Decimal) -> Decimal:
    if den <= _ZERO:
        return _q2(_ZERO)
    return _q2((num / den) * _HUNDRED)


def _norm_upper(raw: Optional[str], default: str = "") -> str:
    if raw is None:
        return default
    return raw.strip().upper()


# ---------------------------------------------------------------------------
# 6.1 Creative Fatigue & FTIR
# ---------------------------------------------------------------------------


class FatigueAdInput(BaseModel):
    """Per-ad telemetry for 6.1 Creative Fatigue & Audience Saturation audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_id: str
    ad_name: str = ""
    effective_status: str = "ACTIVE"
    delivery_status: str = "NONE"  # NONE | CREATIVE_LIMITED | CREATIVE_FATIGUE
    fatigue_webhook_severity: str = "NONE"  # NONE | LOW | MEDIUM | HIGH
    is_single_creative_adset: bool = True
    is_retargeting: bool = False
    frequency_7d: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    cpa_7d: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    cpa_30d_avg: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    outbound_ctr_7d_pct: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    outbound_ctr_prev_7d_pct: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    cpm_7d: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    cpm_prev_7d: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    ftir_pct: Optional[Decimal] = Field(default=None, ge=_ZERO, le=_HUNDRED, allow_inf_nan=False)
    is_hook_swap_retest: bool = False
    retest_hours_elapsed: int = Field(default=0, ge=0)


class FatigueAuditInput(BaseModel):
    """Input payload for 6.1 Creative Fatigue audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    ads: list[FatigueAdInput] = Field(default_factory=list)


class FatigueAdFinding(BaseModel):
    """Per-ad fatigue diagnosis."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_id: str
    ad_name: str
    effective_status: str
    severity: Literal["HEALTHY", "WARNING", "CRITICAL", "EXCLUDED_INACTIVE"]
    cpa_surge_pct: Decimal
    ctr_drop_pct: Decimal
    cpm_change_pct: Decimal
    triggers: list[str] = Field(default_factory=list)
    recommendation: str


class FatigueAuditReport(BaseModel):
    """6.1 Creative Fatigue audit output."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    active_ads_checked: int
    fatigued_ad_ids: list[str] = Field(default_factory=list)
    warning_ad_ids: list[str] = Field(default_factory=list)
    findings: list[FatigueAdFinding] = Field(default_factory=list)
    passed: bool
    warnings: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# 6.2 Dynamic Creative Testing (DCT) & Creative Sandbox
# ---------------------------------------------------------------------------


class SandboxConceptInput(BaseModel):
    """Single concept/adset inside the [TEST] Creative Sandbox campaign."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    concept_id: str
    concept_name: str = ""
    format_mode: str = "FLEXIBLE_3_2_2"  # FLEXIBLE_3_2_2 | DCT | ISOLATED_ADS
    is_dynamic_creative_on_adset: bool = False
    daily_budget: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    runtime_days: int = Field(default=0, ge=0)
    spend: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    conversions: int = Field(default=0, ge=0)
    cpa: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    hook_rate_pct: Decimal = Field(default=_ZERO, ge=_ZERO, le=_HUNDRED, allow_inf_nan=False)
    outbound_ctr_pct: Decimal = Field(default=_ZERO, ge=_ZERO, le=_HUNDRED, allow_inf_nan=False)
    has_dynamic_element_breakdown: bool = True
    is_ai_generated: Optional[bool] = None


class SandboxAuditInput(BaseModel):
    """Input payload for 6.2 Creative Sandbox & DCT audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    campaign_name: str = "[TEST] Creative Sandbox"
    budget_type: str = "ABO"  # ABO | CBO
    total_account_daily_budget: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    sandbox_daily_budget: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    target_cpa: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    uses_true_broad: bool = True
    uses_advantage_placements: bool = True
    concepts: list[SandboxConceptInput] = Field(default_factory=list)


class SandboxConceptFinding(BaseModel):
    """Per-concept evaluation inside the Sandbox."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    concept_id: str
    status: Literal["WINNER_READY", "TESTING", "UNDERFUNDED", "OVERFUNDED", "FAILED_GATE"]
    issues: list[str] = Field(default_factory=list)


class SandboxAuditReport(BaseModel):
    """6.2 Creative Sandbox audit output."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    sandbox_budget_share_pct: Decimal
    winner_concept_ids: list[str] = Field(default_factory=list)
    concept_findings: list[SandboxConceptFinding] = Field(default_factory=list)
    passed: bool
    warnings: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# 6.3 Creative Diversity (Andromeda AI)
# ---------------------------------------------------------------------------


class CreativeDiversityAdInput(BaseModel):
    """Single active ad metadata for 6.3 Creative Diversity & Andromeda check."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_id: str
    creative_format: str  # STATIC | REELS_9_16 | CAROUSEL | PARTNERSHIP | VIDEO_FEED
    angle: str  # PROBLEM_SOLUTION | SOCIAL_PROOF | US_VS_THEM | OFFER | OTHER
    persona: str = "GENERAL"
    visual_style: str = "LOFI_UGC"  # STUDIO | LOFI_UGC | FOUNDER | GRAPHICS


class DiversityAuditInput(BaseModel):
    """Input payload for 6.3 Creative Diversity audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    monthly_spend: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    similarity_score_pct: Optional[Decimal] = Field(default=None, ge=_ZERO, le=_HUNDRED, allow_inf_nan=False)
    reels_stories_cpa: Optional[Decimal] = Field(default=None, ge=_ZERO, allow_inf_nan=False)
    feed_cpa: Optional[Decimal] = Field(default=None, ge=_ZERO, allow_inf_nan=False)
    ads: list[CreativeDiversityAdInput] = Field(default_factory=list)


class DiversityAuditReport(BaseModel):
    """6.3 Creative Diversity audit output."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    total_ads: int
    distinct_formats: int
    distinct_angles: int
    distinct_personas: int
    distinct_visual_styles: int
    distinct_format_angle_pairs: int
    redundant_cluster_count: int
    passed: bool
    warnings: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# 6.4 Winning Creative Scaling & Graduation Protocol
# ---------------------------------------------------------------------------


class GraduationCandidateInput(BaseModel):
    """Single ad graduation tracking record for 6.4 Post ID Preservation."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_id: str
    sandbox_adset_id: str = ""
    sandbox_days_running: int = Field(default=0, ge=0)
    sandbox_conversions: int = Field(default=0, ge=0)
    sandbox_cpa: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    target_cpa: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    graduation_method: Literal["USE_EXISTING_POST", "FRESH_UPLOAD", "NOT_GRADUATED"] = "USE_EXISTING_POST"
    sandbox_object_story_id: str = ""
    sandbox_effective_object_story_id: str = ""
    main_effective_object_story_id: str = ""
    is_instagram_only_placement: bool = False
    main_days_running: int = Field(default=0, ge=0)
    main_conversions: int = Field(default=0, ge=0)
    sandbox_adset_paused: bool = False


class GraduationAuditInput(BaseModel):
    """Input payload for 6.4 Creative Graduation audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    candidates: list[GraduationCandidateInput] = Field(default_factory=list)


class GraduationCandidateFinding(BaseModel):
    """Per-candidate graduation verdict."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_id: str
    qualified_for_graduation: bool
    post_id_preserved: bool
    safe_pause_ok: bool
    issues: list[str] = Field(default_factory=list)


class GraduationAuditReport(BaseModel):
    """6.4 Creative Graduation audit output."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    findings: list[GraduationCandidateFinding] = Field(default_factory=list)
    passed: bool
    warnings: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# 6.5 Creative Performance Audit Checklist (4-Metric Matrix)
# ---------------------------------------------------------------------------


class CreativePerformanceInput(BaseModel):
    """Per-ad funnel video & click metrics for 6.5 Creative Performance Checklist."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_id: str
    ad_name: str = ""
    is_video: bool = True
    impressions: int = Field(default=0, ge=0)
    video_3s_plays: int = Field(default=0, ge=0)  # action_type == "video_view"
    thruplays: int = Field(default=0, ge=0)  # video_thruplay_watched_actions
    outbound_clicks: int = Field(default=0, ge=0)  # outbound_clicks
    landing_page_views: int = Field(default=0, ge=0)
    purchases: int = Field(default=0, ge=0)  # omni_purchase / purchase


class PerformanceChecklistInput(BaseModel):
    """Input payload for 6.5 Creative Performance Checklist."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    ads: list[CreativePerformanceInput] = Field(default_factory=list)


class CreativePerformanceFinding(BaseModel):
    """Per-ad 4-metric diagnostic breakdown."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_id: str
    ad_name: str
    hook_rate_pct: Optional[Decimal] = None
    hook_grade: Optional[Literal["GOOD", "AVERAGE", "WEAK"]] = None
    hold_rate_pct: Optional[Decimal] = None
    hold_grade: Optional[Literal["GOOD", "AVERAGE", "WEAK"]] = None
    outbound_ctr_pct: Decimal
    outbound_ctr_grade: Optional[Literal["GOOD", "AVERAGE", "WEAK"]] = None
    cvr_pct: Decimal
    cvr_grade: Optional[Literal["GOOD", "AVERAGE", "WEAK"]] = None
    primary_bottleneck: Literal["NONE", "HOOK", "HOLD", "OUTBOUND_CTR", "LANDING_PAGE_OFFER"]
    editor_or_cro_directive: str


class PerformanceChecklistReport(BaseModel):
    """6.5 Creative Performance Checklist output."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    findings: list[CreativePerformanceFinding] = Field(default_factory=list)
    passed: bool
    warnings: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Unified Chapter 6 Input & Report
# ---------------------------------------------------------------------------


class Chapter6CreativeInput(BaseModel):
    """Unified Chapter 6 telemetry payload."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_account_id: str = ""
    fatigue: Optional[FatigueAuditInput] = None
    sandbox: Optional[SandboxAuditInput] = None
    diversity: Optional[DiversityAuditInput] = None
    graduation: Optional[GraduationAuditInput] = None
    performance: Optional[PerformanceChecklistInput] = None


class Chapter6CreativeReport(BaseModel):
    """Unified Chapter 6 audit report (parity with Ch 1-5)."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_account_id: str
    fatigue_report: Optional[FatigueAuditReport] = None
    sandbox_report: Optional[SandboxAuditReport] = None
    diversity_report: Optional[DiversityAuditReport] = None
    graduation_report: Optional[GraduationAuditReport] = None
    performance_report: Optional[PerformanceChecklistReport] = None
    priority_fix_plan: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    passed: bool
    overall_passed: bool
    summary: str


# ---------------------------------------------------------------------------
# Auditor Implementation
# ---------------------------------------------------------------------------


class Chapter6CreativeAuditor:
    """Auditor for Chapter 6: Creative Fatigue, Sandbox, Diversity, Graduation & Performance."""

    def audit_fatigue(self, inp: FatigueAuditInput) -> FatigueAuditReport:
        findings: list[FatigueAdFinding] = []
        fatigued_ids: list[str] = []
        warning_ids: list[str] = []
        warnings: list[str] = []
        issues: list[str] = []
        active_count = 0

        for ad in inp.ads:
            status = _norm_upper(ad.effective_status, "ACTIVE")
            if status in _INACTIVE_STATUSES:
                findings.append(
                    FatigueAdFinding(
                        ad_id=ad.ad_id,
                        ad_name=ad.ad_name,
                        effective_status=status,
                        severity="EXCLUDED_INACTIVE",
                        cpa_surge_pct=_q2(_ZERO),
                        ctr_drop_pct=_q2(_ZERO),
                        cpm_change_pct=_q2(_ZERO),
                        triggers=[],
                        recommendation=f"Excluded {ad.ad_id} ({status}): inactive ad does not trigger live fatigue.",
                    )
                )
                continue

            if status not in _ACTIVE_STATUSES:
                warnings.append(f"Ad {ad.ad_id} has unrecognized status '{ad.effective_status}'; auditing as active.")

            active_count += 1
            triggers: list[str] = []
            is_critical = False
            is_warning = False

            if not ad.is_single_creative_adset:
                warnings.append(
                    f"Ad {ad.ad_id} is not in a single-creative ad set: Meta native CREATIVE_FATIGUE labels "
                    "do not appear on ASC/DCT/Catalog ad sets and trigger late (~2x past CPA); rely on WoW CTR & FTIR."
                )

            delivery = _norm_upper(ad.delivery_status, "NONE")
            webhook = _norm_upper(ad.fatigue_webhook_severity, "NONE")
            if delivery in {"CREATIVE_FATIGUE", "CREATIVE_LIMITED"}:
                triggers.append(f"Meta Delivery Status: {delivery}")
                is_critical = True
            if webhook in {"MEDIUM", "HIGH"}:
                triggers.append(f"Creative Fatigue Webhook: {webhook}")
                is_critical = True
            elif webhook == "LOW":
                triggers.append("Creative Fatigue Webhook: LOW")
                is_warning = True

            if ad.cpa_7d == _ZERO and ad.cpa_30d_avg > _ZERO:
                cpa_surge_pct = _q2(_ZERO)
                triggers.append(
                    f"7d conversions dropped to 0 (cpa_7d=0.00 vs 30d avg {ad.cpa_30d_avg})"
                )
                is_warning = True
                if ad.frequency_7d >= Decimal("2.50") or (
                    ad.ftir_pct is not None and ad.ftir_pct < Decimal("50.00")
                ):
                    is_critical = True
                warnings.append(
                    f"[6.1] Ad {ad.ad_id} ({ad.ad_name}): cpa_7d is 0 while cpa_30d_avg={ad.cpa_30d_avg} (0 conversions in 7d)."
                )
            elif ad.cpa_7d > _ZERO and ad.cpa_30d_avg > _ZERO:
                cpa_surge_pct = _pct(ad.cpa_7d - ad.cpa_30d_avg, ad.cpa_30d_avg)
            else:
                cpa_surge_pct = _q2(_ZERO)

            if cpa_surge_pct >= Decimal("20.00"):
                triggers.append(f"7d CPA surged +{cpa_surge_pct}% vs 30d avg (threshold >= 20%)")
                is_critical = True

            ctr_drop_pct = (
                _pct(ad.outbound_ctr_prev_7d_pct - ad.outbound_ctr_7d_pct, ad.outbound_ctr_prev_7d_pct)
                if ad.outbound_ctr_prev_7d_pct > _ZERO
                else _q2(_ZERO)
            )
            if ctr_drop_pct >= Decimal("20.00"):
                triggers.append(f"Outbound CTR dropped -{ctr_drop_pct}% WoW (threshold >= 20%)")
                is_critical = True

            cpm_change_pct = (
                _pct(ad.cpm_7d - ad.cpm_prev_7d, ad.cpm_prev_7d)
                if ad.cpm_prev_7d > _ZERO
                else _q2(_ZERO)
            )
            if cpm_change_pct > _ZERO and cpa_surge_pct > _ZERO:
                triggers.append(f"CPM (+{cpm_change_pct}%) and CPA (+{cpa_surge_pct}%) rising together")
                if cpm_change_pct >= Decimal("10.00") and cpa_surge_pct >= Decimal("10.00"):
                    is_warning = True

            if ad.is_retargeting:
                if ad.frequency_7d >= Decimal("6.00"):
                    triggers.append(f"Retargeting 7d Frequency {ad.frequency_7d} >= 6.00")
                    is_critical = True
                elif ad.frequency_7d >= Decimal("5.00"):
                    triggers.append(f"Retargeting 7d Frequency {ad.frequency_7d} >= 5.00 (early watch)")
                    is_warning = True
            else:
                if ad.frequency_7d >= Decimal("3.50"):
                    triggers.append(f"Cold 7d Frequency {ad.frequency_7d} >= 3.50")
                    is_critical = True
                elif ad.frequency_7d >= Decimal("2.50"):
                    triggers.append(f"Cold 7d Frequency {ad.frequency_7d} >= 2.50 (early watch)")
                    is_warning = True

            if ad.ftir_pct is not None and ad.ftir_pct < Decimal("50.00"):
                triggers.append(f"Audience Saturation: FTIR {ad.ftir_pct}% < 50.00%")
                is_critical = True

            if ad.is_hook_swap_retest and ad.retest_hours_elapsed >= 72:
                retest_ok = ad.frequency_7d <= Decimal("1.50") and (
                    ad.ftir_pct is None or ad.ftir_pct >= Decimal("70.00")
                )
                if not retest_ok:
                    triggers.append(
                        f"72h Hook-Swap retest missed healthy launch targets (Freq={ad.frequency_7d} vs <=1.50, FTIR={ad.ftir_pct}% vs >=70%)"
                    )
                    is_warning = True

            if is_critical:
                severity: Literal["HEALTHY", "WARNING", "CRITICAL", "EXCLUDED_INACTIVE"] = "CRITICAL"
                fatigued_ids.append(ad.ad_id)
                issues.append(f"[6.1] Ad {ad.ad_id} ({ad.ad_name}) fatigued: {'; '.join(triggers)}")
                rec = "Swap first 3s visual hook (create 2-3 variations) keeping winning body, or rotate fresh concept from Sandbox."
            elif is_warning:
                severity = "WARNING"
                warning_ids.append(ad.ad_id)
                warnings.append(f"[6.1] Ad {ad.ad_id} ({ad.ad_name}) early fatigue watch: {'; '.join(triggers)}")
                rec = "Monitor 48h; prepare 3s hook variations in Creative Sandbox before CPA spikes."
            else:
                severity = "HEALTHY"
                rec = "Creative delivery healthy; keep scaling."

            findings.append(
                FatigueAdFinding(
                    ad_id=ad.ad_id,
                    ad_name=ad.ad_name,
                    effective_status=status,
                    severity=severity,
                    cpa_surge_pct=cpa_surge_pct,
                    ctr_drop_pct=ctr_drop_pct,
                    cpm_change_pct=cpm_change_pct,
                    triggers=triggers,
                    recommendation=rec,
                )
            )

        return FatigueAuditReport(
            active_ads_checked=active_count,
            fatigued_ad_ids=fatigued_ids,
            warning_ad_ids=warning_ids,
            findings=findings,
            passed=len(fatigued_ids) == 0,
            warnings=warnings,
            issues=issues,
        )

    def audit_sandbox(self, inp: SandboxAuditInput) -> SandboxAuditReport:
        warnings: list[str] = []
        issues: list[str] = []
        winner_ids: list[str] = []
        concept_findings: list[SandboxConceptFinding] = []

        budget_type = _norm_upper(inp.budget_type, "ABO")
        if budget_type != "ABO":
            issues.append(
                f"[6.2] Sandbox '{inp.campaign_name}' uses {budget_type} instead of ABO; CBO starves new concepts before statistical signal."
            )

        if not inp.uses_true_broad:
            issues.append(f"[6.2] Sandbox '{inp.campaign_name}' must use True Broad targeting.")
        if not inp.uses_advantage_placements:
            issues.append(f"[6.2] Sandbox '{inp.campaign_name}' must use Advantage+ Placements.")

        share_pct = _pct(inp.sandbox_daily_budget, inp.total_account_daily_budget)
        if inp.total_account_daily_budget > _ZERO:
            if share_pct < Decimal("15.00"):
                warnings.append(
                    f"[6.2] Sandbox budget share is {share_pct}% (< 15.00% target); increase weekly testing allocation to 15%-25%."
                )
            elif share_pct > Decimal("25.00"):
                warnings.append(
                    f"[6.2] Sandbox budget share is {share_pct}% (> 25.00% target); avoid starving main scaling campaigns."
                )

        if inp.target_cpa <= _ZERO:
            warnings.append(
                f"[6.2] Sandbox '{inp.campaign_name}' has target_cpa <= 0; no concept can pass WINNER_READY without a positive target_cpa."
            )

        for c in inp.concepts:
            c_issues: list[str] = []
            mode = _norm_upper(c.format_mode, "FLEXIBLE_3_2_2")

            if mode == "DCT" and not c.is_dynamic_creative_on_adset:
                c_issues.append(
                    "v27.0 DCT gate failed: parent ad set must set is_dynamic_creative=true (otherwise API fails with error_subcode 1885998)."
                )
            if mode in {"DCT", "FLEXIBLE_3_2_2"} and not c.has_dynamic_element_breakdown:
                warnings.append(
                    f"[6.2] Concept {c.concept_id}: ensure Dynamic Creative Element breakdown is reviewed (note: image_asset/video_asset breakdowns unavailable at ad-account level)."
                )
            if c.is_ai_generated is True:
                warnings.append(
                    f"[6.2] Concept {c.concept_id}: flagged is_ai_generated=true (v27.0 self-disclosure compliance tracked)."
                )

            status: Literal["WINNER_READY", "TESTING", "UNDERFUNDED", "OVERFUNDED", "FAILED_GATE"] = "TESTING"
            if inp.target_cpa > _ZERO:
                if c.spend >= inp.target_cpa * Decimal("2") and c.conversions == 0:
                    c_issues.append(
                        f"0-conversion sandbox loser: spent {c.spend} (>= 2x Target CPA {inp.target_cpa * Decimal('2')}) with 0 conversions."
                    )
                    status = "FAILED_GATE"
                elif c.daily_budget < inp.target_cpa:
                    c_issues.append(
                        f"Daily budget {c.daily_budget} < 1x Target CPA ({inp.target_cpa}); underfunded for 3-5 day signal."
                    )
                    status = "UNDERFUNDED"
                elif c.daily_budget > inp.target_cpa * Decimal("2"):
                    warnings.append(
                        f"[6.2] Concept {c.concept_id} daily budget {c.daily_budget} > 2x Target CPA ({inp.target_cpa * Decimal('2')})."
                    )
                    if status == "TESTING":
                        status = "OVERFUNDED"

            if c_issues and any("error_subcode 1885998" in msg for msg in c_issues):
                status = "FAILED_GATE"

            cpa_ok = inp.target_cpa > _ZERO and c.cpa > _ZERO and c.cpa <= inp.target_cpa
            if (
                not c_issues
                and c.runtime_days >= 3
                and c.conversions >= 3
                and cpa_ok
                and c.hook_rate_pct >= Decimal("25.00")
                and c.outbound_ctr_pct >= Decimal("0.80")
            ):
                status = "WINNER_READY"
                winner_ids.append(c.concept_id)

            issues.extend(f"[6.2] Concept {c.concept_id}: {msg}" for msg in c_issues)
            concept_findings.append(
                SandboxConceptFinding(
                    concept_id=c.concept_id,
                    status=status,
                    issues=c_issues,
                )
            )

        return SandboxAuditReport(
            sandbox_budget_share_pct=share_pct,
            winner_concept_ids=winner_ids,
            concept_findings=concept_findings,
            passed=len(issues) == 0,
            warnings=warnings,
            issues=issues,
        )

    def audit_diversity(self, inp: DiversityAuditInput) -> DiversityAuditReport:
        warnings: list[str] = []
        issues: list[str] = []

        formats: set[str] = set()
        angles: set[str] = set()
        personas: set[str] = set()
        styles: set[str] = set()
        format_angle_pairs: set[tuple[str, str]] = set()
        cluster_counts: dict[tuple[str, str, str, str], int] = {}

        for ad in inp.ads:
            fmt = _norm_upper(ad.creative_format, "STATIC")
            ang = _norm_upper(ad.angle, "OTHER")
            per = _norm_upper(ad.persona, "GENERAL")
            sty = _norm_upper(ad.visual_style, "LOFI_UGC")
            formats.add(fmt)
            angles.add(ang)
            personas.add(per)
            styles.add(sty)
            format_angle_pairs.add((fmt, ang))
            key = (fmt, ang, per, sty)
            cluster_counts[key] = cluster_counts.get(key, 0) + 1

        redundant_clusters = sum(1 for cnt in cluster_counts.values() if cnt > 1)

        if inp.similarity_score_pct is not None and inp.similarity_score_pct > Decimal("60.00"):
            issues.append(
                f"[6.3] Andromeda Retrieval Suppression risk: Creative Similarity Score {inp.similarity_score_pct}% > 60.00%."
            )

        if not inp.ads:
            if inp.monthly_spend > _ZERO:
                issues.append(
                    f"[6.3] No active ads supplied at ${inp.monthly_spend}/mo spend; cannot satisfy Andromeda creative diversity."
                )
            else:
                warnings.append("[6.3] No active ads supplied for diversity audit.")
        elif len(format_angle_pairs) < 4:
            issues.append(
                f"[6.3] Low Creative Diversity: only {len(format_angle_pairs)} distinct (format, angle) combinations (need >= 4-5 to unlock Andromeda audience pockets)."
            )
        if inp.ads and len(formats) < 2:
            warnings.append(
                "[6.3] Single-format homogeneity: only 1 creative format active; add 9:16 Reels/Video alongside Static/Carousel."
            )
        if inp.ads and len(styles) < 2:
            warnings.append(
                "[6.3] Visual style homogeneity: mix Studio and Lo-Fi iPhone UGC styles instead of a single visual style."
            )
        if redundant_clusters > 0:
            warnings.append(
                f"[6.3] Found {redundant_clusters} redundant creative cluster(s) sharing identical format+angle+persona+style; Andromeda may starve duplicate variants."
            )

        if inp.monthly_spend >= Decimal("20000") and len(inp.ads) < 20:
            warnings.append(
                f"[6.3] At ${inp.monthly_spend}/mo spend, target >= 20 diversified ads in scaling campaigns (currently {len(inp.ads)})."
            )

        if inp.reels_stories_cpa is not None and inp.feed_cpa is not None:
            if inp.reels_stories_cpa > _ZERO and inp.reels_stories_cpa < inp.feed_cpa:
                warnings.append(
                    f"[6.3] Placement insight: Reels/Stories CPA ({inp.reels_stories_cpa}) outperforms Feed CPA ({inp.feed_cpa}); prioritize 9:16 Reels concepts."
                )

        return DiversityAuditReport(
            total_ads=len(inp.ads),
            distinct_formats=len(formats),
            distinct_angles=len(angles),
            distinct_personas=len(personas),
            distinct_visual_styles=len(styles),
            distinct_format_angle_pairs=len(format_angle_pairs),
            redundant_cluster_count=redundant_clusters,
            passed=len(issues) == 0,
            warnings=warnings,
            issues=issues,
        )

    def audit_graduation(self, inp: GraduationAuditInput) -> GraduationAuditReport:
        warnings: list[str] = []
        issues: list[str] = []
        findings: list[GraduationCandidateFinding] = []

        for c in inp.candidates:
            c_issues: list[str] = []
            if c.target_cpa <= _ZERO:
                warnings.append(
                    f"[6.4] Ad {c.ad_id}: target_cpa <= 0; cannot mark qualified_for_graduation without a positive target_cpa."
                )
            cpa_ok = c.target_cpa > _ZERO and c.sandbox_cpa > _ZERO and c.sandbox_cpa <= c.target_cpa
            qualified = c.sandbox_days_running >= 3 and c.sandbox_conversions >= 3 and cpa_ok

            method = c.graduation_method
            post_id_preserved = method == "USE_EXISTING_POST"
            safe_pause_ok = True

            if method == "FRESH_UPLOAD":
                post_id_preserved = False
                c_issues.append(
                    "Graduated via FRESH_UPLOAD instead of Use Existing Post (effective_object_story_id); social proof (likes/comments) was lost."
                )
            elif method == "NOT_GRADUATED":
                post_id_preserved = False
                if qualified:
                    warnings.append(
                        f"[6.4] Ad {c.ad_id} met graduation criteria ({c.sandbox_days_running}d, {c.sandbox_conversions} conv) but is NOT_GRADUATED yet."
                    )
            elif method == "USE_EXISTING_POST":
                sb_eff = c.sandbox_effective_object_story_id.strip()
                main_eff = c.main_effective_object_story_id.strip()
                if not sb_eff or not main_eff:
                    post_id_preserved = False
                    c_issues.append(
                        "Missing effective_object_story_id for Use Existing Post verification; always graduate using effective_object_story_id."
                    )
                elif not c.is_instagram_only_placement and not re.fullmatch(r"\d+_\d+", sb_eff):
                    post_id_preserved = False
                    c_issues.append(
                        f"Invalid effective_object_story_id format '{sb_eff}'; expected '<pageId>_<postId>'."
                    )
                elif sb_eff != main_eff:
                    post_id_preserved = False
                    c_issues.append(
                        f"Post ID mismatch: sandbox effective_object_story_id ({sb_eff}) != main ({main_eff})."
                    )
                elif c.sandbox_object_story_id.strip() and c.sandbox_object_story_id.strip() != sb_eff:
                    warnings.append(
                        f"[6.4] Ad {c.ad_id}: object_story_id differs from effective_object_story_id ({sb_eff}); correctly using effective_object_story_id."
                    )

            if c.is_instagram_only_placement:
                warnings.append(
                    f"[6.4] Ad {c.ad_id}: Instagram-only placements use separate IG media ID namespace (cannot pass Facebook pageId_postId)."
                )

            if c.sandbox_adset_paused and (c.main_days_running < 2 or c.main_conversions == 0):
                safe_pause_ok = False
                c_issues.append(
                    f"Premature Sandbox pause: sandbox adset paused while main campaign only ran {c.main_days_running} day(s) with {c.main_conversions} conversions (wait 2-3 days + confirmed spend/sales)."
                )

            if not qualified and method != "NOT_GRADUATED":
                warnings.append(
                    f"[6.4] Ad {c.ad_id} graduated before meeting 3-7 days & 3-5+ conversions within Target CPA."
                )

            issues.extend(f"[6.4] Ad {c.ad_id}: {msg}" for msg in c_issues)
            findings.append(
                GraduationCandidateFinding(
                    ad_id=c.ad_id,
                    qualified_for_graduation=qualified,
                    post_id_preserved=post_id_preserved,
                    safe_pause_ok=safe_pause_ok,
                    issues=c_issues,
                )
            )

        return GraduationAuditReport(
            findings=findings,
            passed=len(issues) == 0,
            warnings=warnings,
            issues=issues,
        )

    def audit_performance(self, inp: PerformanceChecklistInput) -> PerformanceChecklistReport:
        warnings: list[str] = []
        issues: list[str] = []
        findings: list[CreativePerformanceFinding] = []

        for ad in inp.ads:
            imp = Decimal(ad.impressions)
            v3 = Decimal(ad.video_3s_plays)
            tp = Decimal(ad.thruplays)
            oc = Decimal(ad.outbound_clicks)
            purch = Decimal(ad.purchases)

            if ad.impressions < 500:
                warnings.append(
                    f"[6.5] Ad {ad.ad_id} ({ad.ad_name}) has {ad.impressions} impressions (< 500 insufficient data); skipped performance grading."
                )
                findings.append(
                    CreativePerformanceFinding(
                        ad_id=ad.ad_id,
                        ad_name=ad.ad_name,
                        hook_rate_pct=None,
                        hook_grade=None,
                        hold_rate_pct=None,
                        hold_grade=None,
                        outbound_ctr_pct=_q2(_ZERO),
                        outbound_ctr_grade=None,
                        cvr_pct=_q2(_ZERO),
                        cvr_grade=None,
                        primary_bottleneck="NONE",
                        editor_or_cro_directive="Insufficient data (0 impressions): wait for delivery before grading.",
                    )
                )
                continue

            if ad.landing_page_views == 0 and ad.outbound_clicks > 0:
                warnings.append(
                    f"[6.5] Ad {ad.ad_id} ({ad.ad_name}): landing_page_views=0 with {ad.outbound_clicks} outbound_clicks "
                    "(possible 0% Connect Rate or broken PageView Pixel); falling back to outbound_clicks for CVR."
                )
            lpv = Decimal(ad.landing_page_views) if ad.landing_page_views > 0 else oc

            hook_rate: Optional[Decimal] = None
            hook_grade: Optional[Literal["GOOD", "AVERAGE", "WEAK"]] = None
            hold_rate: Optional[Decimal] = None
            hold_grade: Optional[Literal["GOOD", "AVERAGE", "WEAK"]] = None

            if ad.is_video:
                if ad.video_3s_plays > ad.impressions:
                    warnings.append(
                        f"[6.5] Ad {ad.ad_id} ({ad.ad_name}): telemetry anomaly video_3s_plays ({ad.video_3s_plays}) > impressions ({ad.impressions}); clamping Hook Rate to 100.00%."
                    )
                hook_rate = min(_pct(v3, imp), Decimal("100.00"))
                if hook_rate >= Decimal("30.00"):
                    hook_grade = "GOOD"
                elif hook_rate >= Decimal("25.00"):
                    hook_grade = "AVERAGE"
                else:
                    hook_grade = "WEAK"

                if ad.video_3s_plays == 0:
                    hold_rate = _q2(_ZERO)
                    hold_grade = None
                    warnings.append(
                        f"[6.5] Ad {ad.ad_id} ({ad.ad_name}) has 0 3s video plays; Hold Rate skipped until video views accrue."
                    )
                else:
                    if ad.thruplays > ad.video_3s_plays:
                        warnings.append(
                            f"[6.5] Ad {ad.ad_id} ({ad.ad_name}): telemetry anomaly thruplays ({ad.thruplays}) > video_3s_plays ({ad.video_3s_plays}); clamping Hold Rate to 100.00%."
                        )
                    hold_rate = min(_pct(tp, v3), Decimal("100.00"))
                    if hold_rate >= Decimal("25.00"):
                        hold_grade = "GOOD"
                    elif hold_rate >= Decimal("15.00"):
                        hold_grade = "AVERAGE"
                    else:
                        hold_grade = "WEAK"

            octr = _pct(oc, imp)
            if octr >= Decimal("1.00"):
                octr_grade: Literal["GOOD", "AVERAGE", "WEAK"] = "GOOD"
            elif octr >= Decimal("0.80"):
                octr_grade = "AVERAGE"
            else:
                octr_grade = "WEAK"

            cvr = _pct(purch, lpv)
            cvr_grade: Optional[Literal["GOOD", "AVERAGE", "WEAK"]] = None
            if lpv > _ZERO:
                if cvr >= Decimal("2.00"):
                    cvr_grade = "GOOD"
                elif cvr >= Decimal("1.50"):
                    cvr_grade = "AVERAGE"
                else:
                    cvr_grade = "WEAK"

            bottleneck: Literal["NONE", "HOOK", "HOLD", "OUTBOUND_CTR", "LANDING_PAGE_OFFER"] = "NONE"
            directive = "All 4 creative funnel metrics are healthy; maintain or scale."

            if hook_grade == "WEAK":
                bottleneck = "HOOK"
                directive = "First 3 seconds boring: keep video body intact and produce 3 new visual hooks."
                issues.append(f"[6.5] Ad {ad.ad_id} ({ad.ad_name}): Hook Rate {hook_rate}% < 25.00%.")
            elif hold_grade == "WEAK":
                bottleneck = "HOLD"
                directive = "Mid-video drop-off: speed up pacing, cut intro, change scenes every 2-3s (inspect Video Retention Curve)."
                issues.append(f"[6.5] Ad {ad.ad_id} ({ad.ad_name}): Hold Rate {hold_rate}% < 15.00%.")
            elif octr_grade == "WEAK":
                bottleneck = "OUTBOUND_CTR"
                directive = "Weak click urge: strengthen CTA, clarify offer, and add urgency in headline."
                issues.append(f"[6.5] Ad {ad.ad_id} ({ad.ad_name}): Outbound CTR {octr}% < 0.80%.")
            elif cvr_grade == "WEAK":
                bottleneck = "LANDING_PAGE_OFFER"
                directive = "NOT a creative problem: fix landing page speed, offer/pricing, reviews, and checkout friction."
                issues.append(f"[6.5] Ad {ad.ad_id} ({ad.ad_name}): CVR {cvr}% < 1.50% (Landing Page/Offer bottleneck).")
            elif hook_grade == "AVERAGE" or hold_grade == "AVERAGE" or octr_grade == "AVERAGE" or cvr_grade == "AVERAGE":
                warnings.append(f"[6.5] Ad {ad.ad_id} ({ad.ad_name}) has borderline benchmark metric(s); test targeted iteration.")

            findings.append(
                CreativePerformanceFinding(
                    ad_id=ad.ad_id,
                    ad_name=ad.ad_name,
                    hook_rate_pct=hook_rate,
                    hook_grade=hook_grade,
                    hold_rate_pct=hold_rate,
                    hold_grade=hold_grade,
                    outbound_ctr_pct=octr,
                    outbound_ctr_grade=octr_grade,
                    cvr_pct=cvr,
                    cvr_grade=cvr_grade,
                    primary_bottleneck=bottleneck,
                    editor_or_cro_directive=directive,
                )
            )

        return PerformanceChecklistReport(
            findings=findings,
            passed=len(issues) == 0,
            warnings=warnings,
            issues=issues,
        )

    def run_audit(self, inp: Chapter6CreativeInput) -> Chapter6CreativeReport:
        """Execute all provided Chapter 6 sub-audits and aggregate priority fixes."""
        fatigue_rep = self.audit_fatigue(inp.fatigue) if inp.fatigue is not None else None
        sandbox_rep = self.audit_sandbox(inp.sandbox) if inp.sandbox is not None else None
        diversity_rep = self.audit_diversity(inp.diversity) if inp.diversity is not None else None
        graduation_rep = self.audit_graduation(inp.graduation) if inp.graduation is not None else None
        perf_rep = self.audit_performance(inp.performance) if inp.performance is not None else None

        sub_reports = [r for r in (fatigue_rep, sandbox_rep, diversity_rep, graduation_rep, perf_rep) if r is not None]
        if not sub_reports:
            return Chapter6CreativeReport(
                ad_account_id=inp.ad_account_id,
                priority_fix_plan=[],
                warnings=["No Chapter 6 telemetry sections provided."],
                passed=True,
                overall_passed=True,
                summary="Chapter 6: No creative telemetry provided.",
            )

        all_warnings: list[str] = []
        priority_fix_plan: list[str] = []
        for rep in sub_reports:
            all_warnings.extend(rep.warnings)
            priority_fix_plan.extend(rep.issues)

        overall_passed = all(rep.passed for rep in sub_reports)
        summary = (
            f"Chapter 6 Creative Audit ({inp.ad_account_id or 'account'}): "
            f"{'PASSED' if overall_passed else f'FAILED ({len(priority_fix_plan)} critical issues)'}, "
            f"{len(all_warnings)} warning(s)."
        )

        return Chapter6CreativeReport(
            ad_account_id=inp.ad_account_id,
            fatigue_report=fatigue_rep,
            sandbox_report=sandbox_rep,
            diversity_report=diversity_rep,
            graduation_report=graduation_rep,
            performance_report=perf_rep,
            priority_fix_plan=priority_fix_plan,
            warnings=all_warnings,
            passed=overall_passed,
            overall_passed=overall_passed,
            summary=summary,
        )

    def audit(self, inp: Chapter6CreativeInput) -> Chapter6CreativeReport:
        """Alias for run_audit matching Chapter 5 bridge convention."""
        return self.run_audit(inp)
