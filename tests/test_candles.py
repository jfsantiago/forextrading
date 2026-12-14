from unittest.mock import MagicMock, patch

from forextrading.data.candles import fetch_candles_range


def make_candle(time, o, h, l, c, complete=True, volume=100):
    return {
        "time": time,
        "complete": complete,
        "volume": volume,
        "mid": {"o": str(o), "h": str(h), "l": str(l), "c": str(c)},
    }


def test_incomplete_candle_is_dropped():
    client = MagicMock()
    client.get_candles.return_value = [
        make_candle("2024-01-01T00:00:00.000000000Z", 1.1, 1.2, 1.0, 1.15),
        make_candle("2024-01-01T01:00:00.000000000Z", 1.15, 1.2, 1.1, 1.18, complete=False),
    ]

    df = fetch_candles_range(client, "EUR_USD", "H1", "2024-01-01T00:00:00Z", "2024-01-02T00:00:00Z")

    assert len(df) == 1
    assert df.iloc[0]["close"] == 1.15


def test_paginates_when_batch_is_full():
    with patch("forextrading.data.candles.MAX_CANDLES_PER_CALL", 2):
        client = MagicMock()
        client.get_candles.side_effect = [
            [
                make_candle("2024-01-01T00:00:00.000000000Z", 1.1, 1.2, 1.0, 1.15),
                make_candle("2024-01-01T01:00:00.000000000Z", 1.15, 1.2, 1.1, 1.18),
            ],
            [
                make_candle("2024-01-01T02:00:00.000000000Z", 1.18, 1.2, 1.1, 1.19),
            ],
        ]

        df = fetch_candles_range(
            client, "EUR_USD", "H1", "2024-01-01T00:00:00Z", "2024-01-02T00:00:00Z"
        )

    assert client.get_candles.call_count == 2
    assert len(df) == 3
    assert list(df["close"]) == [1.15, 1.18, 1.19]


def test_stops_when_batch_is_empty():
    client = MagicMock()
    client.get_candles.return_value = []

    df = fetch_candles_range(client, "EUR_USD", "H1", "2024-01-01T00:00:00Z", "2024-01-02T00:00:00Z")

    assert len(df) == 0
    client.get_candles.assert_called_once()
