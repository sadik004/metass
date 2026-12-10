# Meta Hospital (`metas`)

![Meta Hospital Banner](assets/metas_banner.jpg)

> **25-Chapter Fail-Closed Meta Ads Engineering Engine · Official Graph API `v27.0` · Mode A Human-Behavior Chrome CDP Navigator**

`metas` is a production-grade Meta Ads diagnostic, auditing, and fail-closed treatment engine built with **pure `Decimal` arithmetic** (zero binary `float` drift), **Pydantic v2 immutable DTOs**, **5-Gate Fail-Closed Verification**, and **automated `arch_gate` enforcement**.

---

## Core Engineering Invariants

- **Pure Financial Precision:** All currency, ROAS, MER, POAS, CM2, and threshold math uses `Decimal` (`allow_inf_nan=False`) with explicit `ROUND_HALF_UP` / `ROUND_DOWN` boundary guards.
- **5-Gate Fail-Closed Safety:**
  - `TIER_1_REPAIR`: Emergency kill-switch pauses (`PAUSED`) permitted up to `BUC < 90%`.
  - `TIER_2_STAGED_PAUSED`: All new campaigns/ad sets/ads created strictly with `status="PAUSED"`, verified on read-back, with compensating **Saga `DELETE`/`ARCHIVED` rollback** on partial failures.
  - `TIER_3_LIVE_SCALE`: Strictly blocked if `CFS < 2.0`, `EMQ < 6.0`, `BUC >= 75%`, `test_event_code` is active in production, or any critical chapter blocker fires (`scaling_blocked=True`).
- **Dual-Mode Execution:**
  - **Mode A (Read-Only Chrome CDP):** [`MetaAdsUiNavigator`](src/cortexa/session/meta_ads_ui_navigator.py) with human-like Bezier cursor, SPA hydration anchor polling (`safe_body_text`), and zero-mutation safety.
  - **Mode B (Official Meta Graph API `v27.0` + CAPI):** System User token preflight, Full-Jitter Exponential Backoff (`{4, 17, 613, 80000, 80004}`), and SHA-256 PII normalization + 48h `event_id` deduplication.

---

## 25-Chapter Coverage (`src/cortexa/session/`)

| Chapters | Scope | Auditor Modules |
| --- | --- | --- |
| **Ch 1–5** | Signal & sGTM CAPI, Attribution & LDU, Auction & Learning Phase, Bid Strategy & Pacing, Account Consolidation (HHI & Advantage+ Sales) | `chapter1_signal_auditor.py` – `chapter5_consolidation_auditor.py` |
| **Ch 6–10** | Creative Fatigue & Stat-Sig, Budget Scaling & Marginal Saturation, Incrementality & MER/aMER, Morning Ops & 50-Pt Scorecard, Policy Firewall & 2h Recovery | `chapter6_creative_auditor.py` – `chapter10_security_recovery_auditor.py` |
| **Ch 11–15** | Mobile Checkout/UTM/LCP, Offer/Copy/CRO, Automation Velocity, Annual Growth Blueprint, sGTM DataLayer & Dedup | `chapter11_mobile_checkout_utm_speed_auditor.py` – `chapter15_sgtm_datalayer_dedup_auditor.py` |
| **Ch 16–20** | ITP/Bot/CRM EMQ, Multi-Business Models, Catalog/DPA & OOS Zombies, Unit Economics/COD/GeoLift, Creative Ops/Whitelisting/Brand Safety | `chapter16_itp_bot_crm_emq_auditor.py` – `chapter20_creative_ops_whitelisting_safety_auditor.py` |
| **Ch 21–25** | Governance/CFS/LDU/Special Ad/Billing, Peak Season & Multi-Market API, Modern Meta AI/Andromeda/Ad Library, Verticals (POS/CPAS/B2B/Retention/Robyn MMM), Enterprise Warm-Up/BIN/v27.0 Fail-Closed | `chapter21_governance_cfs_privacy_billing_auditor.py` – `chapter25_enterprise_governance_billing_api_v27_auditor.py` |

- **Live Audit Reports:** [`docs/ch9_live_audit_report.md`](docs/ch9_live_audit_report.md) – [`docs/ch25_live_audit_report.md`](docs/ch25_live_audit_report.md)
- **Track 2 Pure Meta Graph API `v27.0` SaaS Specs:** [`docs/ch2_meta_api_dashboard_spec.md`](docs/ch2_meta_api_dashboard_spec.md) – [`docs/ch25_meta_api_dashboard_spec.md`](docs/ch25_meta_api_dashboard_spec.md)

---

## Verification & Quickstart

```powershell
# 1. Configure environment (never commit .env)
Copy-Item .env.example .env

# 2. Run the full integration & arch_gate suite
$env:PYTHONPATH = "src"
py -m pytest tests/integration/ -q
```

Verified baseline: **`215 passed in 9.93s`** (zero `arch_gate` violations).
