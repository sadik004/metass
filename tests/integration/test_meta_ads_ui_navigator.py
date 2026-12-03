from __future__ import annotations

import asyncio
from typing import Any

from cortexa.session.meta_ads_ui_navigator import MetaAdsUiNavigator


class _StubLocator:
    def __init__(self, visible: bool = True, checked: bool = False, selected: str = "true") -> None:
        self._visible = visible
        self._checked = checked
        self._selected = selected

    @property
    def first(self) -> _StubLocator:
        return self

    @property
    def last(self) -> _StubLocator:
        return self

    def nth(self, _idx: int) -> _StubLocator:
        return self

    async def count(self) -> int:
        return 1 if self._visible else 0

    async def is_visible(self) -> bool:
        return self._visible

    async def evaluate(self, _js: str) -> bool:
        return self._checked

    async def bounding_box(self) -> dict[str, float]:
        return {"x": 100.0, "y": 200.0, "width": 80.0, "height": 32.0}

    async def get_attribute(self, name: str) -> str | None:
        if name == "aria-selected":
            return self._selected
        return None


class _StubPage:
    def __init__(self, visible_texts: set[str], visible_selectors: set[str]) -> None:
        self.url = "https://adsmanager.facebook.com/adsmanager/manage/campaigns?act=315927032853094"
        self._visible_texts = visible_texts
        self._visible_selectors = visible_selectors

    def locator(self, selector: str) -> _StubLocator:
        return _StubLocator(visible=any(k in selector for k in self._visible_selectors))

    def get_by_text(self, text: str, exact: bool = False) -> _StubLocator:
        return _StubLocator(visible=(text in self._visible_texts))


class _StubSession:
    def __init__(self, page: _StubPage) -> None:
        self.page = page


class _StubManager:
    def __init__(self, page: _StubPage) -> None:
        self._sess = _StubSession(page)
        self.clicks: list[dict[str, Any]] = []

    def _get_session_or_raise(self, _session_id: str) -> _StubSession:
        return self._sess

    async def _async_click(self, session_id: str, selector: str | None = None, **kwargs: Any) -> dict[str, Any]:
        self.clicks.append({"session_id": session_id, "selector": selector, **kwargs})
        return {"status": "CLICKED"}

    async def _async_hover(self, session_id: str, selector: str | None = None, **kwargs: Any) -> dict[str, Any]:
        return {"status": "HOVERED"}


def test_meta_ads_ui_navigator_edit_adset_close_and_tab_switch() -> None:
    page = _StubPage(
        visible_texts={"Campaign bid strategy", "Performance goal", "Publish draft items?"},
        visible_selectors={"Create view", "checkbox", "Edit", "Next", "Close", "Ad sets"},
    )
    mgr = _StubManager(page)
    nav = MetaAdsUiNavigator(mgr)

    res_open = asyncio.run(nav.open_campaign_edit_drawer("meta_ch5"))
    assert res_open["drawer_open"] is True
    assert res_open["hydrated_card_text"] == "Campaign bid strategy"

    res_adset = asyncio.run(nav.switch_to_adset_panel("meta_ch5"))
    assert res_adset["panel"] == "adset"
    assert res_adset["hydrated_text"] == "Performance goal"

    res_close = asyncio.run(nav.close_edit_drawer_cleanly("meta_ch5"))
    assert res_close["drawer_closed"] is True
    assert res_close["publish_draft_modal_dismissed"] is True

    res_tab = asyncio.run(nav.switch_table_tab("meta_ch5", "Ad sets"))
    assert res_tab["spa_no_reload"] is True
    assert res_tab["tab_name"] == "Ad sets"
