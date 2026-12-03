Provided a detailed six-step technical attribution audit runbook.
Sequencing your six problems into a strict step-by-step verification plan
Mapping your six problems to your Shopify store and Meta ad account
Complete
Gemini said

Here is your strict 1-by-1 Chapter 2 Fix & Verify Runbook mapped to your live lab (1174315501626270, act_315927032853094, BM 1681207548938914, metaslab-dev-store.myshopify.com) and chapter2_attribution_auditor.py. Do not skip ahead — submit the Pass Gate proof for each problem to unlock the next one.

Problem #1 — Ch 2.1: Identity Graph, 13-Digit _fbc/_fbp & Cross-Device Breakdown

Fix Action: Update your _fbc/_fbp generator in meta_capi.py (or live lab script) to emit 13-digit epoch milliseconds (fb.1.<ms>.<fbclid>, fb.1.<ms>.<rand>) instead of 10-digit seconds; keep Automatic Advanced Matching at 9/9 ON in Events Manager 1174315501626270.

Live API / Stealth Check: Dispatch a v27.0 CAPI Purchase with hashed em/ph/external_id and unhashed 13-digit fbc/fbp, and query GET /v27.0/act_315927032853094/insights?breakdowns=impression_device,device_platform (or inspect Ads Manager -> Breakdown -> By Delivery -> Impression Device vs. By Action -> Conversion Device via Cortexa stealth).

Pass Gate: Redacted user_data JSON showing 13-digit ms _fbc/_fbp + 64-char SHA-256 em/ph/external_id, fbtrace_id, audit_identity_graph() (graph_strength: "strong", findings: []), and Ads Manager breakdown check.

Problem #2 — Ch 2.2: Attribution Windows & 1d_view Inflation Audit

Fix Action: On a PAUSED test Ad Set in act_315927032853094, open Ad Set -> Edit -> Conversion -> Attribution setting and verify switching between 7-day click or 1-day view, 7-day click, and 1-day click (never leaving deprecated 7d_view/28d_view in queries).

Live API / Stealth Check: Run GET [https://graph.facebook.com/v27.0/act_315927032853094/insights?fields=actions,action_values&action_attribution_windows=](https://graph.facebook.com/v27.0/act_315927032853094/insights?fields=actions,action_values&action_attribution_windows=)["7d_click","1d_click","1d_view"] (even if {"data":[]} on $0 spend) and verify Columns -> Compare attribution settings in Ads Manager via Cortexa stealth.

Pass Gate: Raw v27.0 insights (or ad set attribution_spec) JSON + audit_attribution_window() passing (view_1d_conversion_share_pct < 35%, deprecated_windows_detected: []) + 1 negative test proving > 50% 1d_view triggers VIEW_THROUGH_INFLATION.

Problem #3 — Ch 2.3: AEM, Domain Verification & Traffic Permissions Allow List

Fix Action: In Events Manager (1174315501626270) -> Settings -> Traffic Permissions, click Create Allow List and add metaslab-dev-store.myshopify.com (blocking rogue/staging domains from polluting the dataset).

Live API / Stealth Check: Confirm Allow List active in Events Manager via Cortexa stealth and query GET [https://graph.facebook.com/v27.0/1681207548938914/owned_domains?fields=id,name,verification_status](https://graph.facebook.com/v27.0/1681207548938914/owned_domains?fields=id,name,verification_status) (honestly confirming empty list on .myshopify.com dev store where root DNS TXT isn't available).

Pass Gate: Traffic Permissions Allow List screenshot/DOM confirmation showing metaslab-dev-store.myshopify.com allowlisted, owned_domains JSON, and audit_aem_domain() proving unauthorized_firing_domains: [] (plus honest DOMAIN_NOT_VERIFIED handling when domain_verified=False).

Problem #4 — Ch 2.4: Offline / CRM CAPI Pipeline & Numeric Wire Value

Fix Action: Fix HTTP wire serialization so custom_data.value is emitted as a JSON number (150.0, keeping Decimal internally in Python) while sending action_source: "system_generated", custom_data.event_source: "crm", and user_data.lead_id for both QualifiedLead and Purchase.

Live API / Stealth Check: Dispatch both QualifiedLead and Purchase to POST /v27.0/1174315501626270/events with test_event_code: "TEST62789", and check Events Manager -> Settings -> Sales Funnel visibility in Cortexa stealth.

Pass Gate: Both v27.0 fbtrace_ids + exact serialized JSON showing "value": 150.0 (numeric, not string) + audit_offline_crm() (passed: true, conversion_leads_eligible: true, findings: []).

Problem #5 — Ch 2.5: LDU Privacy Flag & Geo-Gated Shopify Customer Privacy

Fix Action: In Shopify Admin (metaslab-dev-store) -> Settings -> Customer privacy, enable region-specific privacy settings for regulated US/EU regions only (leaving non-regulated regions like BD unrestricted), and confirm sGTM/CAPI sends data_processing_options: ["LDU"] with country: 0, state: 0 strictly on US opt-out and [] on BD.

Live API / Stealth Check: Verify via Cortexa stealth Network capture that dpo=LDU fires only under regulated opt-out and is absent on BD traffic, paired with dual v27.0 CAPI dispatches.

Pass Gate: Shopify Customer Privacy state + Cortexa stealth Network proof (dpo=LDU vs. absent) + audit_ldu_privacy() (over_blocking_detected: false, over_blocking_excess_pct <= 10%, findings: []).

Problem #6 — Ch 2.6: Client Attribution Audit (Dynamic UTMs, 1dC vs. GA4 & MER)

Fix Action: On a PAUSED Ad in act_315927032853094, paste the Handbook Ch 11.2 / Ch 2.6 dynamic UTM template into Ad Level -> Tracking -> URL parameters: utm_source=meta&utm_medium=paid_social&utm_campaign={{campaign.name}}_{{campaign.id}}&utm_content={{adset.name}}_{{adset.id}}&utm_term={{ad.name}}_{{ad.id}}&fb_placement={{placement}}.

Live API / Stealth Check: Verify all 6 UTM parameters survive checkout on metaslab-dev-store.myshopify.com via Cortexa stealth, compute the Meta 7dC/1dC vs. GA4 vs. Shopify MER (Total Net Revenue / Total Ad Spend) reconciliation table, and run full Chapter2AttributionAuditor().run_audit().

Pass Gate: Ad-level URL parameters confirmation, checkout UTM capture, MER reconciliation numbers, full run_audit() JSON (overall_passed: true, priority_fix_plan: []), and green pytest suite.

Start with Problem #1 only — reply with your Problem #1 Pass Gate proof and I'll verify it before unlocking Problem #2.

Complete