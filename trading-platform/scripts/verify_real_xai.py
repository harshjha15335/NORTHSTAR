"""Opt-in, one-request real Grok connectivity check; no trading or database access."""

import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

import httpx

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))

from app.config import settings


def verify():
    endpoint = urlsplit(settings.xai_base_url)
    report = {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "kind": "real_xai_minimal_structured_connectivity",
        "configured_host": endpoint.hostname,
        "configured_model": settings.xai_model,
        "network_requests": 0,
        "paper_only": not settings.enable_live_trading,
        "scope": "Connectivity and tiny structured output only; no market evidence or trading decision.",
        "status": "blocked",
    }
    if os.getenv("RUN_LIVE_PROVIDER_TESTS") != "1":
        report["reason"] = "Explicit RUN_LIVE_PROVIDER_TESTS=1 opt-in required"
    elif settings.enable_live_trading:
        report["reason"] = "Paper-only guard rejected live-trading configuration"
    elif (
        endpoint.scheme != "https"
        or endpoint.hostname != "api.x.ai"
        or endpoint.port not in (None, 443)
        or endpoint.path.rstrip("/") != "/v1"
        or endpoint.username
        or endpoint.password
        or endpoint.query
        or endpoint.fragment
        or not settings.xai_model.lower().startswith("grok-")
    ):
        report["reason"] = "Effective configuration is not the official xAI endpoint and a Grok model"
    elif not settings.xai_api_key:
        report["reason"] = "xAI API key missing"
    else:
        payload = {
            "model": settings.xai_model,
            "messages": [{"role": "user", "content": "Return ok true."}],
            "max_tokens": 32,
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "connectivity_check",
                    "strict": True,
                    "schema": {
                        "type": "object",
                        "properties": {"ok": {"type": "boolean"}},
                        "required": ["ok"],
                        "additionalProperties": False,
                    },
                },
            },
        }
        started = time.perf_counter()
        report["network_requests"] = 1
        try:
            # No redirects, retries, tools, user evidence, or broker access.
            with httpx.Client(timeout=30, follow_redirects=False) as client:
                response = client.post(
                    "https://api.x.ai/v1/chat/completions",
                    headers={"Authorization": f"Bearer {settings.xai_api_key}"},
                    json=payload,
                )
            report["http_status"] = response.status_code
            report["status"] = "failed"
            if response.status_code == 200:
                body = response.json()
                content = json.loads(body["choices"][0]["message"]["content"])
                valid = isinstance(content, dict) and set(content) == {"ok"} and content["ok"] is True
                report["schema_valid"] = valid
                report["status"] = "passed" if valid else "failed"
                usage = body.get("usage", {})
                report["usage"] = {
                    key: usage[key]
                    for key in ("prompt_tokens", "completion_tokens", "total_tokens")
                    if isinstance(usage.get(key), int)
                }
            else:
                report["reason"] = "Provider rejected the request; response body deliberately omitted"
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError):
            report["status"] = "failed"
            report["reason"] = "Transport or structured-response validation failed; details sanitized"
        finally:
            report["latency_ms"] = round((time.perf_counter() - started) * 1000, 2)
    return report


if __name__ == "__main__":
    result = verify()
    artifact = BACKEND.parents[1] / "audit" / "phase3-xai-results.json"
    artifact.parent.mkdir(parents=True, exist_ok=True)
    artifact.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result))
    sys.exit(0 if result["status"] == "passed" else 2)
