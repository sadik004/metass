Cortexa Metas — Chapter 3 Product & Feature Manager Spec

API-Only Multi-Store SaaS + Antigravity MCP Architecture (Sections 3.1–3.5)

Author: Product & Feature Manager ("Boro Bhai")

Baseline: Master Meta Ads Engineering Handbook (Chapter 3: 3.1–3.5), chapter3_auction_auditor.py, test_chapter3_auction_auditor.py, Cortexa Metas — Chapter 2 Product & Feature Manager Spec, and commit 75db32e (196 passed in 6.01s, 0 warnings)

Core Product Thesis: Plugging directly into the Chapter 2 "Add Store Like Cart" spine, every Chapter 3 auction diagnosis—Real-Time Competition, Total Value (Bid × eAR + User Value), eCPM & Ad Relevance Diagnostics with ROAS/CPA Profit Guard, 50/7d Learning Phase Consolidation, and the 5-Step CPM Spike Audit—runs 100% via Official Meta Graph API v27.0 + coarse-grained Antigravity MCP tools, with zero fragile Ads Manager UI scraping and zero unsupervised live mutations.

1. Product Vision & Live Lab Reality (Sections 3.1–3.5)

During our live Chapter 3 verification runs on act_315927032853094 (Ad Set 120254636633510387, New Sales Ad), five real operational failure modes surfaced across Meta's Ads Manager UI and Graph API v27.0. This specification turns every one of those lessons into deterministic, fail-closed multi-store SaaS + MCP capabilities.

Operational Pain (Observed Live)

	

Legacy Agency Behavior

	

Cortexa API + MCP Product Behavior




$0-spend draft ads leave Ads Manager Inspect (VC_COUNT: 0) and Ad Relevance Rankings (< 500 impressions) unpopulated (—)

	

Treat empty charts or "UNKNOWN" rankings as errors or silently pass broken accounts

	

Upfront Delivery Eligibility Gate returns explicit INSUFFICIENT_DELIVERY_DATA / MIN_500_IMPRESSIONS_REQUIRED telemetry without faking scores




META_CAPI_TOKEN returns 403 OAuthException #200 on /insights and /adsets

	

Crash mid-audit or retry endlessly on 403

	

Vault enforces meta_system_user_token (ads_read, ads_management) upfront; MetaMarketingApiClient fast-fails 403 with ExternalApiError(fbtrace_id=...)




Profitable ads (4.5x ROAS, $18 CPA vs. $30 target) paused prematurely for BELOW_AVERAGE_35 rankings

	

Blindly kill winners based on vanity platform rankings

	

EcpmRankingsInput ROAS/CPA Profit Guard (commit 75db32e) downgrades profitable BELOW_AVERAGE_35 ads to severity="low" (passed=True)




v27.0 learning_stage_info.status returns SUCCESS / FAIL / LEARNING instead of UI labels

	

Deserialization crashes when wiring live /adsets to L0 auditors

	

map_v27_learning_status() deterministically normalizes SUCCESS -> ACTIVE, FAIL -> LEARNING_LIMITED, LEARNING -> LEARNING (AdCampaignLearningStageInfo v27.0)




Fragmented 5x$20 ad sets + frequent edits trap accounts in LEARNING_LIMITED and drive 20–30%+ Auction Overlap

	

Edit budgets daily by +50% and launch overlapping ad sets

	

Automated audit_learning_phase() + CpmSpikeInput.auction_overlap_pct (>= 20% -> CPM_SPIKE_AUCTION_OVERLAP) paired with HITL PAUSED consolidation Saga

2. Multi-Store Onboarding Hooks & Delivery Eligibility Gates

Chapter 3 requires zero new onboarding forms—it reuses the Chapter 2 StoreProfile, MetaAssetBinding, and 5-slot KMS CredentialVaultRecord spine, adding three lightweight store-level calibration fields and a non-mutating Delivery Eligibility Preflight:

2.1 Store-Level Chapter 3 Calibration Fields (StoreAuctionPolicy)

Field

	

Type & Default

	

Purpose




target_cpa

	

Decimal (required, > 0)

	

Computes minimum daily learning budget ((50 / 7) × target_cpa ≈ 7.14× and ideal 10× CPA) and feeds the ROAS/CPA profit guard




target_roas

	

