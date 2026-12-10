# `metas` ("Meta Hospital") Persistent Memory & Checkpoint

> **Last Updated**: 2026-12-02 02:03 (+06:00)
> **Web Gemini Pinned Chat**: `https://gemini.google.com/app/ea5aa63620ca7931` (`amnejinuta@gmail.com`)
> **CDP Endpoint**: `http://127.0.0.1:9224` (`session_id="default"`)
> **Status**: **COMPLETE (Q 20/20)** — All 13 core modules, executive report, operator skill, `CORTEXA_MCP_PROFILE=metas` (`core_chars=9247 <= 9500`), and **10/10 integration + `arch_gate` tests PASSED**.

---

## Completed Turns (Q 1/20 – Q 15/20)
- **Q 1/20 – Q 3/20**: Verified Drive (Cortexa) + Internet (Meta v27.0 / CAPI / MCP / sGTM / Robyn / GeoLift) sources saved in `e:\Automata\SOURCE_NOTEBOOK.md`, plus complete L0->L1->L2->Tests DAG & `CORTEXA_MCP_PROFILE=metas` (`core_chars <= 9500` guard).
- **Q 4/20**: `src/cortexa/contracts/meta_ads_models.py` (582 lines, `py_compile: OK`, 0 stubs)
- **Q 5/20**: `src/cortexa/brain/five_gate_verifier.py` (246 lines, `py_compile: OK`, 0 stubs)
- **Q 6/20**: `src/cortexa/brain/creative_stat_auditor.py` (323 lines, `py_compile: OK`, 0 stubs)
- **Q 7/20**: `src/cortexa/brain/catalog_auction_auditor.py` (316 lines, `py_compile: OK`, 0 stubs)
- **Q 8/20**: `src/cortexa/gateways/meta_capi.py` (881 lines, `py_compile: OK`)
- **Q 9/20**: `src/cortexa/brain/meta_hospital_engine.py` (584 lines, `py_compile: OK`)
- **Q 10/20**: `src/cortexa/gateways/colab_bridge.py` (347 lines, `py_compile: OK`)
- **Q 11/20**: `src/cortexa/gateways/meta_hospital_tools.py` (590 lines, `py_compile: OK`)
- **Q 12/20**: `tests/integration/test_metas_hospital_e2e.py` (775 lines, Zero-Mock `ThreadingHTTPServer` + `arch_gate.py` -> **6/6 PASSED in 2.45s**)
- **Q 13/20**: `src/cortexa/session/meta_ads_browser_bridge.py` (527 lines, `py_compile: OK`)
- **Q 14/20**: `src/cortexa/brain/sgtm_capi_generator.py` (362 lines, `py_compile: OK`)
- **Q 15/20**: `src/cortexa/brain/metas_crystallizer.py` (363 lines, `py_compile: OK`)

---

## Completed Turns (Q 16/20 – Q 20/20)
- **Q 16/20**: `tests/integration/test_metas_advanced_e2e.py` (4/4 PASSED — Mode A browser bridge, sGTM CAPI generator, `metas_crystallizer`, and full `arch_gate.py` zero-violation + AST silent-except + `Decimal` scan across all `src/cortexa` modules).
- **Q 17/20**: `src/cortexa/brain/executive_report.py` (`py_compile: OK`, `arch_gate: PASSED`, 30-min decision-ready Markdown Executive Diagnosis Report formatter).
- **Q 18/20**: `C:\Users\User\.gemini\config\skills\metas-hospital-operator\SKILL.md` (Master Skill covering 2-Phase Diagnosis->HITL->Treatment, 5-Gate Verification, 60/25/15 rule, Mode A/B/C routing, sGTM/CAPI checklist, Decimal & Cortexa invariants).
- **Q 19/20**: `E:\Cortexa\src\cortexa\gateways\mcp_server.py` patched for `CORTEXA_MCP_PROFILE=metas` (exposes 5 `metas` tools + 8 compact companion tools = 13 tools; `CORTEXA_MCP_PROFILE=core` preserved byte-identical at 28 tools, `9247 <= 9500` chars; `tools/call` routes `METAS_TOOL_NAMES` to `MetaHospitalMcpRouter`).
- **Q 20/20**: Final Web Gemini architecture sign-off saved in `_gemini_t20.md`; full `pytest` suite (`tests/integration/` -> **10/10 PASSED in 2.39s**); mirrored to `G:\My Drive\Meta\Automata`.

## Operational Notes
- Run tests with `$env:PYTHONPATH="e:\Automata\src;E:\Cortexa\src"`.
- Launch Cortexa MCP in `metas` mode with `$env:CORTEXA_MCP_PROFILE="metas"; $env:PYTHONPATH="e:\Automata\src;E:\Cortexa\src"`.
## [2026-12-01T20:11:17Z] SOLVED_SKILL - `triage-order-cfs-emq-before-creative` (STRESS-01)
- **Tier / Action:** `TIER_1_REPAIR` / `PAUSE_FATIGUED_AD`
- **Summary:** Triage Order Rule: When CFS < 2.0 and EMQ < 6.0 / Dedup < 70% fire together, strip test_event_code & fix CAPI/Dedup + pause OOS SKUs and wait 48-72h before judging creative winners or launching 3x2x2 tests.
- **Account Telemetry:** MER=1.7000, Break-Even ROAS=2.4102, EMQ=5.40, Dedup=68.50%, CFS=1.85, BUC=78.50%

