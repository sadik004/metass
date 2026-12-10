# Chapter 21 Live Chrome + Governance, CFS, Privacy/LDU & Billing Report

- **Ad Account**: `act_315927032853094`
- **Web Gemini Grade**: **50.0 / 50 (100%) — PASSED (5/5)**
- **Safety Posture**: Strictly read-only (`0` Publish clicks, `0` campaign/billing/privacy mutations)

---

## 1. Engine & Auditor Dual-Run Results (`Chapter21GovernanceCfsPrivacyBillingAuditor`)

| Run / Probe | `overall_passed` | `scaling_blocked` | Key Verified Signals |
| --- | --- | --- | --- |
| **21.1 Probe A (Delivery Penalty)** | `False` | `True` | `CH21_CFS_DELIVERY_PENALTY`, `CH21_CFS_CPM_INFLATION_CONFIRMED` (`2.40x`), `CH21_CFS_RECOVERY_PROTOCOL_INCOMPLETE`, `CH21_CFS_AUDIT_STALE` |
| **21.1 Probe B (`2.995` Rounding)** | `False` | `False` | `_q2_floor()` (`ROUND_DOWN`) -> `2.99` (`WARNING_ZONE`), `CH21_CFS_WARNING_ZONE` |
| **21.1 Probe B (`2.75 + 2.40x CPM`)** | `False` | `True` | `CH21_CFS_WARNING_ZONE`, `CH21_CFS_CPM_INFLATION_CONFIRMED` blocks scaling |
| **21.2 Probe A (EU Leak + Global LDU)** | `False` | `True` | `CH21_GDPR_CONSENT_SIGNALS_NOT_ENFORCED`, `CH21_GDPR_CONSENT_LEAK_ON_DENIED`, `CH21_CCPA_REGION_PRIVACY_DISABLED`, `CH21_LDU_OVER_APPLIED_NON_REGULATED` |
| **21.2 Probe B (`AUTO_GEO_0_0`)** | `False` | `True` | `CH21_CCPA_REGION_PRIVACY_DISABLED` blocks scaling |
| **21.3 Probe A (Full Violation)** | `False` | `True` | All 8 Special Ad Category, demographic, radius, lookalike, pro-technique & CPQL findings |
| **21.3 Probe B (`None` Radius + Wrong Cat)** | `False` | `True` | `CH21_SPECIAL_AD_CATEGORY_MISSING` (`HOUSING` vs `CREDIT`) + `CH21_SPECIAL_AD_RADIUS_MISSING` |
| **21.4 Probe A (Live Lab Mirror)** | `False` | `True` | All 9 BM ownership, unverified business info, 0 payment methods, bank pre-approval, `ARS`/`BDT` & timezone mismatch findings |
| **21.4 Probe B (Unverified BM / Bank)** | `False` | `True` | `CH21_BUSINESS_INFO_UNVERIFIED`, `CH21_BANK_FACEBK_PREAPPROVAL_MISSING` block scaling |
| **Empty Telemetry Probe** | `True` | `False` | `warnings`: `"Chapter 21 Governance, CFS, Privacy/LDU & Billing audit skipped: no telemetry sections provided."` |
| **Fixed State** (`run_audit`) | `True` | `False` | `0` findings, `0` warnings |

---

## 2. Live Chrome CDP UI Verification (`http://127.0.0.1:9224`)

1. **21.1 Business Support Home**: `https://business.facebook.com/business-support-home/?asset_id=315927032853094` -> `Recent account issues (Nov 11, 2026 - Dec 10, 2026)`, `No support cases`.
2. **21.2 Events Manager Dataset (`1174315501626270`)**: Verified `Overview`, `Diagnostics`, `Test events`, `Settings` toggles, and `Traffic permissions` allow-list (`metaslab-dev-store.myshopify.com and subdomains Added to allow list on Dec 3, 2026`).
3. **21.3 Special Ad Categories**: Opened Campaign Edit drawer on `act_315927032853094`, scrolled to `Special Ad Categories` (`Declare category if applicable`), and closed cleanly (`drawer_closed=True`, `publish_draft_modal_dismissed=True`).
4. **21.4 Billing & Payments**: `https://business.facebook.com/latest/billing_hub/payment_settings/?payment_account_id=315927032853094&asset_id=315927032853094` -> `Daily spending limit (set by Meta): $ 300.00`, `0` payment methods, `Business name: -`, `Address: Bangladesh`, `Currency: Argentine Peso ARS`, `Tax ID: -`, and Visa outside-Argentina restriction notice.

---

## 3. Code Upgrades Landed & Verified

- **`src/cortexa/session/chapter21_governance_cfs_privacy_billing_auditor.py`**:
  - Added `_q2_floor()` (`ROUND_DOWN`) for CFS score boundary classification (`2.995 -> 2.99 WARNING_ZONE`).
  - Added `CH21_CFS_CPM_INFLATION_CONFIRMED`, `CH21_CCPA_REGION_PRIVACY_DISABLED`, `CH21_SPECIAL_AD_RADIUS_MISSING`, `CH21_BUSINESS_INFO_UNVERIFIED`, and `CH21_BANK_FACEBK_PREAPPROVAL_MISSING` to their respective `*_BLOCK_CODES` sets.
  - Enforced `CH21_SPECIAL_AD_RADIUS_MISSING` when `category_required=True` and both `targeting_radius_miles` and `targeting_radius_km` are `None`.
- **Tests**: `py -m pytest tests/integration/test_chapter21_governance_cfs_privacy_billing_auditor.py -v` -> **6 passed in 1.02s**.
