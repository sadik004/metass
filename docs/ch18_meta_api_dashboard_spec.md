# Chapter 18 Track 2 SaaS / Meta Graph API v27.0 Dashboard Spec

**Diagnostic Key**: `CHAPTER_DIAGNOSTIC_REGISTRY["chapter_18"]` -> `Chapter18CatalogDpaAuditor`

---

## 1. Automated Meta Graph API v27.0 Endpoints (API Layer)

| Check | Endpoint | Fields / Verification | Auditor Mapping |
| --- | --- | --- | --- |
| **18.1 Catalog Discovery** | `GET /{bm_id}/owned_product_catalogs` | `id, name, product_count` | Discover live catalog IDs (e.g., `561949692005977`) |
| **18.1 Event Source Link** | `GET /{catalog_id}/external_event_sources` | Check if Pixel/Dataset `1174315501626270` is bound | `CatalogMatchRateInput.event_source_connected` (`CH18_EVENT_SOURCE_NOT_CONNECTED`) |
| **18.1 Match Diagnostics** | `GET /{catalog_id}/diagnostics` | Catalog-to-Pixel match rate (`>= 95.00%`), prefix/ID mismatches | `view_content/add_to_cart/purchase_match_rate_pct` |
| **18.2 Feeds & Product Sets** | `GET /{catalog_id}/product_feeds` & `/{catalog_id}/product_sets` | `custom_label_0..4` population + `[SCALE] High Margin Best Sellers` + OOS filter | `FeedEngineeringInput` |
| **18.3–18.4 Performance** | `GET /{act_id}/insights` | `cpa` (`broad_catalog_7d_cpa_usd` vs `baseline_cpa_usd`, rejecting `$0.00` false `-100%`) & `catalog_ctr_pct >= 1.00%` | `AdvantagePlusCatalogInput` & `CatalogCreativeOverlayInput` |

---

## 2. MCP / UI & Preview Guided Slots (Where Graph API Does Not Replace Visual Review)

1. **18.1 Meta Pixel Helper Spot-Check**: Verify live PDP `ViewContent` `content_ids` and `content_type` (`product` vs `product_group`) match catalog `id` / `item_group_id` without Shopify prefix mismatches.
2. **18.2–18.3 Commerce Manager & Advanced Preview**: Read-only `MetaAdsUiNavigator.inspect_commerce_manager_catalogs()` + verify zero `Price: 0` or missing image/title across cards 1–10.
3. **18.4 Cropping & Overlays**: Confirm `Fit image (Pad)` (not `Crop to fill`), info overlay in contrast corner without obstructing product, zero blank `% Off` badges on full-price items, and Feed/Stories/Reels placement fit.