## [2026-12-01T20:11:17Z] SOLVED_SKILL - `buc-deadlock-escape-hatch-tier1` (STRESS-02)
- **Tier / Action:** `TIER_1_REPAIR` / `PAUSE_FATIGUED_AD`
- **Summary:** BUC Deadlock Escape Hatch: Split Gate 1 into two bands—block Tier 2/3 writes at BUC >= 75%, allow emergency Tier 1 PAUSE_FATIGUED_AD kill-switches up to BUC < 90% (costing 3 pts), hard-abort/queue to BaseTaskQueue only at BUC >= 90%.
- **Account Telemetry:** MER=1.7000, Break-Even ROAS=2.4102, EMQ=5.40, Dedup=68.50%, CFS=1.85, BUC=78.50%


---

## [2026-12-03] Chapters 1 & 2 Live Lab Mastery & Speed/Token Rules

### Live Lab Verified State
- **Chapter 1 (99/100 Distinction + 5 Engine Upgrades):** `chapter1_signal_auditor.py` + `chapter1_live_clients.py` (`GtmApiV2Client`, `LiveSignalProbe`, `LiveV27CapiVerifier`). Stape sGTM boolean `consent_state` guard (`!!'denied' === true`), `TestEventObservation.__test__: ClassVar[bool] = False`.
- **Chapter 2 (97/100 Re-Grade + 6/6 Problems Cleared 1-by-1):**
  - `2.1`: `format_fbc()` / `format_fbp()` 13-digit ms; `UNHASHED_META_TRANSPORT_FIELDS` (`fbc`, `fbp`, `client_ip_address`, `client_user_agent`, int `lead_id`); Events Manager `1174315501626270` 9/9 Automatic Website Matching ON.
  - `2.2`: `MetaMarketingApiClient` (`chapter2_live_clients.py`) rejects `7d_view`/`28d_view`, flags `1d_view > 35%` (`VIEW_THROUGH_INFLATION`); `META_CAPI_TOKEN` lacks `ads_read` (need System User Token with `ads_read`, `ads_management`, `business_management` before Ch 3).
  - `2.3`: Caught & blocked rogue domain `metrics.example-store.com` (10% traffic) via `1174315501626270` Traffic Permissions Allow List (`metaslab-dev-store.myshopify.com` only); upgraded `audit_aem_domain()` (`TRAFFIC_PERMISSIONS_ALLOWLIST_MISSING`, `UNVERIFIED_FIRING_DOMAINS` = `high` -> `passed=False`).
  - `2.4`: Pure `Decimal` internally with JSON numeric `value` (`150.0`) via `_serialize_wire_event()`, `event_source="crm"` without ecommerce `contents`, 168h cutoff enforced.
  - `2.5`: Shopify Admin region-specific opt-out (15 US states only); LDU `["LDU"], 0, 0` on US opt-out vs `[]` on BD.
  - `2.6`: Ad-level 6-param dynamic UTMs + `4.00x` MER reconciliation + `195 passed in 4.41s (0 warnings)` (commit `de9fcf4`).
- **Dual Product Specs Committed:**
  - `docs/ch2_api_software_product_spec.md` (Cortexa Metas + Antigravity MCP SaaS)
  - `docs/meta_api_diagnostic_dashboard_spec.md` (Standalone FastAPI + Meta Graph API `v27.0` Button-Driven Diagnostic Dashboard)

### Token & Time Optimization Rules (Next Chapters)
1. **Zero UI Loops:** Never loop >2 times on React/Angular Material UIs (GTM, Ads Manager `input#js_up`, nested switches) — use `MetaMarketingApiClient` / `v27.0` API first, or JS `scrollIntoView` / screenshot / Web Gemini.
2. **Always use `gemini_cdp.py send --file`:** Never write throwaway `submit_*.py` scripts; send multi-KB prompts/diffs directly over WebSocket CDP (`port 9224`).
3. **Mandatory Chapter-Completion Dual-Spec Gate:** At the end of every chapter (`3..25`), automatically generate & commit both `Cortexa + MCP` and `Standalone Meta API Dashboard` specs via Web Gemini before starting the next chapter.
4. **Next Up:** Mint System User Token (`ads_read`, `ads_management`, `business_management`) -> Start **Chapter 3 (Auction Mechanics, Total Value, eCPM & Learning Phase)** 1-by-1.

