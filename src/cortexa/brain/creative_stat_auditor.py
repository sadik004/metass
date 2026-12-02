# File: E:\Cortexa\src\cortexa\brain\creative_stat_auditor.py
"""L1 Creative Health (Hook/Hold/Thumbstop + CFS), NCAC Split & 2-Proportion Z-Test Auditor.

Strict engineering invariants:
- Pure Python stdlib + Decimal arithmetic (zero binary float drift on money/ROAS/CPA).
- Exact two-tailed 2-proportion Z-test via math.erfc with >= 50 conversions/arm learning gate.
- Zero mocks, zero silent exception swallowing, zero sleep calls, zero stubs.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import math
from typing import Any, Mapping, Optional, Sequence

from cortexa.contracts.meta_ads_models import (
    CreativeMetricsDTO,
    CreativeVerdict,
    NcacSignificanceDTO,
    SignificanceVerdict,
    UnitEconomicsDTO,
)


_ZERO = Decimal("0")
_ONE = Decimal("1")
_HUNDRED = Decimal("100")
_Q2 = Decimal("0.01")
_Q4 = Decimal("0.0001")
_SQRT_2 = math.sqrt(2.0)


def _q2(val: Decimal) -> Decimal:
    return val.quantize(_Q2, rounding=ROUND_HALF_UP)


def _q4(val: Decimal) -> Decimal:
    return val.quantize(_Q4, rounding=ROUND_HALF_UP)


def _safe_decimal(raw: Any, default: Decimal = _ZERO) -> Decimal:
    if raw is None or isinstance(raw, bool):
        return default
    if isinstance(raw, Decimal):
        if not raw.is_finite():
            raise ValueError(f"Non-finite Decimal value: {raw!r}")
        return raw
    cleaned = str(raw).strip().replace("$", "").replace(",", "").replace("%", "")
    if not cleaned:
        return default
    try:
        dec = Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError(f"Invalid Decimal value: {raw!r}") from exc
    if not dec.is_finite():
        raise ValueError(f"Non-finite Decimal value: {raw!r}")
    return dec


def _extract_action_int(actions: Sequence[Mapping[str, Any]], action_type: str) -> int:
    """Extract an integer count for a specific action_type from Meta Insights actions arrays."""
    for entry in actions:
        if str(entry.get("action_type", "")).strip() == action_type:
            return int(_safe_decimal(entry.get("value", 0)).to_integral_value(rounding=ROUND_HALF_UP))
    return 0


def compute_unit_economics(
    *,
    spend: Decimal,
    revenue: Decimal,
    orders: int,
    cogs_per_order: Decimal,
    shipping_and_fees_per_order: Decimal = _ZERO,
) -> UnitEconomicsDTO:
    """Compute exact Decimal CM1, CM2, gross margin ratio, MER, break-even ROAS/CPA, and POAS."""
    if spend < _ZERO or revenue < _ZERO or orders < 0:
        raise ValueError("spend, revenue, and orders must be non-negative")
    if cogs_per_order < _ZERO or shipping_and_fees_per_order < _ZERO:
        raise ValueError("cogs_per_order and shipping_and_fees_per_order must be non-negative")

    aov = _q2(revenue / Decimal(orders)) if orders > 0 else _q2(_ZERO)
    cm1 = _q2(aov - cogs_per_order) if orders > 0 else _q2(_ZERO)
    cm2 = _q2(cm1 - shipping_and_fees_per_order) if orders > 0 else _q2(_ZERO)

    gross_margin_ratio = _q4(cm2 / aov) if aov > _ZERO else _q4(_ZERO)
    mer = _q4(revenue / spend) if spend > _ZERO else _q4(_ZERO)
    break_even_roas = _q4(_ONE / gross_margin_ratio) if gross_margin_ratio > _ZERO else _q4(_ZERO)
    break_even_cpa = _q2(cm2) if cm2 > _ZERO else _q2(_ZERO)

    total_cm2 = cm2 * Decimal(orders)
    poas = _q4(total_cm2 / spend) if spend > _ZERO else _q4(_ZERO)

    return UnitEconomicsDTO(
        spend=_q2(spend),
        revenue=_q2(revenue),
        orders=orders,
        aov=aov,
        cogs_per_order=_q2(cogs_per_order),
        shipping_and_fees_per_order=_q2(shipping_and_fees_per_order),
        cm1_per_order=cm1,
        cm2_per_order=cm2,
        gross_margin_ratio=gross_margin_ratio,
        mer=mer,
        break_even_roas=break_even_roas,
        break_even_cpa=break_even_cpa,
        poas=poas,
    )


@dataclass(frozen=True)
class CreativeThresholds:
    min_cfs_score: Decimal = Decimal("2.00")
    min_hook_rate_pct: Decimal = Decimal("25.00")
    min_hold_rate_pct: Decimal = Decimal("15.00")
    prospecting_fatigue_freq: Decimal = Decimal("3.00")
    retargeting_fatigue_freq: Decimal = Decimal("6.00")
    low_ctr_pct: Decimal = Decimal("1.00")
    ctr_drop_fatigue_pct: Decimal = Decimal("20.00")


class CreativeHealthAuditor:
    """Evaluates Meta video/static ad creative health (Thumbstop, Hook, Hold, CTR, Fatigue, CFS)."""

    def __init__(self, thresholds: Optional[CreativeThresholds] = None) -> None:
        self._t = thresholds or CreativeThresholds()

    def audit_creative(
        self,
        *,
        ad_id: str,
        ad_name: str,
        impressions: int,
        video_3s_views: int,
        thruplay_views: int,
        link_clicks: int,
        spend: Decimal,
        frequency_7d: Decimal,
        cfs_score: Decimal,
        is_retargeting: bool = False,
        prior_ctr_pct: Optional[Decimal] = None,
    ) -> CreativeMetricsDTO:
        if impressions < 0 or video_3s_views < 0 or thruplay_views < 0 or link_clicks < 0:
            raise ValueError("Count metrics (impressions, views, clicks) must be non-negative")
        if spend < _ZERO or frequency_7d < _ZERO or cfs_score < _ZERO:
            raise ValueError("spend, frequency_7d, and cfs_score must be non-negative")

        imp_dec = Decimal(impressions)
        v3_dec = Decimal(video_3s_views)
        tp_dec = Decimal(thruplay_views)
        clk_dec = Decimal(link_clicks)

        thumbstop_rate = _q2((v3_dec / imp_dec) * _HUNDRED) if impressions > 0 else _q2(_ZERO)
        hook_rate = thumbstop_rate
        hold_rate = _q2((tp_dec / v3_dec) * _HUNDRED) if video_3s_views > 0 else _q2(_ZERO)
        ctr_pct = _q2((clk_dec / imp_dec) * _HUNDRED) if impressions > 0 else _q2(_ZERO)

        freq_limit = (
            self._t.retargeting_fatigue_freq if is_retargeting else self._t.prospecting_fatigue_freq
        )
        ctr_dropped = False
        if prior_ctr_pct is not None and prior_ctr_pct > _ZERO:
            drop_pct = ((prior_ctr_pct - ctr_pct) / prior_ctr_pct) * _HUNDRED
            ctr_dropped = drop_pct > self._t.ctr_drop_fatigue_pct

        is_fatigued = frequency_7d > freq_limit and (ctr_pct < self._t.low_ctr_pct or ctr_dropped)

        if cfs_score < self._t.min_cfs_score:
            verdict = CreativeVerdict.CFS_RISK
        elif is_fatigued:
            verdict = CreativeVerdict.FATIGUED
        elif thumbstop_rate < self._t.min_hook_rate_pct:
            verdict = CreativeVerdict.HOOK_WEAK
        elif hold_rate < self._t.min_hold_rate_pct:
            verdict = CreativeVerdict.HOLD_WEAK
        else:
            verdict = CreativeVerdict.WINNER

        return CreativeMetricsDTO(
            ad_id=ad_id,
            ad_name=ad_name,
            impressions=impressions,
            video_3s_views=video_3s_views,
            thruplay_views=thruplay_views,
            link_clicks=link_clicks,
            spend=_q2(spend),
            frequency_7d=_q2(frequency_7d),
            thumbstop_rate_pct=thumbstop_rate,
            hook_rate_pct=hook_rate,
            hold_rate_pct=hold_rate,
            ctr_pct=ctr_pct,
            cfs_score=_q2(cfs_score),
            verdict=verdict,
        )

    def audit_from_insights_row(
        self,
        row: Mapping[str, Any],
        *,
        cfs_score: Decimal,
        is_retargeting: bool = False,
        prior_ctr_pct: Optional[Decimal] = None,
    ) -> CreativeMetricsDTO:
        """Parse a Meta Graph API v27.0 /{ad_id}/insights JSON row into CreativeMetricsDTO."""
        actions = row.get("actions") or ()
        thruplay_actions = row.get("video_thruplay_watched_actions") or row.get("video_thru_play_actions") or ()

        return self.audit_creative(
            ad_id=str(row.get("ad_id", "")),
            ad_name=str(row.get("ad_name", "")),
            impressions=int(_safe_decimal(row.get("impressions", 0)).to_integral_value(rounding=ROUND_HALF_UP)),
            video_3s_views=_extract_action_int(actions, "video_view"),
            thruplay_views=_extract_action_int(thruplay_actions, "video_view"),
            link_clicks=_extract_action_int(actions, "link_click"),
            spend=_safe_decimal(row.get("spend", "0")),
            frequency_7d=_safe_decimal(row.get("frequency", "0")),
            cfs_score=cfs_score,
            is_retargeting=is_retargeting,
            prior_ctr_pct=prior_ctr_pct,
        )


class NcacSignificanceAuditor:
    """Computes New-vs-Returning NCAC/N-ROAS split and 2-proportion Z-test significance gate."""

    def __init__(
        self,
        *,
        alpha: Decimal = Decimal("0.0500"),
        min_conversions_per_arm: int = 50,
    ) -> None:
        if alpha <= _ZERO or alpha >= _ONE:
            raise ValueError(f"alpha must be in (0, 1), got {alpha!r}")
        if min_conversions_per_arm <= 0:
            raise ValueError("min_conversions_per_arm must be > 0")
        self._alpha = _q4(alpha)
        self._min_conversions = min_conversions_per_arm

    def audit_campaign(
        self,
        *,
        campaign_id: str,
        total_spend: Decimal,
        new_customer_orders: int,
        returning_customer_orders: int,
        new_customer_revenue: Decimal,
        returning_customer_revenue: Decimal,
        control_conversions: int,
        control_trials: int,
        variant_conversions: int,
        variant_trials: int,
    ) -> NcacSignificanceDTO:
        if total_spend < _ZERO or new_customer_revenue < _ZERO or returning_customer_revenue < _ZERO:
            raise ValueError("Spend and revenue values must be non-negative")
        if new_customer_orders < 0 or returning_customer_orders < 0:
            raise ValueError("Order counts must be non-negative")
        if control_trials < 0 or variant_trials < 0 or control_conversions < 0 or variant_conversions < 0:
            raise ValueError("Experiment trials and conversions must be non-negative")
        if control_conversions > control_trials or variant_conversions > variant_trials:
            raise ValueError("Conversions cannot exceed trials in either arm")

        total_orders = new_customer_orders + returning_customer_orders
        total_revenue = new_customer_revenue + returning_customer_revenue

        ncac = _q2(total_spend / Decimal(new_customer_orders)) if new_customer_orders > 0 else None
        n_roas = _q4(new_customer_revenue / total_spend) if total_spend > _ZERO else _q4(_ZERO)
        blended_roas = _q4(total_revenue / total_spend) if total_spend > _ZERO else _q4(_ZERO)
        cannibalization_pct = (
            _q2((Decimal(returning_customer_orders) / Decimal(total_orders)) * _HUNDRED)
            if total_orders > 0
            else _q2(_ZERO)
        )

        # Two-tailed 2-proportion Z-test via math.erfc
        z_dec = _q4(_ZERO)
        p_dec = _q4(_ONE)
        if control_trials > 0 and variant_trials > 0:
            p1 = control_conversions / control_trials
            p2 = variant_conversions / variant_trials
            p_pool = (control_conversions + variant_conversions) / (control_trials + variant_trials)
            variance = p_pool * (1.0 - p_pool) * ((1.0 / control_trials) + (1.0 / variant_trials))
            if variance > 0.0:
                z_float = (p2 - p1) / math.sqrt(variance)
                p_float = math.erfc(abs(z_float) / _SQRT_2)
                z_dec = _q4(Decimal(f"{z_float:.8f}"))
                p_dec = _q4(Decimal(f"{p_float:.8f}"))

        min_conv_met = (
            control_conversions >= self._min_conversions
            and variant_conversions >= self._min_conversions
        )
        is_sig = min_conv_met and (p_dec < self._alpha)

        if not is_sig:
            verdict = SignificanceVerdict.UNDERPOWERED_WAIT
        elif z_dec > _ZERO:
            verdict = SignificanceVerdict.SIGNIFICANT_WINNER
        else:
            verdict = SignificanceVerdict.SIGNIFICANT_LOSER

        return NcacSignificanceDTO(
            campaign_id=campaign_id,
            total_spend=_q2(total_spend),
            new_customer_orders=new_customer_orders,
            returning_customer_orders=returning_customer_orders,
            new_customer_revenue=_q2(new_customer_revenue),
            returning_customer_revenue=_q2(returning_customer_revenue),
            ncac=ncac,
            n_roas=n_roas,
            blended_roas=blended_roas,
            returning_cannibalization_pct=cannibalization_pct,
            control_conversions=control_conversions,
            control_trials=control_trials,
            variant_conversions=variant_conversions,
            variant_trials=variant_trials,
            z_score=z_dec,
            p_value=p_dec,
            alpha=self._alpha,
            min_conversions_met=min_conv_met,
            is_statistically_significant=is_sig,
            verdict=verdict,
        )
