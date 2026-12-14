from datetime import datetime, timezone

from forextrading.utils.timeutils import (
    format_naive,
    parse_date_to_capital_format,
    parse_naive,
    parse_utc,
)


def test_parse_date_to_capital_format():
    assert parse_date_to_capital_format("2024-01-01") == "2024-01-01T00:00:00"


def test_parse_naive_and_format_naive_roundtrip():
    dt = parse_naive("2024-01-01T12:30:00")
    assert dt == datetime(2024, 1, 1, 12, 30, 0)
    assert format_naive(dt) == "2024-01-01T12:30:00"


def test_parse_utc_tags_utc_timezone():
    dt = parse_utc("2024-01-01T12:30:00")
    assert dt == datetime(2024, 1, 1, 12, 30, 0, tzinfo=timezone.utc)
