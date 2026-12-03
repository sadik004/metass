# Standalone Meta Ads API Diagnostic Dashboard — Chapter 6 Spec (Sections 6.1–6.5)

> **Architecture**: Pure FastAPI + Official Meta Graph API `v27.0` + Button-Driven Diagnostic UI (Zero Cortexa MCP, Zero Browser Automation).
> **Auditor**: `Chapter6CreativeAuditor` (`e:\Automata\src\cortexa\session\chapter6_creative_auditor.py`)
> **Synced Google Doc**: `SaaS MCP Software` (`1yHeGbUpigwIUh3wXim1IebK8CkLEH5czQNS2CdEGdOY`)

---

## Sections 6.1–6.5 Diagnostic & HITL Action Spec

- **6.1 Creative Fatigue, FTIR & 72h Hook-Swap Retest**: `POST /api/v1/diagnostics/ch6/fatigue` pulls `/ads` and 7d/30d `/insights` via Meta Marketing API `v27.0`; excludes `DRAFT`, `IN_PROCESS`, `PENDING_REVIEW`, `PREAPPROVED`, `DISAPPROVED` alongside paused/archived ads, warns on non-single-creative native label blind spots, escalates `0`-conversion 7d drops on previously converting ads, adds Retargeting `5.00–5.99` early-watch `WARNING`, and checks 72h Hook-Swap retest targets (`freq <= 1.50`, `FTIR >= 70.00%`). Phase-2 HITL route (`PAUSED`): `/api/v1/actions/ch6/stage-hook-swap-draft`.
- **6.2 DCT / Flexible Format & Creative Sandbox (ABO)**: `POST /api/v1/diagnostics/ch6/sandbox` enforces ABO (`15%–25%` share), True Broad, Advantage+ Placements, `1x–2x Target CPA/day`, `v27.0` DCT `error_subcode 1885998` (`is_dynamic_creative=true`), `>= 2x target_cpa` zero-conversion kill-gate (`FAILED_GATE`), and blocks `WINNER_READY` whenever `target_cpa <= 0.00`. Phase-2 HITL route (`PAUSED`): `/api/v1/actions/ch6/pause-sandbox-losers`.
- **6.3 Creative Diversity & Andromeda AI Similarity**: `POST /api/v1/diagnostics/ch6/diversity` inspects `/ads` and placement breakdowns; flags `similarity_score_pct > 60.00%`, `< 4` `(format, angle)` pairs, single-format homogeneity (`len(formats) < 2`), empty `ads=[]` at active spend (`passed=False`), redundant clusters, and Reels/Stories vs. Feed CPA arbitrage.
- **6.4 Winning Creative Scaling & Post ID Graduation**: `POST /api/v1/diagnostics/ch6/graduation` verifies `effective_object_story_id` preservation (with `^\d+_\d+$` validation on non-IG placements), rejects `FRESH_UPLOAD`, blocks qualification when `target_cpa <= 0.00`, fires IG-only namespace warnings across all graduation states, and locks premature Sandbox pauses (`main_days_running < 2` or `main_conversions == 0`). Phase-2 HITL route (`PAUSED`): `/api/v1/actions/ch6/graduate-existing-post`.
- **6.5 4-Metric Creative Performance Diagnostic Matrix**: `POST /api/v1/diagnostics/ch6/performance-matrix` grades Hook (`<25%`), Hold (`<15%`), Outbound CTR (`<0.80%`), and CVR (`<1.50%` = `LANDING_PAGE_OFFER`); skips grading on `< 500` impressions, clamps and warns on corrupted funnel counts (`thruplays > video_3s_plays`, `video_3s_plays > impressions`), and falls back to `outbound_clicks` with warning when `landing_page_views == 0`. Phase-2 HITL route: `/api/v1/actions/ch6/create-creative-brief`.

---

## `CHAPTER_DIAGNOSTIC_REGISTRY["chapter_6"]`

