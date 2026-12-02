"""Chapter 17: Multi-Business Models — Lead Gen (CRM-CAPI), Click-to-WhatsApp/Messenger & App/SaaS Tracking.

Implements Master Meta Ads Engineering Handbook Chapter 17 (Sections 17.1 - 17.4):
- 17.1 Lead Gen & High-Ticket B2B (Instant Form vs Website Lead, Higher Intent / Rich Creative,
       at least 2 Custom Questions, Conditional Logic routing disqualified leads to Close/Not-a-Lead,
       Phone OTP verification before Lead pixel/submit, Contact Rate >= 70%, Qualified Rate >= 30%)
- 17.2 CAPI for CRM (Sales Funnel Optimization — 16-digit lead_id persisted in CRM,
       action_source='system_generated', QualifiedLead/Purchase events with lead_id+email+phone,
       Events Manager Sales Funnel mapping after 7-15 days, Maximize conversion leads goal,
       Lead ID Match Rate 90%-99%)
- 17.3 Click-to-WhatsApp & Messenger Ads (Conversational Commerce — transition from
       Conversations Started to Messaging Purchase Optimization at 50+ weekly inbox orders,
       Meta Business Suite Create Order/Mark as Paid OR Pro CRM action_source='business_messaging'
       with ctwa_clid/PSID + Purchase value/currency, Events Manager Business Messaging verification)
- 17.4 Mobile App & SaaS / Subscription Tracking (MMP AppsFlyer/Adjust/Branch + SKAN 4.0
       24-48h Conversion Studio mapping + AEM for Apps; SaaS Day-0 DB persistence of
       _fbp/_fbc/email/external_id, 48h ActivatedTrial proxy, Day 7/14 Stripe
       invoice.payment_succeeded webhook -> CAPI Subscribe/Purchase 200 OK)

Strict engineering invariants:
- Pure Decimal arithmetic (allow_inf_nan=False, ROUND_HALF_UP), zero binary float.
- Pydantic v2 DTOs with ConfigDict(extra="ignore", frozen=True).
- O(1) lookup sets/dicts; zero quadratic scans; zero silent exception masking.
"""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
import re
from typing import List, Literal, Optional, Tuple

from pydantic import BaseModel, ConfigDict, Field


_ZERO = Decimal("0")
_Q2 = Decimal("0.01")

# 17.1 Lead Gen thresholds
_HIGH_TICKET_B2B_USD = Decimal("2000.00")
_MIN_CUSTOM_QUESTIONS = 2
_MIN_CALL_PICKUP_RATE_PCT = Decimal("50.00")
_MAX_JUNK_LEAD_RATE_PCT = Decimal("30.00")
_TARGET_SALES_CONTACT_RATE_PCT = Decimal("70.00")
_TARGET_QUALIFIED_RATE_PCT = Decimal("30.00")

# 17.2 CRM CAPI thresholds
_CRM_MIN_MONTHLY_LEADS = 150
_CRM_MIN_MONTHLY_QUALIFIED = 20
_CRM_MIN_FUNNEL_DATA_DAYS = 7
_MIN_LEAD_ID_MATCH_RATE_PCT = Decimal("90.00")
_LEAD_ID_RE = re.compile(r"^\d{15,17}$")

# 17.3 Conversational Commerce thresholds
_MIN_WEEKLY_INBOX_ORDERS_FOR_PURCHASE_OPT = 50
_ISO_CURRENCY_RE = re.compile(r"^[A-Z]{3}$")

# 17.4 App & SaaS thresholds
_MIN_SAAS_TRIAL_TO_PAID_PCT = Decimal("5.00")
_VALID_MMP_PROVIDERS = frozenset({"appsflyer", "adjust", "branch"})

