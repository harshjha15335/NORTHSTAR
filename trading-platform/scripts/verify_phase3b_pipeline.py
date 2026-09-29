"""Opt-in real-provider to paper-broker audit on an isolated SQLite database.

Run with RUN_PHASE3B_PIPELINE=1 and --symbols INFY during an NSE session.
No quote timestamp, model decision, risk limit, or broker response is simulated.
"""

import argparse
import json
import os
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

import httpx


ROOT = Path(__file__).resolve().parents[2]
BACKEND = Path(__file__).resolve().parents[1] / "backend"
DEFAULT_REPORT = ROOT / "audit" / "phase3b-pipeline-results.json"
ALLOWED_SYMBOLS = ("ITC", "TATAMOTORS", "HDFCLIFE", "INFY", "RELIANCE")


def safe_error(error):
    """Provider exceptions can contain response URLs and credentials."""
    return {"type": type(error).__name__, "detail": "Details omitted from public audit"}


def public_quote(quote):
    return {key: quote.get(key) for key in (
        "symbol", "price", "market_timestamp", "retrieved_at", "session_open",
        "delayed", "delay_seconds", "provider", "mock",
    )}


def public_risk(evaluation):
    if not evaluation:
        return None
    return {
        "passed": evaluation.get("passed"),
        "checks": [{"name": row["name"], "status": row["status"]}
                   for row in evaluation.get("checks", [])],
    }


def public_result(result):
    if not result:
        return None
    return {"status": result.get("status"), "risk": public_risk(result.get("risk")),
            "order_created": bool(result.get("order_id"))}


def public_report(report):
    """Allowlist audit fields; never serialize provider, news, or model bodies."""
    output = {key: report[key] for key in (
        "kind", "started_at", "finished_at", "status", "reason", "paper_only",
        "isolation", "provider", "symbols", "effective_config", "quota_preflight",
        "http_requests", "request_limit",
    ) if key in report}
    output["results"] = []
    for row in report.get("results", []):
        production = row.get("production") or {}
        proposal = production.get("proposal") or {}
        bundle = production.get("bundle") or {}
        item = {
            "symbol": row["symbol"],
            "initial_quote": public_quote(row["initial_quote"]) if row.get("initial_quote") else None,
            "initial_market_age_seconds": row.get("initial_market_age_seconds"),
            "production": {
                "status": production.get("status"),
                "error": production.get("error"),
                "freshness_gate_failed": production.get("freshness_gate_failed"),
                "proposal": {key: proposal.get(key) for key in (
                    "proposal_id", "cycle_id", "action", "confidence", "proposed_quantity",
                    "estimated_order_value", "source_ids",
                )} if proposal else None,
                "source_count": len(bundle.get("sources", [])),
                "initial_risk_result": public_result(production.get("initial_risk_result")),
                "approval_result": public_result(production.get("approval_result")),
            },
        }
        diagnostic = row.get("diagnostic")
        if diagnostic:
            evidence = diagnostic.get("evidence") or {}
            model = diagnostic.get("model") or {}
            guard = diagnostic.get("guard") or {}
            model_proposal = model.get("proposal") or {}
            item["diagnostic"] = {
                "label": diagnostic.get("label"),
                "stages": diagnostic.get("stages", {}),
                "source_ids": evidence.get("source_ids", []),
                "source_count": len(diagnostic.get("sources", [])),
                "historical_candle_count": next((
                    source.get("candle_count") for source in diagnostic.get("sources", [])
                    if source.get("id") == f"history-{row['symbol']}"
                ), None),
                "news_story_count": len((evidence.get("news") or {}).get("stories", [])),
                "model": {
                    "status": model.get("status"), "reason": model.get("reason"),
                    "error": model.get("error"),
                    "action": model_proposal.get("action"),
                    "confidence": model_proposal.get("confidence"),
                    "proposed_quantity": model_proposal.get("proposed_quantity"),
                },
                "guard": {
                    "status": guard.get("status"), "error": guard.get("error"),
                    "latest_quote": public_quote(guard["latest_quote"]) if guard.get("latest_quote") else None,
                    "evaluation": public_risk(guard.get("evaluation")),
                } if guard else None,
            }
        output["results"].append(item)
    snapshot = report.get("database_snapshot")
    if snapshot:
        output["database_snapshot"] = {
            "record_counts": {name: len(snapshot[name]) for name in (
                "ResearchSnapshot", "TradeProposal", "RiskEvaluation", "RiskCheck",
                "Order", "Fill", "AuditEvent",
            )},
            "proposal_statuses": [row["status"] for row in snapshot["TradeProposal"]],
            "order_statuses": [row["status"] for row in snapshot["Order"]],
            "fill_count": len(snapshot["Fill"]),
            "audit_event_types": [row["event_type"] for row in snapshot["AuditEvent"]],
            "cash": snapshot["strategy"]["cash"],
            "positions": [{"symbol": p["symbol"], "quantity": p["quantity"]}
                          for p in snapshot["positions"]],
        }
    return output


