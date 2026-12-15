from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from forextrading.config import (
    AppConfig,
    assert_leverage_safe,
    assert_position_size_safe,
    assert_take_profit_margin_safe,
    load_config,
)
from forextrading.data.cache import get_cached_candles
from forextrading.data.candles import fetch_candles_range
from forextrading.decision.engine import OrderAction, decide_trade_action
from forextrading.decision.market import get_latest_signal
from forextrading.engine.backtester import run_backtest
from forextrading.execution.client import make_client
from forextrading.execution.orders import calculate_position_size, close_position, open_long, open_short, round_size
from forextrading.execution.positions import get_position_state
from forextrading.reporting.report import report
from forextrading.secrets import load_secrets
from forextrading.strategies import STRATEGY_REGISTRY
from forextrading.utils.timeutils import parse_date_to_capital_format

logger = logging.getLogger(__name__)


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="forextrading")
    subparsers = parser.add_subparsers(dest="command", required=True)

    backtest_parser = subparsers.add_parser("backtest", help="Run a historical backtest")
    backtest_parser.add_argument("--config", required=True, help="Path to a YAML config file")
    backtest_parser.add_argument("--start", help="Override date_range.start (YYYY-MM-DD)")
    backtest_parser.add_argument("--end", help="Override date_range.end (YYYY-MM-DD)")
    backtest_parser.add_argument("--output", help="Override output.dir")

    decide_parser = subparsers.add_parser("decide", help="Print the live technical signal per epic (read-only)")
    decide_parser.add_argument("--config", required=True, help="Path to a YAML config file")

    trade_parser = subparsers.add_parser("trade", help="Evaluate and optionally execute demo trades")
    trade_parser.add_argument("--config", required=True, help="Path to a YAML config file")
    trade_parser.add_argument("--epic", help="Restrict to a single epic (default: all configured epics)")
    trade_parser.add_argument("--confirm", action="store_true", help="Actually place/close orders; default is preview only")

    return parser


def _load_client_and_config(args: argparse.Namespace) -> tuple[AppConfig, object] | int:
    config = load_config(args.config)
    try:
        secrets = load_secrets()
    except RuntimeError as exc:
        print(f"Error: {exc}")
        return 1
    client = make_client(secrets.capital_api_key, secrets.capital_identifier, secrets.capital_password)
    return config, client


def run_decide_command(args: argparse.Namespace) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    loaded = _load_client_and_config(args)
    if isinstance(loaded, int):
        return loaded
    config, client = loaded

    strategy_name = config.universe.strategy
    params = config.strategy_params[strategy_name]

    print("=== Decide (read-only) ===")
    for epic in config.all_epics:
        technical_signal, _ = get_latest_signal(
            client, epic, config.resolution, strategy_name, params, config.decision.live_lookback_candles
        )
        print(f"{epic}: {technical_signal.value.upper()}")

    return 0


def run_trade_command(args: argparse.Namespace) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    loaded = _load_client_and_config(args)
    if isinstance(loaded, int):
        return loaded
    config, client = loaded

    strategy_name = config.universe.strategy
    params = config.strategy_params[strategy_name]
    epics = [args.epic] if args.epic else config.all_epics

    decisions = []
    candles_by_epic = {}
    positions_by_epic = {}

    for epic in epics:
        technical_signal, df = get_latest_signal(
            client, epic, config.resolution, strategy_name, params, config.decision.live_lookback_candles
        )
        candles_by_epic[epic] = df
        position = get_position_state(client, epic)
        positions_by_epic[epic] = position
        decisions.append(decide_trade_action(epic, technical_signal, position.side))

    print("=== Trade preview ===")
    for decision in decisions:
        print(
            f"{decision.epic}: signal={decision.technical_signal.value.upper()} "
            f"position={decision.position_side.value} action={decision.order_action.value} "
            f"({decision.reason})"
        )

    if not args.confirm:
        print("\n(Preview only — pass --confirm to actually place/close orders.)")
        return 0

    try:
        assert_leverage_safe(config.leverage)
        assert_position_size_safe(config.risk.position_size_pct)
        assert_take_profit_margin_safe(config.risk.take_profit_margin_pct)
    except ValueError as exc:
        print(f"Error: {exc}")
        return 1

    accounts = client.get_accounts()["accounts"]
    account = next((a for a in accounts if a.get("preferred")), accounts[0])
    equity = float(account["balance"]["balance"])

    print("\n=== Executing ===")
    for decision in decisions:
        if decision.order_action == OrderAction.NONE:
            print(f"{decision.epic}: no action")
            continue

        try:
            if decision.order_action in (OrderAction.OPEN_LONG, OrderAction.OPEN_SHORT):
                df = candles_by_epic[decision.epic]
                entry_price = float(df["close"].iloc[-1])
                dealing_rules = client.get_market_details(decision.epic)["dealingRules"]
                raw_size = calculate_position_size(equity, entry_price, config.leverage, config.risk)
                size = round_size(raw_size, dealing_rules)
                if size <= 0.0:
                    print(f"{decision.epic}: SKIPPED — position size rounds to 0 (equity too small for min deal size)")
                    continue
                if decision.order_action == OrderAction.OPEN_LONG:
                    result = open_long(client, decision.epic, size, entry_price, config.risk, config.leverage)
                else:
                    result = open_short(client, decision.epic, size, entry_price, config.risk, config.leverage)
            else:  # CLOSE_LONG or CLOSE_SHORT
                position = positions_by_epic[decision.epic]
                result = close_position(client, decision.epic, position.deal_id)
        except Exception as exc:
            print(f"{decision.epic}: ORDER FAILED — {exc}")
            continue

        if result.action == "close":
            pnl = f"{result.realized_pnl:+.2f}" if result.realized_pnl is not None else "?"
            print(f"{decision.epic}: CLOSED @ {result.filled_price} (PnL {pnl})")
        else:
            print(f"{decision.epic}: {result.action.upper()} size={result.filled_size} @ {result.filled_price}")

    return 0


def run_backtest_command(args: argparse.Namespace) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    config: AppConfig = load_config(args.config)
    start = args.start or config.date_range.start
    end = args.end or config.date_range.end
    output_dir = Path(args.output or config.output.dir)

    since = parse_date_to_capital_format(start)
    until = parse_date_to_capital_format(end)
    if since >= until:
        print(f"Error: start date {start} must be before end date {end}.")
        return 1

    try:
        secrets = load_secrets()
    except RuntimeError as exc:
        print(f"Error: {exc}")
        return 1

    client = make_client(secrets.capital_api_key, secrets.capital_identifier, secrets.capital_password)
    cache_dir = Path("data")

    epic_data = {}
    signals = {}

    strategy_name = config.universe.strategy
    strategy = STRATEGY_REGISTRY[strategy_name]()
    params = config.strategy_params[strategy_name]

    for epic in config.all_epics:
        df = get_cached_candles(
            cache_dir,
            epic,
            config.resolution,
            since,
            until,
            fetch_fn=lambda e=epic: fetch_candles_range(client, e, config.resolution, since, until),
        )
        epic_data[epic] = df
        signals[epic] = strategy.generate_signals(df, params)

    portfolio = run_backtest(
        epic_data, signals, config.initial_capital, config.risk, config.leverage
    )
    report(portfolio, config.initial_capital, output_dir, config.output.save_csv)

    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.command == "backtest":
        return run_backtest_command(args)
    if args.command == "decide":
        return run_decide_command(args)
    if args.command == "trade":
        return run_trade_command(args)

    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
