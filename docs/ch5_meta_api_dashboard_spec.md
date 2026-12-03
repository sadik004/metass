# Standalone Meta Ads API Diagnostic Dashboard — Chapter 5 Spec (Sections 5.1–5.5)

> **Architecture**: Pure FastAPI + Official Meta Graph API `v27.0` + Button-Driven Diagnostic UI (Zero Cortexa MCP, Zero Browser Automation).
> **Auditor**: `Chapter5StructureAuditor` (`e:\Automata\src\cortexa\session\chapter5_consolidation_auditor.py`)
> **Synced Google Doc**: `SaaS MCP Software` (`1yHeGbUpigwIUh3wXim1IebK8CkLEH5czQNS2CdEGdOY`)

---

## Sections 5.1–5.5 Diagnostic & HITL Action Spec

- **5.1 Power5 / Andromeda Consolidation & HHI**: `POST /api/v1/diagnostics/ch5/consolidation` reads campaigns, ad sets (`learning_stage_info`), 7d insights, and ad creatives (`effective_object_story_id`) via Meta Marketing API `v27.0`; fires `ACCOUNT_FRAGMENTATION_SEVERE` on both `LEARNING` (`high`) and `LEARNING_LIMITED` (`critical`), catches `0.00%` scale spend share when active/test spend exists, and locks legacy winner pauses (`day1_winner_pause_blocked`) for `< 3` active days. Phase-2 HITL route (`PAUSED`): `/api/v1/actions/ch5/create-consolidated-scale-draft`.
- **5.2 Unified Advantage+ Sales (`v27.0`) & Audience Segments**: `POST /api/v1/diagnostics/ch5/advantage-sales` checks `smart_promotion_type`, `advantage_state_info`, and `breakdowns=user_segment_key`; hard-fails deprecated `AUTOMATED_SHOPPING_ADS` / `existing_customer_budget_percentage`, enforces `AUDIENCE_SEGMENT_UNKNOWN_DOMINANT` (`unknown > 50.00%`), enforces `target_existing_cap_pct` even when `uses_two_adset_customer_cap_split=True`, and prefers `omni_purchase` -> `purchase` -> `offsite_pixel_purchase_value` (with explicit fallback warning). Phase-2 HITL route (`PAUSED`): `/api/v1/actions/ch5/create-two-adset-cap-split`.
- **5.3 Auction Overlap, Pre-Launch Overlap & Duplicate Leaks**: `POST /api/v1/diagnostics/ch5/overlaps` gates `< 5` active days or `< 500` impressions cleanly as `ineligible`, keeps healthy `20%–29%` pairs in `watch`, flags `weaker_adset_cpa == Decimal("0.00")` on eligible ad sets at `>= 30%` overlap as `critical_merge_required` (while protecting profitable `LEARNING` ad sets), and catches active `[TEST]`/`[SCALE]` `effective_object_story_id` duplicates. Phase-2 HITL route (`PAUSED`): `/api/v1/actions/ch5/pause-sandbox-duplicate`.
- **5.4 Broad Targeting & v26+/v27 Special Ad Categories**: `POST /api/v1/diagnostics/ch5/broad-targeting` validates official `v27.0` Special Ad Category enums (`FINANCIAL_PRODUCTS_AND_SERVICES`, `ISSUES_ELECTIONS_POLITICS`, `SOCIAL_ISSUES_ELECTIONS_POLITICS`) requiring explicit `targeting_automation.advantage_audience`, catches `TRUE_BROAD` with `audience_suggestion_count > 0`, and preserves the `is_niche_b2b=True` exception.
- **5.5 Surgical Cleanup, Bleeders & Naming Taxonomy**: `POST /api/v1/diagnostics/ch5/cleanup` flags `>= 2x target_cpa` zero-purchase or negative-CM2 bleeders while preserving `winning_post_ids`, detects empty `url_tags` / unverified attribution, and applies `.strip()` before campaign/ad taxonomy regex checks while keeping `_V\d+` strictly uppercase. Phase-2 HITL route (`PAUSED`): `/api/v1/actions/ch5/pause-bleeders`.

