Cortexa Metas — Chapter 4 Product & Feature Manager Spec

API-Only Multi-Store SaaS + Antigravity MCP Architecture (Sections 4.1–4.5: Bidding, Value Rules & Pacing Control)

Author: Product & Feature Manager ("Boro Bhai")

Track: Track 1 — Cortexa Metas (Multi-Store SaaS + Antigravity MCP)

Target Google Doc: Cortexa Metas

Baseline: Master Meta Ads Engineering Handbook (Chapter 4: 4.1–4.5), chapter4_bidding_pacing_auditor.py (plus commit 6bd28e8: HIGHEST_VOLUME_CPA_RUNAWAY + break_even_cpa clamping, 199 passed), and live Meta Ads Manager UI verification on act_315927032853094 (read-only human red-cursor audit).

Core Product Thesis: Bidding and pacing failures burn cash faster than any other layer of Meta Ads. Every store onboarded into Cortexa must run deterministic pure-Decimal bidding, Value Rules, and pacing guardrails via Official Meta Graph API v27.0 + Antigravity MCP tools—with an explicit routing boundary separating API-readable telemetry from UI-only Meta eligibility locks, and a fail-closed 5-Gate HITL PAUSED Mutation + 7-Day Cooldown + Saga Rollback contract on every write.

1. Product Vision & Live-Observed Chapter 4 Failure Modes

Across live verification on act_315927032853094 (New Sales Campaign, New Sales Ad Set 120254636633510387, and Billing & Payments) plus production unit testing (199 passed), six concrete Chapter 4 failure modes define our multi-store SaaS + MCP architecture:

Live / Production Pain

	

Legacy Agency Behavior

	

Cortexa API + MCP Product Behavior




Uncapped HIGHEST_VOLUME CPA runaway at scale (recent_avg_cpa > break_even_cpa)

	

Keep scaling Highest Volume while contribution margin turns negative

	

Fires HIGHEST_VOLUME_CPA_RUNAWAY (high, commit 6bd28e8) and clamps recommended_starting_cost_goal <= break_even_cpa




Premature Cost/ROAS Goal tweaks inside 7-day rolling window

	

Adjust caps every 24–48 hours and trap ad sets in Learning Limited

	

Enforces PREMATURE_BID_GOAL_EVALUATION (medium) + hard 7-day cooldown in Phase 2 HITL mutations




Hard BID_CAP strangling auction entry (< 70% budget utilization)

	

Leave Bid Limited ad sets starved or panic-switch to Accelerated

	

Fires BID_CAP_CHOKING_DELIVERY (critical) and stages +10%–15% Bid Cap relaxation or COST_PER_RESULT_GOAL migration (PAUSED)




Disabled ROAS goal / Maximize value of conversions on new Business Portfolios

	

Assume API bug when ROAS_GOAL creation fails on new accounts

	

Explicit UI-Only Eligibility Routing: detects Business Verification / account tenure gate observed on act_315927032853094




Positive Value Rule stacking (+30% on base CPA) breaching break_even_cpa

	

Stack multiple positive Value Rules and silently lose money on boosted segments

	

Fires VALUE_RULE_STACKED_CPA_BREACH (critical), enforcing [-90%, +200%] bounds, <= 10 rules/campaign, and 1–2 criteria/rule




Silent Account Spending Limit (ASL) pause while campaigns still show ACTIVE

	

Discover zero delivery hours later during peak sales

	

Two-tier ASL Watchdog (90.00%–97.99% = high, >= 98.00% = critical) + 00:00–04:00 midnight-burn (>= 40.00%) alert

2. Multi-Store SaaS + Antigravity MCP Tool Matrix (Sections 4.1–4.5)

All Chapter 4 capabilities plug directly into the Chapter 2 store_id tenant spine and KMS Credential Vault (meta_system_user_token with ads_read for Phase 1; ads_management + signed approval_token for Phase 2).

Module / Capability

	

REST Endpoint

	

Antigravity MCP Tool

	

Required Scopes

	

Structured Output & Fail-Closed Gate




4.1–4.5 Full Bidding & Pacing Audit

	

POST /v1/stores/{id}/ch4/bidding-pacing-audit

	

diagnose_chapter4_bidding_pacing

	

ads_read

	

Runs Chapter4BiddingPacingAuditor.run_audit() across Bid Strategy, Value Rules, Pacing/Midnight Burn, ASL, and Budget Schedules; returns pure-Decimal report + P0 -> P1 -> P2 plan




4.1–4.4 Bid Strategy & Margin Bleed Audit

	

POST /v1/stores/{id}/ch4/bid-strategy

	

metas_ch4_audit_bid_strategy

	

