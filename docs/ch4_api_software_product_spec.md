# Chapter 4 Product Spec: Meta Graph API v27.0 -> Bidding, Value Rules & Pacing SaaS/MCP Engine

**Source Verification**: 100% verified against live Meta Ads Manager UI (`act_315927032853094`, human red-cursor inspection, zero Graph API calls) + pure-`Decimal` unit/integration suite (`chapter4_bidding_pacing_auditor.py`, `199 passed`).

---

## 1. Core SaaS / MCP Modules Covered
- **Engine**: `chapter4_bidding_pacing_auditor.py` (`Chapter4BiddingPacingAuditor`, repo `src/cortexa/session/chapter4_bidding_pacing_auditor.py`)
- **Router**: `MetaHospitalMcpRouter.diagnose_chapter4_bidding_pacing()`
- **Math Contract**: Strict `Decimal` (`ROUND_HALF_UP`, zero binary `float`, finite bounds validated via Pydantic v2).

---

## 2. Five Verified Diagnostics & Guardrails (4.1 – 4.5)

### 2.1 Highest Volume (`LOWEST_COST_WITHOUT_CAP`) & CPA Runaway Guard
- **Graph API Mapping**: `bid_strategy = "LOWEST_COST_WITHOUT_CAP"`, `daily_budget / 100`, `insights.spend`, `insights.actions`.
- **Engine Logic (`6bd28e8` Patch)**:
  - Computes `budget_utilization_pct` and `recommended_starting_cost_goal = min(recent_avg_cpa * 1.15, break_even_cpa)` (never recommends a money-losing goal above break-even).
  - Emits `HIGHEST_VOLUME_CPA_RUNAWAY` (`critical` if overrun `>= 25.00%`, else `high`) whenever `recent_avg_cpa > break_even_cpa`.

### 2.2 Cost Per Result Goal (`COST_CAP`) Starvation & Cooldown Guard
- **Findings**:
  - `GOAL_BIDDING_INSUFFICIENT_VOLUME` (`high`): `conversions_7d < 50`
  - `COST_GOAL_BELOW_MARKET_UNDERSPEND` (`high`): `cost_goal < 0.85 * recent_avg_cpa` AND `utilization < 70%`
  - `COST_GOAL_ABOVE_BREAK_EVEN_CPA` (`high`): `cost_goal > break_even_cpa`
  - `PREMATURE_BID_GOAL_EVALUATION` (`medium`): `days_since_last_bid_edit < 7`
  - `MISSING_COST_PER_RESULT_TARGET` (`critical`)

### 2.3 Bid Cap (`LOWEST_COST_WITH_BID_CAP`) Auction Ceiling Guard
- **Live UI Copy**: `"Bid cap — Set the highest you want to bid in any auction."`
- **Findings**:
  - `BID_CAP_CHOKING_DELIVERY` (`critical`): `is_bid_limited_flag == True` OR `utilization < 70%`
  - `MISSING_BID_CAP_AMOUNT` (`critical`): `cost_goal_or_bid_cap is None`

### 2.4 Minimum ROAS (`ROAS_GOAL`) & Value Rules Guardrails
- **Live Business Gate Discovered**: New Meta Business Portfolios keep `ROAS goal` and `Maximize value of conversions` locked until **Business Verification** OR several weeks of clean policy history.
- **ROAS Findings**: `ROAS_GOAL_BELOW_BREAK_EVEN` (`high`), `ROAS_GOAL_UNREALISTIC_UNDERSPEND` (`high` when `roas_goal > 1.25 * recent_avg_roas` and `< 70%` spend), `MISSING_ROAS_GOAL_FLOOR` (`critical`), plus permanent strategy lock-in warning.
- **Value Rules (`audit_value_rules`)**: Enforces `>= 50` weekly purchases (`VALUE_RULES_INSUFFICIENT_PURCHASE_VOLUME`) and checks compounded positive multipliers (`base_cpa * (1 + adj_pct/100) <= break_even_cpa`, flagging `VALUE_RULE_STACKED_CPA_BREACH` `critical`).

### 2.5 Pacing Control, Midnight Burn, Budget Scheduling & Silent ASL Pause
- **Probabilistic Flex**: `175.00%` daily flex (`210.00%` when `adset_budget_sharing_enabled=True`) bounded by `7x` Sunday–Saturday weekly cap.
- **Graph API v27.0 & MCP Contracts**:
  - `GET /v27.0/{ad_set_id}?fields=bid_strategy,daily_budget,bid_amount,roas_average_floor` (`daily_budget` & `bid_amount` in minor currency units `/ 100`; `roas_average_floor` in basis/minor units).
  - `GET /v27.0/{campaign_id}?fields=bid_adjustments,value_rules` for Value Rules telemetry.
  - `GET /v27.0/{ad_account_id}/insights?breakdowns=hourly_stats_aggregated_by_advertiser_time_zone` for `00:00–04:00` midnight burn detection.
  - `GET /v27.0/{ad_account_id}?fields=spend_cap,amount_spent` for Account Spending Limit (ASL) ratio.
  - **UI-Only / Playwright-Observed Boundary**: Business Verification & account-tenure lock popovers (`ROAS goal` / `Maximize value of conversions` greyed-out eligibility) are NOT exposed reliably in Graph read schemas and MUST be verified via Playwright UI hover/snapshot.
  - **Phase 2 HITL Mutation Safety**: All live bid/budget write operations are **PAUSED-by-default**, require explicit human approval, enforce a **7-day cooldown** (`days_since_last_bid_edit >= 7`) on goal-based strategies, and execute inside a **Saga rollback** wrapper.
- **Pacing Findings**: `ACCELERATED_DELIVERY_BURNOUT` (`critical`), `MIDNIGHT_PACING_SPEND_SPIKE` (`high` when `00:00–04:00` burn `>= 40.00%`), `DAILY_FLEX_LIMIT_EXCEEDED` (`high`), `WEEKLY_7X_CAP_BREACHED` (`high`), `ACCOUNT_SPENDING_LIMIT_IMMINENT` (**two-tier**: `high` at `90.00%–97.99%` ASL, `critical` at `>= 98.00%` ASL — warns of silent pause at `100%` while campaigns still display `Active`).
- **Budget Schedule Guardrails**: Enforces `DAILY` budget, `>= 3h` window, `<= 8.00x` multiplier, `<= 50` periods, and mandatory ROAS/Cost floor on `> 2x` surges.