def quota_preflight(settings):
    """One bounded usage request before consuming metered Twelve Data endpoints."""
    try:
        with httpx.Client(base_url=settings.twelve_data_base_url, timeout=10,
                          follow_redirects=False) as client:
            response = client.get("/api_usage", params={"apikey": settings.twelve_data_api_key})
        left = response.headers.get("api-credits-left")
        if response.status_code != 200:
            return {"status": "blocked", "http_status": response.status_code}
        payload = response.json()
        daily_limit = payload.get("plan_daily_limit")
        daily_used = payload.get("daily_usage")
        daily_left = (
            int(daily_limit) - int(daily_used)
            if str(daily_limit).isdigit() and str(daily_used).isdigit() else None
        )
        # Quote + profile + statistics + income + history + guard quote.
        # /api_usage itself has already consumed a credit.
        if left is None or not left.isdigit() or int(left) < 6 or (
            daily_left is not None and daily_left < 6
        ):
            return {"status": "blocked", "credits_left": left,
                    "daily_credits_left": daily_left}
        return {"status": "sufficient", "credits_left": left,
                "daily_credits_left": daily_left}
    except (httpx.HTTPError, ValueError, TypeError, AttributeError) as error:
        return {"status": "blocked", "error": safe_error(error)}


def record_stage(stages, name, callback):
    try:
        result = callback()
        stages[name] = {"status": "completed"}
        return result
    except Exception as error:
        stages[name] = {"status": "failed", "error": safe_error(error)}
        return None


