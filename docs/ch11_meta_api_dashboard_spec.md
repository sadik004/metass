# Track 2: Standalone Meta Ads API Diagnostic Dashboard — Chapter 11 (`11.1–11.5`)

> **Architecture:** Pure FastAPI + Official Meta Graph API `v27.0` + Pure `Decimal` (`ROUND_HALF_UP`). **Zero Cortexa MCP, Zero Browser Automation.**

## Phase-1 Read-Only Diagnostic Routes (`Chapter11MobileCheckoutUtmSpeedAuditor`)
- `11.1` `POST /api/v1/diagnostics/ch11/iab-speed` -> `audit_iab_speed` (`landing_page_views / outbound_clicks` Connect Rate `>=75%`, LCP `<=2.5s`, redirect chain, hero WebP `<150KB`, popup delay)
- `11.2` `POST /api/v1/diagnostics/ch11/dynamic-utm` -> `audit_dynamic_utm` (blocks full URL or leading `?` in URL params box, enforces 6-param ID-lock macros, flags unresolved `{{...}}`)
- `11.3` `POST /api/v1/diagnostics/ch11/mobile-checkout` -> `audit_mobile_checkout` (IC->Purchase `>=20%`/`30%`, guest checkout, `<=5` fields, no surprise shipping, `<60s` completion)
- `11.4` `POST /api/v1/diagnostics/ch11/gateway-attribution` -> `audit_gateway_attribution` (GA4 unwanted referrals, pending-order `utm/_fbp/_fbc`, webhook CAPI Purchase, `<=5%` referral share)
- `11.5` `POST /api/v1/diagnostics/ch11/mobile-ux` -> `audit_mobile_ux_checklist` (10-point mobile UX checklist + LCP/CLS Core Web Vitals; `<7/10` blocks scaling)

```python
CHAPTER_DIAGNOSTIC_REGISTRY["chapter_11"] = {
    "chapter_id": "chapter_11",
    "title": "IAB Connect Rate, Dynamic UTMs, Mobile Checkout, Gateway Attribution & Mobile UX",
    "auditor_class": "Chapter11MobileCheckoutUtmSpeedAuditor",
    "api_version": "v27.0",
    "phase1_detect_routes": [
        {"section": "11.1", "method": "POST", "path": "/api/v1/diagnostics/ch11/iab-speed", "auditor_method": "audit_iab_speed"},
        {"section": "11.2", "method": "POST", "path": "/api/v1/diagnostics/ch11/dynamic-utm", "auditor_method": "audit_dynamic_utm"},
        {"section": "11.3", "method": "POST", "path": "/api/v1/diagnostics/ch11/mobile-checkout", "auditor_method": "audit_mobile_checkout"},
        {"section": "11.4", "method": "POST", "path": "/api/v1/diagnostics/ch11/gateway-attribution", "auditor_method": "audit_gateway_attribution"},
        {"section": "11.5", "method": "POST", "path": "/api/v1/diagnostics/ch11/mobile-ux", "auditor_method": "audit_mobile_ux_checklist"},
    ],
    "phase2_hitl_action_routes": [
        {"action_id": "apply-dynamic-utm-template", "method": "POST", "path": "/api/v1/actions/ch11/apply-utms", "default_status": "PAUSED"},
        {"action_id": "strip-redirect-chain-url", "method": "POST", "path": "/api/v1/actions/ch11/fix-destination-url", "default_status": "PAUSED"},
    ],
}
```
