# Track 2: Standalone Meta Ads API Diagnostic Dashboard — Chapter 10 (`10.1–10.5`)

> **Architecture:** Pure FastAPI + Official Meta Graph API `v27.0` + Pure `Decimal` (`ROUND_HALF_UP`). **Zero Cortexa MCP, Zero Browser Automation.**

## Phase-1 Read-Only Diagnostic Routes (`Chapter10SecurityRecoveryAuditor`)
- `10.1` `POST /api/v1/diagnostics/ch10/policy-firewall` -> `audit_policy_firewall` (creative copy/OCR regex, before/after split, circumventing-systems duplicate check, landing page compliance)
- `10.2` `POST /api/v1/diagnostics/ch10/bm-security` -> `audit_bm_security` (2FA, Business Verification, 2+ Full Control Admins, Holding BM Vault vs Operational BM separation, Backup Ad Account & Pixel)
- `10.3` `POST /api/v1/diagnostics/ch10/appeal-sop` -> `audit_appeal_sop` (deleted rejected ads, clean LP, 24–72h cooldown, required real brand/website/account identity)
- `10.4` `POST /api/v1/diagnostics/ch10/cfs-health` -> `audit_cfs_health` (`>=3.0` HEALTHY, `2.0–2.9` WARNING, `<2.0` DELIVERY_PENALTY, `<1.0` PERMANENT_BAN_RISK)
- `10.5` `POST /api/v1/diagnostics/ch10/disaster-recovery` -> `audit_disaster_recovery` (5-step 120m failover SLA, clean backup card & Page/Pixel check)

```python
CHAPTER_DIAGNOSTIC_REGISTRY["chapter_10"] = {
    "chapter_id": "chapter_10",
    "title": "Ad Policy Firewall, BM Security, Appeal SOP, CFS Health & 2-Hour Disaster Recovery",
    "auditor_class": "Chapter10SecurityRecoveryAuditor",
    "api_version": "v27.0",
    "phase1_detect_routes": [
        {"section": "10.1", "method": "POST", "path": "/api/v1/diagnostics/ch10/policy-firewall", "auditor_method": "audit_policy_firewall"},
        {"section": "10.2", "method": "POST", "path": "/api/v1/diagnostics/ch10/bm-security", "auditor_method": "audit_bm_security"},
        {"section": "10.3", "method": "POST", "path": "/api/v1/diagnostics/ch10/appeal-sop", "auditor_method": "audit_appeal_sop"},
        {"section": "10.4", "method": "POST", "path": "/api/v1/diagnostics/ch10/cfs-health", "auditor_method": "audit_cfs_health"},
        {"section": "10.5", "method": "POST", "path": "/api/v1/diagnostics/ch10/disaster-recovery", "auditor_method": "audit_disaster_recovery"},
    ],
    "phase2_hitl_action_routes": [
        {"action_id": "delete-rejected-ads", "method": "POST", "path": "/api/v1/actions/ch10/delete-rejected", "default_status": "PAUSED"},
        {"action_id": "activate-backup-failover", "method": "POST", "path": "/api/v1/actions/ch10/backup-failover", "default_status": "PAUSED"},
    ],
}
```
