import math
from abc import ABC, abstractmethod
from datetime import UTC, datetime
from decimal import Decimal
from threading import RLock
from time import monotonic
from zoneinfo import ZoneInfo

import httpx

from .config import settings
from .schemas import Observation

COMPANIES = {
    "ITC": ("ITC Limited", "Consumer staples", "420"),
    "TATAMOTORS": ("Tata Motors", "Automotive", "450"),
    "HDFCLIFE": ("HDFC Life Insurance", "Insurance", "680"),
    "INFY": ("Infosys", "Technology", "1550"),
    "RELIANCE": ("Reliance Industries", "Diversified", "1400"),
}


class MarketDataProvider(ABC):
    @abstractmethod
    def quote(self, symbol: str) -> Observation: ...

    @abstractmethod
    def history(self, symbol: str, days: int = 260) -> list[float]: ...


class MockMarketDataProvider(MarketDataProvider):
    def quote(self, symbol):
        price = Decimal(COMPANIES[symbol][2])
        return Observation(symbol=symbol, price=price, close=price)

    def history(self, symbol, days=260):
        price = float(self.quote(symbol).price)
        return [
            round(price * (0.85 + 0.15 * i / (days - 1) + 0.018 * math.sin(i / 9)), 4)
            for i in range(days)
        ]


class ProviderError(RuntimeError):
    """A remote provider failed validation or could not supply required data."""


class ProviderAccessError(ProviderError):
    """The provider explicitly denied this instrument under the current plan."""


def check_provider_access(response):
    """Classify the documented denial without exposing an untrusted error body."""
    if response.status_code < 400:
        return
    try:
        payload = response.json()
    except ValueError:
        return
    message = payload.get("message", "") if isinstance(payload, dict) else ""
    if isinstance(message, str) and "available starting with the" in message.lower() and "plan" in message.lower():
        raise ProviderAccessError("Twelve Data subscription does not include this instrument")


def validate_identity(data, symbol, require=False):
    """Reject cross-listed instruments before labelling prices as NSE/INR."""
    if not isinstance(data, dict):
        raise ProviderError("Provider returned invalid instrument metadata")
    expected = {"symbol": symbol, "exchange": "NSE", "currency": "INR"}
    for field, value in expected.items():
        actual = data.get(field)
        if (require and actual is None) or (actual is not None and actual != value):
            raise ProviderError("Provider instrument identity does not match NSE/INR request")


def validate_ohlcv(prices, volume):
    if not all(math.isfinite(float(value)) and value > 0 for value in prices.values()):
        raise ValueError("invalid OHLC")
    if prices["high"] < max(prices.values()) or prices["low"] > min(prices.values()):
        raise ValueError("inconsistent OHLC")
    if volume is not None and (isinstance(volume, bool) or Decimal(str(volume)) < 0
                               or Decimal(str(volume)) != int(volume)):
        raise ValueError("invalid volume")


class TTLCache:
    def __init__(self):
        self._items = {}
        self._lock = RLock()

    def get_or_load(self, key, ttl, loader):
        with self._lock:
            item = self._items.get(key)
            if item and monotonic() - item[0] < ttl:
                return item[1]
        value = loader()
        with self._lock:
            self._items[key] = (monotonic(), value)
        return value


def _utc(value, assumed_timezone=UTC) -> datetime:
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, UTC)
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=assumed_timezone)
    return parsed.astimezone(UTC)