ads_read

	

Evaluates HIGHEST_VOLUME, COST_PER_RESULT_GOAL, BID_CAP, ROAS_GOAL; triggers HIGHEST_VOLUME_CPA_RUNAWAY, BID_CAP_CHOKING_DELIVERY, GOAL_BIDDING_INSUFFICIENT_VOLUME (<50/7d), COST_GOAL_ABOVE_BREAK_EVEN_CPA, ROAS_GOAL_BELOW_BREAK_EVEN




4.4 Value Rules & Stacker Audit

	

POST /v1/stores/{id}/ch4/value-rules

	

metas_ch4_audit_value_rules

	

ads_read

	

Enforces Special Ad Category ban, <= 10 rules/campaign, 1–2 valid dimensions (age, gender, location, device, placement, conversion_location), [-90%, +200%] bounds, >= 50 weekly purchases, >= 20% ROAS variance, and VALUE_RULE_STACKED_CPA_BREACH




4.5 Pacing, Midnight Burn & ASL Watchdog

	

POST /v1/stores/{id}/ch4/pacing-asl

	

metas_ch4_audit_pacing_asl

	

ads_read

	

Checks 175.00% daily flex (210.00% if ad-set budget sharing ON), 7x Sun–Sat weekly cap, 00:00–04:00 burn >= 40.00%, ACCELERATED burnout, and two-tier ASL (90.00%–97.99% high, >= 98.00% critical)




4.5 High-Demand Budget Schedule Validator

	

POST /v1/stores/{id}/ch4/budget-schedule

	

metas_ch4_audit_budget_schedule

	

ads_read

	

Validates DAILY budget prerequisite, >= 3h duration, <= 8.00x multiplier, <= 50 periods/object, and > 2.00x surge margin floor (UNPROTECTED_PEAK_BUDGET_SURGE)




Phase 2 HITL: Stage Bid / Cap / Strategy Clone

	

POST /v1/stores/{id}/ch4/actions/stage-bid-update

	

metas_ch4_stage_bid_mutation

	

ads_management + HITL

	

Creates cloned ad set (status="PAUSED") or adjusts bid_amount / roas_average_floor; enforces 7-day cooldown and break_even_cpa ceiling




Phase 2 HITL: Stage Value Rules Update

	

POST /v1/stores/{id}/ch4/actions/stage-value-rules

	

metas_ch4_stage_value_rules

	

ads_management + HITL

	

Writes validated bid_adjustments / value_rules strictly after stacked-CPA check passes; Saga-reverts on 4xx




Phase 2 HITL: Update Account Spending Limit

	

POST /v1/stores/{id}/ch4/actions/raise-asl

	

metas_ch4_raise_account_spend_cap

	

ads_management + HITL

	

Updates spend_cap on /{act_id} with explicit delta confirmation so live campaigns never silently pause at 100%

3. Exact Meta Graph API v27.0 Endpoints & Field Mappings

All API calls execute through MetaMarketingApiClient (Authorization: Bearer <token>, never query-string tokens), converting Meta's integer minor units (cents / basis points) into pure Decimal immediately inside the L1 gateway.

Chapter 4 Audit Surface

	

Exact Graph API v27.0 Request

	

Exact Fields & Pure-Decimal Conversion




Bid Strategy & Caps (4.1–4.4)

	

GET /v27.0/{act_id}/adsets (Marketing API Reference v27.0, Bid Strategy Overview)

	

id, name, status, bid_strategy (LOWEST_COST_WITHOUT_CAP -> HIGHEST_VOLUME, COST_CAP -> COST_PER_RESULT_GOAL, LOWEST_COST_WITH_BID_CAP -> BID_CAP, LOWEST_COST_WITH_MIN_ROAS -> ROAS_GOAL), daily_budget (Decimal(raw) / Decimal("100")), bid_amount (Decimal(raw) / Decimal("100")), roas_average_floor (Decimal(raw) / Decimal("10000") for 4-decimal basis representation), pacing_type (standard vs no_pacing), bid_constraints




Campaign CBO & Budget Scheduling (4.1, 4.5)

	

GET /v27.0/{act_id}/campaigns (Marketing API Reference v27.0)

	

id, name, bid_strategy, daily_budget (Decimal(raw) / Decimal("100")), lifetime_budget, budget_rebalance_flag, special_ad_categories, budget_schedule_specs (validates >= 3h, <= 8.00x, <= 50 periods)




Value Rules (4.4)

	

GET /v27.0/{adset_id}?fields=bid_adjustments & campaign/ad-set value_rules payload (Marketing API Reference v27.0)

	