# Blocking code sets (O(1) membership)
_LEAD_GEN_BLOCK_CODES = frozenset(
    {
        "LEAD_MORE_VOLUME_JUNK_RISK",
        "LEAD_HIGH_TICKET_INSTANT_FORM_MISMATCH",
        "LEAD_CUSTOM_QUESTIONS_INSUFFICIENT",
        "LEAD_CONDITIONAL_LOGIC_MISSING",
        "LEAD_OTP_VERIFICATION_MISSING",
        "LEAD_PREMATURE_PIXEL_BEFORE_OTP",
        "LEAD_CALL_PICKUP_RATE_CRITICAL",
        "LEAD_JUNK_RATE_EXCEEDED",
        "LEAD_PREVIEW_DISQUALIFIED_NOT_EXCLUDED",
    }
)
_CRM_CAPI_BLOCK_CODES = frozenset(
    {
        "CRM_CAPI_LEAD_ID_MISSING",
        "CRM_CAPI_LEAD_ID_FORMAT_INVALID",
        "CRM_CAPI_INVALID_ACTION_SOURCE",
        "CRM_CAPI_MATCH_KEYS_OR_EVENTS_MISSING",
        "CRM_CAPI_SALES_FUNNEL_UNMAPPED",
        "CRM_CAPI_PERFORMANCE_GOAL_SUBOPTIMAL",
        "CRM_CAPI_LEAD_ID_MATCH_RATE_LOW",
    }
)
_CTWA_BLOCK_CODES = frozenset(
    {
        "CTWA_OPTIMIZING_FOR_CONVERSATIONS_INSTEAD_OF_PURCHASE",
        "CTWA_INVALID_ACTION_SOURCE",
        "CTWA_INVALID_MESSAGING_CHANNEL",
        "CTWA_PURCHASE_PAYLOAD_INCOMPLETE",
        "CTWA_MISSING_CLID_OR_PSID",
        "CTWA_MBS_ORDER_VALUE_MISSING",
        "CTWA_EVENTS_MANAGER_SOURCE_INACTIVE",
        "CTWA_COST_PER_PURCHASE_UNMONITORED",
    }
)
_APP_BLOCK_CODES = frozenset(
    {
        "APP_META_APP_ID_MISSING",
        "APP_MMP_PARTNER_NOT_ACTIVATED",
        "APP_IN_APP_EVENTS_UNMAPPED",
        "APP_SKAN4_CONVERSION_STUDIO_UNCONFIGURED",
        "APP_AEM_DISABLED",
        "APP_EVENTS_MANAGER_OR_SKAN_RED",
    }
)
_SAAS_BLOCK_CODES = frozenset(
    {
        "SAAS_DAY0_ATTRIBUTION_KEYS_NOT_PERSISTED",
        "SAAS_ACTIVATION_PROXY_MISSING",
        "SAAS_DELAYED_WEBHOOK_MISSING",
        "SAAS_STRIPE_TEST_WEBHOOK_FAILED",
        "SAAS_TRIAL_TO_PAID_CONVERSION_LOW",
    }
)


def _q2(val: Decimal) -> Decimal:
    return val.quantize(_Q2, rounding=ROUND_HALF_UP)


# ---------------------------------------------------------------------------
# Input DTOs
# ---------------------------------------------------------------------------


class LeadGenQualityInput(BaseModel):
    """17.1 Lead Gen & High-Ticket B2B Form Quality & OTP Telemetry."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    business_segment: Literal[
        "local_service", "real_estate", "education", "high_ticket_b2b", "saas_demo"
    ] = "local_service"
    average_deal_value_usd: Decimal = Field(default=Decimal("500.00"), ge=0, allow_inf_nan=False)
    lead_capture_channel: Literal["instant_form", "website_lead_form"] = "instant_form"
    instant_form_type: Literal["more_volume", "higher_intent", "rich_creative", "n_a"] = (
        "higher_intent"
    )
    custom_questions_count: int = Field(default=2, ge=0)
    conditional_logic_enabled: bool = True
    disqualified_routed_to_close_not_a_lead: bool = True
    phone_otp_verification_enabled: bool = True
    website_lead_fires_before_otp: bool = False
    lead_to_call_pickup_rate_pct: Decimal = Field(
        default=Decimal("75.00"), ge=0, le=100, allow_inf_nan=False
    )
    junk_lead_rate_pct: Decimal = Field(
        default=Decimal("10.00"), ge=0, le=100, allow_inf_nan=False
    )
    preview_disqualified_test_excluded: bool = True
    sales_contact_rate_pct: Decimal = Field(
        default=Decimal("75.00"), ge=0, le=100, allow_inf_nan=False
    )
    qualified_rate_pct: Decimal = Field(
        default=Decimal("35.00"), ge=0, le=100, allow_inf_nan=False
    )


class CrmSalesFunnelCapiInput(BaseModel):
    """17.2 CAPI for CRM Sales Funnel Optimization Telemetry."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    monthly_leads: int = Field(default=200, ge=0)
    monthly_qualified_or_converted_leads: int = Field(default=30, ge=0)
    crm_provider: str = "hubspot"
    lead_id_saved_in_crm: bool = True
    sample_lead_id: str = "1234567890123456"
    action_source: str = "system_generated"
    sends_qualified_lead_or_purchase: bool = True
    includes_lead_id_email_phone_match_keys: bool = True
    crm_data_days: int = Field(default=14, ge=0)
    sales_funnel_mapped_in_events_manager: bool = True
    target_conversion_event_set: bool = True
    performance_goal: Literal[
        "maximize_leads", "maximize_conversion_leads"
    ] = "maximize_conversion_leads"
    lead_id_match_rate_pct: Decimal = Field(
        default=Decimal("95.00"), ge=0, le=100, allow_inf_nan=False
    )
    cpql_reduction_pct: Decimal = Field(default=Decimal("45.00"), allow_inf_nan=False)


