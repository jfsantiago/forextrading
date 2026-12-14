from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv


@dataclass
class Secrets:
    oanda_api_token: str
    oanda_account_id: str | None
    telegram_bot_token: str | None = None
    telegram_chat_id: int | None = None


def load_secrets() -> Secrets:
    """Load secrets from the environment (via a .env file if present).

    OANDA_API_TOKEN is required — even OANDA's historical-candles endpoint
    is authenticated, so there's no backtest without it. OANDA_ACCOUNT_ID is
    optional for now (only account-scoped endpoints need it, and those
    aren't built yet in phase 1).
    """
    load_dotenv()

    oanda_api_token = os.environ.get("OANDA_API_TOKEN")
    if not oanda_api_token:
        raise RuntimeError(
            "OANDA_API_TOKEN is not set. Copy .env.example to .env and fill it in "
            "(fxTrade practice account -> Manage API Access)."
        )

    return Secrets(
        oanda_api_token=oanda_api_token,
        oanda_account_id=os.environ.get("OANDA_ACCOUNT_ID") or None,
        telegram_bot_token=os.environ.get("TELEGRAM_BOT_TOKEN") or None,
        telegram_chat_id=_parse_int(os.environ.get("TELEGRAM_CHAT_ID")),
    )


def _parse_int(value: str | None) -> int | None:
    return int(value) if value else None
