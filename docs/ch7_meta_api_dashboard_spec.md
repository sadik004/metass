Chapter 7 PASSED (5/5) — 204 passed in 11.22s!

SaaS MCP Software Google Doc-e Chapter 6-er pore Standalone Meta Ads API Diagnostic Dashboard — Chapter 7 Spec (Sections 7.1–7.5 + CHAPTER_DIAGNOSTIC_REGISTRY["chapter_7"]) append kora hoyeche (Chapters 2–6 intact).

Compact Summary & Exact CHAPTER_DIAGNOSTIC_REGISTRY["chapter_7"]

7.1 Vertical Scaling & Pullback (POST /api/v1/diagnostics/ch7/vertical-scaling): Excludes DRAFT/IN_PROCESS/PENDING_REVIEW/PREAPPROVED/DISAPPROVED; enforces 00:00–00:30 local edit window, 48–72h cooldown, <= +25% on HIGHEST_VOLUME, <= +100% Surfing on cap strategies/peak days, and 72h >= +30% CPA or 0-conversion pullback (schedule-vertical-adjustment).

7.2 Horizontal Scaling (POST /api/v1/diagnostics/ch7/horizontal-scaling): Enforces strict pillar-to-flag alignment (NEW_GEO -> distinct_geo, etc.), blocks EXACT_DUPLICATE, and excludes cannibalizing campaigns (>= 20% overlap/drop) from valid_horizontal_count (pause-horizontal-duplicate).

7.3 Marginal Saturation (POST /api/v1/diagnostics/ch7/marginal-saturation): Pure-Decimal Marginal ROAS & Marginal CPA; flags inc_spend > 0 with inc_conv <= 0 even when break_even_cpa=None.

7.4 CBO vs. ABO (POST /api/v1/diagnostics/ch7/cbo-abo): SANDBOX_TEST/GEO_GUARANTEE -> ABO, MAIN_SCALE/ASC -> CBO; checks temp_min_spend_pct > 25% unconditionally and blocks false Breakdown Effect passes without real targets (clear-cbo-adset-limits).

7.5 Pre-Scaling Danger Zone (POST /api/v1/diagnostics/ch7/danger-zone): 5 gates (Billing/ASL, Inventory/PageSpeed, Creative Backlog, EMQ/Tracking, Stop-Loss); hard-blocks on inventory_days_available <= 0 or ready_tested_creatives_count == 0, and triggers Midnight Pullback at >= 48h on CPA breach or 0.00 post-scale CPA (execute-midnight-pullback).

Python
CHAPTER_DIAGNOSTIC_REGISTRY["chapter_7"] = {
    "chapter_id": "chapter_7",
    "title": "Practical Budget Scaling, Marginal Saturation & Pre-Scaling Danger Zone",
    "auditor_class": "Chapter7BudgetScalingAuditor",
    "api_version": "v27.0",
    "phase1_detect_routes": [
        {
            "section": "7.1",
            "button_label": "Run 7.1 Vertical Scaling & Pullback Audit",
            "method": "POST",
            "path": "/api/v1/diagnostics/ch7/vertical-scaling",
            "read_only": True,
            "graceful_preflights": ["draft_and_inactive_exclusion", "48h_72h_cooldown", "zero_conv_72h_pullback"],
        },
        {
            "section": "7.2",
            "button_label": "Run 7.2 Horizontal Pillars & Cannibalization Audit",
            "method": "POST",
            "path": "/api/v1/diagnostics/ch7/horizontal-scaling",
            "read_only": True,
            "graceful_preflights": ["strict_pillar_flag_match", "exclude_cannibalizing_from_valid_count"],
        },
        {
            "section": "7.3",
            "button_label": "Run 7.3 Marginal ROAS & Saturation Audit",
            "method": "POST",
            "path": "/api/v1/diagnostics/ch7/marginal-saturation",
            "read_only": True,
            "graceful_preflights": ["zero_or_negative_inc_spend_guard", "infinite_marginal_cpa_when_inc_conv_zero"],
        },
        {
            "section": "7.4",
            "button_label": "Run 7.4 CBO vs. ABO Topology Audit",
            "method": "POST",
            "path": "/api/v1/diagnostics/ch7/cbo-abo",
            "read_only": True,
            "graceful_preflights": ["temp_min_spend_25pct_always_checked", "breakdown_effect_requires_real_targets"],
        },
        {
            "section": "7.5",
            "button_label": "Run 7.5 5-Gate Pre-Scaling Danger Zone Audit",
            "method": "POST",
            "path": "/api/v1/diagnostics/ch7/danger-zone",
            "read_only": True,
            "graceful_preflights": ["zero_inventory_or_zero_creatives_block", "48h_zero_cpa_pullback_trigger"],
        },
    ],
    "phase2_hitl_action_routes": [
        {
            "section": "7.1",
            "button_label": "Schedule 00:01 AM Pullback / +20% Cap Rule",
            "method": "POST",
            "path": "/api/v1/actions/ch7/schedule-vertical-adjustment",
            "default_status": "PAUSED",
            "requires_hitl_confirmation": True,
            "saga_rollback": True,
        },
        {
            "section": "7.2",
            "button_label": "Pause Dumb Duplicate / Cannibalizing Campaign (HITL)",
            "method": "POST",
            "path": "/api/v1/actions/ch7/pause-horizontal-duplicate",
            "default_status": "PAUSED",
            "requires_hitl_confirmation": True,
            "saga_rollback": True,
        },
        {
            "section": "7.4",
            "button_label": "Remove Expired CBO Ad-Set Min/Max Spend Limits (HITL)",
            "method": "POST",
            "path": "/api/v1/actions/ch7/clear-cbo-adset-limits",
            "default_status": "PAUSED",
            "requires_hitl_confirmation": True,
            "saga_rollback": True,
        },
        {
            "section": "7.5",
            "button_label": "Execute 00:01 AM Budget Pullback (HITL)",
            "method": "POST",
            "path": "/api/v1/actions/ch7/execute-midnight-pullback",
            "default_status": "PAUSED",
            "requires_hitl_confirmation": True,
            "saga_rollback": True,
        },
    ],
}


Note on UI friction: Left-nav 'Billing' occluded thakle navigate_left_nav-e hover-expand-er por 0.35s settle + box["width"] >= 40 wait add korle cleanly resolve hoye jabe. Commit kore fresh chat-e "Ready for Chapter 8 (Wave 1: 8.1–8.3, compact YAML mode)" dilei Chapter 8 start korbo!

SaaS MCP Software
Open