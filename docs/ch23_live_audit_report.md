# Chapter 23 Live Chrome + Modern Meta AI, Attribution & Creative Report

- **Ad Account**: `act_315927032853094`
- **Web Gemini Grade**: **50.0 / 50 (100%) — PASSED (Clean Sweep)**
- **Safety Posture**: Strictly read-only (`0` Publish clicks, `0` campaign/creative/library mutations)

---

## 1. Engine & Auditor Dual-Run Results (`Chapter23ModernAiAttributionCreativeAuditor`)

| Run / Probe | `overall_passed` | `scaling_blocked` | Key Verified Signals |
| --- | --- | --- | --- |
| **23.1 Probe A (`5.001%` Drift)** | `False` | `True` | Unrounded `raw_discrepancy > 5.00%` + `ROUND_UP` display (`5.01%`), `CH23_ATTRIBUTION_CRM_LEAD_DISCREPANCY_EXCEEDS_5PCT` |
| **23.1 Probe B (`40%` Lead Drift)** | `False` | `True` | `CH23_ATTRIBUTION_CRM_LEAD_DISCREPANCY_EXCEEDS_5PCT` blocks scaling |
| **23.2 Probe A (`30.00%` + `0.00%` VR)** | `False` | `False` | `CH23_VALUE_RULE_HIGH_LTV_SEGMENT_MISSING_BOOST` |
| **23.2 Probe B (Refund VBL Seed)** | `False` | `True` | `CH23_VBL_SEED_INCLUDES_REFUNDS` blocks scaling |
| **23.3 Probe A (`40` Concepts + `250/380/120`)** | `False` | `False` | `CH23_ANDROMEDA_CREATIVE_BLOAT_EXCEEDS_25`, inclusive `250/380/120` preserved |
| **23.3 Probe B (`379` Bottom + PAC)** | `False` | `True` | `CH23_ANDROMEDA_PAC_BREAKS_SCALING_POST_ID`, `CH23_REELS_SAFE_ZONE_VIOLATION` |
| **23.4 Probe A (Auto Music + VO)** | `False` | `True` | `CH23_GENAI_AUTO_MUSIC_CLASHES_WITH_VOICEOVER` |
| **23.4 Probe B (Opportunity Rec)** | `False` | `True` | `CH23_OPPORTUNITY_SCORE_SPEND_SANDBOX_REC_APPLIED` |
| **23.5 Probe A (`" united states "` + `4.00s`)** | `False` | `False` | Normalized `"US"`, `CH23_ROUTING_US_SHOPS_INAPP_CHECKOUT_DISABLED`, `CH23_ROUTING_SLOW_MOBILE_MISSING_INSTANT_EXPERIENCE` |
| **23.5 Probe B (Unattached Promo)** | `False` | `True` | Both `CH23_ROUTING_PROMO_CODE_NOT_ATTACHED` & `CH23_ROUTING_PROMO_CODE_CHECKOUT_UNVERIFIED` fire |
| **23.6 Probe A (`200k` vs `199,999`)** | `True` / `False` | `False` / `True` | `200,000` passes; `199,999` blocks (`CH23_RESERVATION_AUDIENCE_BELOW_200K`) |
| **23.6 Probe B (Breached Cap + 1-Step)** | `False` | `True` | `CH23_RESERVATION_FREQUENCY_CAP_BREACHED`, `CH23_RESERVATION_LOCKED_CPM_UNVERIFIED`, `CH23_RESERVATION_SEQUENCE_NEEDS_MIN_2_ADS` |
| **23.7 Probe A (`59d` = `0` Evergreen)** | `False` | `False` | `CH23_AD_LIBRARY_NO_EVERGREEN_WINNERS_ANALYZED` |
| **23.7 Probe B (`60d` + EU DSA Missing)** | `False` | `False` | `evergreen_winner_count=1`, `CH23_AD_LIBRARY_EVERGREEN_5POINT_XRAY_INCOMPLETE` |
| **Empty Telemetry Probe** | `True` | `False` | `warnings`: `"Chapter 23 Modern Meta AI, Attribution & Creative audit skipped: no telemetry sections provided."` |

---

## 2. Live Chrome CDP UI Verification (`http://127.0.0.1:9224`)

1. **23.1–23.5 Ad Set & Ad Edit Drawer**: Opened (`hydrated_card_text="Campaign bid strategy"`), verified `Value rules` ("Tell us how much certain audiences, conversion locations and placements are worth to your business... Create a rule set"), closed cleanly (`drawer_closed=True`, `publish_draft_modal_dismissed=True`).
2. **23.4 Account Overview & Opportunity Score**: `https://adsmanager.facebook.com/adsmanager/manage/accounts?act=315927032853094` -> `Opportunity score: 100`, `Set up auto-apply` visible (off).
3. **23.7 Meta Ad Library Public X-Ray**: `https://www.facebook.com/ads/library/?active_status=active&ad_type=all&country=US&q=shopify&search_type=keyword_unordered` -> `~12,000 results`, `Library ID: 1586196813553553`, `Started running on Oct 31, 2026`.

---

## 3. Code Upgrades Landed & Verified

- **`src/cortexa/session/chapter23_modern_ai_attribution_creative_auditor.py`**:
  - Unrounded `raw_discrepancy > 5.00%` check + `ROUND_UP` display, `_ANDROMEDA_MAX_CONCEPTS = 25` bloat guard, independent promo code checkout check, `CH23_AD_LIBRARY_NO_EVERGREEN_WINNERS_ANALYZED`, and promoted 8 critical codes into `*_BLOCK_CODES`.
- **Tests**: `py -m pytest tests/integration/test_chapter23_modern_ai_attribution_creative_auditor.py -v` -> **8 passed**.
