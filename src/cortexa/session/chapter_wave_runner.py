"""Reusable 1-shot Gate A (Live UI) + Gate B/C (Pure-Decimal Auditor) Wave Runner."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Mapping
import json
import random
from typing import Any

from playwright.async_api import Error as PlaywrightError

from cortexa.session.live_mcp_session import LiveMCPSessionManager
from cortexa.session.meta_ads_ui_navigator import MetaAdsUiNavigator

UiCheckFn = Callable[[MetaAdsUiNavigator, str, Any], Awaitable[dict[str, Any]]]
AuditorCaseFn = Callable[[], dict[str, Any]]

_SECURITY_ALERT_PHRASES = (
    "unusual activity",
    "confirm your identity",
    "security check",
    "we suspended your account",
    "account has been restricted",
)


async def assert_no_meta_security_checkpoint(page: Any) -> None:
    """Immediately abort UI automation if Meta shows a checkpoint or restriction prompt."""
    url = str(getattr(page, "url", "") or "").lower()
    if "/checkpoint" in url:
        raise RuntimeError(f"Meta checkpoint URL detected ({url[:80]}) — aborting UI automation.")
    try:
        hit = await page.evaluate(
            """(phrases) => {
                const txt = (document.body && document.body.innerText ? document.body.innerText : '').slice(0, 3000).toLowerCase();
                for (const p of phrases) {
                    if (txt.includes(p)) return p;
                }
                return null;
            }""",
            list(_SECURITY_ALERT_PHRASES),
        )
    except (RuntimeError, TypeError, ValueError, AttributeError):
        hit = None
    if isinstance(hit, str) and hit:
        raise RuntimeError(f"Meta security prompt '{hit}' detected — aborting UI automation.")


class ChapterWaveRunner:
    """Execute a full Chapter Wave (Gate A UI + Gate B/C Auditor) in 1 compact JSON pass."""

    def __init__(
        self,
        act_id: str = "act_315927032853094",
        *,
        cdp_url: str = "http://127.0.0.1:9224",
        inter_check_pause_s: tuple[float, float] = (0.5, 1.1),
    ) -> None:
        self.act_id = act_id
        self.cdp_url = cdp_url
        self.inter_check_pause_s = inter_check_pause_s

    async def run_async(
        self,
        *,
        ui_checks: Mapping[str, UiCheckFn] | None = None,
        gate_b_cases: Mapping[str, AuditorCaseFn] | None = None,
        gate_c_probes: Mapping[str, AuditorCaseFn] | None = None,
    ) -> dict[str, Any]:
        result: dict[str, Any] = {
            "act_id": self.act_id,
            "gate_a": {},
            "gate_b": {},
            "gate_c": {},
        }

        if ui_checks:
            mgr = LiveMCPSessionManager()
            nav = MetaAdsUiNavigator(mgr)
            rng = random.Random()
            async with nav.ads_manager_session(self.act_id, cdp_url=self.cdp_url) as (sid, page):
                await assert_no_meta_security_checkpoint(page)
                for idx, (name, check_fn) in enumerate(ui_checks.items()):
                    if idx > 0 and self.inter_check_pause_s[1] > 0:
                        await asyncio.sleep(rng.uniform(*self.inter_check_pause_s))
                    try:
                        result["gate_a"][name] = await check_fn(nav, sid, page)
                        await assert_no_meta_security_checkpoint(page)
                    except (RuntimeError, TimeoutError, ValueError, PlaywrightError) as exc:
                        result["gate_a"][name] = {"ok": False, "error": str(exc)}
                        if "aborting UI automation" in str(exc):
                            break

        for name, case_fn in (gate_b_cases or {}).items():
            try:
                result["gate_b"][name] = case_fn()
            except (RuntimeError, ValueError, AssertionError) as exc:
                result["gate_b"][name] = {"ok": False, "error": str(exc)}

        for name, probe_fn in (gate_c_probes or {}).items():
            try:
                result["gate_c"][name] = probe_fn()
            except (RuntimeError, ValueError, AssertionError) as exc:
                result["gate_c"][name] = {"ok": False, "error": str(exc)}

        return result

    def run_and_print(
        self,
        *,
        ui_checks: Mapping[str, UiCheckFn] | None = None,
        gate_b_cases: Mapping[str, AuditorCaseFn] | None = None,
        gate_c_probes: Mapping[str, AuditorCaseFn] | None = None,
    ) -> dict[str, Any]:
        payload = asyncio.run(
            self.run_async(
                ui_checks=ui_checks,
                gate_b_cases=gate_b_cases,
                gate_c_probes=gate_c_probes,
            )
        )
        print(json.dumps(payload, separators=(",", ":"), default=str))
        return payload