class ConversationalCommerceInput(BaseModel):
    """17.3 Click-to-WhatsApp & Messenger Ads Telemetry."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    weekly_inbox_orders: int = Field(default=60, ge=0)
    optimization_goal: Literal[
        "conversations_started",
        "maximize_purchases_through_messaging",
        "hybrid_website_purchase",
    ] = "maximize_purchases_through_messaging"
    tracking_mode: Literal["meta_business_suite", "pro_crm", "hybrid_checkout"] = "pro_crm"
    crm_provider: str = "wati"
    action_source: str = "business_messaging"
    messaging_channel: str = "whatsapp"
    event_name: str = "Purchase"
    purchase_value: Decimal = Field(default=Decimal("1200.00"), ge=0, allow_inf_nan=False)
    currency: str = "BDT"
    has_ctwa_clid_or_psid: bool = True
    mbs_create_order_mark_paid_used: bool = True
    mbs_order_value_recorded: bool = True
    events_manager_business_messaging_purchase_active: bool = True
    ads_manager_cost_per_messaging_purchase_monitored: bool = True


class MobileAppTrackingInput(BaseModel):
    """17.4a Mobile App MMP, SKAN 4.0 & AEM Telemetry."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    meta_app_id_configured: bool = True
    mmp_provider: str = "appsflyer"
    mmp_meta_partner_activated: bool = True
    in_app_events_mapped: bool = True
    skan_4_enabled: bool = True
    skan_conversion_studio_24h_mapped: bool = True
    aem_for_apps_enabled: bool = True
    events_manager_app_installs_purchases_green: bool = True
    skan_status_green: bool = True


class SaasSubscriptionTrackingInput(BaseModel):
    """17.4b SaaS / Subscription Delayed Trial Conversion Telemetry."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    day0_db_persists_fbp_fbc_email_external_id: bool = True
    activation_proxy_within_48h_enabled: bool = True
    delayed_billing_webhook_configured: bool = True
    stripe_test_mode_webhook_capi_200_ok: bool = True
    trial_to_paid_conversion_rate_pct: Optional[Decimal] = Field(
        default=None, ge=0, le=100, allow_inf_nan=False
    )


class Chapter17MultiBusinessModelInput(BaseModel):
    """Unified Chapter 17 input payload."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_account_id: str = Field(..., min_length=1)
    lead_gen: Optional[LeadGenQualityInput] = None
    crm_capi: Optional[CrmSalesFunnelCapiInput] = None
    conversational_commerce: Optional[ConversationalCommerceInput] = None
    mobile_app: Optional[MobileAppTrackingInput] = None
    saas_subscription: Optional[SaasSubscriptionTrackingInput] = None


# ---------------------------------------------------------------------------
# Report DTOs
# ---------------------------------------------------------------------------