- **Chapter 3 (5/5 Problems Cleared + 4 Engine Upgrades Committed `75db32e`):**
  - `3.1`: Real-Time Auction & Competition (`In draft` UI check, `MetaMarketingApiClient` `last_14d`/`last_3d` insights, `audit_cpm_spike` normal vs `CPM_SPIKE_AUCTION_COMPETITION`).
  - `3.2`: Total Value Formula (`Customize columns` modal + `Custom` metrics, `audit_total_value` healthy vs 4-finding negative trap, `Decimal("0.00")` floor formatting).
  - `3.3`: eCPM & Ad Relevance Diagnostics (Ads tab `< 500` impressions state, `EcpmRankingsInput` **ROAS/CPA Profit Guard** so profitable `BELOW_AVERAGE_35` ads stay `passed=True` with `severity="low"`).
  - `3.4`: Learning Phase 50/7d (`120254636633510387` `Advantage+` settings, `map_v27_learning_status()` mapping `SUCCESS -> ACTIVE`, `FAIL -> LEARNING_LIMITED`, `LEARNING -> LEARNING`, `Decimal("0.00")` shortfall floor).
  - `3.5`: 5-Step CPM Spike Audit (`Breakdown -> Delivery`, `auction_overlap_pct >= 20%` flagging `CPM_SPIKE_AUCTION_OVERLAP`, `run_audit` `mixed_pressure` 15-finding P0->P1->P2 plan) + **196 passed in 6.01s (0 warnings)**.
  - **Dual Ch3 Specs Committed:** `docs/ch3_api_software_product_spec.md` (14,260 chars) & `docs/ch3_meta_api_dashboard_spec.md` (14,911 chars).
  - **Next Up:** Chapter 4 (Bid Strategy & Pacing Control, `৪.১ – ৪.৫`).


## Pre-Chapter 4 Engine, Anti-Bot & Token-Efficiency Upgrades (Verified & Reviewed)
- **One-Command Web Gemini Bridge (`gemini_cdp.py ask --file <prompt> --out <out_md>`)**:
  - Replaced manual `send` + `sleep` + `extract` polling with `ask`, tracking `responseCount`, `responseText`, and visible `canvasText` independently so an open Canvas never stalls subsequent chat turns. Pinned `--target-url` (`https://gemini.google.com/app/ea5aa63620ca7931`), rejected empty prompts, and exited `2` with `"status": "TIMEOUT"` on timeout.
- **Human-Like Cortexa Click & Visible Red Cursor (`E:\Cortexa\src\cortexa\session\live_mcp_session.py`)**:
  - `_resolve_visible_locator()` prioritizes `visible=true` to bypass hidden React duplicates; smoothly scrolls targets into view (`scrollIntoView({behavior:'smooth', block:'center', inline:'center'})`), picks inner-60% human hitbox offset (`_human_inner_offset`), animates `CostelloSaccadicBezierEngine` with jittered step delays (`8ms–24ms`), draws live red cursor + badge (`#__cortexa_cursor__`), dwells (`250ms–750ms`), and clicks with randomized hold (`45ms–115ms`). `_async_type_text` delegates focus to `_async_click` (no raw `page.click()` teleport).
- **Meta v27.0 Scope Preflight & Direct Mapper (`e:\Automata\src\cortexa\session\chapter2_live_clients.py`)**:
  - Added `preflight_token_scopes()` (uses `Authorization: Bearer` on `/me/permissions` by default so tokens never leak in URL query params; `/debug_token` only with explicit `app_access_token`) and `build_chapter3_input_from_v27()`.
  - **Key Review Bug Fixes**: Avoided `"CAP" in "LOWEST_COST_WITHOUT_CAP"` substring bug via explicit allowlist; selected first matching priority `action_type` instead of summing overlapping purchase aliases (preventing 3x conversion/revenue overcount); clamped zero-spend `base_cpm` (`>= 0.01`) and `ear` (`0.0000`..`1.0000`) with `ROUND_HALF_UP`; preferred `learning_stage_info.conversions` for 7d learning count.
- **Chapter 4 Execution Rule**: User explicitly requested **raw human-like clicking with the visible red visual cursor** in Meta Ads Manager (no Graph API calls for Chapter 4 live demo).

## Virtual Meta Expert-of-Experts Loop (Permanent Operating Principle)
- **Identity**: Build an autonomous virtual Meta Ads "Expert of Experts" that operates visually like a real human (zero bot footprint) while reasoning with Principal-level mathematical rigor.
- **Mandatory Post-Task Evolution Loop**: After completing every live task/chapter problem, automatically ask & answer two questions (and upgrade the engine when concrete gaps are found):
  1. **Engine Capability Gap**: What tool/helper/mapper would have saved tokens, time, or prevented errors on this task?
  2. **Anti-Bot Footprint Gap**: Which mouse movement, scroll, viewport dwell, typing cadence, or DOM interaction could Meta's telemetry still distinguish from a real human?

