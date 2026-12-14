from datetime import timezone

from forextrading.utils.timeutils import parse_date_to_rfc3339, parse_rfc3339


def test_parse_date_to_rfc3339():
    assert parse_date_to_rfc3339("2024-01-01") == "2024-01-01T00:00:00Z"


def test_parse_rfc3339_with_fractional_seconds():
    dt = parse_rfc3339("2024-01-01T12:30:00.123456789Z")
    assert dt.year == 2024
    assert dt.hour == 12
    assert dt.minute == 30
    assert dt.tzinfo == timezone.utc


def test_parse_rfc3339_without_fractional_seconds():
    dt = parse_rfc3339("2024-01-01T00:00:00Z")
    assert dt.hour == 0
    assert dt.tzinfo == timezone.utc
