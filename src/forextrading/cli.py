from __future__ import annotations

import argparse
import logging
import sys
from datetime import datetime, timezone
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
from forextrading.scheduling import ensure_bot_state_row, fetch_bot_state, is_due, mark_run_completed
from forextrading.secrets import Secrets, load_secrets
from forextrading.strategies import STRATEGY_REGISTRY
from forextrading.telegram_bot import notify, require_telegram_secrets
from forextrading.telegram_bot import run as run_telegram_bot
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

    scheduled_parser = subparsers.add_parser(
        "scheduled-run", help="Kill-switch/due-check wrapper around `trade --confirm`, for the VPS timer"
    )
    scheduled_parser.add_argument("--config", required=True, help="Path to a YAML config file")
    scheduled_parser.add_argument(
        "--dry-run", action="store_true", help="Bypass kill switch/due-check, preview only, no state written"
    )

    telegram_parser = subparsers.add_parser("telegram-bot", help="Run the Telegram control bot (long polling)")
    telegram_parser.add_argument("--config", required=True, help="Path to a YAML config file")

    return parser


def _load_client_and_config(args: argparse.Namespace) -> tuple[AppConfig, Secrets, object] | int:
    config = load_config(args.config)
    try:
        secrets = load_secrets()
    except RuntimeError as exc:
        print(f"Error: {exc}")
        return 1
    client = make_client(secrets.capital_api_key, secrets.capital_identifier, secrets.capital_password)
    return config, secrets, client


def run_decide_command(args: argparse.Namespace) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    loaded = _load_client_and_config(args)
    if isinstance(loaded, int):
        return loaded
    config, _secrets, client = loaded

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
    config, secrets, client = loaded

    # Telegram-adjustable overrides (/set_leverage, /set_risk, /set_take_profit) —
    # NULL in fx_bot_state means "no override", keeping today's YAML/env
    # behavior. Applied here (not inside load_config) so config.py stays
    # free of any Supabase/secrets knowledge, same separation as AutoTrading.
    if secrets.supabase_db_url:
        ensure_bot_state_row(secrets)
        state = fetch_bot_state(secrets)
        if state.leverage is not None:
            config.leverage = state.leverage
        if state.position_size_pct is not None:
            config.risk.position_size_pct = state.position_size_pct
        if state.take_profit_margin_pct is not None:
            config.risk.take_profit_margin_pct = state.take_profit_margin_pct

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
    notify_lines = []
    failed_epics: list[tuple[str, str]] = []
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
            failed_epics.append((decision.epic, str(exc)))
            continue

        if result.action == "close":
            pnl = f"{result.realized_pnl:+.2f}" if result.realized_pnl is not None else "?"
            print(f"{decision.epic}: CLOSED @ {result.filled_price} (PnL {pnl})")
            notify_lines.append(f"{decision.epic}: CLOSE @ {result.filled_price} (PnL {pnl})")
        else:
            print(f"{decision.epic}: {result.action.upper()} size={result.filled_size} @ {result.filled_price}")
            notify_lines.append(
                f"{decision.epic}: {result.action.upper()} @ {result.filled_price}"
            )

    for epic, error in failed_epics:
        notify_lines.append(f"{epic}: FALLÓ ({error})")

    if notify_lines:
        notify(secrets, "Revisión del bot:\n" + "\n".join(notify_lines))
    else:
        notify(secrets, "Revisión del bot: sin operaciones nuevas.")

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


def run_scheduled_command(args: argparse.Namespace) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    try:
        secrets = load_secrets()
    except RuntimeError as exc:
        print(f"Error: {exc}")
        return 1

    if args.dry_run:
        print("DRY RUN: bypassing kill switch / due-check. No orders placed; state not updated.")
        args.confirm = False
        args.epic = None
        return run_trade_command(args)

    ensure_bot_state_row(secrets)
    state = fetch_bot_state(secrets)

    if not state.bot_enabled:
        print("Bot disabled (fx_bot_state.bot_enabled = false) — skipping, no API calls made.")
        return 0

    now = datetime.now(timezone.utc)
    if not is_due(state, now):
        print(
            f"Not due yet (last run {state.last_run_at}, interval "
            f"{state.run_interval_minutes}m) — skipping."
        )
        return 0

    args.confirm = True
    args.epic = None
    exit_code = run_trade_command(args)
    if exit_code == 0:
        mark_run_completed(secrets, now)
    return exit_code


def run_telegram_bot_command(args: argparse.Namespace) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    config: AppConfig = load_config(args.config)
    try:
        secrets = load_secrets()
        require_telegram_secrets(secrets)
    except RuntimeError as exc:
        print(f"Error: {exc}")
        return 1

    client = make_client(secrets.capital_api_key, secrets.capital_identifier, secrets.capital_password)
    run_telegram_bot(config, secrets, client)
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
    if args.command == "scheduled-run":
        return run_scheduled_command(args)
    if args.command == "telegram-bot":
        return run_telegram_bot_command(args)

    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
