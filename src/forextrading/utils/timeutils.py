from __future__ import annotations

from datetime import datetime, timezone


def parse_date_to_capital_format(date_str: str) -> str:
    """Parse a 'YYYY-MM-DD' string into the naive 'YYYY-MM-DDTHH:MM:SS' format
    Capital.com's /prices `from`/`to` query params expect (no trailing Z,
    no UTC offset — confirmed empirically against the demo API).
    """
    dt = datetime.strptime(date_str, "%Y-%m-%d")
    return dt.strftime("%Y-%m-%dT%H:%M:%S")


def parse_naive(timestamp: str) -> datetime:
    """Parse a Capital.com timestamp string (e.g. a candle's `snapshotTime`)
    into a naive datetime, for pagination-cursor arithmetic only — kept
    naive (not UTC-tagged) since it's advanced and fed straight back into
    the same `from`/`to` params it came from.
    """
    return datetime.strptime(timestamp, "%Y-%m-%dT%H:%M:%S")


def format_naive(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%S")


def parse_utc(timestamp: str) -> datetime:
    """Parse a Capital.com `snapshotTimeUTC` string into a UTC-aware
    datetime — this is the value actually stored/indexed, since it's
    unambiguous regardless of what timezone `from`/`to` filtering uses.
    """
    return datetime.strptime(timestamp, "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
