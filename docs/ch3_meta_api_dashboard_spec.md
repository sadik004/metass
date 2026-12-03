Standalone Meta Ads API Diagnostic Dashboard — Chapter 3 Spec (Sections 3.1–3.5)

Pure FastAPI + Official Meta Graph API v27.0 + Button-Driven Diagnostic UI (Zero Cortexa MCP, Zero Browser Automation)

Parent Spec: Plug-in extension for docs/meta_api_diagnostic_dashboard_spec.md

Baseline: Master Meta Ads Engineering Handbook (Chapter 3: 3.1–3.5), chapter3_auction_auditor.py, test_chapter3_auction_auditor.py, and commit 75db32e (196 passed in 6.01s, 0 warnings)

Core Product Flow: Plug in your Meta System User Access Token (ads_read / ads_management) and Ad Account ID once -> click any Chapter 3 button -> FastAPI pulls live Graph API v27.0 telemetry via MetaMarketingApiClient -> executes deterministic Chapter3AuctionAuditor logic -> renders an instant pure-Decimal Report Card with optional HITL PAUSED fix buttons. Zero MCP servers, zero browser automation, zero manual Ads Manager clicks.

1. One-Click Chapter 3 Diagnostic Buttons & FastAPI Endpoints
1.1 Chapter 3 Button-Driven UI Wireframe
+--------------------------------------------------------------------------------------+
| META ADS API DIAGNOSTIC DASHBOARD  |  Account: act_315927032853094  | Token: OK/403  |
+--------------------------------------------------------------------------------------+
| [Chapter 1: Signal]  [Chapter 2: Attribution]  [*Chapter 3: Auction & Learning*]     |
+--------------------------------------------------------------------------------------+
| Store Calibration: Target CPA [$30.00] | Target ROAS [3.00x] | Max eCPM [$25.00]     |
|                                                                                      |
|  +---------------------------+  +---------------------------+  +------------------+  |
|  | 3.1 Auction Competition   |  | 3.2 Total Value Formula   |  | 3.3 eCPM & Ranks |  |
|  | 14d vs 3d CPM & Market    |  | Bid x eAR + User Value    |  | + ROAS/CPA Guard |  |
|  | [Run 3.1 Auction Check]   |  | [Run 3.2 Total Value]     |  | [Run 3.3 eCPM]   |  |
|  +---------------------------+  +---------------------------+  +------------------+  |
|                                                                                      |
|  +---------------------------+  +---------------------------+  +------------------+  |
|  | 3.4 Learning Phase 50/7d  |  | 3.5 5-Step CPM Spike      |  | FULL CHAPTER 3   |  |
|  | Budget Floor & Resets     |  | Freq/FTIR/Overlap/Geo     |  | All 5 Checks     |  |
|  | [Run 3.4 Learning Check]  |  | [Run 3.5 CPM Spike Audit] |  | [Run Full Ch 3]  |  |
|  +---------------------------+  +---------------------------+  +------------------+  |
+--------------------------------------------------------------------------------------+
| REPORT CARD: Status [FAIL / PASS / NO_DELIVERY / SCOPE_MISSING] | P0 -> P1 -> P2     |
| HITL PAUSED Actions: [Preview Consolidate 5x$20 -> 1x$100] [Preview Relax Cap +15%]  |
+--------------------------------------------------------------------------------------+


1.2 FastAPI Endpoint Matrix (Phase 1 Read-Only & Phase 2 HITL PAUSED Actions)

UI Button

	

HTTP Method & Route

	

Underlying L0 / L1 Call

	

Mutation Safety




[Run 3.1 Auction Competition]

	

POST /api/v1/diagnostics/ch3/auction-competition

	

MetaMarketingApiClient.get_insights() (last_14d vs last_3d) -> audit_cpm_spike()

	

Strictly read-only




[Run 3.2 Total Value]

	

POST /api/v1/diagnostics/ch3/total-value

	

MetaMarketingApiClient.get_insights() (outbound_clicks, actions, cpm) -> audit_total_value()

	

Strictly read-only




[Run 3.3 eCPM & Relevance + Profit Guard]

	

POST /api/v1/diagnostics/ch3/ecpm-rankings

	

MetaMarketingApiClient.get_insights(level="ad") -> audit_ecpm_rankings() (with ROAS/CPA profit guard)

	

Strictly read-only




[Run 3.4 Learning Phase 50/7d]

	

