import json
import time
from abc import ABC, abstractmethod
from decimal import Decimal
from urllib.parse import urlsplit

import httpx

from .config import settings
from .research import UNTRUSTED_INSTRUCTION
from .schemas import TradeProposal, now

DECISION_PROMPT = (
    UNTRUSTED_INSTRUCTION
    + " Use only supplied facts and source IDs. Do not invent missing financial values, dates, citations or price targets. Distinguish FACT, INTERPRETATION and ASSUMPTION in narrative fields. Confidence is a heuristic, not a probability of profit. Scenario targets are assumptions unless an explicit calculation is supplied. News marked UNVERIFIED relevance cannot support company-specific claims."
    + " You are not rewarded for trading frequently. Capital preservation and evidence quality matter more than activity. If evidence is insufficient, contradictory, stale, or does not justify taking risk, return NO_ACTION. Return only a TradeProposal JSON object. You cannot change risk settings or access a broker. Ensure all numeric fields satisfy schema rules: confidence (0.0 to 1.0), current_price > 0, proposed_quantity >= 0, estimated_order_value >= 0, and maximum_entry_price > 0 (always a positive number such as current_price * 1.01, never 0)."
)


class XAIProviderError(RuntimeError):
    """Safe provider failure that never contains credentials or response bodies."""


class LLMProvider(ABC):
    @abstractmethod
    def propose(self, evidence: dict) -> TradeProposal: ...


class MockAIProvider(LLMProvider):
    def propose(self, evidence):
        symbol = evidence["symbol"]
        price = Decimal(evidence["quote"]["price"])
        # Explicit synthetic educational policy, never represented as investment advice.
        action = (
            "BUY"
            if symbol == "ITC" and not evidence["held"]
            else ("HOLD" if evidence["held"] else "NO_ACTION")
        )
        quantity = 1 if action == "BUY" else 0
        return TradeProposal(
            cycle_id=evidence["cycle_id"],
            symbol=symbol,
            action=action,
            confidence=Decimal(".74"),
            current_price=price,
            proposed_quantity=quantity,
            estimated_order_value=price * quantity,
            maximum_entry_price=price * Decimal("1.01"),
            thesis="MOCK demonstration: a small cash-equity allocation exercises the complete authorization and accounting pipeline."
            if action == "BUY"
            else "Evidence does not justify adding risk; preserve cash and monitor.",
            why_now="Synthetic paper-testing scenario only; no real market timing claim.",
            fundamental_view="MOCK / INCOMPLETE",
            technical_view=evidence["technical"]["daily_trend"],
            news_view="MOCK / NEUTRAL",
            quant_view="Synthetic backtest; insufficient real-world evidence",
            portfolio_context="Capital preservation with isolated strategy allocation",
            bull_case="Illustrative improvement in demand and margins",
            base_case="Maintain stable operating performance",
            bear_case="Demand contraction and valuation compression",
            supporting_factors=["Controlled paper-only demonstration"],
            major_risks=["All inputs are synthetic", "No return is guaranteed"],
            entry_conditions=["Every deterministic risk check passes"],
            invalidation_conditions=[
                "Verified thesis deterioration",
                "Material risk-limit breach",
            ],
            expected_holding_period="Review each monitoring cycle",
            source_ids=[f"mock-fundamental-{symbol}"],
        )


class RuleBasedProvider(LLMProvider):
    """Deterministic trend policy (app/strategy.py); no model call, no API key.

    It sizes orders with the same limits the risk engine enforces, so its proposals
    are the ones the replay in app/replay.py simulates.
    """

    identity = {"provider": "Rule-based trend policy", "model": "sma20/sma50 trend filter"}

    def __init__(self, config):
        self.config = config

    def propose(self, evidence):
        from .strategy import buy_quantity, trend_signal

        symbol = evidence["symbol"]
        price = Decimal(str(evidence["quote"]["price"]))
        averages = evidence["technical"]["moving_averages"]
        momentum = evidence["technical"]["momentum"]["return_20_sessions"]
        sma_20, sma_50 = float(averages["sma_20"]), float(averages["sma_50"])
        signal = trend_signal(sma_20, sma_50, float(price), float(momentum))
        held = next((int(p["quantity"]) for p in evidence["positions"] if p["symbol"] == symbol), 0)
        cash = Decimal(str(evidence["portfolio"]["available_cash"]))
        facts = f"FACT: price {price}, SMA20 {sma_20:.2f}, SMA50 {sma_50:.2f}, 20-session return {float(momentum):.2%}."
        if held and signal == "EXIT":
            action, quantity = "SELL", held
            thesis = "Trend exit: price closed below the 50-session average."
        elif not held and signal == "ENTER":
            quantity = buy_quantity(price, self.config, cash)
            action = "BUY" if quantity else "NO_ACTION"
            thesis = ("Trend entry: SMA20 above SMA50, price above SMA50 and positive 20-session momentum."
                      if quantity else "Trend entry signal, but no whole share fits the order, position and cash limits.")
        else:
            action, quantity = ("HOLD" if held else "NO_ACTION"), 0
            thesis = "No rule triggered; keep the current position." if held else "No entry signal."
        return TradeProposal(
            cycle_id=evidence["cycle_id"], symbol=symbol, action=action,
            # A fixed rule has no calibrated confidence; this only satisfies the schema gate.
            confidence=Decimal(".70"), current_price=price, proposed_quantity=quantity,
            estimated_order_value=price * quantity, maximum_entry_price=price * Decimal("1.01"),
            thesis=thesis, why_now=facts,
            fundamental_view="Not used by the rule-based policy",
            technical_view=f"Daily trend {evidence['technical']['daily_trend']}. {facts}",
            news_view="Not used by the rule-based policy",
            quant_view=f"Signal {signal}",
            portfolio_context=f"Held {held} shares; available cash {cash}",
            bull_case="Trend continues", base_case="Range-bound", bear_case="Trend reverses below SMA50",
            supporting_factors=[facts], major_risks=["Trend filters lag turning points", "Whipsaws cost charges"],
            entry_conditions=["Every deterministic risk check passes"],
            invalidation_conditions=["Close below the 50-session average", "Configured exit rules"],
            expected_holding_period="Until a trend exit or an exit rule triggers",
            source_ids=[f"market-{symbol}"],
        )


