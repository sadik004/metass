# Chapter 23 — Track 2 Standalone Meta API v27.0 Diagnostic Dashboard Spec
**Scope:** 2026 Modern Meta AI, Advanced Attribution & Creative Engineering (`23.0–23.8`)  
**Architecture:** 100% Pure FastAPI + Official Meta Graph API `v27.0` + Button-Driven SaaS UI (Zero MCP, Zero Browser Automation)  
**Verified Baseline:** `Chapter23ModernAiAttributionCreativeAuditor` (`src/cortexa/session/chapter23_modern_ai_attribution_creative_auditor.py`, `50.0 / 50`, `8/8` pytest in `1.22s`, zero `arch_gate` violations, `ROUND_UP` `"5.01%"` display polish)  
**Reference Docs:** [Meta Marketing API v27.0 Reference](https://developers.facebook.com/docs/marketing-api/reference/v27.0/)

---

## 23.0 Architecture & Verified Live Baseline (`act_315927032853094`)

- **Execution Model:** Pure Python 3.12 + Pydantic v2 (`ConfigDict(extra="ignore", frozen=True)`) + pure `Decimal` math (`allow_inf_nan=False`, zero `float`). All mutation actions default to `PAUSED` / dry-run preview with explicit human approval.
- **API vs. UI Split:** Every telemetry point exposed by Meta Graph API `v27.0` is fetched via System User token (`ads_read`, `ads_management`, `business_management`). Non-API surfaces are rendered as **UI-Only / Guided Checklist (No Graph API Endpoint)** cards with deep links.
- **Live Read-Only Verification Baseline (`act_315927032853094`, 0 Publish clicks):**
  - Ad Set Edit Drawer: `Value rules` (*"Tell us how much certain audiences, conversion locations and placements are worth to your business... Create a rule set"*) verified; `Attribution setting` sits under collapsed `Show more options`; `Advantage+ creative` / `Promo codes` appear once ad media is attached.
  - Account Overview: `Opportunity score: 100`, `Set up auto-apply` visible and OFF.
  - Meta Ad Library Public X-Ray: US active query `shopify` returned `~12,000 results` (e.g., `Library ID: 1586196813553553`, `Started running on Oct 31, 2026`).

---

## 23.1 Incremental Attribution, 1-Day Engaged-View & First vs. All Conversions

| Diagnostic Dimension | Pure Meta Graph API v27.0 Endpoint & Fields | Fail-Closed Rule / Threshold | UI-Only / Guided Checklist (No Graph API Endpoint) |
| :--- | :--- | :--- | :--- |
| Incremental Attribution & Repeat Cannibalization | `GET /{ad_account_id}/insights?fields=spend,actions,action_values` + `GET /{campaign_id}?fields=objective` | Spend `>= $15,000.00/mo` + eligible without enabled/A-B test emits `CH23_ATTRIBUTION_INCREMENTAL_NOT_ENABLED_OR_TESTED`; repeat share `>= 35.00%` emits `CH23_ATTRIBUTION_HIGH_REPEAT_CANNIBALIZATION_RISK`; `incremental_amer < standard_amer` emits `CH23_ATTRIBUTION_INCREMENTAL_TEST_UNDERPERFORMING`. | Verify Incremental Attribution toggle under Ad Set `Attribution setting` (`Show more options`). |
| First vs. All Conversions | `GET /{adset_id}?fields=attribution_spec,promoted_object` | `Lead` / `StartTrial` / `CompleteRegistration` `!= FIRST_CONVERSION` blocks (`CH23_ATTRIBUTION_LEAD_ALL_CONVERSIONS_INFLATION`); `Purchase != ALL_CONVERSIONS` blocks (`CH23_ATTRIBUTION_PURCHASE_FIRST_CONVERSION_UNDERCOUNT`). | Confirm conversion count setting in Ad Set edit drawer matches funnel type. |
| 1-Day Engaged-View | `GET /{adset_id}?fields=attribution_spec` | Sales campaigns `>= $15,000.00/mo` without 1-Day Engaged-View emit `CH23_ATTRIBUTION_ENGAGE_THROUGH_1D_DISABLED`. | Review video-assisted conversions in Ads Manager attribution breakdown. |
| CRM vs. Ads Manager Lead Parity | `GET /{ad_account_id}/insights?fields=actions` + SaaS CRM webhook count | Unrounded `raw_discrepancy = (abs(ads - crm) * 100) / crm > 5.00%` blocks (`CH23_ATTRIBUTION_CRM_LEAD_DISCREPANCY_EXCEEDS_5PCT`); display quantized with `ROUND_UP` (`5.001% -> "5.01%"`). | Audit CRM webhook deduplication when drift exceeds `5.00%`. |

**Blocking Codes (`_ATTRIBUTION_BLOCK_CODES`):**
`CH23_ATTRIBUTION_LEAD_ALL_CONVERSIONS_INFLATION`, `CH23_ATTRIBUTION_PURCHASE_FIRST_CONVERSION_UNDERCOUNT`, `CH23_ATTRIBUTION_CRM_LEAD_DISCREPANCY_EXCEEDS_5PCT`

---

## 23.2 Advantage+ Value Rules & Value-Based Lookalike (VBL) Seed Engineering

| Diagnostic Dimension | Pure Meta Graph API v27.0 Endpoint & Fields | Fail-Closed Rule / Threshold | UI-Only / Guided Checklist (No Graph API Endpoint) |
| :--- | :--- | :--- | :--- |
| Liquidity Preservation | `GET /{campaign_id}/adsets?fields=id,name,targeting` | Splitting segments into separate ad sets blocks (`CH23_VBL_SEPARATE_ADSETS_LIQUIDITY_FRAGMENTED`). | Consolidate segments inside Broad/ASC campaigns using Value Rules. |
| Special Ad Category Guard | `GET /{campaign_id}?fields=special_ad_categories` + Value Rules config | `AGE` or `GENDER` Value Rules under Special Ad Category block (`CH23_VALUE_RULE_INVALID_FOR_SPECIAL_AD_CATEGORY`). | Confirm Ad Set `Value rules` (`Create a rule set`) exclude restricted demographics. |
| CM2 / ROAS Multipliers | `GET /{ad_account_id}/insights?breakdowns=age,gender,region,device_platform` | Delta `>= +30.00%` without positive multiplier (`> 0.00%`) emits `CH23_VALUE_RULE_HIGH_LTV_SEGMENT_MISSING_BOOST`; delta `<= -20.00%` without negative throttle (`< 0.00%`) emits `CH23_VALUE_RULE_LOW_MARGIN_SEGMENT_NOT_THROTTLED`. | Review segment margin deltas quarterly before updating rule sets. |
| VBL Seed Hygiene | `GET /{custom_audience_id}?fields=subtype,lookalike_spec,retention_days` + SaaS upload validator | Lookback outside `180–365d` emits `CH23_VBL_SEED_LOOKBACK_OUT_OF_RANGE`; missing Net LTV/CM2 blocks (`CH23_VBL_SEED_MISSING_NET_LTV_OR_CM2`); including refunds blocks (`CH23_VBL_SEED_INCLUDES_REFUNDS`); missing `1%` / `1%-3%` tiers emits `CH23_VBL_PERCENTAGES_MISSING`. | Confirm Shopify/CRM export strips refunded and cancelled orders before upload. |

**Blocking Codes (`_VALUE_VBL_BLOCK_CODES`):**
`CH23_VBL_SEPARATE_ADSETS_LIQUIDITY_FRAGMENTED`, `CH23_VALUE_RULE_INVALID_FOR_SPECIAL_AD_CATEGORY`, `CH23_VBL_SEED_MISSING_NET_LTV_OR_CM2`, `CH23_VBL_SEED_INCLUDES_REFUNDS`

---

## 23.3 Andromeda Creative Library, Media Breakdown & Reels Safe Zones

| Diagnostic Dimension | Pure Meta Graph API v27.0 Endpoint & Fields | Fail-Closed Rule / Threshold | UI-Only / Guided Checklist (No Graph API Endpoint) |
| :--- | :--- | :--- | :--- |
| Andromeda Concept Band (`12–25`) | `GET /{adset_id}/ads?fields=id,name,creative,effective_status` + SaaS concept tags | `< 12` concepts emits `CH23_ANDROMEDA_CREATIVE_DIVERSITY_LOW`; `> 25` concepts emits `CH23_ANDROMEDA_CREATIVE_BLOAT_EXCEEDS_25`. | Maintain `12–25` distinct psychological concepts per scaling campaign. |
| Copy Mix & Media Breakdown | `GET /{ad_id}?fields=creative{object_story_spec,asset_feed_spec}` | Missing short/medium/long copy emits `CH23_ANDROMEDA_COPY_LENGTH_MIX_INCOMPLETE`; Flexible/Dynamic ads without Media breakdown audit emit `CH23_ANDROMEDA_MEDIA_BREAKDOWN_UNCHECKED`. | Inspect `Breakdown > Dynamic Creative Element > Media` in Ads Manager. |
| PAC vs. Scaling Post ID | `GET /{ad_id}?fields=creative{effective_object_story_id,asset_feed_spec}` | PAC enabled on scaling winning ad blocks (`CH23_ANDROMEDA_PAC_BREAKS_SCALING_POST_ID`). | Supply clean `4:5` + `9:16` assets to preserve Post ID social proof. |
| 9:16 Reels Safe Zones | SaaS media metadata / pixel-margin inspector | Inclusive minimums: `top >= 250px`, `bottom >= 380px`, `right >= 120px`. Any `1px` breach blocks (`CH23_REELS_SAFE_ZONE_VIOLATION`). | Preview `9:16` Reels overlay in Ads Manager before publishing. |

**Blocking Codes (`_CREATIVE_BLOCK_CODES`):**
`CH23_ANDROMEDA_PAC_BREAKS_SCALING_POST_ID`, `CH23_REELS_SAFE_ZONE_VIOLATION`

---

## 23.4 Advantage+ Creative GenAI Guardrails & Opportunity Score Filtering

| Diagnostic Dimension | Pure Meta Graph API v27.0 Endpoint & Fields | Fail-Closed Rule / Threshold | UI-Only / Guided Checklist (No Graph API Endpoint) |
| :--- | :--- | :--- | :--- |
| Advantage+ GenAI Toggles | `GET /{ad_id}?fields=creative{degrees_of_freedom_spec}` | Image/Background Generation ON blocks (`CH23_GENAI_IMAGE_BACKGROUND_ENABLED`); Text Improvements / AI Copy Swap ON blocks (`CH23_GENAI_TEXT_COPY_SWAP_ENABLED`); Auto Music ON with custom voiceover blocks (`CH23_GENAI_AUTO_MUSIC_CLASHES_WITH_VOICEOVER`). | Scroll all Ad Preview variations (`CH23_GENAI_PREVIEW_VARIATIONS_UNVERIFIED` if unchecked); safe touchups / relevant comments allowed. |
| Opportunity Score & Auto-Apply Trap | `GET /{ad_account_id}/recommendations` (where exposed) + SaaS governance state | Auto-Apply All ON blocks (`CH23_OPPORTUNITY_SCORE_AUTO_APPLY_ALL_TRAP`); applying unfiltered spend/sandbox recs blocks (`CH23_OPPORTUNITY_SCORE_SPEND_SANDBOX_REC_APPLIED`). | Check Account Overview `Opportunity score` (`0–100`) and confirm `Set up auto-apply` remains OFF. |

**Blocking Codes (`_GENAI_BLOCK_CODES`):**
`CH23_GENAI_IMAGE_BACKGROUND_ENABLED`, `CH23_GENAI_TEXT_COPY_SWAP_ENABLED`, `CH23_GENAI_AUTO_MUSIC_CLASHES_WITH_VOICEOVER`, `CH23_OPPORTUNITY_SCORE_AUTO_APPLY_ALL_TRAP`, `CH23_OPPORTUNITY_SCORE_SPEND_SANDBOX_REC_APPLIED`

---

## 23.5 Modern Formats & Destination Routing

| Diagnostic Dimension | Pure Meta Graph API v27.0 Endpoint & Fields | Fail-Closed Rule / Threshold | UI-Only / Guided Checklist (No Graph API Endpoint) |
| :--- | :--- | :--- | :--- |
| US Website & Shop Destination | `GET /{adset_id}?fields=destination_type,targeting{geo_locations}` | Region aliases (`"US"`, `"USA"`, `"UNITED STATES"`) normalize to `"US"`; missing Website and Shop emits `CH23_ROUTING_US_SHOPS_INAPP_CHECKOUT_DISABLED`. | Verify Commerce Manager Shop checkout health for US traffic. |
| Threads Placement & Reminder Ads | `GET /{adset_id}?fields=targeting{publisher_platforms,threads_positions}` + `GET /{ad_id}?fields=creative` | Threads enabled without `4:5` + `1:1` assets emits `CH23_ROUTING_THREADS_MISSING_4X5_OR_1X1_ASSETS`; product drop without Reminder Ad emits `CH23_ROUTING_LAUNCH_REMINDER_AD_MISSING`. | Check Threads Feed crop and Reminder Ad push timing. |
| Promo Code Auto-Apply | `GET /{ad_id}?fields=creative{call_to_action}` + SaaS checkout verifier | Active promo not attached emits `CH23_ROUTING_PROMO_CODE_NOT_ATTACHED`; unverified checkout auto-apply blocks independently (`CH23_ROUTING_PROMO_CODE_CHECKOUT_UNVERIFIED`) even when unattached. | Test auto-applied promo code on live checkout URL. |
| Slow Mobile Load & Instant Experience | SaaS mobile Lighthouse/TTFB probe + `GET /{ad_id}?fields=creative{object_story_spec}` | Mobile load `>= 4.00s` (inclusive) without Instant Experience emits `CH23_ROUTING_SLOW_MOBILE_MISSING_INSTANT_EXPERIENCE`. | Validate Instant Experience (Canvas) load speed on mobile preview. |

**Blocking Codes (`_ROUTING_BLOCK_CODES`):**
`CH23_ROUTING_PROMO_CODE_CHECKOUT_UNVERIFIED`

---

## 23.6 Reservation Buying & Ad Sequencing

| Diagnostic Dimension | Pure Meta Graph API v27.0 Endpoint & Fields | Fail-Closed Rule / Threshold | UI-Only / Guided Checklist (No Graph API Endpoint) |
| :--- | :--- | :--- | :--- |
| Reservation Objective & 200k Floor | `GET /{campaign_id}?fields=buying_type,objective` + `GET /{adset_id}?fields=targeting,rf_prediction_id` | Objective not in `{AWARENESS, ENGAGEMENT}` blocks (`CH23_RESERVATION_INVALID_OBJECTIVE`); audience `< 200,000` blocks (`CH23_RESERVATION_AUDIENCE_BELOW_200K`; `200,000` inclusive passes). | Verify Predicted Reach and Locked CPM in Reservation planner (`CH23_RESERVATION_LOCKED_CPM_UNVERIFIED` if unchecked). |
| Frequency Cap & Ad Sequencing | `GET /{adset_id}?fields=frequency_control_specs,pacing_type` + `GET /{ad_account_id}/insights?fields=frequency` | Missing cap blocks (`CH23_RESERVATION_FREQUENCY_CAP_MISSING`); `actual_frequency > cap` blocks (`CH23_RESERVATION_FREQUENCY_CAP_BREACHED`); sequencing on `AUCTION` blocks (`CH23_RESERVATION_SEQUENCING_REQUIRES_RESERVATION_BUYING`); sequence `< 2` steps blocks (`CH23_RESERVATION_SEQUENCE_NEEDS_MIN_2_ADS`). | Confirm creative sequence order before locking Reservation buy. |

**Blocking Codes (`_RESERVATION_BLOCK_CODES`):**
`CH23_RESERVATION_INVALID_OBJECTIVE`, `CH23_RESERVATION_AUDIENCE_BELOW_200K`, `CH23_RESERVATION_FREQUENCY_CAP_MISSING`, `CH23_RESERVATION_FREQUENCY_CAP_BREACHED`, `CH23_RESERVATION_SEQUENCE_NEEDS_MIN_2_ADS`, `CH23_RESERVATION_SEQUENCING_REQUIRES_RESERVATION_BUYING`

---

## 23.7 Meta Ad Library Funnel X-Ray & Competitive Intelligence

| Diagnostic Dimension | Pure Meta Graph API v27.0 Endpoint & Fields | Fail-Closed Rule / Threshold | UI-Only / Guided Checklist (No Graph API Endpoint) |
| :--- | :--- | :--- | :--- |
| Competitor Coverage & 60+ Day Evergreen Winners | `GET /ads_archive?ad_reached_countries=...&search_terms=...&fields=id,ad_delivery_start_time,eu_total_reach` | `< 5` competitors emits `CH23_AD_LIBRARY_COMPETITORS_BELOW_5`; `0` ads `>= 60` days active fails closed (`CH23_AD_LIBRARY_NO_EVERGREEN_WINNERS_ANALYZED`). | Cross-check active ad count and `Started running on ...` dates in public Meta Ad Library. |
| 5-Point X-Ray, EU DSA & Originality Gate | SaaS structured X-ray record + EU DSA reach field | Missing 3s hook, format, offer, LP URL, or EU DSA reach (`eu_uk_target=True`) emits `CH23_AD_LIBRARY_EVERGREEN_5POINT_XRAY_INCOMPLETE`; `< 3` modular sandbox concepts emits `CH23_AD_LIBRARY_MODULAR_SANDBOX_CONCEPTS_BELOW_3`; verbatim copy blocks (`CH23_AD_LIBRARY_VERBATIM_COPY_VIOLATION`). | Review creative swipe file to guarantee original hooks/scripts before production. |

**Blocking Codes (`_AD_LIBRARY_BLOCK_CODES`):**
`CH23_AD_LIBRARY_VERBATIM_COPY_VIOLATION`

---

## 23.8 Pure-Decimal Report Card JSON & Registry Entry

### Sample Report Card Payload (`Decimal`-Serialized Strings)

```json
{
  "chapter": "chapter_23",
  "account_id": "act_315927032853094",
  "api_version": "v27.0",
  "overall_passed": false,
  "scaling_blocked": true,
  "sections": {
    "23.1_incremental_attribution": {
      "passed": false,
      "lead_discrepancy_pct": "5.01",
      "codes": ["CH23_ATTRIBUTION_CRM_LEAD_DISCREPANCY_EXCEEDS_5PCT"]
    },
    "23.2_value_rules_and_vbl": {
      "passed": false,
      "vbl_seed_compliant": false,
      "codes": ["CH23_VBL_SEED_INCLUDES_REFUNDS"]
    },
    "23.3_andromeda_creative_library": {
      "passed": false,
      "concept_count": 40,
      "reels_safe_zones_valid": true,
      "codes": ["CH23_ANDROMEDA_CREATIVE_BLOAT_EXCEEDS_25"]
    },
    "23.4_genai_and_opportunity_score": {
      "passed": false,
      "opportunity_score": 100,
      "codes": ["CH23_GENAI_AUTO_MUSIC_CLASHES_WITH_VOICEOVER"]
    },
    "23.5_destination_routing": {
      "passed": false,
      "market_region": "US",
      "codes": [
        "CH23_ROUTING_PROMO_CODE_NOT_ATTACHED",
        "CH23_ROUTING_PROMO_CODE_CHECKOUT_UNVERIFIED"
      ]
    },
    "23.6_reservation_and_sequencing": {
      "passed": false,
      "buying_type": "RESERVATION",
      "codes": [
        "CH23_RESERVATION_FREQUENCY_CAP_BREACHED",
        "CH23_RESERVATION_SEQUENCE_NEEDS_MIN_2_ADS"
      ]
    },
    "23.7_ad_library_intel": {
      "passed": false,
      "evergreen_winner_count": 0,
      "codes": ["CH23_AD_LIBRARY_NO_EVERGREEN_WINNERS_ANALYZED"]
    }
  }
}

CHAPTER_DIAGNOSTIC_REGISTRY["chapter_23"]
Python
CHAPTER_DIAGNOSTIC_REGISTRY["chapter_23"] = {
    "title": "2026 Modern Meta AI, Advanced Attribution & Creative Engineering",
    "auditor_class": "Chapter23ModernAiAttributionCreativeAuditor",
    "module": "cortexa.session.chapter23_modern_ai_attribution_creative_auditor",
    "api_version": "v27.0",
    "execution_mode": "PURE_META_GRAPH_API_SAAS",
    "sections": ["23.1", "23.2", "23.3", "23.4", "23.5", "23.6", "23.7"],
    "decimal_quantization": "0.01",
    "lead_discrepancy_rounding": "ROUND_UP",
    "block_codes": {
        "23.1": [
            "CH23_ATTRIBUTION_LEAD_ALL_CONVERSIONS_INFLATION",
            "CH23_ATTRIBUTION_PURCHASE_FIRST_CONVERSION_UNDERCOUNT",
            "CH23_ATTRIBUTION_CRM_LEAD_DISCREPANCY_EXCEEDS_5PCT",
        ],
        "23.2": [
            "CH23_VBL_SEPARATE_ADSETS_LIQUIDITY_FRAGMENTED",
            "CH23_VALUE_RULE_INVALID_FOR_SPECIAL_AD_CATEGORY",
            "CH23_VBL_SEED_MISSING_NET_LTV_OR_CM2",
            "CH23_VBL_SEED_INCLUDES_REFUNDS",
        ],
        "23.3": [
            "CH23_ANDROMEDA_PAC_BREAKS_SCALING_POST_ID",
            "CH23_REELS_SAFE_ZONE_VIOLATION",
        ],
        "23.4": [
            "CH23_GENAI_IMAGE_BACKGROUND_ENABLED",
            "CH23_GENAI_TEXT_COPY_SWAP_ENABLED",
            "CH23_GENAI_AUTO_MUSIC_CLASHES_WITH_VOICEOVER",
            "CH23_OPPORTUNITY_SCORE_AUTO_APPLY_ALL_TRAP",
            "CH23_OPPORTUNITY_SCORE_SPEND_SANDBOX_REC_APPLIED",
        ],
        "23.5": [
            "CH23_ROUTING_PROMO_CODE_CHECKOUT_UNVERIFIED",
        ],
        "23.6": [
            "CH23_RESERVATION_INVALID_OBJECTIVE",
            "CH23_RESERVATION_AUDIENCE_BELOW_200K",
            "CH23_RESERVATION_FREQUENCY_CAP_MISSING",
            "CH23_RESERVATION_FREQUENCY_CAP_BREACHED",
            "CH23_RESERVATION_SEQUENCE_NEEDS_MIN_2_ADS",
            "CH23_RESERVATION_SEQUENCING_REQUIRES_RESERVATION_BUYING",
        ],
        "23.7": [
            "CH23_AD_LIBRARY_VERBATIM_COPY_VIOLATION",
        ],
    },
    "ui_only_checklists": [
        "Ad Set Attribution setting (Show more options) & Incremental Attribution toggle",
        "Ad Set Value rules (Create a rule set) demographic & margin audit",
        "Ad Advantage+ creative preview variations & 9:16 Reels safe-zone overlay",
        "Account Overview Opportunity score & Set up auto-apply OFF verification",
        "Meta Ad Library public search active dates & swipe-file originality check",
    ],
}


Commit `docs/ch23_meta_api_dashboard_spec.md` whenever you're ready, and we'll jump straight into **Chapter 24**.

http://googleusercontent.com/action_card_content/79108cc8-a479-4fff-98cf-09536705f20c