def read_only_diagnostic(runtime, symbol, quote, config, db, modules):
    """Gather real evidence after a production block; never persist or execute."""
    stages = {}
    with db.Session() as session:
        portfolio, positions = runtime.execution.ledger.portfolio(session, runtime.market)
    market = runtime.market
    research = runtime.research
    fundamental = record_stage(
        stages, "fundamentals",
        lambda: modules["FundamentalAnalysisAgent"]().analyze(symbol, research),
    )
    news = record_stage(
        stages, "news", lambda: modules["NewsAnalysisAgent"]().analyze(symbol, research)
    )
    candles = record_stage(stages, "history", lambda: market.candles(symbol))
    technical = record_stage(
        stages, "technical",
        lambda: modules["TechnicalAnalysisAgent"]().analyze(symbol, market),
    ) if candles else None
    quant = record_stage(
        stages, "signal_quant",
        lambda: modules["QuantEngine"]().backtest(
            [row["close"] for row in candles],
            data_mode="live", source=f"{quote.provider} historical closes",
        ),
    ) if candles else None
    portfolio_risk = modules["PortfolioRiskAgent"]().analyze(portfolio, positions)
    stages["portfolio_risk"] = {"status": "completed"}
    sources = list(fundamental["sources"]) if fundamental else []
    sources.append({
        "id": f"market-{symbol}", "source": quote.source, "provider": quote.provider,
        "retrieved_at": quote.retrieved_at.isoformat(),
        "market_timestamp": quote.market_timestamp.isoformat(),
    })
    if candles:
        sources.append({
            "id": f"history-{symbol}", "source": candles[-1]["source"],
            "provider": candles[-1]["provider"],
            "retrieved_at": candles[-1]["retrieved_at"],
            "first_candle": candles[0]["timestamp"],
            "last_candle": candles[-1]["timestamp"],
            "candle_count": len(candles),
        })
    if news:
        sources.extend({
            "id": story.get("id") or f"news-{symbol}-{index}",
            "source": story["source"], "publisher": story.get("publisher"),
            "provider": story.get("provider"),
            "source_reference": story.get("source_reference"),
            "published_at": story["published_at"],
            "retrieved_at": story["retrieved_at"],
        } for index, story in enumerate(news["stories"]))
    generated_at = modules["now"]()
    for source in sources:
        retrieved = datetime.fromisoformat(str(source["retrieved_at"]).replace("Z", "+00:00"))
        if retrieved.tzinfo is None:
            retrieved = retrieved.replace(tzinfo=UTC)
        source["age_seconds"] = max(0, int((generated_at - retrieved).total_seconds()))
    source_ids = [source["id"] for source in sources]
    evidence = {
        "cycle_id": str(uuid4()), "symbol": symbol,
        "quote": quote.model_dump(mode="json"),
        "data_freshness": {
            "market_timestamp": quote.market_timestamp.isoformat(),
            "market_age_seconds": (generated_at - quote.market_timestamp).total_seconds(),
            "analysis_generated_at": generated_at.isoformat(),
        },
        "source_ids": source_ids,
        "held": any(position["symbol"] == symbol for position in positions),
        "positions": positions, "portfolio": portfolio,
        "fundamental": fundamental, "news": news, "technical": technical,
        "quant": quant, "portfolio_risk": portfolio_risk,
    }
    result = {
        "label": "read_only_diagnostic_after_production_block",
        "scope": "Direct real adapters and model only; no saved proposal or order",
        "stages": stages,
        "evidence": evidence,
        "sources": sources,
    }
    complete = all((fundamental, news, technical, quant))
    unique_ids = len(source_ids) == len(set(source_ids)) and all(source_ids)
    future_source = any(
        datetime.fromisoformat(str(source["retrieved_at"]).replace("Z", "+00:00")).replace(
            tzinfo=UTC if datetime.fromisoformat(str(source["retrieved_at"]).replace("Z", "+00:00")).tzinfo is None else datetime.fromisoformat(str(source["retrieved_at"]).replace("Z", "+00:00")).tzinfo
        ) > generated_at for source in sources
    )
    if not complete or not unique_ids or future_source:
        result["model"] = {"status": "blocked", "reason": "Incomplete or invalid source evidence"}
        return result
    proposal = record_stage(
        stages, "gemini_decision",
        lambda: modules["DecisionAgent"]().decide(modules["XAIProvider"](), evidence),
    )
    if proposal is None:
        result["model"] = {"status": "failed", "error": stages["gemini_decision"]["error"]}
        return result
    result["model"] = {"status": "completed", "proposal": proposal.model_dump(mode="json")}
    try:
        latest = market.quote_for_execution(symbol)
        with db.Session() as session:
            context = runtime.execution.context(session, executing=False)
        context["already_ordered"] = False
        context["duplicate"] = False
        guard = modules["RiskEngine"]().evaluate(proposal, latest, context)
        result["guard"] = {
            "status": "evaluated_read_only", "latest_quote": latest.model_dump(mode="json"),
            "evaluation": guard.model_dump(mode="json"),
        }
    except Exception as error:
        result["guard"] = {"status": "failed", "error": safe_error(error)}
    return result


def snapshot_database(db):
    from app.services import rows

    names = (
        "ResearchSnapshot", "TradeProposal", "RiskEvaluation", "RiskCheck",
        "Order", "Fill", "AuditEvent",
    )
    with db.Session() as session:
        snapshot = {name: rows(session, getattr(db, name), None) for name in names}
        strategy = session.get(db.StrategyConfig, 1)
        snapshot["strategy"] = {
            "config": strategy.config, "cash": str(strategy.cash),
            "realized_pnl": str(strategy.realized_pnl),
        }
        snapshot["positions"] = [
            {"symbol": item.symbol, "quantity": item.quantity,
             "average_cost": str(item.average_cost)}
            for item in session.query(db.Position).all()
        ]
    return snapshot


