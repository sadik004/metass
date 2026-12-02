# File: e:\Automata\tests\integration\test_metas_advanced_e2e.py
"""Zero-Mock E2E Integration Suite for Mode A Browser Bridge, sGTM/CAPI Generator, Crystallizer & Arch Gate.

Strict invariants:
- Zero unittest.mock, MagicMock, AsyncMock, patch, or monkeypatch (uses stateful Protocol stubs).
- Zero time.sleep, zero silent except: pass, zero stub placeholders.
"""
from __future__ import annotations

import ast
from decimal import Decimal
from pathlib import Path
import sqlite3
from typing import Any, Dict, List, Optional

from cortexa.brain.metas_crystallizer import MetasSelfLearningCrystallizer
from cortexa.brain.sgtm_capi_generator import (
    NINETY_DAYS_SECONDS,
    ServerCookieSpec,
    SgtmCapiGenerator,
)
from cortexa.contracts.arch_gate import ArchitectureAndAntiGamingGate
from cortexa.contracts.meta_ads_models import (
    HospitalDiagnosisDTO,
    TreatmentActionDTO,
    TreatmentActionType,
    TreatmentTier,
    UnitEconomicsDTO,
)
from cortexa.session.meta_ads_browser_bridge import MetaAdsBrowserBridge


# ---------------------------------------------------------------------------
# Stateful Protocol Fakes (Zero unittest.mock)
# ---------------------------------------------------------------------------
class _StatefulBrowserSession:
    """In-memory LiveBrowserSessionProtocol serving deterministic DOM snapshots per URL."""

    def __init__(self, pages: Dict[str, Dict[str, Any]]) -> None:
        self._pages = pages
        self._active_url: Dict[str, str] = {}
        self.aria_flags_seen: List[bool] = []

    def open_session(
        self,
        url: str,
        *,
        session_id: Optional[str] = None,
        headless: bool = False,
    ) -> Dict[str, Any]:
        sid = session_id or "default"
        self._active_url[sid] = url
        return {"session_id": sid, "url": url, "headless": headless}

    def navigate(self, session_id: str, url: str) -> Dict[str, Any]:
        self._active_url[session_id] = url
        return {"session_id": session_id, "url": url}

    def get_snapshot(
        self,
        session_id: str,
        *,
        include_aria_tree: bool = False,
        max_aria_chars: int = 2000,
    ) -> Dict[str, Any]:
        _ = max_aria_chars
        self.aria_flags_seen.append(include_aria_tree)
        url = self._active_url[session_id]
        snap = dict(self._pages[url])
        snap.setdefault("url", url)
        return snap


class _StatefulHybridAuth:
    """In-memory HybridAuthManagerProtocol detecting explicit 2FA/CAPTCHA markers."""

    def detect_challenge(self, url: str, page_text: str) -> Optional[str]:
        if "verify-2fa" in url.lower() or "authenticator app" in page_text.lower():
            return "TWO_FACTOR_REQUIRED"
        return None


