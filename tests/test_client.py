from unittest.mock import MagicMock, patch

from forextrading.execution.client import CapitalClient


def make_login_response(cst="cst-token", security_token="sec-token"):
    response = MagicMock()
    response.status_code = 200
    response.headers = {"CST": cst, "X-SECURITY-TOKEN": security_token}
    response.raise_for_status.return_value = None
    return response


def make_json_response(payload, status_code=200):
    response = MagicMock()
    response.status_code = status_code
    response.raise_for_status.return_value = None
    response.json.return_value = payload
    return response


def test_get_prices_logs_in_first_then_calls_endpoint():
    client = CapitalClient("fake-key", "user@example.com", "fake-password")

    login_response = make_login_response()
    prices_response = make_json_response({"prices": [{"snapshotTime": "2024-01-01T00:00:00"}]})

    with patch.object(client._session, "post", return_value=login_response) as mock_post, \
         patch.object(client._session, "request", return_value=prices_response) as mock_request:
        result = client.get_prices("EURUSD", {"resolution": "HOUR"})

    assert result == {"prices": [{"snapshotTime": "2024-01-01T00:00:00"}]}
    mock_post.assert_called_once()
    assert mock_post.call_args[1]["headers"]["X-CAP-API-KEY"] == "fake-key"
    assert mock_post.call_args[1]["json"] == {
        "identifier": "user@example.com",
        "password": "fake-password",
        "encryptedPassword": False,
    }

    assert mock_request.call_args[0][0] == "GET"
    assert mock_request.call_args[0][1].endswith("/api/v1/prices/EURUSD")
    assert mock_request.call_args[1]["headers"]["CST"] == "cst-token"
    assert mock_request.call_args[1]["headers"]["X-SECURITY-TOKEN"] == "sec-token"


def test_get_prices_relogs_in_on_401():
    client = CapitalClient("fake-key", "user@example.com", "fake-password")

    login_response = make_login_response()
    unauthorized_response = MagicMock()
    unauthorized_response.status_code = 401
    ok_response = make_json_response({"prices": []})

    with patch.object(client._session, "post", return_value=login_response) as mock_post, \
         patch.object(client._session, "request", side_effect=[unauthorized_response, ok_response]) as mock_request:
        result = client.get_prices("EURUSD", {"resolution": "HOUR"})

    assert result == {"prices": []}
    assert mock_post.call_count == 2  # initial login + re-login after 401
    assert mock_request.call_count == 2


def test_open_position_sends_expected_body():
    client = CapitalClient("fake-key", "user@example.com", "fake-password")
    client._cst = "cst-token"
    client._security_token = "sec-token"

    response = make_json_response({"dealReference": "o_abc123"})
    with patch.object(client._session, "request", return_value=response) as mock_request:
        result = client.open_position("EURUSD", "BUY", 100, stop_level=1.07, profit_level=1.09)

    assert result == {"dealReference": "o_abc123"}
    assert mock_request.call_args[0][0] == "POST"
    assert mock_request.call_args[0][1].endswith("/api/v1/positions")
    assert mock_request.call_args[1]["json"] == {
        "epic": "EURUSD",
        "direction": "BUY",
        "size": 100,
        "guaranteedStop": False,
        "trailingStop": False,
        "stopLevel": 1.07,
        "profitLevel": 1.09,
    }


def test_close_position_calls_delete_with_deal_id():
    client = CapitalClient("fake-key", "user@example.com", "fake-password")
    client._cst = "cst-token"
    client._security_token = "sec-token"

    response = make_json_response({"dealReference": "p_abc123"})
    with patch.object(client._session, "request", return_value=response) as mock_request:
        result = client.close_position("deal-id-xyz")

    assert result == {"dealReference": "p_abc123"}
    assert mock_request.call_args[0][0] == "DELETE"
    assert mock_request.call_args[0][1].endswith("/api/v1/positions/deal-id-xyz")


def test_get_confirmation_and_get_positions_and_get_market_details():
    client = CapitalClient("fake-key", "user@example.com", "fake-password")
    client._cst = "cst-token"
    client._security_token = "sec-token"

    responses = {
        "/api/v1/confirms/o_abc123": {"status": "OPEN", "affectedDeals": [{"dealId": "d1"}]},
        "/api/v1/positions": {"positions": []},
        "/api/v1/markets/EURUSD": {"dealingRules": {"minDealSize": {"value": 100}}},
    }

    def fake_request(method, url, **kwargs):
        for path, payload in responses.items():
            if url.endswith(path):
                return make_json_response(payload)
        raise AssertionError(f"unexpected url {url}")

    with patch.object(client._session, "request", side_effect=fake_request):
        assert client.get_confirmation("o_abc123") == responses["/api/v1/confirms/o_abc123"]
        assert client.get_positions() == responses["/api/v1/positions"]
        assert client.get_market_details("EURUSD") == responses["/api/v1/markets/EURUSD"]
