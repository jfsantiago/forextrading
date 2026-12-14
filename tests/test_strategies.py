import pandas as pd

from forextrading.strategies.base import Signal
from forextrading.strategies.ma_rsi import MovingAverageRsiStrategy


def make_ohlc(closes):
    n = len(closes)
    index = pd.date_range("2024-01-01", periods=n, freq="h", tz="UTC")
    return pd.DataFrame(
        {"open": closes, "high": closes, "low": closes, "close": closes},
        index=index,
    )


def test_ma_rsi_buy_then_sell_on_crossover():
    closes = [1.10] * 6 + [1.11, 1.12, 1.13, 1.14, 1.15, 1.16, 1.17, 1.18] + [
        1.17, 1.16, 1.15, 1.14, 1.13, 1.12, 1.11, 1.10
    ]
    df = make_ohlc(closes)

    params = {
        "fast_ma": 3,
        "slow_ma": 6,
        "rsi_period": 3,
        "rsi_buy_max": 100,
        "rsi_sell_min": -1,
    }
    signals = MovingAverageRsiStrategy().generate_signals(df, params)

    buy_indices = signals[signals == Signal.BUY].index
    sell_indices = signals[signals == Signal.SELL].index

    assert len(buy_indices) >= 1
    assert len(sell_indices) >= 1
    assert buy_indices[0] < sell_indices[-1]


def test_ma_rsi_no_sell_when_already_oversold():
    closes = [1.10] * 6 + [1.11, 1.12, 1.13, 1.14, 1.15, 1.16] + [
        1.15, 1.14, 1.13, 1.12, 1.11, 1.10, 1.09, 1.08, 1.07, 1.06
    ]
    df = make_ohlc(closes)

    params = {
        "fast_ma": 3,
        "slow_ma": 6,
        "rsi_period": 3,
        "rsi_buy_max": 100,
        "rsi_sell_min": 30,
    }
    signals = MovingAverageRsiStrategy().generate_signals(df, params)

    assert signals.iloc[-1] != Signal.SELL


def test_ma_rsi_holds_before_enough_data():
    closes = [1.10, 1.11, 1.12]
    df = make_ohlc(closes)

    params = {
        "fast_ma": 3,
        "slow_ma": 6,
        "rsi_period": 3,
        "rsi_buy_max": 70,
        "rsi_sell_min": 30,
    }
    signals = MovingAverageRsiStrategy().generate_signals(df, params)

    assert (signals == Signal.HOLD).all()