# ---------------------------------------------------------------------------
# Suite 1: Mode A MetaAdsBrowserBridge (2FA Pause, CFS, Overlap, Ad Library, Landing Page)
# ---------------------------------------------------------------------------
def test_mode_a_browser_bridge_2fa_cfs_overlap_adlib_and_landing_page() -> None:
    pages: Dict[str, Dict[str, Any]] = {
        "https://business.facebook.com/checkpoint/verify-2fa": {
            "title": "Two-Factor Authentication",
            "markdown": "Please enter the 6-digit code from your authenticator app.",
            "indexed_summary": "[1] <input> 'otp'",
        },
        "https://business.facebook.com/accountquality/healthy": {
            "title": "Account Quality",
            "markdown": "Page Feedback Summary\nCustomer Feedback Score: 3.85 / 5\nStatus: Good",
            "indexed_summary": "[1] <span> '3.85 / 5'",
        },
        "https://business.facebook.com/accountquality/critical": {
            "title": "Account Quality",
            "markdown": "Customer Feedback Score: 1.70 / 5 — Delivery Penalty Active",
            "indexed_summary": "[1] <span> '1.70 / 5'",
        },
        "https://adsmanager.facebook.com/delivery/adset_risk": {
            "title": "Delivery Insights",
            "markdown": "Auction overlap rate: 26.5% over last 7 days.",
            "indexed_summary": "[1] <div> 'Auction overlap 26.5%'",
        },
        "https://adsmanager.facebook.com/ads/library/us_shoes": {
            "title": "Meta Ad Library",
            "markdown": (
                "Library ID: 123456789012\n"
                "StrideRunner Athletics\n"
                "Started running on Nov 12, 2026\n"
                "Ultra-lightweight marathon foam. Shop Now\n\n"
                "Library ID: 987654321098\n"
                "CloudStep Footwear\n"
                "Started running on 2026-11-20\n"
                "Zero heel-slip guarantee. Learn More\n"
            ),
            "indexed_summary": "[1] <button> 'Shop Now'",
        },
        "https://shop.example.com/landing-good": {
            "title": "Ultra Lightweight Marathon Running Shoes",
            "markdown": (
                "Ultra-lightweight marathon running shoes engineered for zero heel-slip. "
                "Accept All Cookies | gcs=G100 -> gcs=G111 ad_storage consent."
            ),
            "indexed_summary": "[1] <button> 'Accept All Cookies'",
        },
        "https://shop.example.com/landing-leaky": {
            "title": "Generic Homepage",
            "markdown": (
                "Welcome to our store. Accept All Cookies. "
                "Debug beacon: _fbp=fb.1.1700000000.999 /tr?id=111222333"
            ),
            "indexed_summary": "[1] <button> 'Accept All Cookies'",
        },
    }

    sessions = _StatefulBrowserSession(pages)
    bridge = MetaAdsBrowserBridge(sessions, auth_mgr=_StatefulHybridAuth())

    # 1. HUMAN_2FA_REQUIRED clean pause
    paused = bridge.extract_account_quality_cfs(
        session_id="sess_meta_1",
        account_quality_url="https://business.facebook.com/checkpoint/verify-2fa",
    )
    assert paused.paused_for_human is not None
    assert paused.paused_for_human.status == "HUMAN_2FA_REQUIRED"
    assert paused.cfs_score is None

    # 2. Account Quality CFS parser (healthy vs critical)
    cfs_ok = bridge.extract_account_quality_cfs(
        session_id="sess_meta_1",
        account_quality_url="https://business.facebook.com/accountquality/healthy",
        reuse_existing=True,
    )
    assert cfs_ok.cfs_score == Decimal("3.85")
    assert cfs_ok.is_critical is False

    cfs_bad = bridge.extract_account_quality_cfs(
        session_id="sess_meta_1",
        account_quality_url="https://business.facebook.com/accountquality/critical",
        reuse_existing=True,
    )
    assert cfs_bad.cfs_score == Decimal("1.70")
    assert cfs_bad.is_critical is True

    # 3. Delivery Insights Auction Overlap% parser
    overlap = bridge.extract_delivery_insights_overlap(
        session_id="sess_meta_1",
        adset_id="as_100",
        delivery_insights_url="https://adsmanager.facebook.com/delivery/adset_risk",
        reuse_existing=True,
    )
    assert overlap.overlap_rate_pct == Decimal("26.50")
    assert overlap.is_self_bidding_risk is True

    # 4. Non-EU Ad Library X-Ray parser
    adlib = bridge.scrape_non_eu_ad_library(
        session_id="sess_meta_1",
        query="running shoes",
        country="US",
        override_url="https://adsmanager.facebook.com/ads/library/us_shoes",
        reuse_existing=True,
    )
    assert adlib.ads_found == 2
    assert adlib.creatives[0].library_id == "123456789012"
    assert adlib.creatives[0].cta_text == "Shop Now"
    assert adlib.creatives[1].library_id == "987654321098"

    # 5. Landing Page Message-Match & Consent Mode v2 audit
    lp_good = bridge.audit_landing_page_message_match(
        session_id="sess_meta_1",
        landing_url="https://shop.example.com/landing-good",
        ad_hook_and_headline="Ultra-lightweight marathon running shoes",
        reuse_existing=True,
    )
    assert lp_good.is_message_mismatch is False
    assert lp_good.message_match_score_pct >= Decimal("75.00")
    assert lp_good.consent_verdict == "PASS"

    lp_leaky = bridge.audit_landing_page_message_match(
        session_id="sess_meta_1",
        landing_url="https://shop.example.com/landing-leaky",
        ad_hook_and_headline="Ultra-lightweight marathon running shoes",
        reuse_existing=True,
    )
    assert lp_leaky.is_message_mismatch is True
    assert lp_leaky.pre_consent_tracking_leak is True
    assert lp_leaky.consent_verdict == "CRITICAL_PRE_CONSENT_LEAK"

    # Verify include_aria_tree=False was enforced on every snapshot call
    assert sessions.aria_flags_seen and all(flag is False for flag in sessions.aria_flags_seen)


