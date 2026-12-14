from __future__ import annotations

import logging
from datetime import timedelta

import pandas as pd
import requests

from forextrading.execution.client import CapitalClient
from forextrading.utils.timeutils import format_naive, parse_naive, parse_utc

logger = logging.getLogger(__name__)

OHLC_COLUMNS = ["timestamp", "open", "high", "low", "close", "volume"]

# Confirmed against Capital.com's live demo API (GET /api/v1/prices/{epic}):
# default max=10, hard cap max=1000 candles per call.
MAX_CANDLES_PER_CALL = 1000

RESOLUTION_SECONDS = {
    "MINUTE": 60,
    "MINUTE_5": 5 * 60,
    "MINUTE_15": 15 * 60,
    "MINUTE_30": 30 * 60,
    "HOUR": 60 * 60,
    "HOUR_4": 4 * 60 * 60,
    "DAY": 24 * 60 * 60,
    "WEEK": 7 * 24 * 60 * 60,
}


def _mid(price: dict) -> float:
    return (float(price["bid"]) + float(price["ask"])) / 2


def _is_daterange_error(exc: requests.exceptions.HTTPError) -> bool:
    return exc.response is not None and exc.response.status_code == 400


def _fetch_window(
    client: CapitalClient, epic: str, resolution: str, since: str, until: str
) -> list[dict]:
    """Fetch all candles within [since, until) assuming that span is already
    narrow enough for the API to accept, paginating only on candle COUNT
    (MAX_CANDLES_PER_CALL) within it.
    """
    step = timedelta(seconds=RESOLUTION_SECONDS[resolution])
    rows: list[dict] = []
    cursor = since

    while True:
        batch = client.get_prices(
            epic,
            {"resolution": resolution, "max": MAX_CANDLES_PER_CALL, "from": cursor, "to": until},
        )["prices"]
        if not batch:
            break

        for candle in batch:
            rows.append(
                {
                    "timestamp": candle["snapshotTimeUTC"],
                    "open": _mid(candle["openPrice"]),
                    "high": _mid(candle["highPrice"]),
                    "low": _mid(candle["lowPrice"]),
                    "close": _mid(candle["closePrice"]),
                    "volume": candle["lastTradedVolume"],
                }
            )

        next_cursor = format_naive(parse_naive(batch[-1]["snapshotTime"]) + step)
        if next_cursor <= cursor or len(batch) < MAX_CANDLES_PER_CALL:
            break
        cursor = next_cursor

    return rows


def fetch_candles_range(
    client: CapitalClient,
    epic: str,
    resolution: str,
    since: str,
    until: str,
) -> pd.DataFrame:
    """Fetch all candles for `epic` between `since` and `until` (both in
    Capital.com's naive 'YYYY-MM-DDTHH:MM:SS' format).

    Two independent limits apply, confirmed empirically against the demo
    API (undocumented on the public API reference): MAX_CANDLES_PER_CALL
    per call, AND a maximum `from`/`to` span per call (a too-wide span
    fails with HTTP 400 `error.invalid.max.daterange` regardless of
    `max`/candle count — e.g. ~41 days at HOUR resolution). Since the
    allowed span isn't documented and presumably varies by resolution, the
    outer loop here starts by requesting the full since-until span and
    halves it on a 400 until a window succeeds, then reuses that window
    size going forward (only shrinking further if a later chunk also
    fails) rather than hardcoding a day count.

    Capital.com quotes bid/ask for every OHLC field, not a single mid price
    (unlike Binance/OANDA) — open/high/low/close here are the bid/ask
    midpoint, a reasonable backtest approximation; the real spread cost is
    modeled separately via RiskParameters.spread_cost_pct.

    Pagination advances using each batch's last `snapshotTime` (the same,
    possibly-non-UTC field `from`/`to` are filtered on) rather than
    `snapshotTimeUTC`, so the cursor stays consistent with whatever
    timezone convention the API applies to those params. The DataFrame's
    index is built from `snapshotTimeUTC`, which is unambiguous.
    """
    all_rows: list[dict] = []
    cursor = since
    window_span = parse_naive(until) - parse_naive(since)

    while cursor < until:
        window_until = format_naive(min(parse_naive(cursor) + window_span, parse_naive(until)))
        try:
            rows = _fetch_window(client, epic, resolution, cursor, window_until)
        except requests.exceptions.HTTPError as exc:
            if _is_daterange_error(exc) and window_span > timedelta(seconds=1):
                window_span //= 2
                continue
            raise

        all_rows.extend(rows)
        cursor = window_until

    df = pd.DataFrame(all_rows, columns=OHLC_COLUMNS)
    df["datetime"] = df["timestamp"].apply(parse_utc)
    df = df.drop_duplicates(subset="datetime").sort_values("datetime").reset_index(drop=True)
    return df.set_index("datetime")
