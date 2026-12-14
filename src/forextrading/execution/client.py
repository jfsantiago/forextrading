from __future__ import annotations

import requests

DEMO_BASE_URL = "https://demo-api-capital.backend-capital.com"
LIVE_BASE_URL = "https://api-capital.backend-capital.com"


class CapitalClient:
    """Thin wrapper over Capital.com's REST API. Deliberately not a
    third-party library — same reasoning as AutoTrading's ccxt wrapper:
    the handful of endpoints this project needs (session auth, historical
    prices, positions) is small enough to keep as a direct `requests`
    wrapper.

    Capital.com's session is token-based, not a single static bearer token
    (unlike OANDA/Binance): POST /api/v1/session returns CST and
    X-SECURITY-TOKEN headers that must be echoed back on every subsequent
    authenticated call, and expire after 10 minutes of inactivity.
    `_request` lazily logs in on first use and retries once on a 401 by
    re-logging in — a long-running backtest or scheduled run can easily
    span a 10-minute gap between calls.

    Opening/closing a position is NOT synchronous: POST /positions and
    DELETE /positions/{dealId} only return a `dealReference` for an
    order that may still be pending — the actual fill (or rejection) has
    to be read back via GET /confirms/{dealReference}. Confirmed live
    against the demo API that the position's real `dealId` (needed to
    close it later) is NOT the top-level `dealId` in that confirmation —
    it's `affectedDeals[0]["dealId"]` (the top-level one is the order's
    own id, which GET /positions later shows as `workingOrderId`).
    """

    def __init__(
        self,
        api_key: str,
        identifier: str,
        password: str,
        base_url: str = DEMO_BASE_URL,
    ):
        self.api_key = api_key
        self.identifier = identifier
        self.password = password
        self.base_url = base_url
        self._session = requests.Session()
        self._cst: str | None = None
        self._security_token: str | None = None

    def _login(self) -> None:
        response = self._session.post(
            f"{self.base_url}/api/v1/session",
            headers={"X-CAP-API-KEY": self.api_key, "Content-Type": "application/json"},
            json={
                "identifier": self.identifier,
                "password": self.password,
                "encryptedPassword": False,
            },
            timeout=20,
        )
        response.raise_for_status()
        self._cst = response.headers["CST"]
        self._security_token = response.headers["X-SECURITY-TOKEN"]

    def _auth_headers(self) -> dict:
        return {
            "X-CAP-API-KEY": self.api_key,
            "CST": self._cst,
            "X-SECURITY-TOKEN": self._security_token,
        }

    def _request(self, method: str, path: str, **kwargs) -> dict:
        if self._cst is None:
            self._login()

        url = f"{self.base_url}{path}"
        response = self._session.request(method, url, headers=self._auth_headers(), timeout=20, **kwargs)
        if response.status_code == 401:
            self._login()
            response = self._session.request(
                method, url, headers=self._auth_headers(), timeout=20, **kwargs
            )
        response.raise_for_status()
        return response.json() if response.content else {}

    def get_prices(self, epic: str, params: dict) -> dict:
        return self._request("GET", f"/api/v1/prices/{epic}", params=params)

    def get_market_details(self, epic: str) -> dict:
        return self._request("GET", f"/api/v1/markets/{epic}")

    def get_accounts(self) -> dict:
        return self._request("GET", "/api/v1/accounts")

    def get_positions(self) -> dict:
        return self._request("GET", "/api/v1/positions")

    def open_position(
        self,
        epic: str,
        direction: str,
        size: float,
        stop_level: float,
        profit_level: float,
    ) -> dict:
        body = {
            "epic": epic,
            "direction": direction,
            "size": size,
            "guaranteedStop": False,
            "trailingStop": False,
            "stopLevel": stop_level,
            "profitLevel": profit_level,
        }
        return self._request("POST", "/api/v1/positions", json=body)

    def close_position(self, deal_id: str) -> dict:
        return self._request("DELETE", f"/api/v1/positions/{deal_id}")

    def get_confirmation(self, deal_reference: str) -> dict:
        return self._request("GET", f"/api/v1/confirms/{deal_reference}")


def make_client(api_key: str, identifier: str, password: str) -> CapitalClient:
    return CapitalClient(api_key, identifier, password)
