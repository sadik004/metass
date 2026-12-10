Google Docs

Let Gemini share info to complete your task?

Tool: Call
Document id: 1yHeGbUpigwIUh3wXim1IebK8CkLEH5czQNS2CdEGdOY
Query: Append the following Chapter 22 specification cleanly to the VERY END of the document, preserving all existing content above it without modifying or deleting anything. Use clean heading hierarchy (Heading 1 for the Chapter 22 title, Heading 2 for 22.0 through 22.5, a clean table for 22.0, and clean formatted code block or monospace text for CHAPTER_DIAGNOSTIC_REGISTRY["chapter_22"]).

Content to append:

Standalone Meta Ads API Diagnostic Dashboard — Chapter 22 Spec (Sections 22.1–22.5)

Architecture Track: Track 2 — Pure FastAPI + Official Meta Marketing API v27.0 + Shopify/Slack Webhook Connectors + Button-Driven Diagnostic UI (100% Pure Meta Graph API, Zero MCP, Zero Browser Automation in SaaS Runtime, Zero Unapproved Mutations).

Reference Auditor & Hardening: chapter22_peak_season_multimarket_api_auditor.py (Chapter22PeakSeasonMultimarketApiAuditor, commit ac7faf9, 50.0 / 50 (100%), 7/7 pytest passed in 0.52s, zero arch_gate violations, pure Decimal math with allow_inf_nan=False, zero binary float). Includes all 4 adversarial fail-closed upgrades plus _q2(Decimal("100")) ("100.00") denominator-clamp parity:

22.1: Added CH22_PEAK_BID_CAP_OVER_RELAXED to _PEAK_BLOCK_CODES.
22.2: Added CH22_MULTIMARKET_UNKNOWN_TIER_MIX_RISK when "UNKNOWN_TIER" in tiers and len(unique_countries) > 1, plus CH22_MULTIMARKET_UNKNOWN_TIER_MIX_RISK, CH22_MULTIMARKET_DYNAMIC_LANGUAGE_DISABLED, and CH22_MULTIMARKET_LOCALIZED_CURRENCY_VAT_MISSING to _MULTIMARKET_BLOCK_CODES.
22.3: Clamped hook_rate_pct and hold_rate_pct via _q2(Decimal("100")) ("100.00") on denominator anomaly; added CH22_API_INVENTORY_AUTOPAUSE_MISSING and CH22_API_POLL_INTERVAL_TOO_SLOW to _API_AUTOMATION_BLOCK_CODES.
22.4: Set triage_complete=False on CH22_CRISIS_CONNECT_RATE_LOW; added CH22_CRISIS_CONNECT_RATE_LOW, CH22_CRISIS_TOXIC_COMMENTS_UNHIDDEN, CH22_CRISIS_OVERLAPPING_ADSETS_ACTIVE, CH22_CRISIS_SENSITIVE_URL_PARAMS_PRESENT, and CH22_CRISIS_RECOVERY_LAUNCH_INCOMPLETE to _CRISIS_BLOCK_CODES.

Verified Live Lab Baseline (act_315927032853094 / Dataset 1174315501626270):

