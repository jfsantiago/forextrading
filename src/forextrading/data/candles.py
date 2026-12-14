from __future__ import annotations

import logging
from datetime import timedelta

import pandas as pd

from forextrading.execution.client import MAX_CANDLES_PER_CALL, OandaClient
from forextrading.instruments import granularity_to_seconds
from forextrading.utils.timeutils import parse_rfc3339

logger = logging.getLogger(__name__)

OHLC_COLUMNS = ["timestamp", "open", "high", "low", "close", "volume"]


def _rfc3339(dt) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def fetch_candles_range(
    client: OandaClient,
    instrument: str,
    granularity: str,
    since: str,
    until: str,
) -> pd.DataFrame:
    """Fetch all completed mid-price candles for `instrument` between `since`
    and `until` (both RFC3339 strings), paginating since OANDA caps candles
    per call — same role as AutoTrading's fetch_ohlcv_range for Binance.

    Only "complete" candles are kept: the in-progress current candle OANDA
    always includes in its response would otherwise leak an unrealistic,
    not-yet-final close price into the backtest.
    """
    step = timedelta(seconds=granularity_to_seconds(granularity))
    all_rows: list[dict] = []
    cursor = since

    while True:
        batch = client.get_candles(
            instrument,
            {
                "granularity": granularity,
                "price": "M",
                "from": cursor,
                "to": until,
                "count": MAX_CANDLES_PER_CALL,
            },
        )
        if not batch:
            break

        for candle in batch:
            if not candle["complete"]:
                continue
            mid = candle["mid"]
            all_rows.append(
                {
                    "timestamp": candle["time"],
                    "open": float(mid["o"]),
                    "high": float(mid["h"]),
                    "low": float(mid["l"]),
                    "close": float(mid["c"]),
                    "volume": candle["volume"],
                }
            )

        last_time = parse_rfc3339(batch[-1]["time"])
        next_cursor = _rfc3339(last_time + step)
        if next_cursor <= cursor or len(batch) < MAX_CANDLES_PER_CALL:
            break
        cursor = next_cursor

    df = pd.DataFrame(all_rows, columns=OHLC_COLUMNS)
    df["datetime"] = pd.to_datetime(df["timestamp"], utc=True)
    df = df.drop_duplicates(subset="datetime").sort_values("datetime").reset_index(drop=True)
    return df.set_index("datetime")
