"""Chapter 18: Catalog, Feed Engineering & Dynamic Product Ads (DPA Mastery).

Implements Master Meta Ads Engineering Handbook Chapter 18 (Sections 18.1 - 18.4):
- 18.1 Catalog Match Rate >= 95% (content_ids, content_type product vs product_group,
       catalog id / item_group_id alignment, Event Source Connection, ViewContent/
       AddToCart/Purchase match rates, Pixel Helper spot-check)
- 18.2 Product Feed Engineering & Custom Labels (custom_label_0..4 mapping for
       Margin, Velocity, Price Bucket, Stock, Season/Promo; Supplemental Feed;
       [SCALE] High Margin Best Sellers Product Set; OOS/Low-Stock bleed prevention)
- 18.3 Advantage+ Catalog Ads (ASC + Catalog unified cold prospecting on Broad
       with [SCALE] High Margin Best Sellers, Carousel or Collection Hero Video + 4
       cards, Dynamic Fields, 5%-10% Dynamic Retargeting 14/30d, zero Price: 0)
- 18.4 Catalog Creative Overlays & Dynamic Formats (Fit image / Pad vs Crop to fill,
       Info Overlays in contrast corner, zero blank % Off on full-price items,
       Multi-Image Slideshow, Feed/Stories/Reels placement fit across cards 1-10)

Strict engineering invariants:
- Pure Decimal arithmetic (allow_inf_nan=False, ROUND_HALF_UP), zero binary float.
- Pydantic v2 DTOs with ConfigDict(extra="ignore", frozen=True).
- O(1) lookup sets/dicts; zero quadratic scans; zero silent exception masking.
"""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import List, Literal, Optional, Tuple

from pydantic import BaseModel, ConfigDict, Field


_ZERO = Decimal("0")
_Q2 = Decimal("0.01")

# 18.1 Catalog Match Rate thresholds
_MIN_MATCH_RATE_PCT = Decimal("95.00")

# 18.2 Feed Engineering thresholds
_MIN_SKUS_FOR_CUSTOM_LABELS = 50
_MAX_LOW_MARGIN_SPEND_PCT = Decimal("30.00")
_MAX_OOS_LOW_STOCK_SPEND_PCT = Decimal("5.00")

# 18.3 Advantage+ Catalog Ads thresholds
_MIN_PRODUCTS_FOR_ADVANTAGE_CATALOG = 20
_MIN_RETARGETING_BUDGET_PCT = Decimal("5.00")
_MAX_RETARGETING_BUDGET_PCT = Decimal("10.00")
_VALID_RETARGETING_WINDOWS = frozenset({14, 30})
_VALID_COLD_AD_FORMATS = frozenset({"carousel", "collection_hero_video_plus_4_cards"})

# 18.4 Creative Overlays thresholds
_MIN_CATALOG_CTR_PCT = Decimal("1.00")

# Blocking code sets (O(1) membership)
_MATCH_RATE_BLOCK_CODES = frozenset(
    {
        "CH18_EVENT_SOURCE_NOT_CONNECTED",
        "CH18_CONTENT_TYPE_ID_MISMATCH",
        "CH18_CATALOG_ID_FORMAT_MISMATCH",
        "CH18_VIEW_CONTENT_MATCH_RATE_LOW",
        "CH18_ADD_TO_CART_MATCH_RATE_LOW",
        "CH18_PURCHASE_MATCH_RATE_LOW",
        "CH18_PIXEL_HELPER_SPOT_CHECK_FAILED",
    }
)
_FEED_BLOCK_CODES = frozenset(
    {
        "CH18_SUPPLEMENTAL_FEED_MISSING",
        "CH18_CUSTOM_LABELS_INCOMPLETE",
        "CH18_SCALE_PRODUCT_SET_MISSING",
        "CH18_OOS_LOW_STOCK_NOT_EXCLUDED",
        "CH18_LOW_MARGIN_SPEND_BLEED",
        "CH18_OOS_LOW_STOCK_BLEED",
    }
)
_ASC_CATALOG_BLOCK_CODES = frozenset(
    {
        "CH18_COLD_ADVANTAGE_CATALOG_DISABLED",
        "CH18_COLD_PROMOTED_SET_NOT_HIGH_MARGIN",
        "CH18_ZERO_PRICE_OR_BROKEN_CARD_DETECTED",
    }
)
_OVERLAY_BLOCK_CODES = frozenset(
    {
        "CH18_CROP_TO_FILL_CUTOFF_RISK",
        "CH18_OVERLAY_OBSTRUCTS_PRODUCT",
        "CH18_BLANK_DISCOUNT_BADGE_LEAK",
    }
)


