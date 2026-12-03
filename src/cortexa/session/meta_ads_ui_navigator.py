"""Reusable human-behavior Meta Ads Manager UI Navigator for Automata / Cortexa.

Strictly read-only / non-destructive navigation helpers wrapping LiveMCPSessionManager
(zero Graph API calls, zero page.goto() SPA reloads, zero Publish clicks).
"""

from __future__ import annotations

import asyncio
import random
from typing import Any, Literal, Protocol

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

    async def open_campaign_edit_drawer(
        self,
        session_id: str,
        *,
        campaign_name: str | None = None,
        wait_card_text: str = "Campaign bid strategy",
        timeout_ms: int = 20000,
    ) -> dict[str, Any]:
        """Select a campaign row checkbox, click Edit, and wait for skeleton card hydration."""
        page = self._page(session_id)
        await self.dismiss_create_view(session_id)

        if campaign_name:
            checkbox_sel = (
                f'[role="row"]:has-text("{campaign_name}") input[type="checkbox"], '
                f'[role="row"]:has-text("{campaign_name}") [role="checkbox"]'
            )
        else:
            checkbox_sel = "input[type='checkbox']:not([aria-label*='all'])"

        cb_loc = await self._first_visible(page, checkbox_sel)
        if cb_loc is None:
            raise RuntimeError(f"Visible campaign checkbox not found for selector: {checkbox_sel}")
        already_checked = await cb_loc.evaluate(
            """(el) => Boolean(el.checked) || el.getAttribute('aria-checked') === 'true'"""
        )
        if not already_checked:
            await self._mgr._async_click(
                session_id,
                selector=checkbox_sel,
                label=f"CHECK: {campaign_name or 'Campaign row'}",
                timeout_ms=8000,
            )
            await asyncio.sleep(0.35)

        edit_selectors = (
            '[role="button"]:has-text("Edit")',
            'button:has-text("Edit")',
            ':text-is("Edit")',
        )
        clicked_edit = False
        for sel in edit_selectors:
            if await self._has_visible(page, sel):
                await self._mgr._async_click(
                    session_id,
                    selector=sel,
                    label="CLICK: Edit drawer",
                    timeout_ms=8000,
                )
                clicked_edit = True
                break

        if not clicked_edit:
            raise RuntimeError("Could not locate visible toolbar 'Edit' button after selecting campaign.")

        ready = await self._wait_for_visible_text(page, wait_card_text, timeout_ms=timeout_ms)
        if not ready:
            raise TimeoutError(
                f"Campaign Edit drawer opened, but card text '{wait_card_text}' did not appear within {timeout_ms}ms."
            )

        return {
            "ok": True,
            "drawer_open": True,
            "campaign_name": campaign_name,
            "hydrated_card_text": wait_card_text,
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

        await asyncio.sleep(0.35)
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

        await asyncio.sleep(0.35)
        return {
            "ok": True,
            "tab_name": tab_name,
            "selector": selected_selector,
            "url": page.url,
            "spa_no_reload": True,
            "selected_confirmed": selected_confirmed,
        }
