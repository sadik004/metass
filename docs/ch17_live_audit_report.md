# Chapter 17 Live Chrome + Multi-Business Model Audit Report

- **Ad Account**: `act_315927032853094` (Currency: `ARS`, Business Portfolio: `1681207548938914`)
- **Dataset / Pixel ID**: `1174315501626270` (`MetasLabBM` / `MetasLabStore`)
- **Web Gemini Grade**: **50.0 / 50 (100%) — PASSED (5/5)**
- **Safety Posture**: Strictly read-only (`0` Publish clicks, `0` campaign/rule/source mutations; all modals cancelled cleanly)

---

## 1. Engine & Auditor Dual-Run Results (`Chapter17MultiBusinessModelAuditor`)

| Run / Probe | `overall_passed` | `scaling_blocked` | Findings Count | Key Verified Signals |
| --- | --- | --- | --- | --- |
| **Broken Baseline** (`run_audit`) | `False` | `True` | `34` | All 10 `LEAD_*` (17.1) + 6 `CRM_CAPI_*` (17.2) + 7 `CTWA_*` (17.3) + 6 `APP_*` (17.4a) + 5 `SAAS_*` (17.4b) |
| **Website Premature OTP Probe** | `False` | `True` (in unified) | `1` | `LEAD_PREMATURE_PIXEL_BEFORE_OTP` |
| **CRM Missing Lead ID Probe** | `False` | `True` (in unified) | `1` | `CRM_CAPI_LEAD_ID_MISSING` |
| **CRM Blank Lead ID Fail-Closed Probe** | `False` | `True` (in unified) | `1` | `CRM_CAPI_LEAD_ID_FORMAT_INVALID` |
| **CTWA MBS Order Value Probe** | `False` | `True` (in unified) | `1` | `CTWA_MBS_ORDER_VALUE_MISSING` |
| **Empty Telemetry Probe** | `True` | `False` | `0` | `warnings`: `"No Chapter 17 Multi-Business Model telemetry provided; audit skipped."` |
| **Fixed State** (`run_audit`) | `True` | `False` | `0` | Pure `Decimal` pass (`website_lead_form`, `1234567890123456`, `system_generated`, `95.50%` match, `business_messaging` `BDT 2450.00`, `appsflyer` + SKAN 4.0 + AEM, Stripe `200 OK` + `8.50%` trial-to-paid), `warnings=[]` |

---

## 2. Live Chrome CDP UI Verification (`http://127.0.0.1:9224`)

1. **`MetaAdsUiNavigator.open_create_campaign_modal()`**:
   - Skips disabled toolbar button `save_view_button` (`aria-disabled="true"`), clicks enabled `+ Create` in Campaigns toolbar.
   - Confirmed `Leads` (`Instant forms` / `Conversions` / `Messenger` / `WhatsApp`) & `App promotion` objectives visible (`missing_objectives: []`), then cancelled cleanly (`cancelled_cleanly: true`).
2. **`MetaAdsUiNavigator.verify_customize_columns()`**:
   - Verified `Messaging`, `Leads`, `Cost per lead` in live Customize Columns dialog.
   - Accurately rejected `"Messaging purchases"` (`missing_metrics: ["Messaging purchases"]`) instead of false-matching Meta's `"No metrics found for \"Messaging purchases\""` banner, then cancelled cleanly (`cancelled_cleanly: true`).
3. **`MetaAdsUiNavigator.inspect_events_manager_dataset()` + Connect Data Modal**:
   - Dataset `1174315501626270` Overview: `Found 1 data source(s)` (Web Pixel + CAPI), `0` CRM or Mobile App sources connected, `No connected catalogs`, `Allow list` for `metaslab-dev-store.myshopify.com`, `7` Pixel toggles read back.
   - Opened left-nav `Connect data` -> verified all 5 multi-business source channels `["Web", "App", "Offline", "CRM", "Messaging"]`, closed cleanly with `Escape`.

---

## 3. Code Upgrades Landed & Verified

1. **`src/cortexa/session/meta_ads_ui_navigator.py`**:
   - Hardened `verify_customize_columns()` with Playwright actionability click + search-input polling and strict rejection of `"No metrics found for ..."` false positives.
   - Added `open_create_campaign_modal()` filtering out `aria-disabled="true"` / `:save_view_button` and closing cleanly via `Cancel` + `wait_for(state="hidden")`.
2. **`src/cortexa/session/chapter17_multi_business_model_auditor.py`**:
   - Hardened `audit_crm_capi()` so empty/whitespace `sample_lead_id` fails closed with `CRM_CAPI_LEAD_ID_FORMAT_INVALID` whenever `lead_id_saved_in_crm=True`.
3. **Tests**: `pytest tests/integration/test_chapter17_multi_business_model_auditor.py tests/integration/test_meta_ads_ui_navigator.py -v` -> **16 passed**.