def _q2(val: Decimal) -> Decimal:
    return val.quantize(_Q2, rounding=ROUND_HALF_UP)


# ---------------------------------------------------------------------------
# Input DTOs
# ---------------------------------------------------------------------------


class CatalogMatchRateInput(BaseModel):
    """18.1 Catalog Match Rate & Event Source Connection Telemetry."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    event_source_connected: bool = True
    pixel_content_type: Literal["product", "product_group", "unknown"] = "product"
    catalog_id_match_target: Literal["variant_id", "item_group_id", "mixed", "unknown"] = (
        "variant_id"
    )
    id_format_prefix_mismatch_detected: bool = False
    view_content_match_rate_pct: Decimal = Field(
        default=Decimal("98.00"), ge=0, le=100, allow_inf_nan=False
    )
    add_to_cart_match_rate_pct: Decimal = Field(
        default=Decimal("97.00"), ge=0, le=100, allow_inf_nan=False
    )
    purchase_match_rate_pct: Decimal = Field(
        default=Decimal("99.00"), ge=0, le=100, allow_inf_nan=False
    )
    pixel_helper_spot_check_passed: bool = True


class FeedEngineeringInput(BaseModel):
    """18.2 Product Feed Engineering & Custom Labels 0-4 Telemetry."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    total_skus: int = Field(default=100, ge=0)
    supplemental_feed_connected: bool = True
    custom_label_0_margin_mapped: bool = True
    custom_label_1_velocity_mapped: bool = True
    custom_label_2_price_bucket_mapped: bool = True
    custom_label_3_stock_mapped: bool = True
    custom_label_4_season_promo_mapped: bool = True
    scale_product_set_configured: bool = True
    out_of_stock_or_low_stock_excluded: bool = True
    low_margin_spend_share_pct: Decimal = Field(
        default=Decimal("10.00"), ge=0, le=100, allow_inf_nan=False
    )
    oos_or_low_stock_spend_share_pct: Decimal = Field(
        default=Decimal("0.00"), ge=0, le=100, allow_inf_nan=False
    )


class AdvantagePlusCatalogInput(BaseModel):
    """18.3 Advantage+ Catalog Ads (ASC + Catalog) & Retargeting Telemetry."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    total_distinct_products: int = Field(default=50, ge=0)
    cold_advantage_plus_catalog_enabled: bool = True
    cold_promoted_product_set_is_high_margin_best_sellers: bool = True
    cold_broad_audience_enabled: bool = True
    cold_ad_format: Literal[
        "carousel", "collection_hero_video_plus_4_cards", "single_image", "other"
    ] = "collection_hero_video_plus_4_cards"
    dynamic_fields_name_price_enabled: bool = True
    retargeting_budget_share_pct: Decimal = Field(
        default=Decimal("7.50"), ge=0, le=100, allow_inf_nan=False
    )
    retargeting_window_days: Optional[int] = Field(default=14, ge=1)
    retargeting_copy_addresses_objections: bool = True
    zero_price_cards_detected: bool = False
    missing_product_image_or_title_detected: bool = False
    broad_catalog_7d_cpa_usd: Optional[Decimal] = Field(
        default=None, ge=0, allow_inf_nan=False
    )
    baseline_cpa_usd: Optional[Decimal] = Field(
        default=None, ge=0, allow_inf_nan=False
    )


class CatalogCreativeOverlayInput(BaseModel):
    """18.4 Catalog Creative Overlays, Cropping & Dynamic Formats Telemetry."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    catalog_ctr_pct: Decimal = Field(
        default=Decimal("1.50"), ge=0, le=100, allow_inf_nan=False
    )
    crop_mode: Literal["fit_image_pad", "crop_to_fill"] = "fit_image_pad"
    info_overlay_enabled: bool = True
    overlay_covers_product_detected: bool = False
    blank_discount_on_full_price_detected: bool = False
    multi_image_slideshow_enabled: bool = True
    placements_fit_verified: bool = True


