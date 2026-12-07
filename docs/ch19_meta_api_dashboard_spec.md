# Chapter 19 Track 2 SaaS / Meta Graph API v27.0 Dashboard Spec

**Diagnostic Key**: `CHAPTER_DIAGNOSTIC_REGISTRY["chapter_19"]` -> `Chapter19UnitEconomicsCodIncrementalityAuditor`

---

## 1. Automated Meta Graph API v27.0 + Store/Courier Connectors (Pure API SaaS Layer)

| Check | Source / Endpoint | Verification | Auditor Mapping |
| --- | --- | --- | --- |
| **19.1 Insights + sGTM Profit** | `GET /{act_id}/insights` + Shopify/COGS Ledger | `spend, purchase_roas, action_values`, Net AOV / CM1 / CM2 / CM3 / POAS | `ContributionMarginInput` |
| **19.2 LTV:CAC & Cohorts** | Storefront Cohort Ledger | `ltv / ncac >= 3.00`, Day-0 CM3 `>= 15%`, Payback `<= 90d`, Returning Rev `>= 25%` | `LtvCacPaybackInput` |
| **19.3 Two-Stage COD CAPI** | `POST /{dataset_id}/events` + Courier Webhook | Thank-You `OrderSubmitted`; server CAPI `Purchase` ONLY on confirmed webhook (`<= 60s`) with `_fbp`/`_fbc` | `CodFraudDefenseInput` |
| **19.4 Geo-Holdout Targeting** | `GET /{act_id}/adsets` (`targeting.excluded_geo_locations`) | Verify holdout geo exclusions & `holdout_pct > 0` (`>= 10%` RCT) | `IncrementalityLiftInput` |
| **19.5 Triangulation** | `GET /{act_id}/insights` + Google Ads + HDYHAU Survey | Compare claimed orders vs backend (`<= 1.15x`), MER/aMER, HDYHAU `95%–105%` | `CrossChannelAttributionInput` |

---

## 2. UI / Operational Guided Slots (Zero MCP Required at SaaS Runtime)

1. **19.1 Monthly Reconciliation**: Reconcile CM2/CM3 against actual bank payouts & courier settlements.
2. **19.2 Retention Automation**: Verify 3 flows active (Post-Purchase Day 1–3, Cross-Sell Day 14–21, Replenishment Day 25–45).
3. **19.3 COD Fraud Gate**: Verify 4-digit OTP, duplicate IP/phone block, and Courier score `< 50%` Advance-Payment enforcement.
4. **19.4–19.5 Experiments & Survey**: Check `Ads Manager -> Experiments / A/B test` eligibility (`>= $15,000/mo`) and randomized Thank-You HDYHAU survey.
