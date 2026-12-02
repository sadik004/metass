# File: E:\Cortexa\src\cortexa\brain\metas_crystallizer.py
"""L1 Self-Learning Crystallizer for Cortexa 'metas' (.aci/skills.db + SKILL.md + METAS_MEMORY.md).

Strict engineering invariants (arch_gate.py compliant):
- Python stdlib (sqlite3, pathlib, json, re, datetime) + cortexa.contracts ONLY.
- 100% parameterized SQL (? placeholders) matching Cortexa's .aci/skills.db schema.
- Sanitizes credentials/tokens via SanitizedLogFormatter and generalizes client IDs before saving.
- Zero unittest.mock, zero time.sleep, zero silent except: pass, zero placeholder stubs.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sqlite3
from typing import Any, Dict, List, Optional, Tuple

from cortexa.contracts.meta_ads_models import (
    HospitalDiagnosisDTO,
    TreatmentActionDTO,
    _SerializableDTO,
)
from cortexa.contracts.sanitized_logger import SanitizedLogFormatter


_SANITIZER = SanitizedLogFormatter(tag_mode=True)
_KEBAB_RE = re.compile(r"[^a-z0-9]+")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _to_kebab_name(raw: str) -> str:
    slug = _KEBAB_RE.sub("-", raw.strip().lower()).strip("-")
    if not slug:
        raise ValueError(f"Cannot derive valid kebab-case skill name from {raw!r}")
    return slug[:64].strip("-")


def _generalize_text(text: str, *, ad_account_id: str, target_id: str) -> str:
    cleaned = _SANITIZER.sanitize_message(text)
    if ad_account_id.strip():
        cleaned = cleaned.replace(ad_account_id.strip(), "<AD_ACCOUNT_ID>")
    if target_id.strip():
        cleaned = cleaned.replace(target_id.strip(), "<TARGET_ID>")
    return cleaned


def _atomic_write(target: Path, content: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target.with_name(f".{target.name}.{os.getpid()}.tmp")
    tmp_path.write_text(content, encoding="utf-8")
    tmp_path.replace(target)


@dataclass(frozen=True)
class CrystallizationReceiptDTO(_SerializableDTO):
    skill_name: str
    ticket_id: str
    succeeded: bool
    l_eval: int
    db_row_id: int
    recorded_table: str  # "skills" | "anti_patterns"
    skill_md_path: Optional[str]
    memory_log_path: str
    created_at: str


class MetasSelfLearningCrystallizer:
    """Persists solved Meta Hospital workflows into .aci/skills.db, SKILL.md, and METAS_MEMORY.md."""

    def __init__(
        self,
        workspace_root: str | Path,
        *,
        skills_db_path: Optional[str | Path] = None,
        skills_dir: Optional[str | Path] = None,
        memory_file: Optional[str | Path] = None,
    ) -> None:
        self._root = Path(workspace_root).resolve()
        self._db_path = (
            Path(skills_db_path).resolve()
            if skills_db_path is not None
            else (self._root / ".aci" / "skills.db")
        )
        self._skills_dir = (
            Path(skills_dir).resolve()
            if skills_dir is not None
            else (self._root / ".agents" / "skills")
        )
        self._memory_file = (
            Path(memory_file).resolve()
            if memory_file is not None
            else (self._root / "METAS_MEMORY.md")
        )
        self._init_db()

    def _init_db(self) -> None:
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(str(self._db_path)) as conn:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS skills (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    namespace TEXT NOT NULL,
                    ticket_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    domain_template TEXT NOT NULL,
                    target_template TEXT NOT NULL,
                    workflow_json TEXT NOT NULL,
                    l_eval INTEGER NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS anti_patterns (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    domain TEXT NOT NULL,
                    trigger_pattern TEXT NOT NULL,
                    rule_text TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS skill_metrics (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    skill_name TEXT NOT NULL,
                    outcome TEXT NOT NULL,
                    token_cost INTEGER NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def generate_skill_markdown(
        self,
        *,
        skill_name: str,
        diagnosis: HospitalDiagnosisDTO,
        treatment: TreatmentActionDTO,
        steps: Tuple[str, ...],
        gotchas: Tuple[str, ...],
    ) -> Path:
        """Write an Agent Skills open-standard SKILL.md under .agents/skills/<skill-name>/."""
        kebab = _to_kebab_name(skill_name)
        safe_summary = _generalize_text(
            treatment.summary,
            ad_account_id=diagnosis.ad_account_id,
            target_id=treatment.target_id,
        )
        description = (
            f"Execute {treatment.action_type.value} ({treatment.tier.value}) for Meta Hospital workflows. "
            f"Use when resolving {safe_summary}."
        )[:500]

        step_lines = "\n".join(f"{idx}. {step}" for idx, step in enumerate(steps, start=1))
        gotcha_lines = "\n".join(f"- {item}" for item in gotchas)

        md_body = (
            "---\n"
            f"name: {kebab}\n"
            f"description: {description}\n"
            "---\n"
            f"# {kebab}\n\n"
            f"Reusable Meta Hospital treatment playbook crystallized from verified execution "
            f"({treatment.tier.value} / {treatment.action_type.value}).\n\n"
            "## When to Use\n\n"
            f"- Triggered during Phase 2 treatment for `{treatment.action_type.value}`.\n"
            f"- Account baseline benchmarks: MER >= {diagnosis.unit_economics.break_even_roas}, "
            f"EMQ >= 8.50, Dedup >= 95.00%, CFS >= 2.00.\n\n"
            "## Steps\n\n"
            f"{step_lines}\n\n"
            "## Gotchas\n\n"
            f"{gotcha_lines}\n"
        )
        out_path = self._skills_dir / kebab / "SKILL.md"
        _atomic_write(out_path, md_body)
        return out_path

    def append_memory_log(
        self,
        *,
        timestamp: str,
        ticket_id: str,
        skill_name: str,
        diagnosis: HospitalDiagnosisDTO,
        treatment: TreatmentActionDTO,
        succeeded: bool,
        failure_reason: Optional[str] = None,
    ) -> Path:
        """Append a sanitized, structured audit entry to METAS_MEMORY.md."""
        self._memory_file.parent.mkdir(parents=True, exist_ok=True)
        if not self._memory_file.is_file():
            self._memory_file.write_text("# METAS Persistent Memory Ledger\n\n", encoding="utf-8")

        safe_summary = _generalize_text(
            treatment.summary,
            ad_account_id=diagnosis.ad_account_id,
            target_id=treatment.target_id,
        )
        status_label = "SOLVED_SKILL" if succeeded else "ANTI_PATTERN"
        lines: List[str] = [
            f"## [{timestamp}] {status_label} - `{skill_name}` ({ticket_id})",
            f"- **Tier / Action:** `{treatment.tier.value}` / `{treatment.action_type.value}`",
            f"- **Summary:** {safe_summary}",
            (
                f"- **Account Telemetry:** MER={diagnosis.unit_economics.mer}, "
                f"Break-Even ROAS={diagnosis.unit_economics.break_even_roas}, "
                f"EMQ={diagnosis.emq_score}, Dedup={diagnosis.dedup_rate_pct}%, "
                f"CFS={diagnosis.cfs_score}, BUC={diagnosis.max_buc_pct}%"
            ),
        ]
        if failure_reason:
            safe_err = _generalize_text(
                failure_reason,
                ad_account_id=diagnosis.ad_account_id,
                target_id=treatment.target_id,
            )
            lines.append(f"- **Failure / Guardrail Lesson:** {safe_err}")
        lines.append("")

        with self._memory_file.open("a", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        return self._memory_file

    def crystallize_outcome(
        self,
        *,
        diagnosis: HospitalDiagnosisDTO,
        treatment: TreatmentActionDTO,
        succeeded: bool,
        ticket_id: str,
        skill_name: str,
        failure_reason: Optional[str] = None,
        token_cost: int = 0,
        l_eval: int = 1,
    ) -> CrystallizationReceiptDTO:
        """Record a verified Phase 2 outcome into .aci/skills.db, SKILL.md, and METAS_MEMORY.md."""
        kebab = _to_kebab_name(skill_name)
        now_iso = _utc_now_iso()
        safe_summary = _generalize_text(
            treatment.summary,
            ad_account_id=diagnosis.ad_account_id,
            target_id=treatment.target_id,
        )

        steps: Tuple[str, ...] = (
            f"Run meta_hospital_diagnose to verify unit economics (MER vs Break-Even {diagnosis.unit_economics.break_even_roas}) and signal health.",
            f"Validate {treatment.tier.value} through FiveGateIntegrityVerifier (BUC < 75%, zero prod test_event_code, zero 7d_view/28d_view).",
            f"Execute {treatment.action_type.value} via meta_hospital_treat with default status='PAUSED' and HITL confirmation.",
            "Verify read-back state from Meta Marketing API v27.0 and confirm zero orphaned objects.",
        )
        gotchas: Tuple[str, ...] = (
            "Never bypass the 5-Gate Fail-Closed Integrity Verifier on Tier 3 live spend scaling.",
            "Always preserve case sensitivity on fbclid when building _fbc and never hash fbc/fbp/IP/UA.",
            "Respect the 30-second per-object edit spacing and 24-hour bid/budget cooldown lock.",
        )

        skill_md_path: Optional[Path] = None
        row_id = 0
        recorded_table = "skills" if succeeded else "anti_patterns"

        with sqlite3.connect(str(self._db_path)) as conn:
            if succeeded:
                workflow_payload = json.dumps(
                    {
                        "action_type": treatment.action_type.value,
                        "tier": treatment.tier.value,
                        "default_status": treatment.default_status,
                        "steps": list(steps),
                    },
                    ensure_ascii=False,
                )
                cur = conn.execute(
                    """
                    INSERT INTO skills (
                        namespace, ticket_id, name, domain_template,
                        target_template, workflow_json, l_eval, created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        "metas",
                        ticket_id.strip(),
                        kebab,
                        "meta_ads_hospital",
                        treatment.action_type.value,
                        workflow_payload,
                        int(l_eval),
                        now_iso,
                    ),
                )
                row_id = int(cur.lastrowid or 0)
            else:
                safe_rule = _generalize_text(
                    failure_reason or f"Avoid repeating failed {treatment.action_type.value}: {safe_summary}",
                    ad_account_id=diagnosis.ad_account_id,
                    target_id=treatment.target_id,
                )
                cur = conn.execute(
                    """
                    INSERT INTO anti_patterns (domain, trigger_pattern, rule_text, created_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        "meta_ads_hospital",
                        f"{treatment.tier.value}:{treatment.action_type.value}",
                        safe_rule,
                        now_iso,
                    ),
                )
                row_id = int(cur.lastrowid or 0)

            conn.execute(
                """
                INSERT INTO skill_metrics (skill_name, outcome, token_cost, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (kebab, "PASS" if succeeded else "FAIL", max(0, int(token_cost)), now_iso),
            )
            conn.commit()

        if succeeded:
            skill_md_path = self.generate_skill_markdown(
                skill_name=kebab,
                diagnosis=diagnosis,
                treatment=treatment,
                steps=steps,
                gotchas=gotchas,
            )

        mem_path = self.append_memory_log(
            timestamp=now_iso,
            ticket_id=ticket_id.strip(),
            skill_name=kebab,
            diagnosis=diagnosis,
            treatment=treatment,
            succeeded=succeeded,
            failure_reason=failure_reason,
        )

        return CrystallizationReceiptDTO(
            skill_name=kebab,
            ticket_id=ticket_id.strip(),
            succeeded=succeeded,
            l_eval=int(l_eval) if succeeded else 0,
            db_row_id=row_id,
            recorded_table=recorded_table,
            skill_md_path=str(skill_md_path) if skill_md_path is not None else None,
            memory_log_path=str(mem_path),
            created_at=now_iso,
        )