bid_adjustments / value_rules rule definitions (dimensions, adjustment_pct in [-90.00, 200.00]); cross-checked against special_ad_categories and 7d purchase volume




Hourly Midnight Burn (4.5)

	

GET /v27.0/{act_id}/insights?level=adset&date_preset=today&breakdowns=hourly_stats_aggregated_by_advertiser_time_zone (Ads Insights API Metric Availability Updates, Insights Breakdowns)

	

adset_id, spend, impressions, hourly_stats_aggregated_by_advertiser_time_zone (sums 00:00:00–03:59:59 buckets for first_4h_midnight_spend; note 13-month historical retention limit and on-Meta spend availability)




7d Conversions, Realized CPA/ROAS & Sun–Sat Weekly Spend

	

GET /v27.0/{act_id}/insights?level=adset&date_preset=last_7d + time_range (Sun–Sat) (Marketing API Reference v27.0)

	

spend, actions, action_values, purchase_roas, cost_per_action_type (deduplicated purchase action precedence: omni_purchase -> purchase -> offsite_conversion.fb_pixel_purchase, never summed together)




Account Spending Limit Watchdog (4.5)

	

GET /v27.0/{act_id}?fields=spend_cap,amount_spent,balance,currency (Graph API Reference v27.0: Ad Account)

	

spend_cap (Decimal(raw) / Decimal("100"), "0" = unset), amount_spent (Decimal(raw) / Decimal("100")), asl_utilization_pct = (amount_spent / spend_cap) * 100

4. Deterministic Pure-Decimal Thresholds & Engine Guardrails

All findings below map directly to chapter4_bidding_pacing_auditor.py and commit 6bd28e8:

Finding Code

	

Severity

	

Exact Pure-Decimal Trigger

	

Enforced Remediation




HIGHEST_VOLUME_CPA_RUNAWAY

	

high

	

bid_strategy == "HIGHEST_VOLUME" and recent_avg_cpa > break_even_cpa (commit 6bd28e8)

	

Switch to COST_PER_RESULT_GOAL with recommended_starting_cost_goal = min(recent_avg_cpa * 1.15, break_even_cpa) (clamped to never exceed break_even_cpa)




BID_CAP_CHOKING_DELIVERY

	

critical

	

bid_strategy == "BID_CAP" and (is_bid_limited_flag or budget_utilization_pct < 70.00%)

	

Raise Bid Cap in +10%–15% steps, migrate to COST_PER_RESULT_GOAL, or broaden audience




GOAL_BIDDING_INSUFFICIENT_VOLUME

	

high

	

bid_strategy in {"COST_PER_RESULT_GOAL", "ROAS_GOAL"} and conversions_7d < 50

	

Consolidate ad sets or start on HIGHEST_VOLUME until >= 50 conversions/7d




COST_GOAL_ABOVE_BREAK_EVEN_CPA

	

high

	

cost_goal_or_bid_cap > break_even_cpa

	

Lower Cost Per Result Goal to <= break_even_cpa or lift AOV/CM2




COST_GOAL_BELOW_MARKET_UNDERSPEND

	

high

	

cost_goal_or_bid_cap < recent_avg_cpa * 0.85 and budget_utilization_pct < 70.00%

	

Raise starting goal toward clamped recommended_starting_cost_goal and step down weekly




ROAS_GOAL_BELOW_BREAK_EVEN

	

high

	

roas_goal < break_even_roas

	

Raise roas_average_floor to >= break_even_roas




ROAS_GOAL_UNREALISTIC_UNDERSPEND

	

high

	

roas_goal > recent_avg_roas * 1.25 and budget_utilization_pct < 70.00%

	

Lower ROAS floor closer to realized ROAS (remember ROAS_GOAL cannot switch strategy in-place)




PREMATURE_BID_GOAL_EVALUATION

	

medium

	

Goal-based strategy and days_since_last_bid_edit < 7

	

Hold all bid mutations until 7 full rolling days elapse




VALUE_RULE_STACKED_CPA_BREACH

	

critical

	

base_cost_cap_or_cpa * (1 + max_positive_adjustment_pct / 100) > break_even_cpa

	

Replace positive boosts with negative bid decreases (-20% to -90%) on low-LTV segments




ACCELERATED_DELIVERY_BURNOUT

	

critical

	

delivery_type == "ACCELERATED"

	

Switch to STANDARD probabilistic pacing unless running a capped flash sale




MIDNIGHT_PACING_SPEND_SPIKE

	

high

	

first_4h_burn_pct >= 40.00% (00:00–04:00 account TZ)

	

Check for learning-phase reset, loose cap, or shift B2B hours to Lifetime Budget + dayparting




