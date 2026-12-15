from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

# Same risk philosophy ported from AutoTrading: take_profit_margin_pct is the
# one adjustable knob, stop_loss_margin_pct is always derived as half of it —
# this ratio is a safety invariant, not something a config edit should be
# able to flip. The concrete value is NOT ported from crypto (0.24): forex
# majors move far less per hour than crypto, so it gets recalibrated with a
# forex-specific backtest instead of assumed.
TAKE_PROFIT_TO_STOP_LOSS_RATIO = 2
MAX_POSITION_SIZE_PCT_CEILING = 0.25
MAX_TAKE_PROFIT_MARGIN_PCT_CEILING = 1.0
# Capital.com's own margin factor for EUR/USD implies ~30x; this hardcoded
# ceiling is independent of whatever the YAML says, same pattern as
# AutoTrading's MAX_LEVERAGE_CEILING.
MAX_LEVERAGE_CEILING = 30


def assert_leverage_safe(leverage: int, ceiling: int = MAX_LEVERAGE_CEILING) -> None:
    if leverage < 1 or leverage > ceiling:
        raise ValueError(
            f"Leverage {leverage}x is outside the allowed range [1, {ceiling}]x. "
            "This ceiling is hardcoded as a safety invariant, not configurable."
        )


def assert_position_size_safe(
    position_size_pct: float, ceiling: float = MAX_POSITION_SIZE_PCT_CEILING
) -> None:
    if position_size_pct <= 0 or position_size_pct > ceiling:
        raise ValueError(
            f"position_size_pct {position_size_pct} is outside the allowed range "
            f"(0, {ceiling}]. This ceiling is hardcoded as a safety invariant, "
            "not configurable."
        )


def assert_take_profit_margin_safe(
    take_profit_margin_pct: float, ceiling: float = MAX_TAKE_PROFIT_MARGIN_PCT_CEILING
) -> None:
    if take_profit_margin_pct <= 0 or take_profit_margin_pct > ceiling:
        raise ValueError(
            f"take_profit_margin_pct {take_profit_margin_pct} is outside the allowed "
            f"range (0, {ceiling}]. This ceiling is hardcoded as a safety invariant, "
            "not configurable."
        )


@dataclass
class RiskParameters:
    """Risk parameters for position sizing and exits.

    take_profit_margin_pct/stop_loss_margin_pct are fractions of the real
    margin at risk (pre-leverage capital), exactly like AutoTrading's
    engine/risk.py — the real price distance needed is this divided by
    leverage, computed in engine/risk.py.

    spread_cost_pct approximates Capital.com's bid/ask spread (the real
    forex trading cost, there's no separate maker/taker fee like Binance)
    as a flat fraction of notional on both entry and exit. This is a
    phase-1 simplification — the backtester already uses the bid/ask
    midpoint as its price series, so this is on top of that — a real
    per-pair spread-in-pips model can replace it once live/demo data shows
    it matters.
    """

    position_size_pct: float
    take_profit_margin_pct: float
    max_concurrent_positions: int
    spread_cost_pct: float

    @property
    def stop_loss_margin_pct(self) -> float:
        return self.take_profit_margin_pct / TAKE_PROFIT_TO_STOP_LOSS_RATIO


@dataclass
class UniverseConfig:
    # Capital.com "epic" codes (e.g. "EURUSD"), confirmed via GET
    # /api/v1/markets?searchTerm=... — not guessed/hardcoded from memory.
    epics: list[str]
    strategy: str


@dataclass
class DateRange:
    start: str
    end: str


@dataclass
class OutputConfig:
    dir: str
    save_csv: bool


DEFAULT_LIVE_LOOKBACK_CANDLES = 300


@dataclass
class DecisionConfig:
    """Tuning for the live decision engine (`forextrading decide`/`trade`).
    Always present with safe defaults, like AutoTrading's DecisionConfig.
    """

    live_lookback_candles: int


@dataclass
class AppConfig:
    resolution: str
    date_range: DateRange
    initial_capital: float
    universe: UniverseConfig
    strategy_params: dict[str, dict[str, Any]]
    risk: RiskParameters
    leverage: int
    output: OutputConfig
    decision: DecisionConfig

    @property
    def all_epics(self) -> list[str]:
        return list(self.universe.epics)


def load_config(path: str | Path) -> AppConfig:
    load_dotenv()
    raw = yaml.safe_load(Path(path).read_text())

    universe = raw["universe"]
    risk = raw["risk"]
    output = raw["output"]
    date_range = raw["date_range"]
    decision_raw = raw.get("decision") or {}

    return AppConfig(
        resolution=raw["resolution"],
        date_range=DateRange(start=date_range["start"], end=date_range["end"]),
        initial_capital=float(raw["initial_capital"]),
        universe=UniverseConfig(
            epics=list(universe["epics"]),
            strategy=universe["strategy"],
        ),
        strategy_params=dict(raw["strategy_params"]),
        risk=RiskParameters(
            position_size_pct=float(risk["position_size_pct"]),
            take_profit_margin_pct=float(risk["take_profit_margin_pct"]),
            max_concurrent_positions=int(risk["max_concurrent_positions"]),
            spread_cost_pct=float(risk["spread_cost_pct"]),
        ),
        leverage=int(raw.get("leverage", 1)),
        output=OutputConfig(dir=output["dir"], save_csv=bool(output["save_csv"])),
        decision=DecisionConfig(
            live_lookback_candles=int(
                decision_raw.get("live_lookback_candles", DEFAULT_LIVE_LOOKBACK_CANDLES)
            ),
        ),
    )