# ---------------------------------------------------------------------------
# Suite 2: sGTM/Stape DNS Checklist, Web+Server Dedup & ITP/Consent/LDU Validator
# ---------------------------------------------------------------------------
def test_sgtm_capi_generator_dns_dedup_and_itp_consent_ldu() -> None:
    gen = SgtmCapiGenerator()

    # 1. First-party subdomain DNS checklist
    dns_ok = gen.generate_first_party_dns_checklist(
        root_domain="shop.example.com",
        tracking_subdomain="metrics.shop.example.com",
        hosting_provider="stape",
        target_cname="sgtm.stape.io",
    )
    assert dns_ok.is_same_site_first_party is True
    assert dns_ok.health_check_url == "https://metrics.shop.example.com/healthy"
    assert dns_ok.warnings == ()

    dns_third_party = gen.generate_first_party_dns_checklist(
        root_domain="shop.example.com",
        tracking_subdomain="my-tag.run.app",
        hosting_provider="cloud_run",
        target_cname="ghs.googlehosted.com",
        min_instances=0,
    )
    assert dns_third_party.is_same_site_first_party is False
    assert len(dns_third_party.warnings) == 2

    # 2. Browser + Server GTM event_id dedup bundle (strips test_event_code in prod)
    bundle = gen.generate_gtm_dedup_bundle(
        pixel_id="123456789012345",
        tracking_subdomain="metrics.shop.example.com",
        is_production=True,
        test_event_code="TEST9999",
    )
    assert "test_event_code" not in bundle.server_gtm_config["tags"][0]
    assert bundle.server_gtm_config["dedup_window_hours"] == 48
    assert bundle.web_gtm_config["tags"][1]["eventID"] == "{{DLV - event_id}}"
    assert any("Stripped test_event_code" in w for w in bundle.warnings)

    # 3. Safari ITP 90d cookie + Consent Mode v2 (G100->G111) + US-CA LDU audit
    raw_fbclid = "IwAR_CaseSensitive_XyZ123"
    good_cookies = (
        ServerCookieSpec(
            name="_fbp",
            value="fb.1.1700000000000.1234567890",
            domain=".shop.example.com",
            max_age_seconds=NINETY_DAYS_SECONDS,
            http_only=True,
            secure=True,
            same_site="Lax",
        ),
        ServerCookieSpec(
            name="_fbc",
            value=f"fb.1.1700000000000.{raw_fbclid}",
            domain=".shop.example.com",
            max_age_seconds=NINETY_DAYS_SECONDS,
            http_only=True,
            secure=True,
            same_site="Lax",
        ),
    )
    audit_pass = gen.validate_itp_cookie_and_consent(
        root_domain="shop.example.com",
        cookies=good_cookies,
        pre_consent_gcs="G100",
        post_consent_gcs="G111",
        pre_consent_pixel_fired=False,
        pre_consent_cookies_dropped=False,
        user_region="US-CA",
        consent_granted=True,
        data_processing_options=("LDU",),
        data_processing_options_country=1,
        data_processing_options_state=1000,
        original_fbclid=raw_fbclid,
    )
    assert audit_pass.passed is True
    assert audit_pass.violations == ()

    bad_cookies = (
        ServerCookieSpec(
            name="_fbc",
            value=f"fb.1.1700000000000.{raw_fbclid.lower()}",
            domain=".otherdomain.com",
            max_age_seconds=3600,
            http_only=False,
            secure=False,
            same_site="Lax",
        ),
    )
    audit_fail = gen.validate_itp_cookie_and_consent(
        root_domain="shop.example.com",
        cookies=bad_cookies,
        pre_consent_gcs="G111",
        post_consent_gcs="G100",
        pre_consent_pixel_fired=True,
        pre_consent_cookies_dropped=True,
        user_region="US-CA",
        consent_granted=True,
        data_processing_options=(),
        original_fbclid=raw_fbclid,
    )
    assert audit_fail.passed is False
    assert audit_fail.itp_90d_compliant is False
    assert audit_fail.fbc_case_preserved is False
    assert audit_fail.consent_v2_compliant is False
    assert audit_fail.ldu_compliant is False


