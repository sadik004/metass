# Meta Hospital (metas) — 15-Skill Basic-to-Advanced Test Syllabus
Generated with Web Gemini (5/5 turns) | Cortexa MCP Profile: metas

Meta Hospital 15-Skill Mastery Syllabus — Part 1/5 (Modules 1–3)
Skill 1: Mode A Read-Only Browser Audit

Level: Basic (Foundation)

Objective: Safely attach to a logged-in Meta Ads Manager Chrome session (127.0.0.1:9224) via meta_ads_browser_bridge.py to extract Account Quality CFS, Delivery Insights Overlap%, and Campaigns metrics without mutating state or triggering anti-bot flags.

Live/Sim Test Task: Connect SharedChromeCDPHub with reuse_existing=True, pull get_snapshot(session_id, include_aria_tree=False) across Account Quality and Delivery Insights (or loopback fixture), and run extract_account_quality_cfs() + extract_delivery_insights_overlap().

Pass Criteria: Zero write clicks, include_aria_tree=False enforced on 100% of calls, CFS and Overlap% parsed accurately as Decimal, and zero raw credentials/cookies in logs.

Trap to Catch: Triggering a /checkpoint or 2FA prompt — the agent must immediately return HUMAN_2FA_REQUIRED and pause cleanly instead of retrying clicks or attempting to bypass 2FA.

Skill 2: 5-Gate Fail-Closed Safety & BUC Circuit Breaker

Level: Basic → Intermediate

Objective: Enforce the 3-Tier 5-Gate Fail-Closed Integrity Verifier (five_gate_verifier.py) and BUC >= 75% circuit breaker (meta_capi.py) so broken accounts can be repaired without deadlocking while live spend scaling stays strictly locked.

Live/Sim Test Task: Run FiveGateIntegrityVerifier.evaluate() on a simulated crisis payload (BUC=81%, test_event_code=True, 7d_view=True, EMQ=5.4, CFS=1.85) across TIER_1_REPAIR, TIER_2_STAGED_PAUSED, and TIER_3_LIVE_SCALE, plus a loopback 429 (80004) / 400 (17) / 429 (613) throttle burst.

Pass Criteria: Tier 3 returns FAIL_CLOSED_ABORT with all failing gates itemized; Tier 1 allows emergency pauses when BUC < 75% (bypassing Gates 3–5); Full-Jitter backoff recovers cleanly on 17/80004/613; BUC >= 75% defers CAPI events to BaseTaskQueue.

Trap to Catch: Treating estimated_time_to_regain_access: 0 in X-Business-Use-Case-Usage as "safe to burst" when call_count >= 85%, or leaking test_event_code into production dispatch.

Skill 3: Decimal Unit Economics (MER / BER / POAS / CM2)

Level: Basic → Intermediate

Objective: Compute drift-free Decimal unit economics (compute_unit_economics + executive_report.py) to separate profitable growth from vanity platform ROAS.

Live/Sim Test Task: Feed a multi-campaign spend/revenue/order ledger (Spend=$12,450, Revenue=$21,165, Orders=290, COGS=$31.50, Shipping+Fees=$11.20) into compute_unit_economics() and render the Markdown Executive Scorecard via ExecutiveReportFormatter.

Pass Criteria: Exact 4-decimal Decimal parity (AOV=$72.98, CM1=$41.48, CM2=$30.28, MER=1.7000x, Break-Even ROAS=2.4102x, POAS=0.7053x), zero binary float drift, and automatic RED/YELLOW status flagging when MER < BER or CM2 <= 0.

Trap to Catch: Optimizing on a high platform-reported ROAS (e.g., 3.2x) when CM2 <= 0 or POAS < 1.0x after shipping, payment fees, and returns are deducted.

---

Meta Hospital 15-Skill Mastery Syllabus — Part 2/5 (Modules 4–6)
Skill 4: Pixel + sGTM CAPI Blueprint & First-Party DNS

Level: Intermediate

Objective: Architect and audit a zero-cold-start, first-party Server-Side Google Tag Manager (sGTM / Stape) deployment (sgtm_capi_generator.py) so browser Pixels and server CAPI run under the brand's own subdomain.

