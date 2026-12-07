# Chapter 16 Meta API & Dashboard Specification — ITP, Bot Filtering, CRM & EMQ 9.0+

**Module:** `cortexa.session.chapter16_itp_bot_crm_emq_auditor.Chapter16ItpBotCrmEmqAuditor`  
**Precision:** Pure `Decimal` (`ROUND_HALF_UP`, `allow_inf_nan=False`), zero binary `float`.

## 1. Audited Telemetry Contracts
- **16.1 `SafariItpCookieInput` -> `SafariItpCookieReport`**: First-party server-set `_fbp` & `_fbc` (`HttpOnly`, `Secure`, `180d = 15552000s` TTL), Stape Cookie Keeper / sGTM Cookie Extender, valid `cookie_domain`, `?fbclid=` `_fbc` generation.
- **16.2 `BotTrafficFilterInput` -> `BotTrafficFilterReport`**: 3-layer bot defense (`navigator.webdriver` + UA regex blocking exception on Web GTM, Server UA header filter on CAPI, `>= 1000ms` delay / scroll trigger) & `pixel_poisoning_detected` guard.
- **16.3 `CrmWebhookPipelineInput` -> `CrmWebhookPipelineReport`**: COD return-rate guard (`>= 15%`), DB persistence of `_fbp`/`_fbc`/`client_ip_address`, `action_source="system_generated"`, `<= 168h` freshness, 3-char uppercase ISO currency, HTTP `200` verification.
- **16.4 `EmqEngineeringInput` -> `EmqEngineeringReport`**: `Purchase/Lead >= 8.50` (ideal `9.00+`), `IC >= 7.00`, `VC/ATC >= 5.50`, 6 mandatory Purchase param groups (`>= 95%` target, `90%–94.99%` warning band), real `client_ip_address` (zero server IP leak), upper-funnel `user_data` cookie persistence.
- **16.5 `LiveThreeTabDebugInput` -> `LiveThreeTabDebugReport`**: 3-Tab parity (DevTools -> sGTM Preview -> Meta Test Events), credential whitespace trim, zero `prod_test_event_code_present`, Traffic Allow-List, zero Cloudflare Orange Cloud IP collapse, and unified `run_audit()` `scaling_blocked` propagation.