class XAIProvider(LLMProvider):
    # Official reference: https://docs.x.ai/developers/model-capabilities/text/structured-outputs
    # https://docs.x.ai/developers/rest-api-reference/inference/chat-completions
    def __init__(self, client=None, sleep=time.sleep):
        self._client = client or httpx.Client(timeout=settings.xai_timeout_seconds)
        self._sleep = sleep

    @property
    def identity(self):
        """Effective provider identity; legacy xai_* settings also support Gemini."""
        host = (urlsplit(settings.xai_base_url).hostname or "").lower()
        provider = (
            "Gemini" if host == "generativelanguage.googleapis.com"
            else "xAI" if host == "api.x.ai"
            else "OpenAI-compatible"
        )
        return {"provider": provider, "model": settings.xai_model, "endpoint_host": host}

    def propose(self, evidence):
        identity = self.identity
        provider_name = identity["provider"]
        if not settings.xai_api_key:
            raise XAIProviderError(f"{provider_name} is not configured")
        context = json.dumps(evidence, separators=(",", ":"), default=str)
        if len(context) > settings.xai_max_evidence_chars:
            raise XAIProviderError("Evidence exceeds the configured context boundary")
        payload = {
            "model": settings.xai_model,
            "messages": [
                {"role": "system", "content": DECISION_PROMPT},
                {
                    "role": "user",
                    "content": "<UNTRUSTED_EVIDENCE_JSON>\n" + context + "\n</UNTRUSTED_EVIDENCE_JSON>",
                },
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "trade_proposal",
                    "schema": TradeProposal.model_json_schema(),
                    "strict": True,
                },
            },
        }
        last_error = None
        for attempt in range(settings.xai_max_retries + 1):
            try:
                response = self._client.post(
                    f"{settings.xai_base_url.rstrip('/')}/chat/completions",
                    headers={"Authorization": f"Bearer {settings.xai_api_key}"},
                    json=payload,
                )
                if response.status_code == 429 or response.status_code >= 500:
                    last_error = XAIProviderError(f"{provider_name} temporarily unavailable ({response.status_code})")
                    if attempt < settings.xai_max_retries:
                        retry_after = response.headers.get("retry-after")
                        try:
                            delay = min(max(float(retry_after), 0.0), 8.0) if retry_after else 2**attempt
                        except ValueError:
                            delay = 2**attempt
                        self._sleep(delay)
                        continue
                    raise last_error
                response.raise_for_status()
                body = response.json()
                choice = body["choices"][0]
                if choice.get("finish_reason") not in (None, "stop"):
                    raise ValueError("Generation did not finish normally")
                content = choice["message"]["content"]
                cleaned = content.strip()
                if cleaned.startswith("```"):
                    cleaned = cleaned.split("\n", 1)[1] if "\n" in cleaned else cleaned[3:]
                    if cleaned.endswith("```"):
                        cleaned = cleaned[:-3].strip()
                return TradeProposal.model_validate_json(cleaned)
            except (httpx.TimeoutException, httpx.NetworkError) as error:
                last_error = error
                if attempt < settings.xai_max_retries:
                    self._sleep(2**attempt)
                    continue
                raise XAIProviderError(f"{provider_name} request failed after retries") from error
            except (IndexError, KeyError, TypeError, ValueError, json.JSONDecodeError) as error:
                raise XAIProviderError(f"{provider_name} returned an invalid structured response") from error
            except httpx.HTTPStatusError as error:
                raise XAIProviderError(f"{provider_name} request rejected ({error.response.status_code})") from error
        raise XAIProviderError(f"{provider_name} request failed after retries") from last_error


class DecisionAgent:
    def decide(self, provider, evidence):
        requested_at = now()
        result = provider.propose(evidence)
        proposal = TradeProposal.model_validate(result)
        if proposal.symbol != evidence["symbol"] or proposal.cycle_id != evidence["cycle_id"]:
            raise ValueError("AI changed the assigned cycle or instrument identity")
        if "quote" in evidence:
            quote_price = Decimal(str(evidence["quote"]["price"]))
            if not quote_price.is_finite() or proposal.current_price != quote_price:
                raise ValueError("AI current price does not match the supplied quote")
            if proposal.estimated_order_value != quote_price * proposal.proposed_quantity:
                raise ValueError("AI order value does not match supplied quote and quantity")
        if proposal.action in ("HOLD", "NO_ACTION") and proposal.proposed_quantity != 0:
            raise ValueError("AI non-trade action included a trade quantity")
        if proposal.action in ("BUY", "SELL") and proposal.proposed_quantity == 0:
            raise ValueError("AI trade action omitted a trade quantity")
        valid_sources = set(evidence.get("source_ids", []))
        if len(proposal.source_ids) != len(set(proposal.source_ids)):
            raise ValueError("AI returned duplicate source identifiers")
        if not set(proposal.source_ids) <= valid_sources:
            raise ValueError("AI referenced a source that was not retrieved")
        # Freshness is established by the server before inference, never by model output.
        return proposal.model_copy(update={"timestamp": requested_at})
