# Chapter 13 Live Audit Report — Automated Rules, Alerts & Spend Velocity Guardrails

**Ad Account:** `act_315927032853094`  
**Auditor:** `Chapter13AutomationVelocityAuditor` ([chapter13_automation_velocity_guardrail_auditor.py](file:///e:/Automata/src/cortexa/session/chapter13_automation_velocity_guardrail_auditor.py))  
**Gemini Graded Score:** **49.0 / 50 (98%) — PASSED (5/5)**  
**Navigator Upgrade:** `MetaAdsUiNavigator.open_all_tools_item()` & `navigate_rules_tab()` verified in live Chrome CDP + `tests/integration/test_meta_ads_ui_navigator.py` (`3 passed`)

---

## Verified Problem Results (Live UI + Pure `Decimal` Dual-Run)

| Problem | Section | Clean / Fixed Result | Broken / Trap Result | Score |
| :--- | :--- | :--- | :--- | :--- |
| **13.1** | Rules Architecture | `[GUARDRAIL] DryRun_Intraday_StopLoss_TEST`, `SEND_NOTIFICATION_ONLY`, `SEMI_HOURLY`, `passed=True` (cancelled cleanly) | Zero-rules `$320/day` -> `RULES_REQUIRED_FOR_SPEND_OVER_100`; broken rules populate all 4 defect arrays (7 findings, `passed=False`) | **9.5 / 10** |
| **13.2** | Stop-Loss & Auto-Revive | Live modal `All active ads` + `Today` + `Spent > $60` + `SEMI_HOURLY`; `auto_revive_candidate_ids=["ad_revive_win"]`, `passed=True` | `1.50x` multiplier + wrong schedules + 3 bleeders (`ad_test_bleed`, `ad_scale_bleed`, `ad_scale_zero`), 6 findings, `passed=False` | **9.5 / 10** |
| **13.3** | Winning Ad Scaling | Live modal `15%`, `$1000.00` cap, `Once daily`, `DAILY` (`SEMI_HOURLY=False`); `1058.00 -> 1000.00` (`was_capped=True`), `passed=True` | `CONTINUOUSLY` infinite-loop risk + missing caps + scope/inventory violations, 9 findings, `passed=False` | **10 / 10** |
| **13.4** | Velocity Breakers & Billing ASL | Live Billing Hub ASL readback (`UNSET`, Meta daily cap `$300.00`, `ARS`); fixed `cpm_ceiling_usd=30.00`, `passed=True` | Catches `adset_sitedown`, derived `$38.00` `adset_cpm_spike`, `camp_typo`, and 3 alert/ASL gaps (6 findings, `passed=False`) | **10 / 10** |
| **13.5** | 24/7 Monitoring & Conflict | Live `Activity` tab (`0` rules); 5 `CORE_FIVE_RULES`, zero false positive on `CONTINUOUSLY TURN_OFF` + `DAILY TURN_ON` Auto-Revive, `passed=True` | Missing 3 core rules, bloat `18 > 15`, wildcard `""` `DAILY` conflict caught on `SCALE` & `TEST`, unified `run_audit()` `24 -> 0`, `passed=False` | **10 / 10** |
