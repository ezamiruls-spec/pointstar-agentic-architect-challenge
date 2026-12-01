"""Logging setup for application entry points."""

import logging

from .config import Settings


def configure_logging(settings: Settings) -> None:
    """Set a baseline format while respecting existing host handlers."""
    logging.basicConfig(
        level=settings.log_level,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
