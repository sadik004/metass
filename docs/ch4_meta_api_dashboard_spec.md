Standalone Meta Ads API Diagnostic Dashboard — Chapter 4 Spec (Sections 4.1–4.5)

Pure FastAPI + Official Meta Graph API v27.0 + Button-Driven Diagnostic UI (Zero Cortexa MCP, Zero Browser Automation)

Track: Track 2 — Standalone Zero-MCP Dashboard

Target Google Doc: Append directly after Chapter 3 in SaaS MCP Software

Parent Spec: Plug-in extension for docs/meta_api_diagnostic_dashboard_spec.md

Baseline: Master Meta Ads Engineering Handbook (Chapter 4: 4.1–4.5), chapter4_bidding_pacing_auditor.py (plus commit 6bd28e8: HIGHEST_VOLUME_CPA_RUNAWAY + break_even_cpa clamping, 199 passed).

Core Product Flow: Plug in your Meta System User Access Token (ads_read / ads_management) and Ad Account ID once -> click any Chapter 4 button -> FastAPI pulls live Graph API v27.0 telemetry via MetaMarketingApiClient -> executes deterministic Chapter4BiddingPacingAuditor logic -> renders an instant pure-Decimal Report Card with optional HITL PAUSED fix buttons. Zero MCP servers, zero browser automation, zero manual Ads Manager clicks.

1. One-Click Chapter 4 Diagnostic Buttons & FastAPI Endpoints
1.1 Chapter 4 Dashboard Board Layout (4 Report Cards + Action Bar)

Store Calibration Bar inputs: Break-Even CPA (Decimal), Break-Even ROAS (Decimal), Midnight 4h Burn Cap (default 40.00%), ASL Alert Floor (default 90.00% high / 98.00% critical).

Dashboard Card

	

Diagnostic Focus

	

Primary Button

	

Status States




Card 1: Bid Strategy & Margin Bleed (4.1–4.4)

	

HIGHEST_VOLUME CPA runaway, COST_PER_RESULT_GOAL starvation/over-break-even, BID_CAP choking, ROAS_GOAL floor & 7d edit cooldown

	

[Run 4.1–4.4 Bid Strategy Audit]

	

PASS / FAIL / NO_DELIVERY




Card 2: Value Optimization & Value Rules Stacker (4.4)

	

Business Verification / ROAS_GOAL eligibility, <= 10 rules, 1–2 criteria, [-90%, +200%] bounds, >= 50 purchases/7d, stacked-CPA breach

	

[Run 4.4 Value Rules Audit]

	

PASS / FAIL / ELIGIBILITY_LOCKED




Card 3: Probabilistic Pacing, Midnight Burn & Two-Tier ASL (4.5)

	

175% / 210% daily flex, 7x Sun–Sat weekly cap, 00:00–04:00 burn >= 40%, ACCELERATED burnout, ASL 90.00%–97.99% (high) vs >= 98.00% (critical)

	

[Run 4.5 Pacing & ASL Watchdog]

	

PASS / HIGH_ALERT / CRITICAL_ALERT




Card 4: High-Demand Budget Schedule & P0->P1->P2 Queue (4.5)

	

DAILY budget check, >= 3h window, <= 8.00x multiplier, <= 50 periods, > 2.00x surge margin floor, prioritized fix queue

	

[Run Full Chapter 4 Audit]

	

PASS / FAIL / SCOPE_MISSING

1.2 FastAPI Endpoint Matrix (Phase 1 Read-Only & Phase 2 HITL PAUSED Actions)

UI Button

	

HTTP Method & Route

	

Underlying L0 / L1 Call

	

Mutation Safety




[Run 4.1–4.4 Bid Strategy Audit]

	

POST /api/v1/diagnostics/ch4/bid-strategy

	

MetaMarketingApiClient.get_adsets() + get_insights(last_7d) -> audit_bid_strategy()

	

Strictly read-only




[Run 4.4 Value Rules Audit]

	

POST /api/v1/diagnostics/ch4/value-rules

	

MetaMarketingApiClient.get_adsets(fields=bid_adjustments) + get_campaigns(special_ad_categories) -> audit_value_rules()

	

Strictly read-only




[Run 4.5 Pacing & ASL Watchdog]

	

POST /api/v1/diagnostics/ch4/pacing-asl

	

