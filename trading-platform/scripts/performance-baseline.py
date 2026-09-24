"""Measure local test-backend latency without defining a production SLA."""

import json
import os
import statistics
import sys
import tempfile
from pathlib import Path
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(tempfile.mkdtemp()) / "performance.db")
os.environ["LLM_PROVIDER"] = "mock"
os.environ["ENABLE_LIVE_TRADING"] = "false"

from fastapi.testclient import TestClient  # noqa: E402
from app import database as db  # noqa: E402
from app import main  # noqa: E402


def sample(client, method, path, payload=None, count=25):
    durations = []
    for _ in range(count):
        started = perf_counter()
        response = client.request(method, path, json=payload)
        response.raise_for_status()
        durations.append((perf_counter() - started) * 1000)
    ordered = sorted(durations)
    return {
        "samples": count,
        "median_ms": round(statistics.median(ordered), 2),
        "p95_ms": round(ordered[max(0, int(count * 0.95) - 1)], 2),
        "max_ms": round(max(ordered), 2),
    }


db.initialize()
with TestClient(main.app) as client:
    results = {
        "environment": "local TestClient, SQLite test database, mock providers, PaperBroker",
        "note": "Observational development baseline; not a production SLA.",
        "dashboard": sample(client, "GET", "/api/dashboard"),
        "activity": sample(client, "GET", "/api/activity"),
        "portfolio_cycle": sample(client, "POST", "/api/cycles/run", count=5),
        "backtest": sample(
            client,
            "POST",
            "/api/backtests/run",
            {"symbol": "ITC", "strategy": "sma_20_50", "start_date": "2025-01-01", "end_date": "2026-01-01"},
            count=10,
        ),
    }

output = ROOT / "test-results" / "performance-baseline.json"
output.parent.mkdir(exist_ok=True)
output.write_text(json.dumps(results, indent=2), encoding="utf-8")
print(json.dumps(results, indent=2))
