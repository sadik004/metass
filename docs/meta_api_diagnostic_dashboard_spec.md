Standalone Meta Ads API Diagnostic Dashboard — Product & Technical Spec

Pure FastAPI + Official Meta Graph API v27.0 + Button-Driven Diagnostic UI (Zero MCP, Zero Browser Automation)

Architecture Scope: Standalone web application decoupled from Cortexa MCP and browser stealth tooling

Reference Baseline: Master Meta Ads Engineering Handbook (Chapters 1–25), chapter2_attribution_auditor.py, meta_capi.py, and MetaMarketingApiClient (v27.0)

1. Product Vision & Core User Flow

Media buyers, agencies, and store founders do not want to run CLI scripts or wrestle with Meta's shifting Ads Manager UI. They want a single-screen Diagnostic Cockpit where they plug in their Meta API credentials once, click one button for any Handbook chapter or section, and receive a deterministic, evidence-backed Problem & Fix Report in under 3 seconds.

Connect Once (Credential Onboarding): User enters Ad Account ID (act_...), Pixel/Dataset ID, Business ID, and System User Access Token (ads_read, ads_management, business_management) — plus optional META_CAPI_TOKEN, TEST_EVENT_CODE (non-prod only), and Store/GA4 metrics. Credentials are encrypted at rest and validated immediately via a live Token-Scope Preflight.

Click 1 Button (Chapter Diagnostic Board): The UI presents modular chapter cards (Chapter 1 Signal, Chapter 2.1–2.6 Attribution, plus plug-in slots for Chapters 3–25). Clicking any button (e.g., Run 2.2 Attribution Check or Run Full Chapter 2 Audit) invokes a single FastAPI endpoint.

Execute & Render Instant Report: FastAPI calls Official Meta Graph API v27.0 directly via httpx.Client DI, runs the pure-Decimal Pydantic v2 auditor, persists the audit snapshot, and returns a unified JSON report card showing PASS/FAIL status, critical/high/medium findings, fbtrace_ids, live telemetry metrics, copyable fix JSON, and an optional HITL PAUSED Fix button.

2. Clean 3-Tier Architecture (app/ Directory Layout)

All business logic is strictly layered with downward-only imports. Zero float arithmetic, zero hardcoded time.sleep, zero except: pass, and zero plaintext tokens in logs or error payloads.

Directory

	

Tier

	

Responsibility

	

Key Modules & Invariants




app/core/

	

Infrastructure

	

Config, KMS/Fernet encryption, httpx.Client factory, structured JSON logging, integer full-jitter retry, ExternalApiError

	

config.py, security.py, http_client.py, retry.py (retries 429, 5xx, httpx.TransportError, and Meta 400 codes {4, 17, 613, 80000, 80003, 80004}; fast-fails other 4xx)




app/schemas/

	

Shared Contracts

	

Frozen Pydantic v2 request/response DTOs, unified DiagnosticReportResponse, FindingItem, pure Decimal validators

	

credentials.py, report.py, chapter1.py, chapter2.py (ConfigDict(frozen=True, extra="ignore"); ClassVar[bool] = False on any Test* models)




app/repositories/

	

Tier 3 (Data)

	

Encrypted store credential vault, audit run history, HITL approval token store (SQLite/Postgres via SQLAlchemy async/sync)

	

store_repo.py, audit_run_repo.py, approval_repo.py (never returns decrypted secrets to routers or UI)




app/services/

	

Tier 2 (Domain & Gateways)

	

Official Meta Graph API v27.0 clients (MetaMarketingApiClient, LiveV27CapiVerifier), pure-Decimal chapter auditors, Chapter Registry, HITL PAUSED Saga executor

	

meta_graph_v27.py, capi_dispatcher.py, auditors/chapter1_auditor.py, auditors/chapter2_auditor.py, registry.py, hitl_executor.py




app/routers/

	

Tier 1 (HTTP API)

	

Thin FastAPI routers validating input, invoking services, mapping ExternalApiError to structured HTTP responses

	

stores.py, preflight.py, diagnostics_ch1.py, diagnostics_ch2.py, fixes.py

3. Complete FastAPI Endpoint Table

Every button on the Diagnostic Board maps 1-to-1 to a FastAPI endpoint. All read-only diagnostic endpoints are idempotent and safe to run at any time; mutating fix endpoints require a two-step preview + HITL approval_token and default newly created objects to status="PAUSED".

UI Button / Action

	

Method & Route

	

Meta Graph API v27.0 Calls

	

Auditor / Service Invoked

	

Fail-Closed Gate / Behavior




Save Store Credentials

	

POST /api/v1/stores

	

None (encrypts & stores vault record)

	

StoreRepository.create()

	