class RealMarketDataProvider(MarketDataProvider):
    """Twelve Data adapter for NSE cash equities. No broker capability is exposed."""

    provider = "Twelve Data"

    def __init__(self, api_key=None, client=None, cache=None):
        self.api_key = api_key if api_key is not None else settings.twelve_data_api_key
        self.client = client or httpx.Client(
            base_url=settings.twelve_data_base_url,
            timeout=settings.provider_timeout_seconds,
            headers={"User-Agent": "Northstar-Paper-Research/2"},
        )
        self.cache = cache or TTLCache()

    def _get(self, endpoint, **params):
        import time
        if not self.api_key:
            raise ProviderError("TWELVE_DATA_API_KEY is required when DATA_MODE=live")
        last_error = None
        for attempt in range(4):
            try:
                response = self.client.get(endpoint, params={**params, "apikey": self.api_key})
                if response.status_code == 429:
                    time.sleep(8)
                    continue
                check_provider_access(response)
                response.raise_for_status()
                payload = response.json()
                if not isinstance(payload, dict) or payload.get("status") == "error" or payload.get("code"):
                    # Provider bodies are untrusted and occasionally echo request
                    # details. Never propagate them into API responses or audit logs.
                    raise ProviderError("Twelve Data rejected request")
                return payload
            except (httpx.HTTPError, ValueError) as error:
                last_error = error
                if getattr(getattr(error, "response", None), "status_code", None) == 429 and attempt < 3:
                    time.sleep(8)
                    continue
                raise ProviderError(f"Twelve Data request failed: {type(error).__name__}") from error
        raise ProviderError("Twelve Data rate limit exceeded after retries") from last_error

    @staticmethod
    def _symbol(symbol):
        if symbol not in COMPANIES:
            raise ProviderError("Symbol is outside the configured NSE universe")
        return f"{symbol}:NSE"

    def quote(self, symbol, refresh=False):
        def load():
            data = self._get(
                "/quote", symbol=self._symbol(symbol), interval="1min", timezone="UTC"
            )
            retrieved = datetime.now(UTC)
            try:
                validate_identity(data, symbol, require=True)
                market_time = _utc(data.get("timestamp") or data.get("datetime"))
                close = Decimal(str(data.get("close")))
                if not close.is_finite() or close <= 0:
                    raise ValueError("invalid close")
                prices = {name: Decimal(str(data[name])) for name in ("open", "high", "low", "close")}
                validate_ohlcv(prices, data.get("volume"))
                if market_time > retrieved:
                    raise ValueError("future quote")
                if not isinstance(data.get("is_market_open", False), bool):
                    raise ValueError("invalid session status")
            except (KeyError, TypeError, ValueError, ArithmeticError, ProviderError) as error:
                raise ProviderError("Twelve Data returned an invalid quote") from error
            delay = max(0, int((retrieved - market_time).total_seconds()))
            return Observation(
                symbol=symbol,
                price=close,
                open=Decimal(str(data["open"])) if data.get("open") is not None else None,
                high=Decimal(str(data["high"])) if data.get("high") is not None else None,
                low=Decimal(str(data["low"])) if data.get("low") is not None else None,
                close=close,
                volume=int(data["volume"]) if data.get("volume") is not None else None,
                source="Twelve Data /quote (NSE)",
                provider=self.provider,
                market_timestamp=market_time,
                retrieved_at=retrieved,
                session_open=bool(data.get("is_market_open", False)),
                mock=False,
                delayed=delay > 60,
                delay_seconds=delay,
            )
        return self.cache.get_or_load(
            ("quote", symbol), 0 if refresh else settings.market_cache_ttl_seconds, load
        )

    def quote_for_execution(self, symbol):
        """Fetch a new provider observation before authorizing any paper fill."""
        return self.quote(symbol, refresh=True)

    def candles(self, symbol, days=260, interval="1day"):
        def load():
            data = self._get(
                "/time_series", symbol=self._symbol(symbol), interval=interval,
                outputsize=max(1, min(int(days), 5000)), order="asc", timezone="UTC",
            )
            values = data.get("values")
            if not isinstance(values, list) or not values:
                raise ProviderError("Twelve Data returned no historical candles")
            validate_identity(data.get("meta", {}), symbol, require=True)
            candles = []
            for row in values:
                try:
                    prices = {name: float(row[name]) for name in ("open", "high", "low", "close")}
                    validate_ohlcv(prices, row.get("volume"))
                    timestamp = _utc(row["datetime"], ZoneInfo("Asia/Kolkata") if interval in {"1day", "1week", "1month"} else UTC)
                    if timestamp > datetime.now(UTC):
                        raise ValueError("future candle")
                    if candles and timestamp.isoformat() <= candles[-1]["timestamp"]:
                        raise ValueError("duplicate or unordered candle")
                    candles.append({
                        # Twelve Data documents that daily intervals remain in the
                        # exchange timezone even when timezone=UTC is requested.
                        "timestamp": timestamp.isoformat(),
                        **prices,
                        "volume": int(row["volume"]) if row.get("volume") is not None else None,
                        "provider": self.provider, "source": "Twelve Data /time_series",
                        "retrieved_at": datetime.now(UTC).isoformat(), "delayed": True,
                    })
                except (KeyError, TypeError, ValueError, ArithmeticError) as error:
                    raise ProviderError("Twelve Data returned an invalid historical candle") from error
            return candles
        return self.cache.get_or_load(
            ("candles", symbol, days, interval), settings.history_cache_ttl_seconds, load
        )

    def history(self, symbol, days=260):
        return [row["close"] for row in self.candles(symbol, days)]

    def market_context(self):
        context = {}
        # NIFTYBEES is a documented NSE-listed Nifty 50 tracking ETF. It is
        # deliberately labelled as a proxy rather than misrepresented as the index.
        for name, symbol in {"nifty_50_proxy": "NIFTYBEES:NSE"}.items():
            try:
                data = self._get("/quote", symbol=symbol, interval="1min", timezone="UTC")
                context[name] = {
                    "value": float(data["close"]),
                    "market_timestamp": _utc(data.get("timestamp") or data["datetime"]).isoformat(),
                    "provider": self.provider,
                    "source": "Twelve Data /quote",
                    "instrument": "NSE ETF proxy",
                }
            except (ProviderError, KeyError, TypeError, ValueError):
                context[name] = None
        return context


def market_provider(data_mode=None):
    mode = (data_mode or settings.data_mode).lower()
    if mode == "mock":
        return MockMarketDataProvider()
    if mode == "live":
        return RealMarketDataProvider()
    raise ValueError("DATA_MODE must be 'mock' or 'live'")


class MarketScanner:
    def scan(self, universe, provider):
        queue = []
        for symbol in universe:
            try:
                history = provider.history(symbol)
                if len(history) < 21:
                    raise ProviderError("Insufficient history for scanner")
                change = history[-1] / history[-21] - 1
            except ProviderError as error:
                denied = isinstance(error, ProviderAccessError)
                queue.append({"symbol": symbol, "status": "UNAVAILABLE", "research_priority": 0,
                              "reason_code": "SUBSCRIPTION_REQUIRED" if denied else "PROVIDER_UNAVAILABLE",
                              "reason": "Twelve Data subscription does not include this instrument" if denied else "Market data unavailable"})
                continue
            queue.append(
                {
                    "symbol": symbol,
                    "status": "AVAILABLE",
                    "research_priority": round(abs(change), 4),
                    "reason": (
                        "20-session movement; research priority only, not trading permission"
                        if not isinstance(provider, MockMarketDataProvider)
                        else "Synthetic 20-session movement; research priority only, not trading permission"
                    ),
                }
            )
        return sorted(queue, key=lambda row: row["research_priority"], reverse=True)
