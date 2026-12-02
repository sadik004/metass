"""Chapter 1 Live Signal Lab: Real Meta CAPI v27.0 Test Events + SignalAuditor.

Loads credentials from e:\\Automata\\.env (never committed to git), builds a
PageView -> ViewContent -> AddToCart -> Purchase funnel with unhashed _fbp/_fbc
and SHA-256 normalized PII via MetaCapiDispatcher, verifies 48h SQLite dedup,
and audits the funnel telemetry with Chapter1SignalAuditor.

Usage:
    python scripts/run_ch1_live_lab.py --dry-run
    python scripts/run_ch1_live_lab.py
"""
from __future__ import annotations

import argparse
from decimal import Decimal
import json
import os
from pathlib import Path
import sys
import time
import uuid


def _bootstrap_src_path() -> Path:
    script_path = Path(__file__).resolve()
    repo_root = script_path.parents[1]
    src_dir = repo_root / "src"
    if src_dir.is_dir() and str(src_dir) not in sys.path:
        sys.path.insert(0, str(src_dir))
    return repo_root


REPO_ROOT = _bootstrap_src_path()

from cortexa.contracts.meta_ads_models import (  # noqa: E402
    CapiCustomDataDTO,
    CapiDispatchRequestDTO,
    CapiEventDTO,
    CapiUserDataDTO,
)
from cortexa.gateways.meta_capi import (  # noqa: E402
    MetaCapiDispatcher,
    MetaGraphV27Client,
    build_fbc,
)
from cortexa.gateways.sqlite_state_store import SqliteStateStore  # noqa: E402
from cortexa.session.chapter1_signal_auditor import (  # noqa: E402
    PixelEventSample,
    SignalTelemetryInput,
    StoreOrderSample,
    TestEventObservation,
)
from cortexa.session.meta_ads_browser_bridge import MetaAdsBrowserBridge  # noqa: E402


def _load_env_file(env_path: Path) -> None:
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


