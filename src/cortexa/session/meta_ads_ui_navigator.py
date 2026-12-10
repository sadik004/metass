"""Reusable human-behavior Meta Ads Manager UI Navigator for Automata / Cortexa.

Strictly read-only / non-destructive navigation helpers wrapping LiveMCPSessionManager
(zero Graph API calls, zero page.goto() SPA reloads, zero Publish clicks).
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
import logging
import os
import random
import re
from typing import Any, Literal, Protocol

try:
    from playwright.async_api import Error as PlaywrightError
except ImportError:  # pragma: no cover - defensive fallback
    PlaywrightError = RuntimeError  # type: ignore[misc,assignment]

logger = logging.getLogger(__name__)

TableTabName = Literal["Campaigns", "Ad sets", "Ads"]


class _SessionLike(Protocol):
    page: Any


class _SessionManagerProtocol(Protocol):
    def _get_session_or_raise(self, session_id: str) -> _SessionLike: ...

    async def _async_click(
        self,
        session_id: str,
        ref_id: int | None = None,
        selector: str | None = None,
        x: float | None = None,
        y: float | None = None,
        confirm_sensitive: bool = False,
        dry_run: bool = False,
        label: str | None = None,
        timeout_ms: int = 8000,
    ) -> dict[str, Any]: ...

    async def _async_hover(
        self,
        session_id: str,
        selector: str | None = None,
        *,
        x: float | None = None,
        y: float | None = None,
        dwell_range_s: tuple[float, float] = (0.45, 0.95),
        label: str | None = None,
        timeout_ms: int = 8000,
    ) -> dict[str, Any]: ...


class MetaAdsUiNavigator:
    """High-level read-only Meta Ads Manager UI navigator over LiveMCPSessionManager."""

    def __init__(self, session_manager: _SessionManagerProtocol) -> None:
        self._mgr = session_manager

    def _page(self, session_id: str) -> Any:
        if hasattr(self._mgr, "_get_session_or_raise"):
            return self._mgr._get_session_or_raise(session_id).page
        return self._mgr._get_session(session_id).page  # type: ignore[attr-defined]

    async def _wait_for_visible_text(
        self,
        page: Any,
        text: str,
        *,
        timeout_ms: int = 20000,
        poll_interval_s: float = 0.25,
    ) -> bool:
        """Wait until a React skeleton card resolves and renders visible target text."""
        deadline = asyncio.get_running_loop().time() + (timeout_ms / 1000.0)
        locator = page.get_by_text(text, exact=False)
        while asyncio.get_running_loop().time() < deadline:
            count = await locator.count()
            for idx in range(count):
                if await locator.nth(idx).is_visible():
                    return True
            await asyncio.sleep(poll_interval_s)
        return False

    async def _first_visible(self, page: Any, selector: str) -> Any | None:
        loc = page.locator(selector)
        count = await loc.count()
        for idx in range(count):
            cand = loc.nth(idx)
            if await cand.is_visible():
                return cand
        return None

    async def _last_visible(self, page: Any, selector: str) -> Any | None:
        loc = page.locator(selector)
        count = await loc.count()
        for idx in range(count - 1, -1, -1):
            cand = loc.nth(idx)
            if await cand.is_visible():
                return cand
        return None

    @staticmethod
    def _human_box_point(box: dict[str, float]) -> tuple[float, float]:
        rng = random.Random()
        return (
            float(box["x"] + box["width"] * rng.uniform(0.22, 0.78)),
            float(box["y"] + box["height"] * rng.uniform(0.24, 0.76)),
        )

    async def _has_visible(self, page: Any, selector: str) -> bool:
        return (await self._first_visible(page, selector)) is not None

    async def dismiss_create_view(
        self,
        session_id: str,
        *,
        timeout_ms: int = 4000,
    ) -> dict[str, Any]:
        """Dismiss any open 'Create view' side panel or 'Create new campaign' modal."""
        page = self._page(session_id)

        # 1. Right-hand 'Create view' side panel in Ads Manager
        cv_close = (
            "div:has(> div:text-is('Create view')) [role='button'], "
            "div:has(> span:text-is('Create view')) [role='button']"
        )
        if await self._has_visible(page, cv_close):
            await self._mgr._async_click(
                session_id,
                selector=cv_close,
                label="DISMISS: Create view panel",
                timeout_ms=timeout_ms,
            )
            await asyncio.sleep(0.35)
            return {"ok": True, "dismissed": True, "selector": cv_close}

        # 2. Modal 'Create new campaign' / 'Choose a campaign objective'
        create_markers = (
            '[role="dialog"]:has-text("Choose a campaign objective")',
            '[role="dialog"]:has-text("Create new campaign")',
        )
        is_open = False
        for marker in create_markers:
            if await self._has_visible(page, marker):
                is_open = True
                break

        if not is_open:
            return {"ok": True, "dismissed": False, "reason": "create_view_not_present"}

        dismiss_selectors = (
            '[role="dialog"] button:has-text("Cancel")',
            '[role="dialog"] [role="button"]:has-text("Cancel")',
            '[role="dialog"] [aria-label="Close"]',
            '[role="dialog"] :text-is("Close")',
        )
        for sel in dismiss_selectors:
            if await self._has_visible(page, sel):
                await self._mgr._async_click(
                    session_id,
                    selector=sel,
                    label="DISMISS: Create campaign dialog",
                    timeout_ms=timeout_ms,
                )
                await asyncio.sleep(0.35)
                return {"ok": True, "dismissed": True, "selector": sel}

        raise RuntimeError("Create dialog detected, but no visible Cancel/Close control found.")

    async def safe_body_text(
        self,
        session_id: str,
        timeout_s: float = 12.0,
        *,
        min_chars: int = 20,
        wait_for_text: str | None = None,
        poll_interval_s: float = 0.25,
    ) -> str:
        """Wait for SPA hydration and return null-safe ``document.body.innerText``."""
        page = self._page(session_id)
        deadline = asyncio.get_running_loop().time() + max(timeout_s, 0.5)
        last_text = ""
        anchor = wait_for_text.lower() if wait_for_text else None

        while asyncio.get_running_loop().time() < deadline:
            try:
                raw = await page.evaluate(
                    "() => (document.body && document.body.innerText) ? document.body.innerText : ''"
                )
            except PlaywrightError as exc:
                logger.debug("safe_body_text evaluate retry (%s): %s", session_id, exc)
                await asyncio.sleep(poll_interval_s)
                continue

            text = raw.strip() if isinstance(raw, str) else ""
            if text:
                last_text = text
            if len(text) >= min_chars and (anchor is None or anchor in text.lower()):
                return text
            await asyncio.sleep(poll_interval_s)

        return last_text

    async def click_locator(
        self,
        session_id: str,
        locator: Any,
        label: str = "click",
        *,
        timeout_ms: int = 8000,
    ) -> dict[str, Any]:
        """Scroll a Playwright locator into view and click a human-offset point inside its box."""
        try:
            if hasattr(locator, "scroll_into_view_if_needed"):
                await locator.scroll_into_view_if_needed(timeout=timeout_ms)
            box = await locator.bounding_box(timeout=timeout_ms) if hasattr(locator, "bounding_box") else None
        except PlaywrightError as exc:
            logger.debug("click_locator bounding_box failed (%s, %s): %s", session_id, label, exc)
            return {"ok": False, "label": label, "error": str(exc)}

        if not box or box.get("width", 0.0) <= 0.0 or box.get("height", 0.0) <= 0.0:
            return {"ok": False, "label": label, "error": "locator_bounding_box_unavailable"}

        cx, cy = self._human_box_point(box)
        result = await self._mgr._async_click(session_id, x=cx, y=cy, label=label)
        return {
            "ok": True,
            "label": label,
            "x": cx,
            "y": cy,
            "click_result": result,
        }

    async def open_campaign_edit_drawer(
        self,
        session_id: str,
        *,
        campaign_name: str | None = None,
        wait_card_text: str | None = None,
        wait_card_texts: Sequence[str] = (
            "Campaign bid strategy",
            "Special Ad Categories",
            "Campaign name",
        ),
        timeout_ms: int = 20000,
    ) -> dict[str, Any]:
        """Open a campaign's Edit drawer and succeed as soon as any anchor card hydrates."""
        page = self._page(session_id)
        await self.dismiss_create_view(session_id)

        anchors: list[str] = []
        if wait_card_text:
            anchors.append(wait_card_text)
        for text in wait_card_texts:
            if text and text not in anchors:
                anchors.append(text)
        if not anchors:
            anchors = ["Campaign bid strategy", "Special Ad Categories", "Campaign name"]

        row_selected = False
        if campaign_name:
            row_loc = page.get_by_text(campaign_name, exact=False).first
            try:
                if await row_loc.is_visible():
                    if hasattr(row_loc, "hover"):
                        await row_loc.hover()
                    row_selected = True
            except PlaywrightError as exc:
                logger.debug("campaign_name hover fallback skipped (%s): %s", campaign_name, exc)

        if not row_selected:
            checkbox_sel = (
                f'[role="row"]:has-text("{campaign_name}") input[type="checkbox"], '
                f'[role="row"]:has-text("{campaign_name}") [role="checkbox"]'
                if campaign_name
                else "input[type='checkbox']:not([aria-label*='all'])"
            )
            checkbox = await self._first_visible(page, checkbox_sel)
            if checkbox is not None:
                already_checked = await checkbox.evaluate(
                    """(el) => Boolean(el.checked) || el.getAttribute('aria-checked') === 'true'"""
                )
                if not already_checked:
                    await self._mgr._async_click(
                        session_id,
                        selector=checkbox_sel,
                        label="select_campaign_checkbox",
                        timeout_ms=8000,
                    )
                    await self._wait_dom_settled(page)

        edit_selectors = (
            "div[role='button']:has-text('Edit')",
            "[role='button']:has-text('Edit')",
            "button:has-text('Edit')",
            "a:has-text('Edit')",
            ":text-is('Edit')",
        )
        clicked_edit = False
        for sel in edit_selectors:
            if await self._has_visible(page, sel):
                await self._mgr._async_click(
                    session_id,
                    selector=sel,
                    label="open_campaign_edit_drawer",
                    timeout_ms=8000,
                )
                clicked_edit = True
                break
        if not clicked_edit:
            return {
                "ok": False,
                "drawer_open": False,
                "campaign_name": campaign_name,
                "error": "edit_button_not_visible",
            }

        deadline = asyncio.get_running_loop().time() + (max(timeout_ms, 1000) / 1000.0)
        hydrated_anchor: str | None = None

        while asyncio.get_running_loop().time() < deadline:
            for anchor in anchors:
                if await self._wait_for_visible_text(page, anchor, timeout_ms=250):
                    hydrated_anchor = anchor
                    break
            if hydrated_anchor is not None:
                break
            await asyncio.sleep(0.25)

        if hydrated_anchor is None:
            return {
                "ok": False,
                "drawer_open": False,
                "campaign_name": campaign_name,
                "checked_anchors": anchors,
                "error": "edit_drawer_hydration_timeout",
            }

        await self._wait_dom_settled(page)
        return {
            "ok": True,
            "drawer_open": True,
            "campaign_name": campaign_name,
            "hydrated_card_text": hydrated_anchor,
        }

    async def switch_to_adset_panel(
        self,
        session_id: str,
        *,
        adset_name: str | None = None,
        wait_text: str = "Performance goal",
        timeout_ms: int = 20000,
    ) -> dict[str, Any]:
        """Advance from Campaign panel to Ad Set panel via footer Next (with left-tree fallback)."""
        page = self._page(session_id)
        used_path = ""

        next_selectors = (
            '[role="button"] :text-is("Next")',
            'button:has-text("Next")',
            ':text-is("Next")',
        )
        for sel in next_selectors:
            if await self._has_visible(page, sel):
                await self._mgr._async_click(
                    session_id,
                    selector=sel,
                    label="CLICK: Drawer Next -> Ad Set",
                    timeout_ms=8000,
                )
                used_path = f"footer_next:{sel}"
                break

        if not used_path:
            tree_candidates = (
                [f'[role="treeitem"]:has-text("{adset_name}")', f':text-is("{adset_name}")']
                if adset_name
                else ['[role="treeitem"]:has-text("Ad Set")', '[role="treeitem"]:has-text("Ad set")']
            )
            for sel in tree_candidates:
                if await self._has_visible(page, sel):
                    await self._mgr._async_click(
                        session_id,
                        selector=sel,
                        label=f"CLICK: Tree {adset_name or 'Ad Set'}",
                        timeout_ms=8000,
                    )
                    used_path = f"left_tree:{sel}"
                    break

        if not used_path:
            raise RuntimeError("Neither footer 'Next' nor left-tree Ad Set node was visible in Edit drawer.")

        ready = await self._wait_for_visible_text(page, wait_text, timeout_ms=timeout_ms)
        if not ready:
            raise TimeoutError(
                f"Switched via {used_path}, but Ad Set text '{wait_text}' did not appear within {timeout_ms}ms."
            )

        return {
            "ok": True,
            "panel": "adset",
            "navigation_path": used_path,
            "hydrated_text": wait_text,
        }

    async def close_edit_drawer_cleanly(
        self,
        session_id: str,
        *,
        timeout_ms: int = 12000,
    ) -> dict[str, Any]:
        """Close the Edit drawer without saving/publishing, handling 'Publish draft items?' modal."""
        page = self._page(session_id)
        close_selectors = (
            ':text-is("Close")',
            '[role="button"]:has-text("Close")',
            'button:has-text("Close")',
        )

        clicked_drawer_close = False
        for sel in close_selectors:
            loc = await self._last_visible(page, sel)
            if loc is not None:
                box = await loc.bounding_box()
                if box:
                    tx, ty = self._human_box_point(box)
                    await self._mgr._async_click(
                        session_id,
                        x=tx,
                        y=ty,
                        label="CLICK: Close drawer",
                        timeout_ms=min(timeout_ms, 8000),
                    )
                else:
                    await self._mgr._async_click(
                        session_id,
                        selector=sel,
                        label="CLICK: Close drawer",
                        timeout_ms=min(timeout_ms, 8000),
                    )
                clicked_drawer_close = True
                break

        if not clicked_drawer_close:
            return {"ok": True, "drawer_closed": False, "reason": "no_visible_close_button"}

        modal_handled = False
        modal_appeared = await self._wait_for_visible_text(
            page,
            "Publish draft items?",
            timeout_ms=min(timeout_ms, 3000),
            poll_interval_s=0.20,
        )
        if modal_appeared:
            modal_close_selectors = (
                '[role="dialog"] :text-is("Close")',
                '[role="dialog"] [role="button"]:has-text("Close")',
                '[role="dialog"] button:has-text("Close")',
            )
            for sel in modal_close_selectors:
                loc = await self._last_visible(page, sel)
                if loc is not None:
                    box = await loc.bounding_box()
                    if box:
                        tx, ty = self._human_box_point(box)
                        await self._mgr._async_click(
                            session_id,
                            x=tx,
                            y=ty,
                            label="CLICK: Modal Close (No Publish)",
                            timeout_ms=6000,
                        )
                    else:
                        await self._mgr._async_click(
                            session_id,
                            selector=sel,
                            label="CLICK: Modal Close (No Publish)",
                            timeout_ms=6000,
                        )
                    modal_handled = True
                    break
            if not modal_handled:
                raise RuntimeError(
                    "'Publish draft items?' modal appeared, but '[role=\"dialog\"] :text-is(\"Close\")' was not clickable."
                )

        await self._wait_dom_settled(page, quiet_ms=240, timeout_ms=1600)
        return {
            "ok": True,
            "drawer_closed": True,
            "publish_draft_modal_dismissed": modal_handled,
        }

    async def switch_table_tab(
        self,
        session_id: str,
        tab_name: TableTabName,
        *,
        timeout_ms: int = 15000,
    ) -> dict[str, Any]:
        """Switch between Campaigns, Ad sets, and Ads SPA tabs with zero page.goto() reload."""
        page = self._page(session_id)
        load_deadline = asyncio.get_running_loop().time() + min(5.0, timeout_ms / 1000.0)
        while asyncio.get_running_loop().time() < load_deadline:
            if not await self._has_visible(page, ':text-is("Loading...")'):
                break
            await asyncio.sleep(0.20)
        tab_selectors = (
            f'[role="tab"]:has-text("{tab_name}")',
            f'[role="tablist"] :text-is("{tab_name}")',
            f':text-is("{tab_name}")',
        )

        selected_selector: str | None = None
        for sel in tab_selectors:
            if await self._has_visible(page, sel):
                selected_selector = sel
                break

        if selected_selector is None:
            raise RuntimeError(f"Could not find visible Ads Manager SPA tab '{tab_name}'.")

        await self._mgr._async_click(
            session_id,
            selector=selected_selector,
            label=f"TAB: {tab_name}",
            timeout_ms=min(timeout_ms, 8000),
        )

        deadline = asyncio.get_running_loop().time() + (timeout_ms / 1000.0)
        tab_loc = page.locator(f'[role="tab"]:has-text("{tab_name}")').first
        selected_confirmed = False
        while asyncio.get_running_loop().time() < deadline:
            if await tab_loc.count() > 0:
                aria_sel = await tab_loc.get_attribute("aria-selected")
                if aria_sel == "true":
                    selected_confirmed = True
                    break
            await asyncio.sleep(0.20)

        await self._wait_dom_settled(page, quiet_ms=240, timeout_ms=1600)
        return {
            "ok": True,
            "tab_name": tab_name,
            "selector": selected_selector,
            "url": page.url,
            "spa_no_reload": True,
            "selected_confirmed": selected_confirmed,
        }

    async def _find_unoccluded_box(
        self,
        page: Page,
        selectors: Sequence[str],
        *,
        min_width: float = 20.0,
        min_height: float = 14.0,
        max_per_selector: int = 8,
    ) -> tuple[str, dict[str, float]] | None:
        """Return (selector, box) for the first visible, unoccluded element matching selectors."""
        for sel in selectors:
            loc = page.locator(sel)
            cnt = await loc.count()
            for idx in range(min(cnt, max_per_selector)):
                cand = loc.nth(idx)
                if not await cand.is_visible():
                    continue
                box = await cand.bounding_box()
                if not box or box["width"] < min_width or box["height"] < min_height:
                    continue
                cx, cy = self._human_box_point(box)
                check = await self._mgr._verify_unoccluded_target(
                    cand, cx, cy, min_width=min_width, min_height=min_height
                )
                if check.get("ok"):
                    return sel, box
        return None

    async def navigate_left_nav(
        self,
        session_id: str,
        item_text: str,
        *,
        rail_x: float = 24.0,
        rail_y: float = 300.0,
        min_width: float = 40.0,
        timeout_ms: int = 10000,
    ) -> dict[str, Any]:
        """Hover-expand Meta's collapsed left sidebar rail via Bezier, verify unoccluded, then click."""
        page = self._page(session_id)

        # Enter from x=100 -> rail_x so collapsed sidebar crosses mouseenter even after lazy hydration
        if hasattr(page, "mouse"):
            try:
                await page.mouse.move(100.0, rail_y)
                await page.mouse.move(rail_x, rail_y, steps=10)
            except PlaywrightError as exc:
                logger.debug("navigate_left_nav mouse pre-sweep skipped: %s", exc)

        await self._mgr._async_hover(
            session_id,
            x=rail_x,
            y=rail_y,
            dwell_range_s=(0.45, 0.85),
            label=f"HOVER: Left rail -> {item_text}",
            timeout_ms=timeout_ms,
        )

        candidates = (
            f'a:has-text("{item_text}")',
            f'[role="link"]:has-text("{item_text}")',
            f'[role="button"]:has-text("{item_text}")',
            f':text-is("{item_text}")',
        )
        deadline = asyncio.get_running_loop().time() + (timeout_ms / 1000.0)
        ready_selector: str | None = None
        ready_coords: tuple[float, float] | None = None
        last_sweep = 0.0

        while asyncio.get_running_loop().time() < deadline:
            for sel in candidates:
                loc = page.locator(sel)
                count = await loc.count()
                for idx in range(min(count, 8)):
                    cand = loc.nth(idx)
                    if not await cand.is_visible():
                        continue
                    box = await cand.bounding_box()
                    if not box or box["width"] <= min_width or box["height"] < 14.0:
                        continue
                    cx = box["x"] + box["width"] * 0.5
                    cy = box["y"] + box["height"] * 0.5
                    check = await self._mgr._verify_unoccluded_target(
                        cand, cx, cy, min_width=min_width, min_height=14.0
                    )
                    if check.get("ok") or check.get("unoccluded"):
                        ready_selector = sel
                        ready_coords = (cx, cy)
                        break
                if ready_selector is not None:
                    break
            if ready_selector is not None:
                break
            now = asyncio.get_running_loop().time()
            if hasattr(page, "mouse") and (now - last_sweep) >= 1.2:
                last_sweep = now
                try:
                    await page.mouse.move(100.0, rail_y)
                    await page.mouse.move(rail_x, rail_y, steps=8)
                except PlaywrightError as exc:
                    logger.debug("navigate_left_nav mouse re-sweep skipped: %s", exc)
            await asyncio.sleep(0.25)

        used_all_tools = False
        if ready_selector is None:
            all_tools_selectors = (
                '[aria-label*="All tools" i]',
                '[role="button"]:has-text("All tools")',
                'button:has-text("All tools")',
            )
            at_match = await self._find_unoccluded_box(
                page, all_tools_selectors, min_width=20.0, min_height=20.0, max_per_selector=6
            )
            if at_match is not None:
                _, at_box = at_match
                cx, cy = self._human_box_point(at_box)
                await self._mgr._async_click(
                    session_id,
                    x=cx,
                    y=cy,
                    label="CLICK: All tools menu",
                    timeout_ms=min(timeout_ms, 6000),
                )
                used_all_tools = True
                await self._wait_dom_settled(page, quiet_ms=220, timeout_ms=2000)
            else:
                txt_loc = await self._first_visible(page, ':text-is("All tools")')
                if txt_loc is not None:
                    box = await txt_loc.bounding_box()
                    if box and box["height"] >= 10.0:
                        icon_x = 28.0 if box["x"] >= 45.0 else (box["x"] + box["width"] * 0.5)
                        icon_y = box["y"] + box["height"] * 0.5
                        hit_ok = await page.evaluate(
                            "(pt) => { const el = document.elementFromPoint(pt.x, pt.y); return !!el && el.getBoundingClientRect().width > 0; }",
                            {"x": icon_x, "y": icon_y},
                        )
                        if hit_ok:
                            await self._mgr._async_click(
                                session_id,
                                x=icon_x,
                                y=icon_y,
                                label="CLICK: All tools rail icon",
                                timeout_ms=min(timeout_ms, 6000),
                            )
                            used_all_tools = True
                            await self._wait_dom_settled(page, quiet_ms=220, timeout_ms=2000)

            ready_box: dict[str, float] | None = None
            if used_all_tools:
                alias_names = [item_text]
                if item_text.strip().lower() == "billing":
                    alias_names.extend(["Billing & payments", "Billing and payments"])
                expanded_candidates: list[str] = []
                for name in alias_names:
                    expanded_candidates.extend([
                        f'[role="dialog"] [aria-label="{name}"]',
                        f'[role="dialog"] [role="link"]:has-text("{name}")',
                        f'[role="dialog"] [role="menuitem"]:has-text("{name}")',
                        f'[role="dialog"] :text-is("{name}")',
                        f'[role="link"]:has-text("{name}")',
                        f':text-is("{name}")',
                    ])
                exp_match = await self._find_unoccluded_box(
                    page, expanded_candidates, min_width=min_width, min_height=14.0, max_per_selector=8
                )
                if exp_match is not None:
                    ready_selector, ready_box = exp_match

        if ready_selector is None:
            raise TimeoutError(
                f"Left-nav item '{item_text}' did not expand unoccluded (width > {min_width}px) within {timeout_ms}ms."
            )

        if used_all_tools and ready_box is not None:
            cx, cy = self._human_box_point(ready_box)
            await self._mgr._async_click(
                session_id,
                x=cx,
                y=cy,
                label=f"NAV: {item_text}",
                timeout_ms=timeout_ms,
            )
        elif ready_coords is not None:
            await self._mgr._async_click(
                session_id,
                x=ready_coords[0],
                y=ready_coords[1],
                label=f"NAV: {item_text}",
                timeout_ms=timeout_ms,
            )
        else:
            await self._mgr._async_click(
                session_id,
                selector=ready_selector,
                label=f"NAV: {item_text}",
                timeout_ms=timeout_ms,
            )
        await self._wait_dom_settled(page, quiet_ms=240, timeout_ms=2200)
        return {
            "ok": True,
            "item_text": item_text,
            "selector": ready_selector,
            "url": page.url,
            "expanded_via_hover": not used_all_tools,
            "used_all_tools": used_all_tools,
        }

    async def _wait_dom_settled(
        self,
        page: Page,
        *,
        quiet_ms: int = 220,
        timeout_ms: int = 1800,
        poll_s: float = 0.08,
    ) -> bool:
        """Wait until DOM text/node count stops mutating for quiet_ms (bounded by timeout_ms)."""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + (timeout_ms / 1000.0)
        quiet_s = quiet_ms / 1000.0
        last_sig: tuple[int, int] | None = None
        stable_since = loop.time()

        while loop.time() < deadline:
            try:
                sig_raw = await page.evaluate(
                    "() => [document.body ? document.body.innerText.length : 0, document.getElementsByTagName('*').length]"
                )
                if not isinstance(sig_raw, (list, tuple)) or len(sig_raw) < 2:
                    return True
                sig = (int(sig_raw[0]), int(sig_raw[1]))
            except (PlaywrightError, TypeError, ValueError, IndexError, AttributeError):
                return True

            now = loop.time()
            if sig == last_sig:
                if (now - stable_since) >= quiet_s:
                    return True
            else:
                last_sig = sig
                stable_since = now
            await asyncio.sleep(poll_s)
        return False

    async def open_breakdown_and_search(
        self,
        session_id: str,
        query: str,
        *,
        search_wait_ms: int = 1800,
        timeout_ms: int = 12000,
    ) -> dict[str, Any]:
        """Dismiss Create view, settle toolbar, open Breakdown, and use Search or direct-menu fallback."""
        page = self._page(session_id)
        dismiss_res = await self.dismiss_create_view(session_id)
        if dismiss_res.get("dismissed"):
            await self._wait_dom_settled(page, quiet_ms=200, timeout_ms=1200)

        pre_deadline = asyncio.get_running_loop().time() + min(4.0, timeout_ms / 1000.0)
        while asyncio.get_running_loop().time() < pre_deadline:
            if not await self._has_visible(page, ':text-is("Loading...")'):
                break
            await asyncio.sleep(0.18)
        await self._wait_dom_settled(page, quiet_ms=220, timeout_ms=1600)

        breakdown_selectors = (
            '[role="button"][aria-haspopup="menu"]:has-text("Breakdown")',
            '[role="button"]:has-text("Breakdown")',
            'button:has-text("Breakdown")',
            ':text-is("Breakdown")',
        )
        clicked = False
        last_err: Exception | None = None
        for attempt in range(2):
            try:
                bd_match = await self._find_unoccluded_box(
                    page, breakdown_selectors, min_width=20.0, min_height=20.0, max_per_selector=6
                )
                if bd_match is not None:
                    _, bd_box = bd_match
                    cx, cy = self._human_box_point(bd_box)
                    await self._mgr._async_click(
                        session_id,
                        x=cx,
                        y=cy,
                        label="CLICK: Toolbar Breakdown",
                        timeout_ms=min(timeout_ms, 8000),
                    )
                    clicked = True
                    last_err = None
                    break
            except (PlaywrightError, RuntimeError) as exc:
                last_err = exc
                if attempt == 0:
                    await self._wait_dom_settled(page, quiet_ms=260, timeout_ms=1500)
                    continue
                raise

        if last_err is not None:
            raise last_err
        if not clicked:
            raise RuntimeError("Could not find visible toolbar 'Breakdown' button.")

        await self._wait_dom_settled(page, quiet_ms=180, timeout_ms=1200)

        search_sel = 'input[placeholder="Search"]'
        loop = asyncio.get_running_loop()
        search_deadline = loop.time() + (search_wait_ms / 1000.0)
        search_ready = False
        while loop.time() < search_deadline:
            if await self._has_visible(page, search_sel):
                if not await self._has_visible(page, ':text-is("Loading...")'):
                    search_ready = True
                    break
            await asyncio.sleep(0.12)

        if search_ready:
            await self._mgr._async_type_text(
                session_id,
                query,
                selector=search_sel,
                clear_first=True,
            )
            await self._wait_dom_settled(page, quiet_ms=200, timeout_ms=1200)

        matches: list[str] = await page.evaluate(
            """(q) => {
                const needle = q.toLowerCase();
                const items = Array.from(document.querySelectorAll('[role="menuitem"], [role="option"], [role="button"], li'));
                const seen = new Set();
                const out = [];
                for (const el of items) {
                    const r = el.getBoundingClientRect();
                    if (r.width < 10 || r.height < 10) continue;
                    const txt = (el.innerText || '').replace(/\\s+/g, ' ').trim();
                    if (txt && txt.toLowerCase().includes(needle) && !seen.has(txt)) {
                        seen.add(txt);
                        out.push(txt.slice(0, 80));
                    }
                }
                return out.slice(0, 20);
            }""",
            query,
        )

        return {
            "ok": True,
            "query": query,
            "matches": matches,
            "typed_human": search_ready,
            "direct_menu": not search_ready,
        }

    async def scroll_drawer_to_text(
        self,
        session_id: str,
        text: str,
        *,
        exact: bool = False,
        max_scrolls: int = 14,
        step_delta_y: float = 360.0,
        drawer_x_ratio: float = 0.62,
        drawer_y_ratio: float = 0.50,
    ) -> dict[str, Any]:
        """Organically WheelEvent-scroll Meta's center Edit drawer pane with step jitter."""
        page = self._page(session_id)
        rng = self._rng_instance()
        vp_w, vp_h = await self._mgr._get_viewport_size(page)
        margin_y = 32.0
        min_pane_x = vp_w * 0.16
        max_pane_x = vp_w * 0.72

        async def _find_center_pane_match() -> dict[str, float] | None:
            locator = page.get_by_text(text, exact=exact)
            count = await locator.count()
            for idx in range(min(count, 10)):
                cand = locator.nth(idx)
                if not await cand.is_visible():
                    continue
                box = await cand.bounding_box()
                if (
                    box
                    and box["width"] >= 2.0
                    and box["height"] >= 2.0
                    and min_pane_x <= box["x"] < max_pane_x
                    and box["y"] >= margin_y
                    and (box["y"] + box["height"]) <= (vp_h - margin_y)
                ):
                    return {
                        "x": round(box["x"], 1),
                        "y": round(box["y"], 1),
                        "width": round(box["width"], 1),
                        "height": round(box["height"], 1),
                    }
            return None

        initial_box = await _find_center_pane_match()
        if initial_box is not None:
            return {
                "ok": True,
                "found": True,
                "text": text,
                "scrolls_used": 0,
                "bbox": initial_box,
                "box": initial_box,
            }

        for step in range(1, max_scrolls + 1):
            jittered_delta = round(step_delta_y * rng.uniform(0.75, 1.25), 1)
            scroll_x = round(vp_w * rng.uniform(max(0.38, drawer_x_ratio - 0.14), min(0.68, drawer_x_ratio + 0.06)), 1)
            scroll_y = round(vp_h * rng.uniform(max(0.38, drawer_y_ratio - 0.08), min(0.64, drawer_y_ratio + 0.12)), 1)
            await self._mgr._async_human_wheel_scroll(
                session_id,
                delta_y=jittered_delta,
                x=scroll_x if step == 1 else None,
                y=scroll_y if step == 1 else None,
            )
            await asyncio.sleep(rng.uniform(0.16, 0.38))

            matched_box = await _find_center_pane_match()
            if matched_box is not None:
                return {
                    "ok": True,
                    "found": True,
                    "text": text,
                    "scrolls_used": step,
                    "bbox": matched_box,
                    "box": matched_box,
                }

        return {
            "ok": False,
            "found": False,
            "text": text,
            "scrolls_used": max_scrolls,
            "bbox": None,
            "box": None,
        }

    def _rng_instance(self) -> random.Random:
        rng = getattr(self, "_rng", None)
        if rng is None:
            rng = random.Random()
            self._rng = rng
        return rng

    async def _extract_card_snippet(
        self,
        page: Any,
        text: str,
        *,
        exact: bool = False,
        max_chars: int = 320,
    ) -> str:
        """Extract clean innerText from the enclosing Meta card around a visible center-pane label."""
        vp_w, _ = await self._mgr._get_viewport_size(page)
        locator = page.get_by_text(text, exact=exact)
        count = await locator.count()
        for idx in range(min(count, 10)):
            cand = locator.nth(idx)
            if not await cand.is_visible():
                continue
            box = await cand.bounding_box()
            if not box or box["width"] < 2.0 or box["height"] < 2.0:
                continue
            if not (vp_w * 0.16 <= box["x"] < vp_w * 0.72):
                continue
            raw_text: str = await cand.evaluate(
                """(el) => {
                    let node = el;
                    for (let depth = 0; depth < 7 && node && node.parentElement; depth++) {
                        const parent = node.parentElement;
                        const rect = parent.getBoundingClientRect();
                        if (rect.height >= 80 && rect.height <= 680 && rect.width >= 320) {
                            node = parent;
                            if (rect.height >= 140) break;
                        } else {
                            node = parent;
                        }
                    }
                    return (node.innerText || el.innerText || "").replace(/\\s+/g, " ").trim();
                }"""
            )
            return raw_text[:max_chars]
        return ""

    async def switch_to_ad_panel(
        self,
        session_id: str,
        *,
        ad_name: str | None = None,
        wait_text: str = "Ad setup",
        timeout_ms: int = 20000,
    ) -> dict[str, Any]:
        """Advance to the Ad panel via left drawer tree (ad_name) or footer Next, then wait for hydration."""
        page = self._page(session_id)
        used_path = ""

        if ad_name:
            ad_tree_selectors = (
                f'[role="treeitem"]:has-text("{ad_name}")',
                f':text-is("{ad_name}")',
            )
            for sel in ad_tree_selectors:
                if await self._has_visible(page, sel):
                    await self._mgr._async_click(
                        session_id,
                        selector=sel,
                        label=f"CLICK: Tree {ad_name}",
                        timeout_ms=8000,
                    )
                    used_path = f"left_tree:{sel}"
                    break

        if not used_path:
            next_selectors = (
                '[role="button"] :text-is("Next")',
                'button:has-text("Next")',
                ':text-is("Next")',
            )
            for sel in next_selectors:
                if await self._has_visible(page, sel):
                    await self._mgr._async_click(
                        session_id,
                        selector=sel,
                        label="CLICK: Drawer Next -> Ad",
                        timeout_ms=8000,
                    )
                    used_path = f"footer_next:{sel}"
                    break

        if not used_path:
            tree_items = page.locator('[role="treeitem"]')
            item_count = await tree_items.count()
            for idx in range(item_count):
                item = tree_items.nth(idx)
                if not await item.is_visible():
                    continue
                label_text = (await item.inner_text()).strip()
                lower_label = label_text.lower()
                if "ad set" in lower_label or "campaign" in lower_label:
                    continue
                if "ad" in lower_label:
                    box = await item.bounding_box()
                    if box and box["width"] >= 10.0 and box["height"] >= 10.0:
                        await self._mgr._async_click(
                            session_id,
                            x=box["x"] + box["width"] * 0.5,
                            y=box["y"] + box["height"] * 0.5,
                            label=f"CLICK: Tree Ad ({label_text[:28]})",
                            timeout_ms=8000,
                        )
                        used_path = f"left_tree_scan:{label_text[:40]}"
                        break

        if not used_path:
            raise RuntimeError(
                "Neither left-tree Ad node nor footer 'Next' button was visible in Edit drawer."
            )

        ready = await self._wait_for_visible_text(page, wait_text, timeout_ms=timeout_ms)
        if not ready:
            raise TimeoutError(
                f"Switched via {used_path}, but Ad panel text '{wait_text}' did not appear within {timeout_ms}ms."
            )

        return {
            "ok": True,
            "panel": "ad",
            "navigation_path": used_path,
            "hydrated_text": wait_text,
        }

    @asynccontextmanager
    async def ads_manager_session(
        self,
        act_id: str,
        *,
        cdp_url: str = "http://127.0.0.1:9224",
        force_reload: bool = False,
    ) -> AsyncIterator[tuple[str, Any]]:
        """Open/reuse a Meta Ads Manager CDP session, land cleanly on Campaigns, and guarantee cleanup."""
        numeric_act_id = act_id.strip().removeprefix("act_")
        campaigns_url = (
            f"https://adsmanager.facebook.com/adsmanager/manage/campaigns?act={numeric_act_id}"
        )

        open_res = await self._mgr._async_open_session(
            campaigns_url,
            cdp_url=cdp_url,
            force_reload=force_reload,
        )
        session_id = str(open_res["session_id"])
        page = self._page(session_id)

        try:
            current_url = (page.url or "").lower()
            on_non_campaigns_spa = (
                "adsmanager.facebook.com" in current_url
                and "/manage/campaigns" not in current_url
                and "/manage/adsets" not in current_url
                and "/manage/ads" not in current_url
            )
            if on_non_campaigns_spa:
                navigated_via_spa = False
                try:
                    await self.navigate_left_nav(session_id, "Campaigns")
                    navigated_via_spa = True
                except (RuntimeError, TimeoutError, PlaywrightError) as exc:
                    logger.warning(
                        "Left-nav SPA return to Campaigns failed from %s (%s); falling back to navigate.",
                        page.url,
                        exc,
                    )
                if not navigated_via_spa:
                    await self._mgr._async_navigate(session_id, campaigns_url)

            campaigns_ready = await self._wait_for_visible_text(
                page, "Columns:", timeout_ms=400
            ) or await self._wait_for_visible_text(page, "Campaigns", timeout_ms=15000)
            if not campaigns_ready:
                raise TimeoutError(
                    f"Ads Manager Campaigns table/toolbar did not become visible for act_{numeric_act_id} (url={page.url})."
                )

            await self.dismiss_create_view(session_id)
            yield session_id, page
        finally:
            try:
                await self._mgr._async_close_session(session_id)
            except (RuntimeError, OSError, PlaywrightError) as close_exc:
                logger.warning(
                    "Session cleanup encountered non-fatal error for %s: %s",
                    session_id,
                    close_exc,
                )

    async def dismiss_popover(
        self,
        session_id: str,
        *,
        popover_selector: str = '[role="menu"], [role="listbox"], [role="dialog"]',
        prefer_neutral_click: bool = False,
        timeout_ms: int = 2500,
    ) -> dict[str, Any]:
        """Dwell naturally to read an open popover, then dismiss via neutral click or human-delayed Escape."""
        page = self._page(session_id)
        rng = self._rng_instance()

        dwell_s = round(rng.uniform(0.35, 0.75), 3)
        await asyncio.sleep(dwell_s)

        method = "escape_key"
        if prefer_neutral_click:
            vp_w, _ = await self._mgr._get_viewport_size(page)
            neutral_x = round(vp_w * rng.uniform(0.46, 0.56), 1)
            neutral_y = round(rng.uniform(18.0, 34.0), 1)
            await self._mgr._async_click(
                session_id,
                x=neutral_x,
                y=neutral_y,
                label="DISMISS: Neutral header click",
                timeout_ms=4000,
            )
            method = f"neutral_click:({neutral_x},{neutral_y})"
        else:
            await page.keyboard.down("Escape")
            await asyncio.sleep(rng.uniform(0.045, 0.115))
            await page.keyboard.up("Escape")

        deadline = asyncio.get_running_loop().time() + (timeout_ms / 1000.0)
        unmounted = False
        while asyncio.get_running_loop().time() < deadline:
            if not await self._has_visible(page, popover_selector):
                unmounted = True
                break
            await asyncio.sleep(0.15)

        await asyncio.sleep(rng.uniform(0.12, 0.24))
        return {
            "ok": True,
            "method": method,
            "dwell_s": dwell_s,
            "popover_unmounted": unmounted,
        }

    async def audit_drawer_cards(
        self,
        session_id: str,
        *,
        campaign_name: str | None = None,
        adset_name: str | None = None,
        ad_name: str | None = None,
        campaign_cards: Sequence[str] = (),
        adset_cards: Sequence[str] = (),
        ad_cards: Sequence[str] = (),
        max_scrolls_per_card: int = 10,
        snippet_max_chars: int = 320,
    ) -> dict[str, Any]:
        """Open Campaign Edit drawer, inspect Campaign/Ad Set/Ad cards with organic scrolling, and close cleanly."""
        page = self._page(session_id)
        report: dict[str, Any] = {
            "ok": True,
            "campaign_cards": {},
            "adset_cards": {},
            "ad_cards": {},
            "drawer_closed": False,
        }

        async def _capture_cards(labels: Sequence[str]) -> dict[str, dict[str, Any]]:
            captured: dict[str, dict[str, Any]] = {}
            for label in labels:
                scroll_res = await self.scroll_drawer_to_text(
                    session_id, label, max_scrolls=max_scrolls_per_card
                )
                snippet = (
                    await self._extract_card_snippet(page, label, max_chars=snippet_max_chars)
                    if scroll_res["found"]
                    else ""
                )
                captured[label] = {
                    "found": scroll_res["found"],
                    "scrolls_used": scroll_res["scrolls_used"],
                    "box": scroll_res["box"],
                    "snippet": snippet,
                    "summary": snippet[:160],
                }
            return captured

        if campaign_name and "/manage/campaigns" not in (page.url or "").lower():
            await self.switch_table_tab(session_id, "Campaigns")

        await self.open_campaign_edit_drawer(session_id, campaign_name=campaign_name)
        try:
            if campaign_cards:
                report["campaign_cards"] = await _capture_cards(campaign_cards)

            if adset_cards or ad_cards:
                await self.switch_to_adset_panel(session_id, adset_name=adset_name)
                if adset_cards:
                    report["adset_cards"] = await _capture_cards(adset_cards)

            if ad_cards:
                await self.switch_to_ad_panel(session_id, ad_name=ad_name)
                report["ad_cards"] = await _capture_cards(ad_cards)
        finally:
            try:
                close_res = await self.close_edit_drawer_cleanly(session_id)
                report["drawer_closed"] = bool(close_res.get("drawer_closed", False))
                report["close_details"] = close_res
            except (RuntimeError, TimeoutError, PlaywrightError) as close_exc:
                report["ok"] = False
                report["close_error"] = str(close_exc)
                logger.warning("Failed to close Edit drawer cleanly: %s", close_exc)

        return report

    async def discard_drafts(self, session_id: str) -> dict[str, Any]:
        """Safely discard unpublished Ads Manager drafts via human-like UI clicks.

        Returns {"discarded": False, "reason": "no_drafts_button"} when no drafts
        button is visible, or {"discarded": True, "confirmed": bool} after clicking.
        """
        page = self._page(session_id)
        session = self._mgr._sessions.get(session_id)
        btn_rect = await self._mgr._find_visible_rect(
            page,
            'button, [role="button"]',
            "Discard drafts",
            exact=True,
        )
        if btn_rect is None:
            return {"discarded": False, "reason": "no_drafts_button"}

        rng = getattr(self, "_rng", None) or random.Random(int.from_bytes(os.urandom(16), "big"))

        async def _click_rect(rect: dict[str, float], label: str) -> None:
            tx = rect["x"] + rect["width"] * rng.uniform(0.35, 0.65)
            ty = rect["y"] + rect["height"] * rng.uniform(0.35, 0.65)
            await self._mgr._ensure_visual_cursor(page)
            if session is not None:
                await self._mgr._human_bezier_move(
                    page, session, tx, ty, target_width_px=float(rect["width"])
                )
                session.mouse_pos = (tx, ty)
            else:
                await page.mouse.move(tx, ty)
            await self._mgr._visual_cursor_badge(page, tx, ty, label, "#e11d48")
            await asyncio.sleep(rng.uniform(0.11, 0.24))
            await page.mouse.down()
            await asyncio.sleep(rng.uniform(0.055, 0.125))
            await page.mouse.up()

        await _click_rect(btn_rect, "Discard drafts")
        await asyncio.sleep(rng.uniform(0.75, 1.25))

        confirm_rect = await self._mgr._find_visible_rect(
            page,
            'button, [role="button"]',
            "Discard",
            exact=True,
            in_dialog=True,
            pick_last=True,
        )
        if confirm_rect is None:
            confirm_rect = await self._mgr._find_visible_rect(
                page,
                'button, [role="button"]',
                "Discard drafts",
                exact=True,
                in_dialog=True,
                pick_last=True,
            )

        if confirm_rect is None:
            return {"discarded": True, "confirmed": False}

        await _click_rect(confirm_rect, "Confirm Discard")
        await asyncio.sleep(rng.uniform(0.95, 1.45))
        return {"discarded": True, "confirmed": True}

    async def verify_customize_columns(
        self,
        session_id: str,
        metrics: Sequence[str],
        *,
        settle_timeout_s: float = 1.2,
    ) -> dict[str, Any]:
        """Verify diagnostic metric availability inside 'Customize columns' and cancel cleanly."""
        page = self._page(session_id)
        session = self._mgr._sessions.get(session_id)

        already_open = await page.evaluate(
            """() => Array.from(document.querySelectorAll('[role="dialog"], [aria-modal="true"]')).some(
                d => d.getBoundingClientRect().width > 0 && (d.innerText || '').toLowerCase().includes('customize columns')
            )"""
        )
        if not already_open:
            opened_via_pw = False
            if hasattr(page, "get_by_text"):
                try:
                    cols_loc = page.locator('button, [role="button"]').filter(has_text="Columns:").first
                    await cols_loc.click(timeout=4000)
                    cust_loc = page.get_by_text("Customize columns", exact=True).last
                    await cust_loc.wait_for(state="visible", timeout=4000)
                    await cust_loc.click(timeout=4000)
                    opened_via_pw = True
                except Exception:
                    opened_via_pw = False
            if not opened_via_pw:
                cols_rect = await page.evaluate(
                    """() => {
                        const els = Array.from(document.querySelectorAll('button, [role="button"], div'))
                            .filter(e => {
                                const r = e.getBoundingClientRect();
                                return r.width > 0 && r.height > 0 && (e.innerText || '').trim().toLowerCase().startsWith('columns:');
                            });
                        if (!els.length) return null;
                        const r = els[els.length - 1].getBoundingClientRect();
                        return {x: r.x, y: r.y, width: r.width, height: r.height};
                    }"""
                )
                if cols_rect is None:
                    raise TimeoutError("Columns dropdown button not found in Ads Manager toolbar.")
                cx = cols_rect["x"] + cols_rect["width"] / 2.0
                cy = cols_rect["y"] + cols_rect["height"] / 2.0
                await self._mgr._ensure_visual_cursor(page)
                if session is not None:
                    await self._mgr._human_bezier_move(page, session, cx, cy, target_width_px=float(cols_rect["width"]))
                    session.mouse_pos = (cx, cy)
                await page.mouse.click(cx, cy)

                cust_rect = None
                cust_deadline = asyncio.get_running_loop().time() + 3.0
                while asyncio.get_running_loop().time() < cust_deadline:
                    cust_rect = await self._mgr._find_visible_rect(
                        page, 'div, span, [role="menuitem"], [role="button"]', "Customize columns", exact=True, pick_last=True
                    )
                    if cust_rect is not None:
                        break
                    await asyncio.sleep(0.2)
                if cust_rect is None:
                    raise TimeoutError("'Customize columns' menu item did not appear.")
                kx = cust_rect["x"] + cust_rect["width"] / 2.0
                ky = cust_rect["y"] + cust_rect["height"] / 2.0
                if session is not None:
                    await self._mgr._human_bezier_move(page, session, kx, ky, target_width_px=float(cust_rect["width"]))
                    session.mouse_pos = (kx, ky)
                await page.mouse.click(kx, ky)

        wait_deadline = asyncio.get_running_loop().time() + max(3.0, settle_timeout_s * 2.0)
        sbox = None
        while asyncio.get_running_loop().time() < wait_deadline:
            sbox = await page.evaluate(
                """() => {
                    const ds = Array.from(document.querySelectorAll('[role="dialog"], [aria-modal="true"]'))
                        .filter(d => { const r = d.getBoundingClientRect(); return r.width > 0 && r.height > 0; });
                    if (!ds.length) return null;
                    const d = ds[ds.length - 1];
                    const inp = Array.from(d.querySelectorAll('input[type="text"], input[type="search"], input:not([type])'))
                        .find(el => { const r = el.getBoundingClientRect(); return r.width > 40 && r.height > 15; });
                    if (!inp) return null;
                    const r = inp.getBoundingClientRect();
                    return {x: r.x + r.width / 2.0, y: r.y + r.height / 2.0};
                }"""
            )
            if sbox is not None:
                break
            await asyncio.sleep(0.25)
        if sbox is None:
            # Fallback: use Playwright locator actionability click if raw coordinates missed the React portal item
            try:
                cust_loc = page.get_by_text("Customize columns", exact=True).last
                await cust_loc.click(timeout=3000)
                await asyncio.sleep(0.8)
                sbox = await page.evaluate(
                    """() => {
                        const ds = Array.from(document.querySelectorAll('[role="dialog"], [aria-modal="true"]'))
                            .filter(d => { const r = d.getBoundingClientRect(); return r.width > 0 && r.height > 0; });
                        if (!ds.length) return null;
                        const d = ds[ds.length - 1];
                        const inp = Array.from(d.querySelectorAll('input[type="text"], input[type="search"], input:not([type])'))
                            .find(el => { const r = el.getBoundingClientRect(); return r.width > 40 && r.height > 15; });
                        if (!inp) return null;
                        const r = inp.getBoundingClientRect();
                        return {x: r.x + r.width / 2.0, y: r.y + r.height / 2.0};
                    }"""
                )
            except Exception:
                sbox = None
        if sbox is None:
            raise TimeoutError("Visible search input not found inside Customize columns dialog.")

        search_loc = page.locator('[role="dialog"] input[placeholder*="Search for metrics" i]').last
        has_search_loc = await search_loc.count() > 0

        verified: list[str] = []
        missing: list[str] = []
        for metric in metrics:
            if has_search_loc:
                await search_loc.click()
                await search_loc.fill("")
                await search_loc.type(metric, delay=20)
            else:
                await page.mouse.click(sbox["x"], sbox["y"])
                await page.keyboard.press("Control+A")
                await page.keyboard.press("Backspace")
                await page.keyboard.type(metric, delay=20)

            deadline = asyncio.get_running_loop().time() + settle_timeout_s
            matched = False
            while asyncio.get_running_loop().time() < deadline:
                matched = await page.evaluate(
                    """(m) => {
                        const needle = m.trim().toLowerCase();
                        if (!needle) return false;
                        // Reject empty-result banners such as 'No metrics found for "<query>"'
                        const noResults = Array.from(document.querySelectorAll('div, span')).some(el => {
                            const r = el.getBoundingClientRect();
                            if (r.width <= 0 || r.height <= 0) return false;
                            const t = (el.innerText || '').trim().toLowerCase();
                            return t.startsWith('no metrics found');
                        });
                        if (noResults) return false;

                        // Check real metric rows/checkboxes/options inside Customize columns or portal dropdowns
                        return Array.from(
                            document.querySelectorAll('[role="checkbox"], [role="option"], [role="menuitem"], label, span, div')
                        ).some(el => {
                            const r = el.getBoundingClientRect();
                            if (r.width <= 0 || r.height <= 0) return false;
                            const t = (el.innerText || '').trim().toLowerCase();
                            if (!t || t.length >= 90 || t.startsWith('no metrics found')) return false;
                            if (!t.includes(needle)) return false;
                            const isControl = el.closest('label, [role="checkbox"], [role="row"], [role="option"], [role="menuitem"]') !== null;
                            const inPortal = r.x >= 250 && r.y >= 120;
                            return isControl || inPortal;
                        });
                    }""",
                    metric,
                )
                if matched:
                    break
                await asyncio.sleep(0.2)
            if matched:
                verified.append(metric)
            else:
                missing.append(metric)

        cancel_rect = await self._mgr._find_visible_rect(
            page, 'button, [role="button"]', "Cancel", exact=True, in_dialog=True, pick_last=True
        )
        cancelled = False
        if cancel_rect is not None:
            await page.mouse.click(
                cancel_rect["x"] + cancel_rect["width"] / 2.0,
                cancel_rect["y"] + cancel_rect["height"] / 2.0,
            )
            cancelled = True
            await asyncio.sleep(0.5)
        return {"verified_metrics": verified, "missing_metrics": missing, "cancelled_cleanly": cancelled}

    async def open_create_campaign_modal(
        self,
        session_id: str,
        *,
        objectives_to_verify: Sequence[str] = ("Leads", "App promotion"),
        cancel_after: bool = True,
    ) -> dict[str, Any]:
        """Read-only verification of Ads Manager '+ Create' objective modal (skips disabled save_view_button)."""
        page = self._page(session_id)
        session = self._mgr._sessions.get(session_id)

        clicked = False
        if hasattr(page, "get_by_role"):
            exact_create = page.get_by_role("button", name="Create", exact=True)
            cnt = await exact_create.count()
            for idx in range(cnt):
                cand = exact_create.nth(idx)
                try:
                    if (await cand.get_attribute("aria-disabled")) != "true" and await cand.is_visible():
                        await cand.click(timeout=5000)
                        clicked = True
                        break
                except PlaywrightError as exc:
                    logger.debug("open_create_campaign_modal candidate skipped: %s", exc)
                    continue

        if not clicked:
            create_rect = await page.evaluate(
                """() => {
                    const btns = Array.from(document.querySelectorAll('button, [role="button"]')).filter(el => {
                        const r = el.getBoundingClientRect();
                        if (r.width <= 0 || r.height <= 0) return false;
                        if (el.disabled || el.getAttribute('aria-disabled') === 'true') return false;
                        const surf = (el.getAttribute('data-surface') || '').toLowerCase();
                        if (surf.includes('save_view')) return false;
                        const t = (el.innerText || '').replace(/\\s+/g, ' ').trim().toLowerCase();
                        return t === 'create' || t === '+ create';
                    });
                    if (!btns.length) return null;
                    const r = btns[0].getBoundingClientRect();
                    return {x: r.x, y: r.y, width: r.width, height: r.height};
                }"""
            )
            if create_rect is None:
                raise TimeoutError("Enabled '+ Create' campaign button not found in Ads Manager toolbar.")

            cx = create_rect["x"] + create_rect["width"] / 2.0
            cy = create_rect["y"] + create_rect["height"] / 2.0
            await self._mgr._ensure_visual_cursor(page)
            if session is not None:
                await self._mgr._human_bezier_move(page, session, cx, cy, target_width_px=float(create_rect["width"]))
                session.mouse_pos = (cx, cy)
            await page.mouse.click(cx, cy)

        deadline = asyncio.get_running_loop().time() + 5.0
        modal_text = ""
        while asyncio.get_running_loop().time() < deadline:
            modal_text = await page.evaluate(
                """() => {
                    const ds = Array.from(document.querySelectorAll('[role="dialog"], [aria-modal="true"]'))
                        .filter(d => { const r = d.getBoundingClientRect(); return r.width > 200 && r.height > 200; });
                    return ds.length ? (ds[ds.length - 1].innerText || '') : '';
                }"""
            )
            if modal_text.strip():
                break
            await asyncio.sleep(0.25)

        lowered = modal_text.lower()
        found_objectives = [obj for obj in objectives_to_verify if obj.lower() in lowered]
        missing_objectives = [obj for obj in objectives_to_verify if obj.lower() not in lowered]

        cancelled = False
        if cancel_after:
            if hasattr(page, "get_by_role"):
                try:
                    dlg = page.get_by_role("dialog").last
                    c_btn = dlg.get_by_role("button", name="Cancel").last
                    await c_btn.click(timeout=5000)
                    await dlg.wait_for(state="hidden", timeout=8000)
                    cancelled = True
                except Exception:
                    cancelled = False
            if not cancelled:
                cancel_rect = await self._mgr._find_visible_rect(
                    page, 'button, [role="button"]', "Cancel", exact=True, in_dialog=True, pick_last=True
                )
                if cancel_rect is not None:
                    await page.mouse.click(
                        cancel_rect["x"] + cancel_rect["width"] / 2.0,
                        cancel_rect["y"] + cancel_rect["height"] / 2.0,
                    )
                    cancelled = True
                    await asyncio.sleep(0.5)

        return {
            "modal_opened": bool(modal_text.strip()),
            "found_objectives": found_objectives,
            "missing_objectives": missing_objectives,
            "cancelled_cleanly": cancelled,
        }

    async def inspect_commerce_manager_catalogs(
        self,
        session_id: str,
        bm_id: str,
    ) -> dict[str, Any]:
        """Read-only Commerce Manager inspection for live Commerce Account & Catalog IDs."""
        import re as _re

        page = self._page(session_id)
        numeric_bm = bm_id.strip()
        cm_url = f"https://business.facebook.com/commerce/?business_id={numeric_bm}"
        await self._mgr._async_navigate(session_id, cm_url)

        deadline = asyncio.get_running_loop().time() + 8.0
        body_text = ""
        while asyncio.get_running_loop().time() < deadline:
            body_text = await page.evaluate(
                "() => (document.body ? document.body.innerText : '').replace(/\\s+/g, ' ').trim()"
            )
            low = body_text.lower()
            if "catalog id:" in low or "commerce accounts" in low or "create a catalog" in low:
                break
            await asyncio.sleep(0.35)

        catalogs: list[dict[str, str]] = []
        for m in _re.finditer(r"([A-Za-z0-9_.\-]+)\s+Catalog ID:\s*(\d{8,20})", body_text):
            catalogs.append({"name": m.group(1).strip(), "catalog_id": m.group(2)})

        commerce_accounts = _re.findall(r"ID:\s*(\d{10,20})", body_text)
        return {
            "bm_id": numeric_bm,
            "url": getattr(page, "url", cm_url),
            "has_catalog_ui": "catalog" in body_text.lower() or "commerce" in body_text.lower(),
            "commerce_account_ids": commerce_accounts,
            "catalogs": catalogs,
            "snippet": body_text[:600],
        }

    async def inspect_events_manager_dataset(
        self,
        session_id: str,
        dataset_id: str,
        act_id: str,
    ) -> dict[str, Any]:
        """Read-only Events Manager inspection across Overview, Diagnostics, Test events & Traffic permissions."""
        page = self._page(session_id)
        session = self._mgr._sessions.get(session_id)
        numeric_act = act_id.strip().removeprefix("act_")
        numeric_ds = dataset_id.strip()
        overview_url = (
            f"https://eventsmanager.facebook.com/events_manager2/list/dataset/{numeric_ds}/overview?act={numeric_act}"
        )
        await self._mgr._async_navigate(session_id, overview_url)

        async def _wait_any_anchor(anchors: Sequence[str], timeout_s: float = 6.0) -> bool:
            deadline = asyncio.get_running_loop().time() + timeout_s
            while asyncio.get_running_loop().time() < deadline:
                for anchor in anchors:
                    if await self._wait_for_visible_text(page, anchor, timeout_ms=350):
                        return True
                await asyncio.sleep(0.25)
            return False

        async def _main_text() -> str:
            return await page.evaluate(
                """() => {
                    const mains = Array.from(document.querySelectorAll('[role="main"]'))
                        .filter(m => { const r = m.getBoundingClientRect(); return r.width > 200 && r.height > 200; });
                    let root = document.body;
                    if (mains.length) {
                        mains.sort((a, b) => {
                            const ra = a.getBoundingClientRect(), rb = b.getBoundingClientRect();
                            return (rb.width * rb.height) - (ra.width * ra.height);
                        });
                        root = mains[0];
                    }
                    return (root.innerText || '').replace(/\\u200b/g, '').trim().replace(/\\s+/g, ' ');
                }"""
            )

        await _wait_any_anchor(("Conversions API", "Event activities", "Dataset ID"), timeout_s=8.0)

        async def _click_tab(tab_label: str, anchors: Sequence[str]) -> bool:
            rect = await page.evaluate(
                """(lbl) => {
                    const els = Array.from(document.querySelectorAll('[role="tab"], a, button, [role="button"], div, span'))
                        .filter(el => {
                            const r = el.getBoundingClientRect();
                            if (r.width <= 0 || r.height <= 0) return false;
                            const t = (el.innerText || '').replace(/\\u200b/g, '').trim().replace(/\\s+/g, ' ');
                            return t.toLowerCase() === lbl.toLowerCase();
                        });
                    if (!els.length) return null;
                    els.sort((a, b) => {
                        const ra = a.getBoundingClientRect(), rb = b.getBoundingClientRect();
                        return (ra.width * ra.height) - (rb.width * rb.height);
                    });
                    const r = els[0].getBoundingClientRect();
                    return {x: r.x, y: r.y, width: r.width, height: r.height};
                }""",
                tab_label,
            )
            if rect is None:
                return False
            tx = rect["x"] + rect["width"] / 2.0
            ty = rect["y"] + rect["height"] / 2.0
            await self._mgr._ensure_visual_cursor(page)
            if session is not None:
                await self._mgr._human_bezier_move(page, session, tx, ty, target_width_px=float(rect["width"]))
                session.mouse_pos = (tx, ty)
            await self._mgr._visual_cursor_badge(page, tx, ty, tab_label, "#e11d48")
            await asyncio.sleep(0.15)
            await page.mouse.click(tx, ty)
            await _wait_any_anchor(anchors, timeout_s=6.0)
            return True

        ov_txt = await _main_text()
        overview_data = await page.evaluate(
            """(txt) => {
                const rows = Array.from(document.querySelectorAll('[role="row"]'))
                    .filter(r => r.getBoundingClientRect().width > 0 && /pageview|purchase|viewcontent|addtocart/i.test(r.innerText || ''));
                return {
                    url: location.href,
                    has_capi_pixel: txt.includes('Conversions API') && txt.includes('Meta Pixel'),
                    no_connected_catalogs: txt.includes('No connected catalogs'),
                    events_count: rows.length,
                    snippet: txt.slice(0, 650),
                };
            }""",
            ov_txt,
        )

        diag_ok = await _click_tab("Diagnostics", ("Active errors", "No errors at this time"))
        diag_text = (await _main_text())[:650]

        te_ok = await _click_tab("Test events", ("Test your events", "Test Events"))
        te_text = (await _main_text())[:650]

        set_ok = await _click_tab("Settings", ("Dataset ID", "Manage Meta Pixel settings"))
        pixel_settings = await page.evaluate(
            """() => {
                const mains = Array.from(document.querySelectorAll('[role="main"]'))
                    .filter(m => { const r = m.getBoundingClientRect(); return r.width > 200 && r.height > 200; });
                const root = mains.length ? mains[0] : document.body;
                const toggles = Array.from(root.querySelectorAll('[role="switch"], input[type="checkbox"]'))
                    .filter(el => el.getBoundingClientRect().width > 0)
                    .map(el => {
                        const row = el.closest('[role="listitem"], div') || el.parentElement;
                        return {
                            label: (el.getAttribute('aria-label') || (row ? row.innerText : '') || '').replace(/\\s+/g, ' ').trim().slice(0, 120),
                            checked: el.getAttribute('aria-checked') !== null ? el.getAttribute('aria-checked') === 'true' : Boolean(el.checked),
                        };
                    });
                return toggles.slice(0, 12);
            }"""
        )

        await page.mouse.move(700, 450)
        for _ in range(5):
            await page.mouse.wheel(0, 450)
            await asyncio.sleep(0.25)
        full_set_txt = await _main_text()
        tp_idx = full_set_txt.lower().find("traffic permissions")
        tp_text = (
            full_set_txt[max(0, tp_idx - 40) : tp_idx + 550]
            if tp_idx >= 0
            else full_set_txt[:650]
        )

        return {
            "dataset_id": numeric_ds,
            "overview": overview_data,
            "diagnostics": {"clicked": diag_ok, "no_errors": "no errors at this time" in diag_text.lower(), "snippet": diag_text},
            "test_events": {"clicked": te_ok, "snippet": te_text},
            "pixel_settings": {"toggles": pixel_settings},
            "traffic_permissions": {"clicked": set_ok, "has_allow_list": "allow list" in tp_text.lower(), "snippet": tp_text},
        }

    async def open_all_tools_item(
        self,
        session_id: str,
        item_text: str,
        *,
        max_scrolls: int = 6,
    ) -> dict[str, Any]:
        """Open 'All tools', scroll inner overlay to safe viewport band, verify unoccluded, and click."""
        page = self._page(session_id)
        session = self._mgr._sessions.get(session_id)

        overlay_open = await page.evaluate(
            """() => !!Array.from(document.querySelectorAll('a, div, span')).find(
                e => {
                    const r = e.getBoundingClientRect();
                    return (e.innerText || '').trim() === 'Meta Business Suite' && r.width > 0 && r.height > 0 && r.x >= 280 && r.y >= 0;
                }
            )"""
        )
        if not overlay_open:
            await self.navigate_left_nav(session_id, "All tools")
            await asyncio.sleep(0.9)

        target_rect: dict[str, Any] | None = None
        last_probe: dict[str, Any] = {}
        for attempt in range(max_scrolls + 1):
            probe = await page.evaluate(
                """(txt) => {
                    const vh = window.innerHeight || 720;
                    const maxY = Math.min(560, vh - 120);
                    const matches = Array.from(document.querySelectorAll('a, [role="link"], [role="button"], div, span'))
                        .filter(el => {
                            const r = el.getBoundingClientRect();
                            return r.width > 0 && r.height > 0 && r.x >= 280
                                && (el.innerText || '').replace(/\\u200b/g, '').trim().toLowerCase() === txt.toLowerCase();
                        });
                    if (!matches.length) return {found: false};
                    const el = matches[matches.length - 1];
                    const r = el.getBoundingClientRect();
                    const inBand = r.y >= 120 && r.y <= maxY;
                    if (inBand) {
                        const cx = r.x + r.width / 2.0;
                        const cy = r.y + r.height / 2.0;
                        const hit = document.elementFromPoint(cx, cy);
                        const box = el.closest('a, [role="link"], [role="button"], [role="menuitem"], [tabindex="0"]') || el.parentElement || el;
                        const unoccluded = !!hit && (
                            hit === el || el.contains(hit) || hit.contains(el) || box.contains(hit)
                            || matches.some(m => {
                                const mr = m.getBoundingClientRect();
                                return Math.abs(mr.y - r.y) < 30 && (m.contains(hit) || hit.contains(m));
                            })
                        );
                        return {found: true, inBand: true, unoccluded, hitTag: hit ? hit.tagName : null, boxTag: box.tagName, rect: {x: r.x, y: r.y, width: r.width, height: r.height}};
                    }
                    // Scroll inner All tools container with behavior: 'instant'
                    let scrolled = false;
                    let scroller = el.parentElement;
                    while (scroller && scroller !== document.body) {
                        const st = window.getComputedStyle(scroller);
                        if ((st.overflowY === 'auto' || st.overflowY === 'scroll' || st.overflowY === 'overlay')
                            && scroller.scrollHeight > scroller.clientHeight) {
                            scroller.scrollBy({top: r.y - 240, behavior: 'instant'});
                            scrolled = true;
                            break;
                        }
                        scroller = scroller.parentElement;
                    }
                    if (!scrolled) {
                        el.scrollIntoView({block: 'center', behavior: 'instant'});
                    }
                    return {found: true, inBand: false, y: r.y};
                }""",
                item_text,
            )
            last_probe = probe
            if probe.get("found") and probe.get("inBand") and probe.get("unoccluded"):
                target_rect = probe["rect"]
                break
            if attempt < max_scrolls:
                if not probe.get("found"):
                    await page.mouse.move(650, 340)
                    await page.mouse.wheel(0, 360)
                elif probe.get("y") is not None:
                    await page.mouse.move(650, 340)
                    await page.mouse.wheel(0, int(float(probe["y"]) - 240))
            await asyncio.sleep(0.35)

        if target_rect is None:
            raise TimeoutError(
                f"All tools item '{item_text}' not found in unoccluded viewport band after {max_scrolls} scrolls (last_probe={last_probe})."
            )

        tx = target_rect["x"] + target_rect["width"] / 2.0
        ty = target_rect["y"] + target_rect["height"] / 2.0
        await self._mgr._ensure_visual_cursor(page)
        if session is not None:
            await self._mgr._human_bezier_move(
                page, session, tx, ty, target_width_px=float(target_rect["width"])
            )
            session.mouse_pos = (tx, ty)
        else:
            await page.mouse.move(tx, ty)
        await self._mgr._visual_cursor_badge(page, tx, ty, item_text, "#e11d48")
        await asyncio.sleep(0.2)
        await page.mouse.click(tx, ty)
        await asyncio.sleep(1.5)
        return {"ok": True, "item_text": item_text, "url": page.url}

    async def navigate_rules_tab(
        self,
        session_id: str,
        tab: Literal["management", "activity"] = "activity",
    ) -> dict[str, Any]:
        """Hover-expand the collapsed Automated Rules left rail and click 'Automated rules' or 'Activity'."""
        page = self._page(session_id)
        session = self._mgr._sessions.get(session_id)
        target_label = "Activity" if tab == "activity" else "Automated rules"

        await self._mgr._async_hover(
            session_id,
            x=24.0,
            y=140.0,
            dwell_range_s=(0.45, 0.75),
            label=f"HOVER: Rules rail -> {target_label}",
            timeout_ms=10000,
        )
        await asyncio.sleep(0.5)

        rect = await page.evaluate(
            """(lbl) => {
                const els = Array.from(document.querySelectorAll('div, a, span, [role="button"]'))
                    .filter(e => {
                        const r = e.getBoundingClientRect();
                        if (r.width <= 0 || r.height <= 0 || r.x > 260) return false;
                        const t = (e.innerText || e.getAttribute('aria-label') || '').replace(/\\u200b/g, '').trim();
                        return t.toLowerCase() === lbl.toLowerCase();
                    });
                if (!els.length) return null;
                const el = els[els.length - 1];
                const r = el.getBoundingClientRect();
                return {x: r.x, y: r.y, width: r.width, height: r.height};
            }""",
            target_label,
        )
        if rect is None:
            raise TimeoutError(f"Rules sub-rail tab '{target_label}' not found after left-rail hover.")

        tx = rect["x"] + rect["width"] / 2.0
        ty = rect["y"] + rect["height"] / 2.0
        await self._mgr._ensure_visual_cursor(page)
        if session is not None:
            await self._mgr._human_bezier_move(page, session, tx, ty, target_width_px=float(rect["width"]))
            session.mouse_pos = (tx, ty)
        else:
            await page.mouse.move(tx, ty)
        await self._mgr._visual_cursor_badge(page, tx, ty, target_label, "#e11d48")
        await asyncio.sleep(0.2)
        await page.mouse.click(tx, ty)
        await asyncio.sleep(2.0)
        return {"ok": True, "tab": tab, "label": target_label, "url": page.url}

    async def inspect_billing_hub(
        self,
        session_id: str,
        act_id: str,
        *,
        timeout_s: float = 15.0,
    ) -> dict[str, Any]:
        """Read-only parser for Meta Billing & Payments settings."""
        numeric_id = act_id.removeprefix("act_").strip()
        target_url = (
            "https://business.facebook.com/latest/billing_hub/payment_settings/"
            f"?payment_account_id={numeric_id}&asset_id={numeric_id}"
        )
        await self._mgr._async_navigate(session_id, target_url)
        body = await self.safe_body_text(
            session_id, timeout_s=timeout_s, wait_for_text="Currency"
        )
        page = self._page(session_id)

        def _extract_field(pattern: str) -> str | None:
            match = re.search(pattern, body, flags=re.IGNORECASE | re.MULTILINE)
            if not match:
                return None
            value = match.group(1).strip()
            return value if value else None

        daily_limit = _extract_field(
            r"Daily spending limit(?:\s*\([^)]*\))?\s*[:\n]+\s*([^\n]+)"
        )
        currency = _extract_field(r"Currency\s*[:\n]+\s*([^\n]+)")
        business_name = _extract_field(r"Business name\s*[:\n]+\s*([^\n]+)")
        address = _extract_field(r"Address\s*[:\n]+\s*([^\n]+)")
        tax_id = _extract_field(r"Tax ID\s*[:\n]+\s*([^\n]+)")

        no_methods = bool(
            re.search(r"haven['’]t added any payment methods|no payment methods", body, re.IGNORECASE)
        )
        if no_methods:
            payment_methods_count: int | None = 0
        else:
            card_hits = re.findall(
                r"(?:Visa|Mastercard|American Express|Amex|PayPal)\s*[•*·-]{0,4}\s*\d{4}",
                body,
                flags=re.IGNORECASE,
            )
            payment_methods_count = len(card_hits) if card_hits else None

        restriction_match = re.search(
            r"([^\n]*(?:outside|restricted|cannot be used|not supported|temporarily unavailable)[^\n]*)",
            body,
            flags=re.IGNORECASE,
        )
        restriction_notice = restriction_match.group(1).strip() if restriction_match else None

        return {
            "ok": bool(body),
            "act_id": f"act_{numeric_id}",
            "url": page.url,
            "currency": currency,
            "daily_spending_limit": daily_limit,
            "payment_methods_count": payment_methods_count,
            "business_name": business_name,
            "address": address,
            "tax_id": tax_id,
            "restriction_notice": restriction_notice,
        }

    async def inspect_business_support_home(
        self,
        session_id: str,
        act_id: str,
        *,
        timeout_s: float = 15.0,
        snippet_chars: int = 600,
    ) -> dict[str, Any]:
        """Read-only parser for Business Support Home account health and cases."""
        numeric_id = act_id.removeprefix("act_").strip()
        target_url = f"https://business.facebook.com/business-support-home/?asset_id={numeric_id}"
        await self._mgr._async_navigate(session_id, target_url)
        body = await self.safe_body_text(
            session_id, timeout_s=timeout_s, wait_for_text="Your support cases"
        )
        page = self._page(session_id)

        window_match = re.search(
            r"Recent account issues[^\n]*\n\s*(?:In last \d+ days\s*)?\(([^)]+)\)",
            body,
            flags=re.IGNORECASE,
        )
        recent_issues_window = window_match.group(1).strip() if window_match else None
        no_support_cases = bool(re.search(r"\bNo support cases\b", body, flags=re.IGNORECASE))

        return {
            "ok": bool(body),
            "act_id": f"act_{numeric_id}",
            "url": page.url,
            "recent_issues_window": recent_issues_window,
            "no_support_cases": no_support_cases,
            "snippet": body[:snippet_chars],
        }

    async def inspect_special_ad_categories(
        self,
        session_id: str,
        *,
        campaign_name: str | None = None,
        timeout_ms: int = 20000,
        max_chars: int = 400,
    ) -> dict[str, Any]:
        """Open campaign edit drawer, inspect Special Ad Categories read-only, and close cleanly."""
        open_res = await self.open_campaign_edit_drawer(
            session_id,
            campaign_name=campaign_name,
            wait_card_texts=("Special Ad Categories", "Campaign bid strategy"),
            timeout_ms=timeout_ms,
        )
        if not open_res.get("ok"):
            return {
                "ok": False,
                "special_ad_categories_snippet": "",
                "open_result": open_res,
                "close_result": None,
            }

        page = self._page(session_id)
        snippet = ""
        close_res: dict[str, Any] | None = None
        try:
            await self.scroll_drawer_to_text(
                session_id,
                "Special Ad Categories",
                exact=False,
            )
            snippet = await self._extract_card_snippet(
                page,
                "Special Ad Categories",
                exact=False,
                max_chars=max_chars,
            )
        finally:
            close_res = await self.close_edit_drawer_cleanly(session_id)

        return {
            "ok": bool(snippet),
            "campaign_name": campaign_name,
            "hydrated_card_text": open_res.get("hydrated_card_text"),
            "special_ad_categories_snippet": snippet,
            "close_result": close_res,
        }

    async def inspect_adset_delivery_and_languages(
        self,
        session_id: str,
        *,
        campaign_name: str | None = None,
        timeout_ms: int = 20000,
        max_chars: int = 320,
    ) -> dict[str, Any]:
        """Inspect Ad Set Budget scheduling, Locations, and Ad Languages read-only using exact heading matches."""
        open_res = await self.open_campaign_edit_drawer(
            session_id,
            campaign_name=campaign_name,
            wait_card_texts=("Campaign name", "Campaign bid strategy", "Special Ad Categories"),
            timeout_ms=timeout_ms,
        )
        if not open_res.get("ok"):
            return {"ok": False, "open_result": open_res, "close_result": None}

        page = self._page(session_id)
        budget_scheduling = ""
        locations = ""
        languages = ""
        close_res: dict[str, Any] | None = None
        try:
            await self.switch_to_adset_panel(session_id)
            await self.scroll_drawer_to_text(session_id, "Budget scheduling", exact=True)
            budget_scheduling = await self._extract_card_snippet(
                page, "Budget scheduling", exact=True, max_chars=max_chars
            )
            await self.scroll_drawer_to_text(session_id, "Locations", exact=True)
            locations = await self._extract_card_snippet(
                page, "Locations", exact=True, max_chars=max_chars
            )
            await self.switch_to_ad_panel(session_id)
            await self.scroll_drawer_to_text(session_id, "Languages", exact=True)
            languages = await self._extract_card_snippet(
                page, "Languages", exact=True, max_chars=max_chars
            )
        finally:
            close_res = await self.close_edit_drawer_cleanly(session_id)

        return {
            "ok": bool(locations or languages or budget_scheduling),
            "budget_scheduling": budget_scheduling,
            "locations": locations,
            "languages": languages,
            "close_result": close_res,
        }
