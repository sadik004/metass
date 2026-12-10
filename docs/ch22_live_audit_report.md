# Chapter 22 Live Chrome + Peak Season, Multi-Market, Marketing API & Crisis Report

- **Ad Account**: `act_315927032853094`
- **Web Gemini Grade**: **50.0 / 50 (100%) — PASSED (5/5)**
- **Safety Posture**: Strictly read-only (`0` Publish clicks, `0` campaign/rules/pixel mutations)

---

## 1. Engine & Auditor Dual-Run Results (`Chapter22PeakSeasonMultimarketApiAuditor`)

| Run / Probe | `overall_passed` | `scaling_blocked` | Key Verified Signals |
| --- | --- | --- | --- |
| **22.1 Probe A (Boundary & T-14d)** | `False` | `False` | `CH22_PEAK_T14_RAMP_OUT_OF_BAND` (`19.99%`), inclusive `20.00%` spike / `15.00%` cap / `6h` pacing preserved |
| **22.1 Probe B (50% Over-Relaxed Cap)** | `False` | `True` | `CH22_PEAK_BID_CAP_OVER_RELAXED` blocks scaling |
| **22.2 Probe A (Unmapped `JP, BR` Mix)** | `False` | `True` | `CH22_MULTIMARKET_UNKNOWN_TIER_MIX_RISK` blocks scaling |
| **22.2 Probe B (Missing Lang & VAT)** | `False` | `True` | `CH22_MULTIMARKET_DYNAMIC_LANGUAGE_DISABLED`, `CH22_MULTIMARKET_LOCALIZED_CURRENCY_VAT_MISSING` |
| **22.3 Probe A (Video Funnel >100%)** | `False` | `False` | `CH22_API_VIDEO_METRIC_ANOMALY`, `hook_rate_pct="100.00"`, `hold_rate_pct="100.00"` clamped |
| **22.3 Probe B ($25k/mo No Workflows)** | `False` | `True` | `CH22_API_INVENTORY_AUTOPAUSE_MISSING`, `CH22_API_LIVE_MER_ALERT_MISSING`, `CH22_API_HOOK_HOLD_REPORT_MISSING`, `CH22_API_POLL_INTERVAL_TOO_SLOW` |
| **22.4 Probe A (55% Connect Rate)** | `False` | `True` | `triage_complete=False`, `CH22_CRISIS_CONNECT_RATE_LOW` blocks scaling |
| **22.4 Probe B (`CPM_3X_SPIKE`)** | `False` | `True` | `CH22_CRISIS_TOXIC_COMMENTS_UNHIDDEN`, `CH22_CRISIS_OVERLAPPING_ADSETS_ACTIVE` |
| **22.4 Probe B (`DOMAIN_OR_PIXEL_FLAG`)** | `False` | `True` | `CH22_CRISIS_SENSITIVE_URL_PARAMS_PRESENT`, `CH22_CRISIS_RECOVERY_LAUNCH_INCOMPLETE` |
| **Empty Telemetry Probe** | `True` | `False` | `warnings`: `"Chapter 22 Peak Season, Multi-Market, Marketing API & Crisis audit skipped: no telemetry sections provided."` |
| **Fixed State** (`run_audit`) | `True` | `False` | `0` findings, `0` warnings |

---

## 2. Live Chrome CDP UI Verification (`http://127.0.0.1:9224`)

1. **22.1–22.2 Campaign/Ad Set/Ad Edit Drawer**: Opened (`hydrated_card_text="Campaign name"`), inspected Ad `Languages` ("Add your own translations or automatically translate your ad to reach people in more languages."), closed cleanly (`drawer_closed=True`, `publish_draft_modal_dismissed=True`).
2. **22.3 Automated Rules (`All tools -> Automated rules`)**: Verified `Automated rules` table, `Manage auto-apply`, and `Create rule` (`0` rules baseline).
3. **22.4 Customize Columns**: Verified `Landing page views`, `Outbound clicks`, `CPM`, `Amount spent` (`missing_metrics=[]`, `cancelled_cleanly=True`).
4. **22.4 Events Manager (`1174315501626270`) + Business Support Home**: Verified `has_capi_pixel=True`, `Diagnostics`, `Traffic permissions` allow-list (`metaslab-dev-store.myshopify.com`), and `No account or asset issues` / `no_support_cases=True`.

---

## 3. Code Upgrades Landed & Verified

- **`src/cortexa/session/chapter22_peak_season_multimarket_api_auditor.py`**:
  - Added `CH22_PEAK_BID_CAP_OVER_RELAXED`, `CH22_MULTIMARKET_UNKNOWN_TIER_MIX_RISK`, `CH22_MULTIMARKET_DYNAMIC_LANGUAGE_DISABLED`, `CH22_MULTIMARKET_LOCALIZED_CURRENCY_VAT_MISSING`, `CH22_API_INVENTORY_AUTOPAUSE_MISSING`, `CH22_API_POLL_INTERVAL_TOO_SLOW`, and 5 crisis triage codes to their respective `*_BLOCK_CODES` sets.
  - Added `UNKNOWN_TIER` multi-country mix guard in `audit_multi_market()`, clamped `hook_rate_pct` / `hold_rate_pct` to `_q2(Decimal("100"))` in `audit_marketing_api_automation()`, and set `triage_complete=False` on `CH22_CRISIS_CONNECT_RATE_LOW`.
- **Tests**: `py -m pytest tests/integration/test_chapter22_peak_season_multimarket_api_auditor.py -v` -> **7 passed**.