Rejects empty tokens; blocks test_event_code if environment == "prod"




Run Preflight Check

	

POST /api/v1/stores/{store_id}/preflight

	

GET /v27.0/debug_token, GET /v27.0/{bm_id}/owned_domains, GET /v27.0/{act_id}/adsets?limit=1

	

PreflightService.verify_scopes()

	

Verifies ads_read, ads_management, business_management & CAPI token independently; surfaces exact 403 #200 scope gaps




Run Chapter 1 Signal Check

	

POST /api/v1/stores/{store_id}/diagnostics/ch1

	

GET /v27.0/{pixel_id} + optional POST /v27.0/{pixel_id}/events (non-prod test)

	

Chapter1SignalAuditor.run_audit()

	

Checks stack fingerprint, 100x cent/paisa drift, dataLayer schema, 48h dedup (>=95%), EMQ (>=8.5), and zero prod test_event_code leak




Run 2.1 Identity Graph

	

POST /api/v1/stores/{store_id}/diagnostics/ch2/identity

	

GET /v27.0/{pixel_id}?fields=automatic_matching_fields,first_party_cookie_status + sampled CAPI user_data

	

Chapter2AttributionAuditor.audit_identity_graph()

	

Fails closed on UNHASHED_PII_DETECTED, HASHED_FBC_OR_FBP, fbp < 80%, em < 70% & ph < 50%, or AutoMatch disabled




Run 2.2 Attribution Windows

	

POST /api/v1/stores/{store_id}/diagnostics/ch2/attribution

	

GET /v27.0/{act_id}/insights (Ads Action Stats) + GET /v27.0/{act_id}/adsets?fields=id,name,status,attribution_spec

	

Chapter2AttributionAuditor.audit_attribution_window()

	

Blocks deprecated 7d_view/28d_view (Meta Attribution Settings 2026); fails closed on VIEW_THROUGH_INFLATION (>=35%) or GA4_VS_META_MISMATCH (>40%)




Run 2.3 Domain & AEM

	

POST /api/v1/stores/{store_id}/diagnostics/ch2/domain-aem

	

GET /v27.0/{bm_id}/owned_domains?fields=id,name,verification_status + pixel firing domains

	

Chapter2AttributionAuditor.audit_aem_domain()

	

Fails closed on DOMAIN_NOT_VERIFIED (critical in prod), BM_OWNERSHIP_MISMATCH, TRAFFIC_PERMISSIONS_ALLOWLIST_MISSING (high), and UNVERIFIED_FIRING_DOMAINS (high)




Run 2.4 Offline / CRM CAPI

	

POST /api/v1/stores/{store_id}/diagnostics/ch2/crm-capi

	

POST /v27.0/{pixel_id}/events (action_source="system_generated", non-prod probe) + CRM lag telemetry

	

Chapter2AttributionAuditor.audit_offline_crm()

	

Enforces action_source="system_generated", event_source="crm", <=168h max age (Meta CAPI Server Event Parameters), <=24h median lag, >=60% match rate, and numeric wire value




Run 2.5 LDU Privacy Check

	

POST /api/v1/stores/{store_id}/diagnostics/ch2/ldu

	

Dual-geo CAPI probe (["LDU"], 0, 0 vs. []) + geo telemetry

	

Chapter2AttributionAuditor.audit_ldu_privacy()

	

Fails closed on LDU_HARDCODED_GLOBAL_OVERBLOCK ((1, 1000) excess >10%), LDU_OVER_BLOCKING, or LDU_MISSING_FOR_REGULATED_STATES




Run 2.6 UTMs & MER Audit

	

POST /api/v1/stores/{store_id}/diagnostics/ch2/utms-mer

	

GET /v27.0/{act_id}/ads?fields=id,name,status,creative{url_tags} + /insights + Store/GA4 metrics

	

Chapter2AttributionAuditor.audit_attribution_window() + MER calculator

	

Verifies 6-parameter dynamic url_tags on active/paused ads and computes MER = Store Net Revenue / Total Ad Spend




Run Full Chapter 2 Audit

	

POST /api/v1/stores/{store_id}/diagnostics/ch2/full

	

Parallel read batch across 2.1–2.6 endpoints

	

Chapter2AttributionAuditor.run_audit()

	

Aggregates all 5 pillars into one overall_passed verdict and severity-sorted priority_fix_plan (P0 -> P3)




Preview HITL Fix

	

POST /api/v1/stores/{store_id}/fixes/preview

	

Read-only current state fetch

	

HitlFixService.build_diff()

	

Returns exact before/after JSON diff + 5-minute signed approval_token (no write performed)




Execute HITL PAUSED Fix

	

POST /api/v1/stores/{store_id}/fixes/execute

	

