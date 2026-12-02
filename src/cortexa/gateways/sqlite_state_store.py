"""SQLite-backed state store for Meta Hospital Phase 1->2 diagnoses and 48h CAPI dedup."""

from __future__ import annotations

import json
import sqlite3
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, Mapping, Optional, Protocol

from cortexa.contracts.meta_ads_models import (
    AuctionOverlapDTO,
    CatalogCustomLabelAuditDTO,
    CreativeMetricsDTO,
    CreativeVerdict,
    FiveGateVerdictDTO,
    GateVerdict,
    HospitalDiagnosisDTO,
    NcacSignificanceDTO,
    SignificanceVerdict,
    TreatmentActionDTO,
    TreatmentActionType,
    TreatmentTier,
    UnitEconomicsDTO,
)


def _d(val: Any) -> Decimal:
    return Decimal(str(val))


def diagnosis_from_dict(data: Mapping[str, Any]) -> HospitalDiagnosisDTO:
    """Reconstruct a frozen HospitalDiagnosisDTO from its JSON-serialized dict."""
    ue_raw = data["unit_economics"]
    unit_economics = UnitEconomicsDTO(
        spend=_d(ue_raw["spend"]),
        revenue=_d(ue_raw["revenue"]),
        orders=int(ue_raw["orders"]),
        aov=_d(ue_raw["aov"]),
        cogs_per_order=_d(ue_raw["cogs_per_order"]),
        shipping_and_fees_per_order=_d(ue_raw["shipping_and_fees_per_order"]),
        cm1_per_order=_d(ue_raw["cm1_per_order"]),
        cm2_per_order=_d(ue_raw["cm2_per_order"]),
        gross_margin_ratio=_d(ue_raw["gross_margin_ratio"]),
        mer=_d(ue_raw["mer"]),
        break_even_roas=_d(ue_raw["break_even_roas"]),
        break_even_cpa=_d(ue_raw["break_even_cpa"]),
        poas=_d(ue_raw["poas"]),
    )

    creative_audits = tuple(
        CreativeMetricsDTO(
            ad_id=str(c["ad_id"]),
            ad_name=str(c["ad_name"]),
            impressions=int(c["impressions"]),
            video_3s_views=int(c["video_3s_views"]),
            thruplay_views=int(c["thruplay_views"]),
            link_clicks=int(c["link_clicks"]),
            spend=_d(c["spend"]),
            frequency_7d=_d(c["frequency_7d"]),
            thumbstop_rate_pct=_d(c["thumbstop_rate_pct"]),
            hook_rate_pct=_d(c["hook_rate_pct"]),
            hold_rate_pct=_d(c["hold_rate_pct"]),
            ctr_pct=_d(c["ctr_pct"]),
            cfs_score=_d(c["cfs_score"]),
            verdict=CreativeVerdict(str(c["verdict"])),
        )
        for c in (data.get("creative_audits") or ())
    )

    ncac_audits = tuple(
        NcacSignificanceDTO(
            campaign_id=str(n["campaign_id"]),
            total_spend=_d(n["total_spend"]),
            new_customer_orders=int(n["new_customer_orders"]),
            returning_customer_orders=int(n["returning_customer_orders"]),
            new_customer_revenue=_d(n["new_customer_revenue"]),
            returning_customer_revenue=_d(n["returning_customer_revenue"]),
            ncac=_d(n["ncac"]) if n.get("ncac") is not None else None,
            n_roas=_d(n["n_roas"]),
            blended_roas=_d(n["blended_roas"]),
            returning_cannibalization_pct=_d(n["returning_cannibalization_pct"]),
            control_conversions=int(n["control_conversions"]),
            control_trials=int(n["control_trials"]),
            variant_conversions=int(n["variant_conversions"]),
            variant_trials=int(n["variant_trials"]),
            z_score=_d(n["z_score"]),
            p_value=_d(n["p_value"]),
            alpha=_d(n["alpha"]),
            min_conversions_met=bool(n["min_conversions_met"]),
            is_statistically_significant=bool(n["is_statistically_significant"]),
            verdict=SignificanceVerdict(str(n["verdict"])),
        )
        for n in (data.get("ncac_audits") or ())
    )

    catalog_audits = tuple(
        CatalogCustomLabelAuditDTO(
            catalog_id=str(cat["catalog_id"]),
            total_skus=int(cat["total_skus"]),
            in_stock_skus=int(cat["in_stock_skus"]),
            label_slot=str(cat["label_slot"]),
            hero_skus=int(cat["hero_skus"]),
            cash_cow_skus=int(cat["cash_cow_skus"]),
            hidden_gem_skus=int(cat["hidden_gem_skus"]),
            zombie_skus=int(cat["zombie_skus"]),
            catalog_match_rate_pct=_d(cat["catalog_match_rate_pct"]),
            out_of_stock_waste_spend=_d(cat["out_of_stock_waste_spend"]),
            curated_product_set_id=cat.get("curated_product_set_id"),
        )
        for cat in (data.get("catalog_audits") or ())
    )

    overlap_audits = tuple(
        AuctionOverlapDTO(
            adset_a_id=str(o["adset_a_id"]),
            adset_b_id=str(o["adset_b_id"]),
            overlap_rate_pct=_d(o["overlap_rate_pct"]),
            account_hhi=_d(o["account_hhi"]),
            is_self_bidding_risk=bool(o["is_self_bidding_risk"]),
            recommended_action=str(o["recommended_action"]),
        )
        for o in (data.get("overlap_audits") or ())
    )

    queued_treatments = tuple(
        TreatmentActionDTO(
            action_id=str(t["action_id"]),
            action_type=TreatmentActionType(str(t["action_type"])),
            tier=TreatmentTier(str(t["tier"])),
            target_id=str(t["target_id"]),
            summary=str(t["summary"]),
            parameters=dict(t.get("parameters") or {}),
            default_status=str(t.get("default_status", "PAUSED")),
            requires_hitl_approval=bool(t.get("requires_hitl_approval", True)),
        )
        for t in (data.get("queued_treatments") or ())
    )

    fg_raw = data.get("five_gate_preview")
    five_gate_preview = (
        FiveGateVerdictDTO(
            verdict=GateVerdict(str(fg_raw["verdict"])),
            tier=TreatmentTier(str(fg_raw["tier"])),
            failed_gates=tuple(str(x) for x in (fg_raw.get("failed_gates") or ())),
            bypassed_gates=tuple(str(x) for x in (fg_raw.get("bypassed_gates") or ())),
            remediation_hints=tuple(str(x) for x in (fg_raw.get("remediation_hints") or ())),
        )
        if fg_raw is not None
        else None
    )

    return HospitalDiagnosisDTO(
        ad_account_id=str(data["ad_account_id"]),
        generated_at_epoch=int(data["generated_at_epoch"]),
        unit_economics=unit_economics,
        emq_score=_d(data["emq_score"]),
        dedup_rate_pct=_d(data["dedup_rate_pct"]),
        cfs_score=_d(data["cfs_score"]),
        max_buc_pct=_d(data["max_buc_pct"]),
        creative_audits=creative_audits,
        ncac_audits=ncac_audits,
        catalog_audits=catalog_audits,
        overlap_audits=overlap_audits,
        queued_treatments=queued_treatments,
        five_gate_preview=five_gate_preview,
    )