Decimal | None (> 0)

	

Enables the EcpmRankingsInput ROAS profit guard so profitable BELOW_AVERAGE_35 ads are never flagged to pause




target_max_ecpm

	

Decimal | None (> 0)

	

Account-specific eCPM ceiling for ECPM_ABOVE_TARGET_CEILING (high)




cpm_spike_threshold_pct

	

Decimal = Decimal("15.00")

	

Configurable 3-day rolling vs. 14-day baseline CPM trigger (15.00% strict engine default; 25.00%–30.00% agency standard)




min_active_spend_share_pct

	

Decimal = Decimal("70.00")

	

Account-level Learning Phase health floor (>= 70–80% of spend in ACTIVE ad sets)

2.2 Delivery Eligibility Preflight (Honest Zero-Spend & < 500 Impression Handling)

Before invoking Chapter3AuctionAuditor, the L1 gateway evaluates live v27.0 eligibility per store:

Token Scope Gate: Confirms meta_system_user_token holds ads_read (for Phase 1 reads) and ads_management (for Phase 2 mutations). If only meta_capi_dataset_token is present, the store stays in DEGRADED_READONLY and surfaces the exact 403 #200 + fbtrace_id instead of crashing.

Active Delivery Gate: Checks adset.status == "ACTIVE" and impressions > 0. Draft or $0-spend ad sets (such as 120254636633510387 in In draft) return telemetry_state="NO_ACTIVE_DELIVERY" because learning_stage_info is only returned for active ad sets (AdCampaignLearningStageInfo v27.0).

Relevance Ranking Impression Floor: Ads with < 500 impressions in the last 35 days return "UNKNOWN" for quality_ranking, engagement_rate_ranking, and conversion_rate_ranking (Meta Ad Diagnostic Rankings Guide). The auditor treats "UNKNOWN" cleanly without triggering false-positive below-average penalties.

3. Chapter 3 Feature Modules (3.1–3.5): REST API + Antigravity MCP Surface

Every Chapter 3 pillar exposes both a multi-store REST endpoint (parameterized by store_id) and a coarse-grained Antigravity MCP tool. Phase 1 tools are strictly read-only; Phase 2 mutations require an explicit HITL approval_token, default to status="PAUSED", and execute compensating Saga rollback on partial failure.

3.1 Module Matrix (Sections 3.1–3.5)

Module

	

REST Endpoint

	

Antigravity MCP Tool

	

Live v27.0 Graph API Pull

	

Structured Output & Fail-Closed Gate




3.1 Real-Time Auction & Competition

	

POST /v1/stores/{id}/ch3/auction-competition

	

metas_ch3_audit_competition

	

GET /v27.0/{act_id}/insights (last_14d vs last_3d: cpm, impressions, reach, frequency, spend) (Insights Fields Reference)

	

Compares 3-day rolling CPM against 14-day baseline and auction competition (0% to +20% normal vs. > +20% hot market); fails closed on CPM_SPIKE_AUCTION_COMPETITION (high)




3.2 Total Value (Bid × eAR + User Value)

	

POST /v1/stores/{id}/ch3/total-value-audit

	

metas_ch3_audit_total_value

	

GET /v27.0/{act_id}/insights (cpm, outbound_clicks, outbound_clicks_ctr, actions for LPV / 3-sec plays / purchases)

	

Computes bid_x_ear, total_value, implied_ecpm (Decimal("0.00") floor), Connect Rate (LPV / Outbound Clicks), and benchmark_gap; fails closed on NEGATIVE_USER_VALUE_PENALTY (critical), CRITICAL_CFS_AUCTION_PENALTY (critical, < 2.00), LOW_ESTIMATED_ACTION_RATE (high, < 0.0100), or capped LOSING_AUCTION_TOTAL_VALUE (high)




3.3 eCPM & Ad Relevance Diagnostics + Profit Guard

	

POST /v1/stores/{id}/ch3/ecpm-rankings-audit

	

metas_ch3_audit_ecpm_rankings

	

GET /v27.0/{act_id}/insights?level=ad (quality_ranking, engagement_rate_ranking, conversion_rate_ranking, spend, impressions, purchase_roas, cost_per_action_type)

	

