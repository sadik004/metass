# Chapter 17 Track 2 SaaS / Meta Graph API v27.0 Dashboard Spec

**Diagnostic Key**: `CHAPTER_DIAGNOSTIC_REGISTRY["chapter_17"]` -> `Chapter17MultiBusinessModelAuditor`

---

## 1. Automated Meta Graph API v27.0 Endpoints (No Browser Required)

| Check | Endpoint | Fields / Payload | Auditor Mapping |
| --- | --- | --- | --- |
| **17.1 Instant Forms** | `GET /{page_id}/leadgen_forms` | `id, name, status, questions, context_card, follow_up_action_url` | `LeadGenQualityInput` (`instant_form_type`, `custom_questions_count`, conditional logic check) |
| **17.1 Ad Set Goal** | `GET /{act_id}/adsets` | `optimization_goal, destination_type, promoted_object` | Verify `CONVERSATION` / `LEAD_GENERATION` / `OFFSITE_CONVERSIONS` vs deal size |
| **17.2 CRM CAPI Events** | `POST /{dataset_id}/events` | `action_source="system_generated"`, `user_data.lead_id` (15–17 digits) + hashed `em`/`ph`, `event_name="QualifiedLead"` / `"Purchase"` | `CrmSalesFunnelCapiInput` (`lead_id_match_rate_pct >= 90.00%`) |
| **17.3 Messaging CAPI** | `POST /{dataset_id}/events` | `action_source="business_messaging"`, `messaging_channel` (`whatsapp`/`messenger`), `user_data.ctwa_clid` / `page_scoped_user_id`, `event_name="Purchase"`, `custom_data.value > 0` + 3-char ISO `currency` | `ConversationalCommerceInput` (`weekly_inbox_orders >= 50` -> `maximize_purchases_through_messaging`) |
| **17.3 Insights** | `GET /{act_id}/insights` | `actions, cost_per_action_type, spend` (`messaging_conversation_started_7d`, `onsite_conversion.messaging_purchase`) | `ads_manager_cost_per_messaging_purchase_monitored` |
| **17.4 App / SKAN / AEM** | `GET /{app_id}` & `GET /{act_id}/campaigns` | `skan_4` / `conversion_studio` / `is_skadnetwork_attribution` / `aem_for_apps` | `MobileAppTrackingInput` (`appsflyer`/`adjust`/`branch`, `skan_4_enabled`, `aem_for_apps_enabled`) |

---

## 2. Guided Human / Storefront / CRM Slots (Where Meta Graph API Does Not Expose Direct Read)

1. **17.1 Website OTP Sequence & Conditional Logic Preview**:
   - Confirm Phone OTP verification succeeds *before* firing `Lead` Pixel/CAPI (`website_lead_fires_before_otp=False`) and test disqualified Instant Form leads route to `"Close"` / not-a-lead without firing conversion events.
2. **17.2 Events Manager Sales Funnel Stage Mapping**:
   - After 7–15 days of `system_generated` CRM events, operator confirms Sales Funnel stage mapping and Target Conversion Event in Events Manager -> Settings before switching Ads Manager goal to `Maximize number of conversion leads`.
3. **17.3 MBS / Pro-CRM Webhook**:
   - Under `<50` weekly orders: verify Meta Business Suite **Create Order -> Mark as Paid** records order value. At `>=50` weekly orders: verify WATI/Pro-CRM webhook dispatches `Purchase` with `ctwa_clid` or `PSID`.
4. **17.4b SaaS Day-0 Persistence & Stripe Delayed Billing Webhook**:
   - Persist `_fbp`, `_fbc`, `email`, `external_id` in user DB on Day 0 signup; emit 48h `ActivatedTrial` proxy; test Stripe `invoice.payment_succeeded` -> CAPI `Subscribe`/`Purchase` returns HTTP `200 OK`.
