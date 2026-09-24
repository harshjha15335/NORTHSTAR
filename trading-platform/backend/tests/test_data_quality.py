import math

import pytest

from app.quant import QuantEngine, technical


@pytest.mark.parametrize(
    "prices",
    [
        [],
        [100.0] * 59,
        [100.0] * 59 + [0.0],
        [100.0] * 59 + [-1.0],
        [100.0] * 59 + [math.nan],
        [100.0] * 59 + [math.inf],
    ],
)
def test_backtest_rejects_missing_short_or_invalid_close_series(prices):
    with pytest.raises(ValueError, match="valid positive"):
        QuantEngine().backtest(prices)


def test_backtest_is_deterministic_for_gapped_but_valid_sessions():
    prices = [100 + ((index * 7) % 31) for index in range(180)]
    assert QuantEngine().backtest(prices) == QuantEngine().backtest(list(prices))


def test_technical_output_is_finite_for_large_but_valid_moves():
    prices = [100.0] * 200 + [10000.0]
    result = technical(prices)
    assert all(
        value is None or math.isfinite(value) for value in result["moving_averages"].values()
    )
    assert math.isfinite(result["volatility_analysis"]["annualized_volatility"])
