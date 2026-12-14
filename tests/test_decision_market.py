from datetime import datetime
from unittest.mock import MagicMock, patch

from forextrading.decision.market import get_latest_signal
from forextrading.strategies.base import Signal


def test_no_candles_defaults_to_hold():
    client = MagicMock()
    with patch("forextrading.decision.market.fetch_candles_range") as mock_fetch:
        import pandas as pd
        mock_fetch.return_value = pd.DataFrame(columns=["open", "high", "low", "close", "volume"])

        signal, df = get_latest_signal(
            client, "EURUSD", "HOUR_4", "ma_rsi",
            {"fast_ma": 5, "slow_ma": 10, "rsi_period": 14, "rsi_buy_max": 70, "rsi_sell_min": 30},
            lookback_candles=100,
            now=datetime(2024, 1, 1),
        )

    assert signal == Signal.HOLD
    assert df.empty


def test_drops_in_progress_trailing_candle():
    import pandas as pd

    now = datetime(2024, 1, 1, 12, 0, 0)
    index = pd.to_datetime(
        ["2024-01-01T00:00:00", "2024-01-01T04:00:00", "2024-01-01T10:00:00"], utc=True
    )
    df = pd.DataFrame(
        {"open": [1.1, 1.1, 1.1], "high": [1.1, 1.1, 1.1], "low": [1.1, 1.1, 1.1],
         "close": [1.1, 1.1, 1.1], "volume": [100, 100, 100]},
        index=index,
    )

    client = MagicMock()
    with patch("forextrading.decision.market.fetch_candles_range", return_value=df):
        signal, result_df = get_latest_signal(
            client, "EURUSD", "HOUR_4", "ma_rsi",
            {"fast_ma": 5, "slow_ma": 10, "rsi_period": 14, "rsi_buy_max": 70, "rsi_sell_min": 30},
            lookback_candles=100,
            now=now,
        )

    # last candle at 10:00 + 4h step = 14:00, which is after `now` (12:00) -> dropped
    assert len(result_df) == 2
