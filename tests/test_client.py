from unittest.mock import MagicMock, patch

from forextrading.execution.client import CapitalClient


def make_login_response(cst="cst-token", security_token="sec-token", status_code=200):
    response = MagicMock()
    response.status_code = status_code
    response.headers = {"CST": cst, "X-SECURITY-TOKEN": security_token}
    response.raise_for_status.return_value = None
    return response


def test_get_prices_logs_in_first_then_calls_endpoint():
    client = CapitalClient("fake-key", "user@example.com", "fake-password")

    login_response = make_login_response()
    prices_response = MagicMock()
    prices_response.status_code = 200
    prices_response.raise_for_status.return_value = None
    prices_response.json.return_value = {"prices": [{"snapshotTime": "2024-01-01T00:00:00"}]}

    with patch.object(client._session, "post", return_value=login_response) as mock_post, \
         patch.object(client._session, "get", return_value=prices_response) as mock_get:
        result = client.get_prices("EURUSD", {"resolution": "HOUR"})

    assert result == {"prices": [{"snapshotTime": "2024-01-01T00:00:00"}]}
    mock_post.assert_called_once()
    assert mock_post.call_args[1]["headers"]["X-CAP-API-KEY"] == "fake-key"
    assert mock_post.call_args[1]["json"] == {
        "identifier": "user@example.com",
        "password": "fake-password",
        "encryptedPassword": False,
    }

    get_url = mock_get.call_args[0][0]
    assert get_url.endswith("/api/v1/prices/EURUSD")
    assert mock_get.call_args[1]["headers"]["CST"] == "cst-token"
    assert mock_get.call_args[1]["headers"]["X-SECURITY-TOKEN"] == "sec-token"


def test_get_prices_relogs_in_on_401():
    client = CapitalClient("fake-key", "user@example.com", "fake-password")

    login_response = make_login_response()
    unauthorized_response = MagicMock()
    unauthorized_response.status_code = 401
    ok_response = MagicMock()
    ok_response.status_code = 200
    ok_response.raise_for_status.return_value = None
    ok_response.json.return_value = {"prices": []}

    with patch.object(client._session, "post", return_value=login_response) as mock_post, \
         patch.object(client._session, "get", side_effect=[unauthorized_response, ok_response]) as mock_get:
        result = client.get_prices("EURUSD", {"resolution": "HOUR"})

    assert result == {"prices": []}
    assert mock_post.call_count == 2  # initial login + re-login after 401
    assert mock_get.call_count == 2