class Chapter18CatalogDpaInput(BaseModel):
    """Top-level input DTO for Chapter 18 Catalog, Feed Engineering & DPA Audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_account_id: str = Field(..., min_length=1)
    catalog_match_rate: Optional[CatalogMatchRateInput] = None
    feed_engineering: Optional[FeedEngineeringInput] = None
    advantage_plus_catalog: Optional[AdvantagePlusCatalogInput] = None
    creative_overlays: Optional[CatalogCreativeOverlayInput] = None


# ---------------------------------------------------------------------------
# Report DTOs
# ---------------------------------------------------------------------------


class CatalogMatchRateReport(BaseModel):
    """18.1 Catalog Match Rate Audit Report."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    event_source_connected: bool
    content_type_aligned: bool
    min_event_match_rate_pct: Decimal = Field(..., allow_inf_nan=False)
    findings: Tuple[str, ...]
    passed: bool


class FeedEngineeringReport(BaseModel):
    """18.2 Feed Engineering & Custom Labels Report."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    mapped_custom_labels_count: int
    scale_product_set_ready: bool
    low_margin_spend_share_pct: Decimal = Field(..., allow_inf_nan=False)
    oos_or_low_stock_spend_share_pct: Decimal = Field(..., allow_inf_nan=False)
    findings: Tuple[str, ...]
    passed: bool


class AdvantagePlusCatalogReport(BaseModel):
    """18.3 Advantage+ Catalog Ads Structure Report."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    cold_structure_valid: bool
    retargeting_budget_in_range: bool
    cpa_delta_pct: Optional[Decimal] = Field(default=None, allow_inf_nan=False)
    findings: Tuple[str, ...]
    passed: bool


class CatalogCreativeOverlayReport(BaseModel):
    """18.4 Catalog Creative Overlays & Cropping Report."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    catalog_ctr_pct: Decimal = Field(..., allow_inf_nan=False)
    fit_image_pad_enforced: bool
    overlay_hygiene_passed: bool
    findings: Tuple[str, ...]
    passed: bool


class Chapter18CatalogDpaReport(BaseModel):
    """Top-level report DTO for Chapter 18 Catalog, Feed Engineering & DPA Audit."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    ad_account_id: str
    catalog_match_rate_report: Optional[CatalogMatchRateReport] = None
    feed_engineering_report: Optional[FeedEngineeringReport] = None
    advantage_plus_catalog_report: Optional[AdvantagePlusCatalogReport] = None
    creative_overlays_report: Optional[CatalogCreativeOverlayReport] = None
    scaling_blocked: bool
    priority_fix_plan: Tuple[str, ...]
    warnings: Tuple[str, ...]
    overall_passed: bool


# ---------------------------------------------------------------------------
# Auditor Engine
# ---------------------------------------------------------------------------


