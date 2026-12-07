from __future__ import annotations

import asyncio
from typing import Any

from cortexa.session.meta_ads_ui_navigator import MetaAdsUiNavigator


class _StubLocator:
    def __init__(self, visible: bool = True, checked: bool = False, selected: str = "true", bbox: dict[str, float] | None = None, text: str = "card snippet") -> None:
        self._visible = visible
        self._checked = checked
        self._selected = selected
        self._bbox = bbox or {"x": 520.0, "y": 240.0, "width": 120.0, "height": 28.0}
        self._text = text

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

    async def evaluate(self, _js: str, *_args: Any) -> Any:
        if "innerText" in _js or "querySelectorAll" in _js:
            return self._text
        return self._checked

    async def bounding_box(self) -> dict[str, float]:
        return dict(self._bbox)

    async def inner_text(self) -> str:
        return self._text

    async def get_attribute(self, name: str) -> str | None:
        if name == "aria-selected":
            return self._selected
        return None


class _StubKeyboard:
    def __init__(self) -> None:
        self.events: list[tuple[str, str]] = []

    async def down(self, key: str) -> None:
        self.events.append(("down", key))

    async def up(self, key: str) -> None:
        self.events.append(("up", key))


class _StubPage:
    def __init__(self, visible_texts: set[str], visible_selectors: set[str]) -> None:
        self.url = "https://adsmanager.facebook.com/adsmanager/manage/campaigns?act=315927032853094"
        self.viewport_size = {"width": 1280, "height": 800}
        self.keyboard = _StubKeyboard()
        self._visible_texts = visible_texts
        self._visible_selectors = visible_selectors

    def locator(self, selector: str) -> _StubLocator:
        return _StubLocator(visible=any(k in selector for k in self._visible_selectors))

    def get_by_text(self, text: str, exact: bool = False) -> _StubLocator:
        return _StubLocator(visible=(text in self._visible_texts), text=f"{text} card details")

    async def evaluate(self, _js: str, arg: Any = None) -> Any:
        if arg is not None:
            return [f"{arg} option"]
        return []


class _StubSession:
    def __init__(self, page: _StubPage) -> None:
        self.page = page


class _StubManager:
    def __init__(self, page: _StubPage) -> None:
        self._sess = _StubSession(page)
        self.clicks: list[dict[str, Any]] = []
        self.typed: list[dict[str, Any]] = []
        self.wheel_scrolls: list[dict[str, Any]] = []
        self.closed_sessions: list[str] = []

    def _get_session_or_raise(self, _session_id: str) -> _StubSession:
        return self._sess

    async def _get_viewport_size(self, _page: Any) -> tuple[float, float]:
        return (1280.0, 800.0)

    async def _async_open_session(self, url: str, **_kwargs: Any) -> dict[str, Any]:
        return {"session_id": "meta_v2", "url": url}

    async def _async_close_session(self, session_id: str) -> dict[str, Any]:
        self.closed_sessions.append(session_id)
        return {"status": "CLOSED", "session_id": session_id}

    async def _async_navigate(self, _session_id: str, url: str) -> dict[str, Any]:
        self._sess.page.url = url
        return {"status": "NAVIGATED", "url": url}

    async def _async_click(self, session_id: str, selector: str | None = None, **kwargs: Any) -> dict[str, Any]:
        self.clicks.append({"session_id": session_id, "selector": selector, **kwargs})
        return {"status": "CLICKED"}

    async def _async_hover(self, session_id: str, selector: str | None = None, **kwargs: Any) -> dict[str, Any]:
        return {"status": "HOVERED"}

    async def _async_type_text(self, session_id: str, text: str, **kwargs: Any) -> dict[str, Any]:
        self.typed.append({"session_id": session_id, "text": text, **kwargs})
        return {"status": "TYPED", "chars": len(text)}

    async def _async_human_wheel_scroll(self, session_id: str, delta_y: float, **kwargs: Any) -> dict[str, Any]:
        self.wheel_scrolls.append({"session_id": session_id, "delta_y": delta_y, **kwargs})
        return {"status": "SCROLLED", "total_delta_y": delta_y}

    @staticmethod
    async def _verify_unoccluded_target(_loc: Any, _tx: float, _ty: float, **_kwargs: Any) -> dict[str, Any]:
        return {"ok": True, "reason": "stub_ok"}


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



