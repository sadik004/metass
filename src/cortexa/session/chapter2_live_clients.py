from __future__ import annotations

import json
import random
from collections.abc import Callable, Sequence
from decimal import Decimal, InvalidOperation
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
