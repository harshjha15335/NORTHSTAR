from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import select

from . import database as db
from .agents import DecisionAgent, MockAIProvider, RuleBasedProvider, XAIProvider
from .config import settings
from .costs import estimate
from .exits import exit_proposal, exit_trigger
from .market_data import MarketScanner, market_provider
from .quant import QuantEngine
from .research import (
    FundamentalAnalysisAgent,
    NewsAnalysisAgent,
    PortfolioRiskAgent,
    TechnicalAnalysisAgent,
    research_provider,
)
from .schemas import StrategyConfig, now
from .services import ExecutionService, audit, record


def round_trip_costs(price, config):
    """Estimated paper charges for buying then selling one share now, for the decision model."""
    buy = estimate("BUY", price, 1, config)
    sell = estimate("SELL", price, 1, config)
    total = -buy.cash_change("BUY") - sell.cash_change("SELL")
    return {
        "per_share_buy_price": str(buy.price), "per_share_sell_price": str(sell.price),
        "one_share_round_trip_cost": str(total),
        "one_share_round_trip_cost_percent": str((total / price * 100).quantize(Decimal("0.01"))),
        "note": "The sell depository charge is per order, so its share of cost falls as quantity rises. "
                "A trade must be expected to gain more than these costs.",
    }


class Runtime:
    def __init__(self):
        self.market = market_provider(settings.data_mode)
        self.research = research_provider(settings.data_mode)
        self.ai = None
        self.execution = ExecutionService(self.market)

    def analyze_symbol(self, symbol, cycle_id=None, manual=True):
        """Run and persist the complete research/decision path without broker execution."""
        cycle_id = cycle_id or str(uuid4())
        with db.Session() as session:
            strategy = session.get(db.StrategyConfig, 1)
            config = StrategyConfig.model_validate(strategy.config)
            if symbol not in config.universe:
                raise ValueError("Symbol is not in the configured NSE allowlist")
            portfolio, positions = self.execution.ledger.portfolio(session, self.market)
        with db.transaction() as session:
            audit(
                session,
                "MANUAL_ANALYSIS_STARTED" if manual else "RESEARCH_STARTED",
                f"Research pipeline started for {symbol}",
                cycle_id,
                symbol=symbol,
            )
        try:
            quote = self.market.quote(symbol)
            age_seconds = (now() - quote.market_timestamp).total_seconds()
            if not 0 <= age_seconds <= config.maximum_market_data_age:
                raise ValueError("Market observation is stale")
            fundamental = FundamentalAnalysisAgent().analyze(symbol, self.research)
            news = NewsAnalysisAgent().analyze(symbol, self.research)
            technical = TechnicalAnalysisAgent().analyze(symbol, self.market)
            quant = QuantEngine().backtest(
                self.market.history(symbol), data_mode="mock" if quote.mock else "live",
                source="MOCK synthetic daily closes" if quote.mock else f"{quote.provider} historical closes",
            )
            portfolio_risk = PortfolioRiskAgent().analyze(portfolio, positions)
            sources = list(fundamental["sources"])
            sources.append({
                "id": f"market-{symbol}", "source": quote.source, "provider": quote.provider,
                "retrieved_at": quote.retrieved_at.isoformat(),
                "market_timestamp": quote.market_timestamp.isoformat(),
            })
            if not quote.mock and hasattr(self.market, "candles"):
                candles = self.market.candles(symbol)
                if candles:
                    sources.append({
                        "id": f"history-{symbol}", "source": candles[-1]["source"],
                        "provider": candles[-1]["provider"], "retrieved_at": candles[-1]["retrieved_at"],
                        "first_candle": candles[0]["timestamp"], "last_candle": candles[-1]["timestamp"],
                        "candle_count": len(candles),
                    })
            sources.extend(
                {
                    "id": story.get("id") or f"news-{symbol}-{index}",
                    "source": story["source"],
                    "publisher": story.get("publisher"),
                    "provider": story.get("provider"),
                    "source_reference": story.get("source_reference"),
                    "published_at": story["published_at"],
                    "retrieved_at": story["retrieved_at"],
                }
                for index, story in enumerate(news["stories"])
            )
            source_ids = [source["id"] for source in sources]
            if len(source_ids) != len(set(source_ids)) or not all(source_ids):
                raise ValueError("Research contains missing or duplicate source identifiers")
            generated_at = now()
            for source in sources:
                retrieved = datetime.fromisoformat(str(source["retrieved_at"]).replace("Z", "+00:00"))
                if retrieved.tzinfo is None:
                    retrieved = retrieved.replace(tzinfo=UTC)
                if retrieved > generated_at:
                    raise ValueError("Research source has an invalid future retrieval timestamp")
                source["age_seconds"] = max(0, int((generated_at - retrieved).total_seconds()))
            evidence = {
                "cycle_id": cycle_id,
                "symbol": symbol,
                "quote": quote.model_dump(mode="json"),
                "data_freshness": {
                    "market_timestamp": quote.market_timestamp.isoformat(),
                    "market_age_seconds": age_seconds,
                    "analysis_generated_at": generated_at.isoformat(),
                },
                "source_ids": source_ids,
                "sources": sources,
                "trading_costs": round_trip_costs(quote.price, config),
                "held": any(p["symbol"] == symbol for p in positions),
                "positions": positions,
                "portfolio": portfolio,
                "fundamental": fundamental,
                "news": news,
                "technical": technical,
                "quant": quant,
                "portfolio_risk": portfolio_risk,
            }
            provider = self.ai or (
                XAIProvider() if config.llm_provider == "xai"
                else RuleBasedProvider(config) if config.llm_provider == "rules"
                else MockAIProvider()
            )
            ai_identity = getattr(provider, "identity", {"provider": "Mock AI", "model": "deterministic"})
            with db.transaction() as session:
                if config.llm_provider == "xai":
                    audit(session, "XAI_REQUEST_STARTED", f"Structured {ai_identity['provider']} decision requested", cycle_id, symbol=symbol, metadata=ai_identity)
            proposal = DecisionAgent().decide(provider, evidence)
            bundle = {
                "symbol": symbol,
                "timestamp": generated_at.isoformat(),
                "generated_at": generated_at.isoformat(),
                "mock": bool(quote.mock),
                "quote": quote.model_dump(mode="json"),
                "data_freshness": evidence["data_freshness"],
                "fundamental": fundamental,
                "technical": technical,
                "news": news,
                "quant": quant,
                "portfolio_risk": portfolio_risk,
                "decision": proposal.model_dump(mode="json"),
                "ai_provider": ai_identity,
                "sources": sources,
            }
            with db.transaction() as session:
                for model, result, event_name in [
                    (db.FundamentalAnalysis, fundamental, "FUNDAMENTAL_ANALYSIS_COMPLETED"),
                    (db.TechnicalAnalysis, technical, "TECHNICAL_ANALYSIS_COMPLETED"),
                    (db.NewsAnalysis, news, "NEWS_ANALYSIS_COMPLETED"),
                    (db.QuantAnalysis, quant, "QUANT_ANALYSIS_COMPLETED"),
                    (db.PortfolioRiskAnalysis, portfolio_risk, "PORTFOLIO_RISK_COMPLETED"),
                ]:
                    record(session, model, {"symbol": symbol, **result})
                    audit(session, event_name, f"{symbol} analysis completed", cycle_id, symbol=symbol)
                record(session, db.ResearchSnapshot, bundle)
                record(
                    session,
                    db.TradeProposal,
                    proposal.model_dump(mode="json"),
                    key=proposal.proposal_id,
                    status="ANALYSIS_ONLY" if manual else (
                        "PROPOSED" if proposal.action in ("BUY", "SELL") else proposal.action
                    ),
                )
                if config.llm_provider == "xai":
                    audit(session, "XAI_RESPONSE_RECEIVED", f"Validated structured {ai_identity['provider']} decision", cycle_id, proposal.proposal_id, symbol, metadata=ai_identity)
                audit(
                    session,
                    "MANUAL_ANALYSIS_COMPLETED" if manual else "AI_DECISION_RECEIVED",
                    f"{symbol}: {proposal.action}; no order executed" if manual else f"{symbol}: {proposal.action}",
                    cycle_id,
                    proposal.proposal_id,
                    symbol,
                )
            return bundle, proposal
        except Exception as error:
            with db.transaction() as session:
                event = "XAI_RESPONSE_INVALID" if config.llm_provider == "xai" else "AI_DECISION_INVALID"
                audit(session, event, f"Analysis failed closed ({type(error).__name__})", cycle_id, symbol=symbol)
            raise

    def benchmark_prices(self, universe):
        """Current price of each universe symbol, for the buy-and-hold benchmark; unavailable ones are omitted."""
        prices = {}
        for symbol in universe:
            try:
                prices[symbol] = str(self.market.quote(symbol).price)
            except Exception:
                continue
        return prices

    def review_positions(self, cycle_id):
        """Apply deterministic exit rules to every open position before new research."""
        outcomes = []
        with db.Session() as session:
            symbols = [p.symbol for p in session.scalars(select(db.Position)).all()]
        for symbol in symbols:
            try:
                quote = self.market.quote(symbol)
            except Exception as error:
                with db.transaction() as session:
                    audit(session, "EXIT_REVIEW_FAILED", f"No exit review: quote unavailable ({type(error).__name__})", cycle_id, symbol=symbol)
                outcomes.append({"symbol": symbol, "status": "EXIT_REVIEW_FAILED"})
                continue
            at = now()
            with db.transaction() as session:
                position = session.get(db.Position, symbol)
                if position is None or position.quantity <= 0:
                    continue
                config = StrategyConfig.model_validate(session.get(db.StrategyConfig, 1).config)
                if position.peak_price is None or quote.price > position.peak_price:
                    position.peak_price = quote.price
                trigger = exit_trigger(position, quote.price, config, at)
                if trigger is None:
                    continue
                rule, reason = trigger
                proposal = exit_proposal(position, quote, cycle_id, rule, reason, at)
                record(session, db.TradeProposal, {**proposal.model_dump(mode="json"), "exit_rule": rule},
                       key=proposal.proposal_id, status="PROPOSED")
                audit(session, "EXIT_TRIGGERED", f"{symbol}: {rule} - {reason}", cycle_id,
                      proposal.proposal_id, symbol, metadata={"rule": rule})
            outcome = self.execution.execute(proposal.proposal_id)
            outcomes.append({"symbol": symbol, "proposal_id": proposal.proposal_id,
                             "exit_rule": rule, **outcome})
        return outcomes

    def run_agent_cycle(self, cycle_id=None):
        cycle_id = cycle_id or str(uuid4())
        with db.transaction() as session:
            strategy = session.get(db.StrategyConfig, 1)
            if strategy.cycle_active:
                raise ValueError(
                    "Another cycle is already active; recovery is required after an unclean shutdown"
                )
            if session.get(db.AgentCycle, cycle_id):
                raise ValueError("Duplicate cycle identifier")
            if strategy.kill_switch:
                raise ValueError("Global kill switch is enabled")
            config = StrategyConfig.model_validate(strategy.config)
            if config.mode == "AUTONOMOUS":
                raise ValueError("Live autonomous mode unavailable in this paper release")
            strategy.cycle_active = 1
            record(session, db.AgentCycle, {"status": "RUNNING"}, key=cycle_id)
            audit(
                session,
                "AGENT_CYCLE_STARTED",
                "Research cycle acquired persistent execution lock",
                cycle_id,
            )
            portfolio, positions = self.execution.ledger.portfolio(session, self.market)
            record(session, db.PortfolioSnapshot, portfolio)
        outcomes = []
        failure = None
        try:
            exits = self.review_positions(cycle_id)
            outcomes.extend(exits)
            exited = {o["symbol"] for o in exits if o.get("status") == "FILLED"}
            with db.transaction() as session:
                audit(
                    session,
                    "MARKET_SCAN_STARTED",
                    f"Scanning {len(config.universe)} configured NSE equities",
                    cycle_id,
                )
            candidates = MarketScanner().scan(config.universe, self.market)
            with db.transaction() as session:
                audit(
                    session,
                    "MARKET_SCAN_COMPLETED",
                    f"{len(candidates)} research candidates ranked",
                    cycle_id,
                    metadata={"queue": candidates},
                )
            for candidate in candidates:
                symbol = candidate["symbol"]
                if symbol in exited:
                    continue  # Do not re-enter a position closed by an exit rule in the same cycle.
                if candidate.get("status") == "UNAVAILABLE":
                    with db.transaction() as session:
                        audit(session, "MARKET_DATA_UNAVAILABLE", candidate["reason"], cycle_id, symbol=symbol, metadata=candidate)
                    outcomes.append({"symbol": symbol, "status": "UNAVAILABLE", "reason": candidate["reason"], "reason_code": candidate.get("reason_code", "PROVIDER_UNAVAILABLE")})
                    continue
                with db.transaction() as session:
                    if session.get(db.StrategyConfig, 1).kill_switch:
                        outcomes.append({"symbol": symbol, "status": "STOPPED"})
                        break
                    audit(
                        session,
                        "RESEARCH_STARTED",
                        f"Researching {symbol} with labelled {settings.data_mode.upper()} data",
                        cycle_id,
                        symbol=symbol,
                    )
                try:
                    _, proposal = self.analyze_symbol(symbol, cycle_id=cycle_id, manual=False)
                    outcome = (
                        self.execution.execute(proposal.proposal_id)
                        if proposal.action in ("BUY", "SELL")
                        else {"status": proposal.action}
                    )
                    outcomes.append(
                        {
                            "symbol": symbol,
                            "proposal_id": proposal.proposal_id,
                            **outcome,
                        }
                    )
                except Exception as error:
                    with db.transaction() as session:
                        audit(
                            session,
                            "AI_DECISION_INVALID",
                            f"No trade: research/decision failed ({type(error).__name__})",
                            cycle_id,
                            symbol=symbol,
                        )
                    outcomes.append(
                        {
                            "symbol": symbol,
                            "status": "NO_ACTION",
                            "reason": "Incomplete or invalid evidence; no order sent",
                        }
                    )
        except Exception as error:
            failure = str(error) or type(error).__name__
        finally:
            prices = self.benchmark_prices(config.universe)
            with db.transaction() as session:
                strategy = session.get(db.StrategyConfig, 1)
                strategy.cycle_active = 0
                cycle = session.get(db.AgentCycle, cycle_id)
                cycle.data = {
                    "status": "FAILED" if failure else "COMPLETED",
                    "outcomes": outcomes,
                    "error": failure,
                }
                try:
                    portfolio, _ = self.execution.ledger.portfolio(session, self.market)
                    record(session, db.PortfolioSnapshot, {**portfolio, "benchmark_prices": prices})
                except Exception:
                    failure = failure or "MarketDataUnavailable"
                    cycle.data = {**cycle.data, "status": "FAILED", "error": failure}
                audit(
                    session,
                    "SYSTEM_ERROR" if failure else "AGENT_CYCLE_COMPLETED",
                    f"Cycle failed closed: {failure}"
                    if failure
                    else "Research cycle complete; positions reconciled",
                    cycle_id,
                )
        return {
            "cycle_id": cycle_id,
            "status": "FAILED" if failure else "COMPLETED",
            "outcomes": outcomes,
            "error": failure,
        }


runtime = Runtime()
