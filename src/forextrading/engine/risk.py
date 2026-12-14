from __future__ import annotations

from forextrading.config import RiskParameters


def position_notional(equity: float, risk: RiskParameters) -> float:
    """The MARGIN to lock for a new position (capital actually at risk),
    sized off current equity — pre-leverage, same as AutoTrading's
    engine/risk.py::position_notional.
    """
    return equity * risk.position_size_pct


def position_units(
    equity: float, entry_price: float, risk: RiskParameters, leverage: int = 1
) -> float:
    """Units (OANDA's name for base-currency order size) controlled by this
    trade. Mirrors AutoTrading's position_quantity: margin * leverage gives
    the controlled notional, divided by entry price gives units of the base
    currency.
    """
    margin = position_notional(equity, risk)
    notional = margin * leverage
    return notional / entry_price


def stop_loss_price(
    entry_price: float, risk: RiskParameters, side: str = "long", leverage: int = 1
) -> float:
    """risk.stop_loss_margin_pct is a fraction of margin, not of price — the
    price needs to move only margin_pct/leverage to lose that fraction of
    the capital actually at risk.
    """
    price_move_pct = risk.stop_loss_margin_pct / leverage
    if side == "long":
        return entry_price * (1 - price_move_pct)
    return entry_price * (1 + price_move_pct)


def take_profit_price(
    entry_price: float, risk: RiskParameters, side: str = "long", leverage: int = 1
) -> float:
    price_move_pct = risk.take_profit_margin_pct / leverage
    if side == "long":
        return entry_price * (1 + price_move_pct)
    return entry_price * (1 - price_move_pct)


def entry_cost(notional: float, risk: RiskParameters) -> float:
    return notional * risk.spread_cost_pct


def exit_cost(notional: float, risk: RiskParameters) -> float:
    return notional * risk.spread_cost_pct