Evaluates ad-level eCPM and all 3 rankings (>= 500 impressions); enforces ROAS/CPA Profit Guard so profitable BELOW_AVERAGE_35 ads stay passed=True (severity="low"), while unprofitable severe ranks (BELOW_AVERAGE_20/10) or eCPM ceiling breaches fail closed




3.4 Learning Phase (50/7d) & Consolidation

	

POST /v1/stores/{id}/ch3/learning-phase-audit & POST /v1/stores/{id}/ch3/learning/consolidate

	

metas_ch3_audit_learning_phase & metas_ch3_consolidate_adsets

	

GET /v27.0/{act_id}/adsets (daily_budget, bid_strategy, optimization_goal, learning_stage_info)

	

Normalizes v27.0 status via map_v27_learning_status(), computes min_daily_budget_for_50_7d = (50/7) × target_cpa and daily_budget_shortfall (Decimal("0.00") floor); fails closed on LEARNING_PHASE_UNDERPOWERED (critical), INSUFFICIENT_DAILY_BUDGET_FOR_LEARNING (high), FREQUENT_LEARNING_RESETS (high, > 1 edit/7d), and ADSET_BUDGET_FRAGMENTATION (high, > 3 ad sets) (Learning Phase Guide)




3.5 5-Step CPM Spike Audit & Full run_audit()

	

POST /v1/stores/{id}/ch3/cpm-spike-audit & POST /v1/stores/{id}/ch3/run-audit

	

metas_ch3_audit_cpm_spike & metas_ch3_run_full_audit

	

GET /v27.0/{act_id}/insights with breakdowns=publisher_platform,platform_position,country

	

Executes all 5 diagnostic steps (Competition, Frequency >= 3.0 / CTR -20% / FTIR < 30–50%, Auction Overlap >= 20% -> CPM_SPIKE_AUCTION_OVERLAP, Relevance/CVR drop -20%, Placement & 1:1/4:5/9:16 ratios); classifies root cause (healthy_stable, creative_fatigue, auction_competition, cvr_or_signal_drop, mixed_pressure, unattributed) and outputs P0 -> P1 -> P2 priority_fix_plan

3.2 Coarse-Grained MCP Request / Response Contract (metas_ch3_run_full_audit)
{
  "tool": "metas_ch3_run_full_audit",
  "arguments": {
    "store_id": "01938c1a-7b2e-7000-8a11-4f9b0c2e9d01",
    "date_preset_baseline": "last_14d",
    "date_preset_rolling": "last_3d",
    "include_placement_breakdown": true
  },
  "response": {
    "ok": true,
    "store_id": "01938c1a-7b2e-7000-8a11-4f9b0c2e9d01",
    "ad_account_id": "act_315927032853094",
    "telemetry_state": "ACTIVE_TELEMETRY",
    "overall_passed": false,
    "root_cause": "mixed_pressure",
    "priority_fix_plan": [
      "P0 [CPM_SPIKE_CREATIVE_FATIGUE]: Rotate in 3-5 net-new Andromeda creative angles/formats and pause fatigued ads.",
      "P0 [LEARNING_PHASE_UNDERPOWERED]: Consolidate fragmented ad sets into a single Advantage+ campaign and fund >= 7.15x target CPA/day.",
      "P1 [CPM_SPIKE_AUCTION_OVERLAP]: Merge overlapping ad sets (>20% overlap) into Broad + Advantage+ Placements."
    ]
  }
}


4. Phase 2 HITL PAUSED Mutation Contract & Learning-Freeze Protection

Every Chapter 3 remediation write—such as consolidating five $20/day ad sets into one $100/day Broad + Advantage+ Placements ad set, relaxing a starved Cost Cap by 10%–15%, or rotating fatigued ads—must clear the 5-Gate Fail-Closed Verifier:

Gate 1 (Scope & Tenant Auth): Verifies meta_system_user_token holds ads_management and belongs strictly to store_id.

Gate 2 (Significant-Edit Freeze Guard): Checks learning_stage_info.last_sig_edit_ts and rejects any budget mutation exceeding ±20% within a 72-hour rolling window unless explicitly overridden as a consolidation event—preventing accidental FREQUENT_LEARNING_RESETS.

Gate 3 (ROAS/CPA Profit Guard): Blocks any automated PAUSE recommendation targeting an ad whose observed roas >= target_roas or cpa <= target_cpa purely because of BELOW_AVERAGE_35 rankings.

