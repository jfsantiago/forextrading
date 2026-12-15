from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv


@dataclass
class Secrets:
    capital_api_key: str
    capital_identifier: str
    capital_password: str
    telegram_bot_token: str | None = None
    telegram_chat_id: int | None = None
    supabase_db_url: str | None = None


def load_secrets() -> Secrets:
    """Load secrets from the environment (via a .env file if present).

    All three Capital.com fields are required — even historical candles are
    behind an authenticated session (POST /api/v1/session), so there's no
    backtest without them. capital_password is the custom API-key password
    set when generating the key under Settings -> API integrations, NOT the
    account login password.
    """
    load_dotenv()

    capital_api_key = os.environ.get("CAPITAL_API_KEY")
    capital_identifier = os.environ.get("CAPITAL_IDENTIFIER")
    capital_password = os.environ.get("CAPITAL_PASSWORD")
    if not capital_api_key or not capital_identifier or not capital_password:
        raise RuntimeError(
            "CAPITAL_API_KEY, CAPITAL_IDENTIFIER and CAPITAL_PASSWORD must all be set. "
            "Copy .env.example to .env and fill it in (Capital.com -> Settings -> "
            "API integrations -> Generate API key)."
        )

    return Secrets(
        capital_api_key=capital_api_key,
        capital_identifier=capital_identifier,
        capital_password=capital_password,
        telegram_bot_token=os.environ.get("TELEGRAM_BOT_TOKEN") or None,
        telegram_chat_id=_parse_int(os.environ.get("TELEGRAM_CHAT_ID")),
        supabase_db_url=os.environ.get("SUPABASE_DB_URL") or None,
    )


def _parse_int(value: str | None) -> int | None:
    return int(value) if value else None