get_insights(today, breakdowns=hourly_stats_aggregated_by_advertiser_time_zone) + get_ad_account(spend_cap,amount_spent) -> audit_pacing_and_midnight_spike()

	

Strictly read-only




[Run 4.5 Budget Schedule Check]

	

POST /api/v1/diagnostics/ch4/budget-schedule

	

get_campaigns(budget_schedule_specs) -> audit_budget_schedule()

	

Strictly read-only




[Run Full Chapter 4 Audit]

	

POST /api/v1/diagnostics/ch4/run-all

	

Parallel v27.0 fetchers -> Chapter4BiddingPacingAuditor.run_audit() -> P0 -> P1 -> P2 queue

	

Strictly read-only




[Stage Cost Goal Clone (PAUSED)]

	

POST /api/v1/actions/ch4/stage-cost-goal-clone

	

Clones runaway HIGHEST_VOLUME ad set to COST_PER_RESULT_GOAL at clamped <= break_even_cpa with status="PAUSED" + Saga rollback

	

HITL modal + 7d cooldown + ads_management




[Relax Bid Cap +15% (PAUSED)]

	

POST /api/v1/actions/ch4/adjust-bid-cap

	

Updates bid_amount by +10%–15% (blocked if days_since_last_bid_edit < 7 without admin override)

	

HITL modal + 7d cooldown + ads_management




[Prune / Clamp Value Rules (PAUSED)]

	

POST /api/v1/actions/ch4/update-value-rules

	

Applies negative-only or break-even-safe bid_adjustments with Saga revert on 4xx

	

HITL modal + ads_management




[Raise Account Spending Limit]

	

POST /api/v1/actions/ch4/raise-asl

	

Updates spend_cap on /{act_id} after explicit dollar-delta confirmation

	

HITL modal + ads_management

2. Exact Meta Graph API v27.0 Calls & Graceful Preflight Handling

All outbound Meta requests flow strictly through MetaMarketingApiClient using Authorization: Bearer <token>, AWS integer full-jitter retries on 429, 5xx, and Meta 400 rate-limit codes {4, 17, 613, 80000, 80003, 80004}, fast-fail ExternalApiError(fbtrace_id=...) on non-retryable 4xx, and seen_cursors + max_pages pagination guards.

Diagnostic Button

	

Exact Graph API v27.0 Request

	

Key Fields & Deterministic Handling




4.1–4.4 Bid Strategy

	

GET /v27.0/{act_id}/adsets (Marketing API Reference v27.0, Bid Strategy Overview) & GET /v27.0/{act_id}/insights?level=adset&date_preset=last_7d

	

bid_strategy, daily_budget / 100, bid_amount / 100, roas_average_floor / 10000, pacing_type; deduplicates purchase actions (omni_purchase -> purchase -> offsite_conversion.fb_pixel_purchase)




4.4 Value Rules

	

GET /v27.0/{act_id}/adsets?fields=id,name,bid_adjustments,campaign_id & GET /v27.0/{act_id}/campaigns?fields=id,special_ad_categories (Marketing API Reference v27.0)

	

Validates 1–2 criteria, [-90.00%, +200.00%] bounds, <= 10 rules/campaign, and max_effective_segment_cpa <= break_even_cpa




4.5 Midnight Burn & Pacing

	

GET /v27.0/{act_id}/insights?level=adset&date_preset=today&breakdowns=hourly_stats_aggregated_by_advertiser_time_zone (Ads Insights API Metric Availability Updates, Insights Breakdowns)

	

Sums 00:00:00–03:59:59 spend (first_4h_midnight_spend), evaluates 175.00% / 210.00% daily flex and 7x Sun–Sat weekly cap




4.5 Account Spending Limit (ASL)

	

GET /v27.0/{act_id}?fields=spend_cap,amount_spent,balance,currency (Graph API Reference v27.0: Ad Account)

	

spend_cap == "0" renders neutral ASL_UNSET badge; 90.00%–97.99% renders amber high warning; >= 98.00% renders red critical banner




New Account / ROAS_GOAL Lock

	

400 eligibility subcode on ROAS_GOAL creation or $0-spend In draft ad set (act_315927032853094)

	

