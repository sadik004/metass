# Chapter 25 Live Chrome + Enterprise Governance, Billing & API v27.0 Report

- **Ad Account**: `act_315927032853094` (BM `1681207548938914`)
- **Web Gemini Grade**: **50.0 / 50 (100%) — PASSED (Clean Sweep — All 25 Chapters Complete)**
- **Safety Posture**: Strictly read-only (`0` Publish clicks, `0` campaign/billing/dataset mutations)

---

## 1. Engine & Auditor Dual-Run Results (`Chapter25EnterpriseGovernanceAuditor`)

| Run / Probe | `overall_passed` | `scaling_blocked` | Key Verified Signals |
| --- | --- | --- | --- |
| **25.1 Probe A (Day 3/7/14 Boundaries)** | `True` | `False` | `DAY_1_3_TRUST_FOUNDATION` (`$15`), `DAY_4_7_SIGNAL_AND_LOW_SALES` (`$30`), `DAY_8_14_DSL_UNLOCK` (`+30%`, `4` paid) |
| **25.1 Probe B (Day 5 No Signal / Day 14 `2` Paid)** | `False` | `True` | `CH25_WARMUP_SIGNAL_NOT_CONNECTED`, `CH25_WARMUP_INSUFFICIENT_PAID_HISTORY` block scaling |
| **25.2 Probe A (Unicode BIN + `2.99%` vs `3.00%`)** | `False` / `True` / `False` | `True` / `False` / `True` | `০১২৩৪৫৬৭৮৯০১২` blocks (`CH25_BILLING_INVALID_BD_13_DIGIT_BIN`); `2.99%` passes; `3.00%` blocks (`CH25_BILLING_UNEXPLAINED_VAT_OR_FX_SURCHARGE`) |
| **25.2 Probe B (DCC `ARS` vs `USD`)** | `False` | `True` | `CH25_BILLING_DCC_CURRENCY_MISMATCH` blocks scaling |
| **25.3 Probe A (`sgtm_lookup_table_key="NONE"`)** | `False` | `True` | `CH25_SGTM_ROUTING_MISSING_LOOKUP_KEY` blocks scaling |
| **25.3 Probe B (`adset_dropdown_selectable=False`)** | `False` | `True` | `CH25_CUSTOM_CONVERSION_NOT_SELECTABLE_IN_ADSET` blocks scaling |
| **25.4 Probe A (`74.99%` + `flag=0` vs `75.00%`)** | `False` | `True` | `74.99%`: `cb=False`, blocks `CH25_API_MISSING_ADVANTAGE_AUDIENCE_EXPLICIT`; `75.00%`: `cb=True`, `CH25_API_BUC_CIRCUIT_BREAKER_OPEN` |
| **25.4 Probe B (`full_jitter_backoff_enabled=False`)** | `False` | `True` | `CH25_API_BACKOFF_NOT_CONFIGURED` blocks scaling |
| **Empty Telemetry Probe** | `True` | `False` | `warnings`: `"Chapter 25 audit invoked with no enterprise governance, billing, or API v27.0 telemetry sections populated."` |

---

## 2. Live Chrome CDP UI Verification (`http://127.0.0.1:9224`, Visible Foreground + Read-Only)

1. **25.1–25.2 Billing & Payments Hub (`act_315927032853094`)**: `currency="Argentine Peso ARS"`, `daily_spending_limit="$ 300.00"`, `payment_methods_count=0`, `business_name="-"`, `address="Bangladesh"`, `tax_id="-"`, `restriction_notice="Your payment methods may be restricted"`.
2. **25.3 Events Manager -> Custom Conversions**: `https://eventsmanager.facebook.com/events_manager2/custom_conversions?act=315927032853094` -> `"Get started with custom conversions / Create custom conversion"` (`0` baseline).
3. **25.3 Business Settings (`BM 1681207548938914`, `Noob Be Like Pro`)**: Verified `Users (People / Partners / System users)`, `Data Sources (Catalogs / Datasets & pixels / Offline event sets / Custom conversions)`, and `Integrations (Connected apps / Ads MCP server)` read-only.

---

## 3. Code Upgrades Landed & Verified

- **`src/cortexa/session/chapter25_enterprise_governance_billing_api_v27_auditor.py`**:
  - Promoted `CH25_WARMUP_SIGNAL_NOT_CONNECTED`, `CH25_WARMUP_INSUFFICIENT_PAID_HISTORY`, `CH25_BILLING_DCC_CURRENCY_MISMATCH`, `CH25_SGTM_ROUTING_MISSING_LOOKUP_KEY`, `CH25_CUSTOM_CONVERSION_NOT_SELECTABLE_IN_ADSET`, `CH25_API_MISSING_ADVANTAGE_AUDIENCE_EXPLICIT`, and `CH25_API_BACKOFF_NOT_CONFIGURED` into their respective `*_BLOCK_CODES` sets.
- **Tests**: `py -m pytest tests/integration/test_chapter25_enterprise_governance_billing_api_v27_auditor.py -v` -> **7 passed in 0.97s**.
