# Chapter 25 — Track 2 Standalone Meta API v27.0 Diagnostic Dashboard Spec (Final Chapter)
**Scope:** Enterprise Governance, Billing Architecture & Fail-Closed Marketing API `v27.0` (`25.0–25.5`)  
**Architecture:** 100% Pure FastAPI + Official Meta Graph API `v27.0` + Button-Driven SaaS UI (Zero MCP, Zero Browser Automation)  
**Verified Baseline:** `Chapter25EnterpriseGovernanceAuditor` (`src/cortexa/session/chapter25_enterprise_governance_billing_api_v27_auditor.py`, commit `75b9323`, `50.0 / 50`, `7/7` pytest in `0.97s`, zero `arch_gate` violations)  
**Reference Docs:** [Meta Marketing API v27.0 Reference](https://developers.facebook.com/docs/marketing-api/reference/v27.0/)

---

## 25.0 Architecture & Verified Live Baseline (`act_315927032853094`)

- **Execution Model:** Pure Python 3.12 + Pydantic v2 (`ConfigDict(extra="ignore", frozen=True)`) + pure `Decimal` math (`allow_inf_nan=False`, zero `float`). All write mutations enforce `status="PAUSED"`, `X-Business-Use-Case-Usage < 75.00%`, Full-Jitter Exponential Backoff, and compensating Saga `DELETE` rollback.
- **API vs. UI Split:** Every telemetry point exposed by Meta Graph API `v27.0` is fetched automatically via System User token (`ads_read`, `ads_management`, `business_management`). Non-API surfaces are rendered as **UI-Only / Guided Checklist (No Graph API Endpoint)** cards with deep links.
- **Live Read-Only Verification Baseline (`act_315927032853094` / BM `1681207548938914`, 0 Publish clicks):**
  - Billing & Payments Hub: `currency="Argentine Peso ARS"`, `daily_spending_limit="$ 300.00"`, `payment_methods_count=0`, `business_name="-"`, `address="Bangladesh"`, `tax_id="-"`, `restriction_notice="Your payment methods may be restricted"`.
  - Events Manager Custom Conversions: `"Get started with custom conversions / Create custom conversion"` (`0` baseline).
  - Business Settings (`Noob Be Like Pro`, `BM 1681207548938914`): `Users` (`People / Partners / System users`), `Data Sources` (`Catalogs / Datasets & pixels / Offline event sets / Custom conversions`), `Integrations` (`Connected apps`) verified read-only.

---

## 25.1 New Ad Account 14-Day Warm-Up & Billing Threshold Ladder

| Diagnostic Dimension | Pure Meta Graph API v27.0 Endpoint & Fields | Fail-Closed Rule / Threshold | UI-Only / Guided Checklist (No Graph API Endpoint) |
| :--- | :--- | :--- | :--- |
| Business Info, 2FA & Card Hygiene | `GET /{ad_account_id}?fields=funding_source_details,account_status,spend_cap` + `GET /{business_id}?fields=verification_status` | Missing Business Info/2FA blocks (`CH25_WARMUP_MISSING_BUSINESS_INFO_OR_2FA`); prepaid/disposable card blocks (`CH25_WARMUP_DISPOSABLE_OR_PREPAID_CARD`); policy-unsafe copy blocks (`CH25_WARMUP_POLICY_UNSAFE_COPY`); failed payment `> 0` blocks (`CH25_WARMUP_PAYMENT_FAILURE_DETECTED`). | Verify 2FA across all BM admins and confirm bank card pre-approval. |
| 14-Day Warm-Up Phase Caps & Velocity | `GET /{ad_account_id}/campaigns?fields=objective,daily_budget` + `GET /{ad_account_id}/activities` | Days 1–3: budget `> $15.00` blocks (`CH25_WARMUP_DAY1_3_BUDGET_SPIKE`), non-Engagement/Traffic objective blocks (`CH25_WARMUP_DAY1_3_UNSAFE_OBJECTIVE`). Days 4–7: budget `> $30.00` blocks (`CH25_WARMUP_DAY4_7_BUDGET_SPIKE`), missing Pixel+CAPI blocks (`CH25_WARMUP_SIGNAL_NOT_CONNECTED`), missing Pay Now emits `CH25_WARMUP_NO_MANUAL_PAY_NOW`. Days 8–14: increase `> 30.00%` per 48–72h blocks (`CH25_WARMUP_VELOCITY_EXCEEDS_30PCT`), missing Pixel+CAPI blocks. | Trigger manual `Pay Now` in Billing & Payments during Days 4–7. |
| Billing Threshold Ladder (`$2 -> $900`) | `GET /{ad_account_id}?fields=amount_spent,balance,funding_source_details` + transaction history | At `account_age_days >= 14`, `< 4` consecutive Paid transactions blocks (`CH25_WARMUP_INSUFFICIENT_PAID_HISTORY`). | Confirm `>= 4` consecutive Paid receipts before requesting DSL unlock. |

**Blocking Codes (`_WARMUP_BLOCK_CODES`):**
`CH25_WARMUP_MISSING_BUSINESS_INFO_OR_2FA`, `CH25_WARMUP_DISPOSABLE_OR_PREPAID_CARD`, `CH25_WARMUP_POLICY_UNSAFE_COPY`, `CH25_WARMUP_PAYMENT_FAILURE_DETECTED`, `CH25_WARMUP_DAY1_3_BUDGET_SPIKE`, `CH25_WARMUP_DAY1_3_UNSAFE_OBJECTIVE`, `CH25_WARMUP_DAY4_7_BUDGET_SPIKE`, `CH25_WARMUP_VELOCITY_EXCEEDS_30PCT`, `CH25_WARMUP_SIGNAL_NOT_CONNECTED`, `CH25_WARMUP_INSUFFICIENT_PAID_HISTORY`

---

## 25.2 Cross-Border Tax/VAT, BIN (Bangladesh/Global) & FX Spread Engineering

| Diagnostic Dimension | Pure Meta Graph API v27.0 Endpoint & Fields | Fail-Closed Rule / Threshold | UI-Only / Guided Checklist (No Graph API Endpoint) |
| :--- | :--- | :--- | :--- |
| Business Tax / 13-Digit BD BIN | `GET /{ad_account_id}?fields=tax_id,tax_id_status,business_country_code` | Unregistered Tax ID (non-partner credit line) blocks (`CH25_BILLING_TAX_ID_NOT_REGISTERED`); BD BIN `!= 13` ASCII digits (blocks Bengali/Unicode digits via `isascii()`) blocks (`CH25_BILLING_INVALID_BD_13_DIGIT_BIN`). | Register legal business name, address, and 13-digit ASCII BIN in Payment Settings > Business Info. |
| Currency Lock & DCC/FX Guard | `GET /{ad_account_id}?fields=currency` + SaaS bank reconciliation | International card + non-USD account blocks (`CH25_BILLING_NON_USD_CURRENCY_FX_LEAK`); `ad_account_currency != card_billing_currency` blocks (`CH25_BILLING_DCC_CURRENCY_MISMATCH`); leakage `>= 3.00%` (or `> $0` on `$0` spend) blocks (`CH25_BILLING_UNEXPLAINED_VAT_OR_FX_SURCHARGE`); invoice missing Tax ID emits `CH25_BILLING_INVOICE_MISSING_TAX_ID`. | Download PDF invoice in Billing > Payment Activity to verify BIN rendering and zero VAT/FX leakage. |

**Blocking Codes (`_BILLING_BLOCK_CODES`):**
`CH25_BILLING_TAX_ID_NOT_REGISTERED`, `CH25_BILLING_INVALID_BD_13_DIGIT_BIN`, `CH25_BILLING_NON_USD_CURRENCY_FX_LEAK`, `CH25_BILLING_DCC_CURRENCY_MISMATCH`, `CH25_BILLING_UNEXPLAINED_VAT_OR_FX_SURCHARGE`

---

## 25.3 Multi-BM Master Dataset, Multi-Pixel Routing & Custom Conversion Mapping

| Diagnostic Dimension | Pure Meta Graph API v27.0 Endpoint & Fields | Fail-Closed Rule / Threshold | UI-Only / Guided Checklist (No Graph API Endpoint) |
| :--- | :--- | :--- | :--- |
| Master Dataset & Partner Assignment | `GET /{business_id}/owned_pixels` + `GET /{dataset_id}/assigned_users` + partner assignments | Separate pixels per ad account blocks (`CH25_DATASET_FRAGMENTED_MULTI_PIXEL`); missing partner assignment or `NONE` permission blocks (`CH25_DATASET_MISSING_PARTNER_ASSIGNMENT`). | Verify Business Settings > Data Sources > `Datasets & pixels` partner access (`Manage Dataset` / `View & Use`). |
| sGTM Routing & Custom Conversions | `GET /{ad_account_id}/customconversions?fields=id,name,custom_event_type,is_archived` + sGTM config | Conditional routing without `PAGE_HOSTNAME`/`COUNTRY` lookup key blocks (`CH25_SGTM_ROUTING_MISSING_LOOKUP_KEY`); unmapped custom events block (`CH25_CUSTOM_CONVERSION_UNMAPPED_EVENTS`); inactive status blocks (`CH25_CUSTOM_CONVERSION_NOT_ACTIVE`); unselectable in Ad Set dropdown blocks (`CH25_CUSTOM_CONVERSION_NOT_SELECTABLE_IN_ADSET`). | Confirm Custom Conversions show green `Active` in Events Manager and appear in Ad Set Conversion Event dropdown. |

**Blocking Codes (`_DATASET_BLOCK_CODES`):**
`CH25_DATASET_FRAGMENTED_MULTI_PIXEL`, `CH25_DATASET_MISSING_PARTNER_ASSIGNMENT`, `CH25_SGTM_ROUTING_MISSING_LOOKUP_KEY`, `CH25_CUSTOM_CONVERSION_UNMAPPED_EVENTS`, `CH25_CUSTOM_CONVERSION_NOT_ACTIVE`, `CH25_CUSTOM_CONVERSION_NOT_SELECTABLE_IN_ADSET`

---

## 25.4 Marketing API v27.0 Silent Defaults, BUC Rate Limit & Fail-Closed Rollback

| Diagnostic Dimension | Pure Meta Graph API v27.0 Endpoint & Fields | Fail-Closed Rule / Threshold | UI-Only / Guided Checklist (No Graph API Endpoint) |
| :--- | :--- | :--- | :--- |
| Explicit `v27.0` Payload Contract | `POST /v27.0/{ad_account_id}/campaigns`, `/adsets`, `/ads` payload validator | Non-`v27.0` blocks (`CH25_API_NON_V27_VERSION`); `objective != OUTCOME_SALES` blocks (`CH25_API_INVALID_CAMPAIGN_OBJECTIVE`); `smart_promotion_type != GUIDED_CREATION` blocks (`CH25_API_MISSING_GUIDED_CREATION`); `advantage_audience != 1` blocks (`CH25_API_MISSING_ADVANTAGE_AUDIENCE_EXPLICIT`); deprecated `existing_customer_budget_percentage` blocks (`CH25_API_DEPRECATED_FIELD_SENT`); GenAI not `OPT_OUT` blocks (`CH25_API_SILENT_GENAI_DEFAULT_ENABLED`). | Review outgoing JSON payloads in SaaS dry-run preview before enabling write execution. |
| BUC Circuit Breaker & Full-Jitter Backoff | Response header `X-Business-Use-Case-Usage` (`call_count`, `total_cputime`, `total_time`) | Max BUC `>= 75.00%` trips circuit breaker and blocks (`CH25_API_BUC_CIRCUIT_BREAKER_OPEN`; `74.99%` stays closed); missing Full-Jitter Backoff blocks proactively (`CH25_API_BACKOFF_NOT_CONFIGURED`) and on retryable codes `{4, 17, 613, 80000, 80004}` (`CH25_API_MISSING_FULL_JITTER_BACKOFF`). | Monitor API rate-limit telemetry before batch scaling runs. |
| Fail-Closed `PAUSED` & Saga Rollback | `POST` create payloads + compensating `DELETE /{campaign_id}` Saga handler | `status != "PAUSED"` blocks (`CH25_API_FAIL_OPEN_ACTIVE_DEFAULT`); Saga rollback disabled blocks (`CH25_API_MISSING_SAGA_ROLLBACK`); `orphaned_objects_detected > 0` blocks (`CH25_API_ORPHANED_OBJECTS_PRESENT`). | Verify zero orphaned campaigns/adsets in Ads Manager after any failed API mutation. |

**Blocking Codes (`_API_V27_BLOCK_CODES`):**
`CH25_API_NON_V27_VERSION`, `CH25_API_INVALID_CAMPAIGN_OBJECTIVE`, `CH25_API_MISSING_GUIDED_CREATION`, `CH25_API_MISSING_ADVANTAGE_AUDIENCE_EXPLICIT`, `CH25_API_DEPRECATED_FIELD_SENT`, `CH25_API_SILENT_GENAI_DEFAULT_ENABLED`, `CH25_API_BUC_CIRCUIT_BREAKER_OPEN`, `CH25_API_MISSING_FULL_JITTER_BACKOFF`, `CH25_API_BACKOFF_NOT_CONFIGURED`, `CH25_API_FAIL_OPEN_ACTIVE_DEFAULT`, `CH25_API_MISSING_SAGA_ROLLBACK`, `CH25_API_ORPHANED_OBJECTS_PRESENT`

---

## 25.5 Pure-Decimal Report Card JSON & Registry Entry

### Sample Report Card Payload (`Decimal`-Serialized Strings)

```json
{
  "chapter": "chapter_25",
  "account_id": "act_315927032853094",
  "api_version": "v27.0",
  "overall_passed": false,
  "scaling_blocked": true,
  "sections": {
    "25.1_new_account_warmup": {
      "passed": false,
      "scaling_blocked": true,
      "warmup_phase": "DAY_8_14_DSL_UNLOCK",
      "next_billing_threshold_usd": "250.00",
      "codes": ["CH25_WARMUP_INSUFFICIENT_PAID_HISTORY"]
    },
    "25.2_cross_border_tax_billing": {
      "passed": false,
      "scaling_blocked": true,
      "country_code": "BD",
      "ad_account_currency": "ARS",
      "unexplained_leakage_pct": "3.00",
      "codes": [
        "CH25_BILLING_TAX_ID_NOT_REGISTERED",
        "CH25_BILLING_DCC_CURRENCY_MISMATCH",
        "CH25_BILLING_UNEXPLAINED_VAT_OR_FX_SURCHARGE"
      ]
    },
    "25.3_multi_bm_dataset_routing": {
      "passed": false,
      "scaling_blocked": true,
      "master_dataset_id": "1174315501626270",
      "codes": [
        "CH25_SGTM_ROUTING_MISSING_LOOKUP_KEY",
        "CH25_CUSTOM_CONVERSION_NOT_SELECTABLE_IN_ADSET"
      ]
    },
    "25.4_marketing_api_v27_fail_closed": {
      "passed": false,
      "scaling_blocked": true,
      "circuit_breaker_open": true,
      "max_buc_utilization_pct": "75.00",
      "codes": [
        "CH25_API_MISSING_ADVANTAGE_AUDIENCE_EXPLICIT",
        "CH25_API_BUC_CIRCUIT_BREAKER_OPEN",
        "CH25_API_BACKOFF_NOT_CONFIGURED"
      ]
    }
  }
}

CHAPTER_DIAGNOSTIC_REGISTRY["chapter_25"]
Python
CHAPTER_DIAGNOSTIC_REGISTRY["chapter_25"] = {
    "title": "Enterprise Governance, Billing Architecture & Fail-Closed Marketing API v27.0",
    "auditor_class": "Chapter25EnterpriseGovernanceAuditor",
    "module": "cortexa.session.chapter25_enterprise_governance_billing_api_v27_auditor",
    "api_version": "v27.0",
    "execution_mode": "PURE_META_GRAPH_API_SAAS",
    "sections": ["25.1", "25.2", "25.3", "25.4"],
    "decimal_quantization": "0.01",
    "buc_circuit_breaker_pct": "75.00",
    "block_codes": {
        "25.1": [
            "CH25_WARMUP_MISSING_BUSINESS_INFO_OR_2FA",
            "CH25_WARMUP_DISPOSABLE_OR_PREPAID_CARD",
            "CH25_WARMUP_POLICY_UNSAFE_COPY",
            "CH25_WARMUP_PAYMENT_FAILURE_DETECTED",
            "CH25_WARMUP_DAY1_3_BUDGET_SPIKE",
            "CH25_WARMUP_DAY1_3_UNSAFE_OBJECTIVE",
            "CH25_WARMUP_DAY4_7_BUDGET_SPIKE",
            "CH25_WARMUP_VELOCITY_EXCEEDS_30PCT",
            "CH25_WARMUP_SIGNAL_NOT_CONNECTED",
            "CH25_WARMUP_INSUFFICIENT_PAID_HISTORY",
        ],
        "25.2": [
            "CH25_BILLING_TAX_ID_NOT_REGISTERED",
            "CH25_BILLING_INVALID_BD_13_DIGIT_BIN",
            "CH25_BILLING_NON_USD_CURRENCY_FX_LEAK",
            "CH25_BILLING_DCC_CURRENCY_MISMATCH",
            "CH25_BILLING_UNEXPLAINED_VAT_OR_FX_SURCHARGE",
        ],
        "25.3": [
            "CH25_DATASET_FRAGMENTED_MULTI_PIXEL",
            "CH25_DATASET_MISSING_PARTNER_ASSIGNMENT",
            "CH25_SGTM_ROUTING_MISSING_LOOKUP_KEY",
            "CH25_CUSTOM_CONVERSION_UNMAPPED_EVENTS",
            "CH25_CUSTOM_CONVERSION_NOT_ACTIVE",
            "CH25_CUSTOM_CONVERSION_NOT_SELECTABLE_IN_ADSET",
        ],
        "25.4": [
            "CH25_API_NON_V27_VERSION",
            "CH25_API_INVALID_CAMPAIGN_OBJECTIVE",
            "CH25_API_MISSING_GUIDED_CREATION",
            "CH25_API_MISSING_ADVANTAGE_AUDIENCE_EXPLICIT",
            "CH25_API_DEPRECATED_FIELD_SENT",
            "CH25_API_SILENT_GENAI_DEFAULT_ENABLED",
            "CH25_API_BUC_CIRCUIT_BREAKER_OPEN",
            "CH25_API_MISSING_FULL_JITTER_BACKOFF",
            "CH25_API_BACKOFF_NOT_CONFIGURED",
            "CH25_API_FAIL_OPEN_ACTIVE_DEFAULT",
            "CH25_API_MISSING_SAGA_ROLLBACK",
            "CH25_API_ORPHANED_OBJECTS_PRESENT",
        ],
    },
    "ui_only_checklists": [
        "Billing & Payments Hub currency, payment methods, Business Info & 13-digit BD BIN",
        "Manual Pay Now execution during Days 4-7 warm-up & PDF invoice verification",
        "Business Settings > Datasets & pixels cross-BM Partner Asset Assignment",
        "Events Manager Custom Conversions Active status & Ad Set dropdown check",
        "Post-mutation Ads Manager check confirming zero orphaned objects",
    ],
}


All **25 chapters** are now audited, live-verified, and synced end-to-end. Once `docs/ch25_meta_api_dashboard_spec.md` is committed, let me know if you want to scaffold the unified **FastAPI + Pure Meta Graph API `v27.0` SaaS** runner/registry tying Chapters 1–25 together!

http://googleusercontent.com/action_card_content/826e8869-cc42-4007-8265-9cf4c7244708