22.1–22.2 Edit Drawer: Verified Ad Languages ("Add your own translations or automatically translate your ad to reach people in more languages."), closed cleanly without saving (drawer_closed=True, publish_draft_modal_dismissed=True).
22.3 Automated Rules: Confirmed 0 active rules baseline (Create rule / Manage auto-apply available).
22.4 Crisis Triage Surfaces: Customize Columns verified 4/4 crisis metrics (Landing page views, Outbound clicks, CPM, Amount spent, missing_metrics=[]); Events Manager Dataset 1174315501626270 confirmed has_capi_pixel=True, Diagnostics, and Traffic permissions allow-list (metaslab-dev-store.myshopify.com); Business Support Home confirmed No account or asset issues (no_support_cases=True).
22.0 Pure Graph API v27.0 vs. UI-Only / Guided Checklist Boundary Matrix
Diagnostic Area	Pure Meta Graph API v27.0 + FastAPI (Automated in SaaS)	UI-Only / Guided Checklist (No Graph API Endpoint)
22.1 Peak Season / Eid / BFCM	GET /v27.0/{act_id}/campaigns?fields=id,name,budget_schedule_specs,effective_status,bid_strategy + GET /v27.0/{act_id}/adsets?fields=id,daily_budget,bid_amount,effective_status + GET /v27.0/{act_id}/ads?fields=id,effective_status,created_time (verifies budget_schedule_specs, pre-approved PAUSED sale ads >= 48h, cap relaxation 15%–25%, and <= 20% manual spike guard).	Sale-day 4h–6h operator pacing & inventory check cadence sign-off.
22.2 Multi-Market Scaling	GET /v27.0/{act_id}/adsets?fields=id,name,targeting + GET /v27.0/{act_id}/insights?level=adset&breakdowns=country&fields=spend (enforces Tier 1A USA standalone, zero cross-tier/unknown-tier mixing, <= 75% single-country spend dominance) + GET /v27.0/{act_id}/ads?fields=creative{asset_feed_spec} + Shopify Markets currency/VAT & CAPI parity check.	Ad-level Language Preview visual truncation check (language_preview_text_truncated).
22.3 Marketing API & Automation	GET /v27.0/debug_token (verifies permanent System User token with ads_read + ads_management at >= $20k/mo) + GET /v27.0/{act_id}/insights (hourly Live MER + daily 8AM clamped Hook/Hold Rate) + Shopify inventory < 5 auto-pause webhook + 30–60m rate-limit poll guard.	Business Settings -> System Users creation & Slack #profit-alerts / Google Sheets destination onboarding.
22.4 Emergency Crisis Playbook	GET /v27.0/{act_id}/insights?date_preset=today&fields=spend,cpm,outbound_clicks,actions (Connect Rate >= 70%, >= 2.50x CPM spike) + GET /v27.0/{act_id}/adrules_library + GET /v27.0/{dataset_id}/diagnostics + POST /v27.0/{ad_id} (status="PAUSED" HITL emergency kill-switch).	Mobile test checkout verification, toxic comment hiding check, Meta Support Case ID logging, and 24h 5-line Post-Mortem attestation.
22.1 Peak Season / Eid / BFCM Engineering (audit_peak_season)
Phase-1 Detect Button: Run 22.1 Peak Season & Budget Scheduling Audit -> POST /api/v1/diagnostics/ch22/peak-season
Hardened Thresholds & Blocking Codes (_PEAK_BLOCK_CODES, Commit ac7faf9):
CH22_PEAK_SUDDEN_BUDGET_SPIKE_LEARNING_RESET: Manual sale-night budget spike > 20.00% (inclusive 20.00% allowed).
CH22_PEAK_BUDGET_SCHEDULING_MISSING: Meta Budget Scheduling (budget_schedule_specs / High-Demand Periods) not configured.
CH22_PEAK_ADS_NOT_PREAPPROVED_48H: Sale ads not pre-approved in PAUSED state >= 48h before launch.
CH22_PEAK_BID_CAP_NOT_RELAXED (< 15.00%) and CH22_PEAK_BID_CAP_OVER_RELAXED (> 25.00% — now in _PEAK_BLOCK_CODES, blocking scaling).
CH22_PEAK_PACING_MONITORING_STALE: Pacing/inventory cadence > 6h.
Advisory (non-blocking): CH22_PEAK_T14_RAMP_OUT_OF_BAND when days_until_peak_start >= 14 and ramp outside 20.00%–30.00%.
22.2 Multi-Market & International Scaling (audit_multi_market)
Phase-1 Detect Button: Run 22.2 Multi-Market Tier Isolation & Localization Audit -> POST /api/v1/diagnostics/ch22/multi-market
Hardened Blockers (_MULTIMARKET_BLOCK_CODES, Commit ac7faf9):
CH22_MULTIMARKET_USA_NOT_STANDALONE: Tier 1A (US/USA) must run in a standalone campaign.
CH22_MULTIMARKET_TIER_MIXED_IN_ADSET: Prevents mixing TIER_1A, TIER_1B (GB/CA/AU/NZ), TIER_2_GCC, TIER_2_EU, and TIER_3 (BD/IN/PK/SEA).
CH22_MULTIMARKET_UNKNOWN_TIER_MIX_RISK: Fail-closed when "UNKNOWN_TIER" in tiers and len(unique_countries) > 1 (e.g., unmapped JP + BR can no longer collapse silently to a single tier).
CH22_MULTIMARKET_SPEND_SKEW_DOMINANCE: Single country > 75.00% spend in a multi-country ad set.
CH22_MULTIMARKET_DYNAMIC_LANGUAGE_DISABLED, CH22_MULTIMARKET_LANGUAGE_TEXT_TRUNCATED, CH22_MULTIMARKET_LOCALIZED_CURRENCY_VAT_MISSING, and CH22_MULTIMARKET_CAPI_CURRENCY_MISMATCH (all blocking in _MULTIMARKET_BLOCK_CODES).
22.3 Meta Marketing API & External Automation (audit_marketing_api_automation)
Phase-1 Detect Button: Run 22.3 Marketing API & Automation Governance Audit -> POST /api/v1/diagnostics/ch22/marketing-api-automation
Hardened Thresholds & Blocking Codes (_API_AUTOMATION_BLOCK_CODES, Commit ac7faf9):
Scale Gate (>= $20,000.00/mo): Requires permanent System User token (CH22_API_SYSTEM_USER_TOKEN_MISSING) with ads_read + ads_management (CH22_API_REQUIRED_SCOPES_MISSING), plus 3 core workflows: Inventory < 5 Auto-Pause (CH22_API_INVENTORY_AUTOPAUSE_MISSING — now blocking), hourly Live MER Slack alert (CH22_API_LIVE_MER_ALERT_MISSING), and daily 8AM Hook/Hold Rate Sheets report (CH22_API_HOOK_HOLD_REPORT_MISSING).
Active Inventory Bleed & Polling Cadence: CH22_API_LOW_INVENTORY_ADS_STILL_ACTIVE (low_inventory_active_ads_count > 0), CH22_API_RATE_LIMIT_POLL_TOO_FAST (< 30m), and CH22_API_POLL_INTERVAL_TOO_SLOW (> 60m — now blocking).
Denominator Anomaly Clamp: CH22_API_VIDEO_METRIC_ANOMALY clamps hook_rate_pct and hold_rate_pct to _q2(Decimal("100")) ("100.00") whenever 3s_views > impressions or thruplay > 3s_views.
22.4 Emergency Crisis Playbook (audit_emergency_crisis)
Phase-1 Detect Button: Run 22.4 Emergency Crisis Playbook Audit -> POST /api/v1/diagnostics/ch22/emergency-crisis
Hardened Blockers (_CRISIS_BLOCK_CODES, Commit ac7faf9):
Spend-No-Sales: CH22_CRISIS_SITE_BROKEN_ADS_STILL_ACTIVE, CH22_CRISIS_UNRESOLVED_ACTIVE_BLEED, CH22_CRISIS_CONNECT_RATE_LOW (< 70.00% — now sets triage_complete=False and blocks scaling), CH22_CRISIS_COST_CAP_MISSING.
CPM 3x Spike: CH22_CRISIS_UNRESOLVED_ACTIVE_BLEED (>= 2.50x CPM or >= 20.00% auction competition without Cost Cap), CH22_CRISIS_TOXIC_COMMENTS_UNHIDDEN (now blocking), CH22_CRISIS_OVERLAPPING_ADSETS_ACTIVE (now blocking).
Domain/Pixel Flag: CH22_CRISIS_FLAGGED_URL_ADS_ACTIVE, CH22_CRISIS_SENSITIVE_URL_PARAMS_PRESENT (now blocking), CH22_CRISIS_RECOVERY_LAUNCH_INCOMPLETE (now blocking).
24h Post-Mortem Gate: CH22_CRISIS_POST_MORTEM_GUARDRAIL_MISSING (hours_since_crisis_resolved >= 24 without 5-line Post-Mortem + new Automated Guardrail).
22.5 Unified run_audit(), Pure-Decimal Report Card & CHAPTER_DIAGNOSTIC_REGISTRY["chapter_22"]

