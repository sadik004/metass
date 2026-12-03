Cortexa Metas — Chapter 2 Product & Feature Manager Spec

API-Only Multi-Store SaaS + Antigravity MCP Architecture (Sections 2.1–2.6)

Author: Product & Feature Manager ("Boro Bhai")

Baseline: Master Meta Ads Engineering Handbook (Chapter 2: 2.1–2.6), chapter2_attribution_auditor.py, meta_capi.py, and chapter2_live_clients.py

Core Product Thesis: Onboarding a client store into Cortexa must feel as frictionless as adding a product to a shopping cart—and every Chapter 2 audit, attribution check, CRM CAPI dispatch, and mutation must execute 100% via Official Meta Graph API v27.0 + Antigravity MCP tools, with zero brittle browser clicks against React Ads Manager drawers.

1. Product Vision & Zero-UI-Fragility Principle

Agencies and growth engineers managing 5 to 50+ client stores fail at scale for one reason: operational state lives inside fragile UI workflows (such as Meta Ads Manager's React drawer input#js_up for dynamic UTMs or manual Events Manager toggle checks). During our live Chapter 2 engineering runs, six concrete failure modes surfaced on real Meta infrastructure (Dataset 1174315501626270, act_315927032853094, BM 1681207548938914, metaslab-dev-store.myshopify.com). This specification converts every one of those lessons into an API-first, fail-closed multi-store SaaS platform exposed both over REST and as coarse-grained Antigravity MCP tools.

Operational Pain (Observed Live)

	

Legacy Agency Behavior

	

Cortexa API + MCP Product Behavior




Token scope confusion (403 OAuthException #200 on /insights and /owned_domains)

	

Paste one token into .env and fail mid-run

	

Upfront Token-Scope Preflight splits Dataset CAPI Token from System User Token (ads_read, ads_management, business_management)




Rogue domain pollution (metrics.example-store.com sending 10% traffic into live dataset)

	

Notice weeks later when ROAS collapses

	

Automated audit_aem_domain() fail-closed gate (TRAFFIC_PERMISSIONS_ALLOWLIST_MISSING + UNVERIFIED_FIRING_DOMAINS = high)




Ads Manager React drawer fragility (input#js_up for dynamic UTMs)

	

Click through every ad manually or break Playwright selectors

	

Provision standardized 6-param dynamic UTMs via Marketing API v27.0 (url_tags) under HITL PAUSED gate




Global California LDU (1, 1000) over-blocking non-US regions

	

Flip LDU on globally and tank BD/EU retargeting

	

Store-level geo policy: ["LDU"] with (0, 0) strictly for opted-out US/EU regulated traffic; [] for non-regulated regions




Wire serialization & cookie drift (10-digit _fbc, string "150.00" value)

	

Silent EMQ degradation and schema rejections

	

Enforced 13-digit epoch ms _fbc/_fbp + pure Decimal internally with JSON-numeric wire serialization

2. Multi-Store Onboarding ("Add Store Like Cart") Data Model & Credential Vault

Users add unlimited client stores into a single workspace ("Cart") by supplying one validated onboarding payload. Every store is isolated by store_id (UUIDv7), carries an explicit environment tag (prod, staging, dev_myshopify), and runs an automated Preflight Capability Check before activation so missing permissions or dev-domain limitations are surfaced cleanly instead of crashing downstream audits.

2.1 Core Multi-Store Schema (Pydantic v2 / Postgres)

Entity

	

Key Fields

	

Constraints & Invariants




WorkspaceTenant

	

tenant_id, org_name, plan_tier, default_currency, hitl_approver_ids

	

Strict tenant isolation; all queries scoped by tenant_id




StoreProfile

	

store_id, tenant_id, brand_name, primary_domain, allowed_domains, environment (prod | staging | dev_myshopify), platform (shopify | woocommerce | custom), regulated_regions (["US_CA", "US_CO", "EU"]), default_currency

	

primary_domain normalized (lowercase, www. stripped); dev_myshopify explicitly annotates root DNS TXT unavailability without faking domain_verified=true




MetaAssetBinding

	

store_id, business_manager_id, ad_account_id (act_...), dataset_pixel_id, test_event_code (optional, non-prod only), sgtm_endpoint_url, automatic_advanced_matching_verified, traffic_permissions_allowlist_enabled

	

Hard guard blocks test_event_code whenever environment == "prod" (prod_test_code_leak == false)




CredentialVaultRecord

	

vault_id, store_id, credential_type, encrypted_ciphertext, kms_key_id, granted_scopes, last_preflight_at, preflight_status

	

AES-256-GCM envelope encryption per tenant; zero plaintext tokens in logs, exceptions, or MCP responses




StoreWebhookChannel

	

store_id, shopify_webhook_secret_ref, crm_webhook_secret_ref, ga4_property_id, ga4_service_account_ref

	

HMAC-SHA256 verification required on every inbound Shopify/CRM webhook

2.2 Credential Vault & Mandatory Token-Scope Split

A single Meta token must never be overloaded across Dataset CAPI and Marketing API governance. The vault enforces five distinct credential slots per store:

Vault Slot (credential_type)

	

Required Scopes / Auth

	

Used By

	

Preflight Endpoint Check




meta_capi_dataset_token

	

Dataset CAPI write (events)

	

Ch 1–2 Web & CRM CAPI dispatches

	

POST /v27.0/{dataset_id}/events (dry-run / test event code in non-prod)




meta_system_user_token

	

ads_read, ads_management, business_management

	

Ch 2.2 /insights, /adsets, Ch 2.3 /owned_domains, Ch 2.6 url_tags, Ch 3+

	

GET /v27.0/debug_token + GET /v27.0/{bm_id}/owned_domains + GET /v27.0/{act_id}/adsets?limit=1




store_commerce_api

	

Shopify Admin API (read_orders, read_products, read_privacy_settings)

	

Ch 2.5 Customer Privacy check, Ch 2.6 Shopify Net Revenue / MER

	

GET /admin/api/2025-10/shop.json




crm_webhook_hmac

	

Shared HMAC secret + CRM API key (HubSpot / GHL / custom)

	

Ch 2.4 QualifiedLead / Purchase S2S pipeline

	

Signature verification + lag SLA check (<= 24h median, <= 168h max)




ga4_data_api

	

Google Analytics Data API (analytics.readonly)

	

Ch 2.6 Meta vs. GA4 UTM gap reconciliation

	

runReport 1-day test query on sessionSource=meta

2.3 "Add Store Like Cart" 3-Step Onboarding Flow

Add to Cart (POST /api/v1/stores): User submits StoreProfile + MetaAssetBinding + vault credentials. Secrets are immediately encrypted via KMS; plaintext is discarded from memory.

Automated Preflight (POST /api/v1/stores/{store_id}/preflight): Runs parallel non-mutating checks—verifies meta_system_user_token scopes (distinguishing 403 #200 missing ads_read vs. missing business_management), inspects owned_domains, verifies sgtm_endpoint_url/healthy, and checks GA4/Shopify connectivity.

Store Health Badge Ready: Store transitions to ACTIVE_MONITORING (all scopes green) or DEGRADED_READONLY (e.g., CAPI token present, System User token pending—allowing Ch 2.1/2.4/2.5 while clearly flagging Ch 2.2/2.3/2.6 API gates).

3. Chapter 2 Feature Modules (2.1–2.6): REST API + Antigravity MCP Surface

To stay inside Cortexa's MCP schema budget while giving Antigravity full control across dozens of stores, every module exposes both a REST endpoint (for the SaaS UI/cron jobs) and a coarse-grained MCP tool parameterized by store_id. Phase 1 tools are strictly read-only; Phase 2 mutations require an explicit HITL approval_token, default to status="PAUSED", and execute compensating Saga rollback on partial failure.

3.1 Module Matrix (Sections 2.1–2.6)

Module

	

REST Endpoint

	

Antigravity MCP Tool

	

Key Inputs

	

Structured Output & Fail-Closed Gate




2.1 Identity Graph & Hash Hygiene

	

POST /v1/stores/{id}/ch2/identity-audit

	

metas_ch2_audit_identity

	

store_id, window_days, sampled user_data events

	

key_coverage_pct (em>=70%, ph>=50%, external_id>=60%, fbp>=80%), graph_strength (strong|moderate|weak), fails closed on UNHASHED_PII_DETECTED or HASHED_FBC_OR_FBP




2.2 Attribution Windows & 1d_view Inflation

	

POST /v1/stores/{id}/ch2/attribution-audit

	

metas_ch2_audit_attribution

	

store_id, date_preset, attribution_windows (default ["7d_click","1d_click","1d_view"])

	

Pulls live v27.0/{act_id}/insights + /adsets (Graph API v27.0 Ads Action Stats); blocks deprecated 7d_view/28d_view (Meta Attribution Settings 2026); fails closed on VIEW_THROUGH_INFLATION (>=35%) or GA4_VS_META_MISMATCH (>40%)




2.3 AEM, Domain Ownership & Rogue Domain Defense

	

POST /v1/stores/{id}/ch2/domain-aem-audit

	

metas_ch2_audit_domain_aem

	

store_id, live firing domain telemetry

	

Queries v27.0/{bm_id}/owned_domains; enforces DOMAIN_NOT_VERIFIED (critical in prod, annotated advisory in dev_myshopify), TRAFFIC_PERMISSIONS_ALLOWLIST_MISSING (high), and UNVERIFIED_FIRING_DOMAINS (high -> passed=False)




2.4 Offline / CRM CAPI Dispatcher & SLA Audit

	

POST /v1/stores/{id}/ch2/crm-capi/dispatch

	

metas_ch2_crm_capi_dispatch

	

store_id, event_name (QualifiedLead|Purchase), lead_id, value (Decimal), currency, event_time

	

Enforces action_source="system_generated", custom_data.event_source="crm", event_time age <= 168h (Meta CAPI Server Event Parameters), numeric wire value, returns fbtrace_id + audit_offline_crm() SLA status (median<=24h, match>=60%)




2.5 Geo-Gated LDU Privacy Auditor

	

POST /v1/stores/{id}/ch2/ldu-audit

	

metas_ch2_audit_ldu

	

store_id, geo-bucketed event sample

	

Audits ldu_flagged_rate_pct vs. regulated_traffic_rate_pct; fails closed on LDU_HARDCODED_GLOBAL_OVERBLOCK (country=1, state=1000 with excess >10%), LDU_OVER_BLOCKING, or LDU_MISSING_FOR_REGULATED_STATES




2.6 Multi-Store MER Triangulation & Dynamic UTM Provisioner

	

POST /v1/stores/{id}/ch2/mer-reconcile & POST /v1/stores/{id}/ch2/utms/apply

	

metas_ch2_reconcile_mer & metas_ch2_apply_utms

	

store_id, date_range, ad_ids[], approval_token (for mutation)

	

Computes MER = Total Net Revenue / Total Ad Spend across Meta 7dC/1dC/1dV, GA4 (utm_source=meta), and Shopify Net Orders; apply_utms updates url_tags via Marketing API v27.0 strictly on PAUSED or HITL-approved ads

3.2 Phase 2 HITL PAUSED Mutation Contract (Zero Unsupervised Live Writes)

Every mutating action across Chapter 2 (such as updating url_tags on ads, cloning an ad set from 7dC/1dV to 7dC only, or enabling PAUSED test ad sets) passes through the 5-Gate Fail-Closed Verifier:

Gate 1 (Scope & Tenant Auth): Confirms meta_system_user_token holds ads_management and belongs to store_id.

Gate 2 (Schema & Invariant Check): Validates pure Decimal amounts, valid v27.0 attribution_spec (zero 7d_view/28d_view), and complete 6-parameter UTM string (utm_source, utm_medium, utm_campaign, utm_content, utm_term, fb_placement).

Gate 3 (Environment Guard): Blocks test_event_code on prod stores and blocks live spend activation without explicit sign-off.

Gate 4 (HITL Approval Token): Requires a short-lived signed approval_token generated after the user previews the exact diff in the SaaS UI or Antigravity chat.

Gate 5 (Hardcoded PAUSED + Saga Rollback): Newly created campaigns/ad sets/ads are created with status="PAUSED". If any step in a multi-ad batch fails with a non-retryable 4xx, the orchestrator executes compensating DELETE/revert calls so zero orphaned or half-tagged objects remain.

4. Production Guardrails Learned from Real Chapter 2 Engineering Bugs

Every guardrail below maps directly to a real defect we caught and fixed during Chapter 2 live lab testing:

Real Bug Observed

	

Root Cause

	

Enforced SaaS & MCP Guardrail




False-positive raw-PII alert on fbc/fbp/IP/UA & rejection of lead_id

	

PII scanner checked every user_data key uniformly

	

Carve out UNHASHED_META_TRANSPORT_FIELDS (fbc, fbp, client_ip_address, client_user_agent, lead_id, ctwa_clid); accept integer lead_id; skip raw-PII flag on HASHED_USER_DATA_FIELDS matching 64-char SHA256_HEX_RE (for both scalar str and list-wrapped list[str])




10-digit seconds emitted in _fbc / _fbp

	

Used int(time.time()) instead of milliseconds

	

Enforce format_fbc() / format_fbp() emitting 13-digit epoch milliseconds (fb.1.<ms>.<fbclid>) while preserving exact fbclid case




Automatic Advanced Matching 9/9 switches OFF by default on new Pixel

	

Meta dataset defaults to AutoMatch disabled

	

Onboarding preflight checks /{pixel_id}?fields=automatic_matching_fields and raises an onboarding P1 checklist item until all 9 fields are enabled




403 OAuthException #200 when calling /insights & /owned_domains

	

Dataset CAPI token lacks ads_read and business_management

	

Separate meta_capi_dataset_token and meta_system_user_token in vault; fail fast on 403 with ExternalApiError(fbtrace_id=...) while retrying 429, 5xx, and Meta 400 rate-limit codes {4, 17, 613, 80000, 80003, 80004} via integer full-jitter backoff




metrics.example-store.com polluted live dataset 1174315501626270 (10% traffic)

	

Traffic Permissions Allow List was not enabled, and UNVERIFIED_FIRING_DOMAINS was only medium

	

Upgraded UNVERIFIED_FIRING_DOMAINS to high (passed=False) and added TRAFFIC_PERMISSIONS_ALLOWLIST_MISSING (high) in chapter2_attribution_auditor.py




.myshopify.com dev stores cannot verify root DNS TXT

	

Platform subdomain ownership restriction

	

StoreProfile.environment == "dev_myshopify" keeps domain_verified=False honestly (zero faking) while tagging DOMAIN_NOT_VERIFIED as expected-in-dev vs. blocking-in-prod




CRM CAPI serialized "value": "150.00" as string & required ecommerce contents

	

Decimal JSON-dumped as string; ecommerce schema reused for CRM

	

Keep pure Decimal internally across L0/L1; convert monetary value / item_price to JSON numbers strictly at _serialize_wire_event() HTTP boundary; allow event_source="crm" without contents; enforce <= 168h age cutoff




Hardcoded California LDU (1, 1000) risks blocking global traffic

	

Developers apply CCPA LDU globally

	

Store-level regulated_regions policy sends ["LDU"] with (0, 0) auto-geo strictly on opted-out regulated US/EU traffic and [] on non-regulated traffic (e.g., BD); over_blocking_excess_pct > 10% fails closed




Fragile React Ads Manager DOM (input#js_up) for dynamic UTMs

	

UI selectors change across Meta releases

	

Provision dynamic UTMs strictly via Marketing API v27.0 url_tags field on Ad Creative/Ad objects; reserve Cortexa stealth strictly for read-only verification where no Meta API exists (such as Events Manager UI Traffic Permissions confirmation)

5. Clean 3-Tier Architecture

The platform enforces strict downward-only dependency boundaries so unit tests run in milliseconds with zero network calls and zero unittest.mock:

Layer

	

Responsibility

	

Concrete Modules

	

Strict Invariants




L0 — Pure Domain & Auditors

	

Frozen Pydantic v2 DTOs, pure Decimal math, deterministic pillar auditors, negative-trap evaluators

	

chapter1_signal_auditor.py, chapter2_attribution_auditor.py, chapter3_auction_auditor.py ... chapter25_*

	

Zero HTTP, zero float math, zero time.sleep, zero except: pass, ClassVar[bool] = False on Test* models




L1 — Live API Gateways & Vault

	

httpx.Client DI clients for Meta Graph v27.0, Shopify Admin, GA4 Data API, and KMS Credential Vault

	

meta_capi.py, chapter2_live_clients.py (MetaMarketingApiClient), StoreVaultService

	

Bearer auth headers (never query-string tokens), AWS integer full-jitter retry on 429/5xx/Meta-400, fast-fail 4xx (ExternalApiError), seen_cursors + max_pages pagination guard, numeric JSON wire serialization




L2 — SaaS REST API & Antigravity MCP Surface

	

Multi-tenant FastAPI routers, scheduled multi-store audit workers, and coarse-grained Antigravity MCP tools

	

meta_hospital_tools.py, stores_router.py, ch2_mcp_router.py

	

Tenant-scoped store_id routing, 5-Gate Fail-Closed Verifier, HITL approval_token + status="PAUSED" default + Saga rollback

6. Roadmap to Chapter 3+ Integration

Because Store Onboarding + Credential Vault + MetaMarketingApiClient are built cleanly in Chapter 2, Chapters 3 through 25 plug directly into the same multi-store spine without re-architecting authentication, pagination, or fail-closed safety:

Phase

	

Chapters

	

New Capabilities Plugging Into This Spine




Phase A (Next — Level 2)

	

Ch 3 (Auction, Total Value, eCPM, Learning Phase) & Ch 4 (Bidding & Pacing)

	

Extend MetaMarketingApiClient with /insights breakdowns (impressions, cpm, outbound_clicks, video_p25_watched_actions, quality_ranking, engagement_rate_ranking, conversion_rate_ranking) and /adsets learning_stage_info + bid_strategy -> feed directly into Chapter3AuctionAuditor and Chapter4BiddingPacingAuditor




Phase B (Level 3)

	

Ch 5 (Consolidation/ASC), Ch 6 (Creative Fatigue), Ch 7 (Scaling)

	

Add Ad-level creative metrics (Hook Rate, Hold Rate, Frequency, FTIR) and Audience Segment breakdowns (new, engaged, existing) + HITL-gated PAUSED Post ID graduation and midnight +20% budget scheduling




Phase C (Level 4–5)

	

Ch 8–14 (Incrementality/MER, Daily SOP, BM Security, Automated Guardrails)

	

Multi-store 15-minute Morning Triage cron across all onboarded stores in the Cart, automated Slack/Webhook Spend Velocity Breakers, and BM 2FA/CFS health monitoring




Phase D (Level 6–7)

	

Ch 15–25 (sGTM/Cookie Keeper, DPA Catalogs, COD Defense, Robyn MMM, Fail-Closed v27.0)

	

Per-store sGTM Stape API provisioning, Commerce Manager Catalog Match Rate (>=95%) checks, COD two-stage webhook automation, and Colab MCP econometrics (meta_run_econometrics_colab)