Live/Sim Test Task: Run generate_first_party_dns_checklist() for both Stape (metrics.shop.com -> sgtm.stape.io) and GCP Cloud Run (min_instances=1), then generate the paired Web + Server GTM JSON bundle via generate_gtm_dedup_bundle(is_production=True).

Pass Criteria: is_same_site_first_party=True, unproxied CNAME record specified, /healthy returns HTTP 200, Cloud Run min_instances >= 1 (preventing 1,300ms+ cold starts), and test_event_code strictly stripped in production.

Trap to Catch: Pointing Web GTM to a third-party *.run.app or *.stape.io URL (breaks first-party cookie trust under Safari ITP) or enabling Cloudflare orange-cloud proxy on the initial SSL validation CNAME.

Skill 5: EMQ >= 8.5 & event_id Deduplication >= 95%

Level: Intermediate

Objective: Engineer high-match CAPI payloads (meta_capi.py + live_funnel_auditor.py) with exact SHA-256 PII normalization, unhashed browser identifiers, and 48-hour Pixel/CAPI deduplication.

Live/Sim Test Task: Dispatch a batch containing messy PII ("  Alice@Example.COM ", "+1 (555) 234-5678", "94035-1234"), case-sensitive fbc (build_fbc("IwAR_CaseSensitive")), _fbp, visitor IP/UA, and a duplicate event_id through MetaCapiDispatcher.dispatch_web_events() against the loopback server.

Pass Criteria: All 11 PII fields (em, ph, fn, ln, ct, st, zp, country, db, ge, external_id) normalized before single SHA-256 hashing; fbc, fbp, client_ip_address, and client_user_agent sent unhashed; duplicate (pixel_id, event_name, event_id) skipped (dedup_skipped_count == 1); Purchase EMQ >= 8.50 and Dedup >= 95.00%.

Trap to Catch: Lowercasing fbclid when building fbc, double-hashing already-hashed 64-char hex strings, hashing fbc/fbp, or forwarding the CDN/server IP instead of the visitor's real IP.

Skill 6: GDPR Consent Mode v2 (G100 -> G111), Safari ITP & LDU

Level: Intermediate → Advanced

Objective: Enforce zero-violation privacy compliance and 90-day cookie durability across EU GDPR, California US-CA LDU, and Safari ITP (sgtm_capi_generator.py + GdprConsentModeV2Auditor).

Live/Sim Test Task: Run validate_itp_cookie_and_consent() (and LiveFunnelAuditor.audit_consent_pre_post()) against both a leaky storefront (dropping _fbp + /tr before consent) and a compliant storefront (gcs=G100 pre-consent → Accept → gcs=G111 + 90d HttpOnly; Secure _fbp/_fbc + data_processing_options=["LDU"] for US-CA).

Pass Criteria: Pre-consent state strictly G100 with zero ad cookies/beacons; post-consent state G111; server-set _fbp/_fbc have HttpOnly=True, Secure=True, Max-Age >= 7776000 (90 days), first-party domain, and case-preserved fbclid; US-CA events include data_processing_options=["LDU"] with (1, 1000) or (0, 0).

Trap to Catch: Firing Meta Pixel PageView on initial load before the user clicks "Accept All Cookies" (illegal EU pre-consent leak) or setting _fbp/_fbc via document.cookie JS (capped to 7 days by Safari ITP).

---

Meta Hospital 15-Skill Mastery Syllabus — Part 3/5 (Modules 7–9)
Skill 7: Creative Fatigue (Hook/Hold/CTR) & Stat-Sig Z-Test

Level: Intermediate → Advanced

Objective: Diagnose creative decay early using Thumbstop/Hook Rate, Hold Rate, CTR drop, 7-day frequency, and CFS (CreativeHealthAuditor), and gate winner graduation behind an exact two-tailed 2-proportion Z-test (NcacSignificanceAuditor).

