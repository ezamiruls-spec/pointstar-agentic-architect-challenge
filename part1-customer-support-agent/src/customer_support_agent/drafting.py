"""Compose replies from fixed templates and verbatim approved evidence."""

import logging

from pointstar_shared.providers import ProviderError, TextProvider

from .knowledge import Evidence
from .models import Category


_LOG = logging.getLogger(__name__)
_GREETINGS = {"direct": "Hello,", "warm": "Hello, and thank you for reaching out."}
FALLBACK = (
    "I couldn't verify an answer in our support knowledge base. "
    "Please contact a human support agent for help with your request."
)


class ResponseDrafter:
    """Let the provider select a greeting while application code owns all claims."""

    def __init__(self, provider: TextProvider) -> None:
        self._provider = provider

    def draft(self, evidence: Evidence, category: Category, processing_id: str) -> str:
        try:
            style = self._provider.generate(
                f"Choose a customer support greeting style for {category.value}. "
                "Return exactly one label: direct or warm."
            ).strip().lower()
        except ProviderError:
            _LOG.warning("processing_id=%s event=provider_error", processing_id)
            style = "direct"
        greeting = _GREETINGS.get(style, _GREETINGS["direct"])
        return f"{greeting}\n\n{evidence.answer}"
