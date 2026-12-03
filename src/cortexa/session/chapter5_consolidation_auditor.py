from __future__ import annotations

import json
import re
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Literal, Optional, Sequence, Set, Tuple

from pydantic import BaseModel, ConfigDict, Field


Severity = Literal["critical", "high", "medium", "low"]
CampaignRole = Literal["SCALE", "TEST", "RET", "LEGACY", "OTHER"]
TargetingMode = Literal[
    "TRUE_BROAD",
    "ADVANTAGE_SUGGESTION",
    "LEGACY_INTEREST_STACK",
    "CUSTOM_AUDIENCE_ONLY",
]
OverlapStatus = Literal[
    "ineligible",
    "normal",
    "watch",
    "high_merge_candidate",
    "critical_merge_required",
]

_ZERO = Decimal("0")
_ONE = Decimal("1")
_HUNDRED = Decimal("100")
_FIFTY = Decimal("50")
_Q2 = Decimal("0.01")
_Q4 = Decimal("0.0001")

_MIN_HHI = Decimal("0.2500")
_MIN_ACTIVE_SPEND_PCT = Decimal("70.00")
_MIN_SCALE_SPEND_PCT = Decimal("70.00")
_MAX_TEST_SPEND_PCT = Decimal("25.00")
_EXISTING_BLOAT_PCT = Decimal("30.00")
_OVERLAP_WATCH_PCT = Decimal("15.00")
_OVERLAP_HIGH_PCT = Decimal("20.00")
_OVERLAP_CRITICAL_PCT = Decimal("30.00")
_PRELAUNCH_OVERLAP_BLOCK_PCT = Decimal("25.00")
_BLEEDER_CPA_MULTIPLIER = Decimal("2")
_BROAD_MIN_FREEDOM_FREQ = Decimal("2.00")

_LEGACY_SMART_PROMOTION_TYPES = frozenset(
    {"AUTOMATED_SHOPPING_ADS", "SMART_APP_PROMOTION"}
)
_SPECIAL_AD_CATEGORIES = frozenset(
    {
        "HOUSING",
        "EMPLOYMENT",
        "CREDIT",
        "FINANCIAL_PRODUCTS_SERVICES",
        "FINANCIAL_PRODUCTS_AND_SERVICES",
        "ISSUES_ELECTIONS_POLITICS",
        "SOCIAL_ISSUES_ELECTIONS_POLITICS",
    }
)
_CAMPAIGN_TAXONOMY_RE = re.compile(
    r"^[A-Z]{2,4}_[A-Z0-9]+_(?:SCALE|TEST|RET|ASC|CBO)_[A-Z0-9-]+$"
)
_AD_TAXONOMY_RE = re.compile(
    r"^[A-Za-z0-9-]+_[A-Za-z0-9-]+_[A-Za-z0-9-]+_V\d+$"
)


def _q2(val: Decimal) -> Decimal:
    return val.quantize(_Q2, rounding=ROUND_HALF_UP)


def _q4(val: Decimal) -> Decimal:
    return val.quantize(_Q4, rounding=ROUND_HALF_UP)


def _pct(numerator: Decimal, denominator: Decimal) -> Decimal:
    if denominator <= _ZERO:
        return Decimal("0.00")
    return _q2((numerator / denominator) * _HUNDRED)


class Chapter5Finding(BaseModel):
    model_config = ConfigDict(frozen=True)

    section: str
    code: str
    severity: Severity
    message: str
    fix_action: str


class ConsolidationAdSetInput(BaseModel):
    model_config = ConfigDict(frozen=True)

    adset_id: str
    campaign_id: str
    campaign_name: str = ""
    campaign_role: CampaignRole = "OTHER"
    status: Literal["ACTIVE", "PAUSED", "LEARNING", "LEARNING_LIMITED"] = "ACTIVE"
    spend_7d: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    weekly_budget: Decimal = Field(gt=_ZERO, allow_inf_nan=False)
    spend_14_30d: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    purchases_14_30d: int = Field(default=0, ge=0)
    cm2_14_30d: Optional[Decimal] = Field(default=None, allow_inf_nan=False)
    cpa_7d: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    target_cpa: Decimal = Field(gt=_ZERO, allow_inf_nan=False)
    budget_utilization_pct: Decimal = Field(
        default=Decimal("100.00"), ge=_ZERO, allow_inf_nan=False
    )
    days_active: int = Field(default=0, ge=0)
    impressions: int = Field(default=0, ge=0)
    winning_post_ids: Tuple[str, ...] = ()


class ConsolidationAuditInput(BaseModel):
    model_config = ConfigDict(frozen=True)

    active_campaigns_count: int = Field(ge=0)
    active_adsets: Tuple[ConsolidationAdSetInput, ...] = ()
    new_consolidated_campaign_days_active: int = Field(default=0, ge=0)
    has_scale_campaign: bool = False
    has_test_sandbox_campaign: bool = False
    scale_spend_share_pct: Decimal = Field(
        default=_ZERO, ge=_ZERO, le=_HUNDRED, allow_inf_nan=False
    )
    test_spend_share_pct: Decimal = Field(
        default=_ZERO, ge=_ZERO, le=_HUNDRED, allow_inf_nan=False
    )


