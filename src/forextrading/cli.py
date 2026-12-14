from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from forextrading.config import AppConfig, load_config
from forextrading.data.cache import get_cached_candles
from forextrading.data.candles import fetch_candles_range
from forextrading.engine.backtester import run_backtest
from forextrading.execution.client import make_client
from forextrading.reporting.report import report
from forextrading.secrets import load_secrets
from forextrading.strategies import STRATEGY_REGISTRY
from forextrading.utils.timeutils import parse_date_to_rfc3339

logger = logging.getLogger(__name__)


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="forextrading")
    subparsers = parser.add_subparsers(dest="command", required=True)

    backtest_parser = subparsers.add_parser("backtest", help="Run a historical backtest")
    backtest_parser.add_argument("--config", required=True, help="Path to a YAML config file")
    backtest_parser.add_argument("--start", help="Override date_range.start (YYYY-MM-DD)")
    backtest_parser.add_argument("--end", help="Override date_range.end (YYYY-MM-DD)")
    backtest_parser.add_argument("--output", help="Override output.dir")

    return parser


def run_backtest_command(args: argparse.Namespace) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    config: AppConfig = load_config(args.config)
    start = args.start or config.date_range.start
    end = args.end or config.date_range.end
    output_dir = Path(args.output or config.output.dir)

    since = parse_date_to_rfc3339(start)
    until = parse_date_to_rfc3339(end)
    if since >= until:
        print(f"Error: start date {start} must be before end date {end}.")
        return 1

    try:
        secrets = load_secrets()
    except RuntimeError as exc:
        print(f"Error: {exc}")
        return 1

    client = make_client(secrets.oanda_api_token)
    cache_dir = Path("data")

    instrument_data = {}
    signals = {}

    strategy_name = config.universe.strategy
    strategy = STRATEGY_REGISTRY[strategy_name]()
    params = config.strategy_params[strategy_name]

    for instrument in config.all_instruments:
        df = get_cached_candles(
            cache_dir,
            instrument,
            config.granularity,
            since,
            until,
            fetch_fn=lambda i=instrument: fetch_candles_range(
                client, i, config.granularity, since, until
            ),
        )
        instrument_data[instrument] = df
        signals[instrument] = strategy.generate_signals(df, params)

    portfolio = run_backtest(
        instrument_data, signals, config.initial_capital, config.risk, config.leverage
    )
    report(portfolio, config.initial_capital, output_dir, config.output.save_csv)

    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.command == "backtest":
        return run_backtest_command(args)

    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
