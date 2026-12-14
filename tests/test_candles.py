from unittest.mock import MagicMock, patch

import requests

from forextrading.data.candles import fetch_candles_range


def make_daterange_error():
    response = MagicMock()
    response.status_code = 400
    error = requests.exceptions.HTTPError(response=response)
    return error


def make_candle(snapshot_time, snapshot_time_utc, o, h, l, c, volume=100):
    def price(mid):
        return {"bid": mid - 0.0001, "ask": mid + 0.0001}

    return {
        "snapshotTime": snapshot_time,
        "snapshotTimeUTC": snapshot_time_utc,
        "openPrice": price(o),
        "highPrice": price(h),
        "lowPrice": price(l),
        "closePrice": price(c),
        "lastTradedVolume": volume,
    }


def test_computes_bid_ask_midpoint():
    client = MagicMock()
    client.get_prices.return_value = {
        "prices": [
            make_candle("2024-01-01T00:00:00", "2024-01-01T05:00:00", 1.10, 1.11, 1.09, 1.105),
        ]
    }

    df = fetch_candles_range(client, "EURUSD", "HOUR", "2024-01-01T00:00:00", "2024-01-02T00:00:00")

    assert len(df) == 1
    row = df.iloc[0]
    assert row["open"] == 1.10
    assert row["high"] == 1.11
    assert row["low"] == 1.09
    assert row["close"] == 1.105
    assert row["volume"] == 100


def test_paginates_when_batch_is_full():
    with patch("forextrading.data.candles.MAX_CANDLES_PER_CALL", 2):
        client = MagicMock()
        client.get_prices.side_effect = [
            {
                "prices": [
                    make_candle("2024-01-01T00:00:00", "2024-01-01T05:00:00", 1.10, 1.11, 1.09, 1.105),
                    make_candle("2024-01-01T01:00:00", "2024-01-01T06:00:00", 1.105, 1.12, 1.10, 1.11),
                ]
            },
            {
                "prices": [
                    make_candle("2024-01-01T02:00:00", "2024-01-01T07:00:00", 1.11, 1.13, 1.10, 1.12),
                ]
            },
        ]

        df = fetch_candles_range(
            client, "EURUSD", "HOUR", "2024-01-01T00:00:00", "2024-01-02T00:00:00"
        )

    assert client.get_prices.call_count == 2
    assert len(df) == 3
    assert list(df["close"]) == [1.105, 1.11, 1.12]


def test_halves_window_on_daterange_error_then_succeeds():
    client = MagicMock()
    client.get_prices.side_effect = [
        make_daterange_error(),  # full span (2024-01-01 -> 2024-03-01) rejected
        {
            "prices": [
                make_candle("2024-01-01T00:00:00", "2024-01-01T05:00:00", 1.10, 1.11, 1.09, 1.105),
            ]
        },  # halved span (2024-01-01 -> ~2024-01-31) accepted
        {
            "prices": [
                make_candle("2024-01-31T00:00:00", "2024-01-31T05:00:00", 1.11, 1.12, 1.10, 1.115),
            ]
        },  # remaining span (~2024-01-31 -> 2024-03-01), reuses the halved window size
    ]

    df = fetch_candles_range(client, "EURUSD", "HOUR", "2024-01-01T00:00:00", "2024-03-01T00:00:00")

    assert len(df) == 2
    assert client.get_prices.call_count == 3


def test_stops_when_batch_is_empty():
    client = MagicMock()
    client.get_prices.return_value = {"prices": []}

    df = fetch_candles_range(client, "EURUSD", "HOUR", "2024-01-01T00:00:00", "2024-01-02T00:00:00")

    assert len(df) == 0
    client.get_prices.assert_called_once()