class Chapter18CatalogDpaAuditor:
    """Audits Meta Ads Catalog Match Rate, Feed Engineering, ASC+Catalog, and Overlays."""

    @staticmethod
    def audit_catalog_match_rate(inp: CatalogMatchRateInput) -> CatalogMatchRateReport:
        """18.1: Enforce >= 95% match rate on ViewContent, AddToCart, Purchase and ID alignment."""
        findings: List[str] = []

        if not inp.event_source_connected:
            findings.append(
                "CH18_EVENT_SOURCE_NOT_CONNECTED: Commerce Manager > Catalog > Events "
                "has no active Dataset/Pixel connected."
            )

        content_type_aligned = (
            (inp.pixel_content_type == "product" and inp.catalog_id_match_target == "variant_id")
            or (
                inp.pixel_content_type == "product_group"
                and inp.catalog_id_match_target == "item_group_id"
            )
        )
        if not content_type_aligned:
            findings.append(
                f"CH18_CONTENT_TYPE_ID_MISMATCH: Pixel content_type='{inp.pixel_content_type}' "
                f"does not align with catalog target='{inp.catalog_id_match_target}' "
                "(product->variant_id, product_group->item_group_id)."
            )

        if inp.id_format_prefix_mismatch_detected:
            findings.append(
                "CH18_CATALOG_ID_FORMAT_MISMATCH: Pixel item_id format differs from "
                "Catalog id/item_group_id prefix (e.g., 99812 vs shopify_US_4455_99812)."
            )

        if inp.view_content_match_rate_pct < _MIN_MATCH_RATE_PCT:
            findings.append(
                f"CH18_VIEW_CONTENT_MATCH_RATE_LOW: ViewContent match rate "
                f"{_q2(inp.view_content_match_rate_pct)}% < {_MIN_MATCH_RATE_PCT}% target."
            )

        if inp.add_to_cart_match_rate_pct < _MIN_MATCH_RATE_PCT:
            findings.append(
                f"CH18_ADD_TO_CART_MATCH_RATE_LOW: AddToCart match rate "
                f"{_q2(inp.add_to_cart_match_rate_pct)}% < {_MIN_MATCH_RATE_PCT}% target."
            )

        if inp.purchase_match_rate_pct < _MIN_MATCH_RATE_PCT:
            findings.append(
                f"CH18_PURCHASE_MATCH_RATE_LOW: Purchase match rate "
                f"{_q2(inp.purchase_match_rate_pct)}% < {_MIN_MATCH_RATE_PCT}% target."
            )

        if not inp.pixel_helper_spot_check_passed:
            findings.append(
                "CH18_PIXEL_HELPER_SPOT_CHECK_FAILED: Pixel Helper content_ids not "
                "verified in Commerce Manager Catalog > Items."
            )

        min_rate = _q2(
            min(
                inp.view_content_match_rate_pct,
                inp.add_to_cart_match_rate_pct,
                inp.purchase_match_rate_pct,
            )
        )

        return CatalogMatchRateReport(
            event_source_connected=inp.event_source_connected,
            content_type_aligned=content_type_aligned,
            min_event_match_rate_pct=min_rate,
            findings=tuple(findings),
            passed=len(findings) == 0,
        )

    @staticmethod
    def audit_feed_engineering(inp: FeedEngineeringInput) -> FeedEngineeringReport:
        """18.2: Enforce custom_label_0..4, supplemental feed, [SCALE] set, and bleed guards."""
        findings: List[str] = []

        label_flags = (
            inp.custom_label_0_margin_mapped,
            inp.custom_label_1_velocity_mapped,
            inp.custom_label_2_price_bucket_mapped,
            inp.custom_label_3_stock_mapped,
            inp.custom_label_4_season_promo_mapped,
        )
        mapped_count = sum(1 for flag in label_flags if flag)

        if inp.total_skus >= _MIN_SKUS_FOR_CUSTOM_LABELS:
            if not inp.supplemental_feed_connected:
                findings.append(
                    "CH18_SUPPLEMENTAL_FEED_MISSING: 50+ SKUs require a Supplemental Feed "
                    "(DataFeedWatch/Feedonomics/Simprosys/Google Sheet) for custom labels."
                )
            if mapped_count < len(label_flags):
                findings.append(
                    f"CH18_CUSTOM_LABELS_INCOMPLETE: Only {mapped_count}/5 custom_label_0..4 "
                    "slots mapped (Margin, Velocity, Price Bucket, Stock, Season/Promo)."
                )

        if not inp.scale_product_set_configured:
            findings.append(
                "CH18_SCALE_PRODUCT_SET_MISSING: Create '[SCALE] High Margin Best Sellers' "
                "Product Set (In stock AND High_Margin AND Best_Seller AND != Low_Stock)."
            )

        if not inp.out_of_stock_or_low_stock_excluded:
            findings.append(
                "CH18_OOS_LOW_STOCK_NOT_EXCLUDED: Out-of-stock / Low-stock (e.g. XS-only) "
                "SKUs are not excluded from promoted Product Sets."
            )

        if inp.low_margin_spend_share_pct > _MAX_LOW_MARGIN_SPEND_PCT:
            findings.append(
                f"CH18_LOW_MARGIN_SPEND_BLEED: Low-margin SKUs consuming "
                f"{_q2(inp.low_margin_spend_share_pct)}% of spend (> {_MAX_LOW_MARGIN_SPEND_PCT}%)."
            )

        if inp.oos_or_low_stock_spend_share_pct > _MAX_OOS_LOW_STOCK_SPEND_PCT:
            findings.append(
                f"CH18_OOS_LOW_STOCK_BLEED: OOS/Low-stock SKUs consuming "
                f"{_q2(inp.oos_or_low_stock_spend_share_pct)}% of spend (> {_MAX_OOS_LOW_STOCK_SPEND_PCT}%)."
            )

        return FeedEngineeringReport(
            mapped_custom_labels_count=mapped_count,
            scale_product_set_ready=(
                inp.scale_product_set_configured and inp.out_of_stock_or_low_stock_excluded
            ),
            low_margin_spend_share_pct=_q2(inp.low_margin_spend_share_pct),
            oos_or_low_stock_spend_share_pct=_q2(inp.oos_or_low_stock_spend_share_pct),
            findings=tuple(findings),
            passed=len(findings) == 0,
        )

    @staticmethod
    def audit_advantage_plus_catalog(
        inp: AdvantagePlusCatalogInput,
    ) -> AdvantagePlusCatalogReport:
        """18.3: Validate ASC + Catalog cold structure and 5%-10% dynamic retargeting."""
        findings: List[str] = []

        if inp.total_distinct_products >= _MIN_PRODUCTS_FOR_ADVANTAGE_CATALOG:
            if not inp.cold_advantage_plus_catalog_enabled:
                findings.append(
                    "CH18_COLD_ADVANTAGE_CATALOG_DISABLED: Enable Advantage+ catalog ads ON "
                    "in Sales campaign for 20+ diverse products."
                )
            if not inp.cold_promoted_product_set_is_high_margin_best_sellers:
                findings.append(
                    "CH18_COLD_PROMOTED_SET_NOT_HIGH_MARGIN: Restrict Promoted Products to "
                    "'[SCALE] High Margin Best Sellers' instead of full unsegmented catalog."
                )
            if not inp.cold_broad_audience_enabled:
                findings.append(
                    "CH18_COLD_AUDIENCE_NOT_BROAD: Cold Advantage+ Catalog campaign should "
                    "target Broad Audience."
                )

        if inp.cold_ad_format not in _VALID_COLD_AD_FORMATS:
            findings.append(
                f"CH18_COLD_AD_FORMAT_SUBOPTIMAL: Ad format '{inp.cold_ad_format}' should be "
                "Carousel or Collection (1 Hero Video + 4 Product Cards)."
            )

        if not inp.dynamic_fields_name_price_enabled:
            findings.append(
                "CH18_DYNAMIC_FIELDS_MISSING: Enable Dynamic Fields (+ Product Name, Price) "
                "on catalog cards."
            )

        retargeting_in_range = (
            _MIN_RETARGETING_BUDGET_PCT
            <= inp.retargeting_budget_share_pct
            <= _MAX_RETARGETING_BUDGET_PCT
        )
        if not retargeting_in_range:
            findings.append(
                f"CH18_RETARGETING_BUDGET_OUT_OF_RANGE: Dynamic Retargeting budget share "
                f"{_q2(inp.retargeting_budget_share_pct)}% outside 5.00%-10.00% band."
            )
        if inp.retargeting_budget_share_pct > _ZERO:
            if inp.retargeting_window_days not in _VALID_RETARGETING_WINDOWS:
                findings.append(
                    f"CH18_RETARGETING_WINDOW_INVALID: Retargeting window "
                    f"{inp.retargeting_window_days}d should be 14 or 30 days (viewed/ATC, not purchased)."
                )
            if not inp.retargeting_copy_addresses_objections:
                findings.append(
                    "CH18_RETARGETING_OBJECTION_COPY_MISSING: Dynamic Retargeting copy must "
                    "address buyer objections."
                )

        if inp.zero_price_cards_detected or inp.missing_product_image_or_title_detected:
            findings.append(
                "CH18_ZERO_PRICE_OR_BROKEN_CARD_DETECTED: Advanced Preview detected Price: 0 "
                "or missing product name/image on catalog cards."
            )

        cpa_delta_pct: Optional[Decimal] = None
        if (
            inp.broad_catalog_7d_cpa_usd is not None
            and inp.baseline_cpa_usd is not None
            and inp.baseline_cpa_usd > _ZERO
        ):
            if inp.broad_catalog_7d_cpa_usd == _ZERO:
                findings.append(
                    "CH18_BROAD_CATALOG_ZERO_CPA_TELEMETRY: Broad catalog 7d CPA is $0.00 "
                    "(zero-conversion or missing telemetry); cannot evaluate CPA improvement vs baseline."
                )
            else:
                cpa_delta_pct = _q2(
                    ((inp.broad_catalog_7d_cpa_usd - inp.baseline_cpa_usd) / inp.baseline_cpa_usd)
                    * Decimal("100")
                )
                if cpa_delta_pct > _ZERO:
                    findings.append(
                        f"CH18_BROAD_CATALOG_CPA_WORSE_THAN_BASELINE: Broad catalog 7d CPA "
                        f"${_q2(inp.broad_catalog_7d_cpa_usd)} is +{cpa_delta_pct}% above baseline "
                        f"${_q2(inp.baseline_cpa_usd)}."
                    )

        cold_applicable = inp.total_distinct_products >= _MIN_PRODUCTS_FOR_ADVANTAGE_CATALOG
        cold_valid = (
            (
                not cold_applicable
                or (
                    inp.cold_advantage_plus_catalog_enabled
                    and inp.cold_promoted_product_set_is_high_margin_best_sellers
                    and inp.cold_broad_audience_enabled
                )
            )
            and inp.cold_ad_format in _VALID_COLD_AD_FORMATS
            and inp.dynamic_fields_name_price_enabled
            and not inp.zero_price_cards_detected
            and not inp.missing_product_image_or_title_detected
        )

        return AdvantagePlusCatalogReport(
            cold_structure_valid=cold_valid,
            retargeting_budget_in_range=retargeting_in_range,
            cpa_delta_pct=cpa_delta_pct,
            findings=tuple(findings),
            passed=len(findings) == 0,
        )

    @staticmethod
    def audit_creative_overlays(
        inp: CatalogCreativeOverlayInput,
    ) -> CatalogCreativeOverlayReport:
        """18.4: Enforce Fit image padding, clean contrast overlays, no blank % Off, slideshow."""
        findings: List[str] = []

        if inp.crop_mode == "crop_to_fill":
            findings.append(
                "CH18_CROP_TO_FILL_CUTOFF_RISK: Switch Crop Images from 'Crop to fill' "
                "to 'Fit image (Pad with white/matching background)' to prevent head/product cutoffs."
            )

        if inp.catalog_ctr_pct < _MIN_CATALOG_CTR_PCT:
            findings.append(
                f"CH18_CATALOG_CTR_LOW: Catalog CTR {_q2(inp.catalog_ctr_pct)}% < "
                f"{_MIN_CATALOG_CTR_PCT}%; apply price/discount/shipping overlays and slideshow."
            )

        if not inp.info_overlay_enabled:
            findings.append(
                "CH18_INFO_OVERLAY_MISSING: Add Shape + Information Overlay (Percentage Off, "
                "Strikethrough Price, or Free Shipping) in top-right/bottom-left contrast color."
            )

        if inp.overlay_covers_product_detected:
            findings.append(
                "CH18_OVERLAY_OBSTRUCTS_PRODUCT: Ad Preview cards 1-10 show overlay covering "
                "the product; reposition to corner."
            )

        if inp.blank_discount_on_full_price_detected:
            findings.append(
                "CH18_BLANK_DISCOUNT_BADGE_LEAK: Non-discounted products render a blank '% Off' "
                "overlay; filter discount badge to sale items only."
            )

        if not inp.multi_image_slideshow_enabled:
            findings.append(
                "CH18_MULTI_IMAGE_SLIDESHOW_DISABLED: Enable Multi-Image Slideshow for "
                "multi-angle motion."
            )

        if not inp.placements_fit_verified:
            findings.append(
                "CH18_PLACEMENT_FIT_UNVERIFIED: Verify image fit across Feed, Stories, and Reels "
                "for carousel cards 1-10."
            )

        overlay_hygiene = (
            inp.info_overlay_enabled
            and not inp.overlay_covers_product_detected
            and not inp.blank_discount_on_full_price_detected
            and inp.placements_fit_verified
        )

        return CatalogCreativeOverlayReport(
            catalog_ctr_pct=_q2(inp.catalog_ctr_pct),
            fit_image_pad_enforced=inp.crop_mode == "fit_image_pad",
            overlay_hygiene_passed=overlay_hygiene,
            findings=tuple(findings),
            passed=len(findings) == 0,
        )

    def audit(self, inp: Chapter18CatalogDpaInput) -> Chapter18CatalogDpaReport:
        return self.run_audit(inp)

    def run_audit(self, inp: Chapter18CatalogDpaInput) -> Chapter18CatalogDpaReport:
        """Execute all provided Chapter 18 sub-audits and aggregate blocking guardrails."""
        fix_plan: List[str] = []
        warnings: List[str] = []
        scaling_blocked = False

        match_report = None
        if inp.catalog_match_rate is not None:
            match_report = self.audit_catalog_match_rate(inp.catalog_match_rate)
            fix_plan.extend(match_report.findings)
            if any(f.split(":", 1)[0] in _MATCH_RATE_BLOCK_CODES for f in match_report.findings):
                scaling_blocked = True

        feed_report = None
        if inp.feed_engineering is not None:
            feed_report = self.audit_feed_engineering(inp.feed_engineering)
            fix_plan.extend(feed_report.findings)
            if any(f.split(":", 1)[0] in _FEED_BLOCK_CODES for f in feed_report.findings):
                scaling_blocked = True

        asc_report = None
        if inp.advantage_plus_catalog is not None:
            asc_report = self.audit_advantage_plus_catalog(inp.advantage_plus_catalog)
            fix_plan.extend(asc_report.findings)
            if any(f.split(":", 1)[0] in _ASC_CATALOG_BLOCK_CODES for f in asc_report.findings):
                scaling_blocked = True

        overlay_report = None
        if inp.creative_overlays is not None:
            overlay_report = self.audit_creative_overlays(inp.creative_overlays)
            fix_plan.extend(overlay_report.findings)
            if any(f.split(":", 1)[0] in _OVERLAY_BLOCK_CODES for f in overlay_report.findings):
                scaling_blocked = True

        if all(
            r is None for r in (match_report, feed_report, asc_report, overlay_report)
        ):
            warnings.append(
                "No Chapter 18 Catalog & DPA telemetry provided; audit skipped."
            )

        return Chapter18CatalogDpaReport(
            ad_account_id=inp.ad_account_id,
            catalog_match_rate_report=match_report,
            feed_engineering_report=feed_report,
            advantage_plus_catalog_report=asc_report,
            creative_overlays_report=overlay_report,
            scaling_blocked=scaling_blocked,
            priority_fix_plan=tuple(fix_plan),
            warnings=tuple(warnings),
            overall_passed=len(fix_plan) == 0,
        )