## Chapter 4 (Bid Strategy & Pacing Control, ৪.১–৪.৫) — PASSED (5/5 Live UI + Pure-Decimal Verified)
- **Live Account Audited (`act_315927032853094`, Human Red Cursor, Zero Graph API Calls)**:
  - **4.1 Highest Volume**: Confirmed CBO ON (`$1,951.60 ARS` daily, `$3,415.30` = 175% flex, `$13,661.20` = 7x weekly), `Campaign bid strategy: Highest volume`, `New Sales Ad Set` (`120254636633510387`) `Cost per result goal: None`. Caught & patched P0 `HIGHEST_VOLUME_CPA_RUNAWAY` + clamped `recommended_starting_cost_goal <= break_even_cpa` in `chapter4_bidding_pacing_auditor.py` (`6bd28e8`, `199 passed`).
  - **4.2 Cost Per Result Goal**: Inspected live Bid Strategy dropdown + clean scoped drawer close (`:text-is("Close")` -> `"Publish draft items?"` modal -> `[role="dialog"] :text-is("Close")`); verified `95.00%` pass vs `30.00%` starvation trap (3 findings, clamped `30.00` goal).
  - **4.3 Bid Cap**: Hovered `Other options >` flyout (`"Bid cap — Set the highest you want to bid in any auction."`), navigated via footer `Next`, verified triple proof (`92.00%` pass, `22.00%` `BID_CAP_CHOKING_DELIVERY`, `0.00%` `MISSING_BID_CAP_AMOUNT`).
  - **4.4 Minimum ROAS & Value Rules**: Hovered disabled `ROAS goal` and captured live Meta Business Verification / tenure popover (`"Ad accounts owned by businesses new to Meta Products can use value optimization..."`), verified `Maximize value of conversions` greyed out, `Value rules: Enabled: No`, and quadruple auditor proof (`93.00%` pass, `7.00%` collapse, `< break-even` ROAS, `55.50` Value Rules stacked-CPA breach).
  - **4.5 Pacing Control, Midnight Burn & ASL**: Verified `Budget scheduling: None selected`, `Breakdown > By Time`, and Billing `Payment settings` (`Daily spending limit: $300.00`, `Funds: $0.00`, `Account spending limit: None set`); verified full `run_audit()` pass (`normal_high_opportunity_flex`) vs 10-finding `midnight_spike_burnout` crisis (`P0 -> P1`).
- **Dual Specs Committed**: `docs/ch4_api_software_product_spec.md` & `docs/ch4_meta_api_dashboard_spec.md`.
- **Next Up**: Chapter 5 (Account Consolidation & Advantage+ Sales Campaigns).

## Post-Chapter 4 Engine & Anti-Bot Hardening (Verified & Reviewed)
- **Cortexa `LiveMCPSessionManager` (`E:\Cortexa\src\cortexa\session\live_mcp_session.py`)**:
  - `_human_scroll_to_locator()`: Uses authentic `page.mouse.wheel(0, dy)` over the nearest scrollable React pane (updating `session.mouse_pos` so Bezier never teleports backwards!).
  - `_async_hover()`: Added Bezier + `WheelEvent` scroll + `#__cortexa_cursor__` badge + `0.45s–0.95s` hover dwell for Meta flyouts/tooltips.
  - `_async_open_session()`: Reuses already-open CDP tab matching `host` + `act_id` (`reused_tab=True, reloaded=False`) without `page.goto()` reloads.
  - `_async_get_snapshot()`: Added `[aria-haspopup]` + verified `SNAP_COUNT=100` on Meta Ads Manager (`include_elements=True`).
  - `_async_close_session()`: Guarded benign Windows CDP detach pipe errors (`_CDP_DETACH_ERRORS`) + `0.05s` transport drain.
- **Automata `MetaAdsUiNavigator` (`src/cortexa/session/meta_ads_ui_navigator.py`)**:
  - Reusable SPA-first navigator: `dismiss_create_view()`, `open_campaign_edit_drawer()`, `switch_to_adset_panel()`, `close_edit_drawer_cleanly()`, `switch_table_tab()` — using `_first_visible`/`_last_visible` + `_human_box_point` inner-60% offsets.


## Chapter 5 (Account Consolidation, Advantage+ Sales v27.0, Overlap & Hygiene, 5.1–5.5) — PASSED (5/5 + Anti-Bot Hardening)
- **Live Account Audited (`act_315927032853094`, Human Red Cursor, Zero Graph API Calls)**:
  - **5.1 Power5/Andromeda & HHI**: Verified `Campaigns` / `Ad sets` / `Ads` SPA tabs and `Ad setup -> Create ad` (`Use existing post` path). Patched `ACCOUNT_FRAGMENTATION_SEVERE` to catch `LEARNING`-only fragmentation when `HHI < 0.2500`, and `SCALE_CAMPAIGN_SPEND_SHARE_LOW` to catch `0.00%` scale share when active/test spend exists.
  - **5.2 Unified Advantage+ Sales (`v27.0`)**: Verified all 3 Advantage+ levers ON (`Campaign budget`, `Advantage+ audience`, `Placements: Advantage+ on`), `Breakdown -> Audience segments`, and `Advertising settings -> Audience segments` (`Engaged audience - Not defined`, `Existing customers - Not defined`). Patched `EXISTING_CUSTOMER_SPEND_BLOAT` cap bypass (`uses_two_adset_customer_cap_split=True`) and added `AUDIENCE_SEGMENT_UNKNOWN_DOMINANT` (`unknown > 50.00%`).
  - **5.3 Auction Overlap & Sandbox-to-Scale Duplicate Leaks**: Verified `Inspect` absent on `In draft` ad set and `0` audiences in `Audiences`. Patched `has_perf_degradation` to flag `weaker_adset_cpa == Decimal("0.00")` on eligible (`>= 5d & >= 500 imp`) ad sets at `>= 30%` overlap while keeping profitable `LEARNING` ad sets in `watch`.
  - **5.4 Broad Targeting & Special Ad Categories**: Verified `Special Ad Categories: NONE` and True Broad `Locations: Bangladesh` + empty `Suggest an audience`. Added `FINANCIAL_PRODUCTS_AND_SERVICES`, `ISSUES_ELECTIONS_POLITICS`, `SOCIAL_ISSUES_ELECTIONS_POLITICS` to `_SPECIAL_AD_CATEGORIES`, and caught `TRUE_BROAD` with `audience_suggestion_count > 0`.
  - **5.5 Surgical Cleanup & Taxonomy**: Verified `Attribution setting` (under `Show more options`) and empty `URL parameters` (`Build a URL parameter`). Added `.strip()` before campaign/ad taxonomy regex while keeping `_V\d+` strict uppercase (`37a0085`).
