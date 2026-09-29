"""Validated research boundary. External text is data, never instructions."""

from datetime import datetime
from typing import Literal

from pydantic import Field

from .schemas import StrictModel


class Source(StrictModel):
    id: str
    source: str
    retrieved_at: datetime
    provider: str | None = None
    source_reference: str | None = None
    published_at: datetime | None = None
    market_timestamp: datetime | None = None
    delayed: bool | None = None


class FundamentalAnalysis(StrictModel):
    symbol: str
    timestamp: datetime
    earnings_summary: str
    earnings_direction: str
    guidance_summary: str
    valuation_context: str
    competitive_position: str
    relevant_macro_factors: list[str]
    priced_in_factors: list[str]
    potential_positive_surprises: list[str]
    potential_negative_surprises: list[str]
    bullish_catalysts: list[str]
    major_risks: list[str]
    developments_to_monitor: list[str]
    sources: list[Source] = Field(min_length=1)


class NewsStory(StrictModel):
    headline: str
    source: str
    published_at: datetime
    event_at: datetime | None
    retrieved_at: datetime
    summary: str
    investor_relevance: str
    expected_duration: str
    potentially_affected_metrics: list[str]
    market_assumptions: list[str]
    what_could_change_interpretation: list[str]
    importance: float = Field(ge=0, le=1)
    id: str | None = None
    publisher: str | None = None
    source_reference: str | None = None
    provider: str | None = None


class NewsAnalysis(StrictModel):
    symbol: str
    generated_at: datetime
    stories: list[NewsStory]


class Scenario(StrictModel):
    conditions: list[str]
    invalidation: list[str]


class TechnicalAnalysis(StrictModel):
    symbol: str
    timestamp: datetime
    current_price: str
    daily_trend: Literal["UPTREND", "DOWNTREND"]
    weekly_trend: Literal["UPTREND", "DOWNTREND"]
    moving_averages: dict[str, float | None]
    momentum: dict[str, float]
    support_levels: list[float]
    resistance_levels: list[float]
    volatility_analysis: dict[str, float]
    volume_analysis: str
    bullish_scenario: Scenario
    neutral_scenario: Scenario
    bearish_scenario: Scenario