POST /api/v1/diagnostics/ch3/learning-phase

	

MetaMarketingApiClient.get_adsets() (learning_stage_info) -> map_v27_learning_status() -> audit_learning_phase()

	

Strictly read-only




[Run 3.5 5-Step CPM Spike Audit]

	

POST /api/v1/diagnostics/ch3/cpm-spike

	

MetaMarketingApiClient.get_insights() + placement/geo breakdowns -> audit_cpm_spike() (incl. auction_overlap_pct)

	

Strictly read-only




[Run Full Chapter 3 Audit]

	

POST /api/v1/diagnostics/ch3/run-all

	

Parallel v27.0 fetchers -> Chapter3AuctionAuditor.run_audit() -> P0/P1/P2 plan

	

Strictly read-only




[Apply Consolidation (PAUSED)]

	

POST /api/v1/actions/ch3/consolidate-adsets

	

Creates 1 Broad + Advantage+ Placements ad set with status="PAUSED" + Saga rollback

	

HITL confirmation modal + ads_management




[Relax Cost/Bid Cap (PAUSED)]

	

POST /api/v1/actions/ch3/adjust-cap

	

Adjusts bid_amount by +10%–15% (blocked if last_sig_edit_ts < 72h unless overridden)

	

HITL confirmation modal + ads_management




[Stage Creative Rotation (PAUSED)]

	

POST /api/v1/actions/ch3/rotate-creative

	

Clones winning ad set container or stages new ads with status="PAUSED" (never pauses profitable BELOW_AVERAGE_35 ads)

	

HITL confirmation modal + ads_management

2. Exact Meta Graph API v27.0 Calls & Honest Preflight Guardrails

All outbound Meta requests flow strictly through MetaMarketingApiClient using Authorization: Bearer <token> headers (never URL query strings), AWS integer full-jitter retries on 429, 5xx, and Meta 400 rate-limit codes {4, 17, 613, 80000, 80003, 80004}, fast-fail ExternalApiError(fbtrace_id=...) on non-retryable 4xx, and seen_cursors + max_pages pagination guards.

2.1 Official v27.0 Endpoints Mapped by Button

Diagnostic Button

	

Exact Graph API v27.0 Request

	

Key Fields & Deterministic Mapping




3.1 Competition & 3.2 Total Value

	

GET /v27.0/{act_id}/insights?level=adset&date_preset=last_14d and date_preset=last_3d

	

adset_id,adset_name,cpm,impressions,reach,frequency,spend,outbound_clicks,outbound_clicks_ctr,actions,action_values (Meta Ads API Insights Fields); computes Connect Rate (LPV / Outbound Clicks) and 3d vs. 14d CPM delta in pure Decimal




3.3 eCPM & Ad Relevance

	

GET /v27.0/{act_id}/insights?level=ad&date_preset=last_14d

	

ad_id,ad_name,spend,impressions,cpm,quality_ranking,engagement_rate_ranking,conversion_rate_ranking,purchase_roas,cost_per_action_type (Meta Ad Diagnostic Rankings Guide)




3.4 Learning Phase

	

GET /v27.0/{act_id}/adsets

	

id,name,status,daily_budget,bid_strategy,optimization_goal,learning_stage_info (AdCampaignLearningStageInfo v27.0); maps learning_stage_info.status via map_v27_learning_status(): SUCCESS -> ACTIVE, FAIL -> LEARNING_LIMITED, LEARNING -> LEARNING




3.5 Placement & Geo Breakdowns

	

GET /v27.0/{act_id}/insights?level=adset&date_preset=last_14d&breakdowns=publisher_platform,platform_position,country

	

adset_id,cpm,impressions,frequency,spend,outbound_clicks_ctr; isolates high-CPM geos/placements and flags missing 1:1, 4:5, 9:16 asset coverage

2.2 Graceful Preflight & Live-Lab Edge-Case Handling

Live Condition

	

Exact API / Telemetry Signal

	

Dashboard UI & API Behavior (Zero Fake Scores)




Dataset CAPI Token Pasted Instead of System User Token

	

403 OAuthException #200 (fbtrace_id returned immediately, 0 retries)

	

Renders red Token Scope Banner showing exact missing scopes (ads_read / ads_management) + raw fbtrace_id; unlocks Manual / Dry-Run Payload Mode so users can still run Chapter3AuctionAuditor on CSV/JSON telemetry




