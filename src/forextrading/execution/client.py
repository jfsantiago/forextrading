from __future__ import annotations

import requests

DEMO_BASE_URL = "https://demo-api-capital.backend-capital.com"
LIVE_BASE_URL = "https://api-capital.backend-capital.com"


class CapitalClient:
    """Thin wrapper over Capital.com's REST API. Deliberately not a
    third-party library — same reasoning as AutoTrading's ccxt wrapper and
    this project's original OANDA client: the handful of endpoints this
    project needs (session auth, historical prices now; orders/positions
    later) is small enough to keep as a direct `requests` wrapper.

    Capital.com's session is token-based, not a single static bearer token
    (unlike OANDA/Binance): POST /api/v1/session returns CST and
    X-SECURITY-TOKEN headers that must be echoed back on every subsequent
    authenticated call, and expire after 10 minutes of inactivity. `_ensure_session`
    re-logs-in lazily on first use and `_request` retries once on a 401 by
    re-logging in — a long-running backtest or scheduled run can easily
    span a 10-minute gap between calls.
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

    def _get(self, path: str, params: dict) -> dict:
        if self._cst is None:
            self._login()

        response = self._session.get(
            f"{self.base_url}{path}", params=params, headers=self._auth_headers(), timeout=20
        )
        if response.status_code == 401:
            self._login()
            response = self._session.get(
                f"{self.base_url}{path}", params=params, headers=self._auth_headers(), timeout=20
            )
        response.raise_for_status()
        return response.json()

    def get_prices(self, epic: str, params: dict) -> dict:
        return self._get(f"/api/v1/prices/{epic}", params)


def make_client(api_key: str, identifier: str, password: str) -> CapitalClient:
    return CapitalClient(api_key, identifier, password)
