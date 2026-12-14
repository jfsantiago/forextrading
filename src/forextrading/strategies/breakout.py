from __future__ import annotations

from typing import Any

import pandas as pd

from forextrading.indicators import pct_change_over, volume_zscore
from forextrading.strategies.base import Signal, Strategy


class BreakoutStrategy(Strategy):
    """Momentum breakout with a volume-spike confirmation — a genuinely
    different hypothesis from ma_rsi (trend continuation), ported from
    AutoTrading's VolatileBreakoutStrategy since ma_rsi failed out-of-sample
    validation on these forex majors. Capital.com's `lastTradedVolume` is
    real tick volume (confirmed non-degenerate on live demo data), so the
    same volume-spike confirmation logic applies here.

    BUY when price has risen by at least pct_change_threshold over
    pct_change_window bars AND volume is spiking (z-score >= volume_spike_zscore).
    SELL is the exact mirror (fallen by the same threshold, same volume
    confirmation) — kept symmetric since both run_backtest and any future
    live decision engine open a SHORT on SELL while flat, so a looser SELL
    condition would fire far more often than BUY's and skew the short side
    (same lesson AutoTrading learned the hard way).
    """

    def generate_signals(self, df: pd.DataFrame, params: dict[str, Any]) -> pd.Series:
        pct_change = pct_change_over(df["close"], params["pct_change_window"])
        vol_z = volume_zscore(df["volume"], params["volume_window"])

        buy = (pct_change >= params["pct_change_threshold"]) & (
            vol_z >= params["volume_spike_zscore"]
        )
        sell = (pct_change <= -params["pct_change_threshold"]) & (
            vol_z >= params["volume_spike_zscore"]
        )

        signals = pd.Series(Signal.HOLD, index=df.index, dtype=object)
        signals[buy] = Signal.BUY
        signals[sell & ~buy] = Signal.SELL

        valid = pct_change.notna() & vol_z.notna()
        signals[~valid] = Signal.HOLD

        return signals
