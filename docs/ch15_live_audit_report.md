# Chapter 15 Live Audit Report — sGTM Infrastructure, DataLayer Schema & 100% Deduplication

**Ad Account / Dataset:** `act_315927032853094` / `1174315501626270`  
**Auditor:** `Chapter15SgtmDatalayerDedupAuditor` ([chapter15_sgtm_datalayer_dedup_auditor.py](file:///e:/Automata/src/cortexa/session/chapter15_sgtm_datalayer_dedup_auditor.py))  
**Gemini Graded Score:** **49.5 / 50 (99%) — PASSED (5/5)**  
**Engine Upgrades:** `MetaAdsUiNavigator.inspect_events_manager_dataset()` verified in live Chrome CDP + `MetaCapiGateway` production `test_event_code` hard-block + `tests/integration/test_meta_ads_ui_navigator.py` (`5 passed`)

---

## Verified Problem Results (Live UI + Pure `Decimal` Dual-Run)

| Problem | Section | Clean / Fixed Result | Broken / Trap Result | Score |
| :--- | :--- | :--- | :--- | :--- |
| **15.1** | sGTM Infra & CNAME | Live `Traffic permissions`: `Allow list` active (`metaslab-dev-store.myshopify.com`); `metrics.deshitech.com`, `passed=True` | `gtm-track.stape.io`, Cloudflare proxy ON, SSL invalid, `502`, missing PowerUps, region mismatch (`6/6` findings, `passed=False`) | **10 / 10** |
| **15.2** | DataLayer Schema | Live `Overview` (`1174315501626270`, `Conversions API • Meta Pixel`, `No connected catalogs`); `Purchase`, `BDT`, `catalog_match_ok=True`, `passed=True` | `purchase`, missing reset, `-50.00`, `taka`, `SKU_BAD`, `undefined` PII (`7/7` findings, `passed=False`) | **10 / 10** |
| **15.3** | PII & SHA-256 Hashing | Live `Diagnostics`: `No errors at this time`; `emq_score=8.8`, `double_hashing_detected=False`, `passed=True` | Double-hashing, unhashed CAPI, `+880-01711-000111 -> 8801711000111`, `Bangladesh -> bd`, `emq=5.4` (`9/9` findings, `passed=False`) | **10 / 10** |
| **15.4** | 100% Deduplication | `dedup_key_pair_matched=True`, `pascal_case_valid=True`, `realized_dedup_rate_pct=98.00%`, `passed=True` | `purchase` vs `Purchase`, mismatched IDs, `0.00%` dedup (`4/4` findings, `passed=False`) | **9.5 / 10** |
| **15.5** | sGTM Preview & `run_audit()` | Live `Test events` verified; `production_ready=True`, unified `run_audit()` `0` fixes, `scaling_blocked=False` | `OAuthException #100`, `PROD_TEST_EVENT_CODE_LEAK`, unpublished containers; unified `run_audit()` `32` fixes, `scaling_blocked=True` | **10 / 10** |
