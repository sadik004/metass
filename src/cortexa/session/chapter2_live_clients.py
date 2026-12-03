from __future__ import annotations

import json
import random
from collections.abc import Callable, Sequence
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

import httpx
from pydantic import BaseModel, ConfigDict, Field, field_validator

GRAPH_API_V27_BASE_URL = "https://graph.facebook.com/v27.0"
META_RATE_LIMIT_CODES: frozenset[int] = frozenset({4, 17, 613, 80000, 80003, 80004})
VALID_ATTRIBUTION_WINDOWS: frozenset[str] = frozenset(
    {"1d_click", "7d_click", "28d_click", "1d_view", "1d_ev"}
)
DEPRECATED_VIEW_WINDOWS: frozenset[str] = frozenset({"7d_view", "28d_view"})


class ExternalApiError(RuntimeError):
    """Fail-closed exception for non-retryable or exhausted Graph API v27.0 calls."""

    def __init__(
        self,
        *,
        status_code: int,
        message: str,
        error_code: int | None = None,
        fbtrace_id: str | None = None,
    ) -> None:
        self.status_code = status_code
        self.error_code = error_code
        self.fbtrace_id = fbtrace_id
        self.message = message
        super().__init__(
            f"Meta Graph v27.0 error status={status_code} code={error_code} "
            f"fbtrace_id={fbtrace_id}: {message}"
        )


def _to_finite_decimal(value: object) -> Decimal:
    if isinstance(value, (bool, float)):
        raise ValueError("Boolean and binary float are prohibited; pass Decimal, int, or str.")
    try:
        dec = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError(f"Invalid Decimal value: {value!r}") from exc
    if not dec.is_finite():
        raise ValueError("Decimal value must be finite.")
    return dec


