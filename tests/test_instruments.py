import pytest

from forextrading.instruments import granularity_to_seconds, pip_size


def test_pip_size_jpy_pairs():
    assert pip_size("USD_JPY") == 0.01
    assert pip_size("EUR_JPY") == 0.01


def test_pip_size_non_jpy_pairs():
    assert pip_size("EUR_USD") == 0.0001
    assert pip_size("GBP_USD") == 0.0001


def test_granularity_to_seconds():
    assert granularity_to_seconds("H1") == 3600
    assert granularity_to_seconds("M15") == 900
    assert granularity_to_seconds("D") == 86400


def test_granularity_to_seconds_rejects_unknown():
    with pytest.raises(ValueError):
        granularity_to_seconds("W")