$0-Spend or In draft Ad Set (120254636633510387)

	

status != "ACTIVE" or impressions == 0; learning_stage_info omitted by Meta

	

Returns telemetry_state: "NO_ACTIVE_DELIVERY" with neutral gray badge (Inspect & Learning Phase unavailable until active spend begins)




Ad Below 500 Impressions (< 500)

	

impressions < 500; rankings returned as "UNKNOWN"

	

Returns ranking_eligibility: "MIN_500_IMPRESSIONS_REQUIRED" without firing false-positive below-average penalties




Profitable Ad with BELOW_AVERAGE_35

	

roas >= target_roas or cpa <= target_cpa

	

Profit Guard keeps passed: true, downgrades finding to severity: "low", and disables the [Pause Ad] button with tooltip "Profit Guard Active — Do Not Kill"

3. Exact Pure-Decimal Report Card JSON Contract

Every Chapter 3 FastAPI endpoint returns a strict frozen Pydantic v2 JSON payload with zero floating-point numbers (all currency, ratios, and percentages serialized as quantized Decimal strings, including Decimal("0.00") floors from commit 75db32e):

{
  "chapter": "3",
  "endpoint": "run-all",
  "ad_account_id": "act_315927032853094",
  "telemetry_state": "ACTIVE_TELEMETRY",
  "preflight": {
    "ads_read_granted": true,
    "ads_management_granted": true,
    "fbtrace_id": null
  },
  "overall_passed": false,
  "report": {
    "total_value": {
      "adset_id": "120254636633510387",
      "bid_x_ear": "0.2000",
      "total_value": "-0.3000",
      "implied_ecpm": "0.00",
      "benchmark_gap": "-2.8000",
      "passed": false,
      "findings": [
        {
          "code": "NEGATIVE_USER_VALUE_PENALTY",
          "severity": "critical",
          "detail": "Negative user_value_score (-0.50) is penalizing Total Value (-0.3000) in every auction.",
          "fix_action": "Remove clickbait/low-quality creatives, fix landing page speed, and audit Page CFS."
        }
      ]
    },
    "ecpm_rankings": {
      "ad_id": "ad_profitable_low_rank",
      "ecpm": "22.50",
      "roas": "4.50",
      "target_roas": "3.00",
      "cpa": "18.00",
      "target_cpa": "30.00",
      "profit_guard_active": true,
      "below_average_dimensions": ["quality:BELOW_AVERAGE_35"],
      "passed": true,
      "findings": [
        {
          "code": "LOW_QUALITY_RANKING",
          "severity": "low",
          "detail": "Profit Guard active (ROAS 4.50 >= 3.00 / CPA 18.00 <= 30.00): monitor BELOW_AVERAGE_35 without pausing.",
          "fix_action": "Keep ad running while profitable; prepare fresh creative variations only if CPA/ROAS degrades."
        }
      ]
    },
    "learning_phase": {
      "adset_id": "120254636633510387",
      "learning_status": "LEARNING_LIMITED",
      "conversions_7d": 14,
      "conversions_remaining": 36,
      "min_daily_budget_for_50_7d": "214.29",
      "daily_budget_shortfall": "194.29",
      "passed": false,
      "findings": [
        {
          "code": "LEARNING_PHASE_UNDERPOWERED",
          "severity": "critical",
          "detail": "Ad set 120254636633510387 is LEARNING_LIMITED with 14/50 conversions in 7d (36 short).",
          "fix_action": "Consolidate fragmented ad sets into a single Advantage+ campaign and fund >= 7.15x target CPA/day."
        }
      ]
    },
    "cpm_spike": {
      "adset_id": "120254636633510387",
      "cpm_change_pct": "150.00",
      "ctr_change_pct": "-57.14",
      "cvr_change_pct": "-53.33",
      "frequency_delta": "2.60",
      "auction_overlap_pct": "26.50",
      "root_cause": "mixed_pressure",
      "passed": false,
      "findings": [
        {
          "code": "CPM_SPIKE_CREATIVE_FATIGUE",
          "severity": "critical",
          "detail": "CPM rose 150.00% with fatigue signals (freq=4.20, CTR change=-57.14%, first-time ratio=22.00%).",
          "fix_action": "Rotate in 3-5 net-new Andromeda creative angles/formats and pause fatigued ads."
        },
        {
          "code": "CPM_SPIKE_AUCTION_OVERLAP",
          "severity": "high",
          "detail": "Auction overlap (26.50%) exceeds 20.00% threshold, causing self-bidding CPM inflation.",
          "fix_action": "Consolidate overlapping ad sets into a single Broad + Advantage+ Placements ad set."
        }
      ]
    }
  },
  "priority_fix_plan": [
    "P0 [NEGATIVE_USER_VALUE_PENALTY]: Remove clickbait/low-quality creatives, fix landing page speed, and audit Page CFS.",
    "P0 [LEARNING_PHASE_UNDERPOWERED]: Consolidate fragmented ad sets into a single Advantage+ campaign and fund >= 7.15x target CPA/day.",
    "P0 [CPM_SPIKE_CREATIVE_FATIGUE]: Rotate in 3-5 net-new Andromeda creative angles/formats and pause fatigued ads.",
    "P1 [CPM_SPIKE_AUCTION_OVERLAP]: Consolidate overlapping ad sets into a single Broad + Advantage+ Placements ad set."
  ],
  "hitl_fix_actions": [
    {
      "action_id": "consolidate_adsets_paused",
      "label": "Consolidate 5x$20 -> 1x$100 Broad + Advantage+ (PAUSED)",
      "endpoint": "POST /api/v1/actions/ch3/consolidate-adsets",
      "requires_confirmation": true,
      "default_status": "PAUSED"
    },
    {
      "action_id": "relax_cost_cap_15pct",
      "label": "Relax Cost Cap by +15% (72h Edit Freeze Checked)",
      "endpoint": "POST /api/v1/actions/ch3/adjust-cap",
      "requires_confirmation": true,
      "default_status": "PAUSED"
    }
  ]
}


