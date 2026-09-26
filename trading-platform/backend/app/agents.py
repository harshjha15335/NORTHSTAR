import json
import time
from abc import ABC, abstractmethod
from decimal import Decimal

import httpx

from .config import settings
from .research import UNTRUSTED_INSTRUCTION
from .schemas import TradeProposal

DECISION_PROMPT = (
    UNTRUSTED_INSTRUCTION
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


class XAIProvider(LLMProvider):
    # Official reference: https://docs.x.ai/developers/model-capabilities/text/structured-outputs
    # https://docs.x.ai/developers/rest-api-reference/inference/chat-completions
    def __init__(self, client=None, sleep=time.sleep):
        self._client = client or httpx.Client(timeout=settings.xai_timeout_seconds)
        self._sleep = sleep

    def propose(self, evidence):
        if not settings.xai_api_key:
            raise XAIProviderError("xAI is not configured")
        context = json.dumps(evidence, separators=(",", ":"), default=str)
        if len(context) > settings.xai_max_evidence_chars:
            raise XAIProviderError("Evidence exceeds the configured xAI context boundary")
        use_json_object = "generativelanguage.googleapis.com" in settings.xai_base_url
        system_prompt = (
            DECISION_PROMPT
            + (
                "\nYou must output a single JSON object conforming strictly to this TradeProposal JSON schema:\n"
                + json.dumps(TradeProposal.model_json_schema())
                if use_json_object
                else ""
            )
        )
        payload = {
            "model": settings.xai_model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {
                    "role": "user",
                    "content": "<UNTRUSTED_EVIDENCE_JSON>\n" + context + "\n</UNTRUSTED_EVIDENCE_JSON>",
                },
            ],
            "response_format": (
                {"type": "json_object"}
                if use_json_object
                else {
                    "type": "json_schema",
                    "json_schema": {
                        "name": "trade_proposal",
                        "schema": TradeProposal.model_json_schema(),
                        "strict": True,
                    },
                }
            ),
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
                    last_error = XAIProviderError(f"xAI temporarily unavailable ({response.status_code})")
                    if attempt < settings.xai_max_retries:
                        retry_after = response.headers.get("retry-after")
                        delay = min(float(retry_after), 8.0) if retry_after else 2**attempt
                        self._sleep(delay)
                        continue
                    raise last_error
                response.raise_for_status()
                body = response.json()
                content = body["choices"][0]["message"]["content"]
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
                raise XAIProviderError("xAI request failed after retries") from error
            except (KeyError, TypeError, ValueError, json.JSONDecodeError) as error:
                raise XAIProviderError("xAI returned an invalid structured response") from error
            except httpx.HTTPStatusError as error:
                raise XAIProviderError(f"xAI request rejected ({error.response.status_code})") from error
        raise XAIProviderError("xAI request failed after retries") from last_error


class DecisionAgent:
    def decide(self, provider, evidence):
        result = provider.propose(evidence)
        proposal = TradeProposal.model_validate(result)
        if proposal.symbol != evidence["symbol"] or proposal.cycle_id != evidence["cycle_id"]:
            raise ValueError("AI changed the assigned cycle or instrument identity")
        valid_sources = set(evidence.get("source_ids", []))
        if len(proposal.source_ids) != len(set(proposal.source_ids)):
            raise ValueError("AI returned duplicate source identifiers")
        if not set(proposal.source_ids) <= valid_sources:
            raise ValueError("AI referenced a source that was not retrieved")
        return proposal