- **Post-Chapter 5 Anti-Bot & Engine Upgrades (`273c3a2`, `4cc7343` + `live_mcp_session.py`)**:
  - `_verify_unoccluded_target()` (`document.elementFromPoint`, collapsed-ancestor clip check, `shared_pointer_row_overlay_hit` excluding `input, [role="switch"], [role="checkbox"]`) prevents clicking hidden collapsed-sidebar controls over table toggles.
  - Fixed `_resolve_visible_locator()` (removed buggy `base.locator("visible=true")` descendant shortcut); added `_async_human_wheel_scroll()`, `navigate_left_nav()`, `open_breakdown_and_search()` (human typing + `Loading...` wait), `scroll_drawer_to_text()` (center-pane filter `0.16 <= x < 0.72`), and `pw_to_stop.stop()` on Windows close (zero pipe warnings).
- **Track 2 Spec Synced & Committed**: `docs/ch5_meta_api_dashboard_spec.md` (`1bebbfc`) + appended to `SaaS MCP Software` Google Doc (`1yHeGbUpigwIUh3wXim1IebK8CkLEH5czQNS2CdEGdOY`).

## Chapter 6 (Creative Fatigue, Sandbox, Andromeda Diversity, Graduation & 4-Metric Matrix, 6.1–6.5) — PASSED (5/5, `d136cfb`)
- **5/5 Live UI + Pure-Decimal Auditor Fixes (`chapter6_creative_auditor.py`)**:
  - **6.1 Fatigue & FTIR**: Expanded `_INACTIVE_STATUSES` (`DRAFT`, `IN_PROCESS`, `PENDING_REVIEW`, `PREAPPROVED`, `DISAPPROVED`), escalated `cpa_7d == 0` with `cpa_30d_avg > 0` (`WARNING` / `CRITICAL` if `freq >= 2.50` or `FTIR < 50%`), added Retargeting `5.00–5.99` `WARNING`.
  - **6.2 DCT / Flexible & Sandbox**: Added `spend >= 2x target_cpa & conversions == 0 -> FAILED_GATE` kill-gate; blocked `WINNER_READY` when `target_cpa <= 0`.
  - **6.3 Creative Diversity & Andromeda**: Added `len(formats) < 2` single-format homogeneity warning and failed `ads=[]` when `monthly_spend > 0`.
  - **6.4 Post ID Graduation**: Blocked `qualified_for_graduation` when `target_cpa <= 0`, enforced `^\d+_\d+$` on non-IG `effective_object_story_id`, dedented `is_instagram_only_placement` warning out of `USE_EXISTING_POST`.
  - **6.5 4-Metric Matrix**: Raised low-volume guard to `impressions < 500`, warned and clamped `100.00%` when `thruplays > video_3s_plays` or `video_3s_plays > impressions`.
- **Track 2 Spec Synced & Committed**: `docs/ch6_meta_api_dashboard_spec.md` (`8a17b1d`) + appended to `SaaS MCP Software` Google Doc (`1yHeGbUpigwIUh3wXim1IebK8CkLEH5czQNS2CdEGdOY`).
- **Next Up**: Chapter 7.


## Chapter 7 (Budget Scaling, Marginal Saturation & 5-Gate Danger Zone, 7.1–7.5) — PASSED (5/5, `2317b62`)
- **Live UI + Pure-Decimal Auditor Fixes (`chapter7_budget_scaling_auditor.py`, `meta_ads_ui_navigator.py`)**:
  - **7.1 Vertical Scaling**: Added `DRAFT`, `IN_PROCESS`, `PENDING_REVIEW`, `PREAPPROVED`, `DISAPPROVED` to `_INACTIVE_STATUSES`. Verified `Campaign budget` + `Campaign bid strategy` in live Chrome (`act_315927032853094`).
  - **7.2 Horizontal Scaling**: Enforced strict pillar-to-flag match (`NEW_GEO -> distinct_geo`, etc.) and excluded `cannibalizing=True` campaigns from `valid_horizontal_count`.
  - **7.3 Marginal Saturation**: Flagged `inc_spend > 0` with `inc_conv <= 0` (infinite Marginal CPA) even when `break_even_cpa=None`.
  - **7.4 CBO vs. ABO**: Warned `temp_min_spend_pct > 25%` unconditionally in CBO; prevented false `"meets target"` claim in Breakdown Effect when no target is set or `campaign_roas == 0.00`. Verified `Budget & schedule` in live Ad Set drawer.
  - **7.5 Pre-Scaling Danger Zone**: Hard-blocked scaling on `inventory_days_available <= 0` (total stockout) or `ready_tested_creatives_count == 0`, and triggered Midnight Pullback at `>= 48h` post-scale when `current_cpa == 0.00`.