POST /api/v1/diagnostics/ch22/run-all executes Chapter22PeakSeasonMultimarketApiAuditor.run_audit(), returning a frozen Chapter22PeakSeasonMultimarketApiReport (allow_inf_nan=False, stringified Decimal metrics: live_mer, hook_rate_pct, hold_rate_pct, overall_passed, scaling_blocked, priority_fix_plan, warnings). Emits an explicit skip warning when all 4 sections are None.

CHAPTER_DIAGNOSTIC_REGISTRY["chapter_22"] = { "chapter_id": "chapter_22", "title": "Peak Season (Q4/Eid/BFCM), Multi-Market Scaling, Marketing API Automation & Emergency Crisis Playbook", "auditor_class": "Chapter22PeakSeasonMultimarketApiAuditor", "api_version": "v27.0", "saas_runtime_mode": "pure_meta_graph_api_zero_mcp", "run_all_route": "/api/v1/diagnostics/ch22/run-all", "verified_commit": "ac7faf9", "verified_score": "50.0/50 (100%)", "phase1_detect_routes": [ { "section": "22.1", "button_label": "Run 22.1 Peak Season & Budget Scheduling Audit", "method": "POST", "path": "/api/v1/diagnostics/ch22/peak-season", "read_only": True, "graceful_preflights": ["inclusive_20pct_spike_15pct_cap_6h_pacing", "over_relaxed_cap_blocks_scaling", "48h_preapproved_paused_gate"], }, { "section": "22.2", "button_label": "Run 22.2 Multi-Market Tier Isolation & Localization Audit", "method": "POST", "path": "/api/v1/diagnostics/ch22/multi-market", "read_only": True, "graceful_preflights": ["unknown_tier_mix_fail_closed", "usa_tier1a_standalone_and_75pct_skew", "dynamic_lang_vat_capi_blockers"], }, { "section": "22.3", "button_label": "Run 22.3 Marketing API & Automation Governance Audit", "method": "POST", "path": "/api/v1/diagnostics/ch22/marketing-api-automation", "read_only": True, "graceful_preflights": ["20k_permanent_system_user_token", "hook_hold_100_00_denominator_clamp", "30_60m_poll_and_inventory_autopause_block"], }, { "section": "22.4", "button_label": "Run 22.4 Emergency Crisis Playbook Audit", "method": "POST", "path": "/api/v1/diagnostics/ch22/emergency-crisis", "read_only": True, "graceful_preflights": ["connect_rate_below_70_blocks_triage", "cpm_spike_and_domain_flag_triage_blockers", "24h_post_mortem_guardrail_gate"], }, ], "phase2_hitl_action_routes": [ { "section": "22.1", "button_label": "Stage High-Demand Budget Schedule & +20% Cap Headroom (PAUSED)", "method": "POST", "path": "/api/v1/actions/ch22/stage-peak-budget-schedule", "default_status": "PAUSED", "requires_hitl_confirmation": True, "saga_rollback": True, }, { "section": "22.3-22.4", "button_label": "Emergency Pause Low-Inventory / Crisis-Bleed Ads (HITL)", "method": "POST", "path": "/api/v1/actions/ch22/emergency-pause-ads", "default_status": "PAUSED", "requires_hitl_confirmation": True, "saga_rollback": True, }, ], }

Summarized plan: SaaS MCP Software

Append Chapter 22 (Sections 22.0–22.5 and CHAPTER_DIAGNOSTIC_REGISTRY["chapter_22"]) to the end of the document, incorporating commit ac7faf9 fail-closed upgrades, 100.00 denominator clamping, and live act_315927032853094 UI verification while preserving all existing chapters.

Review actions and info you may consider sensitive. Review risks

Don't allow
Allow