from __future__ import annotations

import logging
from pathlib import Path
from typing import Callable

import pandas as pd

logger = logging.getLogger(__name__)


def _cache_path(cache_dir: Path, instrument: str, granularity: str, since: str, until: str) -> Path:
    safe_since = since.replace(":", "-")
    safe_until = until.replace(":", "-")
    filename = f"{instrument}_{granularity}_{safe_since}_{safe_until}.csv"
    return cache_dir / filename


def get_cached_candles(
    cache_dir: Path,
    instrument: str,
    granularity: str,
    since: str,
    until: str,
    fetch_fn: Callable[[], pd.DataFrame],
) -> pd.DataFrame:
    """Return cached candles for the exact (instrument, granularity, since,
    until) key, fetching and caching via fetch_fn on a miss — same role as
    AutoTrading's data/cache.py::get_cached_ohlcv.
    """
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = _cache_path(cache_dir, instrument, granularity, since, until)

    if path.exists():
        logger.info("cache hit for %s %s", instrument, granularity)
        df = pd.read_csv(path, parse_dates=["datetime"], index_col="datetime")
        df.index = pd.to_datetime(df.index, utc=True)
        return df

    logger.info("cache miss for %s %s, fetching from OANDA", instrument, granularity)
    df = fetch_fn()
    df.to_csv(path)
    return df