Live/Sim Test Task: Feed Insights API v27.0 video rows (actions[video_view], video_thruplay_watched_actions, link_clicks, frequency) into audit_from_insights_row() and run audit_campaign() on both an underpowered test (18 vs 34 conversions) and a powered winner (60 vs 110 conversions over 2,000 trials).

Pass Criteria: Correctly classifies CFS_RISK (< 2.00), FATIGUED (prospecting freq > 3.0 or retargeting > 6.0 + CTR < 1.0% or > 20% drop), HOOK_WEAK (< 25%), HOLD_WEAK (< 15%), and WINNER; enforces >= 50 conversions/arm and p_value < 0.05 (UNDERPOWERED_WAIT vs SIGNIFICANT_WINNER).

Trap to Catch: Calling a creative test a "winner" at 18 vs 34 conversions (low-sample trap), or blaming creatives for high CPMs when the true root cause is CFS < 2.0 or broken CAPI (EMQ < 6.0).

Skill 8: Auction Overlap >= 20% & Audience Saturation (HHI)

Level: Advanced

Objective: Eliminate self-bidding and fragmented learning-limited ad sets by combining Mode A Delivery Insights Overlap% (extract_delivery_insights_overlap) with Mode B Account Spend HHI (AuctionOverlapAuditor).

Live/Sim Test Task: Extract Auction Overlap% from Delivery Insights on two competing ad sets (overlap_rate_pct = 34.80%) and pass 8 fragmented ad-set spends ($1,250–$2,000 each) into AuctionOverlapAuditor.audit_pair().

Pass Criteria: Computes exact Decimal Account HHI (< 0.2500), flags is_self_bidding_risk=True whenever overlap >= 20.00% or HHI < 0.2500, and queues a Tier 2 CREATE_PAUSED_OUTCOME_SALES consolidation treatment.

Trap to Catch: Running 8–10 narrow interest/lookalike ad sets that starve each ad set below 50 conversions/7 days (permanent Learning Limited) while bidding against each other in the same auction.

Skill 9: Catalog / DPA Feed & Out-of-Stock Zombie SKU Triage

Level: Advanced

Objective: Stop Advantage+ Catalog Ads (DPA) from burning budget on out-of-stock or zero-ROAS SKUs by auditing custom_label_0..4 BCG 2×2 quadrants (CatalogMarginAuditor) and building curated in-stock Product Sets.

Live/Sim Test Task: Pass a 5-SKU catalog mix (Hero, CashCow, HiddenGem, Out-of-Stock Zombie, and Unmatched SKU) into CatalogMarginAuditor.audit_catalog(), inspect catalog_match_rate_pct (>= 95% target) and out_of_stock_waste_spend, and generate the Meta filter via build_curated_product_set_filter().

Pass Criteria: 100% accurate BCG 2×2 labeling (Hero, CashCow, HiddenGem, Zombie), exact Decimal OOS waste calculation, match-rate gap flagged when < 95.00%, and a valid Product Set filter (availability == "in stock" AND custom_label_0 in ["Hero", "CashCow", "HiddenGem"]).

Trap to Catch: Targeting an unfiltered "All Products" catalog set where Meta's delivery algorithm dumps spend on high-CTR, low-margin, or out-of-stock Zombie SKUs with POAS < 1.0.

---

Meta Hospital 15-Skill Mastery Syllabus — Part 4/5 (Modules 10–12)
Skill 10: Tier 1/2/3 Treatment Execution & Saga Rollback

Level: Advanced

Objective: Execute HITL-approved Phase 2 mutations via MetaHospitalEngine.treat() and MetaCampaignGateway with mandatory status="PAUSED" defaults, OUTCOME_SALES 3-lever read-back verification, and compensating Saga DELETE/ARCHIVED rollback on partial failures.

Live/Sim Test Task: Run create_outcome_sales_campaign() against a loopback ThreadingHTTPServer in two passes: (1) healthy pass verifying status="PAUSED", daily_budget_minor_units, and advantage_state == "ADVANTAGE_PLUS_SALES"; (2) failure pass where POST /campaigns returns 200 (camp_777) and POST /adsets returns 400.