class OwnedDomainRecord(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore")

    id: str
    name: str
    verification_status: str = "unverified"


class AdSetAttributionRecord(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore")

    id: str
    name: str
    status: str
    attribution_spec: list[dict[str, Any]] = Field(default_factory=list)


class InsightsRowRecord(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore")

    spend: Decimal = Decimal("0.00")
    actions: list[dict[str, Any]] = Field(default_factory=list)
    action_values: list[dict[str, Any]] = Field(default_factory=list)

    @field_validator("spend", mode="before")
    @classmethod
    def _validate_spend(cls, v: object) -> Decimal:
        return _to_finite_decimal(v)


def _normalize_ad_account_id(ad_account_id: str) -> str:
    clean = ad_account_id.strip()
    if not clean:
        raise ValueError("ad_account_id must not be empty.")
    return clean if clean.startswith("act_") else f"act_{clean}"


class MetaMarketingApiClient:
    """Official Meta Graph API v27.0 read client with httpx DI & full-jitter retry."""

    def __init__(
        self,
        *,
        access_token: str,
        http_client: httpx.Client | None = None,
        base_url: str = GRAPH_API_V27_BASE_URL,
        max_retries: int = 3,
        base_backoff_ms: int = 250,
        max_backoff_ms: int = 4000,
        max_pages: int = 50,
        sleep_ms_fn: Callable[[int], None] | None = None,
        rng: random.Random | None = None,
    ) -> None:
        if not access_token.strip():
            raise ValueError("access_token must not be empty.")
        self._access_token = access_token.strip()
        self._client = http_client or httpx.Client(timeout=httpx.Timeout(30))
        self._owns_client = http_client is None
        self._base_url = base_url.rstrip("/")
        self._max_retries = max_retries
        self._base_backoff_ms = base_backoff_ms
        self._max_backoff_ms = max_backoff_ms
        self._max_pages = max_pages
        self._sleep_ms_fn = sleep_ms_fn
        self._rng = rng or random.Random()

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> MetaMarketingApiClient:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def _backoff_ms(self, attempt: int) -> int:
        ceiling = min(self._max_backoff_ms, self._base_backoff_ms * (1 << attempt))
        return self._rng.randint(0, ceiling)

    def _parse_meta_error(self, resp: httpx.Response) -> tuple[int | None, str | None, str]:
        try:
            body = resp.json()
        except ValueError:
            return None, None, resp.text[:300]
        err = body.get("error") if isinstance(body, dict) else None
        if isinstance(err, dict):
            raw_code = err.get("code")
            code = int(raw_code) if isinstance(raw_code, int) else None
            return code, err.get("fbtrace_id"), str(err.get("message", "Unknown Meta API error"))
        return None, None, resp.text[:300]

    def _get_json(self, path: str, params: dict[str, str]) -> dict[str, Any]:
        url = f"{self._base_url}/{path.lstrip('/')}"
        headers = {"Authorization": f"Bearer {self._access_token}"}

        for attempt in range(self._max_retries + 1):
            try:
                resp = self._client.get(url, params=params, headers=headers)
            except httpx.TransportError as exc:
                if attempt >= self._max_retries:
                    raise ExternalApiError(status_code=0, message=f"Transport failure: {exc}") from exc
                if self._sleep_ms_fn is not None:
                    self._sleep_ms_fn(self._backoff_ms(attempt))
                continue

            if 200 <= resp.status_code < 300:
                try:
                    data = resp.json()
                except ValueError as exc:
                    raise ExternalApiError(
                        status_code=resp.status_code,
                        message=f"Invalid JSON payload: {exc}",
                    ) from exc
                if not isinstance(data, dict):
                    raise ExternalApiError(
                        status_code=resp.status_code,
                        message="Expected JSON object from Meta Graph API.",
                    )
                return data

            err_code, fbtrace_id, err_msg = self._parse_meta_error(resp)
            is_retryable = (
                resp.status_code == 429
                or 500 <= resp.status_code < 600
                or (resp.status_code == 400 and err_code in META_RATE_LIMIT_CODES)
            )
            if not is_retryable or attempt >= self._max_retries:
                raise ExternalApiError(
                    status_code=resp.status_code,
                    error_code=err_code,
                    fbtrace_id=fbtrace_id,
                    message=err_msg,
                )

            if self._sleep_ms_fn is not None:
                self._sleep_ms_fn(self._backoff_ms(attempt))

        raise ExternalApiError(status_code=0, message="Exhausted retries unexpectedly.")

    def _get_paginated(self, path: str, params: dict[str, str]) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        seen_cursors: set[str] = set()
        query = dict(params)

        for _ in range(self._max_pages):
            payload = self._get_json(path, query)
            page_data = payload.get("data", [])
            if isinstance(page_data, list):
                rows.extend(item for item in page_data if isinstance(item, dict))

            paging = payload.get("paging")
            cursors = paging.get("cursors") if isinstance(paging, dict) else None
            after = cursors.get("after") if isinstance(cursors, dict) else None
            has_next = isinstance(paging, dict) and bool(paging.get("next"))
            if not has_next or not isinstance(after, str) or after in seen_cursors:
                break
            seen_cursors.add(after)
            query["after"] = after

        return rows

    def get_account_insights(
        self,
        ad_account_id: str,
        *,
        attribution_windows: Sequence[str] = ("7d_click", "1d_click", "1d_view"),
        date_preset: str = "last_30d",
    ) -> list[InsightsRowRecord]:
        normalized_windows = [w.strip().lower() for w in attribution_windows]
        deprecated = [w for w in normalized_windows if w in DEPRECATED_VIEW_WINDOWS]
        if deprecated:
            raise ValueError(f"Deprecated Meta attribution windows prohibited: {deprecated}")
        invalid = [w for w in normalized_windows if w not in VALID_ATTRIBUTION_WINDOWS]
        if invalid:
            raise ValueError(f"Unsupported Meta attribution windows: {invalid}")

        acct = _normalize_ad_account_id(ad_account_id)
        rows = self._get_paginated(
            f"{acct}/insights",
            {
                "fields": "spend,actions,action_values",
                "action_attribution_windows": json.dumps(normalized_windows),
                "date_preset": date_preset,
                "limit": "100",
            },
        )
        return [InsightsRowRecord.model_validate(row) for row in rows]

    def get_owned_domains(self, business_id: str) -> list[OwnedDomainRecord]:
        bm_id = business_id.strip()
        if not bm_id:
            raise ValueError("business_id must not be empty.")
        rows = self._get_paginated(
            f"{bm_id}/owned_domains",
            {"fields": "id,name,verification_status", "limit": "100"},
        )
        return [OwnedDomainRecord.model_validate(row) for row in rows]

    def get_adsets_attribution(self, ad_account_id: str) -> list[AdSetAttributionRecord]:
        acct = _normalize_ad_account_id(ad_account_id)
        rows = self._get_paginated(
            f"{acct}/adsets",
            {"fields": "id,name,status,attribution_spec", "limit": "100"},
        )
        return [AdSetAttributionRecord.model_validate(row) for row in rows]


class TokenCapabilityReport(BaseModel):
    """Result of preflighting a Meta Graph API v27.0 access token's granted scopes."""

    model_config = ConfigDict(frozen=True)

    is_valid: bool
    scopes: frozenset[str]
    has_ads_read: bool
    has_ads_management: bool
    has_business_management: bool
    can_read_insights: bool
    can_read_domains: bool
    missing_scopes: list[str] = Field(default_factory=list)
    source: str = "me/permissions"


def preflight_token_scopes(
    access_token: str,
    *,
    required_scopes: Sequence[str] = ("ads_read", "business_management"),
    app_access_token: str | None = None,
    http_client: httpx.Client | None = None,
    base_url: str = GRAPH_API_V27_BASE_URL,
) -> TokenCapabilityReport:
    """Verify token validity and granted permissions before running Graph v27.0 calls.

    Uses ``/me/permissions`` with ``Authorization: Bearer`` by default so tokens are
    never leaked in URL query strings. Only calls ``/debug_token`` when an explicit
    ``app_access_token`` is provided.
    """
    token = access_token.strip()
    if not token:
        raise ValueError("access_token must not be empty.")

    client = http_client or httpx.Client(timeout=httpx.Timeout(15))
    owns_client = http_client is None
    clean_base = base_url.rstrip("/")

    try:
        scopes: set[str] = set()
        is_valid = False
        source = "me/permissions"

        if app_access_token and app_access_token.strip():
            dbg_resp = client.get(
                f"{clean_base}/debug_token",
                params={"input_token": token},
                headers={"Authorization": f"Bearer {app_access_token.strip()}"},
            )
            if 200 <= dbg_resp.status_code < 300:
                dbg_json = dbg_resp.json()
                dbg_data = dbg_json.get("data") if isinstance(dbg_json, dict) else None
                if isinstance(dbg_data, dict) and isinstance(dbg_data.get("scopes"), list):
                    source = "debug_token"
                    is_valid = bool(dbg_data.get("is_valid", False))
                    scopes = {str(s).strip() for s in dbg_data["scopes"] if str(s).strip()}

        if not scopes and not is_valid:
            source = "me/permissions"
            perm_resp = client.get(
                f"{clean_base}/me/permissions",
                headers={"Authorization": f"Bearer {token}"},
            )
            if 200 <= perm_resp.status_code < 300:
                perm_json = perm_resp.json()
                rows = perm_json.get("data") if isinstance(perm_json, dict) else None
                if isinstance(rows, list):
                    is_valid = True
                    for item in rows:
                        if (
                            isinstance(item, dict)
                            and str(item.get("status", "")).lower() == "granted"
                            and item.get("permission")
                        ):
                            scopes.add(str(item["permission"]).strip())

        frozen_scopes = frozenset(scopes)
        has_ads_read = "ads_read" in frozen_scopes
        has_ads_management = "ads_management" in frozen_scopes
        has_biz = "business_management" in frozen_scopes
        missing = [s for s in required_scopes if s not in frozen_scopes]

        return TokenCapabilityReport(
            is_valid=is_valid,
            scopes=frozen_scopes,
            has_ads_read=has_ads_read,
            has_ads_management=has_ads_management,
            has_business_management=has_biz,
            can_read_insights=is_valid and (has_ads_read or has_ads_management),
            can_read_domains=is_valid and has_biz,
            missing_scopes=missing,
            source=source,
        )
    finally:
        if owns_client:
            client.close()


def _extract_action_decimal(
    items: Sequence[dict[str, Any]] | None,
    action_types: Sequence[str],
) -> Decimal:
    """Select the first matching priority action_type to prevent overlapping alias double-counting."""
    if not items:
        return Decimal("0")
    for target in action_types:
        target_l = target.lower()
        matched = [
            _to_finite_decimal(entry["value"])
            for entry in items
            if (
                isinstance(entry, dict)
                and str(entry.get("action_type", "")).lower() == target_l
                and entry.get("value") is not None
            )
        ]
        if matched:
            return sum(matched, Decimal("0"))
    return Decimal("0")


def _normalize_ranking(raw: object) -> str:
    val = str(raw or "UNKNOWN").strip().upper()
    allowed = {
        "ABOVE_AVERAGE",
        "AVERAGE",
        "BELOW_AVERAGE_35",
        "BELOW_AVERAGE_20",
        "BELOW_AVERAGE_10",
        "UNKNOWN",
    }
    return val if val in allowed else "UNKNOWN"


def build_chapter3_input_from_v27(
    ad_account_id: str,
    *,
    adset_payload: dict[str, Any],
    ad_insights_payload: dict[str, Any],
    adset_insights_baseline: dict[str, Any],
    adset_insights_current: dict[str, Any],
    target_cpa: Decimal = Decimal("25.00"),
    target_roas: Decimal | None = None,
    target_max_ecpm: Decimal = Decimal("30.00"),
    active_adsets_in_campaign: int = 1,
    significant_edits_7d: int = 0,
    conversion_action_types: Sequence[str] = (
        "purchase",
        "offsite_conversion.fb_pixel_purchase",
        "omni_purchase",
    ),
) -> Any:
    """Map raw Meta Graph API v27.0 adset + insights JSON into Chapter3AuctionInput."""
    from cortexa.session.chapter3_auction_auditor import (
        Chapter3AuctionInput,
        CpmSpikeInput,
        EcpmRankingsInput,
        LearningPhaseInput,
        TotalValueInput,
        map_v27_learning_status,
    )

    acct = _normalize_ad_account_id(ad_account_id)
    adset_id = str(adset_payload.get("id") or adset_insights_current.get("adset_id") or "unknown_adset")
    ad_id = str(ad_insights_payload.get("ad_id") or ad_insights_payload.get("id") or "unknown_ad")

    # Budget in Meta Graph API is in account minor units (cents)
    raw_daily_budget = adset_payload.get("daily_budget") or "0"
    daily_budget = (_to_finite_decimal(raw_daily_budget) / Decimal("100")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    raw_bid = adset_payload.get("bid_amount") or "0"
    advertiser_bid = (_to_finite_decimal(raw_bid) / Decimal("100")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    if advertiser_bid <= Decimal("0"):
        advertiser_bid = target_cpa

    learning_info = adset_payload.get("learning_stage_info") or {}
    raw_learning_status = str(learning_info.get("status") or adset_payload.get("effective_status") or "LEARNING")
    learning_status = map_v27_learning_status(raw_learning_status)
    raw_learning_conv = learning_info.get("conversions")
    if raw_learning_conv is not None:
        conversions_7d = int(_to_finite_decimal(raw_learning_conv))
    else:
        conversions_7d = int(_extract_action_decimal(adset_insights_current.get("actions"), conversion_action_types))

    # Current & baseline insights for CPM spike + EAR/CTR/CVR
    base_impr = max(1, int(_to_finite_decimal(adset_insights_baseline.get("impressions") or "0")))
    cur_impr = max(1, int(_to_finite_decimal(adset_insights_current.get("impressions") or "0")))
    base_spend = _to_finite_decimal(adset_insights_baseline.get("spend") or "0")
    cur_spend = _to_finite_decimal(adset_insights_current.get("spend") or "0")

    base_cpm = (
        _to_finite_decimal(adset_insights_baseline["cpm"])
        if adset_insights_baseline.get("cpm") is not None
        else ((base_spend * Decimal("1000")) / Decimal(base_impr)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
    )
    base_cpm = max(Decimal("0.01"), base_cpm)
    cur_cpm = (
        _to_finite_decimal(adset_insights_current["cpm"])
        if adset_insights_current.get("cpm") is not None
        else ((cur_spend * Decimal("1000")) / Decimal(cur_impr)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
    )

    base_ctr = _to_finite_decimal(adset_insights_baseline.get("ctr") or "0")
    cur_ctr = _to_finite_decimal(adset_insights_current.get("ctr") or "0")
    base_freq = _to_finite_decimal(adset_insights_baseline.get("frequency") or "1.0")
    cur_freq = _to_finite_decimal(adset_insights_current.get("frequency") or "1.0")

    base_clicks = max(1, int(_to_finite_decimal(adset_insights_baseline.get("clicks") or "0")))
    cur_clicks = max(1, int(_to_finite_decimal(adset_insights_current.get("clicks") or "0")))
    base_conv = _extract_action_decimal(adset_insights_baseline.get("actions"), conversion_action_types)
    cur_conv = _extract_action_decimal(adset_insights_current.get("actions"), conversion_action_types)
    base_cvr = ((base_conv / Decimal(base_clicks)) * Decimal("100")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    cur_cvr = ((cur_conv / Decimal(cur_clicks)) * Decimal("100")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )

    # Ad-level eCPM & rankings + profitability metrics
    ad_spend = _to_finite_decimal(ad_insights_payload.get("spend") or "0")
    ad_impr = int(_to_finite_decimal(ad_insights_payload.get("impressions") or "0"))
    ad_conv = _extract_action_decimal(ad_insights_payload.get("actions"), conversion_action_types)
    ad_rev = _extract_action_decimal(ad_insights_payload.get("action_values"), conversion_action_types)
    actual_cpa = (
        (ad_spend / ad_conv).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if ad_conv > Decimal("0")
        else None
    )
    actual_roas = (
        (ad_rev / ad_spend).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if ad_spend > Decimal("0") and ad_rev > Decimal("0")
        else None
    )

    ear_raw = (
        (cur_conv / Decimal(cur_impr)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
        if cur_conv > Decimal("0")
        else Decimal("0.0000")
    )
    ear = min(Decimal("1.0000"), max(Decimal("0.0000"), ear_raw))
    bid_strategy = str(adset_payload.get("bid_strategy") or "LOWEST_COST_WITHOUT_CAP").upper()
    capped_strategies = {"LOWEST_COST_WITH_BID_CAP", "COST_CAP", "LOWEST_COST_WITH_MIN_ROAS"}

    overlap_raw = adset_insights_current.get("auction_overlap_pct")
    ftir_raw = adset_insights_current.get("first_time_impression_ratio_pct")

    return Chapter3AuctionInput(
        ad_account_id=acct,
        total_value=TotalValueInput(
            adset_id=adset_id,
            advertiser_bid=advertiser_bid,
            estimated_action_rate=ear,
            user_value_score=Decimal("0.00"),
            bid_strategy=bid_strategy,
            is_bid_capped=(bid_strategy in capped_strategies),
        ),
        ecpm_rankings=EcpmRankingsInput(
            ad_id=ad_id,
            spend=ad_spend,
            impressions=ad_impr,
            quality_ranking=_normalize_ranking(ad_insights_payload.get("quality_ranking")),
            engagement_rate_ranking=_normalize_ranking(ad_insights_payload.get("engagement_rate_ranking")),
            conversion_rate_ranking=_normalize_ranking(ad_insights_payload.get("conversion_rate_ranking")),
            target_max_ecpm=target_max_ecpm,
            target_cpa=target_cpa,
            cpa=actual_cpa,
            target_roas=target_roas,
            roas=actual_roas,
        ),
        learning_phase=LearningPhaseInput(
            adset_id=adset_id,
            learning_status=learning_status,
            conversions_7d=conversions_7d,
            daily_budget=daily_budget,
            target_cpa=target_cpa,
            significant_edits_7d=significant_edits_7d,
            active_adsets_in_campaign=active_adsets_in_campaign,
            optimization_event=str(adset_payload.get("optimization_goal") or "PURCHASE").upper(),
        ),
        cpm_spike=CpmSpikeInput(
            adset_id=adset_id,
            baseline_cpm=base_cpm,
            current_cpm=cur_cpm,
            baseline_frequency_7d=base_freq,
            current_frequency_7d=cur_freq,
            baseline_ctr_pct=base_ctr,
            current_ctr_pct=cur_ctr,
            baseline_cvr_pct=base_cvr,
            current_cvr_pct=cur_cvr,
            auction_overlap_pct=_to_finite_decimal(overlap_raw) if overlap_raw is not None else None,
            first_time_impression_ratio_pct=_to_finite_decimal(ftir_raw) if ftir_raw is not None else None,
        ),
    )
