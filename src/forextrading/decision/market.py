from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

import pandas as pd

from forextrading.data.candles import RESOLUTION_SECONDS, fetch_candles_range
from forextrading.execution.client import CapitalClient
from forextrading.strategies import STRATEGY_REGISTRY
from forextrading.strategies.base import Signal
from forextrading.utils.timeutils import format_naive

logger = logging.getLogger(__name__)


def get_latest_signal(
    client: CapitalClient,
    epic: str,
    resolution: str,
    strategy_name: str,
    params: dict[str, Any],
    lookback_candles: int,
    now: datetime | None = None,
) -> tuple[Signal, pd.DataFrame]:
    """Fetch the last `lookback_candles` candles up to now and return the
    strategy's signal as of the most recently fully-closed candle. Mirrors
    AutoTrading's decision/market.py::get_latest_signal.
    """
    step = timedelta(seconds=RESOLUTION_SECONDS[resolution])
    now = now if now is not None else datetime.now(timezone.utc).replace(tzinfo=None)
    since = format_naive(now - lookback_candles * step)
    until = format_naive(now)

    df = fetch_candles_range(client, epic, resolution, since, until)

    # Defensive: drop a trailing candle that hasn't closed yet, in case
    # Capital.com's /prices ever returns an in-progress one (unlike OANDA,
    # its candle objects carry no explicit "complete" flag to check).
    if not df.empty and df.index[-1].to_pydatetime().replace(tzinfo=None) + step > now:
        df = df.iloc[:-1]

    if df.empty:
        logger.warning("no closed candles available for %s, defaulting to HOLD", epic)
        return Signal.HOLD, df

    strategy = STRATEGY_REGISTRY[strategy_name]()
    signals = strategy.generate_signals(df, params)
    return signals.iloc[-1], df
