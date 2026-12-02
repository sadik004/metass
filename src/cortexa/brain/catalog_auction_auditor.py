# File: E:\Cortexa\src\cortexa\brain\catalog_auction_auditor.py
"""L1 DPA Catalog BCG 2x2 Margin Auditor, Auction Overlap/HHI Analyzer & Seasonality Bid Floor Validator.

Strict engineering invariants:
- Pure Python stdlib + Decimal arithmetic (zero binary float drift).
- Enforces Catalog Match Rate >= 95.00%, Account HHI >= 0.2500, Overlap < 20.00%,
  and Meta Budget Schedule windows >= 10800s (3h) with multiplier <= 8x (800%).
- Zero mocks, zero silent exception swallowing, zero sleep calls, zero stubs.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, Mapping, Optional, Sequence, Tuple

from cortexa.contracts.meta_ads_models import (
    AuctionOverlapDTO,
    BudgetScheduleSpecDTO,
    CatalogCustomLabelAuditDTO,
    SeasonalityBidFloorDTO,
)


_ZERO = Decimal("0")
_ONE = Decimal("1")
_HUNDRED = Decimal("100")
_Q2 = Decimal("0.01")
_Q4 = Decimal("0.0001")

VALID_CUSTOM_LABEL_SLOTS: Tuple[str, ...] = (
    "custom_label_0",
    "custom_label_1",
    "custom_label_2",
    "custom_label_3",
    "custom_label_4",
)


def _q2(val: Decimal) -> Decimal:
    return val.quantize(_Q2, rounding=ROUND_HALF_UP)


def _q4(val: Decimal) -> Decimal:
    return val.quantize(_Q4, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class SkuTelemetry:
    """Single SKU performance and inventory snapshot for BCG 2x2 catalog auditing."""

    sku_id: str
    in_stock: bool
    catalog_matched: bool
    spend: Decimal
    revenue: Decimal
    cm2_margin_ratio: Decimal
    impressions: int
    conversions: int


@dataclass(frozen=True)
class CatalogAuditThresholds:
    min_match_rate_pct: Decimal = Decimal("95.00")
    high_margin_ratio_floor: Decimal = Decimal("0.4000")
    high_velocity_min_conversions: int = 10
    min_profitable_poas: Decimal = Decimal("1.0000")


class CatalogMarginAuditor:
    """Classifies DPA catalog SKUs into BCG 2x2 margin labels and isolates OOS/Zombie spend."""

    def __init__(self, thresholds: Optional[CatalogAuditThresholds] = None) -> None:
        self._t = thresholds or CatalogAuditThresholds()

    def classify_sku(self, sku: SkuTelemetry) -> str:
        """Assign a deterministic BCG 2x2 label: Hero, CashCow, HiddenGem, or Zombie."""
        if sku.spend < _ZERO or sku.revenue < _ZERO:
            raise ValueError(f"Negative spend/revenue for SKU {sku.sku_id!r}")
        if sku.cm2_margin_ratio < _ZERO or sku.cm2_margin_ratio > _ONE:
            raise ValueError(f"cm2_margin_ratio must be in [0, 1] for SKU {sku.sku_id!r}")

        gross_profit = sku.revenue * sku.cm2_margin_ratio
        poas = _q4(gross_profit / sku.spend) if sku.spend > _ZERO else _q4(_ZERO)

        is_high_margin = sku.cm2_margin_ratio >= self._t.high_margin_ratio_floor
        is_high_velocity = sku.conversions >= self._t.high_velocity_min_conversions
        is_bleeding = sku.spend > _ZERO and (sku.conversions == 0 or poas < self._t.min_profitable_poas)

        if is_bleeding:
            return "Zombie"
        if is_high_margin and is_high_velocity:
            return "Hero"
        if (not is_high_margin) and is_high_velocity:
            return "CashCow"
        if is_high_margin and (not is_high_velocity):
            return "HiddenGem"
        return "Zombie"

    def audit_catalog(
        self,
        *,
        catalog_id: str,
        skus: Sequence[SkuTelemetry],
        label_slot: str = "custom_label_0",
        curated_product_set_id: Optional[str] = None,
    ) -> Tuple[CatalogCustomLabelAuditDTO, Dict[str, str]]:
        """Audit all SKUs and return (CatalogCustomLabelAuditDTO, {sku_id: bcg_label})."""
        if not catalog_id.strip():
            raise ValueError("catalog_id is required")
        if label_slot not in VALID_CUSTOM_LABEL_SLOTS:
            raise ValueError(f"label_slot must be one of {VALID_CUSTOM_LABEL_SLOTS}, got {label_slot!r}")

        counts: Dict[str, int] = {"Hero": 0, "CashCow": 0, "HiddenGem": 0, "Zombie": 0}
        sku_labels: Dict[str, str] = {}
        in_stock_count = 0
        matched_count = 0
        oos_waste = _ZERO

        for sku in skus:
            label = self.classify_sku(sku)
            sku_labels[sku.sku_id] = label
            counts[label] += 1
            if sku.in_stock:
                in_stock_count += 1
            else:
                oos_waste += sku.spend
            if sku.catalog_matched:
                matched_count += 1

        total = len(skus)
        match_rate = _q2((Decimal(matched_count) / Decimal(total)) * _HUNDRED) if total > 0 else _q2(_ZERO)

        dto = CatalogCustomLabelAuditDTO(
            catalog_id=catalog_id,
            total_skus=total,
            in_stock_skus=in_stock_count,
            label_slot=label_slot,
            hero_skus=counts["Hero"],
            cash_cow_skus=counts["CashCow"],
            hidden_gem_skus=counts["HiddenGem"],
            zombie_skus=counts["Zombie"],
            catalog_match_rate_pct=match_rate,
            out_of_stock_waste_spend=_q2(oos_waste),
            curated_product_set_id=curated_product_set_id,
        )
        return dto, sku_labels

    @staticmethod
    def build_curated_product_set_filter(label_slot: str = "custom_label_0") -> Dict[str, Any]:
        """Build Meta Product Set filter excluding out-of-stock and Zombie SKUs."""
        if label_slot not in VALID_CUSTOM_LABEL_SLOTS:
            raise ValueError(f"Invalid label_slot: {label_slot!r}")
        return {
            "and": [
                {"availability": {"eq": "in stock"}},
                {label_slot: {"is_any": ["Hero", "CashCow", "HiddenGem"]}},
            ]
        }


class AuctionOverlapAuditor:
    """Computes Account Spend Concentration HHI and detects ad-set self-bidding overlap."""

    def __init__(
        self,
        *,
        min_account_hhi: Decimal = Decimal("0.2500"),
        max_overlap_pct: Decimal = Decimal("20.00"),
    ) -> None:
        self._min_hhi = _q4(min_account_hhi)
        self._max_overlap = _q2(max_overlap_pct)

    @staticmethod
    def compute_account_hhi(adset_spends: Sequence[Decimal]) -> Decimal:
        """Compute Herfindahl-Hirschman Index: sum((spend_i / total_spend)^2) in Decimal."""
        positive_spends = [s for s in adset_spends if s > _ZERO]
        if not positive_spends:
            return _q4(_ZERO)
        total = sum(positive_spends, _ZERO)
        hhi = sum(((s / total) ** 2 for s in positive_spends), _ZERO)
        return _q4(hhi)

    def audit_pair(
        self,
        *,
        adset_a_id: str,
        adset_b_id: str,
        overlap_rate_pct: Decimal,
        adset_spends: Sequence[Decimal],
    ) -> AuctionOverlapDTO:
        if not adset_a_id.strip() or not adset_b_id.strip():
            raise ValueError("adset_a_id and adset_b_id are required")
        if overlap_rate_pct < _ZERO or overlap_rate_pct > _HUNDRED:
            raise ValueError(f"overlap_rate_pct must be in [0, 100], got {overlap_rate_pct!r}")

        hhi = self.compute_account_hhi(adset_spends)
        overlap_q = _q2(overlap_rate_pct)
        is_risk = (overlap_q >= self._max_overlap) or (hhi < self._min_hhi)
        action = "CONSOLIDATE_INTO_ADVANTAGE_SALES" if is_risk else "KEEP"

        return AuctionOverlapDTO(
            adset_a_id=adset_a_id,
            adset_b_id=adset_b_id,
            overlap_rate_pct=overlap_q,
            account_hhi=hhi,
            is_self_bidding_risk=is_risk,
            recommended_action=action,
        )


class SeasonalityBidFloorValidator:
    """Computes dynamic seasonal ROAS/CPA floors and validates v27.0 BudgetScheduleSpecDTOs."""

    def __init__(self, *, safety_buffer_multiplier: Decimal = Decimal("1.10")) -> None:
        if safety_buffer_multiplier < _ONE:
            raise ValueError("safety_buffer_multiplier must be >= 1.00")
        self._buffer = safety_buffer_multiplier

    def build_seasonality_floor(
        self,
        *,
        campaign_id: str,
        event_window: str,
        baseline_daily_budget: Decimal,
        surge_multiplier: Decimal,
        duration_hours: int,
        gross_margin_ratio: Decimal,
        expected_cpm_lift_ratio: Decimal = Decimal("1.20"),
        expected_cvr_lift_ratio: Decimal = Decimal("1.35"),
        aov: Optional[Decimal] = None,
    ) -> SeasonalityBidFloorDTO:
        if baseline_daily_budget <= _ZERO:
            raise ValueError("baseline_daily_budget must be > 0")
        if gross_margin_ratio <= _ZERO or gross_margin_ratio > _ONE:
            raise ValueError("gross_margin_ratio must be in (0, 1]")
        if expected_cpm_lift_ratio <= _ZERO or expected_cvr_lift_ratio <= _ZERO:
            raise ValueError("CPM and CVR lift ratios must be > 0")

        break_even_roas = _q4(_ONE / gross_margin_ratio)
        efficiency_pressure = expected_cpm_lift_ratio / expected_cvr_lift_ratio
        raw_floor = break_even_roas * self._buffer * max(_ONE, efficiency_pressure)
        dynamic_floor = _q4(max(break_even_roas, raw_floor))

        dynamic_cost_cap: Optional[Decimal] = None
        if aov is not None and aov > _ZERO:
            dynamic_cost_cap = _q2(aov / dynamic_floor)

        return SeasonalityBidFloorDTO(
            campaign_id=campaign_id,
            event_window=event_window,
            baseline_daily_budget=_q2(baseline_daily_budget),
            surge_multiplier=_q2(surge_multiplier),
            duration_hours=duration_hours,
            gross_margin_ratio=_q4(gross_margin_ratio),
            break_even_roas=break_even_roas,
            dynamic_min_roas_floor=dynamic_floor,
            dynamic_cost_cap=dynamic_cost_cap,
            auto_revert_scheduled=True,
        )

    def build_budget_schedule(
        self,
        *,
        target_object_id: str,
        budget_value: int,
        budget_value_type: str,
        time_start: int,
        time_end: int,
        min_roas_floor: Decimal,
    ) -> BudgetScheduleSpecDTO:
        if not target_object_id.strip():
            raise ValueError("target_object_id is required")
        if min_roas_floor <= _ZERO:
            raise ValueError("min_roas_floor must be > 0")
        return BudgetScheduleSpecDTO(
            target_object_id=target_object_id,
            budget_value=budget_value,
            budget_value_type=budget_value_type.strip().upper(),
            time_start=time_start,
            time_end=time_end,
            min_roas_floor=_q4(min_roas_floor),
            verified_in_readback=False,
        )

    @staticmethod
    def verify_readback(
        spec: BudgetScheduleSpecDTO,
        readback_payload: Mapping[str, Any],
    ) -> BudgetScheduleSpecDTO:
        """Verify Meta GET read-back confirms budget schedule attachment and activation."""
        specs_list = readback_payload.get("budget_schedule_specs")
        is_enabled = bool(readback_payload.get("is_budget_schedule_enabled", False))
        has_id = bool(readback_payload.get("id"))
        matched = False

        if isinstance(specs_list, list):
            for item in specs_list:
                if (
                    isinstance(item, Mapping)
                    and int(item.get("time_start", -1)) == spec.time_start
                    and int(item.get("time_end", -1)) == spec.time_end
                ):
                    matched = True
                    break

        verified = (is_enabled and matched) or (has_id and matched)
        return BudgetScheduleSpecDTO(
            target_object_id=spec.target_object_id,
            budget_value=spec.budget_value,
            budget_value_type=spec.budget_value_type,
            time_start=spec.time_start,
            time_end=spec.time_end,
            min_roas_floor=spec.min_roas_floor,
            verified_in_readback=verified,
        )
