"""Small text generation interface with local and Gemini implementations."""

from typing import Protocol

from .config import ConfigurationError, Settings


class ProviderError(RuntimeError):
    """The provider failed to return usable text."""


class TextProvider(Protocol):
    def generate(self, prompt: str) -> str:
        """Return generated text for the given prompt."""
        ...


class MockProvider:
    """Return a deterministic fixture without making network requests."""

    def __init__(self, response: str = "Mock provider response.") -> None:
        self._response = response

    def generate(self, prompt: str) -> str:
        return self._response


class GeminiProvider:
    """Adapt the Google Gen AI SDK to the shared text generation interface."""

    def __init__(self, api_key: str, model: str) -> None:
        if not api_key.strip() or not model.strip():
            raise ConfigurationError("Gemini mode requires GEMINI_API_KEY and GEMINI_MODEL.")

        from google import genai

        self._client = genai.Client(
            api_key=api_key, http_options={"timeout": 30_000}
        )
        self._model = model

    def generate(self, prompt: str) -> str:
        try:
            response = self._client.models.generate_content(
                model=self._model, contents=prompt
            )
            text = (response.text or "").strip()
        except Exception:
            raise ProviderError("Gemini text generation failed.") from None
        if not text:
            raise ProviderError("Gemini returned no text.")
        return text

    def close(self) -> None:
        self._client.close()


def create_provider(settings: Settings) -> TextProvider:
    if settings.provider == "mock":
        return MockProvider()
    if settings.provider == "gemini":
        return GeminiProvider(settings.gemini_api_key, settings.gemini_model)
    raise ConfigurationError("POINTSTAR_PROVIDER must be mock or gemini.")