- **Track 2 Spec Synced**: `docs/ch7_meta_api_dashboard_spec.md` + appended to `SaaS MCP Software` Google Doc (`1yHeGbUpigwIUh3wXim1IebK8CkLEH5czQNS2CdEGdOY`).

## Agent Execution Discipline Ruleset (Ch 8–25 Token Optimization)
1. **2-Wave Chapter Loop**: Wave 1 (`P1–P3`), Wave 2 (`P4–P5` + all Gate C fixes + `pytest` + `git commit` + Track 2 Doc sync).
2. **Tool-Call Budget**: Max 3 tool calls per wave; bundle Gate A+B+C in `run_chX_wave.py` with single-line compact JSON (`< 1,500 chars`).
3. **File-Reading Budget**: Grep (`Select-String`/`rg`) first, read `<= 80` lines around target, never re-read seen lines.
4. **Subagent Cap**: Strictly forbidden for Gate A/B/C, single-file edits, or `pytest`.
5. **Fresh Chat Per Chapter**: Start each new Chapter in a fresh Antigravity conversation.
- **Next Up**: Chapter 8.


## Chapter 8 (Incrementality, MER/aMER/nCAC, Cannibalization, Lift & P&L Cashflow, 8.1–8.5) — PASSED (5/5, `eb68335`)
- **Live UI + Pure-Decimal Auditor Fixes (`chapter8_incrementality_mer_auditor.py`)**:
  - **8.1 Incrementality**: Checked consecutive-period spend-vs-store deltas (catching mid-window spikes), flagged `new_customer_revenue > total_store_revenue` and `1dV > total`, and warned on missing 7dC/1dV breakdown. Verified `Columns: Performance / Customize columns` in live Chrome.
  - **8.2 MER Ledger**: Flagged `new_customers_count == 0` with spend/new_rev and prevented `SCALE_ECOSYSTEM_HEALTHY` when issues exist.
  - **8.3 Cannibalization**: Expanded `_INACTIVE_STATUSES` to all 10 non-delivering statuses (`DRAFT..DISAPPROVED`). Verified `Breakdown -> Audience segments` and `Ad Set Audience` drawer.
  - **8.4 Lift Experiments**: Validated `holdout_pct` in `(0%, 25%]` for both `META_CONVERSION_LIFT` and `DIY_GEO_HOLDOUT`, and promoted `SEVERE_PLATFORM_OVERATTRIBUTION` (`< 0.50`) to failure issue.
  - **8.5 P&L & Cashflow**: Added `current_cpa == 0.00` + missing/0.00 ROAS telemetry warning and propagated `8.1`/`8.2`/`8.4` failures into `run_audit().scaling_blocked = True`.
- **Track 2 Spec Synced**: `docs/ch8_meta_api_dashboard_spec.md` + appended to `SaaS MCP Software` Google Doc (`1yHeGbUpigwIUh3wXim1IebK8CkLEH5czQNS2CdEGdOY`).
- **Next Up**: Chapter 9.


## Chapter 9 (Morning Triage, Optimization Cadence, Executive Dashboard, Panic Handling & 50-Pt Scorecard, 9.1–9.5) — PASSED (5/5, `4b20659`)
- **Live UI + Pure-Decimal Auditor Fixes (`chapter9_ops_dashboard_auditor.py`)**:
  - **9.1 Morning Triage**: Flagged `yesterday_new_customer_revenue > yesterday_backend_revenue`, added zero-`target_cpa` warning and `3d > 7d` telemetry integrity warning. Verified `Billing & payments` via `All tools` fallback.
  - **9.2 Optimization Cadence**: Killed 0-purchase `SANDBOX` ads at `>= 2x target_cpa` regardless of Hook/CTR; blocked `SCALE_20PCT` on unprofitable `MAIN` ads (`cpa_7d > break_even_cpa`), non-midnight hours, or missing Post ID preservation.
  - **9.3 Executive Dashboard & 9.4 Panic Handling**: Preserved inactive Stop-Loss warning before `METRIC_ANOMALY_INVESTIGATE` early return and failed `rolling_7d_roas == 0.00 & target_roas == 0.00`.
  - **9.5 50-Point Scorecard**: Warned when any of `1..50` points are omitted and propagated `9.2`/`9.3`/`9.4` failures into `run_audit().scaling_blocked = True`.
- **Track 2 Spec**: Saved to `docs/ch9_meta_api_dashboard_spec.md` & mirrored to `G:\My Drive\Meta\Automata` (Web Gemini Google Doc append timed out twice; sync to `SaaS MCP Software` in a fresh Web Gemini chat).
- **Next Up**: Chapter 10.


