Appended Chapter 21 (21.0–21.5 + CHAPTER_DIAGNOSTIC_REGISTRY["chapter_21"]) to SaaS MCP Software while preserving all existing chapters.

Commit 3461709 Hardening Recorded: _q2_floor() (ROUND_DOWN) for CFS (2.995 -> 2.99 WARNING_ZONE), CH21_CFS_CPM_INFLATION_CONFIRMED, CH21_CCPA_REGION_PRIVACY_DISABLED, CH21_SPECIAL_AD_RADIUS_MISSING, and CH21_BUSINESS_INFO_UNVERIFIED / CH21_BANK_FACEBK_PREAPPROVAL_MISSING scaling blocks.

Live act_315927032853094 Grounding: Billing Hub (Address: Bangladesh, Currency: Argentine Peso ARS, 0 payment methods, $300.00 Meta daily cap, Visa outside-Argentina restriction), Business Support Home (No support cases), and MetaAdsUiNavigator SPA left-rail hydration (wait_for_text + multi-anchor drawer).

Track 2 Registry Plug-In: Pure FastAPI + Official Meta Graph API v27.0 routes (/api/v1/diagnostics/ch21/*) with zero Cortexa MCP or browser runtime dependency.

Below is the ready-to-save Markdown spec for docs/ch21_meta_api_dashboard_spec.md:

Markdown
# Standalone Meta Ads API Diagnostic Dashboard — Chapter 21 Spec (Sections 21.1–21.5)

**Architecture Track:** Track 2 — Pure FastAPI + Official Meta Marketing API `v27.0` + CMP/sGTM/Shopify Privacy Connectors + Button-Driven Diagnostic UI (**Zero Cortexa MCP, Zero Browser Automation in SaaS Runtime**, Zero Unapproved Mutations).

**Reference Auditor & Hardening:** `src/cortexa/session/chapter21_governance_cfs_privacy_billing_auditor.py` (`Chapter21GovernanceCfsPrivacyBillingAuditor`, commit `3461709`, `50.0 / 50 (100%)`, `6/6` pytest passed in `1.02s`, zero `arch_gate` violations, pure `Decimal` math with `allow_inf_nan=False`, zero binary `float`).

**Verified Live Lab Baseline (`act_315927032853094`):**
- **Billing Hub (`/latest/billing_hub/payment_settings/`):** `Address: Bangladesh`, `Currency: Argentine Peso ARS`, `0` payment methods (`You haven't added any payment methods.`), `Daily spending limit (set by Meta): $ 300.00`, `Business name: -`, `Tax ID: -`, and active Visa outside-Argentina restriction notice — proving `CH21_CURRENCY_MISMATCH`, `CH21_BUSINESS_INFO_UNVERIFIED`, and `CH21_BANK_FACEBK_PREAPPROVAL_MISSING` must be hard `scaling_blocked=True` preflight gates.
- **Business Support Home (`/business-support-home/`):** `Recent account issues (Nov 11, 2026 - Dec 10, 2026)`, `No support cases`.
- **Special Ad Categories Drawer:** Read-only verified via campaign edit drawer with multi-anchor hydration (`("Campaign bid strategy", "Special Ad Categories", "Campaign name")`).
- **Optional Local/Agency UI Verification Note (`MetaAdsUiNavigator`, commit `3461709`):** Meta's Billing Hub and Business Support Home left navigation rails render `>20` chars before the main React pane hydrates. Adding `wait_for_text` anchor polling (`"Currency"` / `"Your support cases"`) inside `safe_body_text()` and multi-anchor `open_campaign_edit_drawer()` eliminated false timeouts and reduced all 3 live Chrome checks to 1 script / 28s total.

---

## 21.0 Track 2 Pure API SaaS vs. Optional Cortexa MCP / UI-Only Boundary Matrix

| Diagnostic Area | Track 2 Pure API SaaS (Meta Graph API `v27.0` + FastAPI, Zero MCP) | Optional Cortexa MCP / UI-Only (Guided Checklist Slots in SaaS) |
| --- | --- | --- |
| **21.1 Customer Feedback Score (CFS)** | `GET /v27.0/{act_id}/insights?level=account` (baseline vs current CPM multiplier `>= 2.00x` inflation check) + scheduled 14d/30d audit cadence tracker. | Account Quality / Business Support Home CFS `0.00–5.00` readback (`inspect_business_support_home()`), plus 4-step recovery protocol attestation (exaggerated claims removed, high-complaint SKUs paused, instant tracking SMS/WhatsApp, 48h happy call). |
| **21.2 GDPR / CCPA Consent Mode & LDU** | `POST /v27.0/{dataset_id}/events` payload inspection (`data_processing_options=["LDU"]`, `country=0, state=0` auto-geo vs `[]` on non-regulated regions) + Shopify Admin API region-specific privacy check + sGTM `x-ga-gcs` denied-block probe. | Cookiebot/Pandectes CMP banner & GTM Consent Overview UI verification + EU "Reject All" DevTools zero-event check. |
| **21.3 Special Ad Categories** | `GET /v27.0/{act_id}/campaigns?fields=id,name,special_ad_categories` + `GET /v27.0/{act_id}/adsets?fields=id,targeting` (Age `18-65+` & Gender `All` lock, `>= 15 mi / 25 km` radius with `None` fail-closed, Special Ad Audience vs standard Lookalike) + `GET /v27.0/{act_id}/insights` (48-72h CPQL vs target). | Campaign Edit Drawer Special Ad Categories confirmation (`inspect_special_ad_categories()`), Creative-Led Filtering review, and Instant Form Conditional Logic preview. |
| **21.4 Billing, Credit Line & BM Ownership** | `GET /v27.0/{act_id}?fields=currency,timezone_name,funding_source_details,spend_cap,amount_spent,account_status` + `GET /v27.0/{bm_id}?fields=verification_status,owned_ad_accounts,owned_pages,owned_pixels` (catches live `ARS` currency mismatch, unverified BM, and `$10k+/mo x 3mo` Credit Line eligibility). | Billing & Payments Hub visual audit (`inspect_billing_hub()` — Visa geo-restriction notices, backup card from different bank, `FACEBK *ADS` bank pre-approval attestation). |

---

## 21.1 Customer Feedback Score (CFS) & CPM Penalty Defense (`audit_customer_feedback`)

- **Phase-1 Detect Button:** `Run 21.1 Customer Feedback Score & CPM Penalty Audit` -> `POST /api/v1/diagnostics/ch21/customer-feedback`
- **Hardened Thresholds & `ROUND_DOWN` Floor (Commit `3461709`):**
  - **Floor Quantization (`_q2_floor()`):** Quantizes `cfs_score` with `ROUND_DOWN` so boundary values like `Decimal("2.995")` floor to `2.99` (`WARNING_ZONE`, `overall_passed=False`) instead of escaping upward to `3.00 HEALTHY`.
  - **4 Score Tiers:**
    - `< 1.00` -> `BANNED` (`CH21_CFS_PAGE_BANNED`)
    - `1.00–1.99` -> `DELIVERY_PENALTY` (2x–3x CPM, `CH21_CFS_DELIVERY_PENALTY`)
    - `2.00–2.99` -> `WARNING_ZONE` (`< 2.50` fires `CH21_CFS_BELOW_2_5_ACTION_REQUIRED`; `2.50–2.99` fires `CH21_CFS_WARNING_ZONE`)
    - `>= 3.00` -> `HEALTHY`
  - **Blocking Codes (`_CFS_BLOCK_CODES` -> `scaling_blocked=True`):** `CH21_CFS_PAGE_BANNED`, `CH21_CFS_DELIVERY_PENALTY`, `CH21_CFS_BELOW_2_5_ACTION_REQUIRED`, `CH21_CFS_RECOVERY_PROTOCOL_INCOMPLETE`, and `CH21_CFS_CPM_INFLATION_CONFIRMED` (`cpm_multiplier >= 2.00` in `DELIVERY_PENALTY` or `WARNING_ZONE`).
  - **Audit Cadence:** Max `14d` when recovering (`< 3.00`), max `30d` when healthy (`CH21_CFS_AUDIT_STALE`).

---

## 21.2 GDPR / CCPA Consent Mode & Limited Data Use (`audit_privacy_ldu`)

- **Phase-1 Detect Button:** `Run 21.2 GDPR / CCPA & LDU Compliance Audit` -> `POST /api/v1/diagnostics/ch21/privacy-ldu`
- **Hardened Blockers (`_PRIVACY_BLOCK_CODES` -> `scaling_blocked=True`, Commit `3461709`):**
  - **EU/UK GDPR:**
    - `CH21_GDPR_CMP_OR_GTM_MISSING`: Cookiebot/Pandectes CMP + GTM Consent Overview required.
    - `CH21_GDPR_CONSENT_SIGNALS_NOT_ENFORCED`: `ad_storage` and `ad_user_data` must be enforced on Pixel & GA4 tags.
    - `CH21_GDPR_CONSENT_LEAK_ON_DENIED`: Events must not fire when `x-ga-gcs` is denied or EU "Reject All" is clicked.
  - **US CCPA & LDU:**
    - `CH21_CCPA_REGION_PRIVACY_DISABLED`: Shopify region-specific privacy required for US regulated states (blocking).
    - `CH21_CCPA_LDU_MISSING_ON_OPTOUT`: California/CCPA opt-out must send `data_processing_options=["LDU"]` or use `AUTO_GEO_0_0`.
    - `CH21_LDU_OVER_APPLIED_NON_REGULATED`: Blocks `GLOBAL_ALL_USERS` LDU or active LDU in non-regulated regions (e.g., BD), protecting retargeting pools.

---

## 21.3 Special Ad Categories & Regulated Vertical Compliance (`audit_special_ad_category`)

- **Phase-1 Detect Button:** `Run 21.3 Special Ad Categories Audit` -> `POST /api/v1/diagnostics/ch21/special-ad-category`
- **Hardened Blockers (`_SPECIAL_AD_BLOCK_CODES` -> `scaling_blocked=True`, Commit `3461709`):**
  - **Regulated Verticals (`HOUSING`, `CREDIT`, `EMPLOYMENT`, `POLITICS`):**
    - `CH21_SPECIAL_AD_CATEGORY_MISSING`: Mandatory exact vertical match.
    - `CH21_SPECIAL_AD_DEMOGRAPHIC_UNLOCKED`: Age `18-65+` and Gender `All` must remain locked.
    - `CH21_SPECIAL_AD_RADIUS_TOO_SMALL`: Minimum targeting radius is `15.00 miles` / `25.00 km`.
    - `CH21_SPECIAL_AD_RADIUS_MISSING`: Fail-closed when `category_required=True` and both `targeting_radius_miles` and `targeting_radius_km` are `None`.
    - `CH21_SPECIAL_AD_STANDARD_LOOKALIKE_USED`: Standard Lookalike disallowed; use Special Ad Audience.
  - **Over-Declaration Guard:** Flags `CH21_SPECIAL_AD_CATEGORY_UNNECESSARILY_ENABLED` when `declared_vertical == "NONE"` but a Special Ad Category is turned on.
  - **3 Pro Techniques & CPQL:** Scores Qualified-Seed Special Ad Audience (`CH21_SPECIAL_AD_AUDIENCE_UNSEEDED`), Creative-Led Filtering (`CH21_SPECIAL_AD_CREATIVE_FILTER_MISSING`), Instant Form Conditional Logic (`CH21_SPECIAL_AD_CONDITIONAL_LOGIC_MISSING`), and 48–72h CPQL (`CH21_SPECIAL_AD_CPQL_ABOVE_TARGET`).

---

## 21.4 Billing, Credit Line & BM Ownership Architecture (`audit_billing_bm_ownership`)

- **Phase-1 Detect Button:** `Run 21.4 Billing, Credit Line & BM Ownership Audit` -> `POST /api/v1/diagnostics/ch21/billing-bm-ownership`
- **Hardened Blockers (`_BILLING_BLOCK_CODES` -> `scaling_blocked=True`, Commit `3461709`):**
  - **BM Ownership & Verification:** `CH21_BM_NOT_CLIENT_OWNED`, `CH21_ASSETS_NOT_IN_CLIENT_BM`, `CH21_BUSINESS_INFO_UNVERIFIED` (blocking), plus `CH21_AGENCY_PARTNER_ACCESS_MISSING`.
  - **Payment Resilience:** `CH21_PAYMENT_FAILED_ACTIVE_DISRUPTION`, `CH21_BACKUP_PAYMENT_METHOD_MISSING` (`< 2` valid methods or backup card not from a different bank), and `CH21_BANK_FACEBK_PREAPPROVAL_MISSING` (blocking — grounded in live `act_315927032853094` Visa restriction & `0` payment methods).
  - **Immutable Account Locks & Credit Line:** `CH21_TIMEZONE_MISMATCH`, `CH21_CURRENCY_MISMATCH` (grounded in live `ARS` vs `BDT`/`USD` mismatch), and `CH21_META_CREDIT_LINE_NOT_APPLIED` when verified BM spends `>= $10,000.00/mo` for `>= 3` consecutive months.

---

## 21.5 Unified `run_audit()`, Pure-Decimal Report Card & `CHAPTER_DIAGNOSTIC_REGISTRY["chapter_21"]`

### Pure-Decimal Report Card JSON Contract (`POST /api/v1/diagnostics/ch21/run-all`)

```json
{
  "chapter": "21",
  "ad_account_id": "act_315927032853094",
  "overall_passed": false,
  "scaling_blocked": true,
  "customer_feedback_audit": {
    "passed": false,
    "cfs_score": "2.99",
    "tier": "WARNING_ZONE",
    "cpm_multiplier": "2.15",
    "recovery_protocol_complete": true,
    "findings": [
      "CH21_CFS_WARNING_ZONE: CFS 2.99 in 2.00-2.99 warning zone; monitor bi-weekly toward 3.00+.",
      "CH21_CFS_CPM_INFLATION_CONFIRMED: Current CPM is 2.15x baseline (21.50 vs 10.00)."
    ]
  },
  "privacy_ldu_audit": {
    "passed": false,
    "gdpr_compliant": true,
    "ccpa_ldu_compliant": false,
    "ldu_over_applied": false,
    "findings": [
      "CH21_CCPA_REGION_PRIVACY_DISABLED: Enable Shopify Region-specific privacy for US regulated states."
    ]
  },
  "special_ad_category_audit": {
    "passed": false,
    "category_required": true,
    "category_properly_declared": true,
    "pro_techniques_score": 3,
    "findings": [
      "CH21_SPECIAL_AD_RADIUS_MISSING: Regulated Special Ad Category requires explicit targeting radius (>= 15 miles / 25 km)."
    ]
  },
  "billing_bm_ownership_audit": {
    "passed": false,
    "bm_ownership_sound": false,
    "billing_resilient": false,
    "credit_line_eligible": false,
    "timezone_matched": true,
    "currency_matched": false,
    "findings": [
      "CH21_BUSINESS_INFO_UNVERIFIED: Complete BM Business Verification (green Verified badge) before scaling.",
      "CH21_BACKUP_PAYMENT_METHOD_MISSING: Add Primary Corporate Card + Backup Card from a different bank.",
      "CH21_BANK_FACEBK_PREAPPROVAL_MISSING: Pre-approve FACEBK *ADS charges with issuing bank to prevent fraud blocks.",
      "CH21_CURRENCY_MISMATCH: Ad Account currency 'ARS' != store/backend 'BDT' (locked after creation)."
    ]
  },
  "priority_fix_plan": [
    "CH21_CFS_CPM_INFLATION_CONFIRMED",
    "CH21_CCPA_REGION_PRIVACY_DISABLED",
    "CH21_SPECIAL_AD_RADIUS_MISSING",
    "CH21_BUSINESS_INFO_UNVERIFIED",
    "CH21_BACKUP_PAYMENT_METHOD_MISSING",
    "CH21_BANK_FACEBK_PREAPPROVAL_MISSING",
    "CH21_CURRENCY_MISMATCH"
  ],
  "warnings": []
}
```

### Registry Entry (`app/api/routes/registry.py`)

```python
CHAPTER_DIAGNOSTIC_REGISTRY["chapter_21"] = {
    "chapter_id": "chapter_21",
    "title": "System Governance, Customer Feedback Score, Privacy/LDU, Special Ad Categories & Billing Architecture",
    "auditor_class": "Chapter21GovernanceCfsPrivacyBillingAuditor",
    "api_version": "v27.0",
    "saas_runtime_mode": "pure_meta_graph_api_zero_mcp",
    "run_all_route": "/api/v1/diagnostics/ch21/run-all",
    "verified_commit": "3461709",
    "verified_score": "50.0/50 (100%)",
    "phase1_detect_routes": [
        {
            "section": "21.1",
            "button_label": "Run 21.1 Customer Feedback Score & CPM Penalty Audit",
            "method": "POST",
            "path": "/api/v1/diagnostics/ch21/customer-feedback",
            "read_only": True,
            "graceful_preflights": [
                "q2_floor_round_down_2_995_guard",
                "cpm_2x_inflation_blocks_scaling",
                "14d_recovering_vs_30d_healthy_cadence",
            ],
        },
        {
            "section": "21.2",
            "button_label": "Run 21.2 GDPR / CCPA & LDU Compliance Audit",
            "method": "POST",
            "path": "/api/v1/diagnostics/ch21/privacy-ldu",
            "read_only": True,
            "graceful_preflights": [
                "ccpa_region_privacy_blocks_scaling",
                "ldu_global_overblock_guard",
                "sgtm_x_ga_gcs_denied_check",
            ],
        },
        {
            "section": "21.3",
            "button_label": "Run 21.3 Special Ad Categories Audit",
            "method": "POST",
            "path": "/api/v1/diagnostics/ch21/special-ad-category",
            "read_only": True,
            "graceful_preflights": [
                "none_radius_fail_closed_guard",
                "15mi_25km_min_radius_and_18_65_lock",
                "special_ad_audience_vs_lookalike",
            ],
        },
        {
            "section": "21.4",
            "button_label": "Run 21.4 Billing, Credit Line & BM Ownership Audit",
            "method": "POST",
            "path": "/api/v1/diagnostics/ch21/billing-bm-ownership",
            "read_only": True,
            "graceful_preflights": [
                "unverified_bm_and_facebk_preapproval_block",
                "currency_timezone_immutable_lock",
                "10k_3mo_credit_line_eligibility",
            ],
        },
    ],
    "phase2_hitl_action_routes": [
        {
            "section": "21.2",
            "button_label": "Export Region-Gated LDU (0,0) & Consent Mode Patch",
            "method": "POST",
            "path": "/api/v1/actions/ch21/export-ldu-consent-patch",
            "default_status": "PAUSED",
            "requires_hitl_confirmation": True,
            "saga_rollback": False,
        },
        {
            "section": "21.4",
            "button_label": "Generate Client BM Ownership, Backup Card & Credit Line Remediation Pack",
            "method": "POST",
            "path": "/api/v1/actions/ch21/export-billing-bm-remediation",
            "default_status": "PAUSED",
            "requires_hitl_confirmation": True,
            "saga_rollback": False,
        },
    ],
}
```


Whenever you're ready after committing docs/ch21_meta_api_dashboard_spec.md, send the word and we'll kick off Chapter 22 adversarial probes.

SaaS MCP Software
Open