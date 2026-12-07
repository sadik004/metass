# Chapter 15 Meta API & Dashboard Specification — sGTM, DataLayer & Deduplication

**Module:** `cortexa.session.chapter15_sgtm_datalayer_dedup_auditor.Chapter15SgtmDatalayerDedupAuditor`  
**Precision:** Pure `Decimal` (`ROUND_HALF_UP`, `allow_inf_nan=False`), zero binary `float`.

## 1. Audited Telemetry Contracts
- **15.1 `SgtmInfraCnameInput` -> `SgtmInfraCnameReport`**: First-party CNAME (`metrics.<domain>`), zero `gtm`/`track` ad-blocker keywords, Cloudflare DNS-only, valid SSL + `/healthy` `200 ok`, Stape Cookie Keeper + Custom Loader, and regional latency match.
- **15.2 `DataLayerSchemaInput` -> `DataLayerSchemaReport`**: `{ecommerce: null}` reset, pure numeric non-negative `value`, 3-letter ISO `currency`, `content_type` (`product`/`product_group`), catalog-aligned `items`, `event_id == transaction_id`, clean `user_data`.
- **15.3 `PiiNormalizationInput` -> `PiiNormalizationReport`**: Canonical normalization (`em`, `ph`, `fn`, `ln`, `ct`, `zp`, `country` ISO-2), 64-char SHA-256 hex, `PII_DOUBLE_HASHING_BUG` detection, and `EMQ >= 7.5`.
- **15.4 `EventDedupInput` -> `EventDedupReport`**: Matching canonical PascalCase `event_name` + deterministic `event_id` (`transaction_id` for `Purchase`) across Browser & Server, `>= 95.00%` 48h coverage.
- **15.5 `SgtmPreviewValidationInput` -> `SgtmPreviewValidationReport`**: sGTM Preview 4-tab validation (`Requests`, `Tags`, `Event Data`, `Outgoing HTTP 200`), zero production `test_event_code` (hard-blocked at `MetaCapiGateway` when `is_production=True`), and published Web/Server containers.