class LeadGenQualityReport(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    recommended_channel: Literal["instant_form", "website_lead_form"]
    junk_filter_active: bool
    otp_verified_flow_valid: bool
    live_quality_targets_met: bool
    findings: Tuple[str, ...]
    passed: bool


class CrmSalesFunnelCapiReport(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    eligible_for_conversion_leads: bool
    lead_id_match_rate_pct: Decimal
    cpql_reduction_pct: Decimal
    crm_pipeline_healthy: bool
    findings: Tuple[str, ...]
    passed: bool


class ConversationalCommerceReport(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    purchase_optimization_ready: bool
    messaging_capi_valid: bool
    events_manager_verified: bool
    findings: Tuple[str, ...]
    passed: bool


class MobileAppTrackingReport(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    mmp_bridge_valid: bool
    skan_4_ready: bool
    live_status_green: bool
    findings: Tuple[str, ...]
    passed: bool


class SaasSubscriptionTrackingReport(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    delayed_attribution_persisted: bool
    webhook_pipeline_verified: bool
    trial_to_paid_conversion_rate_pct: Optional[Decimal] = None
    findings: Tuple[str, ...]
    passed: bool


class Chapter17MultiBusinessModelReport(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_account_id: str
    lead_gen_report: Optional[LeadGenQualityReport] = None
    crm_capi_report: Optional[CrmSalesFunnelCapiReport] = None
    conversational_commerce_report: Optional[ConversationalCommerceReport] = None
    mobile_app_report: Optional[MobileAppTrackingReport] = None
    saas_subscription_report: Optional[SaasSubscriptionTrackingReport] = None
    scaling_blocked: bool
    priority_fix_plan: Tuple[str, ...]
    warnings: Tuple[str, ...] = ()
    overall_passed: bool


# ---------------------------------------------------------------------------
# Auditor Engine
# ---------------------------------------------------------------------------


class Chapter17MultiBusinessModelAuditor:
    """Deterministic auditor for Chapter 17 Multi-Business Model Tracking."""

    def audit_lead_gen(self, inp: LeadGenQualityInput) -> LeadGenQualityReport:
        findings: List[str] = []

        is_high_ticket = (
            inp.average_deal_value_usd >= _HIGH_TICKET_B2B_USD
            or inp.business_segment in ("high_ticket_b2b", "saas_demo")
        )
        recommended_channel: Literal["instant_form", "website_lead_form"] = (
            "website_lead_form" if is_high_ticket else "instant_form"
        )

        if (
            is_high_ticket
            and inp.lead_capture_channel == "instant_form"
            and not (inp.phone_otp_verification_enabled and inp.conditional_logic_enabled)
        ):
            findings.append(
                f"LEAD_HIGH_TICKET_INSTANT_FORM_MISMATCH: High-ticket B2B/SaaS "
                f"(deal=${_q2(inp.average_deal_value_usd)}) should use Website Lead Form "
                "or enforce OTP + Conditional Logic."
            )

        if inp.lead_capture_channel == "instant_form":
            if inp.instant_form_type not in ("higher_intent", "rich_creative"):
                findings.append(
                    "LEAD_MORE_VOLUME_JUNK_RISK: Set Instant Form type to "
                    "Higher Intent or Rich Creative (not More Volume or n_a)."
                )
            if inp.custom_questions_count < _MIN_CUSTOM_QUESTIONS:
                findings.append(
                    f"LEAD_CUSTOM_QUESTIONS_INSUFFICIENT: Add at least {_MIN_CUSTOM_QUESTIONS} "
                    "Custom Questions (budget, timeline) to filter low-intent leads."
                )
            if not inp.conditional_logic_enabled or not inp.disqualified_routed_to_close_not_a_lead:
                findings.append(
                    "LEAD_CONDITIONAL_LOGIC_MISSING: Enable Conditional Logic and route "
                    "unqualified answers to Close form (Not a lead)."
                )

        if not inp.phone_otp_verification_enabled:
            findings.append(
                "LEAD_OTP_VERIFICATION_MISSING: Enable Phone Number Verification (OTP) "
                "on Instant Form or Website Lead Form."
            )
        if inp.lead_capture_channel == "website_lead_form" and inp.website_lead_fires_before_otp:
            findings.append(
                "LEAD_PREMATURE_PIXEL_BEFORE_OTP: Fire Lead pixel/CAPI strictly AFTER "
                "OTP verification succeeds."
            )

        if inp.lead_to_call_pickup_rate_pct < _MIN_CALL_PICKUP_RATE_PCT:
            findings.append(
                f"LEAD_CALL_PICKUP_RATE_CRITICAL: Call pickup rate "
                f"{_q2(inp.lead_to_call_pickup_rate_pct)}% < {_MIN_CALL_PICKUP_RATE_PCT}%."
            )
        if inp.junk_lead_rate_pct > _MAX_JUNK_LEAD_RATE_PCT:
            findings.append(
                f"LEAD_JUNK_RATE_EXCEEDED: Junk lead rate {_q2(inp.junk_lead_rate_pct)}% "
                f"> {_MAX_JUNK_LEAD_RATE_PCT}%."
            )
        if not inp.preview_disqualified_test_excluded:
            findings.append(
                "LEAD_PREVIEW_DISQUALIFIED_NOT_EXCLUDED: Disqualified preview test still "
                "counted as a Lead; verify Conditional Logic."
            )

        if inp.sales_contact_rate_pct < _TARGET_SALES_CONTACT_RATE_PCT:
            findings.append(
                f"LEAD_CONTACT_RATE_BELOW_TARGET: 48h sales contact rate "
                f"{_q2(inp.sales_contact_rate_pct)}% < {_TARGET_SALES_CONTACT_RATE_PCT}%."
            )
        if inp.qualified_rate_pct < _TARGET_QUALIFIED_RATE_PCT:
            findings.append(
                f"LEAD_QUALIFIED_RATE_BELOW_TARGET: Qualified rate "
                f"{_q2(inp.qualified_rate_pct)}% < {_TARGET_QUALIFIED_RATE_PCT}%."
            )

        junk_filter_active = (
            inp.lead_capture_channel == "website_lead_form"
            or (
                inp.instant_form_type in ("higher_intent", "rich_creative")
                and inp.custom_questions_count >= _MIN_CUSTOM_QUESTIONS
                and inp.conditional_logic_enabled
                and inp.disqualified_routed_to_close_not_a_lead
            )
        )
        otp_valid = inp.phone_otp_verification_enabled and not (
            inp.lead_capture_channel == "website_lead_form" and inp.website_lead_fires_before_otp
        )
        live_ok = (
            inp.preview_disqualified_test_excluded
            and inp.sales_contact_rate_pct >= _TARGET_SALES_CONTACT_RATE_PCT
            and inp.qualified_rate_pct >= _TARGET_QUALIFIED_RATE_PCT
        )

        return LeadGenQualityReport(
            recommended_channel=recommended_channel,
            junk_filter_active=junk_filter_active,
            otp_verified_flow_valid=otp_valid,
            live_quality_targets_met=live_ok,
            findings=tuple(findings),
            passed=len(findings) == 0,
        )

    def audit_crm_capi(self, inp: CrmSalesFunnelCapiInput) -> CrmSalesFunnelCapiReport:
        findings: List[str] = []
        eligible = (
            inp.monthly_leads >= _CRM_MIN_MONTHLY_LEADS
            and inp.monthly_qualified_or_converted_leads >= _CRM_MIN_MONTHLY_QUALIFIED
        )

        if not inp.lead_id_saved_in_crm:
            findings.append(
                "CRM_CAPI_LEAD_ID_MISSING: Persist Meta 16-digit lead_id from Instant Form "
                "into CRM (HubSpot/GoHighLevel/Google Sheets)."
            )
        elif inp.sample_lead_id.strip() and not _LEAD_ID_RE.match(inp.sample_lead_id.strip()):
            findings.append(
                "CRM_CAPI_LEAD_ID_FORMAT_INVALID: Sample lead_id must be a 15-17 digit "
                "numeric Meta Lead ID."
            )

        if inp.action_source.strip().lower() != "system_generated":
            findings.append(
                f"CRM_CAPI_INVALID_ACTION_SOURCE: CRM CAPI requires "
                f"action_source='system_generated', got {inp.action_source!r}."
            )

        if not inp.sends_qualified_lead_or_purchase or not inp.includes_lead_id_email_phone_match_keys:
            findings.append(
                "CRM_CAPI_MATCH_KEYS_OR_EVENTS_MISSING: Sync QualifiedLead/Purchase events "
                "with match keys lead_id + email + phone."
            )

        if inp.crm_data_days >= _CRM_MIN_FUNNEL_DATA_DAYS and (
            not inp.sales_funnel_mapped_in_events_manager or not inp.target_conversion_event_set
        ):
            findings.append(
                "CRM_CAPI_SALES_FUNNEL_UNMAPPED: Map Sales Funnel stages and set Target "
                "Conversion Event in Events Manager > Settings."
            )

        if eligible and inp.crm_data_days >= _CRM_MIN_FUNNEL_DATA_DAYS:
            if inp.performance_goal != "maximize_conversion_leads":
                findings.append(
                    "CRM_CAPI_PERFORMANCE_GOAL_SUBOPTIMAL: Set Ads Manager Leads goal to "
                    "'Maximize number of conversion leads'."
                )

        if inp.lead_id_match_rate_pct < _MIN_LEAD_ID_MATCH_RATE_PCT:
            findings.append(
                f"CRM_CAPI_LEAD_ID_MATCH_RATE_LOW: Lead ID Match Rate "
                f"{_q2(inp.lead_id_match_rate_pct)}% < {_MIN_LEAD_ID_MATCH_RATE_PCT}% (target 90%-99%)."
            )

        pipeline_healthy = len(findings) == 0
        return CrmSalesFunnelCapiReport(
            eligible_for_conversion_leads=eligible,
            lead_id_match_rate_pct=_q2(inp.lead_id_match_rate_pct),
            cpql_reduction_pct=_q2(inp.cpql_reduction_pct),
            crm_pipeline_healthy=pipeline_healthy,
            findings=tuple(findings),
            passed=pipeline_healthy,
        )

    def audit_conversational_commerce(
        self, inp: ConversationalCommerceInput
    ) -> ConversationalCommerceReport:
        findings: List[str] = []
        purchase_opt_ready = inp.weekly_inbox_orders >= _MIN_WEEKLY_INBOX_ORDERS_FOR_PURCHASE_OPT

        if purchase_opt_ready and inp.optimization_goal == "conversations_started":
            findings.append(
                f"CTWA_OPTIMIZING_FOR_CONVERSATIONS_INSTEAD_OF_PURCHASE: With "
                f"{inp.weekly_inbox_orders} weekly inbox orders (>=50), switch from "
                "Conversations Started to Maximize purchases through messaging."
            )

        capi_valid = True
        if inp.tracking_mode == "pro_crm":
            if inp.action_source.strip().lower() != "business_messaging":
                capi_valid = False
                findings.append(
                    f"CTWA_INVALID_ACTION_SOURCE: Pro CRM messaging CAPI requires "
                    f"action_source='business_messaging', got {inp.action_source!r}."
                )
            if inp.messaging_channel.strip().lower() not in ("whatsapp", "messenger"):
                capi_valid = False
                findings.append(
                    f"CTWA_INVALID_MESSAGING_CHANNEL: messaging_channel must be "
                    f"'whatsapp' or 'messenger', got {inp.messaging_channel!r}."
                )
            if (
                inp.event_name.strip() != "Purchase"
                or inp.purchase_value <= _ZERO
                or not _ISO_CURRENCY_RE.match(inp.currency.strip())
            ):
                capi_valid = False
                findings.append(
                    "CTWA_PURCHASE_PAYLOAD_INCOMPLETE: Business messaging Purchase requires "
                    "event_name='Purchase', purchase_value > 0, and 3-char uppercase ISO currency."
                )
            if not inp.has_ctwa_clid_or_psid:
                capi_valid = False
                findings.append(
                    "CTWA_MISSING_CLID_OR_PSID: Include ctwa_clid (WhatsApp) or PSID "
                    "(Messenger) in messaging CAPI payload."
                )
        elif inp.tracking_mode == "meta_business_suite":
            if not inp.mbs_create_order_mark_paid_used or not inp.mbs_order_value_recorded:
                capi_valid = False
                findings.append(
                    "CTWA_MBS_ORDER_VALUE_MISSING: Use Meta Business Suite Inbox "
                    "'Create Order / Mark as Paid' with exact order value."
                )
        elif inp.tracking_mode == "hybrid_checkout":
            if (
                inp.event_name.strip() != "Purchase"
                or inp.purchase_value <= _ZERO
                or not _ISO_CURRENCY_RE.match(inp.currency.strip())
            ):
                capi_valid = False
                findings.append(
                    "CTWA_PURCHASE_PAYLOAD_INCOMPLETE: Hybrid 1-click checkout Purchase "
                    "requires event_name='Purchase', purchase_value > 0, and 3-char uppercase ISO currency."
                )

        requires_messaging_em = (
            inp.tracking_mode != "hybrid_checkout"
            and inp.optimization_goal != "hybrid_website_purchase"
        )
        if requires_messaging_em:
            if not inp.events_manager_business_messaging_purchase_active:
                findings.append(
                    "CTWA_EVENTS_MANAGER_SOURCE_INACTIVE: Verify Business Messaging Purchase "
                    "events appear in Events Manager > Overview."
                )
            if not inp.ads_manager_cost_per_messaging_purchase_monitored:
                findings.append(
                    "CTWA_COST_PER_PURCHASE_UNMONITORED: Enable Cost per Messaging Purchase "
                    "column in Ads Manager."
                )
            em_verified = (
                inp.events_manager_business_messaging_purchase_active
                and inp.ads_manager_cost_per_messaging_purchase_monitored
            )
        else:
            em_verified = capi_valid

        return ConversationalCommerceReport(
            purchase_optimization_ready=purchase_opt_ready,
            messaging_capi_valid=capi_valid,
            events_manager_verified=em_verified,
            findings=tuple(findings),
            passed=len(findings) == 0,
        )

    def audit_mobile_app(self, inp: MobileAppTrackingInput) -> MobileAppTrackingReport:
        findings: List[str] = []

        if not inp.meta_app_id_configured:
            findings.append(
                "APP_META_APP_ID_MISSING: Configure Meta App ID from developers.facebook.com."
            )

        mmp_clean = inp.mmp_provider.strip().lower()
        if mmp_clean not in _VALID_MMP_PROVIDERS or not inp.mmp_meta_partner_activated:
            findings.append(
                "APP_MMP_PARTNER_NOT_ACTIVATED: Activate Meta Ads partner integration in "
                "supported MMP (AppsFlyer, Adjust, or Branch)."
            )

        if not inp.in_app_events_mapped:
            findings.append(
                "APP_IN_APP_EVENTS_UNMAPPED: Map MMP in-app events (e.g., af_purchase -> "
                "fb_mobile_purchase)."
            )

        if not inp.skan_4_enabled or not inp.skan_conversion_studio_24h_mapped:
            findings.append(
                "APP_SKAN4_CONVERSION_STUDIO_UNCONFIGURED: Enable SKAN 4.0 and map first "
                "24-48h core events (Onboarding/Trial/Purchase) in SKAN Conversion Studio."
            )

        if not inp.aem_for_apps_enabled:
            findings.append(
                "APP_AEM_DISABLED: Enable Aggregated Event Measurement (AEM) for Apps."
            )

        if not inp.events_manager_app_installs_purchases_green or not inp.skan_status_green:
            findings.append(
                "APP_EVENTS_MANAGER_OR_SKAN_RED: Verify Events Manager App Installs/Purchases "
                "and SKAdNetwork indicators are green."
            )

        mmp_ok = (
            inp.meta_app_id_configured
            and mmp_clean in _VALID_MMP_PROVIDERS
            and inp.mmp_meta_partner_activated
            and inp.in_app_events_mapped
        )
        skan_ok = inp.skan_4_enabled and inp.skan_conversion_studio_24h_mapped and inp.aem_for_apps_enabled
        live_green = inp.events_manager_app_installs_purchases_green and inp.skan_status_green

        return MobileAppTrackingReport(
            mmp_bridge_valid=mmp_ok,
            skan_4_ready=skan_ok,
            live_status_green=live_green,
            findings=tuple(findings),
            passed=len(findings) == 0,
        )

    def audit_saas_subscription(
        self, inp: SaasSubscriptionTrackingInput
    ) -> SaasSubscriptionTrackingReport:
        findings: List[str] = []

        if not inp.day0_db_persists_fbp_fbc_email_external_id:
            findings.append(
                "SAAS_DAY0_ATTRIBUTION_KEYS_NOT_PERSISTED: Save _fbp, _fbc, email, and "
                "external_id in DB on Day 0 StartTrial."
            )
        if not inp.activation_proxy_within_48h_enabled:
            findings.append(
                "SAAS_ACTIVATION_PROXY_MISSING: Send ActivatedTrial proxy event within "
                "first 48 hours of trial signup."
            )
        if not inp.delayed_billing_webhook_configured:
            findings.append(
                "SAAS_DELAYED_WEBHOOK_MISSING: Configure Stripe invoice.payment_succeeded "
                "webhook to send CAPI Subscribe/Purchase with saved _fbc and email."
            )
        if not inp.stripe_test_mode_webhook_capi_200_ok:
            findings.append(
                "SAAS_STRIPE_TEST_WEBHOOK_FAILED: Fire Stripe Test Mode "
                "invoice.payment_succeeded and confirm CAPI 200 OK."
            )
        if (
            inp.trial_to_paid_conversion_rate_pct is not None
            and inp.trial_to_paid_conversion_rate_pct < _MIN_SAAS_TRIAL_TO_PAID_PCT
        ):
            findings.append(
                f"SAAS_TRIAL_TO_PAID_CONVERSION_LOW: Trial-to-paid rate "
                f"{_q2(inp.trial_to_paid_conversion_rate_pct)}% < {_MIN_SAAS_TRIAL_TO_PAID_PCT}%; "
                "optimize on ActivatedTrial proxy."
            )

        return SaasSubscriptionTrackingReport(
            delayed_attribution_persisted=inp.day0_db_persists_fbp_fbc_email_external_id,
            webhook_pipeline_verified=(
                inp.delayed_billing_webhook_configured and inp.stripe_test_mode_webhook_capi_200_ok
            ),
            trial_to_paid_conversion_rate_pct=(
                _q2(inp.trial_to_paid_conversion_rate_pct)
                if inp.trial_to_paid_conversion_rate_pct is not None
                else None
            ),
            findings=tuple(findings),
            passed=len(findings) == 0,
        )

    def audit(self, inp: Chapter17MultiBusinessModelInput) -> Chapter17MultiBusinessModelReport:
        return self.run_audit(inp)

    def run_audit(
        self, inp: Chapter17MultiBusinessModelInput
    ) -> Chapter17MultiBusinessModelReport:
        fix_plan: List[str] = []
        warnings: List[str] = []
        scaling_blocked = False

        lead_report = None
        if inp.lead_gen is not None:
            lead_report = self.audit_lead_gen(inp.lead_gen)
            fix_plan.extend(lead_report.findings)
            if any(f.split(":", 1)[0] in _LEAD_GEN_BLOCK_CODES for f in lead_report.findings):
                scaling_blocked = True

        crm_report = None
        if inp.crm_capi is not None:
            crm_report = self.audit_crm_capi(inp.crm_capi)
            fix_plan.extend(crm_report.findings)
            if any(f.split(":", 1)[0] in _CRM_CAPI_BLOCK_CODES for f in crm_report.findings):
                scaling_blocked = True

        ctwa_report = None
        if inp.conversational_commerce is not None:
            ctwa_report = self.audit_conversational_commerce(inp.conversational_commerce)
            fix_plan.extend(ctwa_report.findings)
            if any(f.split(":", 1)[0] in _CTWA_BLOCK_CODES for f in ctwa_report.findings):
                scaling_blocked = True

        app_report = None
        if inp.mobile_app is not None:
            app_report = self.audit_mobile_app(inp.mobile_app)
            fix_plan.extend(app_report.findings)
            if any(f.split(":", 1)[0] in _APP_BLOCK_CODES for f in app_report.findings):
                scaling_blocked = True

        saas_report = None
        if inp.saas_subscription is not None:
            saas_report = self.audit_saas_subscription(inp.saas_subscription)
            fix_plan.extend(saas_report.findings)
            if any(f.split(":", 1)[0] in _SAAS_BLOCK_CODES for f in saas_report.findings):
                scaling_blocked = True

        if all(
            r is None
            for r in (lead_report, crm_report, ctwa_report, app_report, saas_report)
        ):
            warnings.append(
                "No Chapter 17 Multi-Business Model telemetry provided; audit skipped."
            )

        return Chapter17MultiBusinessModelReport(
            ad_account_id=inp.ad_account_id,
            lead_gen_report=lead_report,
            crm_capi_report=crm_report,
            conversational_commerce_report=ctwa_report,
            mobile_app_report=app_report,
            saas_subscription_report=saas_report,
            scaling_blocked=scaling_blocked,
            priority_fix_plan=tuple(fix_plan),
            warnings=tuple(warnings),
            overall_passed=len(fix_plan) == 0,
        )