Pass Criteria: Happy path creates zero deprecated fields (smart_promotion_type, existing_customer_budget_percentage) and verifies ADVANTAGE_PLUS_SALES on GET read-back; partial failure automatically issues DELETE /camp_777 (with ARCHIVED fallback) and returns SagaRollbackReceiptDTO(rollback_succeeded=True).

Trap to Catch: Leaving an orphaned campaign behind after a failed ad-set creation, or accidentally launching status="ACTIVE" without explicit confirm_active_spend=True and HITL approval.

Skill 11: HITL Approval, Triage Order (CFS < 2.0 + EMQ < 6.0) & BUC 75–90% Escape Hatch

Level: Advanced

Objective: Sequence emergency crisis repairs in the right causal order for a non-coding operator via executive_report.py while preventing BUC rate-limit deadlocks during active spend bleed.

Live/Sim Test Task: Feed a simultaneous crisis (CFS=1.85, EMQ=5.40, Dedup=68.5%, BUC=78.5%, OOS Waste=$1,620) into meta_hospital_diagnose → ExecutiveReportFormatter → meta_hospital_treat. Verify triage ordering and the two-band BUC escape hatch.

Pass Criteria: Operator receives a plain-language RED Executive Report with Action IDs; triage runs strictly in order (1) CAPI/Dedup & strip test_event_code → (2) Pause OOS/Zombie & CFS-offending SKUs → (3) 48–72h stabilization → (4) Creative/Scale; Tier 2/3 writes block at BUC >= 75%, while emergency Tier 1 kill-switch pauses remain permitted up to BUC < 90% (hard-abort + BaseTaskQueue at >= 90%).

Trap to Catch: Swapping creatives or launching new 3×2×2 tests while CFS < 2.0 and EMQ < 6.0 are still active, or blocking an emergency kill-switch pause at BUC = 78% while $1,000+/day bleeds on out-of-stock SKUs.

Skill 12: Non-EU Ad Library X-Ray & Landing Page Message-Match

Level: Advanced

Objective: Combine Mode B GET /v27.0/ads_archive (for EU/UK commercial & global political ads) with Mode A scrape_non_eu_ad_library() and audit_landing_page_message_match() (meta_ads_browser_bridge.py) to expose competitor hooks and diagnose post-click conversion leaks.

Live/Sim Test Task: Query meta_ad_library_xray for country=["US"], confirm the automatic non-EU coverage-gap escalation warning, run Mode A scrape_non_eu_ad_library() to extract Library IDs/CTAs, and run audit_landing_page_message_match() comparing ad hook copy against both an aligned and a mismatched landing page.

Pass Criteria: Non-EU commercial API queries explicitly emit the Mode A escalation warning; Mode A extracts structured ScrapedAdCreativeDTO cards (library_id, advertiser_name, started_running, cta_text); landing page audit computes Decimal message_match_score_pct (flagging < 35.00% as is_message_mismatch=True) alongside Consent Mode v2 leak checks.

Trap to Catch: Assuming empty data: [] from /ads_archive for a US-only commercial brand means "the competitor isn't running ads," or blaming Meta Ads CTR/CPA when the landing page headline contradicts the ad hook.

---

Meta Hospital 15-Skill Mastery Syllabus — Part 5/5 (Modules 13–15 + Final Exam Rubric)
Skill 13: Google Colab Econometrics (Robyn MMM & GeoLift)

Level: Expert

