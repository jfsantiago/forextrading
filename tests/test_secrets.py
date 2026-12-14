import pytest

from forextrading.secrets import load_secrets


def test_missing_oanda_token_raises(monkeypatch, tmp_path):
    monkeypatch.delenv("OANDA_API_TOKEN", raising=False)
    monkeypatch.chdir(tmp_path)  # no .env file to pick up here

    with pytest.raises(RuntimeError):
        load_secrets()


def test_loads_token_and_optional_fields(monkeypatch, tmp_path):
    monkeypatch.setenv("OANDA_API_TOKEN", "fake-token")
    monkeypatch.setenv("OANDA_ACCOUNT_ID", "101-001-1234567-001")
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    monkeypatch.chdir(tmp_path)

    secrets = load_secrets()

    assert secrets.oanda_api_token == "fake-token"
    assert secrets.oanda_account_id == "101-001-1234567-001"
    assert secrets.telegram_bot_token is None
    assert secrets.telegram_chat_id is None
