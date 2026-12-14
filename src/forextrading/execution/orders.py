from __future__ import annotations

import time
from dataclasses import dataclass

from forextrading.config import RiskParameters
from forextrading.engine import risk as risk_calc
from forextrading.execution.client import CapitalClient

CONFIRMATION_POLL_DELAY_SECONDS = 1.5
CONFIRMATION_MAX_ATTEMPTS = 5


@dataclass
class OrderResult:
    epic: str
    action: str  # 'open_long' | 'open_short' | 'close'
    deal_id: str | None
    filled_size: float | None
    filled_price: float | None
    realized_pnl: float | None = None  # only populated for 'close'


def calculate_position_size(
    equity: float, entry_price: float, leverage: int, risk: RiskParameters
) -> float:
    """Mirrors AutoTrading's calculate_position_size — margin
    (position_size_pct of equity) * leverage gives the controlled notional,
    divided by entry price gives units of the base currency.
    """
    margin = equity * risk.position_size_pct
    notional = margin * leverage
    return notional / entry_price


def round_size(raw_size: float, dealing_rules: dict) -> float:
    """Round a desired position size to the instrument's minDealSize/
    minSizeIncrement (confirmed live against Capital.com's demo API:
    EUR/USD requires exact multiples of 100, minimum 100 — a size that
    doesn't land on an exact increment is rejected outright, not silently
    rounded by the API). Returns 0.0 if the raw size can't even reach the
    minimum — the caller should treat that as "skip this trade".
    """
    min_size = dealing_rules["minDealSize"]["value"]
    increment = dealing_rules["minSizeIncrement"]["value"]
    if raw_size < min_size:
        return 0.0
    steps = round((raw_size - min_size) / increment)
    return min_size + steps * increment


def _position_deal_id(confirmation: dict) -> str | None:
    affected = confirmation.get("affectedDeals") or []
    return affected[0]["dealId"] if affected else None


def _poll_confirmation(client: CapitalClient, deal_reference: str) -> dict:
    """Opening/closing a position only returns a dealReference for a
    possibly-still-pending order — poll GET /confirms until a terminal
    dealStatus is seen (not just a 200 from the open/close call itself).
    Capital.com's demo API filled every order essentially instantly in
    live testing; this short fixed backoff still guards against a slow or
    rejected fill rather than assuming success.
    """
    confirmation = {}
    for _ in range(CONFIRMATION_MAX_ATTEMPTS):
        confirmation = client.get_confirmation(deal_reference)
        if confirmation.get("dealStatus") in ("ACCEPTED", "REJECTED"):
            return confirmation
        time.sleep(CONFIRMATION_POLL_DELAY_SECONDS)
    return confirmation


def open_long(
    client: CapitalClient,
    epic: str,
    size: float,
    reference_price: float,
    risk: RiskParameters,
    leverage: int,
) -> OrderResult:
    """`reference_price` (the current market price, not a guaranteed fill
    price) is what stop/profit levels are computed from — Capital.com
    requires them attached to the SAME order that opens the position
    (atomic bracket), so unlike AutoTrading/Binance there's no "open first,
    then read back the real fill price, then place separate stop/TP
    orders" two-step — and no orphaned-sibling-order bug class as a result.
    Minor slippage between `reference_price` and the actual fill is normal
    and expected, same as any broker-side bracket order.
    """
    stop_level = risk_calc.stop_loss_price(reference_price, risk, side="long", leverage=leverage)
    profit_level = risk_calc.take_profit_price(reference_price, risk, side="long", leverage=leverage)
    response = client.open_position(epic, "BUY", size, stop_level, profit_level)
    confirmation = _poll_confirmation(client, response["dealReference"])

    return OrderResult(
        epic=epic,
        action="open_long",
        deal_id=_position_deal_id(confirmation),
        filled_size=confirmation.get("size", size),
        filled_price=confirmation.get("level"),
    )


def open_short(
    client: CapitalClient,
    epic: str,
    size: float,
    reference_price: float,
    risk: RiskParameters,
    leverage: int,
) -> OrderResult:
    """Mirror of open_long — see its docstring for the bracket-order reasoning."""
    stop_level = risk_calc.stop_loss_price(reference_price, risk, side="short", leverage=leverage)
    profit_level = risk_calc.take_profit_price(reference_price, risk, side="short", leverage=leverage)
    response = client.open_position(epic, "SELL", size, stop_level, profit_level)
    confirmation = _poll_confirmation(client, response["dealReference"])

    return OrderResult(
        epic=epic,
        action="open_short",
        deal_id=_position_deal_id(confirmation),
        filled_size=confirmation.get("size", size),
        filled_price=confirmation.get("level"),
    )


def close_position(client: CapitalClient, epic: str, deal_id: str) -> OrderResult:
    response = client.close_position(deal_id)
    confirmation = _poll_confirmation(client, response["dealReference"])

    return OrderResult(
        epic=epic,
        action="close",
        deal_id=deal_id,
        filled_size=confirmation.get("size"),
        filled_price=confirmation.get("level"),
        realized_pnl=confirmation.get("profit"),
    )