Gate 4 (HITL Approval Token): Requires a short-lived signed approval_token generated after the user previews the exact diff (old ad sets -> consolidated PAUSED ad set, budget math, and expected learning exit days).

Gate 5 (Hardcoded PAUSED + Compensating Saga Rollback): Newly created consolidated campaigns, ad sets, and creative rotations are always provisioned with status="PAUSED". If any API step fails with a non-retryable 4xx, the Saga orchestrator reverts/deletes partial objects so zero orphaned ad sets or double-spend states remain.

5. Production Guardrails Shipped in Commit 75db32e

All four engine gaps discovered during our Chapter 3 live lab runbook are now enforced in chapter3_auction_auditor.py (196 passed in 6.01s, 0 warnings):

Real Defect / Gap Observed

	

Root Cause

	

Enforced Production Guardrail (Commit 75db32e)




implied_ecpm and daily_budget_shortfall serialized as "0" instead of "0.00"

	

max(_ZERO, _q2(...)) used Decimal("0") instead of quantized Decimal("0.00")

	

Normalized zero floors to Decimal("0.00") across audit_total_value() and audit_learning_phase() for deterministic currency formatting




Profitable BELOW_AVERAGE_35 ads falsely failed audit_ecpm_rankings()

	

EcpmRankingsInput lacked profitability context (roas/cpa)

	

Added optional roas, target_roas, cpa, target_cpa profit guard: when an ad meets target ROAS/CPA, BELOW_AVERAGE_35 downgrades to severity="low" and keeps passed=True




v27.0 learning_stage_info.status (SUCCESS/FAIL) mismatched LearningStatus (ACTIVE/LEARNING_LIMITED)

	

Meta Graph API enum names differ from Ads Manager UI strings

	

Added map_v27_learning_status() deterministic mapper (SUCCESS -> ACTIVE, FAIL -> LEARNING_LIMITED, LEARNING -> LEARNING)




Step 3 of Handbook 3.5 (Auction Overlap 20–30%+) had no structured input field

	

CpmSpikeInput tracked competition, frequency, CTR, CVR, and FTIR but omitted overlap

	

Added optional auction_overlap_pct: Decimal | None on CpmSpikeInput, raising CPM_SPIKE_AUCTION_OVERLAP when >= 20.00%

6. Clean 3-Tier Architecture & Roadmap to Chapter 4+

Layer

	

Responsibility

	

Concrete Modules

	

Strict Invariants




L0 — Pure Domain & Auditors

	

Frozen Pydantic v2 DTOs, pure Decimal math, deterministic auction/learning/CPM auditors, profit guard

	

chapter3_auction_auditor.py, chapter4_bidding_pacing_auditor.py

	

Zero HTTP, zero float math, zero time.sleep, zero except: pass, Decimal("0.00") currency quantization




L1 — Live API Gateways & Vault

	

httpx.Client DI clients for v27.0 /insights (including breakdowns=publisher_platform,platform_position,country) and /adsets (learning_stage_info), plus KMS token vault

	

chapter2_live_clients.py (MetaMarketingApiClient), StoreVaultService

	

Bearer auth headers only, integer full-jitter retry on 429/5xx/Meta-400, fast-fail 403 with ExternalApiError(fbtrace_id=...), seen_cursors + max_pages pagination guard




L2 — SaaS REST API & Antigravity MCP Surface

	

Multi-tenant FastAPI routers, 15-minute CPM spike alert workers, and coarse-grained Antigravity MCP tools

	

ch3_auction_router.py, meta_hospital_tools.py

	

Tenant-scoped store_id, Delivery Eligibility Preflight, 5-Gate HITL PAUSED verifier + Saga rollback

Next Integration (Chapter 4 — Bidding & Pacing): Chapter 4 (Chapter4BiddingPacingAuditor) reuses the exact same MetaMarketingApiClient /adsets (bid_strategy, bid_amount, roas_average_floor, daily_budget) and /insights (spend, cost_per_action_type, purchase_roas) endpoints—adding Bid Strategy selection (Highest Volume vs. Cost Per Result Goal vs. Bid Cap vs. ROAS Goal), Budget Pacing / Underspend diagnosis, and Break-Even CPA/ROAS Bid Floor enforcement.