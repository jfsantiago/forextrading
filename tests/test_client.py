from unittest.mock import MagicMock, patch

from forextrading.execution.client import OandaClient


def test_get_candles_calls_expected_url_and_returns_candles():
    client = OandaClient("fake-token")

    fake_response = MagicMock()
    fake_response.json.return_value = {"candles": [{"time": "2024-01-01T00:00:00Z"}]}
    fake_response.raise_for_status.return_value = None

    with patch.object(client._session, "get", return_value=fake_response) as mock_get:
        candles = client.get_candles("EUR_USD", {"granularity": "H1"})

    assert candles == [{"time": "2024-01-01T00:00:00Z"}]
    mock_get.assert_called_once()
    url_arg = mock_get.call_args[0][0]
    assert url_arg.endswith("/v3/instruments/EUR_USD/candles")
    assert mock_get.call_args[1]["params"] == {"granularity": "H1"}


def test_session_sends_bearer_token():
    client = OandaClient("my-secret-token")
    assert client._session.headers["Authorization"] == "Bearer my-secret-token"
