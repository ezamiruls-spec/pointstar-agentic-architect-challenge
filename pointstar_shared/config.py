"""Load validated settings without modifying the process environment."""

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import dotenv_values


class ConfigurationError(ValueError):
    """An invalid or incomplete application configuration."""


@dataclass(frozen=True)
class Settings:
    provider: str = "mock"
    log_level: str = "INFO"
    gemini_model: str = ""
    gemini_api_key: str = field(default="", repr=False)


def load_settings(env_file: str | Path = ".env") -> Settings:
    """Read an optional dotenv file, with process environment taking precedence."""
    values = {**dotenv_values(env_file), **os.environ}

    def read(name: str, default: str = "") -> str:
        return (values.get(name, default) or "").strip()

    settings = Settings(
        provider=read("POINTSTAR_PROVIDER", "mock").lower(),
        log_level=read("POINTSTAR_LOG_LEVEL", "INFO").upper(),
        gemini_model=read("GEMINI_MODEL"),
        gemini_api_key=read("GEMINI_API_KEY"),
    )
    if settings.provider not in {"mock", "gemini"}:
        raise ConfigurationError("POINTSTAR_PROVIDER must be mock or gemini.")
    if settings.log_level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
        raise ConfigurationError("POINTSTAR_LOG_LEVEL is invalid.")
    if settings.provider == "gemini" and not (
        settings.gemini_api_key and settings.gemini_model
    ):
        raise ConfigurationError("Gemini mode requires GEMINI_API_KEY and GEMINI_MODEL.")
    return settings
