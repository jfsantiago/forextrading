from __future__ import annotations

# OANDA pip convention: 0.01 for any pair quoted in JPY, 0.0001 otherwise.
# This is the "price moves by 1 pip" unit used for stop-loss/take-profit
# distance, not a tradable-size unit (that's "units", OANDA's name for the
# base-currency quantity of an order).
JPY_PIP_SIZE = 0.01
DEFAULT_PIP_SIZE = 0.0001


def pip_size(instrument: str) -> float:
    return JPY_PIP_SIZE if instrument.endswith("_JPY") else DEFAULT_PIP_SIZE


# OANDA candlestick granularity codes -> seconds, only the ones this project
# actually offers in configs/default.yaml. Full list is much longer (OANDA
# v20 docs, Instrument -> CandlestickGranularity) — extend here if a new
# granularity is ever configured.
GRANULARITY_SECONDS = {
    "M1": 60,
    "M5": 5 * 60,
    "M15": 15 * 60,
    "M30": 30 * 60,
    "H1": 60 * 60,
    "H4": 4 * 60 * 60,
    "D": 24 * 60 * 60,
}


def granularity_to_seconds(granularity: str) -> int:
    if granularity not in GRANULARITY_SECONDS:
        raise ValueError(f"Unsupported granularity: {granularity!r}")
    return GRANULARITY_SECONDS[granularity]