POST /v27.0/{ad_id} (url_tags) or POST /v27.0/{act_id}/adsets (status="PAUSED")

	

HitlFixService.execute_with_saga()

	

Validates approval_token, forces status="PAUSED" on new objects, runs compensating DELETE/revert Saga on any failure




Audit History

	

GET /api/v1/stores/{store_id}/diagnostics/history

	

None (DB read)

	

AuditRunRepository.list_runs()

	

Returns timestamped pass/fail trend and previous fbtrace_id receipts

4. UI Dashboard Layout & Unified Frontend JSON Contract
4.1 Dashboard Screen Structure

The frontend (React / Next.js / HTMX) stays completely dumb about Meta business rules — it renders whatever the FastAPI backend returns across three clean zones:

UI Zone

	

Components Rendered

	

User Interaction




Top Bar — Store & Credential Strip

	

Store selector dropdown (metaslab-dev-store, Client B, Client C), Environment badge (PROD / DEV_MYSHOPIFY), Scope Health pills (CAPI: OK, ads_read: OK, ads_management: OK, business_management: OK), [+ Add Store] and [Re-run Preflight] buttons

	

Switching stores scopes every button click to that store_id; missing scopes disable only the dependent buttons with an inline tooltip showing the exact missing permission




Left / Main Grid — Chapter Diagnostic Button Board

	

Collapsible Chapter Accordion Cards (Chapter 1: Signal, Chapter 2: Attribution & Privacy, Chapter 3: Auction & eCPM ...). Each card lists 1-click section buttons ([Run 2.1 Identity], [Run 2.2 Attribution], [Run 2.3 Domain/AEM], [Run 2.4 CRM CAPI], [Run 2.5 LDU], [Run 2.6 UTMs & MER]) plus a top-right [Run Full Chapter] button

	

Clicking any button shows an inline spinner, fires POST /api/v1/stores/{store_id}/diagnostics/..., and updates that button's status pill (PASS, WARN, FAIL)




Right Drawer / Bottom Panel — Instant Problem & Fix Report

	

Verdict Banner (PASSED / FAILED), KPI Metric Strip (pure Decimal strings), Priority Findings List (P0 CRITICAL -> P3 LOW), Meta fbtrace_id Receipt Badges, Copyable Fix JSON/Code Block, and [Preview PAUSED Fix] -> [Approve & Execute] HITL modal

	

Users copy the fix snippet or click [Preview PAUSED Fix] to inspect the exact API diff and authorize a safe PAUSED write

4.2 Unified Frontend JSON Response Contract (DiagnosticReportResponse)

Every diagnostic endpoint returns this identical envelope so one frontend Report Renderer handles Chapters 1 through 25 without custom per-chapter UI code:

{
  "run_id": "run_01JXYZ9A2B3C4D5E",
  "store_id": "store_metaslab_dev",
  "chapter": "2",
  "section": "2.2",
  "title": "Attribution Windows & 1d_view Inflation Audit",
  "executed_at": "2026-12-03T03:25:00Z",
  "overall_passed": false,
  "status_badge": "FAIL",
  "meta_api_receipts": [
    {
      "endpoint": "GET /v27.0/act_315927032853094/insights",
      "http_status": 200,
      "fbtrace_id": "A6Es5uD6WWmqM7NQmPVryeF"
    }
  ],
  "metrics": {
    "view_1d_conversion_share_pct": "60.00",
    "meta_vs_ga4_conversion_gap_pct": "62.00",
    "mer_ratio": "4.00"
  },
  "findings": [
    {
      "priority": "P1",
      "code": "VIEW_THROUGH_INFLATION",
      "severity": "high",
      "detail": "1d_view accounts for 60.00% of conversions, exceeding 35.00% cap.",
      "fix_action": "Switch optimization window to 7d_click (or 1d_click) and validate incrementality via GeoLift."
    }
  ],
  "fix_snippet": "utm_source=meta&utm_medium=paid_social&utm_campaign={{campaign.name}}_{{campaign.id}}&utm_content={{adset.name}}_{{adset.id}}&utm_term={{ad.name}}_{{ad.id}}&fb_placement={{placement}}",
  "available_hitl_fixes": [
    {
      "fix_id": "clone_adset_7d_click_paused",
      "label": "Clone Ad Set with 7d_click Only (PAUSED)",
      "requires_scope": "ads_management"
    }
  ]
}


5. Chapter 2 Live Guardrails Baked Into Core Plumbing

Every guardrail below is enforced automatically in app/services/ and app/core/ based on real bugs caught during Chapter 2 live verification:

Guardrail

	

Implementation Layer

	

Exact Rule Enforced




Token-Scope Preflight Separation

	