# ---------------------------------------------------------------------------
# Suite 3: MetasSelfLearningCrystallizer (.aci/skills.db + SKILL.md + METAS_MEMORY.md)
# ---------------------------------------------------------------------------
def test_metas_crystallizer_skills_db_skill_md_and_memory_log(tmp_path: Path) -> None:
    crystallizer = MetasSelfLearningCrystallizer(workspace_root=tmp_path)

    unit_econ = UnitEconomicsDTO(
        spend=Decimal("1000.00"),
        revenue=Decimal("3500.00"),
        orders=50,
        aov=Decimal("70.00"),
        cogs_per_order=Decimal("20.00"),
        shipping_and_fees_per_order=Decimal("8.00"),
        cm1_per_order=Decimal("50.00"),
        cm2_per_order=Decimal("42.00"),
        gross_margin_ratio=Decimal("0.6000"),
        mer=Decimal("3.5000"),
        break_even_roas=Decimal("1.6667"),
        break_even_cpa=Decimal("42.00"),
        poas=Decimal("2.1000"),
    )
    diagnosis = HospitalDiagnosisDTO(
        ad_account_id="act_99887766",
        generated_at_epoch=1700000500,
        unit_economics=unit_econ,
        emq_score=Decimal("8.90"),
        dedup_rate_pct=Decimal("97.20"),
        cfs_score=Decimal("4.10"),
        max_buc_pct=Decimal("28.00"),
    )
    treatment = TreatmentActionDTO(
        action_id="T01_PAUSE_ad_555",
        action_type=TreatmentActionType.PAUSE_FATIGUED_AD,
        tier=TreatmentTier.TIER_1_REPAIR,
        target_id="ad_555",
        summary="Pause fatigued ad ad_555 on act_99887766",
    )

    # 1. Successful outcome -> skills table + SKILL.md + METAS_MEMORY.md
    ok_receipt = crystallizer.crystallize_outcome(
        diagnosis=diagnosis,
        treatment=treatment,
        succeeded=True,
        ticket_id="METAS-101",
        skill_name="Pause Fatigued Ad Playbook",
        token_cost=240,
        l_eval=1,
    )
    assert ok_receipt.recorded_table == "skills"
    assert ok_receipt.db_row_id > 0
    assert ok_receipt.skill_md_path is not None
    skill_md_text = Path(ok_receipt.skill_md_path).read_text(encoding="utf-8")
    assert "name: pause-fatigued-ad-playbook" in skill_md_text
    assert "act_99887766" not in skill_md_text
    assert "<AD_ACCOUNT_ID>" in skill_md_text

    # 2. Failed outcome -> anti_patterns table + no SKILL.md promotion + METAS_MEMORY.md
    fail_receipt = crystallizer.crystallize_outcome(
        diagnosis=diagnosis,
        treatment=treatment,
        succeeded=False,
        ticket_id="METAS-102",
        skill_name="Pause Fatigued Ad Playbook",
        failure_reason="BUC limit 82% exceeded on act_99887766",
        token_cost=120,
    )
    assert fail_receipt.recorded_table == "anti_patterns"
    assert fail_receipt.skill_md_path is None

    # Verify parameterized SQLite persistence
    db_file = tmp_path / ".aci" / "skills.db"
    with sqlite3.connect(str(db_file)) as conn:
        skills_count = conn.execute("SELECT COUNT(*) FROM skills WHERE l_eval = 1").fetchone()[0]
        anti_count = conn.execute("SELECT COUNT(*) FROM anti_patterns").fetchone()[0]
        metrics_count = conn.execute("SELECT COUNT(*) FROM skill_metrics").fetchone()[0]
    assert skills_count == 1
    assert anti_count == 1
    assert metrics_count == 2

    mem_text = (tmp_path / "METAS_MEMORY.md").read_text(encoding="utf-8")
    assert "SOLVED_SKILL" in mem_text
    assert "ANTI_PATTERN" in mem_text
    assert "act_99887766" not in mem_text


