from forextrading.config import (
    assert_leverage_safe,
    assert_position_size_safe,
    assert_take_profit_margin_safe,
    load_config,
)
import pytest

MINIMAL_CONFIG = """
resolution: "HOUR"
date_range:
  start: "2024-01-01"
  end: "2024-02-01"
initial_capital: 1000
universe:
  epics: ["EURUSD"]
  strategy: ma_rsi
strategy_params:
  ma_rsi: {fast_ma: 5, slow_ma: 10, rsi_period: 14, rsi_buy_max: 70, rsi_sell_min: 30}
risk:
  position_size_pct: 0.04
  take_profit_margin_pct: 0.10
  max_concurrent_positions: 5
  spread_cost_pct: 0.0001
leverage: 20
output:
  dir: "results"
  save_csv: true
"""


def test_minimal_config_loads(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text(MINIMAL_CONFIG)

    config = load_config(path)

    assert config.resolution == "HOUR"
    assert config.all_epics == ["EURUSD"]
    assert config.leverage == 20
    assert config.risk.position_size_pct == 0.04
    assert config.risk.take_profit_margin_pct == 0.10


def test_leverage_defaults_to_one_when_absent(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text(MINIMAL_CONFIG.replace("leverage: 20\n", ""))

    config = load_config(path)

    assert config.leverage == 1


def test_default_yaml_loads_end_to_end():
    config = load_config("configs/default.yaml")
    assert len(config.all_epics) > 0
    assert config.universe.strategy in config.strategy_params


def test_assert_position_size_safe_rejects_outside_ceiling():
    with pytest.raises(ValueError):
        assert_position_size_safe(0.30)
    assert_position_size_safe(0.10)  # does not raise


def test_assert_take_profit_margin_safe_rejects_outside_ceiling():
    with pytest.raises(ValueError):
        assert_take_profit_margin_safe(1.5)
    assert_take_profit_margin_safe(0.10)  # does not raise


def test_assert_leverage_safe_rejects_outside_ceiling():
    with pytest.raises(ValueError):
        assert_leverage_safe(31)
    with pytest.raises(ValueError):
        assert_leverage_safe(0)
    assert_leverage_safe(20)  # does not raise
