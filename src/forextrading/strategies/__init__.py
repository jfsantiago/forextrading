from __future__ import annotations

from forextrading.strategies.base import Signal, Strategy
from forextrading.strategies.ma_rsi import MovingAverageRsiStrategy

STRATEGY_REGISTRY: dict[str, type[Strategy]] = {
    "ma_rsi": MovingAverageRsiStrategy,
}

__all__ = ["Signal", "Strategy", "STRATEGY_REGISTRY"]