---

## `CHAPTER_DIAGNOSTIC_REGISTRY["chapter_5"]`

```python
CHAPTER_DIAGNOSTIC_REGISTRY["chapter_5"] = {
    "chapter_id": "chapter_5",
    "title": "Account Consolidation, Advantage+ Sales v27.0, Overlap & Hygiene",
    "auditor_class": "Chapter5StructureAuditor",
    "api_version": "v27.0",
    "phase1_detect_routes": [
        {
            "section": "5.1",
            "button_label": "Run 5.1 Consolidation & HHI Audit",
            "method": "POST",
            "path": "/api/v1/diagnostics/ch5/consolidation",
            "read_only": True,
            "graceful_preflights": ["zero_7d_spend_hhi_default", "day1_winner_pause_lock"],
        },
        {
            "section": "5.2",
            "button_label": "Run 5.2 Advantage+ & Segment Bloat Audit",
            "method": "POST",
            "path": "/api/v1/diagnostics/ch5/advantage-sales",
            "read_only": True,
            "graceful_preflights": [
                "unmapped_audience_segments",
                "unknown_segment_dominant",
                "offsite_pixel_fallback_warning",
            ],
        },
        {
            "section": "5.3",
            "button_label": "Run 5.3 Overlap & Duplicate Leak Audit",
            "method": "POST",
            "path": "/api/v1/diagnostics/ch5/overlaps",
            "read_only": True,
            "graceful_preflights": ["under_5d_or_500_imp_ineligible", "under_2_custom_audiences_skip"],
        },
        {
            "section": "5.4",
            "button_label": "Run 5.4 Broad Targeting & Special Ad Category Audit",
            "method": "POST",
            "path": "/api/v1/diagnostics/ch5/broad-targeting",
            "read_only": True,
            "graceful_preflights": ["v27_special_ad_category_enums", "niche_b2b_suggestion_exception"],
        },
        {
            "section": "5.5",
            "button_label": "Run 5.5 Cleanup, Bleeders & Taxonomy Audit",
            "method": "POST",
            "path": "/api/v1/diagnostics/ch5/cleanup",
            "read_only": True,
            "graceful_preflights": [
                "draft_attribution_dash",
                "empty_url_tags_detection",
                "strip_whitespace_strict_V_version",
            ],
        },
    ],
    "phase2_hitl_action_routes": [
        {
            "section": "5.1",
            "button_label": "Draft Consolidated [SCALE] CBO Campaign (PAUSED)",
            "method": "POST",
            "path": "/api/v1/actions/ch5/create-consolidated-scale-draft",
            "default_status": "PAUSED",
            "requires_hitl_confirmation": True,
            "saga_rollback": True,
        },
        {
            "section": "5.2",
            "button_label": "Draft v27.0 Two-Ad-Set Prospecting / Existing Cap Split (PAUSED)",
            "method": "POST",
            "path": "/api/v1/actions/ch5/create-two-adset-cap-split",
            "default_status": "PAUSED",
            "requires_hitl_confirmation": True,
            "saga_rollback": True,
        },
        {
            "section": "5.3",
            "button_label": "Pause Duplicate Sandbox Ad Set (HITL)",
            "method": "POST",
            "path": "/api/v1/actions/ch5/pause-sandbox-duplicate",
            "default_status": "PAUSED",
            "requires_hitl_confirmation": True,
            "saga_rollback": True,
        },
        {
            "section": "5.5",
            "button_label": "Pause Confirmed Bleeder Ad Sets (HITL)",
            "method": "POST",
            "path": "/api/v1/actions/ch5/pause-bleeders",
            "default_status": "PAUSED",
            "requires_hitl_confirmation": True,
            "saga_rollback": True,
        },
    ],
}
```
