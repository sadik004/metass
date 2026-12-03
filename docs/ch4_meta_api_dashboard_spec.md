# Chapter 4 Dashboard Spec: Live Meta Bidding, Value Rules & Pacing Diagnostic UI

**Target Workspace**: SaaS / MCP Operator Dashboard (`act_315927032853094` verified blueprint)

---

## 1. Dashboard Cards & Visual Telemetry Modules

### Card 1: Bid Strategy & Margin Bleed Monitor
- **Inputs**: `bid_strategy`, `daily_budget`, `actual_daily_spend`, `recent_avg_cpa`, `break_even_cpa`, `cost_goal_or_bid_cap`, `roas_goal`, `recent_avg_roas`, `break_even_roas`, `conversions_7d`, `days_since_last_bid_edit`.
- **Visual Indicators**:
  - **Margin Bleed Pill**: Shows `recent_avg_cpa - break_even_cpa` in exact `Decimal` currency + `%` overrun. Red `CRITICAL` badge when `HIGHEST_VOLUME` bleeds `>= +25%` over break-even.
  - **Safe Starting Cost Goal Gauge**: Displays `min(1.15 * recent_avg_cpa, break_even_cpa)` so operators never lock in an unprofitable cap.
  - **7-Day Cooldown Timer**: Shows `days_since_last_bid_edit / 7d` before allowing Cost Goal or ROAS Goal edits.

### Card 2: Value Optimization Eligibility & Value Rules Stacker
- **Pre-Flight Gate Banner**: Checks Business Verification / policy tenure status (**UI-Only / Playwright-Observed**, not readable via Graph API) + Purchase Value pixel events (`MetasLabStore`, API-readable) before enabling `ROAS_GOAL` or `Maximize value of conversions`.
- **Stacked CPA Simulator**: Previews `effective_cpa = base_cpa * (1 + adjustment_pct / 100)` across each Value Rule (`-90%` to `+200%`), highlighting `CRITICAL` red if `effective_cpa > break_even_cpa`.

### Card 3: Probabilistic Pacing, Midnight Burn & Silent ASL Watchdog
- **Hourly Burn Bar (`00:00–04:00` Account TZ)**: Maps Ads Manager `Breakdown > By Time > Time of day (ad account time zone)`; triggers `HIGH` alert if first 4 hours consume `>= 40.00%` of daily budget.
- **Daily Flex & 7x Weekly Gauge**: Tracks `today_spend / daily_budget` against `175%` (`210%` with Ad Set Budget Sharing) and `week_sun_sat_spend` against `7 * daily_budget`.
- **Silent ASL Pause Meter**: Tracks `account_spend_towards_asl / account_spending_limit` (`GET /v27.0/{act_id}?fields=spend_cap,amount_spent`) + Meta `Daily spending limit` (`$300.00` on new accounts), flashing **`HIGH` (`90.00%–97.99%`)** and **`CRITICAL` (`>= 98.00%`)** before silent delivery halt.

### Card 4: P0 -> P1 -> P2 Prioritized Remediation Queue
- **Sorted Action Feed**: Renders `priority_fix_plan` from `Chapter4BiddingPacingAuditor.run_audit()` with one-click JSON config export.