def _build_demo_funnel(
    *,
    pixel_id: str,
    test_event_code: str,
    site_url: str,
    now_epoch: int,
    run_id: str,
) -> tuple[CapiDispatchRequestDTO, SignalTelemetryInput]:
    fbc = build_fbc("IwAR0LabCaseSensitiveFbclid123", creation_time_ms=now_epoch * 1000)
    fbp = f"fb.1.{now_epoch}.9876543210"
    user_data = CapiUserDataDTO(
        em=("  Test.Buyer@Example.com ",),
        ph=("+880 1711-000000",),
        fn=("Rahim",),
        ln=("Uddin",),
        country=("BD",),
        external_id=(f"cust_{run_id}",),
        fbc=fbc,
        fbp=fbp,
        client_ip_address="103.10.20.30",
        client_user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0.0.0",
    )

    events = (
        CapiEventDTO(
            event_name="PageView",
            event_time=now_epoch - 30,
            event_id=f"pv_{run_id}",
            user_data=user_data,
            action_source="website",
            event_source_url=site_url,
        ),
        CapiEventDTO(
            event_name="ViewContent",
            event_time=now_epoch - 20,
            event_id=f"vc_{run_id}",
            user_data=user_data,
            action_source="website",
            event_source_url=f"{site_url}/products/demo-wallet",
            custom_data=CapiCustomDataDTO(
                currency="USD",
                value=Decimal("49.50"),
                content_ids=("SKU_DEMO_01",),
                content_type="product",
                num_items=1,
            ),
        ),
        CapiEventDTO(
            event_name="AddToCart",
            event_time=now_epoch - 10,
            event_id=f"atc_{run_id}",
            user_data=user_data,
            action_source="website",
            event_source_url=f"{site_url}/cart",
            custom_data=CapiCustomDataDTO(
                currency="USD",
                value=Decimal("49.50"),
                content_ids=("SKU_DEMO_01",),
                content_type="product",
                num_items=1,
            ),
        ),
        CapiEventDTO(
            event_name="Purchase",
            event_time=now_epoch,
            event_id=f"ord_{run_id}",
            user_data=user_data,
            action_source="website",
            event_source_url=f"{site_url}/thank-you",
            custom_data=CapiCustomDataDTO(
                currency="USD",
                value=Decimal("49.50"),
                content_ids=("SKU_DEMO_01",),
                content_type="product",
                num_items=1,
                order_id=f"ORD-{run_id}",
            ),
        ),
    )

    capi_req = CapiDispatchRequestDTO(
        pixel_id=pixel_id,
        events=events,
        test_event_code=test_event_code,
        is_production=False,
    )

    telemetry = SignalTelemetryInput(
        site_url=f"{site_url}/thank-you",
        pixel_id=pixel_id,
        currency="USD",
        script_urls=[
            "https://connect.facebook.net/en_US/fbevents.js",
            f"{site_url}/gtm.js",
        ],
        network_endpoints=[f"{site_url}/g/collect"],
        cookies={"_fbp": fbp, "_fbc": fbc},
        datalayer_events=[
            {
                "event": "purchase",
                "ecommerce": {
                    "transaction_id": f"ORD-{run_id}",
                    "value": "49.50",
                    "currency": "USD",
                    "items": [{"item_id": "SKU_DEMO_01", "price": "49.50", "quantity": 1}],
                },
            }
        ],
        pixel_events=[
            PixelEventSample(
                event_name="Purchase",
                event_id=f"ord_{run_id}",
                value=Decimal("49.50"),
                currency="USD",
            )
        ],
        store_orders=[
            StoreOrderSample(
                order_id=f"ORD-{run_id}",
                event_id=f"ord_{run_id}",
                net_amount=Decimal("49.50"),
                currency="USD",
            )
        ],
        test_events=[
            TestEventObservation(
                event_name="Purchase",
                event_id=f"ord_{run_id}",
                connection_method="browser",
                deduplicated=True,
                emq_score=Decimal("8.8"),
            ),
            TestEventObservation(
                event_name="Purchase",
                event_id=f"ord_{run_id}",
                connection_method="server",
                deduplicated=True,
                emq_score=Decimal("9.1"),
                test_event_code=test_event_code,
            ),
        ],
        production_capi_payloads=[{"event_name": "Purchase"}],
    )
    return capi_req, telemetry


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Chapter 1 Live Signal Lab")
    parser.add_argument("--env-file", default=str(REPO_ROOT / ".env"))
    parser.add_argument("--dry-run", action="store_true", help="Validate payload & Ch1 audit without network calls")
    args = parser.parse_args()

    _load_env_file(Path(args.env_file))

    pixel_id = os.environ.get("META_PIXEL_ID", "").strip() or ("123456789012345" if args.dry_run else "")
    token = os.environ.get("META_CAPI_TOKEN", "").strip() or ("DRY_RUN_TOKEN" if args.dry_run else "")
    test_code = os.environ.get("META_TEST_EVENT_CODE", "").strip() or ("TEST_DRY_RUN" if args.dry_run else "")
    site_url = os.environ.get("SHOPIFY_DEV_STORE_URL", "").strip() or "https://metrics.example-store.com"

    if not args.dry_run and (not pixel_id or not token or not test_code):
        print(
            "MISSING_CREDENTIALS: Set META_PIXEL_ID, META_CAPI_TOKEN, and META_TEST_EVENT_CODE "
            f"in {args.env_file} (see .env.example). Use --dry-run to test offline.",
            file=sys.stderr,
        )
        return 2

    now_epoch = int(time.time())
    run_id = uuid.uuid4().hex[:8]
    capi_req, telemetry = _build_demo_funnel(
        pixel_id=pixel_id,
        test_event_code=test_code,
        site_url=site_url,
        now_epoch=now_epoch,
        run_id=run_id,
    )

    client = MetaGraphV27Client(access_token=token)
    store = SqliteStateStore(":memory:")
    dispatcher = MetaCapiDispatcher(client, state_store=store)
    serialized_events = [dispatcher._serialize_event(ev)[0] for ev in capi_req.events]

    ch1_report = MetaAdsBrowserBridge.audit_chapter1_signals(telemetry)

    if args.dry_run:
        summary = {
            "mode": "dry_run",
            "pixel_id": pixel_id,
            "test_event_code": test_code,
            "events_prepared": len(serialized_events),
            "purchase_user_data_hashed_em_len": len(serialized_events[-1]["user_data"]["em"][0]),
            "fbc_preserved_case": serialized_events[-1]["user_data"]["fbc"],
            "ch1_overall_passed": ch1_report.overall_passed,
            "ch1_stack_detected": ch1_report.stack_detection.detected_stack,
            "ch1_value_anomalies": len(ch1_report.value_anomalies),
            "ch1_datalayer_breaks": len(ch1_report.datalayer_breaks),
        }
        print(json.dumps(summary, indent=2, default=str))
        return 0

    result = dispatcher.dispatch_web_events(capi_req)
    dup_recheck = dispatcher.dispatch_web_events(capi_req)
    live_summary = {
        "mode": "live",
        "pixel_id": pixel_id,
        "test_event_code": test_code,
        "dispatched_count": result.dispatched_count,
        "events_received_by_meta": result.events_received,
        "events_deduped_skipped_on_retry": dup_recheck.dedup_skipped_count,
        "fbtrace_id": result.fbtrace_id,
        "deferred_to_queue": result.deferred_to_queue,
        "emq_warnings": list(result.emq_warnings),
        "ch1_overall_passed": ch1_report.overall_passed,
        "ch1_stack_detected": ch1_report.stack_detection.detected_stack,
    }
    print(json.dumps(live_summary, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
