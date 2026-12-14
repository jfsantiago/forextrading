from forextrading.decision.engine import OrderAction, PositionSide, decide_trade_action
from forextrading.strategies.base import Signal


def test_hold_is_always_no_action():
    decision = decide_trade_action("EURUSD", Signal.HOLD, PositionSide.FLAT)
    assert decision.order_action == OrderAction.NONE


def test_buy_while_flat_opens_long():
    decision = decide_trade_action("EURUSD", Signal.BUY, PositionSide.FLAT)
    assert decision.order_action == OrderAction.OPEN_LONG


def test_buy_while_long_is_no_action():
    decision = decide_trade_action("EURUSD", Signal.BUY, PositionSide.LONG)
    assert decision.order_action == OrderAction.NONE


def test_buy_while_short_closes_short():
    decision = decide_trade_action("EURUSD", Signal.BUY, PositionSide.SHORT)
    assert decision.order_action == OrderAction.CLOSE_SHORT


def test_sell_while_flat_opens_short():
    decision = decide_trade_action("EURUSD", Signal.SELL, PositionSide.FLAT)
    assert decision.order_action == OrderAction.OPEN_SHORT


def test_sell_while_short_is_no_action():
    decision = decide_trade_action("EURUSD", Signal.SELL, PositionSide.SHORT)
    assert decision.order_action == OrderAction.NONE


def test_sell_while_long_closes_long():
    decision = decide_trade_action("EURUSD", Signal.SELL, PositionSide.LONG)
    assert decision.order_action == OrderAction.CLOSE_LONG
