import pytest

from forextrading.secrets import load_secrets


def test_missing_credentials_raises(monkeypatch, tmp_path):
    # python-dotenv's load_dotenv() walks up from secrets.py's own
    # directory (not cwd) looking for a .env, so chdir alone doesn't stop
    # it from finding this project's real .env — stub it out instead.
    monkeypatch.setattr("forextrading.secrets.load_dotenv", lambda: None)
    monkeypatch.delenv("CAPITAL_API_KEY", raising=False)
    monkeypatch.delenv("CAPITAL_IDENTIFIER", raising=False)
    monkeypatch.delenv("CAPITAL_PASSWORD", raising=False)
    monkeypatch.chdir(tmp_path)

    with pytest.raises(RuntimeError):
        load_secrets()


def test_loads_credentials_and_optional_fields(monkeypatch, tmp_path):
    # Stub load_dotenv — same reasoning as the negative-path tests above:
    # it walks up from secrets.py's own directory, not cwd, so it would
    # otherwise find this project's real .env and repopulate the vars
    # just deleted below.
    monkeypatch.setattr("forextrading.secrets.load_dotenv", lambda: None)
    monkeypatch.setenv("CAPITAL_API_KEY", "fake-key")
    monkeypatch.setenv("CAPITAL_IDENTIFIER", "user@example.com")
    monkeypatch.setenv("CAPITAL_PASSWORD", "fake-password")
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    monkeypatch.delenv("SUPABASE_DB_URL", raising=False)
    monkeypatch.chdir(tmp_path)

    secrets = load_secrets()

    assert secrets.capital_api_key == "fake-key"
    assert secrets.capital_identifier == "user@example.com"
    assert secrets.capital_password == "fake-password"
    assert secrets.telegram_bot_token is None
    assert secrets.telegram_chat_id is None


def test_missing_just_password_raises(monkeypatch, tmp_path):
    monkeypatch.setattr("forextrading.secrets.load_dotenv", lambda: None)
    monkeypatch.setenv("CAPITAL_API_KEY", "fake-key")
    monkeypatch.setenv("CAPITAL_IDENTIFIER", "user@example.com")
    monkeypatch.delenv("CAPITAL_PASSWORD", raising=False)
    monkeypatch.chdir(tmp_path)

    with pytest.raises(RuntimeError):
        load_secrets()
