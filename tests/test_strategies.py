import pandas as pd

from forextrading.strategies.base import Signal
from forextrading.strategies.breakout import BreakoutStrategy
from forextrading.strategies.ma_rsi import MovingAverageRsiStrategy


def make_ohlc(closes, volumes=None):
    n = len(closes)
    volumes = volumes or [1000.0] * n
    index = pd.date_range("2024-01-01", periods=n, freq="h", tz="UTC")
    return pd.DataFrame(
        {"open": closes, "high": closes, "low": closes, "close": closes, "volume": volumes},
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


def test_breakout_buy_on_momentum_and_volume_spike():
    closes = [1.10] * 20 + [1.102, 1.104, 1.106, 1.108, 1.115]
    volumes = [1000.0] * 20 + [1000.0, 1000.0, 1000.0, 1000.0, 5000.0]
    df = make_ohlc(closes, volumes)

    params = {
        "pct_change_window": 5,
        "pct_change_threshold": 0.005,
        "volume_window": 20,
        "volume_spike_zscore": 2.0,
    }
    signals = BreakoutStrategy().generate_signals(df, params)

    assert signals.iloc[-1] == Signal.BUY


def test_breakout_sell_on_confirmed_breakdown_and_volume_spike():
    closes = [1.10] * 20 + [1.098, 1.096, 1.094, 1.092, 1.085]
    volumes = [1000.0] * 20 + [1000.0, 1000.0, 1000.0, 1000.0, 5000.0]
    df = make_ohlc(closes, volumes)

    params = {
        "pct_change_window": 5,
        "pct_change_threshold": 0.005,
        "volume_window": 20,
        "volume_spike_zscore": 2.0,
    }
    signals = BreakoutStrategy().generate_signals(df, params)

    assert signals.iloc[-1] == Signal.SELL


def test_breakout_no_sell_without_volume_confirmation():
    closes = [1.10] * 20 + [1.11, 1.115, 1.11, 1.105, 1.095]
    df = make_ohlc(closes)

    params = {
        "pct_change_window": 5,
        "pct_change_threshold": 0.005,
        "volume_window": 20,
        "volume_spike_zscore": 2.0,
    }
    signals = BreakoutStrategy().generate_signals(df, params)

    assert signals.iloc[-1] == Signal.HOLD
