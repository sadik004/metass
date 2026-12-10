# Chapter 24 — Track 2 Standalone Meta API v27.0 Diagnostic Dashboard Spec
**Scope:** Specialized Business Verticals & Enterprise Scaling Playbook (`24.0–24.7`)  
**Architecture:** 100% Pure FastAPI + Official Meta Graph API `v27.0` + Button-Driven SaaS UI (Zero MCP, Zero Browser Automation)  
**Verified Baseline:** `Chapter24SpecializedVerticalsAuditor` (`src/cortexa/session/chapter24_specialized_verticals_enterprise_scaling_auditor.py`, commit `ae5bb42`, `50.0 / 50`, `9/9` pytest in `0.57s`, zero `arch_gate` violations, `_q2_floor()` `ROUND_DOWN` display parity)  
**Reference Docs:** [Meta Marketing API v27.0 Reference](https://developers.facebook.com/docs/marketing-api/reference/v27.0/)

---

## 24.0 Architecture & Verified Live Baseline (`act_315927032853094`)

- **Execution Model:** Pure Python 3.12 + Pydantic v2 (`ConfigDict(extra="ignore", frozen=True)`) + pure `Decimal` math (`allow_inf_nan=False`, zero `float`). All mutation buttons default to `PAUSED` / dry-run preview with explicit human confirmation.
- **API vs. UI Split:** Every telemetry point exposed by Meta Graph API `v27.0` is fetched automatically via System User token (`ads_read`, `ads_management`, `business_management`, `catalog_management`). Non-API surfaces are rendered as **UI-Only / Guided Checklist (No Graph API Endpoint)** cards with deep links.
- **Live Read-Only Verification Baseline (`act_315927032853094` / BM `1681207548938914`, 0 Publish clicks):**
  - Events Manager Dataset `1174315501626270`: `MetasLabStore ID 989569610511859` (`1` data source, `MetasLabBM`), `Diagnostics`, and `Test events` verified.
  - Commerce Manager: `Noob Be Like Pro ID: 1444349352681582` Commerce Account & `Catalogs` surface verified (`has_catalog_ui=True`).
  - Audiences (`act_315927032853094`): `Create audience`, `Audiences / Type / Estimated audience size / Match score / Status` verified (`has_create_audience=True`).
  - Campaign Edit Drawer: `Special Ad Categories` (`employment, housing, social issues, elections or politics`) verified with clean drawer close.

---

## 24.1 Local Brick-and-Mortar & Offline POS CAPI

| Diagnostic Dimension | Pure Meta Graph API v27.0 Endpoint & Fields | Fail-Closed Rule / Threshold | UI-Only / Guided Checklist (No Graph API Endpoint) |
| :--- | :--- | :--- | :--- |
| Offline POS CAPI Payload Hygiene | `POST /{dataset_id}/events` + `GET /{dataset_id}?fields=name,last_fired_time` | Unhashed PII blocks (`CH24_LOCAL_POS_UNHASHED_PII`); `action_source != "physical_store"` blocks (`CH24_LOCAL_POS_INVALID_ACTION_SOURCE`); missing Invoice `event_id` blocks (`CH24_LOCAL_POS_MISSING_EVENT_ID`). | Confirm POS billing software enforces customer phone (`+country code`) and email (`CH24_LOCAL_POS_MISSING_PHONE_FIELD`). |
| Upload SLA & Offline Match Rate | SaaS POS webhook lag monitor + Events Manager Dataset EMQ/match telemetry | Upload delay `> 48h` blocks (`CH24_LOCAL_POS_UPLOAD_DELAY_EXCEEDS_48H`; `48h` inclusive passes); match rate `< 70.00%` blocks (`CH24_LOCAL_POS_MATCH_RATE_BELOW_70`) using `_q2_floor()` `ROUND_DOWN` (`69.995% -> "69.99%"`). | Audit Events Manager `Diagnostics` and `Test events` for `physical_store` payload acceptance. |
| Store Locations & Dynamic Extensions | `GET /{page_id}/locations` + `GET /{ad_id}?fields=creative` | Disconnected Store Locations or disabled Dynamic Location Extensions emit `CH24_LOCAL_POS_STORE_LOCATIONS_NOT_CONNECTED`; unverified pin emits `CH24_LOCAL_POS_LOCATION_PIN_UNVERIFIED`. | Verify branch map pin and distance rendering in Ad Preview. |

**Blocking Codes (`_LOCAL_POS_BLOCK_CODES`):**
`CH24_LOCAL_POS_UNHASHED_PII`, `CH24_LOCAL_POS_INVALID_ACTION_SOURCE`, `CH24_LOCAL_POS_MISSING_EVENT_ID`, `CH24_LOCAL_POS_UPLOAD_DELAY_EXCEEDS_48H`, `CH24_LOCAL_POS_MATCH_RATE_BELOW_70`

---

## 24.2 Collaborative Ads (CPAS) — Marketplace & Retail Partner Catalogs

| Diagnostic Dimension | Pure Meta Graph API v27.0 Endpoint & Fields | Fail-Closed Rule / Threshold | UI-Only / Guided Checklist (No Graph API Endpoint) |
| :--- | :--- | :--- | :--- |
| CPAS Objective & Shared Catalog | `GET /{campaign_id}?fields=objective,promoted_object` + `GET /{business_id}/owned_product_catalogs` | When `sells_on_third_party_marketplace=True`: `objective != SALES` or catalog disabled blocks (`CH24_CPAS_TRAFFIC_OBJECTIVE_BLIND`); unaccepted/unassigned shared catalog blocks (`CH24_CPAS_SHARED_CATALOG_NOT_ACCEPTED`). | Confirm Shared Catalog Segment acceptance in Business Settings > Data Sources > Catalogs. |
| In-Stock SKUs, Callout & Partner ROAS | `GET /{catalog_id}/products?fields=availability,inventory` + `GET /{ad_account_id}/insights?fields=actions,purchase_roas` | `in_stock_sku_count <= 0` blocks (`CH24_CPAS_ZERO_IN_STOCK_SKUS`); missing partner Purchase ROAS blocks (`CH24_CPAS_PURCHASE_ROAS_NOT_RECORDED`); missing marketplace callout emits `CH24_CPAS_MISSING_MARKETPLACE_CALLOUT`. | Coordinate with marketplace account manager when in-stock SKUs drop to `0`. |

**Blocking Codes (`_CPAS_BLOCK_CODES`):**
`CH24_CPAS_TRAFFIC_OBJECTIVE_BLIND`, `CH24_CPAS_SHARED_CATALOG_NOT_ACCEPTED`, `CH24_CPAS_ZERO_IN_STOCK_SKUS`, `CH24_CPAS_PURCHASE_ROAS_NOT_RECORDED`

---

## 24.3 Non-Retail Specialized Catalog Schemas (Travel, Automotive, Real Estate)

| Diagnostic Dimension | Pure Meta Graph API v27.0 Endpoint & Fields | Fail-Closed Rule / Threshold | UI-Only / Guided Checklist (No Graph API Endpoint) |
| :--- | :--- | :--- | :--- |
| Native Vertical Schema & Required Columns | `GET /{catalog_id}?fields=vertical,product_count` + SaaS feed validator | Generic schema blocks (`CH24_VERTICAL_CATALOG_GENERIC_PRODUCT_SCHEMA`); missing required vertical columns (Travel 8 cols, Auto 10 cols, Real Estate 10 cols) blocks (`CH24_VERTICAL_CATALOG_MISSING_REQUIRED_COLUMNS`). | Inspect Commerce Manager > `Catalogs` vertical type and feed schedule. |
| Pixel `content_type`, Travel Dates & Housing | `GET /{dataset_id}/stats` + `GET /{campaign_id}?fields=special_ad_categories` | `content_type` mismatch (`hotel` / `vehicle` / `home_listing`) blocks (`CH24_VERTICAL_CATALOG_PIXEL_CONTENT_TYPE_MISMATCH`); Travel missing `checkin_date`/`checkout_date` blocks (`CH24_VERTICAL_TRAVEL_MISSING_CHECKIN_CHECKOUT_DATES`); Real Estate `!= HOUSING` blocks (`CH24_VERTICAL_REAL_ESTATE_MISSING_HOUSING_CATEGORY`). | Confirm `Special Ad Categories: Housing` in Campaign Edit drawer for Real Estate. |
| Commerce Manager Diagnostics | `GET /{catalog_id}/diagnostics` | Any red feed error (`> 0`) blocks (`CH24_VERTICAL_CATALOG_DIAGNOSTICS_ERRORS`). | Resolve red Required Field errors in Commerce Manager > `Diagnostics`. |

**Blocking Codes (`_VERTICAL_CATALOG_BLOCK_CODES`):**
`CH24_VERTICAL_CATALOG_GENERIC_PRODUCT_SCHEMA`, `CH24_VERTICAL_CATALOG_MISSING_REQUIRED_COLUMNS`, `CH24_VERTICAL_CATALOG_PIXEL_CONTENT_TYPE_MISMATCH`, `CH24_VERTICAL_TRAVEL_MISSING_CHECKIN_CHECKOUT_DATES`, `CH24_VERTICAL_REAL_ESTATE_MISSING_HOUSING_CATEGORY`, `CH24_VERTICAL_CATALOG_DIAGNOSTICS_ERRORS`

---

## 24.4 B2B Account-Based Marketing (ABM) & LinkedIn-to-Meta Bridging

| Diagnostic Dimension | Pure Meta Graph API v27.0 Endpoint & Fields | Fail-Closed Rule / Threshold | UI-Only / Guided Checklist (No Graph API Endpoint) |
| :--- | :--- | :--- | :--- |
| High-ACV (`>= $3,000`) ABM Gate | `GET /{adset_id}?fields=targeting` + SaaS CRM ACV config | When `ACV >= $3,000.00` (`$2,999.99` skips): broad targeting without ABM/bridge blocks (`CH24_B2B_ABM_BROAD_NO_FILTERING`). | Review `Audiences` > Custom audiences (`Customer list` / `Website`) for active ABM seeds. |
| Enrichment Match Rate & UTM Bridge | `GET /{custom_audience_id}?fields=approximate_count_lower_bound,operation_status` + SaaS enrichment telemetry | Unenriched or `seed_match_rate_pct < 65.00%` blocks (`CH24_B2B_ABM_CORPORATE_EMAIL_ONLY_LOW_MATCH`) using `_q2_floor()` `ROUND_DOWN` (`64.995% -> "64.99%"`); missing LinkedIn/Search UTM bridge blocks (`CH24_B2B_ABM_MISSING_UTM_BRIDGE_AUDIENCE`). | Verify Audiences `Match score` and Website Custom Audience URL rules (`utm_source=linkedin`). |
| Executive Hook & B2B Offer | `GET /{ad_id}?fields=creative{object_story_spec}` + SaaS creative audit | Callout `> 2.00s` or offer not in `{ROI_CALCULATOR, CASE_STUDY, EXECUTIVE_DEMO}` emits `CH24_B2B_ABM_MISSING_EXECUTIVE_HOOK_2S`. | QA first 2 seconds of video creative for explicit decision-maker callout. |

**Blocking Codes (`_B2B_ABM_BLOCK_CODES`):**
`CH24_B2B_ABM_BROAD_NO_FILTERING`, `CH24_B2B_ABM_CORPORATE_EMAIL_ONLY_LOW_MATCH`, `CH24_B2B_ABM_MISSING_UTM_BRIDGE_AUDIENCE`

---

## 24.5 Paid Retention & Churn-Prevention Ads

| Diagnostic Dimension | Pure Meta Graph API v27.0 Endpoint & Fields | Fail-Closed Rule / Threshold | UI-Only / Guided Checklist (No Graph API Endpoint) |
| :--- | :--- | :--- | :--- |
| Exclusion Window Sandwiching | `GET /{adset_id}?fields=targeting{custom_audiences,excluded_custom_audiences}` | Invalid bounds or `cohort1_include_days > cohort2_exclude_days` blocks (`CH24_RETENTION_COHORT_OVERLAP_EXCLUSION_MISSING`); touching boundaries (`14–45d` and `45–150d`) pass. | Verify non-overlapping custom audience windows in Ad Set targeting. |
| Cohort 1 Onboarding & 7-Day Frequency Cap | `GET /{ad_account_id}/insights?date_preset=last_7d&fields=frequency` + `GET /{adset_id}?fields=frequency_control_specs` | Hard sales pitch in Cohort 1 (`Day 14–45`) blocks (`CH24_RETENTION_COHORT1_HARD_SALES_PITCH`); 7d frequency `<= 0` or `> 3.00` blocks (`CH24_RETENTION_FREQUENCY_CAP_EXCEEDED`). | Replace Cohort 1 sales creatives with product tutorials or customer success stories. |
| Retention Budget Share Band | `GET /{ad_account_id}/insights?level=campaign&fields=spend` | Share outside `5.00%–8.00%` emits `CH24_RETENTION_BUDGET_SHARE_OUT_OF_BAND`. | Rebalance retention vs. prospecting budgets monthly. |

**Blocking Codes (`_RETENTION_BLOCK_CODES`):**
`CH24_RETENTION_COHORT_OVERLAP_EXCLUSION_MISSING`, `CH24_RETENTION_COHORT1_HARD_SALES_PITCH`, `CH24_RETENTION_FREQUENCY_CAP_EXCEEDED`

---

## 24.6 Causal Measurement — Meta Robyn MMM & Data Clean Rooms

| Diagnostic Dimension | Pure Meta Graph API v27.0 Endpoint & Fields | Fail-Closed Rule / Threshold | UI-Only / Guided Checklist (No Graph API Endpoint) |
| :--- | :--- | :--- | :--- |
| Meta Robyn MMM Dataset & Calibration | `GET /{ad_account_id}/insights?time_increment=7&fields=spend,impressions` + SaaS Robyn pipeline | `< 104` weekly rows blocks (`CH24_MMM_INSUFFICIENT_HISTORICAL_WEEKS`); missing any of 7 required columns blocks (`CH24_MMM_MISSING_REQUIRED_COLUMNS`); `NRMSE >= 0.10` blocks (`CH24_MMM_ROBYN_NRMSE_HIGH`); `DECOMP.RSSD >= 0.10` blocks (`CH24_MMM_ROBYN_DECOMP_RSSD_HIGH`); missing 30d MER cross-validation emits `CH24_MMM_BUDGET_ALLOCATOR_NOT_CROSS_VALIDATED`. | Cross-validate Robyn Budget Allocator output against next 30-day actual MER. |
| Data Clean Room & Raw PII Gate | SaaS privacy governance config + Meta Advanced Analytics enrollment status | Direct raw PII sharing blocks (`CH24_CLEAN_ROOM_RAW_PII_EXPOSED`); privacy-regulated enterprise without Clean Room enrollment blocks independently (`CH24_CLEAN_ROOM_NOT_ENROLLED`, never masked by `elif`). | Confirm Meta Advanced Analytics (Data Clean Room) legal/security onboarding for regulated enterprises. |

**Blocking Codes (`_MMM_CLEAN_ROOM_BLOCK_CODES`):**
`CH24_MMM_INSUFFICIENT_HISTORICAL_WEEKS`, `CH24_MMM_MISSING_REQUIRED_COLUMNS`, `CH24_MMM_ROBYN_NRMSE_HIGH`, `CH24_MMM_ROBYN_DECOMP_RSSD_HIGH`, `CH24_CLEAN_ROOM_RAW_PII_EXPOSED`, `CH24_CLEAN_ROOM_NOT_ENROLLED`

---

## 24.7 Pure-Decimal Report Card JSON & Registry Entry

### Sample Report Card Payload (`Decimal`-Serialized Strings)

```json
{
  "chapter": "chapter_24",
  "account_id": "act_315927032853094",
  "api_version": "v27.0",
  "overall_passed": false,
  "scaling_blocked": true,
  "sections": {
    "24.1_local_pos_capi": {
      "passed": false,
      "scaling_blocked": true,
      "match_rate_pct": "69.99",
      "codes": ["CH24_LOCAL_POS_MATCH_RATE_BELOW_70"]
    },
    "24.2_collaborative_ads_cpas": {
      "passed": false,
      "scaling_blocked": true,
      "in_stock_sku_count": 0,
      "codes": [
        "CH24_CPAS_ZERO_IN_STOCK_SKUS",
        "CH24_CPAS_PURCHASE_ROAS_NOT_RECORDED"
      ]
    },
    "24.3_specialized_catalog": {
      "passed": false,
      "scaling_blocked": true,
      "vertical_type": "REAL_ESTATE",
      "codes": ["CH24_VERTICAL_CATALOG_DIAGNOSTICS_ERRORS"]
    },
    "24.4_b2b_abm_bridging": {
      "passed": false,
      "scaling_blocked": true,
      "annual_contract_value_usd": "3000.00",
      "seed_match_rate_pct": "64.99",
      "codes": ["CH24_B2B_ABM_CORPORATE_EMAIL_ONLY_LOW_MATCH"]
    },
    "24.5_paid_retention_funnel": {
      "passed": false,
      "scaling_blocked": true,
      "frequency_cap_7d": "5.50",
      "codes": [
        "CH24_RETENTION_COHORT1_HARD_SALES_PITCH",
        "CH24_RETENTION_FREQUENCY_CAP_EXCEEDED"
      ]
    },
    "24.6_mmm_clean_room": {
      "passed": false,
      "scaling_blocked": true,
      "historical_weeks": 52,
      "robyn_nrmse": "0.1000",
      "codes": [
        "CH24_MMM_INSUFFICIENT_HISTORICAL_WEEKS",
        "CH24_MMM_ROBYN_NRMSE_HIGH",
        "CH24_CLEAN_ROOM_RAW_PII_EXPOSED",
        "CH24_CLEAN_ROOM_NOT_ENROLLED"
      ]
    }
  }
}

CHAPTER_DIAGNOSTIC_REGISTRY["chapter_24"]
Python
CHAPTER_DIAGNOSTIC_REGISTRY["chapter_24"] = {
    "title": "Specialized Business Verticals & Enterprise Scaling Playbook",
    "auditor_class": "Chapter24SpecializedVerticalsAuditor",
    "module": "cortexa.session.chapter24_specialized_verticals_enterprise_scaling_auditor",
    "api_version": "v27.0",
    "execution_mode": "PURE_META_GRAPH_API_SAAS",
    "sections": ["24.1", "24.2", "24.3", "24.4", "24.5", "24.6"],
    "decimal_quantization": "0.01",
    "match_rate_floor_rounding": "ROUND_DOWN",
    "block_codes": {
        "24.1": [
            "CH24_LOCAL_POS_UNHASHED_PII",
            "CH24_LOCAL_POS_INVALID_ACTION_SOURCE",
            "CH24_LOCAL_POS_MISSING_EVENT_ID",
            "CH24_LOCAL_POS_UPLOAD_DELAY_EXCEEDS_48H",
            "CH24_LOCAL_POS_MATCH_RATE_BELOW_70",
        ],
        "24.2": [
            "CH24_CPAS_TRAFFIC_OBJECTIVE_BLIND",
            "CH24_CPAS_SHARED_CATALOG_NOT_ACCEPTED",
            "CH24_CPAS_ZERO_IN_STOCK_SKUS",
            "CH24_CPAS_PURCHASE_ROAS_NOT_RECORDED",
        ],
        "24.3": [
            "CH24_VERTICAL_CATALOG_GENERIC_PRODUCT_SCHEMA",
            "CH24_VERTICAL_CATALOG_MISSING_REQUIRED_COLUMNS",
            "CH24_VERTICAL_CATALOG_PIXEL_CONTENT_TYPE_MISMATCH",
            "CH24_VERTICAL_TRAVEL_MISSING_CHECKIN_CHECKOUT_DATES",
            "CH24_VERTICAL_REAL_ESTATE_MISSING_HOUSING_CATEGORY",
            "CH24_VERTICAL_CATALOG_DIAGNOSTICS_ERRORS",
        ],
        "24.4": [
            "CH24_B2B_ABM_BROAD_NO_FILTERING",
            "CH24_B2B_ABM_CORPORATE_EMAIL_ONLY_LOW_MATCH",
            "CH24_B2B_ABM_MISSING_UTM_BRIDGE_AUDIENCE",
        ],
        "24.5": [
            "CH24_RETENTION_COHORT_OVERLAP_EXCLUSION_MISSING",
            "CH24_RETENTION_COHORT1_HARD_SALES_PITCH",
            "CH24_RETENTION_FREQUENCY_CAP_EXCEEDED",
        ],
        "24.6": [
            "CH24_MMM_INSUFFICIENT_HISTORICAL_WEEKS",
            "CH24_MMM_MISSING_REQUIRED_COLUMNS",
            "CH24_MMM_ROBYN_NRMSE_HIGH",
            "CH24_MMM_ROBYN_DECOMP_RSSD_HIGH",
            "CH24_CLEAN_ROOM_RAW_PII_EXPOSED",
            "CH24_CLEAN_ROOM_NOT_ENROLLED",
        ],
    },
    "ui_only_checklists": [
        "Events Manager Diagnostics & Test events for physical_store CAPI",
        "Commerce Manager Catalogs vertical schema & red Diagnostics verification",
        "Audiences Custom Audience Match score & UTM bridge URL rules",
        "Campaign Edit drawer Special Ad Categories: Housing compliance",
        "Meta Advanced Analytics (Data Clean Room) legal/security enrollment",
    ],
}


Commit `docs/ch24_meta_api_dashboard_spec.md`, and whenever you're ready, we'll finish strong with **Chapter 25**.

http://googleusercontent.com/action_card_content/99307dfd-0f54-42f9-8415-1cb06864735f