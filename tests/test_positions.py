from unittest.mock import MagicMock

from forextrading.decision.engine import PositionSide
from forextrading.execution.positions import get_position_state, list_open_positions


def make_positions_response(entries):
    return {"positions": entries}


def test_no_position_for_epic_is_flat():
    client = MagicMock()
    client.get_positions.return_value = make_positions_response([])

    state = get_position_state(client, "EURUSD")

    assert state.side == PositionSide.FLAT
    assert state.deal_id is None
    assert state.size == 0.0


def test_buy_direction_is_long():
    client = MagicMock()
    client.get_positions.return_value = make_positions_response(
        [
            {
                "position": {"dealId": "d1", "direction": "BUY", "size": 100, "level": 1.1},
                "market": {"epic": "EURUSD"},
            }
        ]
    )

    state = get_position_state(client, "EURUSD")

    assert state.side == PositionSide.LONG
    assert state.deal_id == "d1"
    assert state.size == 100
    assert state.entry_price == 1.1


def test_sell_direction_is_short():
    client = MagicMock()
    client.get_positions.return_value = make_positions_response(
        [
            {
                "position": {"dealId": "d2", "direction": "SELL", "size": 200, "level": 1.25},
                "market": {"epic": "GBPUSD"},
            }
        ]
    )

    state = get_position_state(client, "GBPUSD")

    assert state.side == PositionSide.SHORT
    assert state.deal_id == "d2"


def test_ignores_positions_on_other_epics():
    client = MagicMock()
    client.get_positions.return_value = make_positions_response(
        [
            {
                "position": {"dealId": "d1", "direction": "BUY", "size": 100, "level": 1.1},
                "market": {"epic": "GBPUSD"},
            }
        ]
    )

    state = get_position_state(client, "EURUSD")

    assert state.side == PositionSide.FLAT


def test_includes_unrealized_pnl_and_opened_at():
    client = MagicMock()
    client.get_positions.return_value = make_positions_response(
        [
            {
                "position": {
                    "dealId": "d1", "direction": "BUY", "size": 100, "level": 1.1,
                    "upl": -0.05, "createdDateUTC": "2026-12-14T20:15:46.539",
                },
                "market": {"epic": "EURUSD"},
            }
        ]
    )

    state = get_position_state(client, "EURUSD")

    assert state.unrealized_pnl == -0.05
    assert state.opened_at == "2026-12-14T20:15:46.539"


def test_list_open_positions_keys_by_epic():
    client = MagicMock()
    client.get_positions.return_value = make_positions_response(
        [
            {
                "position": {"dealId": "d1", "direction": "BUY", "size": 100, "level": 1.1},
                "market": {"epic": "EURUSD"},
            },
            {
                "position": {"dealId": "d2", "direction": "SELL", "size": 200, "level": 1.25},
                "market": {"epic": "GBPUSD"},
            },
        ]
    )

    positions = list_open_positions(client)

    assert set(positions.keys()) == {"EURUSD", "GBPUSD"}
    assert positions["EURUSD"].side == PositionSide.LONG
    assert positions["GBPUSD"].side == PositionSide.SHORT
