from __future__ import annotations

import json
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


Severity = Literal["critical", "high", "medium", "low"]

_ZERO = Decimal("0")
_HUNDRED = Decimal("100")
_Q2 = Decimal("0.01")
_DEPRECATED_VIEW_WINDOWS = frozenset({"7d_view", "28d_view"})


def _pct(numerator: int | Decimal, denominator: int | Decimal) -> Decimal:
    denom = Decimal(denominator)
    if denom <= _ZERO:
        return Decimal("0.00")
    return ((Decimal(numerator) / denom) * _HUNDRED).quantize(_Q2, rounding=ROUND_HALF_UP)


class IdentityGraphInput(BaseModel):
    model_config = ConfigDict(frozen=True)

    total_events: int = Field(ge=0)
    events_with_em: int = Field(default=0, ge=0)
    events_with_ph: int = Field(default=0, ge=0)
    events_with_external_id: int = Field(default=0, ge=0)
    events_with_fbp: int = Field(default=0, ge=0)
    events_with_fbc: int = Field(default=0, ge=0)
    events_with_ip_ua: int = Field(default=0, ge=0)
    unhashed_pii_detected: bool = False
    hashed_fbc_or_fbp_detected: bool = False
    cross_device_match_rate_pct: Decimal | None = None


class AttributionWindowInput(BaseModel):
    model_config = ConfigDict(frozen=True)

    active_windows: list[str] = Field(default_factory=lambda: ["7d_click", "1d_view"])
    click_7d_conversions: int = Field(default=0, ge=0)
    click_1d_conversions: int = Field(default=0, ge=0)
    view_1d_conversions: int = Field(default=0, ge=0)
    click_7d_revenue: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    view_1d_revenue: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    ga4_meta_utm_conversions: int = Field(default=0, ge=0)
    ga4_meta_utm_revenue: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    store_total_orders: int = Field(default=0, ge=0)
    store_total_revenue: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    utm_template_present: bool = True


class AemDomainInput(BaseModel):
    model_config = ConfigDict(frozen=True)

    primary_domain: str
    domain_verified: bool = False
    verification_method: Literal["dns_txt", "html_meta", "html_file", "none"] = "none"
    configured_aem_events: list[str] = Field(default_factory=list)
    purchase_event_priority_rank: int | None = None
    value_optimization_enabled: bool = False
    pixel_firing_domains: list[str] = Field(default_factory=list)
    business_manager_owner_matched: bool = True
    traffic_permissions_allowlist_enabled: bool = True
    allowed_domains: list[str] = Field(default_factory=list)


class OfflineCrmPipelineInput(BaseModel):
    model_config = ConfigDict(frozen=True)

    total_crm_leads_30d: int = Field(default=0, ge=0)
    events_uploaded_30d: int = Field(default=0, ge=0)
    matched_events_30d: int = Field(default=0, ge=0)
    median_upload_lag_hours: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    max_upload_lag_hours: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    lead_id_present_pct: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"), le=Decimal("100"))
    ctwa_clid_present_pct: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"), le=Decimal("100"))
    stage_conversion_rate_pct: Decimal | None = None
    uses_conversion_leads_goal: bool = False
    action_source: str = "system_generated"


class LduPrivacyInput(BaseModel):
    model_config = ConfigDict(frozen=True)

    total_events: int = Field(default=0, ge=0)
    ldu_flagged_events: int = Field(default=0, ge=0)
    us_regulated_state_events: int = Field(default=0, ge=0)
    data_processing_options: list[str] = Field(default_factory=list)
    data_processing_options_country: int | None = None
    data_processing_options_state: int | None = None
    geo_auto_detect_enabled: bool = False


class Chapter2AttributionInput(BaseModel):
    model_config = ConfigDict(frozen=True)

    ad_account_id: str
    identity_graph: IdentityGraphInput
    attribution_window: AttributionWindowInput
    aem_domain: AemDomainInput
    offline_crm: OfflineCrmPipelineInput | None = None
    ldu_privacy: LduPrivacyInput