## Chapter 10 (Policy Firewall, BM Security, Appeal SOP, CFS Health & 2h Disaster Recovery, 10.1–10.5) — PASSED (5/5)
- **Live UI + Pure-Decimal Auditor Fixes (`chapter10_security_recovery_auditor.py`)**:
  - Verified live Chrome `Special Ad Categories`, `Ad setup`, `Destination` cards + `All tools` (`Ads Manager`, `Events Manager`, `Billing & payments`).
  - **10.3 Appeal SOP**: Required non-empty `ad_account_id`, `brand_name`, `website_url` for `appeal_ready=True` (warned `APPEAL_IDENTITY_INCOMPLETE` otherwise).
  - **10.5 Disaster Recovery**: Required `not page_banned` for `failover_completed=True` and propagated `page_banned` / `not sla_120m_met` to `run_audit().scaling_blocked=True`.
- **Reports & Track 2 Spec**: `docs/ch10_live_audit_report.md` & `docs/ch10_meta_api_dashboard_spec.md` synced to `G:\My Drive\Meta\Automata`.
- **Next Up**: Chapter 11.


## Chapter 11 (IAB Speed, Dynamic UTMs, Mobile Checkout, Gateway Attribution & Mobile UX, 11.1–11.5) — PASSED (5/5)
- **Live UI + Pure-Decimal Auditor Fixes (`chapter11_mobile_checkout_utm_speed_auditor.py`)**:
  - Verified live Chrome `New Sales Ad` `Destination` (`Website URL`) & `URL parameters` cards (`Edit Drawer Closed: True`).
  - **11.2 Dynamic UTMs**: Flagged full `http(s)://` URLs accidentally pasted into Meta's `URL parameters` box (`UTM_FULL_URL_IN_PARAMS_BOX`).
  - **11.5 Mobile UX**: Propagated `passed_checks_count < 7` into `run_audit().scaling_blocked = True` even when `pagespeed_lcp_seconds` is `None`.
- **Reports & Track 2 Spec**: `docs/ch11_live_audit_report.md` & `docs/ch11_meta_api_dashboard_spec.md` synced to `G:\My Drive\Meta\Automata`.
- **Next Up**: Chapter 12.

## Chapter 21 (System Governance, CFS, Privacy/LDU, Special Ad Categories & Billing, 21.1–21.4) — PASSED (50.0/50) + Engine Upgrades
- **Auditor Fixes (`chapter21_governance_cfs_privacy_billing_auditor.py`)**:
  - **21.1**: Added `_q2_floor()` (`ROUND_DOWN`) so `2.995` floors to `2.99` (`WARNING_ZONE`) instead of rounding up to `3.00 HEALTHY`; added `CH21_CFS_CPM_INFLATION_CONFIRMED` to `_CFS_BLOCK_CODES`.
  - **21.2**: Added `CH21_CCPA_REGION_PRIVACY_DISABLED` to `_PRIVACY_BLOCK_CODES`.
  - **21.3**: Added `CH21_SPECIAL_AD_RADIUS_MISSING` to `_SPECIAL_AD_BLOCK_CODES` and enforced fail-closed check when `category_required=True` and both `targeting_radius_miles` & `targeting_radius_km` are `None`.
  - **21.4**: Added `CH21_BUSINESS_INFO_UNVERIFIED` & `CH21_BANK_FACEBK_PREAPPROVAL_MISSING` to `_BILLING_BLOCK_CODES`.
- **Engine & Anti-Bot Learnings Added to `MetaAdsUiNavigator` (`meta_ads_ui_navigator.py`)**:
  - Added `safe_body_text(..., wait_for_text=...)` (null-safe `document.body.innerText` + SPA target-anchor wait so left-rail hydration never triggers premature empty parses).
  - Added `click_locator()` (`_human_box_point` + `_mgr._async_click`), multi-anchor `open_campaign_edit_drawer(wait_card_texts=...)`, and 1-call read-only parsers: `inspect_billing_hub()`, `inspect_business_support_home()`, and `inspect_special_ad_categories()` (verified live on `act_315927032853094` in 28s).
- **Live Report**: `docs/ch21_live_audit_report.md`; **Tests**: `tests/integration/test_chapter21_governance_cfs_privacy_billing_auditor.py` -> **6 passed in 1.02s**.
- **Next Up**: Chapter 22.

## Chapter 22 (Peak Season, Multi-Market, Marketing API & Crisis Playbook, 22.1–22.4) — PASSED (50.0/50)
- **Auditor Fixes (`chapter22_peak_season_multimarket_api_auditor.py`)**:
  - **22.1**: Added `CH22_PEAK_BID_CAP_OVER_RELAXED` to `_PEAK_BLOCK_CODES`.
  - **22.2**: Added `CH22_MULTIMARKET_UNKNOWN_TIER_MIX_RISK` when unmapped countries mix in an ad set + added localization blockers to `_MULTIMARKET_BLOCK_CODES`.
  - **22.3**: Clamped `hook_rate_pct` / `hold_rate_pct` to `_q2(Decimal("100"))` on denominator anomaly + added `CH22_API_INVENTORY_AUTOPAUSE_MISSING` & `CH22_API_POLL_INTERVAL_TOO_SLOW` to `_API_AUTOMATION_BLOCK_CODES`.
  - **22.4**: Set `triage_complete=False` on `CH22_CRISIS_CONNECT_RATE_LOW` + added 5 unresolved crisis triage codes to `_CRISIS_BLOCK_CODES`.