class UserSegmentBreakdownInput(BaseModel):
    model_config = ConfigDict(frozen=True)

    user_segment_key: Literal["new", "engaged", "existing", "unknown"]
    spend: Decimal = Field(ge=_ZERO, allow_inf_nan=False)
    omni_purchase_value: Optional[Decimal] = Field(
        default=None, ge=_ZERO, allow_inf_nan=False
    )
    purchase_value: Optional[Decimal] = Field(
        default=None, ge=_ZERO, allow_inf_nan=False
    )
    offsite_pixel_purchase_value: Optional[Decimal] = Field(
        default=None, ge=_ZERO, allow_inf_nan=False
    )


class AdvantageSalesAuditInput(BaseModel):
    model_config = ConfigDict(frozen=True)

    campaign_id: str
    objective: str = "OUTCOME_SALES"
    smart_promotion_type: str = "GUIDED_CREATION"
    advantage_state: Literal[
        "ADVANTAGE_PLUS_SALES",
        "ADVANTAGE_PLUS_APP",
        "ADVANTAGE_PLUS_LEADS",
        "DISABLED",
    ] = "ADVANTAGE_PLUS_SALES"
    advantage_budget_state: Literal["ENABLED", "DISABLED"] = "ENABLED"
    advantage_audience_state: Literal["ENABLED", "DISABLED"] = "ENABLED"
    advantage_placement_state: Literal["ENABLED", "DISABLED"] = "ENABLED"
    legacy_existing_customer_budget_percentage: Optional[Decimal] = Field(
        default=None, ge=_ZERO, le=_HUNDRED, allow_inf_nan=False
    )
    pixel_purchases_30d: int = Field(default=0, ge=0)
    engaged_audience_mapped: bool = False
    existing_customers_mapped: bool = False
    uses_two_adset_customer_cap_split: bool = False
    target_existing_cap_pct: Decimal = Field(
        default=Decimal("10.00"), ge=_ZERO, le=_HUNDRED, allow_inf_nan=False
    )
    prospecting_focused: bool = True
    segment_breakdowns_7d: Tuple[UserSegmentBreakdownInput, ...] = ()


class OverlapPairAuditInput(BaseModel):
    model_config = ConfigDict(frozen=True)

    adset_a_id: str
    adset_b_id: str
    auction_overlap_rate_pct: Optional[Decimal] = Field(
        default=None, ge=_ZERO, le=_HUNDRED, allow_inf_nan=False
    )
    prelaunch_audience_overlap_pct: Optional[Decimal] = Field(
        default=None, ge=_ZERO, le=_HUNDRED, allow_inf_nan=False
    )
    adset_a_days_active: int = Field(default=0, ge=0)
    adset_a_impressions: int = Field(default=0, ge=0)
    adset_b_days_active: int = Field(default=0, ge=0)
    adset_b_impressions: int = Field(default=0, ge=0)
    weaker_adset_status: Literal["ACTIVE", "PAUSED", "LEARNING", "LEARNING_LIMITED"] = "ACTIVE"
    weaker_adset_cpa: Decimal = Field(default=_ZERO, ge=_ZERO, allow_inf_nan=False)
    target_cpa: Decimal = Field(gt=_ZERO, allow_inf_nan=False)
    weaker_adset_budget_utilization_pct: Decimal = Field(
        default=Decimal("100.00"), ge=_ZERO, allow_inf_nan=False
    )
    shared_active_post_ids_in_sandbox_and_scale: Tuple[str, ...] = ()


class BroadTargetingAuditInput(BaseModel):
    model_config = ConfigDict(frozen=True)

    adset_id: str
    targeting_mode: TargetingMode = "TRUE_BROAD"
    advantage_audience: Optional[int] = Field(default=1, ge=0, le=1)
    advantage_placements_enabled: bool = True
    audience_suggestion_count: int = Field(default=0, ge=0)
    is_niche_b2b: bool = False
    uses_detailed_targeting_exclusions: bool = False
    uses_legacy_detailed_interests: bool = False
    special_ad_category: str = "NONE"
    has_constrained_targeting: bool = False
    frequency_7d: Decimal = Field(default=_ONE, ge=_ZERO, allow_inf_nan=False)


class SurgicalCleanupInput(BaseModel):
    model_config = ConfigDict(frozen=True)

    attribution_verified: bool = True
    dynamic_utm_enabled: bool = True
    campaign_names: Tuple[str, ...] = ()
    ad_names: Tuple[str, ...] = ()


class Chapter5StructureInput(BaseModel):
    model_config = ConfigDict(frozen=True)

    ad_account_id: str = "act_unknown"
    consolidation: Optional[ConsolidationAuditInput] = None
    advantage_sales: Optional[AdvantageSalesAuditInput] = None
    overlap_pairs: Tuple[OverlapPairAuditInput, ...] = ()
    broad_targeting: Tuple[BroadTargetingAuditInput, ...] = ()
    cleanup: Optional[SurgicalCleanupInput] = None


class ConsolidationResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    account_hhi: Decimal
    active_adset_count: int
    active_spend_share_pct: Decimal
    underfunded_adset_ids: Tuple[str, ...]
    preserved_winning_post_ids: Tuple[str, ...]
    day1_winner_pause_blocked: bool
    bleeder_adset_ids: Tuple[str, ...]


class AdvantageSalesResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    is_unified_advantage_plus: bool
    existing_customer_spend_pct: Decimal
    engaged_customer_spend_pct: Decimal
    new_customer_spend_pct: Decimal
    unknown_customer_spend_pct: Decimal = Decimal("0.00")
    existing_customer_roas: Decimal
    new_customer_roas: Decimal


class OverlapPairResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    adset_a_id: str
    adset_b_id: str
    status: OverlapStatus
    should_merge: bool
    prelaunch_blocked: bool


class Chapter5StructureReport(BaseModel):
    model_config = ConfigDict(frozen=True)

    ad_account_id: str = "act_unknown"
    consolidation: Optional[ConsolidationResult] = None
    advantage_sales: Optional[AdvantageSalesResult] = None
    overlap_results: Tuple[OverlapPairResult, ...] = ()
    taxonomy_violations: Tuple[str, ...] = ()
    findings: Tuple[Chapter5Finding, ...] = ()
    priority_fix_plan: Tuple[str, ...] = ()
    warnings: Tuple[str, ...] = ()
    passed: bool
    overall_passed: bool

    def to_json(self) -> str:
        return json.dumps(self.model_dump(mode="json"), allow_nan=False)


class Chapter5StructureAuditor:
    """Chapter 5 (5.1-5.5) Account Consolidation, Advantage+ Liquidity & Hygiene Auditor."""

    def run_audit(self, payload: Chapter5StructureInput) -> Chapter5StructureReport:
        """Alias matching Chapters 1-4 run_audit() interface."""
        return self.audit(payload)

    def audit(self, payload: Chapter5StructureInput) -> Chapter5StructureReport:
        findings: List[Chapter5Finding] = []
        warnings: List[str] = []

        consolidation_res: Optional[ConsolidationResult] = None
        if payload.consolidation is not None:
            consolidation_res = self._audit_consolidation(
                payload.consolidation, findings, warnings
            )

        adv_res: Optional[AdvantageSalesResult] = None
        if payload.advantage_sales is not None:
            adv_res = self._audit_advantage_sales(
                payload.advantage_sales, findings, warnings
            )

        overlap_results = self._audit_overlaps(
            payload.overlap_pairs, findings, warnings
        )

        self._audit_broad_targeting(payload.broad_targeting, findings)

        taxonomy_violations: Tuple[str, ...] = ()
        if payload.cleanup is not None:
            taxonomy_violations = self._audit_cleanup(
                payload.cleanup, findings
            )

        has_blocking = any(f.severity in ("critical", "high") for f in findings)
        priority_fix_plan = tuple(f"{f.code}: {f.fix_action}" for f in findings)
        return Chapter5StructureReport(
            ad_account_id=payload.ad_account_id,
            consolidation=consolidation_res,
            advantage_sales=adv_res,
            overlap_results=tuple(overlap_results),
            taxonomy_violations=taxonomy_violations,
            findings=tuple(findings),
            priority_fix_plan=priority_fix_plan,
            warnings=tuple(warnings),
            passed=not has_blocking,
            overall_passed=not has_blocking,
        )

    def _audit_consolidation(
        self,
        data: ConsolidationAuditInput,
        findings: List[Chapter5Finding],
        warnings: List[str],
    ) -> ConsolidationResult:
        adsets = [a for a in data.active_adsets if a.status != "PAUSED"]
        spends = [a.spend_7d for a in adsets if a.spend_7d > _ZERO]
        total_spend = sum(spends, _ZERO)

        if total_spend > _ZERO:
            hhi = _q4(sum(((s / total_spend) ** 2 for s in spends), _ZERO))
        else:
            hhi = _q4(_ZERO)
            warnings.append("Zero 7d ad set spend supplied; account HHI defaulted to 0.0000.")

        active_non_limited = [a for a in adsets if a.status == "ACTIVE"]
        learning_limited = [a for a in adsets if a.status == "LEARNING_LIMITED"]
        active_spend = sum((a.spend_7d for a in active_non_limited), _ZERO)
        active_spend_pct = _pct(active_spend, total_spend)

        if data.active_campaigns_count > 4:
            findings.append(
                Chapter5Finding(
                    section="5.1",
                    code="CAMPAIGN_COUNT_FRAGMENTED",
                    severity="high",
                    message=(
                        f"Active campaign count is {data.active_campaigns_count} (> 4). "
                        "Power5/Andromeda architecture performs best with 2-3 campaigns."
                    ),
                    fix_action=(
                        "Consolidate into [SCALE] ASC/CBO (70-80%), [TEST] Sandbox (15-25%), "
                        "and optional [RET] Catalog (5-10%)."
                    ),
                )
            )

        if len(adsets) >= 5:
            findings.append(
                Chapter5Finding(
                    section="5.1",
                    code="ADSET_COUNT_ABOVE_POWER5_LIMIT",
                    severity="high",
                    message=f"Active ad set count is {len(adsets)} (target < 5).",
                    fix_action="Merge fragmented ad sets into 2-3 high-liquidity ad sets.",
                )
            )

        if total_spend > _ZERO and hhi < _MIN_HHI and any(
            a.status in ("LEARNING", "LEARNING_LIMITED") for a in adsets
        ):
            frag_sev: Severity = "critical" if learning_limited else "high"
            learning_count = sum(1 for a in adsets if a.status == "LEARNING")
            findings.append(
                Chapter5Finding(
                    section="5.1",
                    code="ACCOUNT_FRAGMENTATION_SEVERE",
                    severity=frag_sev,
                    message=(
                        f"Account HHI is {hhi} (< {_MIN_HHI}) with "
                        f"{len(learning_limited)} LEARNING_LIMITED and "
                        f"{learning_count} LEARNING ad set(s)."
                    ),
                    fix_action=(
                        "Consolidate fragmented budgets immediately so each ad set reaches "
                        ">= 50 conversions/7d."
                    ),
                )
            )

        if total_spend > _ZERO and active_spend_pct < _MIN_ACTIVE_SPEND_PCT:
            findings.append(
                Chapter5Finding(
                    section="5.1",
                    code="LOW_ACTIVE_LIQUIDITY_SPEND",
                    severity="high",
                    message=(
                        f"Only {active_spend_pct}% of spend is in ACTIVE (exited learning) "
                        f"ad sets (target >= {_MIN_ACTIVE_SPEND_PCT}%)."
                    ),
                    fix_action="Reallocate budget from LEARNING_LIMITED ad sets into consolidated winners.",
                )
            )

        underfunded_ids: List[str] = []
        bleeder_ids: List[str] = []
        preserved_posts: Set[str] = set()
        legacy_winners_present = False

        for adset in adsets:
            required_7d = _FIFTY * adset.target_cpa
            sufficiency_pct = _pct(adset.weekly_budget, required_7d)
            if sufficiency_pct < _HUNDRED:
                underfunded_ids.append(adset.adset_id)

            bleeder_threshold = _BLEEDER_CPA_MULTIPLIER * adset.target_cpa
            is_zero_conv_bleeder = (
                adset.spend_14_30d >= bleeder_threshold and adset.purchases_14_30d == 0
            )
            is_neg_cm2 = adset.cm2_14_30d is not None and adset.cm2_14_30d < _ZERO
            if is_zero_conv_bleeder or is_neg_cm2:
                bleeder_ids.append(adset.adset_id)
            elif adset.purchases_14_30d > 0 and adset.winning_post_ids:
                preserved_posts.update(adset.winning_post_ids)
                if adset.campaign_role == "LEGACY":
                    legacy_winners_present = True

        if underfunded_ids:
            per_campaign_counts: Dict[str, int] = {}
            for a in adsets:
                per_campaign_counts[a.campaign_id] = per_campaign_counts.get(a.campaign_id, 0) + 1
            max_per_campaign = max(per_campaign_counts.values(), default=0)
            sev: Severity = "critical" if max_per_campaign > 3 else "high"
            findings.append(
                Chapter5Finding(
                    section="5.1",
                    code="ADSET_UNDERFUNDED_FOR_50_CONV",
                    severity=sev,
                    message=(
                        f"Ad set(s) {underfunded_ids} have weekly_budget < 50 * target_cpa "
                        "required to exit Learning Phase."
                    ),
                    fix_action="Consolidate underfunded ad sets or raise weekly budget >= 50 * target_cpa.",
                )
            )

        if bleeder_ids:
            findings.append(
                Chapter5Finding(
                    section="5.5",
                    code="BUDGET_BLEEDERS_DETECTED",
                    severity="high",
                    message=(
                        f"Ad set(s) {bleeder_ids} spent >= 2x target_cpa with 0 purchases "
                        "or negative CM2 over 14-30d."
                    ),
                    fix_action="Step 1 Cleanup: Pause bleeder ad sets immediately while preserving winners.",
                )
            )

        day1_pause_blocked = (
            legacy_winners_present and data.new_consolidated_campaign_days_active < 3
        )
        if day1_pause_blocked:
            findings.append(
                Chapter5Finding(
                    section="5.1",
                    code="PREMATURE_LEGACY_WINNER_PAUSE_RISK",
                    severity="medium",
                    message=(
                        f"New consolidated campaign has only {data.new_consolidated_campaign_days_active} "
                        "active day(s) (< 3). Do NOT pause legacy winning ad sets yet."
                    ),
                    fix_action=(
                        "Keep legacy winning Post IDs running for 3-5 days until the new "
                        "consolidated CBO/ASC stabilizes."
                    ),
                )
            )

        if not data.has_scale_campaign or not data.has_test_sandbox_campaign:
            findings.append(
                Chapter5Finding(
                    section="5.1",
                    code="MISSING_3_CAMPAIGN_CORE_STRUCTURE",
                    severity="medium",
                    message="Account is missing core [SCALE] and/or [TEST] Sandbox campaign split.",
                    fix_action="Maintain [SCALE] (70-80%), [TEST] Sandbox (15-25%), and optional [RET] (5-10%).",
                )
            )
        else:
            effective_scale_pct = data.scale_spend_share_pct
            if effective_scale_pct == _ZERO and total_spend > _ZERO:
                scale_role_spend = sum(
                    (a.spend_7d for a in adsets if a.campaign_role == "SCALE"), _ZERO
                )
                effective_scale_pct = _pct(scale_role_spend, total_spend)

            if (total_spend > _ZERO or data.test_spend_share_pct > _ZERO) and effective_scale_pct < _MIN_SCALE_SPEND_PCT:
                findings.append(
                    Chapter5Finding(
                        section="5.1",
                        code="SCALE_CAMPAIGN_SPEND_SHARE_LOW",
                        severity="medium",
                        message=(
                            f"[SCALE] campaign spend share is {effective_scale_pct}% "
                            f"(< {_MIN_SCALE_SPEND_PCT}% recommended)."
                        ),
                        fix_action="Allocate 70-80% of budget to [SCALE] ASC/CBO and 15-25% to [TEST] Sandbox.",
                    )
                )
            if data.test_spend_share_pct > _MAX_TEST_SPEND_PCT:
                findings.append(
                    Chapter5Finding(
                        section="5.1",
                        code="TEST_SANDBOX_SPEND_SHARE_HIGH",
                        severity="medium",
                        message=(
                            f"[TEST] Sandbox spend share is {data.test_spend_share_pct}% "
                            f"(> {_MAX_TEST_SPEND_PCT}% cap)."
                        ),
                        fix_action="Keep [TEST] Sandbox within 15-25% and graduate winning Post IDs to [SCALE].",
                    )
                )

        return ConsolidationResult(
            account_hhi=hhi,
            active_adset_count=len(adsets),
            active_spend_share_pct=active_spend_pct,
            underfunded_adset_ids=tuple(underfunded_ids),
            preserved_winning_post_ids=tuple(sorted(preserved_posts)),
            day1_winner_pause_blocked=day1_pause_blocked,
            bleeder_adset_ids=tuple(bleeder_ids),
        )

    def _audit_advantage_sales(
        self,
        data: AdvantageSalesAuditInput,
        findings: List[Chapter5Finding],
        warnings: List[str],
    ) -> AdvantageSalesResult:
        objective_norm = data.objective.strip().upper()
        promo_norm = data.smart_promotion_type.strip().upper()

        if promo_norm in _LEGACY_SMART_PROMOTION_TYPES:
            findings.append(
                Chapter5Finding(
                    section="5.2",
                    code="LEGACY_ASC_AAC_DEPRECATED",
                    severity="critical",
                    message=(
                        f"Campaign {data.campaign_id} uses deprecated smart_promotion_type="
                        f"{promo_norm} (removed in v25.0+)."
                    ),
                    fix_action=(
                        "Migrate to unified Advantage+ Sales (OUTCOME_SALES, "
                        "smart_promotion_type='GUIDED_CREATION') with all 3 Advantage+ levers ENABLED."
                    ),
                )
            )

        if data.legacy_existing_customer_budget_percentage is not None:
            findings.append(
                Chapter5Finding(
                    section="5.2",
                    code="DEPRECATED_EXISTING_CUSTOMER_BUDGET_PERCENTAGE",
                    severity="critical",
                    message=(
                        "existing_customer_budget_percentage was permanently removed in v25.0 "
                        "and cannot be relied upon in v27.0."
                    ),
                    fix_action=(
                        "Use the official v27.0 two-ad-set split (Prospecting + Existing Customer "
                        "ad set with spend control) and monitor breakdowns=['user_segment_key']."
                    ),
                )
            )

        all_levers_enabled = (
            data.advantage_budget_state == "ENABLED"
            and data.advantage_audience_state == "ENABLED"
            and data.advantage_placement_state == "ENABLED"
        )
        is_unified_adv = (
            objective_norm == "OUTCOME_SALES"
            and data.advantage_state == "ADVANTAGE_PLUS_SALES"
            and all_levers_enabled
            and promo_norm not in _LEGACY_SMART_PROMOTION_TYPES
        )

        if objective_norm != "OUTCOME_SALES" or data.advantage_state != "ADVANTAGE_PLUS_SALES":
            findings.append(
                Chapter5Finding(
                    section="5.2",
                    code="NON_OUTCOME_SALES_OR_WRONG_ADVANTAGE_STATE",
                    severity="high",
                    message=(
                        f"Campaign {data.campaign_id} has objective={objective_norm}, "
                        f"advantage_state={data.advantage_state} (expected OUTCOME_SALES + ADVANTAGE_PLUS_SALES)."
                    ),
                    fix_action=(
                        "Use objective='OUTCOME_SALES' with all 3 Advantage+ levers ENABLED "
                        "so advantage_state='ADVANTAGE_PLUS_SALES'."
                    ),
                )
            )

        if not all_levers_enabled or data.advantage_state == "DISABLED":
            findings.append(
                Chapter5Finding(
                    section="5.2",
                    code="ADVANTAGE_PLUS_LEVER_DISABLED",
                    severity="high",
                    message=(
                        f"Campaign {data.campaign_id} advantage_state={data.advantage_state} "
                        f"(budget={data.advantage_budget_state}, audience={data.advantage_audience_state}, "
                        f"placement={data.advantage_placement_state})."
                    ),
                    fix_action=(
                        "Enable all 3 levers simultaneously (CBO, advantage_audience=1, zero ad-set "
                        "placement exclusions) to restore ADVANTAGE_PLUS_SALES."
                    ),
                )
            )

        if data.pixel_purchases_30d < 50:
            findings.append(
                Chapter5Finding(
                    section="5.2",
                    code="PIXEL_IMMATURE_FOR_ASC_SCALING",
                    severity="medium",
                    message=(
                        f"Pixel has {data.pixel_purchases_30d} 30d purchases (< 50-100 minimum "
                        "recommended before aggressive ASC scaling)."
                    ),
                    fix_action="Accumulate >= 50-100 Purchase events or optimize upper-funnel until volume grows.",
                )
            )

        if not data.engaged_audience_mapped or not data.existing_customers_mapped:
            findings.append(
                Chapter5Finding(
                    section="5.2",
                    code="AUDIENCE_SEGMENTS_UNMAPPED",
                    severity="high",
                    message=(
                        f"Advertising Settings Audience Segments incomplete "
                        f"(engaged={data.engaged_audience_mapped}, existing={data.existing_customers_mapped})."
                    ),
                    fix_action=(
                        "Map Engaged Audience (site visitors/engagers) and Existing Customers "
                        "(customer list + 180d purchasers) in Advertising Settings."
                    ),
                )
            )

        seg_spend: Dict[str, Decimal] = {
            "new": _ZERO,
            "engaged": _ZERO,
            "existing": _ZERO,
            "unknown": _ZERO,
        }
        seg_rev: Dict[str, Decimal] = {
            "new": _ZERO,
            "engaged": _ZERO,
            "existing": _ZERO,
            "unknown": _ZERO,
        }

        for row in data.segment_breakdowns_7d:
            seg_spend[row.user_segment_key] += row.spend
            if row.omni_purchase_value is not None:
                seg_rev[row.user_segment_key] += row.omni_purchase_value
            elif row.purchase_value is not None:
                seg_rev[row.user_segment_key] += row.purchase_value
            elif row.offsite_pixel_purchase_value is not None:
                seg_rev[row.user_segment_key] += row.offsite_pixel_purchase_value
                warnings.append(
                    f"Segment '{row.user_segment_key}' fell back to offsite_pixel_purchase_value; "
                    "prefer omni_purchase first to avoid double-counting."
                )

        total_seg_spend = sum(seg_spend.values(), _ZERO)
        existing_pct = _pct(seg_spend["existing"], total_seg_spend)
        engaged_pct = _pct(seg_spend["engaged"], total_seg_spend)
        new_pct = _pct(seg_spend["new"], total_seg_spend)
        unknown_pct = _pct(seg_spend["unknown"], total_seg_spend)
        existing_roas = (
            _q2(seg_rev["existing"] / seg_spend["existing"])
            if seg_spend["existing"] > _ZERO
            else Decimal("0.00")
        )
        new_roas = (
            _q2(seg_rev["new"] / seg_spend["new"])
            if seg_spend["new"] > _ZERO
            else Decimal("0.00")
        )

        if total_seg_spend > _ZERO and unknown_pct > Decimal("50.00"):
            findings.append(
                Chapter5Finding(
                    section="5.2",
                    code="AUDIENCE_SEGMENT_UNKNOWN_DOMINANT",
                    severity="high",
                    message=(
                        f"{unknown_pct}% of 7d segment spend is classified as 'unknown' (> 50.00%). "
                        "Broken or stale Audience Segments mapping is diluting New vs Existing ROAS."
                    ),
                    fix_action=(
                        "Verify Advertising Settings -> Audience Segments custom audience mapping "
                        "so spend is attributed to New, Engaged, and Existing segments."
                    ),
                )
            )

        if total_seg_spend > _ZERO and data.prospecting_focused:
            if existing_pct > _EXISTING_BLOAT_PCT or existing_pct > data.target_existing_cap_pct:
                bloat_fix = (
                    f"Lower Existing Customer ad set spend cap so existing spend stays <= {data.target_existing_cap_pct}%."
                    if data.uses_two_adset_customer_cap_split
                    else (
                        "Implement v27.0 two-ad-set split (Prospecting + Existing Customer cap ad set) "
                        "and verify New vs Existing ROAS via breakdowns=['user_segment_key']."
                    )
                )
                findings.append(
                    Chapter5Finding(
                        section="5.2",
                        code="EXISTING_CUSTOMER_SPEND_BLOAT",
                        severity="high",
                        message=(
                            f"Existing Customer spend share is {existing_pct}% "
                            f"(target cap <= {data.target_existing_cap_pct}%, bloat > {_EXISTING_BLOAT_PCT}%). "
                            "High blended ROAS may be masking repeat-buyer cannibalization."
                        ),
                        fix_action=bloat_fix,
                    )
                )

        return AdvantageSalesResult(
            is_unified_advantage_plus=is_unified_adv,
            existing_customer_spend_pct=existing_pct,
            engaged_customer_spend_pct=engaged_pct,
            new_customer_spend_pct=new_pct,
            unknown_customer_spend_pct=unknown_pct,
            existing_customer_roas=existing_roas,
            new_customer_roas=new_roas,
        )

    def _audit_overlaps(
        self,
        pairs: Tuple[OverlapPairAuditInput, ...],
        findings: List[Chapter5Finding],
        warnings: List[str],
    ) -> List[OverlapPairResult]:
        results: List[OverlapPairResult] = []
        for pair in pairs:
            if pair.shared_active_post_ids_in_sandbox_and_scale:
                findings.append(
                    Chapter5Finding(
                        section="5.3",
                        code="SANDBOX_TO_SCALE_DUPLICATE_LEAK",
                        severity="high",
                        message=(
                            f"Ad sets {pair.adset_a_id} & {pair.adset_b_id} run active copies of "
                            f"Post IDs {list(pair.shared_active_post_ids_in_sandbox_and_scale)} "
                            "across Sandbox and Scale."
                        ),
                        fix_action="Pause the duplicate ad set in [TEST] Sandbox after graduating Post IDs to [SCALE].",
                    )
                )

            prelaunch_blocked = (
                pair.prelaunch_audience_overlap_pct is not None
                and pair.prelaunch_audience_overlap_pct >= _PRELAUNCH_OVERLAP_BLOCK_PCT
            )
            if prelaunch_blocked:
                findings.append(
                    Chapter5Finding(
                        section="5.3",
                        code="PRELAUNCH_AUDIENCE_OVERLAP_BLOCK",
                        severity="high",
                        message=(
                            f"Pre-launch audience overlap between {pair.adset_a_id} and {pair.adset_b_id} "
                            f"is {pair.prelaunch_audience_overlap_pct}% (>= {_PRELAUNCH_OVERLAP_BLOCK_PCT}%)."
                        ),
                        fix_action="Do not launch separate ad sets; combine audiences or use Broad targeting.",
                    )
                )

            eligible = (
                pair.adset_a_days_active >= 5
                and pair.adset_a_impressions >= 500
                and pair.adset_b_days_active >= 5
                and pair.adset_b_impressions >= 500
                and pair.auction_overlap_rate_pct is not None
            )

            status: OverlapStatus = "ineligible"
            should_merge = False

            if not eligible:
                if pair.auction_overlap_rate_pct is not None:
                    warnings.append(
                        f"Pair ({pair.adset_a_id}, {pair.adset_b_id}) ineligible for Auction Overlap "
                        "action gate (requires >= 5 active days and >= 500 impressions each)."
                    )
            else:
                rate = pair.auction_overlap_rate_pct
                assert rate is not None
                has_perf_degradation = (
                    pair.weaker_adset_status == "LEARNING_LIMITED"
                    or pair.weaker_adset_cpa == _ZERO
                    or pair.weaker_adset_cpa > pair.target_cpa
                    or pair.weaker_adset_budget_utilization_pct < _MIN_ACTIVE_SPEND_PCT
                )
                if rate >= _OVERLAP_CRITICAL_PCT and has_perf_degradation:
                    status = "critical_merge_required"
                    should_merge = True
                    findings.append(
                        Chapter5Finding(
                            section="5.3",
                            code="AUCTION_OVERLAP_CRITICAL_MERGE",
                            severity="critical",
                            message=(
                                f"Auction overlap {rate}% (>= {_OVERLAP_CRITICAL_PCT}%) between "
                                f"{pair.adset_a_id} and {pair.adset_b_id} with degraded performance."
                            ),
                            fix_action="Merge weaker ad set's budget and winning creatives into stronger ad set.",
                        )
                    )
                elif rate >= _OVERLAP_HIGH_PCT and has_perf_degradation:
                    status = "high_merge_candidate"
                    should_merge = True
                    findings.append(
                        Chapter5Finding(
                            section="5.3",
                            code="AUCTION_OVERLAP_HIGH_MERGE",
                            severity="high",
                            message=(
                                f"Auction overlap {rate}% (>= {_OVERLAP_HIGH_PCT}%) between "
                                f"{pair.adset_a_id} and {pair.adset_b_id} with learning/CPA/delivery drag."
                            ),
                            fix_action="Consolidate overlapping ad sets to stop self-throttling.",
                        )
                    )
                elif rate >= _OVERLAP_HIGH_PCT:
                    status = "watch"
                    findings.append(
                        Chapter5Finding(
                            section="5.3",
                            code="AUCTION_OVERLAP_HIGH_HEALTHY_MONITOR",
                            severity="low",
                            message=(
                                f"Auction overlap {rate}% (>= {_OVERLAP_HIGH_PCT}%) for "
                                f"{pair.adset_a_id} vs {pair.adset_b_id} with healthy delivery/CPA; monitor before merging."
                            ),
                            fix_action="Monitor CPA and Learning exit; merge only if performance degrades.",
                        )
                    )
                elif rate >= _OVERLAP_WATCH_PCT:
                    status = "watch"
                    findings.append(
                        Chapter5Finding(
                            section="5.3",
                            code="AUCTION_OVERLAP_WATCH",
                            severity="low",
                            message=(
                                f"Auction overlap {rate}% is in watch band (15%-20%) for "
                                f"{pair.adset_a_id} vs {pair.adset_b_id}."
                            ),
                            fix_action="Monitor CPA and Learning exit; avoid duplicating ad sets.",
                        )
                    )
                else:
                    status = "normal"

            results.append(
                OverlapPairResult(
                    adset_a_id=pair.adset_a_id,
                    adset_b_id=pair.adset_b_id,
                    status=status,
                    should_merge=should_merge,
                    prelaunch_blocked=prelaunch_blocked,
                )
            )
        return results

    def _audit_broad_targeting(
        self,
        adsets: Tuple[BroadTargetingAuditInput, ...],
        findings: List[Chapter5Finding],
    ) -> None:
        for item in adsets:
            if item.uses_detailed_targeting_exclusions:
                findings.append(
                    Chapter5Finding(
                        section="5.4",
                        code="DEPRECATED_DETAILED_TARGETING_EXCLUSIONS",
                        severity="critical",
                        message=f"Ad set {item.adset_id} uses detailed targeting exclusions (removed Jan 2025).",
                        fix_action="Remove detailed targeting exclusions and switch to True Broad or Custom Audience exclusions.",
                    )
                )

            if item.uses_legacy_detailed_interests:
                findings.append(
                    Chapter5Finding(
                        section="5.4",
                        code="DEPRECATED_LEGACY_DETAILED_INTERESTS",
                        severity="high",
                        message=f"Ad set {item.adset_id} references legacy detailed interests (sunset Jan 2026).",
                        fix_action="Migrate to True Broad (advantage_audience=1) with creative-led targeting.",
                    )
                )

            special_cat_norm = item.special_ad_category.strip().upper()
            if (
                special_cat_norm in _SPECIAL_AD_CATEGORIES
                and item.has_constrained_targeting
                and item.advantage_audience is None
            ):
                findings.append(
                    Chapter5Finding(
                        section="5.4",
                        code="SPECIAL_AD_CATEGORY_EXPLICIT_ADVANTAGE_AUDIENCE_REQUIRED",
                        severity="critical",
                        message=(
                            f"Special Ad Category ({special_cat_norm}) ad set {item.adset_id} "
                            "with constrained targeting must explicitly pass advantage_audience (0 or 1) in v26+/v27."
                        ),
                        fix_action="Explicitly set targeting_automation.advantage_audience=1 (or 0) on ad set/copy payloads.",
                    )
                )

            if item.targeting_mode == "TRUE_BROAD" and item.advantage_audience != 1:
                findings.append(
                    Chapter5Finding(
                        section="5.4",
                        code="TRUE_BROAD_MISSING_ADVANTAGE_AUDIENCE",
                        severity="high",
                        message=(
                            f"TRUE_BROAD ad set {item.adset_id} has advantage_audience="
                            f"{item.advantage_audience} (expected 1)."
                        ),
                        fix_action="Set targeting_automation.advantage_audience=1 for True Broad delivery.",
                    )
                )

            if (
                item.targeting_mode == "LEGACY_INTEREST_STACK"
                or (
                    not item.is_niche_b2b
                    and item.targeting_mode in ("ADVANTAGE_SUGGESTION", "TRUE_BROAD")
                    and item.audience_suggestion_count > 0
                    and item.frequency_7d >= _BROAD_MIN_FREEDOM_FREQ
                )
            ):
                findings.append(
                    Chapter5Finding(
                        section="5.4",
                        code="OVER_CONSTRAINED_TARGETING_CPM_INFLATION",
                        severity="medium",
                        message=(
                            f"Ad set {item.adset_id} restricts delivery (mode={item.targeting_mode}, "
                            f"freq_7d={item.frequency_7d}) instead of True Broad."
                        ),
                        fix_action=(
                            "Use True Broad (Country + product Age/Gender only, empty Audience Suggestion, "
                            "advantage_audience=1, Advantage+ Placements ON)."
                        ),
                    )
                )

            if not item.advantage_placements_enabled:
                findings.append(
                    Chapter5Finding(
                        section="5.4",
                        code="ADVANTAGE_PLACEMENTS_DISABLED",
                        severity="medium",
                        message=f"Ad set {item.adset_id} has Advantage+ Placements disabled.",
                        fix_action="Enable Advantage+ Placements to maximize auction liquidity and lower CPM.",
                    )
                )

    def _audit_cleanup(
        self,
        cleanup: SurgicalCleanupInput,
        findings: List[Chapter5Finding],
    ) -> Tuple[str, ...]:
        if not cleanup.attribution_verified or not cleanup.dynamic_utm_enabled:
            findings.append(
                Chapter5Finding(
                    section="5.5",
                    code="STEP3_SETTINGS_HYGIENE_INCOMPLETE",
                    severity="high",
                    message=(
                        f"Step 3 Hygiene incomplete (attribution_verified={cleanup.attribution_verified}, "
                        f"dynamic_utm_enabled={cleanup.dynamic_utm_enabled})."
                    ),
                    fix_action="Verify Attribution settings and enable dynamic URL UTMs across all active ads.",
                )
            )

        violations: List[str] = []
        for cname in cleanup.campaign_names:
            cname_clean = cname.strip()
            if not _CAMPAIGN_TAXONOMY_RE.match(cname_clean):
                violations.append(f"CAMPAIGN:{cname_clean}")
        for aname in cleanup.ad_names:
            aname_clean = aname.strip()
            if not _AD_TAXONOMY_RE.match(aname_clean):
                violations.append(f"AD:{aname_clean}")

        if violations:
            findings.append(
                Chapter5Finding(
                    section="5.5",
                    code="NAMING_TAXONOMY_VIOLATION",
                    severity="low",
                    message=f"Naming convention mismatch on {len(violations)} entity/entities: {violations[:5]}",
                    fix_action=(
                        "Use [GEO]_[OBJ]_[TYPE]_[DATE] for campaigns and "
                        "[CONCEPT]_[FORMAT]_[HOOK]_[V1] for ads."
                    ),
                )
            )

        return tuple(violations)
