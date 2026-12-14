from forextrading.engine.portfolio import Trade
from forextrading.reporting.metrics import (
    compute_metrics,
    per_instrument_metrics,
    per_side_metrics,
)


def make_trade(instrument="EUR_USD", side="long", pnl=10.0):
    return Trade(
        instrument=instrument,
        entry_time=None,
        exit_time=None,
        entry_price=1.1,
        exit_price=1.11,
        units=100.0,
        side=side,
        exit_reason="signal",
        pnl=pnl,
        return_pct=pnl / 10.0,
    )


def test_compute_metrics_aggregates_win_rate_and_pnl():
    trades = [make_trade(pnl=10.0), make_trade(pnl=-5.0)]
    equity_curve = [(0, 1000.0), (1, 1005.0)]

    metrics = compute_metrics(trades, equity_curve, initial_capital=1000.0)

    assert metrics.trade_count == 2
    assert metrics.win_rate == 50.0
    assert metrics.total_pnl == 5.0
    assert metrics.total_return_pct == 0.5


def test_per_instrument_metrics_splits_by_instrument():
    trades = [make_trade(instrument="EUR_USD", pnl=10.0), make_trade(instrument="GBP_USD", pnl=-5.0)]

    by_instrument = per_instrument_metrics(trades)

    assert by_instrument["EUR_USD"].total_pnl == 10.0
    assert by_instrument["GBP_USD"].total_pnl == -5.0


def test_per_side_metrics_splits_by_side():
    trades = [make_trade(side="long", pnl=10.0), make_trade(side="short", pnl=-5.0)]

    by_side = per_side_metrics(trades)

    assert by_side["long"].total_pnl == 10.0
    assert by_side["short"].total_pnl == -5.0
