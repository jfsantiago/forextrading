from unittest.mock import MagicMock, patch

import pytest

from forextrading.config import RiskParameters
from forextrading.execution.orders import (
    calculate_position_size,
    close_position,
    open_long,
    open_short,
    round_size,
)


def make_risk(**overrides) -> RiskParameters:
    defaults = dict(
        position_size_pct=0.04,
        take_profit_margin_pct=0.20,
        max_concurrent_positions=5,
        spread_cost_pct=0.0001,
    )
    defaults.update(overrides)
    return RiskParameters(**defaults)


def test_calculate_position_size():
    risk = make_risk(position_size_pct=0.10)
    size = calculate_position_size(equity=1000.0, entry_price=1.0, leverage=20, risk=risk)
    # margin = 100; notional = 100*20 = 2000; size = 2000/1.0
    assert size == 2000.0


def test_round_size_snaps_to_increment():
    rules = {"minDealSize": {"value": 100}, "minSizeIncrement": {"value": 100}}
    assert round_size(745, rules) == 700
    assert round_size(100, rules) == 100
    assert round_size(250, rules) == 300  # rounds to nearest increment


def test_round_size_below_minimum_is_zero():
    rules = {"minDealSize": {"value": 100}, "minSizeIncrement": {"value": 100}}
    assert round_size(50, rules) == 0.0


@patch("forextrading.execution.orders.time.sleep")
def test_open_long_computes_bracket_levels_and_returns_deal_id(mock_sleep):
    client = MagicMock()
    client.open_position.return_value = {"dealReference": "o_123"}
    client.get_confirmation.return_value = {
        "dealStatus": "ACCEPTED",
        "size": 100,
        "level": 1.1005,
        "affectedDeals": [{"dealId": "real-deal-id"}],
    }
    risk = make_risk(take_profit_margin_pct=0.20)  # stop_loss_margin_pct derives to 0.10

    result = open_long(client, "EURUSD", 100, reference_price=1.10, risk=risk, leverage=20)

    # price_move_pct = 0.10/20 = 0.005 -> stop = 1.10*0.995 = 1.0945
    client.open_position.assert_called_once_with(
        "EURUSD", "BUY", 100, pytest.approx(1.0945), pytest.approx(1.111)
    )
    assert result.deal_id == "real-deal-id"
    assert result.filled_price == 1.1005
    assert result.action == "open_long"
    mock_sleep.assert_not_called()  # confirmed on first poll


@patch("forextrading.execution.orders.time.sleep")
def test_open_short_mirrors_bracket_levels(mock_sleep):
    client = MagicMock()
    client.open_position.return_value = {"dealReference": "o_456"}
    client.get_confirmation.return_value = {
        "dealStatus": "ACCEPTED",
        "size": 100,
        "level": 1.0995,
        "affectedDeals": [{"dealId": "real-deal-id-2"}],
    }
    risk = make_risk(take_profit_margin_pct=0.20)

    result = open_short(client, "EURUSD", 100, reference_price=1.10, risk=risk, leverage=20)

    client.open_position.assert_called_once_with(
        "EURUSD", "SELL", 100, pytest.approx(1.1055), pytest.approx(1.089)
    )
    assert result.deal_id == "real-deal-id-2"
    assert result.action == "open_short"


@patch("forextrading.execution.orders.time.sleep")
def test_open_long_polls_until_terminal_status(mock_sleep):
    client = MagicMock()
    client.open_position.return_value = {"dealReference": "o_789"}
    client.get_confirmation.side_effect = [
        {"dealStatus": "PENDING"},
        {"dealStatus": "ACCEPTED", "size": 100, "level": 1.1, "affectedDeals": [{"dealId": "d1"}]},
    ]
    risk = make_risk()

    result = open_long(client, "EURUSD", 100, reference_price=1.10, risk=risk, leverage=20)

    assert client.get_confirmation.call_count == 2
    mock_sleep.assert_called_once()
    assert result.deal_id == "d1"


@patch("forextrading.execution.orders.time.sleep")
def test_close_position_returns_realized_pnl(mock_sleep):
    client = MagicMock()
    client.close_position.return_value = {"dealReference": "p_abc"}
    client.get_confirmation.return_value = {
        "dealStatus": "ACCEPTED",
        "size": 100,
        "level": 1.105,
        "profit": 5.0,
    }

    result = close_position(client, "EURUSD", "real-deal-id")

    client.close_position.assert_called_once_with("real-deal-id")
    assert result.action == "close"
    assert result.realized_pnl == 5.0
    assert result.filled_price == 1.105
