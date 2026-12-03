# Track 2: Standalone Meta Ads API Diagnostic Dashboard — Chapter 9 (`9.1–9.5`)

> **Architecture:** Pure FastAPI + Official Meta Graph API `v27.0` + Pure `Decimal` (`ROUND_HALF_UP`). **Zero Cortexa MCP, Zero Browser Automation.**
> **Note:** Web Gemini's pinned chat timed out twice (`chars: 20`, `17`) appending to `SaaS MCP Software`; this spec is verified locally against `Chapter9OpsDashboardAuditor` and mirrored to `G:\My Drive\Meta\Automata\docs\ch9_meta_api_dashboard_spec.md`.

## Phase-1 Read-Only Diagnostic Routes (`Chapter9OpsDashboardAuditor`)

1. **`9.1` Morning Triage (`POST /api/v1/diagnostics/ch9/morning-triage`)**
   - Graph `v27.0` sources: `/{act_id}?fields=account_status,disable_reason`, `/{act_id}/insights?date_preset=yesterday,last_3d,last_7d`, `/{act_id}/activities?category=ACCOUNT`, plus store backend/new-customer revenue ledger.
   - Enforces: `yesterday_new_customer_revenue <= yesterday_backend_revenue`, `target_cpa > 0` bleeding-ad checks (`3d` vs `7d` integrity guard), runaway pacing (`>85%` before `12h` or `>120%` daily budget), and change-log completeness.

2. **`9.2` Optimization Cadence (`POST /api/v1/diagnostics/ch9/optimization-cadence`)**
   - Graph `v27.0` sources: `/{act_id}/insights?date_preset=last_7d&level=ad`, `/{act_id}/ads?fields=effective_object_story_id,creative`, `/{act_id}/activities`.
   - Enforces: `<= 3` edit days/week, `SANDBOX` 0-purchase kill at `>= 2x target_cpa` (regardless of Hook/CTR), `MAIN` profitability gate (`cpa_7d > break_even_cpa` blocks `SCALE_20PCT`), Post ID preservation (`effective_object_story_id`), and `00:00` local midnight budget scheduling.

3. **`9.3` Executive Dashboard (`POST /api/v1/diagnostics/ch9/executive-dashboard`)**
   - Verifies 12 required KPI preset columns (`Delivery`, `Budget`, `Amount Spent`, `Purchases`, `Cost per Purchase`, `Purchase Value`, `ROAS`, `CPM`, `Outbound CTR`, `Cost per Outbound Click`, `Hook Rate`, `Frequency`), 4 executive blocks, currency parity, and connector sync health.

4. **`9.4` Client Panic Handling (`POST /api/v1/diagnostics/ch9/panic-handling`)**
   - Evaluates checkout/Events Manager liveness, intraday CPM/CTR/CPC vs 7d baseline (`>50%` deviation), inactive Stop-Loss guardrail warnings (preserved even on `METRIC_ANOMALY_INVESTIGATE`), and `rolling_7d_roas >= target_roas` (`0.00/0.00` guard).

5. **`9.5` 50-Point Master Scorecard (`POST /api/v1/diagnostics/ch9/scorecard-50`)**
   - Scores 50 standardized points across 5 categories (`20.00` each, `100.00` total): `CRITICAL (<=49)`, `GROWTH_READY (50–74)`, `ELITE (>=75)`. Warns explicitly when any of `1..50` are omitted.

## `CHAPTER_DIAGNOSTIC_REGISTRY["chapter_9"]`

```python
CHAPTER_DIAGNOSTIC_REGISTRY["chapter_9"] = {
    "chapter_id": "chapter_9",
    "title": "Daily Ops Triage, Optimization Cadence, Executive Dashboard & 50-Point Scorecard",
    "auditor_class": "Chapter9OpsDashboardAuditor",
    "api_version": "v27.0",
    "phase1_detect_routes": [
        {"section": "9.1", "method": "POST", "path": "/api/v1/diagnostics/ch9/morning-triage", "auditor_method": "audit_morning_triage"},
        {"section": "9.2", "method": "POST", "path": "/api/v1/diagnostics/ch9/optimization-cadence", "auditor_method": "audit_optimization_cadence"},
        {"section": "9.3", "method": "POST", "path": "/api/v1/diagnostics/ch9/executive-dashboard", "auditor_method": "audit_executive_dashboard"},
        {"section": "9.4", "method": "POST", "path": "/api/v1/diagnostics/ch9/panic-handling", "auditor_method": "evaluate_panic_handling"},
        {"section": "9.5", "method": "POST", "path": "/api/v1/diagnostics/ch9/scorecard-50", "auditor_method": "audit_50_point_scorecard"},
    ],
    "phase2_hitl_action_routes": [
        {"action_id": "pause-bleeding-ad", "method": "POST", "path": "/api/v1/actions/ch9/pause-ad", "default_status": "PAUSED"},
        {"action_id": "schedule-midnight-scale", "method": "POST", "path": "/api/v1/actions/ch9/midnight-scale", "default_status": "PAUSED"},
        {"action_id": "graduate-sandbox-post-id", "method": "POST", "path": "/api/v1/actions/ch9/graduate-post-id", "default_status": "PAUSED"},
    ],
}
```