class PillarFinding(BaseModel):
    model_config = ConfigDict(frozen=True)

    code: str
    severity: Severity
    detail: str
    fix_action: str


class IdentityGraphAuditResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    key_coverage_pct: dict[str, Decimal] = Field(default_factory=dict)
    graph_strength: Literal["strong", "moderate", "weak"]
    passed: bool
    findings: list[PillarFinding] = Field(default_factory=list)
    fix_snippet: str


class AttributionWindowAuditResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    deprecated_windows_detected: list[str] = Field(default_factory=list)
    view_1d_conversion_share_pct: Decimal
    view_1d_revenue_share_pct: Decimal
    meta_vs_ga4_conversion_gap_pct: Decimal
    meta_vs_ga4_revenue_gap_pct: Decimal
    view_through_inflated: bool
    ga4_mismatch_flagged: bool
    passed: bool
    findings: list[PillarFinding] = Field(default_factory=list)
    fix_snippet: str


class AemDomainAuditResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    primary_domain: str
    domain_verified: bool
    unauthorized_firing_domains: list[str] = Field(default_factory=list)
    passed: bool
    findings: list[PillarFinding] = Field(default_factory=list)
    fix_snippet: str


class OfflineCrmAuditResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    upload_coverage_pct: Decimal
    crm_match_rate_pct: Decimal
    conversion_leads_eligible: bool
    passed: bool
    findings: list[PillarFinding] = Field(default_factory=list)
    fix_snippet: str


class LduPrivacyAuditResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    ldu_flagged_rate_pct: Decimal
    regulated_traffic_rate_pct: Decimal
    over_blocking_excess_pct: Decimal
    over_blocking_detected: bool
    passed: bool
    findings: list[PillarFinding] = Field(default_factory=list)
    fix_snippet: str


class Chapter2AttributionAuditReport(BaseModel):
    model_config = ConfigDict(frozen=True)

    ad_account_id: str
    identity_graph: IdentityGraphAuditResult
    attribution_window: AttributionWindowAuditResult
    aem_domain: AemDomainAuditResult
    offline_crm: OfflineCrmAuditResult | None = None
    ldu_privacy: LduPrivacyAuditResult
    overall_passed: bool
    priority_fix_plan: list[str] = Field(default_factory=list)


