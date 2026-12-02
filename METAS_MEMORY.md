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

