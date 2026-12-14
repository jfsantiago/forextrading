import pandas as pd
import pytest

from forextrading.indicators import pct_change_over, rsi, sma, volume_zscore


def test_sma_basic():
    series = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0])
    result = sma(series, 2)
    assert result.iloc[1] == 1.5
    assert result.iloc[4] == 4.5
    assert pd.isna(result.iloc[0])


def test_rsi_all_gains_is_100():
    series = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0, 6.0])
    result = rsi(series, 3)
    assert result.iloc[-1] == 100


def test_pct_change_over():
    series = pd.Series([100.0, 100.0, 100.0, 110.0])
    result = pct_change_over(series, 3)
    assert result.iloc[3] == pytest.approx(0.10)


def test_volume_zscore_flags_spike():
    volumes = pd.Series([1000.0] * 20 + [5000.0])
    result = volume_zscore(volumes, 20)
    assert result.iloc[-1] > 2.0


def test_volume_zscore_zero_variance_is_zero():
    volumes = pd.Series([1000.0] * 21)
    result = volume_zscore(volumes, 20)
    assert result.iloc[-1] == 0.0