def test_meta_ads_ui_navigator_v2_session_ad_panel_popover_and_drawer_audit() -> None:
    page = _StubPage(
        visible_texts={
            "Campaigns",
            "Campaign bid strategy",
            "Performance goal",
            "Ad setup",
            "Special Ad Categories",
            "Dynamic creative",
            "URL parameters",
            "Publish draft items?",
        },
        visible_selectors={
            "Create view",
            "checkbox",
            "Edit",
            "Next",
            "Close",
            "Ad sets",
            "Breakdown",
            'input[placeholder="Search"]',
            "Advertising settings",
            "New Sales Ad",
        },
    )
    mgr = _StubManager(page)
    nav = MetaAdsUiNavigator(mgr)

    async def _run() -> None:
        async with nav.ads_manager_session("act_315927032853094") as (sid, _p):
            brk = await nav.open_breakdown_and_search(sid, "Placement")
            assert brk["typed_human"] is True
            assert brk["matches"] == ["Placement option"]

            # Popover selector unmounted in stub -> popover_unmounted=True
            pop = await nav.dismiss_popover(sid, popover_selector='[role="nonexistent"]')
            assert pop["ok"] is True
            assert pop["popover_unmounted"] is True
            assert ("down", "Escape") in page.keyboard.events

            left = await nav.navigate_left_nav(sid, "Advertising settings")
            assert left["expanded_via_hover"] is True

            report = await nav.audit_drawer_cards(
                sid,
                campaign_name="New Sales Campaign",
                adset_name="New Sales Ad Set",
                ad_name="New Sales Ad",
                campaign_cards=["Special Ad Categories"],
                adset_cards=["Dynamic creative"],
                ad_cards=["Ad setup", "URL parameters"],
            )
            assert report["ok"] is True
            assert report["drawer_closed"] is True
            assert report["campaign_cards"]["Special Ad Categories"]["found"] is True
            assert report["adset_cards"]["Dynamic creative"]["found"] is True
            assert report["ad_cards"]["Ad setup"]["found"] is True
            assert report["ad_cards"]["URL parameters"]["found"] is True

        assert mgr.closed_sessions == ["meta_v2"]

    asyncio.run(_run())


def test_ch13_velocity_breaker_adsets_alias_and_ambiguity_guard() -> None:
    from decimal import Decimal
    import pytest
    from pydantic import ValidationError
    from cortexa.session.chapter13_automation_velocity_guardrail_auditor import (
        AdSetVelocityTelemetry,
        Chapter13AutomationVelocityAuditor,
        VelocityBreakerInput,
    )

    adset = AdSetVelocityTelemetry(
        adset_id="adset_alias_sitedown",
        today_spend_usd=Decimal("55.00"),
        today_link_clicks=42,
        today_landing_page_views=1,
    )
    # Alias ad_sets= must populate adsets cleanly and keep JSON key "adsets"
    inp = VelocityBreakerInput(ad_sets=(adset,))
    assert len(inp.adsets) == 1
    assert "adsets" in inp.model_dump()
    report = Chapter13AutomationVelocityAuditor().audit_velocity_breakers(inp)
    assert report.site_down_triggered_adsets == ("adset_alias_sitedown",)

    # Simultaneous adsets + ad_sets must raise ValidationError
    with pytest.raises(ValidationError):
        VelocityBreakerInput(adsets=(adset,), ad_sets=(adset,))


def test_ch14_personal_ad_account_outside_bm_blocks_scaling() -> None:
    from cortexa.session.chapter14_annual_growth_blueprint_auditor import (
        Chapter14AnnualGrowthBlueprintAuditor,
        Chapter14AnnualGrowthBlueprintInput,
        ClientScalingInput,
    )

    auditor = Chapter14AnnualGrowthBlueprintAuditor()
    report = auditor.run_audit(
        Chapter14AnnualGrowthBlueprintInput(
            ad_account_id="act_315927032853094",
            client_scaling=ClientScalingInput(ad_account_inside_client_bm=False),
        )
    )
    assert report.overall_passed is False
    assert report.scaling_blocked is True
    assert any("CLIENT_PERSONAL_AD_ACCOUNT_OUTSIDE_BM" in f for f in report.priority_fix_plan)