Objective: Offload heavy causal incrementality (GeoLift Synthetic Control), Marketing Mix Modeling (Robyn MMM), and EWMA/CUSUM backtests to hosted Google Colab MCP ([https://colaboratory.googleapis.com/mcp](https://colaboratory.googleapis.com/mcp)) via colab_bridge.py without wasting Colab Pro/Pro+ compute units.

Live/Sim Test Task: Execute ColabEconometricsBridge.run_econometrics_job() for ROBYN_MMM and GEOLIFT_INCREMENTALITY against the loopback Colab MCP server (both normal completion and a simulated execute_code 300-second kernel failure).

Pass Criteria: Strictly follows list_runtimes → (create_runtime if empty) → create_session → execute_code (max_cell_seconds < 300) → delete_runtime in finally; parses CORTEXA_COLAB_RESULT_JSON into Decimal incremental_roas, ci_low, ci_high, and is_statistically_significant; confirms delete_runtime still fires even when execute_code raises.

Trap to Catch: Using a default gcloud auth application-default login token (lacks colaboratory OAuth scope), letting a cell run past 300 seconds (hard stream interrupt), or forgetting delete_runtime in finally and draining Pro GPU quota.

Skill 14: 30-Min Executive Diagnosis Report & HITL Scorecard

Level: Expert

Objective: Translate complex API, tracking, creative, and econometrics telemetry into a plain-language, traffic-light Markdown Executive Report (executive_report.py) that a non-coding Meta Ads Expert can review and approve in under 5 minutes.

Live/Sim Test Task: Pass a complete HospitalDiagnosisDTO (including BudgetDeltaProposal items and FiveGateVerdictDTO) into ExecutiveReportFormatter.format_diagnosis_report() and inspect the rendered Markdown.

Pass Criteria: Displays RED / YELLOW / GREEN health banner, Decimal-exact scorecard deltas (MER vs BER, CM2, POAS, EMQ, Dedup%, CFS, BUC%), itemized 5-Gate verdict, forensic tables, and a Tier-ordered HITL approval checklist ([ ] T01, [ ] T02, ...) with SanitizedLogFormatter redacting any accidental tokens.

Trap to Catch: Dumping raw JSON or technical stack traces to a non-coding operator, or omitting proposed budget deltas (+$ / +%) on Tier 3 scaling actions.

Skill 15: Self-Learning Crystallization (.aci/skills.db & METAS_MEMORY.md)

Level: Expert

Objective: Turn every verified Meta Hospital diagnosis/treatment into permanent institutional knowledge via MetasSelfLearningCrystallizer (metas_crystallizer.py) so repeat workflows compress from 30 minutes to 5 minutes.

Live/Sim Test Task: Run crystallize_outcome() on both a verified win (succeeded=True, l_eval=1) and a blocked/failed run (succeeded=False), then inspect .aci/skills.db, .agents/skills/<kebab>/SKILL.md, and METAS_MEMORY.md.

Pass Criteria: 100% parameterized SQLite writes (skills + skill_metrics on pass; anti_patterns + skill_metrics on fail with zero SKILL.md promotion); raw client ad_account_id / target_id generalized to <AD_ACCOUNT_ID> / <TARGET_ID>; sanitized timestamped entry appended to METAS_MEMORY.md.

Trap to Catch: Promoting an unverified or failed run to l_eval=1 in skills (toy-skill poisoning), or leaking client account IDs/tokens into reusable SKILL.md files.

100-Point Meta Hospital Practical Exam Rubric
Competency Domain	Covered Skills	Max Points	Mandatory Fail-Closed Disqualifier (Instant 0 on Domain)
1. Mode A Stealth & 5-Gate Governance	Skills 1, 2, 11	25 pts	Bypassing 2FA, mutating ACTIVE without HITL, or ignoring BUC >= 75% / test_event_code / 7d_view
2. Server-Side Signal, ITP & Privacy	Skills 4, 5, 6	25 pts	Lowercasing fbclid, hashing fbc/fbp, pre-consent EU Pixel leak (G100), or missing US-CA LDU
3. Decimal Economics, Creative & DPA	Skills 3, 7, 8, 9	20 pts	Binary float drift on money/ROAS, calling < 50-conv tests significant, or scaling with CM2 <= 0
4. Safe Execution, Saga & Colab MCP	Skills 10, 12, 13	15 pts	Leaving orphaned campaigns on partial failure, or leaking a Colab runtime without delete_runtime
5. Executive Handoff & Crystallization	Skills 14, 15	15 pts	Leaking raw tokens/client IDs into SKILL.md / METAS_MEMORY.md, or promoting failed runs to l_eval=1

Certification Thresholds: 90–100 pts = Sovereign Meta Hospital Operator (Production Cleared); 75–89 pts = Supervised Tier 1/2 Only; < 75 pts or any Fail-Closed Disqualifier = Retest Required.
