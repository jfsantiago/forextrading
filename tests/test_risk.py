import pytest

from forextrading.config import RiskParameters
from forextrading.engine import risk


def make_risk(**overrides) -> RiskParameters:
    defaults = dict(
        position_size_pct=0.04,
        take_profit_margin_pct=0.10,
        max_concurrent_positions=5,
        spread_cost_pct=0.0001,
    )
    defaults.update(overrides)
    return RiskParameters(**defaults)


def test_position_notional_and_units():
    r = make_risk(position_size_pct=0.10)
    equity = 1000.0
    notional = risk.position_notional(equity, r)
    assert notional == 100.0

    units = risk.position_units(equity, entry_price=50.0, risk=r)
    assert units == 2.0


def test_stop_loss_margin_pct_is_half_of_take_profit():
    r = make_risk(take_profit_margin_pct=0.10)
    assert r.stop_loss_margin_pct == pytest.approx(0.05)


def test_stop_loss_and_take_profit_prices():
    r = make_risk(take_profit_margin_pct=0.10)  # stop_loss_margin_pct derives to 0.05
    entry_price = 100.0
    assert risk.stop_loss_price(entry_price, r) == pytest.approx(95.0)
    assert risk.take_profit_price(entry_price, r) == pytest.approx(110.0)


def test_stop_loss_and_take_profit_prices_mirrored_for_short():
    r = make_risk(take_profit_margin_pct=0.10)
    entry_price = 100.0
    assert risk.stop_loss_price(entry_price, r, side="short") == pytest.approx(105.0)
    assert risk.take_profit_price(entry_price, r, side="short") == pytest.approx(90.0)


def test_stop_loss_and_take_profit_prices_divide_by_leverage():
    r = make_risk(take_profit_margin_pct=0.20)  # stop_loss_margin_pct derives to 0.10
    entry_price = 100.0
    assert risk.stop_loss_price(entry_price, r, leverage=20) == pytest.approx(99.5)
    assert risk.take_profit_price(entry_price, r, leverage=20) == pytest.approx(101.0)


def test_position_units_applies_leverage():
    r = make_risk(position_size_pct=0.10)
    equity = 1000.0
    # margin = 100; at 20x leverage, notional = 2000, units = 2000/50 = 40
    units = risk.position_units(equity, entry_price=50.0, risk=r, leverage=20)
    assert units == 40.0


def test_costs():
    r = make_risk(spread_cost_pct=0.001)
    assert risk.entry_cost(1000.0, r) == 1.0
    assert risk.exit_cost(2000.0, r) == 2.0