Renders VALUE_OPT_ELIGIBILITY_LOCKED guidance (Business Verification or account tenure required) or NO_ACTIVE_DELIVERY gray badge with zero fake scores; unlocks Manual / Dry-Run JSON Payload Mode if token lacks ads_read (403 #200)

3. Exact Pure-Decimal Report Card JSON Contract

Every Chapter 4 FastAPI endpoint returns a strict frozen Pydantic v2 JSON payload with zero floating-point numbers (all currency, ratios, and percentages serialized as quantized Decimal strings):

{
  "chapter": "4",
  "endpoint": "run-all",
  "ad_account_id": "act_315927032853094",
  "telemetry_state": "ACTIVE_TELEMETRY",
  "preflight": {
    "ads_read_granted": true,
    "ads_management_granted": true,
    "value_optimization_eligible": false,
    "value_optimization_lock_reason": "Business Verification or account tenure required for Value Optimization / ROAS Goal",
    "fbtrace_id": null
  },
  "overall_passed": false,
  "cards": {
    "bid_strategy_and_margin_bleed": {
      "adset_id": "120254636633510387",
      "bid_strategy": "HIGHEST_VOLUME",
      "daily_budget": "500.00",
      "actual_daily_spend": "492.50",
      "budget_utilization_pct": "98.50",
      "recent_avg_cpa": "42.00",
      "break_even_cpa": "35.00",
      "recommended_starting_cost_goal": "35.00",
      "days_since_last_bid_edit": 9,
      "passed": false,
      "findings": [
        {
          "code": "HIGHEST_VOLUME_CPA_RUNAWAY",
          "severity": "high",
          "detail": "Ad set 120254636633510387 on HIGHEST_VOLUME has recent_avg_cpa (42.00) exceeding break_even_cpa (35.00).",
          "fix_action": "Clone into COST_PER_RESULT_GOAL (PAUSED) with starting goal clamped at <= 35.00."
        }
      ]
    },
    "value_optimization_and_rules_stacker": {
      "campaign_id": "camp_scale_01",
      "rule_count": 2,
      "weekly_purchases": 64,
      "segment_roas_variance_pct": "28.50",
      "base_cost_cap_or_cpa": "30.00",
      "break_even_cpa": "35.00",
      "max_effective_segment_cpa": "39.00",
      "passed": false,
      "findings": [
        {
          "code": "VALUE_RULE_STACKED_CPA_BREACH",
          "severity": "critical",
          "detail": "Positive Value Rule (+30.00%) stacks base CPA 30.00 to effective 39.00, breaching break-even CPA (35.00).",
          "fix_action": "Favor negative bid adjustments (-20% to -90%) on weak segments instead of inflating positive caps past break-even."
        }
      ]
    },
    "pacing_midnight_burn_and_asl_watchdog": {
      "adset_id": "120254636633510387",
      "budget_type": "DAILY",
      "delivery_type": "STANDARD",
      "daily_spend_ratio_pct": "112.00",
      "allowed_daily_flex_cap_pct": "175.00",
      "first_4h_burn_pct": "46.50",
      "weekly_cap_utilization_pct": "84.20",
      "asl_utilization_pct": "94.50",
      "asl_alert_tier": "high",
      "pacing_health": "midnight_spike_burnout",
      "passed": false,
      "findings": [
        {
          "code": "MIDNIGHT_PACING_SPEND_SPIKE",
          "severity": "high",
          "detail": "46.50% of daily budget burned in first 4 hours (00:00-04:00 account TZ), exceeding 40.00% threshold.",
          "fix_action": "Check for recent learning-phase reset, overly loose bid cap, or switch to Lifetime Budget + dayparting for B2B hours."
        },
        {
          "code": "ACCOUNT_SPENDING_LIMIT_IMMINENT",
          "severity": "high",
          "detail": "Account Spending Limit is 94.50% consumed (9450.00/10000.00); all campaigns silently pause at 100% while still showing Active.",
          "fix_action": "Raise or reset the Account Spending Limit in Billing Settings before delivery halts."
        }
      ]
    },
    "budget_schedule_guardrail": {
      "target_object_id": "camp_scale_01",
      "peak_daily_budget": "1500.00",
      "passed": true,
      "findings": []
    }
  },
  "priority_fix_plan": [
    "P0 [VALUE_RULE_STACKED_CPA_BREACH]: Favor negative bid adjustments (-20% to -90%) on weak segments instead of inflating positive caps past break-even.",
    "P1 [HIGHEST_VOLUME_CPA_RUNAWAY]: Clone into COST_PER_RESULT_GOAL (PAUSED) with starting goal clamped at <= 35.00.",
    "P1 [MIDNIGHT_PACING_SPEND_SPIKE]: Check for recent learning-phase reset, overly loose bid cap, or switch to Lifetime Budget + dayparting for B2B hours.",
    "P1 [ACCOUNT_SPENDING_LIMIT_IMMINENT]: Raise or reset the Account Spending Limit in Billing Settings before delivery halts."
  ],
  "hitl_fix_actions": [
    {
      "action_id": "stage_cost_goal_clone_paused",
      "label": "Clone to Cost Per Result Goal @ $35.00 (PAUSED)",
      "endpoint": "POST /api/v1/actions/ch4/stage-cost-goal-clone",
      "requires_confirmation": true,
      "cooldown_days_required": 7,
      "default_status": "PAUSED"
    },
    {
      "action_id": "raise_account_spending_limit",
      "label": "Raise Account Spending Limit (+25% Headroom)",
      "endpoint": "POST /api/v1/actions/ch4/raise-asl",
      "requires_confirmation": true,
      "cooldown_days_required": 0,
      "default_status": "PAUSED"
    }
  ]
}


4. Declarative Plug-In Definition (app/api/routes/registry.py)

Drop chapter4_bidding_pacing_auditor.py into app/domain/, wire app/api/routes/ch4_bidding.py, and append the exact entry below to CHAPTER_DIAGNOSTIC_REGISTRY so the React/HTMX frontend renders the entire Chapter 4 board automatically with zero frontend refactoring:

CHAPTER_DIAGNOSTIC_REGISTRY["chapter_4"] = {
    "chapter": 4,
    "title": "Bidding, Value Rules & Pacing Control",
    "auditor_class": "Chapter4BiddingPacingAuditor",
    "sections": [
        {
            "section": "4.1-4.4",
            "card_id": "bid_strategy_and_margin_bleed",
            "button_label": "Run 4.1-4.4 Bid Strategy Audit",
            "route": "/api/v1/diagnostics/ch4/bid-strategy",
            "required_scopes": ["ads_read"],
            "mutation_routes": [
                {
                    "action_id": "stage_cost_goal_clone_paused",
                    "route": "/api/v1/actions/ch4/stage-cost-goal-clone",
                    "required_scopes": ["ads_management"],
                    "default_status": "PAUSED",
                    "cooldown_days": 7,
                },
                {
                    "action_id": "adjust_bid_cap_paused",
                    "route": "/api/v1/actions/ch4/adjust-bid-cap",
                    "required_scopes": ["ads_management"],
                    "default_status": "PAUSED",
                    "cooldown_days": 7,
                },
            ],
        },
        {
            "section": "4.4",
            "card_id": "value_optimization_and_rules_stacker",
            "button_label": "Run 4.4 Value Rules Audit",
            "route": "/api/v1/diagnostics/ch4/value-rules",
            "required_scopes": ["ads_read"],
            "mutation_routes": [
                {
                    "action_id": "update_value_rules_paused",
                    "route": "/api/v1/actions/ch4/update-value-rules",
                    "required_scopes": ["ads_management"],
                    "default_status": "PAUSED",
                    "cooldown_days": 0,
                },
            ],
        },
        {
            "section": "4.5",
            "card_id": "pacing_midnight_burn_and_asl_watchdog",
            "button_label": "Run 4.5 Pacing & ASL Watchdog",
            "route": "/api/v1/diagnostics/ch4/pacing-asl",
            "required_scopes": ["ads_read"],
            "thresholds": {
                "midnight_4h_spike_pct": "40.00",
                "daily_flex_standard_pct": "175.00",
                "daily_flex_budget_sharing_pct": "210.00",
                "asl_high_pct": "90.00",
                "asl_critical_pct": "98.00",
            },
            "mutation_routes": [
                {
                    "action_id": "raise_account_spending_limit",
                    "route": "/api/v1/actions/ch4/raise-asl",
                    "required_scopes": ["ads_management"],
                    "default_status": "PAUSED",
                    "cooldown_days": 0,
                },
            ],
        },
        {
            "section": "4.5",
            "card_id": "budget_schedule_guardrail",
            "button_label": "Run 4.5 Budget Schedule Check",
            "route": "/api/v1/diagnostics/ch4/budget-schedule",
            "required_scopes": ["ads_read"],
            "mutation_routes": [],
        },
    ],
    "run_all_route": "/api/v1/diagnostics/ch4/run-all",
}
