from __future__ import annotations

import requests

OANDA_PRACTICE_BASE_URL = "https://api-fxpractice.oanda.com"

# OANDA v20 caps candles per request — same role as AutoTrading's
# MAX_CANDLES_PER_CALL for Binance, different number.
MAX_CANDLES_PER_CALL = 5000


class OandaClient:
    """Thin wrapper over OANDA's v20 REST practice API. Deliberately not a
    third-party OANDA library — the v20 REST surface this project needs
    (candles now, orders/positions/account later) is small enough that a
    direct `requests` wrapper is easier to reason about and keep in sync
    with the official docs than depending on an external package.
    """

    def __init__(
        self,
        api_token: str,
        account_id: str | None = None,
        base_url: str = OANDA_PRACTICE_BASE_URL,
    ):
        self.account_id = account_id
        self.base_url = base_url
        self._session = requests.Session()
        self._session.headers.update(
            {
                "Authorization": f"Bearer {api_token}",
                "Content-Type": "application/json",
            }
        )

    def get_candles(self, instrument: str, params: dict) -> list[dict]:
        url = f"{self.base_url}/v3/instruments/{instrument}/candles"
        response = self._session.get(url, params=params, timeout=30)
        response.raise_for_status()
        return response.json()["candles"]


def make_client(api_token: str, account_id: str | None = None) -> OandaClient:
    return OandaClient(api_token, account_id)
