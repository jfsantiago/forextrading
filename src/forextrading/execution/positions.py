from __future__ import annotations

from dataclasses import dataclass

from forextrading.decision.engine import PositionSide
from forextrading.execution.client import CapitalClient


@dataclass
class PositionState:
    side: PositionSide
    deal_id: str | None
    size: float
    entry_price: float | None


def get_position_state(client: CapitalClient, epic: str) -> PositionState:
    """Capital.com's own GET /positions is the live source of truth for
    position state — unlike AutoTrading/Binance, there's no local tracking
    table to reconcile against here, and no orphaned-bracket-order class of
    bug either, since stop/profit are attached atomically to the position
    itself (not placed as separate sibling orders).

    Assumes one position per epic (hedging mode off, the default) — if
    several are somehow open for the same epic, the first one found wins.
    """
    positions = client.get_positions()["positions"]
    for entry in positions:
        if entry["market"]["epic"] != epic:
            continue
        position = entry["position"]
        side = PositionSide.LONG if position["direction"] == "BUY" else PositionSide.SHORT
        return PositionState(
            side=side,
            deal_id=position["dealId"],
            size=position["size"],
            entry_price=position["level"],
        )
    return PositionState(side=PositionSide.FLAT, deal_id=None, size=0.0, entry_price=None)
