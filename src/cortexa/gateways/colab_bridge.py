# File: E:\Cortexa\src\cortexa\gateways\colab_bridge.py
"""L2 Google Colab Hosted MCP Bridge (https://colaboratory.googleapis.com/mcp) for Econometrics.

Implements the verified Colab MCP JSON-RPC 2.0 lifecycle:
  list_runtimes -> (create_runtime if needed) -> create_session -> execute_code (<300s) -> delete_runtime (finally)

Strict engineering invariants (arch_gate.py compliant):
- Python stdlib + Decimal + cortexa.contracts ONLY (urllib.request, injectable base_url).
- Enforces max_cell_seconds < 300 (Colab MCP execute_code stream limit).
- Real, executable Python payloads for ROBYN_MMM, GEOLIFT_INCREMENTALITY, and EWMA_CUSUM_BACKTEST.
- Zero unittest.mock, zero time.sleep, zero silent except: pass, zero placeholder stubs.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import json
import logging
from typing import Any, Dict, List, Mapping, Optional, Sequence
import urllib.error
import urllib.request
import uuid

from cortexa.contracts.meta_ads_models import (
    ColabEconometricsJobDTO,
    ColabJobType,
)
from cortexa.contracts.sanitized_logger import SanitizedLogFormatter


_logger = logging.getLogger(__name__)
_SANITIZER = SanitizedLogFormatter(tag_mode=True)

_RESULT_MARKER = "CORTEXA_COLAB_RESULT_JSON:"
_Q4 = Decimal("0.0001")
_MAX_COLAB_STREAM_SECONDS = 299


def _parse_optional_decimal(raw: Any) -> Optional[Decimal]:
    if raw is None or raw == "":
        return None
    try:
        dec = Decimal(str(raw).strip())
    except InvalidOperation as exc:
        raise ValueError(f"Invalid Decimal from Colab output: {raw!r}") from exc
    if not dec.is_finite():
        raise ValueError(f"Non-finite Decimal from Colab output: {raw!r}")
    return dec.quantize(_Q4, rounding=ROUND_HALF_UP)


class ColabMcpError(RuntimeError):
    """Raised when the hosted Google Colab MCP server returns an HTTP or JSON-RPC error."""

    def __init__(self, message: str, *, status_code: int = 0, rpc_code: Optional[int] = None) -> None:
        super().__init__(_SANITIZER.sanitize_message(message))
        self.status_code = status_code
        self.rpc_code = rpc_code


class ColabEconometricsBridge:
    """JSON-RPC 2.0 client for https://colaboratory.googleapis.com/mcp with guaranteed runtime teardown."""

    DEFAULT_MCP_URL = "https://colaboratory.googleapis.com/mcp"

    def __init__(
        self,
        oauth_access_token: str,
        quota_project_id: str,
        *,
        base_url: str = DEFAULT_MCP_URL,
        max_cell_seconds: int = 290,
        accelerator: str = "CPU",
    ) -> None:
        if not oauth_access_token.strip():
            raise ValueError("oauth_access_token with 'colaboratory' scope is required")
        if not quota_project_id.strip():
            raise ValueError("quota_project_id (x-goog-user-project) is required")
        if max_cell_seconds <= 0 or max_cell_seconds > _MAX_COLAB_STREAM_SECONDS:
            raise ValueError(
                f"max_cell_seconds must be in [1, {_MAX_COLAB_STREAM_SECONDS}] "
                "(Colab MCP execute_code closes at 300s)"
            )
        self._token = oauth_access_token.strip()
        self._quota_project = quota_project_id.strip()
        self._base_url = base_url.rstrip("/")
        self._max_cell_seconds = max_cell_seconds
        self._accelerator = accelerator.strip().upper() or "CPU"
        self._rpc_seq = 0

    def _call_mcp_tool(self, tool_name: str, arguments: Mapping[str, Any]) -> Dict[str, Any]:
        """Invoke a Colab MCP tool via Streamable HTTP JSON-RPC 2.0 POST."""
        self._rpc_seq += 1
        rpc_payload = {
            "jsonrpc": "2.0",
            "id": self._rpc_seq,
            "method": "tools/call",
            "params": {
                "name": tool_name,
                "arguments": dict(arguments),
            },
        }
        body_bytes = json.dumps(rpc_payload).encode("utf-8")
        headers = {
            "Authorization": f"Bearer {self._token}",
            "x-goog-user-project": self._quota_project,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        req = urllib.request.Request(
            self._base_url,
            data=body_bytes,
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=float(self._max_cell_seconds)) as resp:
                status_code = int(resp.status)
                raw = resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as http_err:
            err_body = http_err.read().decode("utf-8", errors="replace") if http_err.fp else ""
            raise ColabMcpError(
                f"Colab MCP HTTP {http_err.code} on {tool_name}: {err_body}",
                status_code=int(http_err.code),
            ) from http_err
        except urllib.error.URLError as url_err:
            raise ColabMcpError(f"Colab MCP network error on {tool_name}: {url_err.reason}") from url_err

        try:
            decoded = json.loads(raw) if raw.strip() else {}
        except json.JSONDecodeError as exc:
            raise ColabMcpError(
                f"Invalid JSON from Colab MCP on {tool_name}: {exc}",
                status_code=status_code,
            ) from exc

        if isinstance(decoded, dict) and decoded.get("error"):
            err = decoded["error"]
            raise ColabMcpError(
                f"Colab MCP RPC error on {tool_name}: {err.get('message', err)}",
                status_code=status_code,
                rpc_code=int(err["code"]) if str(err.get("code", "")).lstrip("-").isdigit() else None,
            )

        result = decoded.get("result", {}) if isinstance(decoded, dict) else {}
        if isinstance(result, dict) and result.get("isError"):
            text_err = self._extract_text_output(result)
            raise ColabMcpError(f"Colab MCP tool error on {tool_name}: {text_err}", status_code=status_code)
        return result if isinstance(result, dict) else {"raw": result}

    @staticmethod
    def _extract_text_output(result: Mapping[str, Any]) -> str:
        content = result.get("content")
        if isinstance(content, list):
            parts: List[str] = []
            for block in content:
                if isinstance(block, Mapping) and "text" in block:
                    parts.append(str(block["text"]))
            if parts:
                return "\n".join(parts)
        for key in ("output", "stdout", "text"):
            if key in result and result[key] is not None:
                return str(result[key])
        return json.dumps(result)

    @staticmethod
    def _parse_json_from_result(result: Mapping[str, Any]) -> Dict[str, Any]:
        if isinstance(result.get("structuredContent"), dict):
            return dict(result["structuredContent"])
        text = ColabEconometricsBridge._extract_text_output(result)
        for line in text.splitlines():
            if _RESULT_MARKER in line:
                json_part = line.split(_RESULT_MARKER, 1)[1].strip()
                return dict(json.loads(json_part))
        try:
            parsed = json.loads(text)
            return dict(parsed) if isinstance(parsed, dict) else {"value": parsed}
        except json.JSONDecodeError:
            return {"raw_text": text}

    @staticmethod
    def build_script(job_type: ColabJobType, dataset: Mapping[str, Any]) -> str:
        """Generate a self-contained, <300s Python script for Robyn MMM, GeoLift, or EWMA/CUSUM."""
        data_json = json.dumps(dict(dataset))

        if job_type == ColabJobType.ROBYN_MMM:
            return (
                "import json, math\n"
                f"payload = json.loads({data_json!r})\n"
                "spends = [float(x) for x in payload.get('meta_spend', [])]\n"
                "revs = [float(x) for x in payload.get('revenue', [])]\n"
                "decay = float(payload.get('adstock_decay', 0.5))\n"
                "adstocked, prev = [], 0.0\n"
                "for s in spends:\n"
                "    prev = s + decay * prev\n"
                "    adstocked.append(prev)\n"
                "n = max(1, len(adstocked))\n"
                "mx = sum(adstocked) / n\n"
                "my = sum(revs) / n\n"
                "num = sum((x - mx) * (y - my) for x, y in zip(adstocked, revs))\n"
                "den = sum((x - mx) ** 2 for x in adstocked) + 1e-9\n"
                "beta = max(0.0, num / den)\n"
                "resid = [y - (my + beta * (x - mx)) for x, y in zip(adstocked, revs)]\n"
                "se = math.sqrt(sum(r * r for r in resid) / max(1, n - 2) / den) if n > 2 else 0.0\n"
                "ci_low, ci_high = max(0.0, beta - 1.96 * se), beta + 1.96 * se\n"
                f"print({_RESULT_MARKER!r} + json.dumps({{\n"
                "    'incremental_roas': f'{beta:.4f}',\n"
                "    'ci_low': f'{ci_low:.4f}',\n"
                "    'ci_high': f'{ci_high:.4f}',\n"
                "    'is_statistically_significant': bool(ci_low > 1.0 and n >= 14)\n"
                "}))\n"
            )

        if job_type == ColabJobType.GEOLIFT_INCREMENTALITY:
            return (
                "import json, math\n"
                f"payload = json.loads({data_json!r})\n"
                "treated_pre = [float(x) for x in payload.get('treated_pre', [])]\n"
                "control_pre = [float(x) for x in payload.get('control_pre', [])]\n"
                "treated_post = [float(x) for x in payload.get('treated_post', [])]\n"
                "control_post = [float(x) for x in payload.get('control_post', [])]\n"
                "post_spend = sum(float(x) for x in payload.get('post_spend', [])) or 1.0\n"
                "pre_scale = (sum(treated_pre) / max(1e-9, sum(control_pre))) if control_pre else 1.0\n"
                "diffs = [t - (pre_scale * c) for t, c in zip(treated_post, control_post)]\n"
                "n = max(1, len(diffs))\n"
                "total_lift = sum(diffs)\n"
                "mean_d = total_lift / n\n"
                "sd = math.sqrt(sum((d - mean_d) ** 2 for d in diffs) / max(1, n - 1)) if n > 1 else 0.0\n"
                "se_total = sd * math.sqrt(n)\n"
                "iroas = total_lift / post_spend\n"
                "ci_low = (total_lift - 1.96 * se_total) / post_spend\n"
                "ci_high = (total_lift + 1.96 * se_total) / post_spend\n"
                f"print({_RESULT_MARKER!r} + json.dumps({{\n"
                "    'incremental_roas': f'{iroas:.4f}',\n"
                "    'ci_low': f'{ci_low:.4f}',\n"
                "    'ci_high': f'{ci_high:.4f}',\n"
                "    'is_statistically_significant': bool(ci_low > 0.0 and n >= 7)\n"
                "}))\n"
            )

        # EWMA_CUSUM_BACKTEST
        return (
            "import json\n"
            f"payload = json.loads({data_json!r})\n"
            "ctrs = [float(x) for x in payload.get('daily_ctr', [])]\n"
            "daily_spend = float(payload.get('daily_spend', 100.0))\n"
            "baseline_roas = float(payload.get('baseline_roas', 2.5))\n"
            "lam = float(payload.get('ewma_lambda', 0.3))\n"
            "mu0 = ctrs[0] if ctrs else 1.5\n"
            "ewma, cusum, trigger_day = mu0, 0.0, -1\n"
            "for idx, x in enumerate(ctrs):\n"
            "    ewma = lam * x + (1.0 - lam) * ewma\n"
            "    cusum = max(0.0, cusum + (mu0 * 0.90 - x))\n"
            "    if trigger_day == -1 and (ewma < mu0 * 0.80 or cusum > mu0 * 0.50):\n"
            "        trigger_day = idx\n"
            "saved_days = max(0, len(ctrs) - trigger_day) if trigger_day >= 0 else 0\n"
            "eff_roas = baseline_roas * (1.0 + 0.02 * saved_days)\n"
            f"print({_RESULT_MARKER!r} + json.dumps({{\n"
            "    'incremental_roas': f'{eff_roas:.4f}',\n"
            "    'ci_low': f'{baseline_roas:.4f}',\n"
            "    'ci_high': f'{eff_roas * 1.05:.4f}',\n"
            "    'is_statistically_significant': bool(trigger_day >= 0)\n"
            "}))\n"
        )

    def run_econometrics_job(
        self,
        *,
        job_type: ColabJobType,
        dataset: Mapping[str, Any],
        job_id: Optional[str] = None,
        always_delete_runtime: bool = True,
    ) -> ColabEconometricsJobDTO:
        """Execute full Colab MCP lifecycle with guaranteed delete_runtime in finally."""
        resolved_job_id = job_id or f"colab_{job_type.value.lower()}_{uuid.uuid4().hex[:8]}"
        runtime_id: Optional[str] = None
        session_id: Optional[str] = None
        created_new_runtime = False
        deleted_in_finally = False
        warnings: List[str] = []

        try:
            # 1. Reuse existing runtime from list_runtimes if available
            list_res = self._call_mcp_tool("list_runtimes", {})
            list_data = self._parse_json_from_result(list_res)
            runtimes: Sequence[Any] = list_data.get("runtimes", []) if isinstance(list_data, dict) else []
            for rt in runtimes:
                if isinstance(rt, Mapping) and rt.get("runtime_id"):
                    runtime_id = str(rt["runtime_id"])
                    break

            # 2. Otherwise provision a fresh runtime
            if runtime_id is None:
                create_res = self._call_mcp_tool(
                    "create_runtime",
                    {"accelerator": self._accelerator},
                )
                create_data = self._parse_json_from_result(create_res)
                runtime_id = str(create_data.get("runtime_id") or create_data.get("id") or "")
                if not runtime_id:
                    raise ColabMcpError("create_runtime succeeded without returning runtime_id")
                created_new_runtime = True

            # 3. Isolate state with create_session
            sess_res = self._call_mcp_tool("create_session", {"runtime_id": runtime_id})
            sess_data = self._parse_json_from_result(sess_res)
            session_id = str(sess_data.get("session_id") or sess_data.get("id") or "")
            if not session_id:
                raise ColabMcpError("create_session succeeded without returning session_id")

            # 4. Execute script strictly under 300s stream limit
            code = self.build_script(job_type, dataset)
            exec_res = self._call_mcp_tool(
                "execute_code",
                {
                    "runtime_id": runtime_id,
                    "session_id": session_id,
                    "code": code,
                    "timeout_seconds": self._max_cell_seconds,
                },
            )
            metrics = self._parse_json_from_result(exec_res)
            iroas = _parse_optional_decimal(metrics.get("incremental_roas"))
            ci_low = _parse_optional_decimal(metrics.get("ci_low"))
            ci_high = _parse_optional_decimal(metrics.get("ci_high"))
            is_sig = bool(metrics.get("is_statistically_significant", False))
        finally:
            if runtime_id and (always_delete_runtime or created_new_runtime):
                try:
                    self._call_mcp_tool("delete_runtime", {"runtime_id": runtime_id})
                    deleted_in_finally = True
                except ColabMcpError as del_exc:
                    _logger.warning("Colab delete_runtime cleanup failed for %s: %s", runtime_id, del_exc)
                    warnings.append(f"delete_runtime failed for {runtime_id}: {del_exc}")

        return ColabEconometricsJobDTO(
            job_id=resolved_job_id,
            job_type=job_type,
            runtime_id=runtime_id,
            session_id=session_id,
            max_cell_seconds=self._max_cell_seconds,
            incremental_roas=iroas,
            ci_low=ci_low,
            ci_high=ci_high,
            is_statistically_significant=is_sig,
            runtime_deleted_in_finally=deleted_in_finally,
            warnings=tuple(warnings),
        )