class Chapter2AttributionAuditor:
    """Audits Ch 2 (2.1-2.6): Identity Graph, Attribution Windows, AEM, Offline/CRM, and LDU."""

    def __init__(
        self,
        *,
        max_view_1d_share_pct: Decimal = Decimal("35.00"),
        max_ga4_gap_pct: Decimal = Decimal("40.00"),
        min_crm_match_rate_pct: Decimal = Decimal("60.00"),
        max_crm_median_lag_hours: Decimal = Decimal("24.00"),
        max_capi_age_hours: Decimal = Decimal("168.00"),
        max_ldu_overblock_excess_pct: Decimal = Decimal("10.00"),
    ) -> None:
        self._max_view_1d_share_pct = max_view_1d_share_pct
        self._max_ga4_gap_pct = max_ga4_gap_pct
        self._min_crm_match_rate_pct = min_crm_match_rate_pct
        self._max_crm_median_lag_hours = max_crm_median_lag_hours
        self._max_capi_age_hours = max_capi_age_hours
        self._max_ldu_overblock_excess_pct = max_ldu_overblock_excess_pct

    def audit_identity_graph(self, inp: IdentityGraphInput) -> IdentityGraphAuditResult:
        total = inp.total_events
        coverage = {
            "em": _pct(inp.events_with_em, total),
            "ph": _pct(inp.events_with_ph, total),
            "external_id": _pct(inp.events_with_external_id, total),
            "fbp": _pct(inp.events_with_fbp, total),
            "fbc": _pct(inp.events_with_fbc, total),
            "ip_ua": _pct(inp.events_with_ip_ua, total),
        }
        findings: list[PillarFinding] = []

        if inp.unhashed_pii_detected:
            findings.append(
                PillarFinding(
                    code="UNHASHED_PII_DETECTED",
                    severity="critical",
                    detail="Raw unhashed PII (em/ph) detected in outbound CAPI user_data.",
                    fix_action="Lowercase, strip whitespace/symbols, and SHA-256 hash all PII before dispatch.",
                )
            )
        if inp.hashed_fbc_or_fbp_detected:
            findings.append(
                PillarFinding(
                    code="HASHED_FBC_OR_FBP",
                    severity="critical",
                    detail="fbc or fbp was SHA-256 hashed, breaking Meta's click-to-browser identity graph.",
                    fix_action="Send fbc and fbp strictly unhashed while preserving exact fbclid case.",
                )
            )
        if total > 0 and coverage["em"] < Decimal("70.00") and coverage["ph"] < Decimal("50.00"):
            findings.append(
                PillarFinding(
                    code="WEAK_CROSS_DEVICE_PII_KEYS",
                    severity="high",
                    detail=f"Low deterministic PII keys (em={coverage['em']}%, ph={coverage['ph']}%).",
                    fix_action="Capture hashed email and phone at checkout/lead submit and pass in both Pixel Advanced Matching and CAPI.",
                )
            )
        if total > 0 and coverage["external_id"] < Decimal("60.00"):
            findings.append(
                PillarFinding(
                    code="LOW_EXTERNAL_ID_COVERAGE",
                    severity="medium",
                    detail=f"external_id coverage is {coverage['external_id']}% (<60%), weakening cross-device stitching.",
                    fix_action="Bind a persistent hashed user/customer UUID as external_id across browser and server events.",
                )
            )
        if total > 0 and coverage["fbp"] < Decimal("80.00"):
            findings.append(
                PillarFinding(
                    code="LOW_FBP_COOKIE_COVERAGE",
                    severity="high",
                    detail=f"_fbp coverage is {coverage['fbp']}% (<80%), indicating ITP expiry or missing cookie forwarding.",
                    fix_action="Serve sGTM on a first-party CNAME with Cookie Keeper to extend _fbp lifetime.",
                )
            )
        if inp.cross_device_match_rate_pct is not None and inp.cross_device_match_rate_pct < Decimal("65.00"):
            findings.append(
                PillarFinding(
                    code="LOW_CROSS_DEVICE_MATCH",
                    severity="high",
                    detail=f"Cross-device match rate {inp.cross_device_match_rate_pct}% is below 65%.",
                    fix_action="Pass em + ph + external_id + fbp + client_ip_address + client_user_agent together.",
                )
            )

        has_critical = any(f.severity == "critical" for f in findings)
        has_high = any(f.severity == "high" for f in findings)
        strength: Literal["strong", "moderate", "weak"] = (
            "weak" if (has_critical or has_high) else ("moderate" if findings else "strong")
        )
        fix_snippet = json.dumps(
            {
                "user_data_identity_graph_blueprint": {
                    "hashed_sha256_keys": ["em", "ph", "fn", "ln", "zp", "country", "external_id"],
                    "strictly_unhashed_keys": ["fbc", "fbp", "client_ip_address", "client_user_agent"],
                }
            },
            indent=2,
        )
        return IdentityGraphAuditResult(
            key_coverage_pct=coverage,
            graph_strength=strength,
            passed=not has_critical and not has_high,
            findings=findings,
            fix_snippet=fix_snippet,
        )

    def audit_attribution_window(self, inp: AttributionWindowInput) -> AttributionWindowAuditResult:
        deprecated = sorted(
            w for w in inp.active_windows if w.strip().lower() in _DEPRECATED_VIEW_WINDOWS
        )
        total_meta_conv = inp.click_7d_conversions + inp.view_1d_conversions
        total_meta_rev = inp.click_7d_revenue + inp.view_1d_revenue

        view_conv_share = _pct(inp.view_1d_conversions, total_meta_conv)
        view_rev_share = _pct(inp.view_1d_revenue, total_meta_rev)

        conv_gap = (
            _pct(abs(total_meta_conv - inp.ga4_meta_utm_conversions), total_meta_conv)
            if total_meta_conv > 0
            else Decimal("0.00")
        )
        rev_gap = (
            _pct(abs(total_meta_rev - inp.ga4_meta_utm_revenue), total_meta_rev)
            if total_meta_rev > _ZERO
            else Decimal("0.00")
        )

        findings: list[PillarFinding] = []
        if deprecated:
            findings.append(
                PillarFinding(
                    code="DEPRECATED_VIEW_WINDOW",
                    severity="critical",
                    detail=f"Deprecated Meta attribution window(s) active: {', '.join(deprecated)} (retired Jan 2026).",
                    fix_action="Migrate ad sets and reporting queries to 7d_click / 1d_click / 1d_view only.",
                )
            )

        view_inflated = total_meta_conv > 0 and view_conv_share >= self._max_view_1d_share_pct
        if view_inflated:
            findings.append(
                PillarFinding(
                    code="VIEW_THROUGH_INFLATION",
                    severity="high",
                    detail=(
                        f"1d_view accounts for {view_conv_share}% of conversions "
                        f"({view_rev_share}% of revenue), exceeding {self._max_view_1d_share_pct}% cap."
                    ),
                    fix_action="Switch optimization window to 7d_click (or 1d_click) and validate incrementality via GeoLift.",
                )
            )

        if not inp.utm_template_present:
            findings.append(
                PillarFinding(
                    code="MISSING_META_UTM_TEMPLATE",
                    severity="high",
                    detail="Dynamic Meta URL UTM parameters are missing; GA4 attributes Meta traffic to Direct/Unassigned.",
                    fix_action="Apply standardized dynamic UTM parameters at the ad URL parameter level.",
                )
            )

        ga4_mismatch = total_meta_conv > 0 and (
            conv_gap > self._max_ga4_gap_pct or rev_gap > self._max_ga4_gap_pct
        )
        if ga4_mismatch:
            click_only_gap = (
                _pct(abs(inp.click_7d_conversions - inp.ga4_meta_utm_conversions), inp.click_7d_conversions)
                if inp.click_7d_conversions > 0
                else Decimal("0.00")
            )
            cause_hint = (
                "Primarily driven by 1d_view inflation (click-only gap is lower)."
                if click_only_gap < conv_gap and view_inflated
                else "Likely UTM stripping, cross-domain redirect loss, or GA4 consent-mode drop."
            )
            findings.append(
                PillarFinding(
                    code="GA4_VS_META_MISMATCH",
                    severity="high",
                    detail=f"Meta vs GA4 gap is {conv_gap}% (conversions) / {rev_gap}% (revenue). {cause_hint}",
                    fix_action="Compare Meta 7d_click against GA4 + Shopify net orders (MER/NCAC) and verify UTMs survive redirects.",
                )
            )

        fix_snippet = (
            "utm_source=meta&utm_medium=paid_social"
            "&utm_campaign={{campaign.name}}&utm_adset={{adset.name}}"
            "&utm_content={{ad.name}}&utm_id={{campaign.id}}"
        )
        passed = not deprecated and not view_inflated and not ga4_mismatch and inp.utm_template_present
        return AttributionWindowAuditResult(
            deprecated_windows_detected=deprecated,
            view_1d_conversion_share_pct=view_conv_share,
            view_1d_revenue_share_pct=view_rev_share,
            meta_vs_ga4_conversion_gap_pct=conv_gap,
            meta_vs_ga4_revenue_gap_pct=rev_gap,
            view_through_inflated=view_inflated,
            ga4_mismatch_flagged=ga4_mismatch,
            passed=passed,
            findings=findings,
            fix_snippet=fix_snippet,
        )

    def audit_aem_domain(self, inp: AemDomainInput) -> AemDomainAuditResult:
        primary = inp.primary_domain.strip().lower().removeprefix("www.")
        findings: list[PillarFinding] = []
        unauthorized: list[str] = []

        if not inp.domain_verified or inp.verification_method == "none":
            findings.append(
                PillarFinding(
                    code="DOMAIN_NOT_VERIFIED",
                    severity="critical",
                    detail=f"Primary domain '{primary}' is not verified in Meta Business Settings.",
                    fix_action="Add Meta DNS TXT verification record on root domain and assign connected Pixel/Pages.",
                )
            )
        if not inp.business_manager_owner_matched:
            findings.append(
                PillarFinding(
                    code="BM_OWNERSHIP_MISMATCH",
                    severity="high",
                    detail="Verified domain is owned by an agency/external Business Manager instead of the brand's BM.",
                    fix_action="Transfer domain verification ownership to the client's Business Manager and grant partner access.",
                )
            )
        if not inp.traffic_permissions_allowlist_enabled:
            findings.append(
                PillarFinding(
                    code="TRAFFIC_PERMISSIONS_ALLOWLIST_MISSING",
                    severity="high",
                    detail="Events Manager Traffic Permissions Allow List is disabled; rogue domains can pollute the dataset.",
                    fix_action="Enable Traffic Permissions Allow List in Events Manager and restrict to verified store/checkout domains.",
                )
            )

        lower_events = [e.strip().lower() for e in inp.configured_aem_events]
        if "purchase" not in lower_events:
            findings.append(
                PillarFinding(
                    code="AEM_PURCHASE_MISSING",
                    severity="critical",
                    detail="Purchase event is missing from configured AEM conversion events.",
                    fix_action="Configure Purchase as the highest-priority AEM event on the verified domain.",
                )
            )
        elif inp.purchase_event_priority_rank is not None and inp.purchase_event_priority_rank != 1:
            findings.append(
                PillarFinding(
                    code="AEM_PURCHASE_NOT_RANK_1",
                    severity="high",
                    detail=f"Purchase event priority rank is {inp.purchase_event_priority_rank} (expected 1).",
                    fix_action="Move Purchase (with Value Optimization if eligible) to Rank #1 in Events Manager.",
                )
            )

        normalized_allowlist: set[str] = {
            d.strip().lower().removeprefix("www.")
            for d in inp.allowed_domains
            if d.strip()
        }
        if primary:
            normalized_allowlist.add(primary)

        for raw_dom in inp.pixel_firing_domains:
            dom = raw_dom.strip().lower().removeprefix("www.")
            if not dom:
                continue
            allowed = any(dom == a or dom.endswith(f".{a}") for a in normalized_allowlist)
            if not allowed:
                unauthorized.append(dom)

        if unauthorized:
            findings.append(
                PillarFinding(
                    code="UNVERIFIED_FIRING_DOMAINS",
                    severity="high",
                    detail=f"Pixel firing on external/unallowlisted domain(s): {', '.join(unauthorized)}.",
                    fix_action="Restrict Events Manager Traffic Permissions to your verified domain allowlist.",
                )
            )

        fix_snippet = (
            f"# DNS TXT Record for Meta Domain Verification ({primary})\n"
            f"Type: TXT | Host: @ | Value: facebook-domain-verification=<meta_token> | TTL: 300"
        )
        passed = not any(f.severity in ("critical", "high") for f in findings)
        return AemDomainAuditResult(
            primary_domain=primary,
            domain_verified=inp.domain_verified,
            unauthorized_firing_domains=unauthorized,
            passed=passed,
            findings=findings,
            fix_snippet=fix_snippet,
        )

    def audit_offline_crm(self, inp: OfflineCrmPipelineInput) -> OfflineCrmAuditResult:
        upload_cov = _pct(inp.events_uploaded_30d, inp.total_crm_leads_30d)
        match_rate = _pct(inp.matched_events_30d, inp.events_uploaded_30d)
        findings: list[PillarFinding] = []

        if inp.action_source.strip().lower() != "system_generated":
            findings.append(
                PillarFinding(
                    code="INVALID_CRM_ACTION_SOURCE",
                    severity="critical",
                    detail=f"CRM CAPI action_source is '{inp.action_source}' (must be 'system_generated').",
                    fix_action="Set action_source='system_generated' and custom_data.event_source='crm'.",
                )
            )
        if inp.max_upload_lag_hours > self._max_capi_age_hours:
            findings.append(
                PillarFinding(
                    code="CRM_EVENT_AGE_EXCEEDS_7D",
                    severity="critical",
                    detail=f"Max CRM upload lag is {inp.max_upload_lag_hours}h (>168h / 7-day CAPI cutoff); events are dropped.",
                    fix_action="Switch from manual weekly CSV uploads to real-time webhook/daily automated CAPI sync.",
                )
            )
        elif inp.median_upload_lag_hours > self._max_crm_median_lag_hours:
            findings.append(
                PillarFinding(
                    code="CRM_UPLOAD_LAG_HIGH",
                    severity="high",
                    detail=f"Median CRM upload lag is {inp.median_upload_lag_hours}h (>{self._max_crm_median_lag_hours}h).",
                    fix_action="Fire CRM stage webhooks (GHL/HubSpot) on stage transition or at least every 6-12 hours.",
                )
            )
        if inp.events_uploaded_30d > 0 and match_rate < self._min_crm_match_rate_pct:
            findings.append(
                PillarFinding(
                    code="LOW_CRM_MATCH_RATE",
                    severity="high",
                    detail=f"CRM event match rate is {match_rate}% (<{self._min_crm_match_rate_pct}%).",
                    fix_action="Store Meta lead_id (Instant Forms) or ctwa_clid (WhatsApp) + SHA-256 em/ph on lead creation.",
                )
            )
        if inp.lead_id_present_pct < Decimal("80.00") and inp.ctwa_clid_present_pct < Decimal("80.00"):
            findings.append(
                PillarFinding(
                    code="MISSING_LEAD_OR_CTWA_ID",
                    severity="high",
                    detail=(
                        f"Identifier capture too low: lead_id={inp.lead_id_present_pct}%, "
                        f"ctwa_clid={inp.ctwa_clid_present_pct}%."
                    ),
                    fix_action="Map Meta lead_id or WhatsApp ctwa_clid into a custom CRM field immediately on webhook ingestion.",
                )
            )

        stage_rate_ok = inp.stage_conversion_rate_pct is None or (
            Decimal("1.00") <= inp.stage_conversion_rate_pct <= Decimal("40.00")
        )
        eligible = inp.total_crm_leads_30d >= 200 and stage_rate_ok and inp.max_upload_lag_hours <= Decimal("672.00")
        if inp.uses_conversion_leads_goal and not eligible:
            findings.append(
                PillarFinding(
                    code="CONVERSION_LEADS_INELIGIBLE",
                    severity="high",
                    detail=(
                        f"Maximize Qualified Leads goal requires >=200 leads/30d and 1%-40% stage rate "
                        f"(observed leads={inp.total_crm_leads_30d}, stage_rate={inp.stage_conversion_rate_pct}%)."
                    ),
                    fix_action="Consolidate ad sets or use standard Leads + Instant Form conditional logic until volume >=200/mo.",
                )
            )

        fix_snippet = json.dumps(
            {
                "crm_capi_event_template": {
                    "event_name": "SQL",
                    "action_source": "system_generated",
                    "user_data": {"lead_id": 123456789012345},
                    "custom_data": {"event_source": "crm", "lead_event_source": "HubSpot_or_GHL"},
                }
            },
            indent=2,
        )
        passed = not any(f.severity in ("critical", "high") for f in findings)
        return OfflineCrmAuditResult(
            upload_coverage_pct=upload_cov,
            crm_match_rate_pct=match_rate,
            conversion_leads_eligible=eligible,
            passed=passed,
            findings=findings,
            fix_snippet=fix_snippet,
        )

    def audit_ldu_privacy(self, inp: LduPrivacyInput) -> LduPrivacyAuditResult:
        ldu_rate = _pct(inp.ldu_flagged_events, inp.total_events)
        reg_rate = _pct(inp.us_regulated_state_events, inp.total_events)
        excess = max(_ZERO, (ldu_rate - reg_rate).quantize(_Q2, rounding=ROUND_HALF_UP))
        findings: list[PillarFinding] = []

        ldu_enabled = any(opt.upper() == "LDU" for opt in inp.data_processing_options)
        hardcoded_ca_global = (
            ldu_enabled
            and inp.data_processing_options_country == 1
            and inp.data_processing_options_state == 1000
            and not inp.geo_auto_detect_enabled
            and excess > self._max_ldu_overblock_excess_pct
        )
        over_blocking = excess > self._max_ldu_overblock_excess_pct

        if hardcoded_ca_global:
            findings.append(
                PillarFinding(
                    code="LDU_HARDCODED_GLOBAL_OVERBLOCK",
                    severity="critical",
                    detail=(
                        f"Hardcoded California LDU (country=1, state=1000) flagged {ldu_rate}% of events "
                        f"vs {reg_rate}% regulated traffic (excess={excess}%), severely degrading ROAS & retargeting."
                    ),
                    fix_action="Switch to Meta geolocation auto-detection (country=0, state=0) or geo-gate LDU strictly to opted-out US regulated states.",
                )
            )
        elif over_blocking:
            findings.append(
                PillarFinding(
                    code="LDU_OVER_BLOCKING",
                    severity="high",
                    detail=(
                        f"LDU flag applied to {ldu_rate}% of events vs {reg_rate}% regulated state traffic "
                        f"(excess={excess}% > {self._max_ldu_overblock_excess_pct}%)."
                    ),
                    fix_action="Audit CMP/sGTM geo rules so non-regulated regions send empty data_processing_options=[].",
                )
            )
        if inp.us_regulated_state_events > 0 and inp.ldu_flagged_events == 0 and not inp.geo_auto_detect_enabled:
            findings.append(
                PillarFinding(
                    code="LDU_MISSING_FOR_REGULATED_STATES",
                    severity="high",
                    detail=f"{inp.us_regulated_state_events} events from US regulated states have zero LDU compliance coverage.",
                    fix_action="Enable LDU with auto-geo (0, 0) for opted-out users in CA/CO/CT/VA/UT and other regulated US states.",
                )
            )

        fix_snippet = (
            "// Browser Pixel: auto-detect LDU geolocation only when required\n"
            "fbq('dataProcessingOptions', ['LDU'], 0, 0);\n"
            "// CAPI JSON (auto-geo): "
            '{"data_processing_options": ["LDU"], "data_processing_options_country": 0, "data_processing_options_state": 0}'
        )
        passed = not any(f.severity in ("critical", "high") for f in findings)
        return LduPrivacyAuditResult(
            ldu_flagged_rate_pct=ldu_rate,
            regulated_traffic_rate_pct=reg_rate,
            over_blocking_excess_pct=excess,
            over_blocking_detected=over_blocking,
            passed=passed,
            findings=findings,
            fix_snippet=fix_snippet,
        )

    def run_audit(self, inp: Chapter2AttributionInput) -> Chapter2AttributionAuditReport:
        id_res = self.audit_identity_graph(inp.identity_graph)
        win_res = self.audit_attribution_window(inp.attribution_window)
        aem_res = self.audit_aem_domain(inp.aem_domain)
        crm_res = self.audit_offline_crm(inp.offline_crm) if inp.offline_crm is not None else None
        ldu_res = self.audit_ldu_privacy(inp.ldu_privacy)

        all_findings: list[PillarFinding] = [
            *id_res.findings,
            *win_res.findings,
            *aem_res.findings,
            *(crm_res.findings if crm_res is not None else []),
            *ldu_res.findings,
        ]
        sev_rank = {"critical": 0, "high": 1, "medium": 2, "low": 3}
        sev_prefix = {"critical": "P0", "high": "P1", "medium": "P2", "low": "P3"}
        plan = [
            f"{sev_prefix[f.severity]} [{f.code}]: {f.fix_action}"
            for f in sorted(all_findings, key=lambda x: sev_rank[x.severity])
        ]

        overall_passed = (
            id_res.passed
            and win_res.passed
            and aem_res.passed
            and (crm_res is None or crm_res.passed)
            and ldu_res.passed
        )
        return Chapter2AttributionAuditReport(
            ad_account_id=inp.ad_account_id,
            identity_graph=id_res,
            attribution_window=win_res,
            aem_domain=aem_res,
            offline_crm=crm_res,
            ldu_privacy=ldu_res,
            overall_passed=overall_passed,
            priority_fix_plan=plan,
        )
