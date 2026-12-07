# Chapter 16 Live Audit Report — Safari ITP, Bot Filtering, CRM Webhook, EMQ 9.0+ & 3-Tab Debug

**Ad Account / Dataset:** `act_315927032853094` / `1174315501626270`  
**Auditor:** `Chapter16ItpBotCrmEmqAuditor` ([chapter16_itp_bot_crm_emq_auditor.py](file:///e:/Automata/src/cortexa/session/chapter16_itp_bot_crm_emq_auditor.py))  
**Gemini Graded Score:** **49.0 / 50 (98%) — PASSED (5/5)**  
**Engine Upgrade:** `MetaAdsUiNavigator.inspect_events_manager_dataset()` upgraded (direct `eventsmanager.facebook.com`, multi-anchor hydration, `[role="main"]` scoping + read-only `pixel_settings.toggles` readback) + `tests/integration/test_meta_ads_ui_navigator.py` (`6 passed`)

---

## Verified Problem Results (Live UI + Pure `Decimal` Dual-Run)

| Problem | Section | Clean / Fixed Result | Broken / Trap Result | Score |
| :--- | :--- | :--- | :--- | :--- |
| **16.1** | Safari ITP & 180d Cookies | Live `Settings` (`Dataset 1174315501626270`, `7` Pixel toggles read); `15552000s` (180d), `HttpOnly`, `Secure`, `passed=True` | `34.00%` iOS Safari, `604800s`, `invalid..domain`, missing `fbc` (`7/7` blockers + `itp_high_risk`, `passed=False`) | **9.5 / 10** |
| **16.2** | 3-Layer Bot Filtering | Live `Diagnostics` + `Traffic permissions` (`Allow list` for `metaslab-dev-store.myshopify.com`); `passed=True` | `4.80x` `ViewContent` spike, `0` orders, `12.40%` bot share (`6/6` blockers + `pixel_poisoning_detected`, `passed=False`) | **10.0 / 10** |
| **16.3** | Offline CRM / COD Webhook | Live `Overview` confirmed zero CRM source linked; `system_generated`, `BDT`, `18.50h`, HTTP `200`, `passed=True` | `cod` `28.50%` return rate, premature web `Purchase`, `196h`, lowercase `bdt` (`7/7` blockers, `passed=False`) | **10.0 / 10** |
| **16.4** | EMQ 9.0+ Engineering | `purchase_emq=9.20`, all 6 coverages `>= 95.00%`, `passed=True`; `92.50%` boundary triggers `EMQ_MANDATORY_PARAM_BELOW_95` cleanly | `purchase_emq=6.40`, server IP leak, missing cookie persistence (`8/8` findings, `passed=False`) | **9.5 / 10** |
| **16.5** | Live 3-Tab Forensics | Cross-tab parity (`evt_mod_1001`, `4500.00`), clean credentials, `prod_test_event_code_present=False`, `passed=True`; unified `run_audit()` `0` fixes | `403`/`400`, ID/value mismatch, credential whitespace, `PROD_TEST_CODE_LEAK`, Cloudflare IP collapse (`10/10` blockers, `scaling_blocked=True`) | **10.0 / 10** |
