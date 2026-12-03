Outlined audit runbook and initiated auction competition analysis.
Reviewing your auction auditor script functions for the runbook
Google Search
Searching your Drive files for auction auditor scripts alongside developer reference documentation
Google Drive
Google Search
Inspecting your python script to check the auction auditor logic
Google Drive
Google Search
Reviewing your code against the platform documentation
Aligning your runbook thresholds with platform learning stage mappings
Checking your lab configuration for proper token permission scopes
Inspecting your ad account responses for authentication errors and auction metrics
Formatting your ad auction auditor verification payloads
Complete
Gemini said

Here is the strict Chapter 3 1-by-1 Fix & Verify Runbook mapped directly to act_315927032853094 (Ad Set 120254636633510387), chapter3_auction_auditor.py, and the Master Meta Ads Engineering Handbook (Sections 3.1–3.5). We will verify and pass each problem sequentially before unlocking the next.

#	Chapter 3 Problem	Live Ads Manager UI (Cortexa Stealth)	Graph API v27.0 (MetaMarketingApiClient)	Chapter3AuctionAuditor Gate & Negative Trap
1	3.1 Real-Time Auction & Competition	Ad Set 120254636633510387 -> Inspect -> Auction Competition (0% to +20% normal vs. > +20% hot)	GET /act_315927032853094/insights (last_14d vs last_3d: cpm, impressions, reach, frequency, spend) (Insights Fields Reference)	audit_cpm_spike() normal pass (healthy_stable) + hot-market trap (CPM_SPIKE_AUCTION_COMPETITION, high)
2	3.2 Total Value (Bid × eAR + User Value)	Customize Columns preset: CPM, Outbound CTR, Connect Rate (LPV / Outbound Clicks), 3-Sec Video Plays, Purchase CVR	GET /act_315927032853094/insights (outbound_clicks, outbound_clicks_ctr, actions, cpm, spend)	audit_total_value() pass + negative trap (LOW_ESTIMATED_ACTION_RATE, NEGATIVE_USER_VALUE_PENALTY, CRITICAL_CFS_AUCTION_PENALTY)
3	3.3 eCPM & Ad Relevance Diagnostics	Ad-level columns: Quality, Engagement Rate, and Conversion Rate Rankings (>= 500 impressions required) (Meta Diagnostic Rankings)	GET /act_315927032853094/insights?level=ad (quality_ranking, engagement_rate_ranking, conversion_rate_ranking, spend, impressions)	audit_ecpm_rankings() pass + severe-rank trap (LOW_QUALITY_RANKING critical, ECPM_ABOVE_TARGET_CEILING) + ROAS/CPA profit guard
4	3.4 Learning Phase (50 Events / 7d)	Ad Set Inspect -> Learning Phase (>= 70–80% Active spend), Advantage+ Placements & consolidation check	GET /act_315927032853094/adsets (learning_stage_info, daily_budget, bid_strategy, optimization_goal) (AdCampaignLearningStageInfo v27.0)	audit_learning_phase() pass + negative trap (LEARNING_PHASE_UNDERPOWERED, INSUFFICIENT_DAILY_BUDGET_FOR_LEARNING, FREQUENT_LEARNING_RESETS, ADSET_BUDGET_FRAGMENTATION)
5	3.5 5-Step CPM Spike Audit & Full Report	Walk all 5 steps (Competition, Freq 2.5–3.0+ / FTIR <50%, Auction Overlap 20–30%+, Relevance/Comments, Placement & 1:1/4:5/9:16 ratios)	GET /act_315927032853094/insights with breakdowns=publisher_platform,platform_position,country	audit_cpm_spike() (mixed_pressure + creative_fatigue + cvr_or_signal_drop) & full run_audit() end-to-end

Two engine notes we will track as we go: v27.0 learning_stage_info.status returns LEARNING / SUCCESS / FAIL (which must map to LEARNING / ACTIVE / LEARNING_LIMITED for LearningPhaseInput), and EcpmRankingsInput does not yet carry a roas/cpa profit-guard field (we will handle that explicitly in Problem #3).

Problem #1 Pass Gates — Section 3.1: Real-Time Auction & Competition

Submit all three proofs below to pass Problem #1 and unlock Problem #2:

Gate 1A — Ads Manager Inspect UI (Cortexa Stealth on act_315927032853094):

Open Ad Set 120254636633510387 in Ads Manager via Cortexa stealth and trigger Inspect (or inspect the Delivery panel).

Report the exact visible state of the Auction Competition chart (0% to +20% normal vs. > +20% hot market). If Meta honestly displays an empty/ineligible state because the dev ad set has no active spend, report the exact UI message verbatim (no faking).

Gate 1B — Live Graph API v27.0 Baseline Pull (MetaMarketingApiClient):

Query GET [https://graph.facebook.com/v27.0/act_315927032853094/insights](https://graph.facebook.com/v27.0/act_315927032853094/insights) for level=adset with fields=adset_id,adset_name,cpm,impressions,reach,frequency,spend across date_preset=last_14d and date_preset=last_3d (using a System User Token with ads_read if you have minted one).

Paste the raw honest response (rows or exact 403 OAuthException #200 + fbtrace_id if you are still on META_CAPI_TOKEN).

Gate 1C — Chapter3AuctionAuditor.audit_cpm_spike() Dual Proof (Pure Decimal):

Passing Normal-Market Run (0% to +20% competition): baseline_cpm="18.00", current_cpm="19.50" (+8.33%), auction_competition_change_pct="12.00", baseline_frequency_7d="1.5", current_frequency_7d="1.6", baseline_ctr_pct="2.00", current_ctr_pct="1.98", baseline_cvr_pct="3.00", current_cvr_pct="3.02", first_time_impression_ratio_pct="72.00". Must return passed=True, root_cause="healthy_stable", findings=[].

Negative Hot-Market Trap (> +20% competition + CPM spike): baseline_cpm="18.00", current_cpm="24.30" (+35.00%), auction_competition_change_pct="28.00", with healthy frequency (1.8), CTR (1.95%), CVR (2.95%), and FTIR (65.00%). Must return passed=False, root_cause="auction_competition", and finding CPM_SPIKE_AUCTION_COMPETITION (severity="high").

Send over your Problem #1 proofs (1A, 1B, 1C) when ready, and I will grade them strictly before opening Problem #2.

Complete