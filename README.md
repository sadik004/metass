<div align="center">

![METASS Banner](assets/metass_banner.svg)

# METASS

**25-Chapter Fail-Closed Meta Ads Engineering & Diagnostic Engine**

[![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Meta Graph API](https://img.shields.io/badge/Meta%20Graph%20API-v27.0-0668E1?style=for-the-badge&logo=meta&logoColor=white)](https://developers.facebook.com/docs/marketing-api/reference/v27.0/)
[![Pydantic v2](https://img.shields.io/badge/Pydantic-v2%20Frozen%20DTOs-E92063?style=for-the-badge&logo=pydantic&logoColor=white)](https://docs.pydantic.dev/)
[![Tests](https://img.shields.io/badge/Integration%20Tests-215%20Passed-10B981?style=for-the-badge&logo=pytest&logoColor=white)](#verification--quickstart)
[![License: MIT](https://img.shields.io/badge/License-MIT-F59E0B?style=for-the-badge)](LICENSE)

*Pure `Decimal` financial math · 5-Gate Fail-Closed Verification · BUC Rate-Limit Circuit Breaker · Saga Rollback · Mode A Chrome CDP Navigator*

</div>

---

## Why METASS?

Scaling Meta Ads in production fails silently when teams rely on floating-point ROAS estimates, misconfigured CAPI deduplication, fragmented learning-limited ad sets, or unguarded API mutations. **METASS** enforces strict, mathematically deterministic, fail-closed engineering across **all 25 operational chapters** of modern Meta Ads systems:

- **Zero Binary Float Drift:** Every currency, ROAS, MER, POAS, CM2, and threshold calculation uses pure `Decimal` (`allow_inf_nan=False`) with explicit `ROUND_HALF_UP` / `ROUND_DOWN` (`_q2_floor`) boundary protection.
- **5-Gate Fail-Closed Safety:** Blocks live scaling (`scaling_blocked=True`) whenever `CFS < 2.0`, `EMQ < 6.0`, `BUC >= 75%`, `test_event_code` leaks into production, or any chapter-critical governance/billing/privacy violation fires.
- **PAUSED-by-Default & Saga Rollback:** Every campaign, ad set, and ad creation defaults strictly to `status="PAUSED"`, verifies read-back state, and executes compensating `DELETE`/`ARCHIVED` rollback on partial failure—leaving zero orphaned objects.
- **Zero Silent Failures (`arch_gate`):** Automated AST verification prohibits silent `except Exception: pass` blocks, unvalidated dicts, and float drift across `src/cortexa/`.

---

## Architecture Overview

```mermaid
flowchart LR
    A["Telemetry Inputs<br/>(Graph API v27.0 / CAPI / Mode A CDP)"] --> B["25 Chapter Auditors<br/>(Pure Decimal + Frozen Pydantic v2)"]
    B --> C{"5-Gate Fail-Closed<br/>Integrity Verifier"}
    C -- "Violation / BUC >= 75%" --> D["FAIL-CLOSED ABORT<br/>(scaling_blocked=True + Fix Plan)"]
    C -- "Emergency Bleed<br/>(BUC < 90%)" --> E["TIER 1 REPAIR<br/>(Pause OOS / Fatigued Ads)"]
    C -- "All Gates Passed<br/>+ HITL Approval" --> F["TIER 2 STAGED PAUSED<br/>(Create PAUSED + Saga Rollback)"]
```

### Dual-Mode Execution

| Mode | Engine Component | Primary Use Case |
| --- | --- | --- |
| **Mode B (Primary)** | Official Meta Marketing API `v27.0` + CAPI (`meta_capi.py`, `meta_hospital_engine.py`) | Automated diagnostics, SHA-256 PII CAPI dispatch, Full-Jitter Exponential Backoff (`{4, 17, 613, 80000, 80004}`), `PAUSED` mutations + Saga rollback |
| **Mode A (Read-Only UI)** | [`MetaAdsUiNavigator`](src/cortexa/session/meta_ads_ui_navigator.py) | Non-API surfaces (Account Quality / CFS, Billing Hub restrictions, Special Ad Categories, Business Support Home, Ad Library X-Ray) with SPA anchor polling (`safe_body_text`) |

---

## Complete 25-Chapter Matrix

| Chapters | Domain & Coverage | Auditor Modules (`src/cortexa/session/`) |
| :---: | --- | --- |
| **1 – 5** | Signal & sGTM CAPI, Attribution & LDU, Auction & Learning Phase, Bid Strategy & Pacing, Account Consolidation (HHI & Advantage+ Sales) | `chapter1_signal_auditor.py` – `chapter5_consolidation_auditor.py` |
| **6 – 10** | Creative Fatigue & Stat-Sig Z-Test, Budget Scaling & Marginal Saturation, Incrementality & MER/aMER, Morning Ops & 50-Pt Scorecard, Policy Firewall & 2h Recovery | `chapter6_creative_auditor.py` – `chapter10_security_recovery_auditor.py` |
| **11 – 15** | Mobile Checkout/UTM/LCP, Offer/Copy/CRO, Automation Velocity, Annual Growth Blueprint, sGTM DataLayer & Dedup | `chapter11_mobile_checkout_utm_speed_auditor.py` – `chapter15_sgtm_datalayer_dedup_auditor.py` |
| **16 – 20** | ITP/Bot/CRM EMQ, Multi-Business Models, Catalog/DPA & OOS Zombies, Unit Economics/COD/GeoLift, Creative Ops/Whitelisting/Brand Safety | `chapter16_itp_bot_crm_emq_auditor.py` – `chapter20_creative_ops_whitelisting_safety_auditor.py` |
| **21 – 25** | Governance/CFS/LDU/Special Ad/Billing, Peak Season & Multi-Market API, Modern Meta AI/Andromeda/Ad Library, Verticals (POS/CPAS/B2B/Retention/Robyn MMM), Enterprise Warm-Up/BIN/v27.0 Fail-Closed | `chapter21_governance_cfs_privacy_billing_auditor.py` – `chapter25_enterprise_governance_billing_api_v27_auditor.py` |

- **Live Audit Reports:** [`docs/ch9_live_audit_report.md`](docs/ch9_live_audit_report.md) – [`docs/ch25_live_audit_report.md`](docs/ch25_live_audit_report.md)
- **Standalone Track 2 Meta API `v27.0` SaaS Specs:** [`docs/ch2_meta_api_dashboard_spec.md`](docs/ch2_meta_api_dashboard_spec.md) – [`docs/ch25_meta_api_dashboard_spec.md`](docs/ch25_meta_api_dashboard_spec.md)

---

## Verification & Quickstart

```bash
# 1. Clone the repository
git clone https://github.com/sadik004/metass.git
cd metass

# 2. Configure environment variables (never commit .env)
cp .env.example .env

# 3. Run the full integration & arch_gate test suite
PYTHONPATH=src pytest tests/integration/ -q
```

**Windows PowerShell:**
```powershell
Copy-Item .env.example .env
$env:PYTHONPATH = "src"
py -m pytest tests/integration/ -q
```

> **Verified Baseline:** `215 passed in 9.93s` · Zero `arch_gate` violations.

---

## License

Released under the [MIT License](LICENSE) for open-source and commercial use.
