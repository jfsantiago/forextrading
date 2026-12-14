import pandas as pd

from forextrading.data.cache import get_cached_candles


def make_df():
    index = pd.date_range("2024-01-01", periods=2, freq="h", tz="UTC", name="datetime")
    return pd.DataFrame({"close": [1.1, 1.2]}, index=index)


def test_cache_miss_calls_fetch_fn_and_writes_file(tmp_path):
    calls = []

    def fetch_fn():
        calls.append(1)
        return make_df()

    df = get_cached_candles(tmp_path, "EUR_USD", "H1", "2024-01-01T00:00:00Z", "2024-01-02T00:00:00Z", fetch_fn)

    assert len(calls) == 1
    assert len(df) == 2
    assert any(tmp_path.iterdir())


def test_cache_hit_skips_fetch_fn(tmp_path):
    calls = []

    def fetch_fn():
        calls.append(1)
        return make_df()

    get_cached_candles(tmp_path, "EUR_USD", "H1", "2024-01-01T00:00:00Z", "2024-01-02T00:00:00Z", fetch_fn)
    get_cached_candles(tmp_path, "EUR_USD", "H1", "2024-01-01T00:00:00Z", "2024-01-02T00:00:00Z", fetch_fn)

    assert len(calls) == 1
