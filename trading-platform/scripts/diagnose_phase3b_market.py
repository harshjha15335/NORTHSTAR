"""Bounded, read-only Twelve Data NSE diagnosis; writes only sanitized metadata."""

import json
import re
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.config import settings  # noqa: E402

TARGETS = {"ITC", "TATAMOTORS", "HDFCLIFE", "INFY", "RELIANCE"}
OUT = ROOT.parent / "audit" / "PHASE_3B_MARKET.json"
MAX_REQUESTS = 16


def safe_message(value, secret):
    message = str(value or "")[:1200].replace(secret, "[REDACTED]")
    message = re.sub(r"(?i)(api_?key|apikey|token)=([^&\s]+)", r"\1=[REDACTED]", message)
    message = re.sub(r"https?://\S+", "[URL REDACTED]", message)
    return message


def identity(row):
    if not isinstance(row, dict):
        return {}
    return {key: row[key] for key in (
        "symbol", "instrument_name", "name", "exchange", "mic_code", "currency",
        "country", "instrument_type", "datetime", "timestamp", "is_market_open",
        "close", "previous_close", "interval", "exchange_timezone", "access",
    ) if key in row}


def main():
    key = settings.twelve_data_api_key
    if not key:
        raise SystemExit("Effective Twelve Data credential is unavailable")
    if settings.twelve_data_base_url != "https://api.twelvedata.com":
        raise SystemExit("Expected official Twelve Data endpoint")
    records = []
    stop = False
    with httpx.Client(base_url=settings.twelve_data_base_url, timeout=10, follow_redirects=False) as client:
        def probe(label, endpoint, **params):
            nonlocal stop
            if stop or len(records) >= MAX_REQUESTS:
                return None
            begun = time.monotonic()
            record = {"label": label, "endpoint": endpoint, "params": params}
            try:
                response = client.get(endpoint, params={**params, "apikey": key})
                record["http_status"] = response.status_code
                record["latency_ms"] = round((time.monotonic() - begun) * 1000)
                record["credit_headers"] = {
                    name: response.headers.get(name)
                    for name in ("api-credits-used", "api-credits-left")
                    if response.headers.get(name) is not None
                }
                try:
                    body = response.json()
                except ValueError:
                    body = {}
                    record["json_error"] = True
                if isinstance(body, dict):
                    record["provider_status"] = body.get("status")
                    record["provider_code"] = body.get("code")
                    if body.get("message"):
                        record["provider_message"] = safe_message(body["message"], key)
                    if endpoint == "/api_usage":
                        record["usage"] = {k: v for k, v in body.items()
                                           if k in {"plan_category", "plan_limit", "plan_daily_limit",
                                                    "current_usage", "daily_usage", "timestamp"}}
                        record["fields"] = sorted(body.keys())
                    elif endpoint == "/stocks":
                        result = body.get("result", {})
                        rows = result.get("list", []) if isinstance(result, dict) else []
                        if not rows and isinstance(body.get("data"), list):
                            rows = body["data"]
                        record["count"] = result.get("count") if isinstance(result, dict) else None
                        record["row_count"] = len(rows)
                        record["matches"] = [identity(row) for row in rows if isinstance(row, dict) and row.get("symbol") in TARGETS]
                    elif endpoint == "/symbol_search":
                        rows = body.get("data", [])
                        record["matches"] = [identity(row) for row in rows if isinstance(row, dict)
                                             and (row.get("symbol") in TARGETS or row.get("exchange") == "NSE")][:20]
                    elif endpoint == "/time_series":
                        record["meta"] = identity(body.get("meta"))
                        values = body.get("values")
                        if isinstance(values, list):
                            record["row_count"] = len(values)
                            record["first_row"] = {k: values[0].get(k) for k in ("datetime", "close")}
                            record["last_row"] = {k: values[-1].get(k) for k in ("datetime", "close")}
                    else:
                        record["identity"] = identity(body)
                else:
                    record["body_type"] = type(body).__name__
                if response.status_code == 429 or (isinstance(body, dict) and body.get("code") == 429):
                    stop = True
                    record["stop_reason"] = "quota_or_rate_limit"
                left = record["credit_headers"].get("api-credits-left")
                if left is not None and left.isdigit() and int(left) < 2:
                    stop = True
                    record["stop_reason"] = "reported_credits_low"
            except httpx.HTTPError as exc:
                record["transport_error"] = type(exc).__name__
                stop = True
            records.append(record)
            return record

        probe("account_usage", "/api_usage")
        if "--usage-only" in sys.argv:
            previous = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"requests": []}
            records = previous["requests"] + records
        else:
            probe("nse_stock_catalog", "/stocks", exchange="NSE", show_plan="true")
            for symbol in ("ITC", "TATAMOTORS", "HDFCLIFE", "RELIANCE"):
                probe(f"search_{symbol}", "/symbol_search", symbol=symbol, show_plan="true")
            # These variants separate identity resolution from interval and endpoint access.
            for symbol in ("ITC", "TATAMOTORS", "HDFCLIFE", "RELIANCE"):
                probe(f"daily_series_{symbol}", "/time_series", symbol=f"{symbol}:NSE",
                      interval="1day", outputsize=1)
            for symbol in ("ITC", "TATAMOTORS", "HDFCLIFE", "RELIANCE"):
                probe(f"explicit_exchange_quote_{symbol}", "/quote", symbol=symbol,
                      exchange="NSE", interval="1day")
            probe("itc_explicit_mic_quote", "/quote", symbol="ITC", mic_code="XNSE", interval="1day")
            probe("infy_daily_quote_control", "/quote", symbol="INFY:NSE", interval="1day")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"retrieved_at": datetime.now(UTC).isoformat(),
                               "request_count": len(records), "request_limit": MAX_REQUESTS,
                               "stopped_early": stop, "requests": records}, indent=2), encoding="utf-8")
    print(f"Wrote sanitized diagnosis: {len(records)} requests, stopped_early={stop}")


if __name__ == "__main__":
    main()
