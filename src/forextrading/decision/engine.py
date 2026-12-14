from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from forextrading.strategies.base import Signal


class PositionSide(str, Enum):
    FLAT = "flat"
    LONG = "long"
    SHORT = "short"


class OrderAction(str, Enum):
    NONE = "none"
    OPEN_LONG = "open_long"
    OPEN_SHORT = "open_short"
    CLOSE_LONG = "close_long"
    CLOSE_SHORT = "close_short"


@dataclass
class TradeDecision:
    epic: str
    technical_signal: Signal
    position_side: PositionSide
    order_action: OrderAction
    reason: str


def decide_trade_action(
    epic: str, technical_signal: Signal, position_side: PositionSide
) -> TradeDecision:
    """Direction-aware decision, ported from AutoTrading's
    decide_trade_action but without a news veto — ForexTrading has no news
    pipeline built yet (phase 1/2 scope).

    - BUY while flat -> open long.
    - SELL while flat -> open short.
    - A signal that opposes the current position closes it (never flips in
      one order) — the next run re-evaluates opening the other side from a
      freshly-fetched flat state.
    - A signal that matches the current position, or HOLD, is a no-op.
    """
    if technical_signal == Signal.HOLD:
        return TradeDecision(
            epic, technical_signal, position_side, OrderAction.NONE,
            "technical signal is HOLD, no action",
        )

    if technical_signal == Signal.BUY:
        if position_side == PositionSide.LONG:
            return TradeDecision(
                epic, technical_signal, position_side, OrderAction.NONE, "already long, no action"
            )
        if position_side == PositionSide.SHORT:
            return TradeDecision(
                epic, technical_signal, position_side, OrderAction.CLOSE_SHORT,
                "BUY while short: closing short",
            )
        return TradeDecision(
            epic, technical_signal, position_side, OrderAction.OPEN_LONG, "open long confirmed"
        )

    # technical_signal == Signal.SELL
    if position_side == PositionSide.SHORT:
        return TradeDecision(
            epic, technical_signal, position_side, OrderAction.NONE, "already short, no action"
        )
    if position_side == PositionSide.LONG:
        return TradeDecision(
            epic, technical_signal, position_side, OrderAction.CLOSE_LONG,
            "SELL while long: closing long",
        )
    return TradeDecision(
        epic, technical_signal, position_side, OrderAction.OPEN_SHORT, "open short confirmed"
    )