def test_ch15_prod_test_event_code_hard_block_and_auditor_scaling_blocks() -> None:
    from decimal import Decimal
    from pathlib import Path
    import pytest
    import cortexa.contracts
    _ext_contracts = Path(r"E:\Cortexa\src\cortexa\contracts")
    if _ext_contracts.exists() and str(_ext_contracts) not in cortexa.contracts.__path__:
        cortexa.contracts.__path__.append(str(_ext_contracts))
    from cortexa.contracts.meta_ads_models import CapiDispatchRequestDTO, CapiEventDTO, CapiUserDataDTO
    from cortexa.gateways.meta_capi import MetaCapiDispatcher
    from cortexa.session.chapter15_sgtm_datalayer_dedup_auditor import (
        Chapter15SgtmDatalayerDedupAuditor,
        Chapter15SgtmDatalayerDedupInput,
        SgtmInfraCnameInput,
        SgtmPreviewValidationInput,
    )

    class _NoCallClient:
        def __init__(self) -> None:
            self.calls = 0

        def request(self, *args: object, **kwargs: object) -> dict[str, object]:
            self.calls += 1
            return {"events_received": 1}

    client = _NoCallClient()
    gw = MetaCapiDispatcher(client)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="test_event_code"):
        req = CapiDispatchRequestDTO(
            pixel_id="1174315501626270",
            is_production=True,
            test_event_code="TEST12345",
            events=(
                CapiEventDTO(
                    event_name="Purchase",
                    event_time=1796220000,
                    event_id="ORD_98452",
                    event_source_url="https://metrics.deshitech.com/checkout",
                    user_data=CapiUserDataDTO(),
                ),
            ),
        )
        gw.dispatch_web_events(req)
    assert client.calls == 0

    auditor = Chapter15SgtmDatalayerDedupAuditor()
    r_leak = auditor.run_audit(
        Chapter15SgtmDatalayerDedupInput(
            ad_account_id="act_315927032853094",
            sgtm_preview=SgtmPreviewValidationInput(test_event_code_present=True),
        )
    )
    assert r_leak.scaling_blocked is True
    assert any("PREVIEW_PROD_TEST_EVENT_CODE_LEAK" in f for f in r_leak.priority_fix_plan)

    r_infra = auditor.run_audit(
        Chapter15SgtmDatalayerDedupInput(
            ad_account_id="act_315927032853094",
            sgtm_infra=SgtmInfraCnameInput(
                server_container_url="https://gtm-track.stape.io",
                root_domain="deshitech.com",
            ),
        )
    )
    assert r_infra.scaling_blocked is True
    assert any("INFRA_THIRD_PARTY_DOMAIN_LEAK" in f for f in r_infra.priority_fix_plan)


def test_ch16_itp_and_three_tab_prod_leak_block_scaling() -> None:
    from decimal import Decimal
    from cortexa.session.chapter16_itp_bot_crm_emq_auditor import (
        Chapter16ItpBotCrmEmqAuditor,
        Chapter16ItpBotCrmEmqInput,
        LiveThreeTabDebugInput,
        SafariItpCookieInput,
    )

    auditor = Chapter16ItpBotCrmEmqAuditor()
    rep = auditor.run_audit(
        Chapter16ItpBotCrmEmqInput(
            ad_account_id="act_315927032853094",
            safari_itp=SafariItpCookieInput(
                ios_safari_traffic_pct=Decimal("34.00"),
                stape_cookie_keeper_enabled=False,
            ),
            live_three_tab_debug=LiveThreeTabDebugInput(prod_test_event_code_present=True),
        )
    )
    assert rep.overall_passed is False
    assert rep.scaling_blocked is True
    assert any("ITP_COOKIE_KEEPER_DISABLED" in f for f in rep.priority_fix_plan)
    assert any("DEBUG_PROD_TEST_CODE_LEAK" in f for f in rep.priority_fix_plan)


def test_ch17_customize_columns_and_create_modal_guards() -> None:
    class _Ch17Mouse:
        def __init__(self) -> None:
            self.clicks: list[tuple[float, float]] = []

        async def click(self, x: float, y: float) -> None:
            self.clicks.append((x, y))

        async def move(self, _x: float, _y: float) -> None:
            return None

    class _Ch17SearchLoc(_StubLocator):
        def __init__(self) -> None:
            super().__init__(visible=True, text="")
            self.typed: list[str] = []

        async def click(self) -> None:
            return None

        async def fill(self, _val: str) -> None:
            return None

        async def type(self, val: str, delay: int = 0) -> None:
            self.typed.append(val)

    class _Ch17Page(_StubPage):
        def __init__(self) -> None:
            super().__init__(set(), {"Search for metrics"})
            self.mouse = _Ch17Mouse()
            self._search = _Ch17SearchLoc()

        def locator(self, selector: str) -> _StubLocator:
            if "Search for metrics" in selector:
                return self._search
            return super().locator(selector)

        async def evaluate(self, js: str, arg: Any = None) -> Any:
            if "Search for metrics" in js or "input[type=\"search\"]" in js:
                return {"x": 300.0, "y": 150.0}
            if "no metrics found" in js and arg is not None:
                return arg == "Messaging"
            if "save_view" in js:
                return {"x": 80.0, "y": 280.0, "width": 90.0, "height": 34.0}
            if "aria-modal" in js:
                return "Choose a campaign objective\nLeads\nApp promotion"
            return None

    class _Ch17Mgr(_StubManager):
        def __init__(self, page_obj: _StubPage) -> None:
            super().__init__(page_obj)
            self._sessions = {"meta_ch17": _StubSession(page_obj)}

        async def _ensure_visual_cursor(self, _page: Any) -> None:
            return None

        async def _human_bezier_move(self, _page: Any, _session: Any, _x: float, _y: float, **_kw: Any) -> None:
            return None

        async def _find_visible_rect(self, _page: Any, _sel: str, text: str, **_kw: Any) -> dict[str, float] | None:
            if text in ("Columns", "Customize columns", "Cancel"):
                return {"x": 400.0, "y": 220.0, "width": 100.0, "height": 30.0}
            return None

    page = _Ch17Page()
    nav = MetaAdsUiNavigator(_Ch17Mgr(page))

    async def _run() -> None:
        cols = await nav.verify_customize_columns(
            "meta_ch17",
            ["Messaging", "Messaging purchases"],
            settle_timeout_s=0.3,
        )
        assert cols["verified_metrics"] == ["Messaging"]
        assert cols["missing_metrics"] == ["Messaging purchases"]
        assert cols["cancelled_cleanly"] is True

        modal = await nav.open_create_campaign_modal(
            "meta_ch17",
            objectives_to_verify=("Leads", "App promotion"),
            cancel_after=True,
        )
        assert modal["modal_opened"] is True
        assert modal["found_objectives"] == ["Leads", "App promotion"]
        assert modal["missing_objectives"] == []
        assert modal["cancelled_cleanly"] is True

    asyncio.run(_run())


