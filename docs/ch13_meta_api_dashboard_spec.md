# Chapter 13 Meta API & Dashboard Specification — Automated Rules & Velocity Guardrails

**Module:** `cortexa.session.chapter13_automation_velocity_guardrail_auditor.Chapter13AutomationVelocityAuditor`  
**Precision:** Pure `Decimal` (`ROUND_HALF_UP`, `allow_inf_nan=False`), zero binary `float`.

## 1. Audited Telemetry Contracts
- **13.1 `AutomatedRulesArchitectureInput` -> `AutomatedRulesArchitectureReport`**: Daily spend `>= $100.00` requires active rules, `[GUARDRAIL]` prefix, `ACCOUNT_DEFAULT` attribution, email notification enabled, and `>= 3` days `SEND_NOTIFICATION_ONLY` dry-run before `TURN_OFF` / `ADJUST_BUDGET`.
- **13.2 `StopLossInput` -> `StopLossReport`**: Intraday `[TEST]` rule (`CONTINUOUSLY`, `>= 2.50x` Target CPA, `< 1` purchase), 3-day trailing `[SCALE]` rule (`DAILY`, `3d CPA > break_even_cpa` or `0` purchases), and `auto_revive_candidate_ids` (`is_active=False` & `last_7d_roas > target_roas`).
- **13.3 `ScalingRulesInput` -> `ScalingRulesReport`**: Hard-ban `CONTINUOUSLY` scaling (`SCALING_CONTINUOUS_INFINITE_LOOP_RISK`), enforce `max_daily_budget_cap_usd`, `SURFING_3PM` (`ONCE_DAILY`, `+10%..15%`), `MIDNIGHT_3D` (`ONCE_EVERY_3_DAYS`, `<= +20%`), and exact capped `ScalingDecisionDTO`.
- **13.4 `VelocityBreakerInput` -> `VelocityBreakerReport`**: Site-Down (`spend > $40`, `clicks > 30`, `LPV < 3`), CPM Spike (`impressions > 2000`, derived or explicit `CPM > 3x` baseline / `$35`), Budget Typo (`budget > $1500`, `spend > $800`, `ROAS < 1.50`), ASL & alert checks. Accepts `adsets` or `ad_sets` via `AliasChoices` (rejecting ambiguous simultaneous input).
- **13.5 `MonitoringChecklistInput` -> `MonitoringChecklistReport`**: `CORE_FIVE_RULES` coverage, `total_rule_count <= 15`, wildcard `""` `TURN_ON`/`TURN_OFF` conflict detection, and unified `run_audit()` `scaling_blocked` enforcement.