```python
CHAPTER_DIAGNOSTIC_REGISTRY["chapter_6"] = {
    "chapter_id": "chapter_6",
    "title": "Creative Fatigue, Sandbox, Andromeda Diversity, Graduation & 4-Metric Matrix",
    "auditor_class": "Chapter6CreativeAuditor",
    "api_version": "v27.0",
    "phase1_detect_routes": [
        {
            "section": "6.1",
            "button_label": "Run 6.1 Creative Fatigue & FTIR Audit",
            "method": "POST",
            "path": "/api/v1/diagnostics/ch6/fatigue",
            "read_only": True,
            "graceful_preflights": [
                "draft_and_inactive_exclusion",
                "non_single_creative_native_label_warning",
                "zero_7d_conv_escalation",
                "retargeting_5_00_early_watch",
            ],
        },
        {
            "section": "6.2",
            "button_label": "Run 6.2 Creative Sandbox & DCT Audit",
            "method": "POST",
            "path": "/api/v1/diagnostics/ch6/sandbox",
            "read_only": True,
            "graceful_preflights": [
                "dct_1885998_subcode_guard",
                "zero_conv_2x_cpa_kill_gate",
                "zero_target_cpa_winner_block",
                "ai_generated_self_disclosure",
            ],
        },
        {
            "section": "6.3",
            "button_label": "Run 6.3 Creative Diversity & Andromeda Audit",
            "method": "POST",
            "path": "/api/v1/diagnostics/ch6/diversity",
            "read_only": True,
            "graceful_preflights": [
                "andromeda_60pct_similarity_guard",
                "single_format_homogeneity_warning",
                "empty_ads_with_active_spend_fail",
                "reels_vs_feed_cpa_arbitrage",
            ],
        },
        {
            "section": "6.4",
            "button_label": "Run 6.4 Post ID Graduation Audit",
            "method": "POST",
            "path": "/api/v1/diagnostics/ch6/graduation",
            "read_only": True,
            "graceful_preflights": [
                "effective_object_story_id_regex_check",
                "zero_target_cpa_graduation_block",
                "ig_only_namespace_warning_all_states",
                "premature_sandbox_pause_lock",
            ],
        },
        {
            "section": "6.5",
            "button_label": "Run 6.5 4-Metric Performance Matrix",
            "method": "POST",
            "path": "/api/v1/diagnostics/ch6/performance-matrix",
            "read_only": True,
            "graceful_preflights": [
                "under_500_impressions_skip",
                "corrupted_funnel_count_clamp_and_warn",
                "zero_lpv_outbound_clicks_fallback",
                "static_ad_video_metric_skip",
            ],
        },
    ],
    "phase2_hitl_action_routes": [
        {
            "section": "6.1",
            "button_label": "Stage 3-Second Hook-Swap Variations in Sandbox (PAUSED)",
            "method": "POST",
            "path": "/api/v1/actions/ch6/stage-hook-swap-draft",
            "default_status": "PAUSED",
            "requires_hitl_confirmation": True,
            "saga_rollback": True,
        },
        {
            "section": "6.2",
            "button_label": "Pause Confirmed Sandbox Loser Concepts (HITL)",
            "method": "POST",
            "path": "/api/v1/actions/ch6/pause-sandbox-losers",
            "default_status": "PAUSED",
            "requires_hitl_confirmation": True,
            "saga_rollback": True,
        },
        {
            "section": "6.4",
            "button_label": "Graduate Winning Post ID to [SCALE] (PAUSED)",
            "method": "POST",
            "path": "/api/v1/actions/ch6/graduate-existing-post",
            "default_status": "PAUSED",
            "requires_hitl_confirmation": True,
            "saga_rollback": True,
        },
        {
            "section": "6.5",
            "button_label": "Export Editor / CRO Creative Brief Ticket",
            "method": "POST",
            "path": "/api/v1/actions/ch6/create-creative-brief",
            "default_status": "PAUSED",
            "requires_hitl_confirmation": True,
            "saga_rollback": False,
        },
    ],
}
```