class StateStoreProtocol(Protocol):
    """Persistence contract for Meta Hospital diagnoses and 48h CAPI dedup keys."""

    def save_diagnosis(self, ad_account_id: str, diagnosis: HospitalDiagnosisDTO) -> None: ...

    def load_diagnosis(self, ad_account_id: str) -> Optional[HospitalDiagnosisDTO]: ...

    def is_event_seen(
        self,
        pixel_id: str,
        event_name: str,
        event_id: str,
        now_ts: int,
        ttl_seconds: int,
    ) -> bool: ...

    def mark_event_seen(
        self,
        pixel_id: str,
        event_name: str,
        event_id: str,
        event_time: int,
    ) -> None: ...

    def evict_expired_events(self, now_ts: int, ttl_seconds: int) -> int: ...


class SqliteStateStore:
    """Durable SQLite StateStoreProtocol implementation (supports :memory: and file DBs)."""

    def __init__(self, db_path: str = ":memory:") -> None:
        self._db_path = db_path
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._init_schema()

    def _init_schema(self) -> None:
        with self._conn:
            if self._db_path != ":memory:":
                self._conn.execute("PRAGMA journal_mode=WAL;")
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS diagnoses (
                    ad_account_id TEXT PRIMARY KEY,
                    payload_json TEXT NOT NULL,
                    updated_at INTEGER NOT NULL
                )
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS capi_seen_events (
                    pixel_id TEXT NOT NULL,
                    event_name TEXT NOT NULL,
                    event_id TEXT NOT NULL,
                    event_time INTEGER NOT NULL,
                    PRIMARY KEY (pixel_id, event_name, event_id)
                )
                """
            )

    def save_diagnosis(self, ad_account_id: str, diagnosis: HospitalDiagnosisDTO) -> None:
        payload_json = json.dumps(diagnosis.to_dict(), ensure_ascii=False)
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO diagnoses (ad_account_id, payload_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(ad_account_id) DO UPDATE SET
                    payload_json = excluded.payload_json,
                    updated_at = excluded.updated_at
                """,
                (ad_account_id, payload_json, diagnosis.generated_at_epoch),
            )

    def load_diagnosis(self, ad_account_id: str) -> Optional[HospitalDiagnosisDTO]:
        row = self._conn.execute(
            "SELECT payload_json FROM diagnoses WHERE ad_account_id = ?",
            (ad_account_id,),
        ).fetchone()
        if row is None:
            return None
        return diagnosis_from_dict(json.loads(row[0]))

    def is_event_seen(
        self,
        pixel_id: str,
        event_name: str,
        event_id: str,
        now_ts: int,
        ttl_seconds: int,
    ) -> bool:
        cutoff = now_ts - ttl_seconds
        row = self._conn.execute(
            """
            SELECT event_time FROM capi_seen_events
            WHERE pixel_id = ? AND event_name = ? AND event_id = ?
            """,
            (pixel_id, event_name, event_id),
        ).fetchone()
        if row is None:
            return False
        return int(row[0]) >= cutoff

    def mark_event_seen(
        self,
        pixel_id: str,
        event_name: str,
        event_id: str,
        event_time: int,
    ) -> None:
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO capi_seen_events (pixel_id, event_name, event_id, event_time)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(pixel_id, event_name, event_id) DO UPDATE SET
                    event_time = excluded.event_time
                """,
                (pixel_id, event_name, event_id, int(event_time)),
            )

    def evict_expired_events(self, now_ts: int, ttl_seconds: int) -> int:
        cutoff = now_ts - ttl_seconds
        with self._conn:
            cur = self._conn.execute(
                "DELETE FROM capi_seen_events WHERE event_time < ?",
                (cutoff,),
            )
            return int(cur.rowcount or 0)

    def close(self) -> None:
        self._conn.close()
