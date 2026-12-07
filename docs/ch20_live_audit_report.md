# Chapter 20 Live Chrome + Creative Ops, Whitelisting & Brand Safety Report

- **Ad Account**: `act_315927032853094`
- **Web Gemini Grade**: **50.0 / 50 (100%) — PASSED (5/5)**
- **Safety Posture**: Strictly read-only (`0` Publish clicks, `0` campaign/moderation/blocklist mutations)

---

## 1. Engine & Auditor Dual-Run Results (`Chapter20CreativeOpsWhitelistingSafetyAuditor`)

| Run / Probe | `overall_passed` | `scaling_blocked` | Findings Count | Key Verified Signals |
| --- | --- | --- | --- | --- |
| **Broken Baseline** (`run_audit`) | `False` | `True` | `29` | 20.1–20.2 `2x1x1`, `22.50%` hook, `none`, `12.00%` CPA lift; 20.3 Post ID missing + Flexible conflict; 20.4 `"price"`/`"দাম"` overblock + missing Bangla/EN keywords; 20.5 `18%` one-time cap, `68%` NTB, `45d` stale; 20.6 `expanded`, `$0.03` CPC `91%` bounce bot bleed |
| **Partnership Disabled Probe** | `False` | `False` | `1` | `CH20_PARTNERSHIP_ADS_DISABLED`, quantized `0.00%` lift |
| **Repeatable Cap Probes (`6%` / `25%`)** | `False` | `False`/`True` | `1` each | `CH20_ASC_EXISTING_CAP_BELOW_10PCT_REPEATABLE` (`6.00%`), `CH20_ASC_EXISTING_CAP_TOO_HIGH_REPEATABLE` (`25.00%`) |
| **Flexible / Multi-Placement Conflict** | `False` | `True` | `1` | `CH20_POST_ID_FLEXIBLE_OR_MULTIPLACEMENT_CONFLICT` blocks scaling |
| **Empty Telemetry Probe** | `True` | `False` | `0` | `warnings`: `"No Chapter 20 Creative Ops, Whitelisting, Exclusion Hygiene & Brand Safety telemetry provided; audit skipped."` |
| **Fixed State** (`run_audit`) | `True` | `False` | `0` | `3x2x2=12`, `30.00%` CPA lift, `1285` preserved engagement, `23` NFC keywords + `hide`, `5.00%` cap & `88.00%` NTB, `moderate` + `150` blocklist |

---

## 2. Live Chrome CDP UI Verification (`http://127.0.0.1:9224`)

1. **Customize Columns (`verify_customize_columns`)**: Verified `Video plays`, `ThruPlays`, `3-second video plays`, `Post engagements` (`missing_metrics: []`, `cancelled_cleanly: true`).
2. **Advertising Settings (`/adsmanager/manage/advertising_settings?act=315927032853094`)**: Extracted real left-nav `href`, verified `Audience controls` / `Audience segments` live on page (`audience_segments_visible=True`), while `Inventory filter` & Publisher Blocklist live under separate `All tools -> Brand Safety and Suitability` (`/brand_safety_and_suitability`) route.

---

## 3. Code Upgrade Landed & Verified

- **`src/cortexa/session/chapter20_creative_ops_whitelisting_safety_auditor.py`**: Added `CH20_POST_ID_FLEXIBLE_OR_MULTIPLACEMENT_CONFLICT` to `_POST_ID_BLOCK_CODES` so Flexible Ad / multi-placement conflicts block scaling cleanly (`scaling_blocked=True`).
- **Tests**: `pytest tests/integration/test_chapter20_creative_ops_whitelisting_safety_auditor.py -v` -> **8 passed**.
