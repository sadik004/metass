# Chapter 14 Meta API & Dashboard Specification — Annual Growth Blueprint

**Module:** `cortexa.session.chapter14_annual_growth_blueprint_auditor.Chapter14AnnualGrowthBlueprintAuditor`  
**Precision:** Pure `Decimal` (`ROUND_HALF_UP`, `allow_inf_nan=False`), zero binary `float`.

## 1. Audited Telemetry Contracts
- **14.1 `SeasonalBlueprintInput` -> `SeasonalBlueprintReport`**: 4-week T-4 to Sale Week readiness (`EMQ >= 8.0`, `dedup >= 95.0%`, `CFS >= 3.0`, billing/ASL ready, `<= 30%` priming step, pre-approved `PAUSED` ads, no abrupt post-sale shutdown).
- **14.2 `DiagnosticTreeInput` -> `DiagnosticTreeReport`**: Top-down 5-Tier Root-Cause Tree (`TIER_1_TRACKING_DATA` -> `TIER_2_AUCTION_CPM` -> `TIER_3_CREATIVE_ATTENTION` -> `TIER_4_POST_CLICK_WEBSITE` -> `TIER_5_OFFER_TRUST_CHECKOUT`).
- **14.3 `ClientScalingInput` -> `ClientScalingReport`**: Model A/B pricing (`>= $1,500` retainer, `8%–12%` spend share), `7–14d` expectation setting, zero magical ROAS guarantees, BM/Pixel/Domain ownership + `ad_account_inside_client_bm` (`CLIENT_PERSONAL_AD_ACCOUNT_OUTSIDE_BM` blocks scaling), and Monday Loom/bullet reporting.
- **14.4 `ArchitectMindsetInput` -> `ArchitectMindsetReport`**: Emotionless data decisions, sandbox validation, P&L/inventory/cashflow tracking, radical simplicity, and Change Log enforcement (`discipline_score_pct`).
- **14.5 `ThirtyDayActionPlanInput` -> `ThirtyDayActionPlanReport`**: 12 milestones across 4 weekly phases (`WEEK_1_DAYS_1_7` .. `WEEK_4_DAYS_22_30`) and unified `run_audit()` `scaling_blocked` propagation.