app/services/preflight.py + MetaMarketingApiClient

	

Never assumes a Dataset CAPI token can call /insights or /owned_domains. Inspects scopes upfront; passes tokens exclusively via Authorization: Bearer headers (zero token leakage in URLs or tracebacks).




13-Digit Millisecond _fbc / _fbp

	

app/services/capi_dispatcher.py

	

Emits fb.1.<13_digit_ms>.<fbclid> and fb.1.<13_digit_ms>.<rand> while preserving exact fbclid case sensitivity.




Unhashed Transport Fields & Integer lead_id

	

app/services/auditors/chapter1_auditor.py & chapter2_auditor.py

	

Carves out UNHASHED_META_TRANSPORT_FIELDS (fbc, fbp, client_ip_address, client_user_agent, lead_id, ctwa_clid) so valid unhashed cookies and integer lead_id never trigger false-positive raw-PII alerts; rejects hashed fbc/fbp as CRITICAL: HASHED_FBC_OR_FBP.




Pure Decimal Internally + Numeric JSON Wire

	

app/services/capi_dispatcher.py

	

Rejects bool, float, NaN, and Infinity across all DTOs (_to_finite_decimal()); converts monetary custom_data.value and item_price to JSON numbers (150.0) strictly inside _serialize_wire_event() at the outbound HTTP boundary.




Rogue Domain Allow List Fail-Closed

	

app/services/auditors/chapter2_auditor.py

	

Flags TRAFFIC_PERMISSIONS_ALLOWLIST_MISSING (high) if disabled and upgrades UNVERIFIED_FIRING_DOMAINS to high (passed=False) so rogue domains (e.g., metrics.example-store.com) immediately fail the audit. Keeps dev_myshopify root-domain verification honest (domain_verified=False).




CRM CAPI 168h Cutoff & Non-Ecommerce Schema

	

app/services/auditors/chapter2_auditor.py

	

Allows custom_data.event_source="crm" without ecommerce contents; enforces action_source="system_generated" and fails closed with CRITICAL: CRM_EVENT_AGE_EXCEEDS_7D if max_upload_lag_hours > 168.




Geo-Gated LDU Privacy Defense

	

app/services/auditors/chapter2_auditor.py

	

Sends data_processing_options: ["LDU"], country: 0, state: 0 strictly on opted-out regulated US/EU traffic and [] on non-regulated traffic (e.g., BD); fails closed with CRITICAL: LDU_HARDCODED_GLOBAL_OVERBLOCK if (1, 1000) exceeds regulated share by >10%.




AWS Integer Full-Jitter Retry + Cursor Guard

	

app/core/retry.py + MetaMarketingApiClient

	

Pure integer millisecond backoff (randint(0, min(cap_ms, base_ms * (1 << attempt)))) with injectable sleep_ms_fn for instant tests; seen_cursors + max_pages prevents infinite Graph API pagination loops.

6. Scalability Plan: Plugging In Chapters 3–25 Without Rewriting Core Plumbing

Adding a new Handbook chapter requires zero changes to app/core/, app/repositories/, authentication, pagination, retry logic, or the frontend Report Renderer. Chapters register themselves via a declarative Diagnostic Module Registry (app/services/registry.py):

Standard Auditor Interface (DiagnosticCheck Protocol): Every new chapter section implements one async/sync runner: run(store: StoreContext, graph_client: MetaMarketingApiClient, params: BaseModel) -> DiagnosticReportResponse.

Metadata-Driven UI Board (GET /api/v1/diagnostics/catalog): On page load, the frontend fetches the catalog of registered chapters, button labels, required token scopes, and optional input forms directly from FastAPI. Registering Chapter3AuctionAuditor automatically renders the Chapter 3 card and buttons ([Run 3.1 Auction Competition], [Run 3.2 Total Value], [Run 3.3 eCPM & Quality Rankings], [Run 3.4 Learning Phase], [Run 3.5 CPM Spike Audit]) in the UI.

Incremental Graph API Read Extensions: MetaMarketingApiClient already handles auth, retries, pagination, and Decimal parsing — each new chapter simply adds typed read methods (for example, get_ad_relevance_diagnostics() for Ch 3, get_adset_bidding_and_pacing() for Ch 4, get_audience_segment_breakdown() for Ch 5, get_video_hook_hold_metrics() for Ch 6, and get_catalog_match_rate() for Ch 18).

Shared HITL PAUSED Execution Pipeline: Every future Phase 2 fix button across Chapters 3–25 (e.g., pausing a bleeding ad set, setting a Cost Cap, or scheduling a +20% midnight budget rule) reuses the exact same /fixes/preview -> /fixes/execute 5-Gate Saga pipeline.