def run(symbols):
    # Environment must be set before importing app.config or app.database.
    with tempfile.TemporaryDirectory(prefix="phase3b-paper-") as directory:
        database_path = Path(directory) / "isolated.sqlite"
        os.environ["DATABASE_URL"] = f"sqlite:///{database_path.as_posix()}"
        os.environ["DATA_MODE"] = "live"
        os.environ["LLM_PROVIDER"] = "xai"  # Generic OpenAI-compatible adapter used for Gemini.
        os.environ["XAI_MAX_RETRIES"] = "0"  # One bounded model request for this audit.
        sys.path.insert(0, str(BACKEND))

        from app import database as db
        from app.agents import DecisionAgent, XAIProvider
        from app.config import settings
        from app.orchestrator import Runtime
        from app.quant import QuantEngine
        from app.research import (
            FundamentalAnalysisAgent, NewsAnalysisAgent, PortfolioRiskAgent,
            TechnicalAnalysisAgent,
        )
        from app.risk import RiskEngine
        from app.schemas import StrategyConfig, now

        endpoint = urlsplit(settings.xai_base_url)
        report = {
            "kind": "phase3b_real_provider_to_paper_pipeline",
            "started_at": now().isoformat(),
            "status": "blocked", "paper_only": not settings.enable_live_trading,
            "isolation": "temporary SQLite; removed after report capture",
            "provider": {
                "market": "Twelve Data", "research": "Twelve Data and NewsAPI",
                "decision": "Gemini through OpenAI-compatible adapter",
                "decision_host": endpoint.hostname, "decision_model": settings.xai_model,
            },
            "symbols": symbols, "results": [],
        }
        if (settings.enable_live_trading or settings.data_mode != "live"
                or endpoint.scheme != "https"
                or endpoint.hostname != "generativelanguage.googleapis.com"
                or not settings.xai_model.lower().startswith("gemini-")
                or settings.twelve_data_base_url != "https://api.twelvedata.com"
                or settings.news_api_base_url != "https://newsapi.org/v2"
                or not all((settings.twelve_data_api_key, settings.news_api_key, settings.xai_api_key))):
            report["reason"] = "Real paper-only provider configuration is incomplete or invalid"
            return report, (settings.twelve_data_api_key, settings.news_api_key, settings.xai_api_key)

        report["quota_preflight"] = quota_preflight(settings)
        if report["quota_preflight"]["status"] != "sufficient":
            report["reason"] = "Twelve Data quota preflight did not permit the bounded pipeline"
            return report, (settings.twelve_data_api_key, settings.news_api_key, settings.xai_api_key)

        db.initialize()
        with db.transaction() as session:
            strategy = session.get(db.StrategyConfig, 1)
            config = StrategyConfig.model_validate(strategy.config)
            # Approval mode is stricter than the default PAPER mode. No financial,
            # freshness, session, confidence, or risk limits are modified.
            strategy.config = config.model_copy(update={
                "mode": "APPROVAL", "market_data_provider": "live", "llm_provider": "xai",
            }).model_dump(mode="json")
        runtime = Runtime()
        requests = []

        def on_request(request):
            if len(requests) >= 8:
                raise RuntimeError("Phase 3B external request limit reached")
            requests.append({"host": request.url.host, "endpoint": request.url.path,
                             "http_status": None})

        def on_response(response):
            requests[-1]["http_status"] = response.status_code

        for client in (runtime.market.client, runtime.research.market_client,
                       runtime.research.news_client):
            client.event_hooks["request"].append(on_request)
            client.event_hooks["response"].append(on_response)
        ai_provider = XAIProvider()
        ai_provider._client.event_hooks["request"].append(on_request)
        ai_provider._client.event_hooks["response"].append(on_response)
        runtime.ai = ai_provider
        report["http_requests"] = requests
        report["request_limit"] = "1 usage preflight + 8 pipeline requests"
        modules = {
            "DecisionAgent": DecisionAgent, "XAIProvider": lambda: ai_provider,
            "FundamentalAnalysisAgent": FundamentalAnalysisAgent,
            "NewsAnalysisAgent": NewsAnalysisAgent,
            "TechnicalAnalysisAgent": TechnicalAnalysisAgent,
            "PortfolioRiskAgent": PortfolioRiskAgent,
            "QuantEngine": QuantEngine, "RiskEngine": RiskEngine, "now": now,
        }
        report["effective_config"] = {
            "mode": "APPROVAL", "strategy_capital": str(config.strategy_capital),
            "max_single_order_percentage": str(config.max_single_order_percentage),
            "maximum_market_data_age_seconds": config.maximum_market_data_age,
            "minimum_confidence_threshold": str(config.minimum_confidence_threshold),
            "broker_provider": config.broker_provider,
        }
        for symbol in symbols:
            entry = {"symbol": symbol, "production": {}, "diagnostic": None}
            report["results"].append(entry)
            try:
                quote = runtime.market.quote(symbol)
                age = (now() - quote.market_timestamp).total_seconds()
                entry["initial_quote"] = quote.model_dump(mode="json")
                entry["initial_market_age_seconds"] = age
            except Exception as error:
                entry["production"] = {"status": "blocked_at_quote", "error": safe_error(error)}
                continue
            try:
                bundle, proposal = runtime.analyze_symbol(symbol, manual=False)
                entry["production"] = {
                    "status": "analysis_completed", "bundle": bundle,
                    "proposal": proposal.model_dump(mode="json"),
                }
            except Exception as error:
                entry["production"] = {
                    "status": "blocked_in_runtime_analysis", "error": safe_error(error),
                    "freshness_gate_failed": not 0 <= age <= config.maximum_market_data_age,
                }
                try:
                    entry["diagnostic"] = read_only_diagnostic(
                        runtime, symbol, quote, config, db, modules
                    )
                except Exception as diagnostic_error:
                    entry["diagnostic"] = {
                        "label": "read_only_diagnostic_after_production_block",
                        "stages": {"diagnostic": {"status": "failed",
                                                  "error": safe_error(diagnostic_error)}},
                    }
                continue
            if proposal.action not in ("BUY", "SELL"):
                entry["production"]["status"] = "model_no_trade"
                continue
            try:
                pending = runtime.execution.execute(proposal.proposal_id)
                entry["production"]["initial_risk_result"] = pending
                if pending["status"] == "PENDING_APPROVAL":
                    # ExecutionService.evaluate refreshes quote_for_execution on
                    # this approved call; only its own risk engine may authorize.
                    final = runtime.execution.execute(proposal.proposal_id, approved=True)
                    entry["production"]["approval_result"] = final
                    entry["production"]["status"] = final["status"]
                else:
                    entry["production"]["status"] = pending["status"]
            except Exception as error:
                entry["production"]["status"] = "blocked_at_execution"
                entry["production"]["error"] = safe_error(error)
        report["database_snapshot"] = snapshot_database(db)
        report["finished_at"] = now().isoformat()
        report["status"] = (
            "paper_fill_verified" if any(
                row["production"].get("status") == "FILLED" for row in report["results"]
            ) else "blocked_or_no_trade"
        )
        for client in (runtime.market.client, runtime.research.market_client,
                       runtime.research.news_client, ai_provider._client):
            client.close()
        db.engine.dispose()
        return report, (settings.twelve_data_api_key, settings.news_api_key, settings.xai_api_key)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--symbols", nargs="+", choices=ALLOWED_SYMBOLS, required=True)
    parser.add_argument("--output", type=Path, default=DEFAULT_REPORT)
    args = parser.parse_args()
    if len(set(args.symbols)) != len(args.symbols):
        parser.error("Symbols must be unique")
    if os.environ.get("RUN_PHASE3B_PIPELINE") != "1":
        report, secrets = {
            "kind": "phase3b_real_provider_to_paper_pipeline", "status": "blocked",
            "reason": "Set RUN_PHASE3B_PIPELINE=1 to allow real provider requests",
            "symbols": args.symbols, "network_requests": 0,
        }, ()
    else:
        report, secrets = run(args.symbols)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(public_report(report), indent=2, default=str) + "\n", encoding="utf-8")
    print(json.dumps({"status": report["status"], "output": str(args.output),
                      "symbols": args.symbols}))
    return 0 if report["status"] == "paper_fill_verified" else 2


if __name__ == "__main__":
    raise SystemExit(main())