- **Live Report**: `docs/ch22_live_audit_report.md`; **Tests**: `tests/integration/test_chapter22_peak_season_multimarket_api_auditor.py` -> **7 passed**.
- **Next Up**: Chapter 23.

## Chapter 23 (2026 Modern Meta AI, Advanced Attribution & Creative Engineering, 23.1–23.7) — PASSED (50.0/50)
- **Auditor Fixes (`chapter23_modern_ai_attribution_creative_auditor.py`)**:
  - **23.1**: Unrounded `raw_discrepancy > 5.00%` check + `ROUND_UP` display (`5.001% -> 5.01%`) + `CH23_ATTRIBUTION_CRM_LEAD_DISCREPANCY_EXCEEDS_5PCT` in `_ATTRIBUTION_BLOCK_CODES`.
  - **23.2–23.4**: Added `CH23_VBL_SEED_INCLUDES_REFUNDS`, `CH23_GENAI_AUTO_MUSIC_CLASHES_WITH_VOICEOVER`, `CH23_OPPORTUNITY_SCORE_SPEND_SANDBOX_REC_APPLIED` to block sets + `_ANDROMEDA_MAX_CONCEPTS = 25` (`CH23_ANDROMEDA_CREATIVE_BLOAT_EXCEEDS_25`).
  - **23.5–23.7**: Unmasked `CH23_ROUTING_PROMO_CODE_CHECKOUT_UNVERIFIED` (`if` instead of `elif`), added 3 reservation cap/sequence codes to `_RESERVATION_BLOCK_CODES`, and added `CH23_AD_LIBRARY_NO_EVERGREEN_WINNERS_ANALYZED`.
- **Live Report**: `docs/ch23_live_audit_report.md`; **Tests**: `tests/integration/test_chapter23_modern_ai_attribution_creative_auditor.py` -> **8 passed**.
- **Next Up**: Chapter 24.

## Chapter 24 (Specialized Business Verticals & Enterprise Scaling, 24.1–24.6) — PASSED (50.0/50)
- **Auditor Fixes (`chapter24_specialized_verticals_enterprise_scaling_auditor.py`)**:
  - **24.1 & 24.4**: Added `_q2_floor()` (`ROUND_DOWN`) so `69.995% -> 69.99%` and `64.995% -> 64.99%` in messages; added POS SLA/match & B2B low-match/UTM-bridge codes to block sets.
  - **24.2, 24.3 & 24.5**: Added CPAS 0-SKU/ROAS, Travel dates, Commerce red feed errors, Retention cohort1 hard pitch, and 7d frequency cap exceeded to `*_BLOCK_CODES`.
  - **24.6**: Changed `elif` to `if` so `CH24_CLEAN_ROOM_RAW_PII_EXPOSED` never masks `CH24_CLEAN_ROOM_NOT_ENROLLED`; added `CH24_MMM_INSUFFICIENT_HISTORICAL_WEEKS` to `_MMM_CLEAN_ROOM_BLOCK_CODES`.
- **Live Report**: `docs/ch24_live_audit_report.md`; **Tests**: `tests/integration/test_chapter24_specialized_verticals_enterprise_scaling_auditor.py` -> **9 passed in 0.57s**.
- **Next Up**: Chapter 25 (Final Boss).

## Chapter 25 (Enterprise Governance, Billing & Marketing API v27.0, 25.1–25.4) — PASSED (50.0/50) — ALL 25 CHAPTERS COMPLETE
- **Auditor Fixes (`chapter25_enterprise_governance_billing_api_v27_auditor.py`)**:
  - Added `CH25_WARMUP_SIGNAL_NOT_CONNECTED`, `CH25_WARMUP_INSUFFICIENT_PAID_HISTORY`, `CH25_BILLING_DCC_CURRENCY_MISMATCH`, `CH25_SGTM_ROUTING_MISSING_LOOKUP_KEY`, `CH25_CUSTOM_CONVERSION_NOT_SELECTABLE_IN_ADSET`, `CH25_API_MISSING_ADVANTAGE_AUDIENCE_EXPLICIT`, and `CH25_API_BACKOFF_NOT_CONFIGURED` to `*_BLOCK_CODES`.
- **Live Report**: `docs/ch25_live_audit_report.md`; **Tests**: `tests/integration/test_chapter25_enterprise_governance_billing_api_v27_auditor.py` -> **7 passed in 0.97s**.
- **Status**: **Chapters 1–25 COMPLETE** (`docs/ch2_meta_api_dashboard_spec.md` through `docs/ch25_meta_api_dashboard_spec.md` + `SaaS MCP Software` Google Doc).