def test_ch18_commerce_manager_catalog_readback() -> None:
    class _Ch18Page(_StubPage):
        def __init__(self) -> None:
            super().__init__(set(), set())
            self.url = "https://business.facebook.com/commerce/?business_id=1681207548938914"

        async def evaluate(self, _js: str, _arg: Any = None) -> Any:
            return (
                "Commerce Manager Assets Commerce Accounts Noob Be Like Pro ID: 1444349352681582 "
                "Catalogs Manage list kola Catalog ID: 561949692005977"
            )

    class _Ch18Mgr(_StubManager):
        async def _async_navigate(self, sid: str, url: str) -> dict[str, Any]:
            self._get_session_or_raise(sid).page.url = url
            return {"ok": True}

    nav = MetaAdsUiNavigator(_Ch18Mgr(_Ch18Page()))
    res = asyncio.run(nav.inspect_commerce_manager_catalogs("meta_ch18", "1681207548938914"))
    assert res["bm_id"] == "1681207548938914"
    assert res["has_catalog_ui"] is True
    assert "1444349352681582" in res["commerce_account_ids"]
    assert res["catalogs"] == [{"name": "kola", "catalog_id": "561949692005977"}]


def test_left_nav_sweep_and_ready_coords_click() -> None:
    class _NavMouse:
        def __init__(self) -> None:
            self.moves: list[tuple[float, float]] = []

        async def move(self, x: float, y: float, steps: int = 1) -> None:
            self.moves.append((x, y))

    class _NavLoc(_StubLocator):
        def __init__(self, visible: bool, bbox: dict[str, float]) -> None:
            super().__init__(visible=visible, bbox=bbox)

    class _NavPage(_StubPage):
        def __init__(self) -> None:
            super().__init__(set(), set())
            self.mouse = _NavMouse()

        def locator(self, selector: str) -> _StubLocator:
            if "Advertising settings" in selector and selector.startswith("a:"):
                return _NavLoc(True, {"x": 48.0, "y": 326.0, "width": 148.0, "height": 20.0})
            return _NavLoc(False, {"x": 0.0, "y": 0.0, "width": 0.0, "height": 0.0})

    class _NavMgr(_StubManager):
        def __init__(self, pg: _NavPage) -> None:
            super().__init__(pg)
            self.clicks: list[dict[str, Any]] = []

        async def _async_hover(self, _sid: str, **_kw: Any) -> dict[str, Any]:
            return {"ok": True}

        async def _verify_unoccluded_target(self, _cand: Any, cx: float, cy: float, **_kw: Any) -> dict[str, Any]:
            return {"ok": True, "x": cx, "y": cy}

        async def _async_click(self, _sid: str, **kw: Any) -> dict[str, Any]:
            self.clicks.append(kw)
            return {"ok": True}

    pg = _NavPage()
    mgr = _NavMgr(pg)
    nav = MetaAdsUiNavigator(mgr)
    res = asyncio.run(nav.navigate_left_nav("meta_nav", "Advertising settings"))
    assert res["ok"] is True
    assert res["expanded_via_hover"] is True
    assert len(pg.mouse.moves) >= 2
    assert mgr.clicks and mgr.clicks[0]["x"] == 122.0 and mgr.clicks[0]["y"] == 336.0

