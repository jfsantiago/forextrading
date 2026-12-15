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
    unrealized_pnl: float | None = None
    opened_at: str | None = None


def _parse_position(position: dict) -> PositionState:
    side = PositionSide.LONG if position["direction"] == "BUY" else PositionSide.SHORT
    return PositionState(
        side=side,
        deal_id=position["dealId"],
        size=position["size"],
        entry_price=position["level"],
        unrealized_pnl=position.get("upl"),
        opened_at=position.get("createdDateUTC"),
    )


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
        return _parse_position(entry["position"])
    return PositionState(side=PositionSide.FLAT, deal_id=None, size=0.0, entry_price=None)


def list_open_positions(client: CapitalClient) -> dict[str, PositionState]:
    """All open positions in one call, keyed by epic — used by the Telegram
    bot's /positions and /close (listing every open position doesn't need
    one GET /positions round-trip per configured epic).
    """
    positions = client.get_positions()["positions"]
    return {entry["market"]["epic"]: _parse_position(entry["position"]) for entry in positions}
