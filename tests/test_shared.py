from types import SimpleNamespace

import pytest
from google import genai

from pointstar_shared.config import ConfigurationError, Settings, load_settings
from pointstar_shared.logging import configure_logging
from pointstar_shared.providers import ProviderError, create_provider


@pytest.fixture(autouse=True)
def isolate_environment(monkeypatch):
    for name in ("POINTSTAR_PROVIDER", "POINTSTAR_LOG_LEVEL", "GEMINI_API_KEY", "GEMINI_MODEL"):
        monkeypatch.delenv(name, raising=False)


def test_default_provider_is_offline(tmp_path, monkeypatch):
    def unexpected_client(**kwargs):
        pytest.fail("Mock mode must not initialize a Gemini client.")

    monkeypatch.setattr(genai, "Client", unexpected_client)
    settings = load_settings(tmp_path / "absent.env")
    assert create_provider(settings).generate("Hello") == "Mock provider response."


def test_file_settings_and_process_precedence(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("POINTSTAR_LOG_LEVEL=warning\n", encoding="utf-8")
    assert load_settings(env_file).log_level == "WARNING"
    monkeypatch.setenv("POINTSTAR_LOG_LEVEL", "debug")
    assert load_settings(env_file).log_level == "DEBUG"


@pytest.mark.parametrize(
    ("name", "value", "message"),
    [
        ("POINTSTAR_PROVIDER", "invalid", "POINTSTAR_PROVIDER"),
        ("POINTSTAR_PROVIDER", "gemini", "GEMINI_API_KEY and GEMINI_MODEL"),
        ("POINTSTAR_LOG_LEVEL", "invalid", "POINTSTAR_LOG_LEVEL"),
    ],
)
def test_invalid_configuration(tmp_path, monkeypatch, name, value, message):
    monkeypatch.setenv(name, value)
    with pytest.raises(ConfigurationError, match=message):
        load_settings(tmp_path / "absent.env")


def test_logging_configuration(monkeypatch):
    calls = []
    monkeypatch.setattr("logging.basicConfig", lambda **kwargs: calls.append(kwargs))
    configure_logging(Settings(log_level="WARNING"))
    assert calls[0]["level"] == "WARNING"


def test_gemini_adapter_uses_configured_model(monkeypatch):
    calls = []

    def generate_content(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(text="  Example answer  ")

    def make_client(*, api_key, http_options):
        assert api_key == "test-only"
        assert http_options["timeout"] == 30_000
        return SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))

    monkeypatch.setattr(genai, "Client", make_client)
    settings = Settings(provider="gemini", gemini_model="test-model", gemini_api_key="test-only")
    assert "test-only" not in repr(settings)
    assert create_provider(settings).generate("Example prompt") == "Example answer"
    assert calls == [{"model": "test-model", "contents": "Example prompt"}]


def test_gemini_adapter_rejects_empty_output(monkeypatch):
    models = SimpleNamespace(generate_content=lambda **kwargs: SimpleNamespace(text=None))
    monkeypatch.setattr(genai, "Client", lambda **kwargs: SimpleNamespace(models=models))
    settings = Settings(provider="gemini", gemini_model="test-model", gemini_api_key="test-only")
    with pytest.raises(ProviderError, match="no text"):
        create_provider(settings).generate("Example prompt")
