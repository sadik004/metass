from __future__ import annotations

import random
import re
import time
from decimal import Decimal
from typing import Any, Callable, Literal, Sequence
from urllib.parse import parse_qs, urlparse

import httpx
from pydantic import BaseModel, ConfigDict, Field

from cortexa.session.chapter1_signal_auditor import (
    audit_custom_data,
    audit_user_data_payload,
)

GTM_V2_BASE_URL = "https://tagmanager.googleapis.com/tagmanager/v2"
META_GRAPH_V27_BASE = "https://graph.facebook.com/v27.0"
META_RATE_LIMIT_ERROR_CODES: frozenset[int] = frozenset({4, 17, 613, 80000, 80003, 80004})

KNOWN_TRACKER_HOST_TOKENS: tuple[str, ...] = (
    "googletagmanager.com",
    "google-analytics.com",
    "connect.facebook.net",
    "facebook.com/tr",
)


class SignalAuditError(Exception):
    """Base domain exception for Chapter1SignalAuditor."""


class ExternalApiError(SignalAuditError):
    """Raised when an upstream HTTP or Tag Manager API call fails."""

    def __init__(self, message: str, status_code: int | None = None, payload: Any = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.payload = payload


# ============================================================================
# 3. GTM API v2 Container Tag / Trigger / Exception Client
# ============================================================================


class GtmContainerSnapshot(BaseModel):
    model_config = ConfigDict(frozen=True)

    account_id: str
    container_id: str
    workspace_id: str
    tags: list[dict[str, Any]]
    triggers: list[dict[str, Any]]
    blocking_trigger_ids: set[str]


class GtmApiV2Client:
    """Google Tag Manager API v2 client for auditing tags, triggers, and exceptions."""

    def __init__(
        self,
        access_token: str,
        timeout_seconds: Decimal = Decimal("10.0"),
        client: httpx.Client | None = None,
    ) -> None:
        if not access_token.strip():
            raise ValueError("access_token must not be empty.")
        self._access_token = access_token.strip()
        self._timeout = float(timeout_seconds)
        self._client = client or httpx.Client(
            base_url=GTM_V2_BASE_URL,
            timeout=self._timeout,
            headers={"Authorization": f"Bearer {self._access_token}"},
        )

    def _get_json(self, path: str, params: dict[str, str] | None = None) -> dict[str, Any]:
        try:
            response = self._client.get(path, params=params)
            response.raise_for_status()
            data = response.json()
        except httpx.HTTPStatusError as exc:
            raise ExternalApiError(
                f"GTM API returned HTTP {exc.response.status_code} for {path}.",
                status_code=exc.response.status_code,
                payload=exc.response.text,
            ) from exc
        except httpx.HTTPError as exc:
            raise ExternalApiError(f"Network error calling GTM API {path}: {exc}") from exc
        except ValueError as exc:
            raise ExternalApiError(f"Invalid JSON from GTM API {path}: {exc}") from exc

        if not isinstance(data, dict):
            raise ExternalApiError(f"Expected JSON object from GTM API {path}.")
        return data

    def _list_paginated(self, path: str, item_key: str, max_pages: int = 100) -> list[dict[str, Any]]:
        collected: list[dict[str, Any]] = []
        seen_tokens: set[str] = set()
        page_token: str | None = None
        for _ in range(max_pages):
            params = {"pageToken": page_token} if page_token else None
            payload = self._get_json(path, params=params)
            items = payload.get(item_key, [])
            if isinstance(items, list):
                collected.extend(items)
            next_token = payload.get("nextPageToken")
            if not isinstance(next_token, str) or not next_token.strip():
                break
            cleaned = next_token.strip()
            if cleaned in seen_tokens:
                break
            seen_tokens.add(cleaned)
            page_token = cleaned
        return collected

    def list_tags(self, account_id: str, container_id: str, workspace_id: str) -> list[dict[str, Any]]:
        parent = f"/accounts/{account_id}/containers/{container_id}/workspaces/{workspace_id}/tags"
        return self._list_paginated(parent, "tag")

    def list_triggers(self, account_id: str, container_id: str, workspace_id: str) -> list[dict[str, Any]]:
        parent = f"/accounts/{account_id}/containers/{container_id}/workspaces/{workspace_id}/triggers"
        return self._list_paginated(parent, "trigger")

    def audit_container_workspace(
        self,
        account_id: str,
        container_id: str,
        workspace_id: str,
    ) -> GtmContainerSnapshot:
        tags = self.list_tags(account_id, container_id, workspace_id)
        triggers = self.list_triggers(account_id, container_id, workspace_id)

        blocking_ids: set[str] = set()
        for tag in tags:
            for blocked_id in tag.get("blockingTriggerId", []) or []:
                blocking_ids.add(str(blocked_id))
        for trigger in triggers:
            trig_type = str(trigger.get("type", "")).lower()
            if "exception" in trig_type or "block" in trig_type:
                if "triggerId" in trigger:
                    blocking_ids.add(str(trigger["triggerId"]))

        return GtmContainerSnapshot(
            account_id=account_id,
            container_id=container_id,
            workspace_id=workspace_id,
            tags=tags,
            triggers=triggers,
            blocking_trigger_ids=blocking_ids,
        )


# ============================================================================
# 4. LiveSignalProbe (Adblock + fbclid + Consent)
# ============================================================================


class LiveSignalProbeResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    target_url: str
    fbclid_present: bool
    fbclid_value: str | None
    consent_signals: dict[str, str]
    blocked_endpoints: list[str]
    reachable_endpoints: list[str]
    block_ratio: Decimal


class LiveSignalProbe:
    """Probe a live page and tracker endpoints for fbclid, consent tokens, and blocking."""

    def __init__(
        self,
        tracker_urls: Sequence[str] | None = None,
        timeout_seconds: Decimal = Decimal("8.0"),
        client: httpx.Client | None = None,
    ) -> None:
        self._tracker_urls = list(tracker_urls) if tracker_urls is not None else [
            "https://www.googletagmanager.com/gtag/js?id=G-TEST000000",
            "https://connect.facebook.net/en_US/fbevents.js",
        ]
        self._timeout = float(timeout_seconds)
        self._client = client or httpx.Client(timeout=self._timeout, follow_redirects=True)

    @staticmethod
    def extract_fbclid(url: str) -> str | None:
        parsed = urlparse(url)
        params = parse_qs(parsed.query)
        values = params.get("fbclid")
        if not values:
            return None
        candidate = values[0].strip()
        return candidate or None

    @staticmethod
    def extract_consent_signals(html_or_headers: str) -> dict[str, str]:
        signals: dict[str, str] = {}
        patterns: dict[str, re.Pattern[str]] = {
            "ad_storage": re.compile(r"['\"]?ad_storage['\"]?\s*[:=]\s*['\"]?(granted|denied)['\"]?", re.I),
            "analytics_storage": re.compile(
                r"['\"]?analytics_storage['\"]?\s*[:=]\s*['\"]?(granted|denied)['\"]?", re.I
            ),
            "ad_user_data": re.compile(r"['\"]?ad_user_data['\"]?\s*[:=]\s*['\"]?(granted|denied)['\"]?", re.I),
            "ad_personalization": re.compile(
                r"['\"]?ad_personalization['\"]?\s*[:=]\s*['\"]?(granted|denied)['\"]?", re.I
            ),
        }
        for name, pat in patterns.items():
            match = pat.search(html_or_headers)
            if match:
                signals[name] = match.group(1).lower()
        return signals

    def probe(self, target_url: str) -> LiveSignalProbeResult:
        fbclid_val = self.extract_fbclid(target_url)

        try:
            page_resp = self._client.get(target_url)
            page_text = page_resp.text
            header_blob = "\n".join(f"{k}: {v}" for k, v in page_resp.headers.items())
            consent = self.extract_consent_signals(page_text + "\n" + header_blob)
        except httpx.HTTPError as exc:
            raise ExternalApiError(f"Failed to fetch target page {target_url}: {exc}") from exc

        blocked: list[str] = []
        reachable: list[str] = []

        for endpoint in self._tracker_urls:
            try:
                resp = self._client.head(endpoint)
                if resp.status_code >= 400:
                    blocked.append(endpoint)
                else:
                    reachable.append(endpoint)
            except httpx.HTTPError:
                blocked.append(endpoint)

        total = len(blocked) + len(reachable)
        block_ratio = (
            Decimal(len(blocked)) / Decimal(total)
            if total > 0
            else Decimal("0")
        )

        return LiveSignalProbeResult(
            target_url=target_url,
            fbclid_present=fbclid_val is not None,
            fbclid_value=fbclid_val,
            consent_signals=consent,
            blocked_endpoints=blocked,
            reachable_endpoints=reachable,
            block_ratio=block_ratio,
        )


# ============================================================================
# 5. Live v27.0 CAPI + Retry Dedup Verifier
# ============================================================================


class CapiEventPayload(BaseModel):
    model_config = ConfigDict(frozen=True)

    event_name: str = Field(min_length=1, max_length=64)
    event_time: int = Field(gt=0)
    event_id: str = Field(min_length=4, max_length=128)
    action_source: Literal["website", "app", "phone_call", "chat", "email", "other", "system_generated"]
    user_data: dict[str, Any]
    custom_data: dict[str, Any] | None = None


class CapiVerificationReport(BaseModel):
    model_config = ConfigDict(frozen=True)

    pixel_id: str
    event_id: str
    attempts_used: int
    accepted_count: int
    deduplicated_ok: bool
    graph_response: dict[str, Any]


class LiveV27CapiVerifier:
    """Send live events to Meta Conversions API v27.0 with retries and event_id dedup checks."""

    def __init__(
        self,
        pixel_id: str,
        access_token: str,
        max_retries: int = 3,
        backoff_base_seconds: Decimal = Decimal("0.5"),
        timeout_seconds: Decimal = Decimal("10.0"),
        client: httpx.Client | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        if not pixel_id.strip() or not access_token.strip():
            raise ValueError("pixel_id and access_token are required.")
        if max_retries < 1:
            raise ValueError("max_retries must be at least 1.")

        self._pixel_id = pixel_id.strip()
        self._access_token = access_token.strip()
        self._max_retries = max_retries
        self._backoff_base = backoff_base_seconds
        self._timeout = float(timeout_seconds)
        self._seen_event_keys: set[tuple[str, str]] = set()
        self._sleep_fn = sleep_fn
        self._client = client or httpx.Client(base_url=META_GRAPH_V27_BASE, timeout=self._timeout)

    @staticmethod
    def _serialize_wire_event(event: CapiEventPayload) -> dict[str, Any]:
        """Serialize event for Meta CAPI HTTP wire, emitting monetary Decimals as JSON numbers."""
        raw = event.model_dump(mode="json", exclude_none=True)
        cd = raw.get("custom_data")
        if isinstance(cd, dict):
            if "value" in cd and cd["value"] is not None:
                cd["value"] = float(Decimal(str(cd["value"])))
            contents = cd.get("contents")
            if isinstance(contents, list):
                for item in contents:
                    if isinstance(item, dict) and item.get("item_price") is not None:
                        item["item_price"] = float(Decimal(str(item["item_price"])))
        return raw

    def send_and_verify(
        self,
        event: CapiEventPayload,
        browser_event_ids: Sequence[str] = (),
        test_event_code: str | None = None,
    ) -> CapiVerificationReport:
        user_audit = audit_user_data_payload(event.user_data)
        if not user_audit.valid:
            raise SignalAuditError(
                f"Blocked CAPI v27.0 send due to user_data audit failure: {user_audit.findings}"
            )

        if event.custom_data is not None:
            ok, _, errs = audit_custom_data(event.custom_data)
            if not ok:
                raise SignalAuditError(f"Blocked CAPI v27.0 send due to custom_data failure: {errs}")

        body: dict[str, Any] = {
            "data": [self._serialize_wire_event(event)],
            "access_token": self._access_token,
        }
        if test_event_code:
            body["test_event_code"] = test_event_code

        endpoint = f"/{self._pixel_id}/events"
        last_error: Exception | None = None

        for attempt in range(1, self._max_retries + 1):
            try:
                resp = self._client.post(endpoint, json=body)
                if resp.status_code in (429, 500, 502, 503, 504):
                    raise ExternalApiError(
                        f"Retryable CAPI v27.0 status {resp.status_code}.",
                        status_code=resp.status_code,
                        payload=resp.text,
                    )
                if resp.status_code == 400:
                    try:
                        err_code = (resp.json().get("error") or {}).get("code")
                    except ValueError:
                        err_code = None
                    if err_code in META_RATE_LIMIT_ERROR_CODES:
                        raise ExternalApiError(
                            f"Retryable Meta rate-limit code {err_code} on HTTP 400.",
                            status_code=400,
                            payload=resp.text,
                        )
                resp.raise_for_status()
                data = resp.json()
                if not isinstance(data, dict):
                    raise ExternalApiError("CAPI v27.0 response was not a JSON object.")

                accepted = int(data.get("events_received", 0))
                event_key = (event.event_name.lower(), event.event_id)
                already_seen = event_key in self._seen_event_keys
                self._seen_event_keys.add(event_key)

                paired_with_browser = (not browser_event_ids) or (event.event_id in set(browser_event_ids))
                deduplicated_ok = accepted >= 1 and paired_with_browser and not already_seen

                return CapiVerificationReport(
                    pixel_id=self._pixel_id,
                    event_id=event.event_id,
                    attempts_used=attempt,
                    accepted_count=accepted,
                    deduplicated_ok=deduplicated_ok,
                    graph_response=data,
                )
            except httpx.HTTPStatusError as exc:
                raise ExternalApiError(
                    f"Non-retryable CAPI v27.0 status {exc.response.status_code}.",
                    status_code=exc.response.status_code,
                    payload=exc.response.text,
                ) from exc
            except ExternalApiError as exc:
                last_error = exc
            except httpx.HTTPError as exc:
                last_error = ExternalApiError(f"HTTP error calling CAPI v27.0: {exc}")
            except ValueError as exc:
                last_error = ExternalApiError(f"Invalid JSON from CAPI v27.0: {exc}")

            if attempt < self._max_retries:
                cap = float(self._backoff_base * Decimal(2 ** (attempt - 1)))
                self._sleep_fn(random.uniform(0.0, cap))

        raise ExternalApiError(
            f"Exhausted {self._max_retries} attempts for CAPI v27.0 event_id={event.event_id}: {last_error}"
        ) from last_error