4. Clean 3-Tier Architecture Plug-In (docs/meta_api_diagnostic_dashboard_spec.md)

Chapter 3 drops directly into the standalone FastAPI Dashboard's modular 3-tier layout without adding any MCP dependency, browser driver, or cross-chapter coupling:

meta-api-diagnostic-dashboard/
├── app/
│   ├── domain/                               # L0 — Pure Pydantic v2 + Decimal (ZERO HTTP, ZERO float)
│   │   ├── chapter1_signal_auditor.py
│   │   ├── chapter2_attribution_auditor.py
│   │   ├── chapter3_auction_auditor.py       # <-- Commit 75db32e (Profit Guard, Overlap, map_v27_learning_status, 0.00 floors)
│   │   └── chapter4_bidding_pacing_auditor.py # <-- Next plug-in slot
│   ├── gateways/                             # L1 — Official Meta Graph API v27.0 ONLY (httpx.Client DI)
│   │   ├── meta_marketing_client.py          # /insights (14d/3d/ad/breakdowns), /adsets (learning_stage_info), Bearer auth, full-jitter retry
│   │   └── preflight_service.py              # Token-scope check (403 #200), $0-spend & <500 imp eligibility
│   ├── api/
│   │   ├── routes/
│   │   │   ├── ch1_signal.py
│   │   │   ├── ch2_attribution.py
│   │   │   ├── ch3_auction.py                # <-- 6 Phase-1 Diagnostic buttons + 3 Phase-2 HITL PAUSED action routes
│   │   │   └── registry.py                   # CHAPTER_DIAGNOSTIC_REGISTRY auto-renders Chapter 3 cards in UI
│   │   └── schemas/
│   │       └── ch3_contracts.py              # Frozen Request/Response + HitlFixAction DTOs
│   └── ui/                                   # Thin Button-Driven Dashboard (React/Next.js or HTMX)
│       └── components/Chapter3Board.tsx      # 6 Diagnostic buttons, Token Banner, Profit Guard badge, HITL Modal
└── tests/
    └── test_ch3_dashboard_routes.py          # Zero-mock httpx.MockTransport + TestClient E2E tests


Registry Plug-In Contract (app/api/routes/registry.py)

Each Chapter 3 button registers declaratively in CHAPTER_DIAGNOSTIC_REGISTRY with {chapter: 3, section: "3.1".."3.5", button_label, route, required_scopes: ["ads_read"], mutation_scopes: ["ads_management"]}. When Chapter 4 (Bidding & Pacing) is added next, dropping chapter4_bidding_pacing_auditor.py + ch4_bidding.py into the registry renders the entire Chapter 4 button row automatically with zero frontend refactoring.