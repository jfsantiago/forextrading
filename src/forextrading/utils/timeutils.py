from __future__ import annotations

from datetime import datetime, timezone


def parse_date_to_rfc3339(date_str: str) -> str:
    """Parse a 'YYYY-MM-DD' string into the RFC3339 UTC timestamp OANDA's
    candles endpoint expects for `from`/`to` query params.
    """
    dt = datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_rfc3339(timestamp: str) -> datetime:
    """Parse an OANDA candle timestamp (RFC3339, nanosecond fraction) into a
    UTC datetime — truncates the fraction to microseconds since that's all
    `datetime` supports.
    """
    if "." in timestamp:
        head, frac_and_tz = timestamp.split(".", 1)
        frac = frac_and_tz.rstrip("Z")[:6].ljust(6, "0")
        timestamp = f"{head}.{frac}+00:00"
    else:
        timestamp = timestamp.rstrip("Z") + "+00:00"
    return datetime.fromisoformat(timestamp)