DAILY_FLEX_LIMIT_EXCEEDED

	

high

	

DAILY budget and daily_spend_ratio_pct > 175.00% (210.00% if ad-set budget sharing ON)

	

Audit mid-week budget edits, active budget schedules, or campaign spend limits




WEEKLY_7X_CAP_BREACHED

	

high

	

DAILY budget, week_sun_sat_spend > 7 * daily_budget, and not mid_week_budget_edited

	

Audit billing logs for overlapping budget schedules or mid-week edits




ACCOUNT_SPENDING_LIMIT_IMMINENT

	

high (90.00%–97.99%) / critical (>= 98.00%)

	

asl_utilization_pct >= 90.00% (critical escalates at >= 98.00%)

	

Raise or reset spend_cap in Billing Settings before silent 100% campaign pause




UNPROTECTED_PEAK_BUDGET_SURGE

	

high

	

peak_budget_multiplier > 2.00 and not has_roas_or_cost_floor

	

Pair > 2x seasonal surge schedules with break-even ROAS or Cost Per Result Goal

5. UI-Only vs. API-Readable Routing Boundary

Cortexa strictly routes every check to the fastest authoritative plane and never hallucinates API support for UI-only Meta Business Portfolio gates:

Check / Signal

	

Authoritative Plane

	

Routing Behavior & Live Verification Evidence




bid_strategy, daily_budget, bid_amount, roas_average_floor, pacing_type, budget_schedule_specs

	

Graph API v27.0 (Primary)

	

Fetched directly via MetaMarketingApiClient; zero browser clicks needed




spend_cap, amount_spent, balance (ASL Watchdog)

	

Graph API v27.0 (Primary)

	

Fetched directly via GET /v27.0/{act_id}?fields=spend_cap,amount_spent,balance




Hourly 00:00–04:00 midnight burn (hourly_stats_aggregated_by_advertiser_time_zone)

	

Graph API v27.0 (Primary)

	

Fetched directly via /insights breakdown; 13-month historical retention cap




Business Verification / Account-Tenure ROAS goal & Maximize value of conversions Lock

	

UI-Only / Playwright Read-Only Fallback

	

Observed live on act_315927032853094 by hovering disabled ROAS goal: Meta's eligibility gate (new business accounts must follow policies for several weeks or complete Business Verification) is surfaced in the Ads Manager tooltip and not cleanly exposed as a dedicated preflight boolean on /{act_id}. When API returns eligibility error on ROAS_GOAL, Cortexa surfaces VALUE_OPT_ELIGIBILITY_LOCKED and optionally runs a read-only UI verification check




Meta Account Daily Spending Limit (DSL) & Payment Method Presence

	

Hybrid (API daily_spend_limit + Billing UI Read-Only)

	

Billing & Payments UI on act_315927032853094 exposed $300.00 Meta DSL, $0.00 funds, and missing payment method; Cortexa flags zero-payment / DSL ceilings before staging scale mutations

6. Phase 2 HITL PAUSED Mutation + 7-Day Cooldown + Saga Rollback Contract

Every mutating Chapter 4 MCP tool or REST action passes through the 5-Gate Fail-Closed Verifier:

Gate 1 (Scope & Tenant Isolation): Confirms meta_system_user_token carries ads_management for the exact store_id / act_id and blocks cross-tenant writes.

Gate 2 (Pure-Decimal & Margin Ceiling Check): Rejects any float payload, enforces cost_goal <= break_even_cpa, roas_average_floor >= break_even_roas, Value Rules [-90%, +200%] + zero stacked-CPA breach, and Budget Schedule 3h–8x / <= 50 periods.

Gate 3 (7-Day Cooldown Guard): Blocks any COST_PER_RESULT_GOAL or ROAS_GOAL mutation if days_since_last_bid_edit < 7 (unless an explicit emergency_override_reason is signed by a tenant admin for critical margin bleed).

Gate 4 (Signed HITL Approval Token): Requires a short-lived signed approval_token generated after the user previews the exact before/after pure-Decimal diff in SaaS UI or Antigravity chat.

Gate 5 (Hardcoded status="PAUSED" + Saga Rollback): All cloned ad sets (e.g., migrating HIGHEST_VOLUME -> COST_PER_RESULT_GOAL or staging ROAS_GOAL since Meta prohibits in-place switching into/out of ROAS_GOAL) are created with status="PAUSED". If any downstream step in a multi-object batch (clone ad set -> copy ads -> attach Value Rules -> attach Budget Schedule) fails with a non-retryable 4xx, the Saga orchestrator executes compensating DELETE/revert calls so zero orphaned or half-configured ad sets remain.
