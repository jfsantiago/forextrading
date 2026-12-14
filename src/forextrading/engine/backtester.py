from __future__ import annotations

import pandas as pd

from forextrading.config import RiskParameters
from forextrading.engine import risk as risk_calc
from forextrading.engine.portfolio import Portfolio
from forextrading.strategies.base import Signal


def run_backtest(
    instrument_data: dict[str, pd.DataFrame],
    signals: dict[str, pd.Series],
    initial_capital: float,
    risk: RiskParameters,
    leverage: int = 1,
) -> Portfolio:
    """Single unified event loop across all instruments, sharing one
    portfolio/equity curve so max_concurrent_positions is enforced globally.

    BUY while flat opens long, SELL while flat opens short, a signal
    opposing the current position closes it, matching signal/HOLD is a
    no-op — same decision semantics AutoTrading uses, ported here so a
    forex-specific decision engine (if/when phase 2 builds one) matches
    this backtest exactly.

    If a bar's low triggers stop-loss and its high triggers take-profit in
    the same bar, stop-loss wins (conservative assumption) — mirrored for
    shorts. Gaps (an instrument with no candle at a given timestamp,
    e.g. weekend market closure) are skipped for that instrument at that
    bar; its last known price is carried forward for mark-to-market equity.
    """
    portfolio = Portfolio(initial_capital)

    all_timestamps: set = set()
    for df in instrument_data.values():
        all_timestamps.update(df.index)
    sorted_timestamps = sorted(all_timestamps)

    last_price: dict[str, float] = {}

    for ts in sorted_timestamps:
        for instrument, df in instrument_data.items():
            if ts not in df.index:
                continue

            bar = df.loc[ts]
            last_price[instrument] = float(bar["close"])
            signal = signals[instrument].loc[ts]

            if instrument in portfolio.open_positions:
                position = portfolio.open_positions[instrument]
                exit_price = None
                exit_reason = None

                if position.side == "long":
                    if bar["low"] <= position.stop_loss:
                        exit_price, exit_reason = position.stop_loss, "stop_loss"
                    elif bar["high"] >= position.take_profit:
                        exit_price, exit_reason = position.take_profit, "take_profit"
                    elif signal == Signal.SELL:
                        exit_price, exit_reason = float(bar["close"]), "signal"
                else:  # short — every trigger direction mirrored
                    if bar["high"] >= position.stop_loss:
                        exit_price, exit_reason = position.stop_loss, "stop_loss"
                    elif bar["low"] <= position.take_profit:
                        exit_price, exit_reason = position.take_profit, "take_profit"
                    elif signal == Signal.BUY:
                        exit_price, exit_reason = float(bar["close"]), "signal"

                if exit_price is not None:
                    cost = risk_calc.exit_cost(exit_price * position.units, risk)
                    portfolio.close_position(instrument, ts, exit_price, exit_reason, cost)
            else:
                side = "long" if signal == Signal.BUY else "short" if signal == Signal.SELL else None
                if side is not None and portfolio.can_open_new_position(
                    risk.max_concurrent_positions
                ):
                    entry_price = float(bar["close"])
                    equity = portfolio.equity(last_price)
                    margin = risk_calc.position_notional(equity, risk)
                    units = risk_calc.position_units(equity, entry_price, risk, leverage)
                    notional = entry_price * units
                    cost = risk_calc.entry_cost(notional, risk)
                    if margin + cost <= portfolio.cash:
                        stop_loss = risk_calc.stop_loss_price(entry_price, risk, side, leverage)
                        take_profit = risk_calc.take_profit_price(entry_price, risk, side, leverage)
                        portfolio.open_position(
                            instrument, ts, entry_price, units, side, margin,
                            stop_loss, take_profit, cost,
                        )

        portfolio.record_equity(ts, last_price)

    return portfolio
