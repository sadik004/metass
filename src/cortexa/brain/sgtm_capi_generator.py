# File: E:\Cortexa\src\cortexa\brain\sgtm_capi_generator.py
"""L1 Server-Side GTM (sGTM / Stape) Blueprint Generator & Safari ITP / Consent v2 / LDU Validator.

Strict engineering invariants (arch_gate.py compliant):
- Python stdlib + Decimal + cortexa.contracts ONLY.
- Zero unittest.mock, zero time.sleep, zero silent except: pass, zero placeholder stubs.
- Enforces first-party subdomain DNS alignment (Cloud Run min-instances >= 1 or Stape Custom Loader),
  100% Web+Server GTM event_id deduplication, 90-day HttpOnly _fbp/_fbc Safari ITP restoration,
  Google Consent Mode v2 (G100 -> G111), and Meta LDU privacy gating.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
import re
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from cortexa.contracts.meta_ads_models import _SerializableDTO


NINETY_DAYS_SECONDS = 90 * 86400  # 7,776,000 seconds
_DOMAIN_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+$")
_FBP_RE = re.compile(r"^fb\.1\.\d{10,16}\.\d{6,20}$")
_FBC_RE = re.compile(r"^fb\.1\.\d{10,16}\.[A-Za-z0-9_-]{8,}$")
_DEFAULT_ECOM_EVENTS: Tuple[str, ...] = (
    "PageView",
    "ViewContent",
    "AddToCart",
    "InitiateCheckout",
    "Purchase",
)


# ---------------------------------------------------------------------------
# L1 Output DTOs (Pure Stdlib + Decimal)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class DnsRecordSpec(_SerializableDTO):
    record_type: str  # "CNAME" | "A" | "AAAA"
    host: str
    target: str
    ttl_seconds: int = 300
    proxied: bool = False


@dataclass(frozen=True)
class SgtmDnsChecklistDTO(_SerializableDTO):
    root_domain: str
    tracking_subdomain: str
    hosting_provider: str  # "cloud_run" | "stape"
    is_same_site_first_party: bool
    dns_records: Tuple[DnsRecordSpec, ...]
    health_check_url: str
    min_instances: int
    checklist_steps: Tuple[str, ...]
    warnings: Tuple[str, ...] = ()


@dataclass(frozen=True)
class GtmDedupBundleDTO(_SerializableDTO):
    pixel_id: str
    server_container_url: str
    is_production: bool
    events: Tuple[str, ...]
    web_gtm_config: Dict[str, Any]
    server_gtm_config: Dict[str, Any]
    warnings: Tuple[str, ...] = ()


@dataclass(frozen=True)
class ServerCookieSpec(_SerializableDTO):
    name: str  # "_fbp" | "_fbc"
    value: str
    domain: str
    max_age_seconds: int
    http_only: bool
    secure: bool
    same_site: str  # "Lax" | "None" | "Strict"


@dataclass(frozen=True)
class ItpConsentLduAuditDTO(_SerializableDTO):
    passed: bool
    itp_90d_compliant: bool
    fbc_case_preserved: bool
    consent_v2_compliant: bool
    ldu_compliant: bool
    violations: Tuple[str, ...] = ()
    remediation_steps: Tuple[str, ...] = ()


# ---------------------------------------------------------------------------
# Generator & Validator Engine
# ---------------------------------------------------------------------------
class SgtmCapiGenerator:
    """Generates first-party sGTM/Stape blueprints, Web+Server dedup configs & ITP/Consent/LDU audits."""

    @staticmethod
    def _normalize_host(raw: str) -> str:
        host = raw.strip().lower().removeprefix("https://").removeprefix("http://").split("/", 1)[0]
        if not _DOMAIN_RE.match(host):
            raise ValueError(f"Invalid domain hostname: {raw!r}")
        return host

    # ------------------------------------------------------------------
    # 1. sGTM / Stape First-Party Subdomain DNS Checklist
    # ------------------------------------------------------------------
    def generate_first_party_dns_checklist(
        self,
        *,
        root_domain: str,
        tracking_subdomain: str,
        hosting_provider: str = "stape",
        target_cname: str = "sgtm.stape.io",
        min_instances: int = 1,
    ) -> SgtmDnsChecklistDTO:
        root = self._normalize_host(root_domain)
        sub = self._normalize_host(tracking_subdomain)
        provider = hosting_provider.strip().lower()
        if provider not in ("cloud_run", "stape"):
            raise ValueError(f"hosting_provider must be 'cloud_run' or 'stape', got {hosting_provider!r}")

        is_first_party = sub.endswith(f".{root}") and sub != root
        warnings: List[str] = []
        if not is_first_party:
            warnings.append(
                f"Tracking host {sub!r} is NOT a subdomain of {root!r}; Safari ITP will cap JS cookies at 7 days."
            )
        if provider == "cloud_run" and min_instances < 1:
            warnings.append(
                "Cloud Run min_instances < 1 causes cold starts (p99 > 1,300ms); set min-instances >= 1."
            )

        record = DnsRecordSpec(
            record_type="CNAME",
            host=sub,
            target=self._normalize_host(target_cname),
            ttl_seconds=300,
            proxied=False,
        )

        steps: List[str] = [
            f"Create DNS CNAME record: {sub} -> {record.target} (DNS-only / unproxied for SSL validation).",
            f"Verify HTTPS certificate provisioning and confirm GET https://{sub}/healthy returns HTTP 200 'ok'.",
            f"Configure Web GTM GA4/Meta transport_url / server_container_url to https://{sub}.",
        ]
        if provider == "stape":
            steps.append("Enable Stape Custom Loader and Cookie Keeper Power-Up to extend _fbp/_fbc to 90+ days.")
        else:
            steps.append(
                f"Deploy Cloud Run sGTM tagging server with --min-instances={max(1, min_instances)} "
                "and map custom domain via Cloud Load Balancing / Domain Mappings."
            )

        return SgtmDnsChecklistDTO(
            root_domain=root,
            tracking_subdomain=sub,
            hosting_provider=provider,
            is_same_site_first_party=is_first_party,
            dns_records=(record,),
            health_check_url=f"https://{sub}/healthy",
            min_instances=max(1, min_instances) if provider == "cloud_run" else 1,
            checklist_steps=tuple(steps),
            warnings=tuple(warnings),
        )

    # ------------------------------------------------------------------
    # 2. Browser + Server GTM event_id Deduplication JSON Config
    # ------------------------------------------------------------------
    def generate_gtm_dedup_bundle(
        self,
        *,
        pixel_id: str,
        tracking_subdomain: str,
        events: Sequence[str] = _DEFAULT_ECOM_EVENTS,
        is_production: bool = True,
        test_event_code: Optional[str] = None,
    ) -> GtmDedupBundleDTO:
        clean_pixel = pixel_id.strip()
        if not clean_pixel.isdigit():
            raise ValueError(f"pixel_id must be numeric, got {pixel_id!r}")
        sub = self._normalize_host(tracking_subdomain)
        server_url = f"https://{sub}"
        event_tuple = tuple(e.strip() for e in events if e.strip())
        if not event_tuple:
            raise ValueError("At least one standard event is required")

        warnings: List[str] = []
        effective_test_code = test_event_code
        if is_production and test_event_code:
            warnings.append("Stripped test_event_code from production GTM bundle (Gate 2 hygiene).")
            effective_test_code = None

        web_gtm_config: Dict[str, Any] = {
            "container_type": "WEB",
            "variables": [
                {"name": "DLV - event_id", "type": "dataLayer", "key": "event_id"},
                {"name": "CJS - Deterministic Event ID", "type": "custom_js", "fallback": "uuid_v4_per_event"},
            ],
            "consent_defaults": {
                "ad_storage": "denied",
                "analytics_storage": "denied",
                "ad_user_data": "denied",
                "ad_personalization": "denied",
            },
            "tags": [
                {
                    "name": "GA4 - Server Transport",
                    "server_container_url": server_url,
                    "send_event_id_param": "event_id",
                    "event_id_variable": "{{DLV - event_id}}",
                },
                {
                    "name": "Meta Pixel - Deduplicated Events",
                    "pixel_id": clean_pixel,
                    "events": list(event_tuple),
                    "eventID": "{{DLV - event_id}}",
                    "requires_consent": ["ad_storage", "ad_user_data"],
                },
            ],
        }

        capi_tag: Dict[str, Any] = {
            "name": "Meta Conversions API Tag (sGTM)",
            "pixel_id": clean_pixel,
            "api_version": "v27.0",
            "action_source": "website",
            "event_id_source": "{{Event Data - event_id}}",
            "hash_pii_fields": ["em", "ph", "fn", "ln", "ct", "st", "zp", "country", "db", "ge", "external_id"],
            "unhashed_passthrough_fields": ["fbc", "fbp", "client_ip_address", "client_user_agent", "fb_login_id"],
            "cookie_keeper_extend_days": 90,
            "bot_filter_exception_trigger": True,
        }
        if effective_test_code:
            capi_tag["test_event_code"] = effective_test_code

        server_gtm_config: Dict[str, Any] = {
            "container_type": "SERVER",
            "endpoint": server_url,
            "clients": [{"name": "GA4 Client", "default_path": "/g/collect"}],
            "tags": [capi_tag],
            "dedup_window_hours": 48,
        }

        return GtmDedupBundleDTO(
            pixel_id=clean_pixel,
            server_container_url=server_url,
            is_production=is_production,
            events=event_tuple,
            web_gtm_config=web_gtm_config,
            server_gtm_config=server_gtm_config,
            warnings=tuple(warnings),
        )

    # ------------------------------------------------------------------
    # 3. _fbp/_fbc 90d Server Cookie + Consent Mode v2 (G100->G111) + LDU Validator
    # ------------------------------------------------------------------
    def validate_itp_cookie_and_consent(
        self,
        *,
        root_domain: str,
        cookies: Sequence[ServerCookieSpec],
        pre_consent_gcs: str,
        post_consent_gcs: str,
        pre_consent_pixel_fired: bool,
        pre_consent_cookies_dropped: bool,
        user_region: str = "US-CA",
        consent_granted: bool = True,
        data_processing_options: Sequence[str] = (),
        data_processing_options_country: Optional[int] = None,
        data_processing_options_state: Optional[int] = None,
        original_fbclid: Optional[str] = None,
    ) -> ItpConsentLduAuditDTO:
        root = self._normalize_host(root_domain)
        violations: List[str] = []
        remediation: List[str] = []

        # A. Safari ITP 90-day First-Party HttpOnly Cookie Checks
        itp_ok = True
        fbc_case_ok = True
        seen_names = {c.name for c in cookies}
        if "_fbp" not in seen_names:
            itp_ok = False
            violations.append("ITP_MISSING_FBP: Server-set _fbp cookie missing.")
            remediation.append("Set _fbp via sGTM HttpOnly Set-Cookie header with Max-Age >= 7776000.")

        for c in cookies:
            norm_dom = c.domain.lstrip(".").lower()
            if norm_dom != root and not norm_dom.endswith(f".{root}"):
                itp_ok = False
                violations.append(f"ITP_THIRD_PARTY_COOKIE: {c.name} domain={c.domain!r} not under {root!r}.")
            if not c.http_only or not c.secure:
                itp_ok = False
                violations.append(f"ITP_INSECURE_COOKIE: {c.name} requires HttpOnly=True and Secure=True.")
            if c.max_age_seconds < NINETY_DAYS_SECONDS:
                itp_ok = False
                violations.append(
                    f"ITP_SHORT_TTL: {c.name} Max-Age={c.max_age_seconds}s < {NINETY_DAYS_SECONDS}s (90d)."
                )
            if c.name == "_fbp" and not _FBP_RE.match(c.value):
                itp_ok = False
                violations.append(f"ITP_MALFORMED_FBP: {c.value!r} does not match fb.1.<ts>.<rand>.")
            if c.name == "_fbc":
                if not _FBC_RE.match(c.value):
                    itp_ok = False
                    violations.append(f"ITP_MALFORMED_FBC: {c.value!r} does not match fb.1.<ts>.<fbclid>.")
                if original_fbclid and not c.value.endswith(f".{original_fbclid}"):
                    fbc_case_ok = False
                    violations.append(
                        "FBC_CASE_MUTATED: _fbc does not preserve exact case-sensitive fbclid suffix."
                    )
                    remediation.append("Never lowercase or truncate fbclid when constructing _fbc.")

        # B. Google Consent Mode v2 (G100 -> G111) Checks
        consent_ok = True
        if pre_consent_gcs.strip().upper() != "G100":
            consent_ok = False
            violations.append(f"CONSENT_V2_PRE_STATE: expected pre_consent_gcs='G100', got {pre_consent_gcs!r}.")
        if pre_consent_pixel_fired or pre_consent_cookies_dropped:
            consent_ok = False
            violations.append("CONSENT_V2_PRE_LEAK: Meta Pixel or ad cookies fired before user consent.")
            remediation.append("Gate fbq() and _fbp/_fbc creation behind ad_storage & ad_user_data granted.")
        if consent_granted and post_consent_gcs.strip().upper() != "G111":
            consent_ok = False
            violations.append(f"CONSENT_V2_POST_STATE: expected post_consent_gcs='G111', got {post_consent_gcs!r}.")

        # C. Meta LDU (US-CA) & EU GDPR Privacy Gate
        ldu_ok = True
        region_up = user_region.strip().upper()
        dpo_set = {str(x).strip().upper() for x in data_processing_options}

        if region_up == "US-CA":
            valid_ca = (
                "LDU" in dpo_set
                and (
                    (data_processing_options_country == 1 and data_processing_options_state == 1000)
                    or (data_processing_options_country == 0 and data_processing_options_state == 0)
                )
            )
            if not valid_ca:
                ldu_ok = False
                violations.append(
                    "LDU_US_CA_VIOLATION: California traffic requires data_processing_options=['LDU'] "
                    "with (country=1, state=1000) or (0, 0)."
                )
                remediation.append("Attach Meta LDU data_processing_options=['LDU'] for US-CA events.")

        if region_up.startswith("EU") and (not consent_granted) and (pre_consent_pixel_fired or pre_consent_cookies_dropped):
            ldu_ok = False
            violations.append("GDPR_EU_NON_CONSENT_DISPATCH: EU event dispatched without granted consent.")

        passed = itp_ok and fbc_case_ok and consent_ok and ldu_ok
        return ItpConsentLduAuditDTO(
            passed=passed,
            itp_90d_compliant=itp_ok,
            fbc_case_preserved=fbc_case_ok,
            consent_v2_compliant=consent_ok,
            ldu_compliant=ldu_ok,
            violations=tuple(violations),
            remediation_steps=tuple(sorted(set(remediation))),
        )
