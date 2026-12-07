# Chapter 20 Track 2 SaaS / Meta Graph API v27.0 Dashboard Spec

**Diagnostic Key**: `CHAPTER_DIAGNOSTIC_REGISTRY["chapter_20"]` -> `Chapter20CreativeOpsWhitelistingSafetyAuditor`

---

## 1. Automated Meta Graph API v27.0 Endpoints (Pure API SaaS Layer — Zero MCP)

| Check | Endpoint | Verification | Auditor Mapping |
| --- | --- | --- | --- |
| **20.1–20.3 Ads & Post IDs** | `GET /{act_id}/ads?fields=name,creative{effective_object_story_id,asset_feed_spec}` | Naming `ConceptA_H1_B1_C1`, numeric Post ID reuse vs Flexible Ad (`asset_feed_spec`) conflict | `ModularCreativeMatrixInput`, `PostIdStackingInput` |
| **20.2 & 20.6 Breakdowns** | `GET /{act_id}/insights?breakdowns=publisher_platform,platform_position` | Creator Profile vs Brand Page CPA lift (`>= 20%`), Audience Network bot-click CPC/bounce/0-purchase bleed | `PartnershipAdsInput`, `PlacementBrandSafetyInput` |
| **20.4 Page Moderation** | `GET /{page_id}?fields=blocked_words` / Comments Graph API | 23 EN+Bangla+link terms, zero generic `"price"`/`"dam"`/`"দাম"` overblocking | `CommentModerationInput` |
| **20.5 ASC NTB Share** | `GET /{act_id}/insights?breakdowns=user_segment_key` | Verify `80%–95%` New Audience share & Existing Customer cap (`0%–5%` one-time, `10%–20%` repeatable) | `AudienceExclusionHygieneInput` |
| **20.6 Publisher Blocklist** | `GET /{bm_id}/block_list_websites` / Content Reports | Applied domains/apps blocklist count & exclusion status | `PlacementBrandSafetyInput` |

---

## 2. Optional UI / Operational Guided Slots

1. **20.1–20.2 Creative Sandbox & Partnership Label**: Verify `3x2x2` hook isolation first (`>= 30%` 3s hook rate) and `Paid partnership` label visibility.
2. **20.5–20.6 Separate UI Surfaces**: Map Audience Segments in `/adsmanager/manage/advertising_settings` and set Inventory Filter (`Moderate` / `Limited`) in `All tools -> Brand Safety and Suitability` (`/brand_safety_and_suitability`).