# ---------------------------------------------------------------------------
# Suite 4: Full src/cortexa Arch Gate, Decimal Discipline, Zero-Stub & Zero-Swallow Scan
# ---------------------------------------------------------------------------
def test_arch_gate_full_src_cortexa_decimal_no_stub_no_silent_except() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    src_root = repo_root / "src" / "cortexa"
    gate = ArchitectureAndAntiGamingGate(src_root)

    banned_markers = ("TO" + "DO", "FIX" + "ME")
    metas_decimal_modules = {
        "contracts/meta_ads_models.py",
        "brain/five_gate_verifier.py",
        "brain/creative_stat_auditor.py",
        "brain/catalog_auction_auditor.py",
        "brain/meta_hospital_engine.py",
        "gateways/meta_capi.py",
        "gateways/colab_bridge.py",
        "gateways/meta_hospital_tools.py",
        "session/meta_ads_browser_bridge.py",
        "brain/sgtm_capi_generator.py",
        "brain/metas_crystallizer.py",
    }

    py_files = sorted(src_root.rglob("*.py"))
    assert py_files, f"No Python files found under {src_root}"

    for py_path in py_files:
        rel = py_path.relative_to(src_root).as_posix()
        text = py_path.read_text(encoding="utf-8")

        # 1. ArchitectureAndAntiGamingGate (Zero-Mock, Zero-Swallow, L0 Purity)
        violations = gate.audit_source_text(text, virtual_rel_path=rel, check_mock=True)
        assert violations == [], f"arch_gate violations in {rel}: {violations}"

        # 2. Explicit AST check for silent except: pass
        tree = ast.parse(text, filename=rel)
        for node in ast.walk(tree):
            if isinstance(node, ast.ExceptHandler):
                assert not (
                    len(node.body) == 1 and isinstance(node.body[0], ast.Pass)
                ), f"Silent except: pass found in {rel}:{node.lineno}"

        # 3. Enforce Decimal import & zero banned stub markers across all metas modules
        if rel in metas_decimal_modules:
            for marker in banned_markers:
                assert marker not in text, f"Found {marker} marker in {rel}"
            if rel not in ("brain/metas_crystallizer.py",):
                assert "Decimal" in text, f"Expected Decimal math in {rel}"

    # 4. Scan this test file itself
    self_violations = gate.audit_source_text(
        Path(__file__).read_text(encoding="utf-8"),
        virtual_rel_path="tests/integration/test_metas_advanced_e2e.py",
        check_mock=True,
    )
    assert self_violations == [], f"arch_gate violations in test file: {self_violations}"
