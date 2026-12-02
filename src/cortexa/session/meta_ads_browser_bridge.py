# File: E:\Cortexa\src\cortexa\session\meta_ads_browser_bridge.py
"""Mode A Stealth Browser Bridge for Meta Ads Manager, Account Quality, Ad Library & Landing Pages.

Strict engineering invariants (arch_gate.py compliant):
- Dependency-inversion Protocols for LiveMCPSessionManager & HybridAuthSessionManager.
- Always defaults to get_snapshot(session_id, include_aria_tree=False) for ~99% token savings.
- Strictly zero 2FA/CAPTCHA bypass: returns clean HUMAN_2FA_REQUIRED pause preserving the live tab.
- Pure stdlib + Decimal parsing; zero unittest.mock, zero time.sleep, zero silent except: pass.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import logging
import re
from typing import Any, Awaitable, Callable, Dict, List, Mapping, Optional, Protocol, Sequence, Tuple
from urllib.parse import urlencode, urlsplit

from cortexa.contracts.meta_ads_models import _SerializableDTO
from cortexa.contracts.sanitized_logger import SanitizedLogFormatter
from cortexa.session.chapter1_signal_auditor import (
    Chapter1SignalAuditReport,
    Chapter1SignalAuditor,
    PixelEventSample,
    SignalTelemetryInput,
)
from cortexa.session.chapter2_attribution_auditor import (
    Chapter2AttributionAuditReport,
    Chapter2AttributionAuditor,
    Chapter2AttributionInput,
)
from cortexa.session.chapter3_auction_auditor import (
    Chapter3AuctionAuditReport,
    Chapter3AuctionAuditor,
    Chapter3AuctionInput,
)
from cortexa.session.chapter4_bidding_pacing_auditor import (
    Chapter4BiddingPacingAuditReport,
    Chapter4BiddingPacingAuditor,
    Chapter4BiddingPacingInput,
)
from cortexa.session.chapter5_consolidation_auditor import (
    Chapter5StructureAuditor,
    Chapter5StructureInput,
    Chapter5StructureReport,
)
from cortexa.session.chapter6_creative_auditor import (
    Chapter6CreativeAuditor,
    Chapter6CreativeInput,
    Chapter6CreativeReport,
)
from cortexa.session.chapter7_budget_scaling_auditor import (
    Chapter7BudgetScalingAuditor,
    Chapter7BudgetScalingInput,
    Chapter7BudgetScalingReport,
)
from cortexa.session.live_pixel_dedup_auditor import (
    CapiDedupMismatch,
    CapiEventRecord,
    DuplicateEventFinding,
    LivePixelDedupAuditor,
    PixelDedupAuditReport,
    PixelTrEvent,
)


_logger = logging.getLogger(__name__)
_SANITIZER = SanitizedLogFormatter(tag_mode=True)

_Q2 = Decimal("0.01")
_ZERO = Decimal("0")
_HUNDRED = Decimal("100")

_STOPWORDS = frozenset(
    {
        "the", "and", "for", "with", "that", "this", "from", "your", "you", "are",
        "was", "were", "have", "has", "not", "but", "all", "can", "our", "out",
    }
)

_CHECKPOINT_URL_MARKERS: Tuple[str, ...] = (
    "/checkpoint",
    "two_step_verification",
    "two-factor",
    "verify-2fa",
    "login/checkpoint",
    "security_check",
)

_CHECKPOINT_TEXT_MARKERS: Tuple[str, ...] = (
    "two-factor authentication",
    "enter the 6-digit",
    "one-time passcode",
    "one-time code",
    "authenticator app",
    "security code",
    "approve this login",
    "verify you are human",
    "cf-turnstile",
    "recaptcha",
    "hcaptcha",
)

_CFS_PATTERNS: Tuple[re.Pattern[str], ...] = (
    re.compile(r"(?:customer\s+feedback\s+score|feedback\s+score|cfs)\s*[:\-]?\s*([0-5](?:\.\d{1,2})?)\s*(?:/\s*5)?", re.IGNORECASE),
    re.compile(r"\b([0-5]\.\d{1,2})\s*(?:out\s+of\s+5|/\s*5)\b", re.IGNORECASE),
)

_OVERLAP_PATTERNS: Tuple[re.Pattern[str], ...] = (
    re.compile(r"(?:auction\s+overlap(?:\s+rate)?)\s*[:\-]?\s*(\d{1,3}(?:\.\d{1,2})?)\s*%", re.IGNORECASE),
    re.compile(r"(\d{1,3}(?:\.\d{1,2})?)\s*%\s*(?:auction\s+overlap|overlap\s+rate)", re.IGNORECASE),
)

_FTIR_PATTERNS: Tuple[re.Pattern[str], ...] = (
    re.compile(r"(?:first[- ]time\s+impression\s+ratio|ftir)\s*[:\-]?\s*(\d{1,3}(?:\.\d{1,2})?)\s*%", re.IGNORECASE),
    re.compile(r"(\d{1,3}(?:\.\d{1,2})?)\s*%\s*(?:first[- ]time\s+impression\s+ratio|ftir)", re.IGNORECASE),
)

_AD_LIB_ID_RE = re.compile(r"(?:library\s+id|ad\s+id)\s*[:#]?\s*(\d{8,20})", re.IGNORECASE)
_STARTED_RUNNING_RE = re.compile(r"started\s+running\s+on\s+([A-Za-z]+\s+\d{1,2},\s+\d{4}|\d{4}-\d{2}-\d{2})", re.IGNORECASE)
_CTA_RE = re.compile(r"\b(Shop Now|Learn More|Sign Up|Get Offer|Book Now|Order Now|Download|Apply Now)\b", re.IGNORECASE)


class LiveBrowserSessionProtocol(Protocol):
    """Protocol matching cortexa.session.live_mcp_session.LiveMCPSessionManager."""

    def open_session(
        self,
        url: str,
        *,
        session_id: Optional[str] = None,
        headless: bool = False,
    ) -> Dict[str, Any]:
        ...

    def navigate(self, session_id: str, url: str) -> Dict[str, Any]:
        ...

    def get_snapshot(
        self,
        session_id: str,
        *,
        include_aria_tree: bool = False,
        max_aria_chars: int = 2000,
    ) -> Dict[str, Any]:
        ...


class HybridAuthManagerProtocol(Protocol):
    """Protocol matching cortexa.session.hybrid_auth_manager.HybridAuthSessionManager."""

    def detect_challenge(self, url: str, page_text: str) -> Optional[str]:
        ...


@dataclass(frozen=True)
class HumanCheckpointPauseDTO(_SerializableDTO):
    status: str = "HUMAN_2FA_REQUIRED"
    session_id: str = ""
    current_url: str = ""
    challenge_reason: str = ""
    instructions: str = (
        "Complete 2FA/checkpoint approval manually in the open Chrome tab, then resume the task."
    )


@dataclass(frozen=True)
class AccountQualityCfsDTO(_SerializableDTO):
    session_id: str
    page_url: str
    cfs_score: Optional[Decimal]
    is_critical: bool
    paused_for_human: Optional[HumanCheckpointPauseDTO] = None
    warnings: Tuple[str, ...] = ()


@dataclass(frozen=True)
class DeliveryOverlapSnapshotDTO(_SerializableDTO):
    session_id: str
    adset_id: str
    overlap_rate_pct: Optional[Decimal]
    is_self_bidding_risk: bool
    ftir_pct: Optional[Decimal] = None
    paused_for_human: Optional[HumanCheckpointPauseDTO] = None
    warnings: Tuple[str, ...] = ()


@dataclass(frozen=True)
class ScrapedAdCreativeDTO(_SerializableDTO):
    library_id: str
    advertiser_name: str
    started_running: str
    copy_excerpt: str
    cta_text: str


@dataclass(frozen=True)
class NonEuAdLibraryXrayDTO(_SerializableDTO):
    session_id: str
    country: str
    query: str
    ads_found: int
    creatives: Tuple[ScrapedAdCreativeDTO, ...] = ()
    paused_for_human: Optional[HumanCheckpointPauseDTO] = None
    warnings: Tuple[str, ...] = ()


@dataclass(frozen=True)
class LandingPageMessageMatchDTO(_SerializableDTO):
    session_id: str
    landing_url: str
    message_match_score_pct: Decimal
    is_message_mismatch: bool
    matched_tokens: Tuple[str, ...]
    missing_hook_tokens: Tuple[str, ...]
    consent_mode_v2_detected: bool
    pre_consent_tracking_leak: bool
    consent_verdict: str
    paused_for_human: Optional[HumanCheckpointPauseDTO] = None
    warnings: Tuple[str, ...] = ()


class MetaAdsBrowserBridge:
    """Mode A stealth browser bridge for UI-only Meta Ads Manager, Ad Library & Funnel audits."""

    def __init__(
        self,
        session_mgr: LiveBrowserSessionProtocol,
        *,
        auth_mgr: Optional[HybridAuthManagerProtocol] = None,
        min_cfs_score: Decimal = Decimal("2.00"),
        max_overlap_pct: Decimal = Decimal("20.00"),
        min_message_match_pct: Decimal = Decimal("35.00"),
    ) -> None:
        self._sessions = session_mgr
        self._auth = auth_mgr
        self._min_cfs = min_cfs_score
        self._max_overlap = max_overlap_pct
        self._min_match = min_message_match_pct

    def _detect_human_checkpoint(
        self,
        session_id: str,
        snapshot: Mapping[str, Any],
    ) -> Optional[HumanCheckpointPauseDTO]:
        current_url = str(snapshot.get("url", ""))
        title = str(snapshot.get("title", ""))
        markdown = str(snapshot.get("markdown", ""))
        indexed = str(snapshot.get("indexed_summary", ""))
        combined_text = f"{title}\n{markdown}\n{indexed}"
        low_url = current_url.lower()
        low_text = combined_text.lower()

        if self._auth is not None:
            auth_challenge = self._auth.detect_challenge(current_url, combined_text)
            if auth_challenge:
                return HumanCheckpointPauseDTO(
                    session_id=session_id,
                    current_url=_SANITIZER.sanitize_message(current_url),
                    challenge_reason=str(auth_challenge),
                )

        for marker in _CHECKPOINT_URL_MARKERS:
            if marker in low_url:
                return HumanCheckpointPauseDTO(
                    session_id=session_id,
                    current_url=_SANITIZER.sanitize_message(current_url),
                    challenge_reason=f"URL checkpoint marker detected: {marker}",
                )

        for marker in _CHECKPOINT_TEXT_MARKERS:
            if marker in low_text:
                return HumanCheckpointPauseDTO(
                    session_id=session_id,
                    current_url=_SANITIZER.sanitize_message(current_url),
                    challenge_reason=f"DOM checkpoint marker detected: {marker}",
                )

        return None

    def _open_and_snapshot(
        self,
        *,
        session_id: str,
        url: str,
        reuse_existing: bool = False,
        headless: bool = False,
    ) -> Dict[str, Any]:
        if reuse_existing:
            self._sessions.navigate(session_id, url)
        else:
            self._sessions.open_session(url, session_id=session_id, headless=headless)
        return self._sessions.get_snapshot(session_id, include_aria_tree=False)

    def extract_account_quality_cfs(
        self,
        *,
        session_id: str,
        account_quality_url: str = "https://business.facebook.com/accountquality",
        reuse_existing: bool = False,
        headless: bool = False,
    ) -> AccountQualityCfsDTO:
        snap = self._open_and_snapshot(
            session_id=session_id,
            url=account_quality_url,
            reuse_existing=reuse_existing,
            headless=headless,
        )
        checkpoint = self._detect_human_checkpoint(session_id, snap)
        if checkpoint is not None:
            return AccountQualityCfsDTO(
                session_id=session_id,
                page_url=str(snap.get("url", account_quality_url)),
                cfs_score=None,
                is_critical=False,
                paused_for_human=checkpoint,
                warnings=("Paused for manual 2FA/checkpoint approval before reading CFS.",),
            )

        blob = f"{snap.get('markdown', '')}\n{snap.get('indexed_summary', '')}"
        cfs: Optional[Decimal] = None
        warnings: List[str] = []

        for pattern in _CFS_PATTERNS:
            match = pattern.search(blob)
            if match:
                try:
                    val = Decimal(match.group(1)).quantize(_Q2, rounding=ROUND_HALF_UP)
                    if _ZERO <= val <= Decimal("5.00"):
                        cfs = val
                        break
                except InvalidOperation as exc:
                    _logger.warning("Invalid CFS number parsed: %s", exc)

        if cfs is None:
            warnings.append("CFS score not found in snapshot; verify Page Feedback tab is visible.")

        return AccountQualityCfsDTO(
            session_id=session_id,
            page_url=str(snap.get("url", account_quality_url)),
            cfs_score=cfs,
            is_critical=(cfs is not None and cfs < self._min_cfs),
            warnings=tuple(warnings),
        )

    def extract_delivery_insights_overlap(
        self,
        *,
        session_id: str,
        adset_id: str,
        delivery_insights_url: str,
        reuse_existing: bool = False,
        headless: bool = False,
    ) -> DeliveryOverlapSnapshotDTO:
        snap = self._open_and_snapshot(
            session_id=session_id,
            url=delivery_insights_url,
            reuse_existing=reuse_existing,
            headless=headless,
        )
        checkpoint = self._detect_human_checkpoint(session_id, snap)
        if checkpoint is not None:
            return DeliveryOverlapSnapshotDTO(
                session_id=session_id,
                adset_id=adset_id,
                overlap_rate_pct=None,
                is_self_bidding_risk=False,
                paused_for_human=checkpoint,
                warnings=("Paused for manual 2FA/checkpoint approval before reading Delivery Insights.",),
            )

        blob = f"{snap.get('markdown', '')}\n{snap.get('indexed_summary', '')}"
        overlap: Optional[Decimal] = None
        ftir: Optional[Decimal] = None
        warnings: List[str] = []

        for pattern in _OVERLAP_PATTERNS:
            match = pattern.search(blob)
            if match:
                try:
                    val = Decimal(match.group(1)).quantize(_Q2, rounding=ROUND_HALF_UP)
                    if _ZERO <= val <= _HUNDRED:
                        overlap = val
                        break
                except InvalidOperation as exc:
                    _logger.warning("Invalid Auction Overlap percentage parsed: %s", exc)

        for pattern in _FTIR_PATTERNS:
            match = pattern.search(blob)
            if match:
                try:
                    val = Decimal(match.group(1)).quantize(_Q2, rounding=ROUND_HALF_UP)
                    if _ZERO <= val <= _HUNDRED:
                        ftir = val
                        break
                except InvalidOperation as exc:
                    _logger.warning("Invalid FTIR percentage parsed: %s", exc)

        if overlap is None:
            warnings.append("Auction Overlap% not visible; confirm Delivery Insights drawer is expanded.")
        if ftir is None:
            warnings.append("First-Time Impression Ratio (FTIR)% not visible in Delivery Insights.")

        return DeliveryOverlapSnapshotDTO(
            session_id=session_id,
            adset_id=adset_id,
            overlap_rate_pct=overlap,
            is_self_bidding_risk=(overlap is not None and overlap >= self._max_overlap),
            ftir_pct=ftir,
            warnings=tuple(warnings),
        )

    def scrape_non_eu_ad_library(
        self,
        *,
        session_id: str,
        query: str,
        country: str = "US",
        override_url: Optional[str] = None,
        reuse_existing: bool = False,
        headless: bool = False,
    ) -> NonEuAdLibraryXrayDTO:
        iso_country = country.strip().upper()
        target_url = override_url or (
            "https://www.facebook.com/ads/library/?"
            + urlencode(
                {
                    "active_status": "active",
                    "ad_type": "all",
                    "country": iso_country,
                    "q": query.strip(),
                }
            )
        )
        snap = self._open_and_snapshot(
            session_id=session_id,
            url=target_url,
            reuse_existing=reuse_existing,
            headless=headless,
        )
        checkpoint = self._detect_human_checkpoint(session_id, snap)
        if checkpoint is not None:
            return NonEuAdLibraryXrayDTO(
                session_id=session_id,
                country=iso_country,
                query=query,
                ads_found=0,
                paused_for_human=checkpoint,
                warnings=("Paused for manual checkpoint before reading Ad Library.",),
            )

        markdown = str(snap.get("markdown", ""))
        creatives: List[ScrapedAdCreativeDTO] = []
        blocks = re.split(r"(?=Library\s+ID\s*[:#]?\s*\d{8,20})", markdown, flags=re.IGNORECASE)

        for block in blocks:
            id_match = _AD_LIB_ID_RE.search(block)
            if not id_match:
                continue
            lib_id = id_match.group(1)
            started_match = _STARTED_RUNNING_RE.search(block)
            cta_match = _CTA_RE.search(block)
            lines = [ln.strip(" #*-") for ln in block.splitlines() if ln.strip()]
            advertiser = "Unknown"
            for ln in lines:
                if not _AD_LIB_ID_RE.search(ln) and not _STARTED_RUNNING_RE.search(ln):
                    advertiser = ln[:80]
                    break
            copy_excerpt = " ".join(lines[:4])[:220]
            creatives.append(
                ScrapedAdCreativeDTO(
                    library_id=lib_id,
                    advertiser_name=advertiser,
                    started_running=started_match.group(1) if started_match else "unknown",
                    copy_excerpt=copy_excerpt,
                    cta_text=cta_match.group(1) if cta_match else "",
                )
            )

        warnings: List[str] = []
        if not creatives:
            warnings.append("No active ad cards parsed from Ad Library snapshot.")

        return NonEuAdLibraryXrayDTO(
            session_id=session_id,
            country=iso_country,
            query=query,
            ads_found=len(creatives),
            creatives=tuple(creatives),
            warnings=tuple(warnings),
        )

    @staticmethod
    def _tokenize(text: str) -> List[str]:
        raw_tokens = re.findall(r"[a-z0-9]{3,}", text.lower())
        seen: Dict[str, None] = {}
        for tok in raw_tokens:
            if tok not in _STOPWORDS:
                seen[tok] = None
        return list(seen.keys())

    def audit_landing_page_message_match(
        self,
        *,
        session_id: str,
        landing_url: str,
        ad_hook_and_headline: str,
        reuse_existing: bool = False,
        headless: bool = False,
        observed_tr_urls: Sequence[str] = (),
        observed_cookies: Mapping[str, str] | None = None,
        consent_accepted: bool = False,
    ) -> LandingPageMessageMatchDTO:
        snap = self._open_and_snapshot(
            session_id=session_id,
            url=landing_url,
            reuse_existing=reuse_existing,
            headless=headless,
        )
        checkpoint = self._detect_human_checkpoint(session_id, snap)
        if checkpoint is not None:
            return LandingPageMessageMatchDTO(
                session_id=session_id,
                landing_url=str(snap.get("url", landing_url)),
                message_match_score_pct=_ZERO.quantize(_Q2),
                is_message_mismatch=True,
                matched_tokens=(),
                missing_hook_tokens=(),
                consent_mode_v2_detected=False,
                pre_consent_tracking_leak=False,
                consent_verdict="WARN_NO_CONSENT_BANNER",
                paused_for_human=checkpoint,
                warnings=("Paused for manual checkpoint before auditing landing page.",),
            )

        title = str(snap.get("title", ""))
        markdown = str(snap.get("markdown", ""))
        indexed = str(snap.get("indexed_summary", ""))
        page_blob = f"{title}\n{markdown[:1500]}"
        full_low = f"{title}\n{markdown}\n{indexed}".lower()

        ad_tokens = self._tokenize(ad_hook_and_headline)
        page_token_set = set(self._tokenize(page_blob))

        matched = [t for t in ad_tokens if t in page_token_set]
        missing = [t for t in ad_tokens if t not in page_token_set]
        score = (
            ((Decimal(len(matched)) / Decimal(len(ad_tokens))) * _HUNDRED).quantize(_Q2, rounding=ROUND_HALF_UP)
            if ad_tokens
            else _ZERO.quantize(_Q2)
        )

        has_consent_banner = any(
            k in full_low
            for k in (
                "accept all cookies",
                "cookie preferences",
                "consent",
                "gcs=g100",
                "gcs=g111",
                "ad_storage",
            )
        )
        cookies_lower = {k.lower(): v for k, v in (observed_cookies or {}).items()}
        tr_hit = any(
            (urlsplit(u).path == "/tr" or urlsplit(u).path.startswith("/tr/"))
            for u in observed_tr_urls
        ) or ("/tr?id=" in full_low)
        fbp_cookie_present = "_fbp" in cookies_lower or ("_fbp=" in full_low)
        pre_consent_leak = (
            not consent_accepted
            and (tr_hit or fbp_cookie_present)
            and (has_consent_banner or ("gcs=g100" in full_low))
        )

        if pre_consent_leak:
            consent_verdict = "CRITICAL_PRE_CONSENT_LEAK"
        elif has_consent_banner:
            consent_verdict = "PASS"
        else:
            consent_verdict = "WARN_NO_CONSENT_BANNER"

        warnings: List[str] = []
        if score < self._min_match:
            warnings.append(f"Low ad-to-landing message match ({score}% < {self._min_match}%).")
        if pre_consent_leak:
            warnings.append("Possible pre-consent Meta Pixel/_fbp firing detected before consent acceptance.")

        return LandingPageMessageMatchDTO(
            session_id=session_id,
            landing_url=str(snap.get("url", landing_url)),
            message_match_score_pct=score,
            is_message_mismatch=(score < self._min_match),
            matched_tokens=tuple(matched),
            missing_hook_tokens=tuple(missing),
            consent_mode_v2_detected=has_consent_banner,
            pre_consent_tracking_leak=pre_consent_leak,
            consent_verdict=consent_verdict,
            warnings=tuple(warnings),
        )

    @staticmethod
    def create_pixel_dedup_auditor(
        page: Any,
        *,
        duplicate_window_sec: float = 5.0,
        dedup_pass_threshold_pct: Decimal = Decimal("95.00"),
        extra_tr_hosts: frozenset[str] = frozenset(),
    ) -> LivePixelDedupAuditor:
        """Instantiate an async LivePixelDedupAuditor bound to a Playwright Page."""
        return LivePixelDedupAuditor(
            page,
            duplicate_window_sec=duplicate_window_sec,
            dedup_pass_threshold_pct=dedup_pass_threshold_pct,
            extra_tr_hosts=extra_tr_hosts,
        )

    @staticmethod
    async def audit_playwright_pixel_dedup(
        page: Any,
        url: str,
        *,
        capi_events: Sequence[CapiEventRecord] | None = None,
        post_load_action: Callable[[Any], Awaitable[None]] | None = None,
        wait_until: str = "networkidle",
        timeout_ms: int = 30000,
        extra_tr_hosts: frozenset[str] = frozenset(),
    ) -> PixelDedupAuditReport:
        """Navigate a Playwright Page with /tr/ interception active and build a dedup report."""
        auditor = LivePixelDedupAuditor(page, extra_tr_hosts=extra_tr_hosts)
        async with auditor:
            await page.goto(url, wait_until=wait_until, timeout=timeout_ms)
            if post_load_action is not None:
                await post_load_action(page)
        return auditor.build_report(capi_events=capi_events)

    @staticmethod
    def audit_chapter1_signals(telemetry: SignalTelemetryInput) -> Chapter1SignalAuditReport:
        """Run Chapter 1 signal stack, 100x paisa/cent anomaly, DataLayer & Test Events audit."""
        return Chapter1SignalAuditor().run_audit(telemetry)

    @staticmethod
    def audit_chapter2_attribution(inp: Chapter2AttributionInput) -> Chapter2AttributionAuditReport:
        """Run Chapter 2 Identity Graph, Attribution Window, AEM, Offline/CRM & LDU audit."""
        return Chapter2AttributionAuditor().run_audit(inp)

    @staticmethod
    def audit_chapter3_auction(inp: Chapter3AuctionInput) -> Chapter3AuctionAuditReport:
        """Run Chapter 3 Total Value, eCPM & Rankings, Learning Phase & CPM Spike audit."""
        return Chapter3AuctionAuditor().run_audit(inp)

    @staticmethod
    def audit_chapter4_bidding_pacing(
        inp: Chapter4BiddingPacingInput,
    ) -> Chapter4BiddingPacingAuditReport:
        """Run Chapter 4 Bid Strategy, Value Rules, Pacing/Midnight Spike & Budget Schedule audit."""
        return Chapter4BiddingPacingAuditor().run_audit(inp)

    @staticmethod
    def audit_chapter5_structure(
        inp: Chapter5StructureInput,
    ) -> Chapter5StructureReport:
        """Run Chapter 5 Account Consolidation, Advantage+ Liquidity & Hygiene audit."""
        return Chapter5StructureAuditor().audit(inp)

    @staticmethod
    def audit_chapter6_creative(
        inp: Chapter6CreativeInput,
    ) -> Chapter6CreativeReport:
        """Run Chapter 6 Creative Fatigue, Sandbox, Diversity, Graduation & Performance audit."""
        return Chapter6CreativeAuditor().run_audit(inp)

    @staticmethod
    def audit_chapter7_budget_scaling(
        inp: Chapter7BudgetScalingInput,
    ) -> Chapter7BudgetScalingReport:
        """Run Chapter 7 Vertical/Horizontal Scaling, Saturation, CBO/ABO & Danger Zone audit."""
        return Chapter7BudgetScalingAuditor().run_audit(inp)

    @staticmethod
    async def collect_chapter1_telemetry(
        page: Any,
        url: str,
        *,
        pixel_id: str = "",
        currency: str = "USD",
        wait_until: str = "load",
        timeout_ms: int = 25000,
        extra_tr_hosts: frozenset[str] = frozenset(),
    ) -> SignalTelemetryInput:
        """Navigate a Playwright Page and collect live SignalTelemetryInput for Chapter 1 auditing."""
        script_urls: list[str] = []
        network_endpoints: list[str] = []
        response_headers: dict[str, str] = {}

        def _on_request(req: Any) -> None:
            req_url = str(getattr(req, "url", ""))
            if not req_url:
                return
            rtype = str(getattr(req, "resource_type", "")).lower()
            if rtype == "script" or req_url.lower().endswith(".js"):
                if req_url not in script_urls:
                    script_urls.append(req_url)
            if req_url not in network_endpoints:
                network_endpoints.append(req_url)

        auditor = LivePixelDedupAuditor(page, extra_tr_hosts=extra_tr_hosts)
        page.on("request", _on_request)
        try:
            async with auditor:
                resp = await page.goto(url, wait_until=wait_until, timeout=timeout_ms)
                if resp is not None and hasattr(resp, "headers"):
                    response_headers = {str(k): str(v) for k, v in dict(resp.headers).items()}
        finally:
            page.remove_listener("request", _on_request)

        raw_cookies = await page.context.cookies()
        cookies_map = {str(c["name"]): str(c["value"]) for c in raw_cookies if c.get("name")}
        dl_raw = await page.evaluate("() => Array.isArray(window.dataLayer) ? window.dataLayer : []")
        datalayer_events = [dict(item) for item in (dl_raw or []) if isinstance(item, Mapping)]

        dedup_report = auditor.build_report()
        resolved_pixel_id = pixel_id or (
            dedup_report.unique_pixel_ids[0] if dedup_report.unique_pixel_ids else "unknown"
        )
        pixel_events = [
            PixelEventSample(
                event_name=ev.ev or "Unknown",
                event_id=ev.resolved_event_id,
                value=ev.value,
                currency=ev.currency,
            )
            for ev in dedup_report.events
        ]

        return SignalTelemetryInput(
            site_url=str(getattr(page, "url", url)),
            pixel_id=resolved_pixel_id,
            currency=currency,
            script_urls=script_urls,
            network_endpoints=network_endpoints,
            response_headers=response_headers,
            cookies=cookies_map,
            datalayer_events=datalayer_events,
            pixel_events=pixel_events,
        )
