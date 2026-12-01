"""Run the support workflow with an escalation gate before any drafting."""

import logging
import sqlite3
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime
from time import perf_counter

from .drafting import FALLBACK, ResponseDrafter
from .knowledge import KnowledgeBase
from .models import InvalidEmail, Result, Status, normalize_email
from .store import SupportStore
from .triage import classify


_LOG = logging.getLogger(__name__)


class SupportAgent:
    def __init__(
        self,
        store: SupportStore,
        knowledge: KnowledgeBase | Callable[[], KnowledgeBase],
        drafter: ResponseDrafter | Callable[[], ResponseDrafter],
    ) -> None:
        """Accept ready dependencies or factories deferred until a reply needs them."""
        self._store = store
        self._knowledge = knowledge
        self._drafter = drafter

    def process(self, data: object, *, received_at: datetime | None = None) -> Result:
        """Process one delivery, using the server clock unless a trusted time is supplied."""
        start = perf_counter()
        result = Result(Status.ERROR)
        try:
            email = normalize_email(data)
            reasons = self._store.record_and_triage(email, result.processing_id, received_at)
            if reasons is None:
                result = replace(result, status=Status.DUPLICATE)
            elif reasons:
                result = replace(result, status=Status.ESCALATED, escalation_reasons=reasons)
            else:
                category = classify(email)
                result = replace(result, category=category)
                knowledge = self._knowledge() if callable(self._knowledge) else self._knowledge
                evidence = knowledge.retrieve(email, category)
                if evidence:
                    drafter = self._drafter() if callable(self._drafter) else self._drafter
                    result = replace(
                        result, status=Status.DRAFTED,
                        draft=drafter.draft(evidence[0], category, result.processing_id),
                        sources=tuple(dict.fromkeys(item.source for item in evidence)),
                    )
                else:
                    result = replace(result, status=Status.FALLBACK, draft=FALLBACK)
        except InvalidEmail:
            result = replace(result, status=Status.INVALID)
            _LOG.warning("processing_id=%s event=invalid_email", result.processing_id)
        except (sqlite3.Error, ValueError) as error:
            _LOG.error(
                "processing_id=%s event=processing_error error_type=%s",
                result.processing_id, type(error).__name__,
            )
        finally:
            decision = {
                Status.ESCALATED: "escalated",
                Status.DRAFTED: "clear",
                Status.FALLBACK: "clear",
            }.get(result.status, "not_evaluated_or_unavailable")
            _LOG.info(
                "processing_id=%s status=%s classification=%s escalation=%s "
                "reasons=%s sources=%s duration_ms=%.2f",
                result.processing_id, result.status, result.category, decision,
                result.escalation_reasons, result.sources, (perf_counter() - start) * 1000,
            )
        return result
