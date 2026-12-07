# Chapter 19 Live Chrome + Unit Economics, COD Defense & Incrementality Report

- **Ad Account**: `act_315927032853094`
- **Web Gemini Grade**: **50.0 / 50 (100%) — PASSED (5/5)**
- **Safety Posture**: Strictly read-only (`0` Publish clicks, `0` campaign/experiment mutations)

---

## 1. Engine & Auditor Dual-Run Results (`Chapter19UnitEconomicsCodIncrementalityAuditor`)

| Run / Probe | `overall_passed` | `scaling_blocked` | Findings Count | Key Verified Signals |
| --- | --- | --- | --- | --- |
| **Broken Baseline** (`run_audit`) | `False` | `True` | `29` | 19.1 `cm3=-180.00`, `poas=0.77`, `be_roas=3.17`; 19.2 `2.00:1`, `120d`, `7.50%` ret; 19.3 `26%` RTO, `74%` delivery, thank-you Purchase; 19.4 `0.40` multiplier; 19.5 `1.48x` over-attr, `115%` shares |
| **19.1 Edge Probes** | `False` | `True` | `2` / `1` | `CH19_NET_AOV_NON_POSITIVE` + `CH19_NEGATIVE_OR_ZERO_CM2`; `CH19_TARGET_CM3_EXCEEDS_CM2` |
| **19.2 Retention Band Probe (`18.00%`)** | `False` | `False` | `1` | `CH19_RETENTION_REVENUE_BELOW_TARGET` (10%–24.99% band) |
| **19.3 Prepaid Bypass (`cod_share=0.00%`)** | `True` | `False` | `0` | `two_stage_capi_compliant=True`, `fraud_gate_compliant=True` |
| **19.4 Edge Probes** | `False` | `True`/`False` | `1` each | `experiment_method="none"` @ `$22k` -> `CH19_INCREMENTALITY_TEST_MISSING`; `5%` RCT & `0%` Geo-Holdout -> `CH19_HOLDOUT_PCT_INVALID` |
| **19.5 Shares Under-Sum (`50.00%`)** | `False` | `False` | `1` | `CH19_HDYHAU_SHARES_SUM_INVALID` (`< 95.00%` or `> 105.00%`) |
| **Empty Telemetry Probe** | `True` | `False` | `0` | `warnings`: `"No Chapter 19 Unit Economics, COD & Incrementality telemetry provided; audit skipped."` |
| **Fixed State** (`run_audit`) | `True` | `False` | `0` | Pure `Decimal` pass (`cm3=450.00`, `4.00:1`, `30d`, `90.50%` delivery, `0.75` multiplier, `1.06x` MER/aMER), `warnings=[]` |

---

## 2. Live Chrome CDP UI Verification (`http://127.0.0.1:9224`)

1. **Experiments / Conversion Lift Check (`act_315927032853094`)**: Navigating to `/adsmanager/experiments?act=315927032853094` redirected to Campaigns (`A/B test` button & `Ads Reporting` visible -> `experiments_present=True`, `ads_reporting_present=True`, `conversion_lift_hint=False`), confirming Conversion Lift hub is inactive on low-spend lab account.
2. **Customize Columns (`verify_customize_columns`)**: Verified `Purchase ROAS`, `Purchases`, `Cost per purchase`, `Amount spent` (`missing_metrics: []`, `cancelled_cleanly: true`).

---

## 3. Code Upgrades Landed & Verified

- **`src/cortexa/session/chapter19_unit_economics_cod_incrementality_auditor.py`**:
  1. Block `geo_holdout` with `holdout_pct <= Decimal("0")` (`CH19_HOLDOUT_PCT_INVALID` + `statistically_powered=False`).
  2. Enforce symmetric `95.00%–105.00%` bounds on `channel_shares_pct` (`CH19_HDYHAU_SHARES_SUM_INVALID` for `< 95.00%` as well as `> 105.00%`).
- **Tests**: `pytest tests/integration/test_chapter19_unit_economics_cod_incrementality_auditor.py -v` -> verified passing after final edit.
