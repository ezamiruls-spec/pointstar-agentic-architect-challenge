"""Deterministic escalation and classification rules."""

import re
from datetime import datetime, timedelta

from .models import Category, Email


CONTACT_WINDOW = timedelta(days=7)
_CRITICAL_PATTERNS = {
    "data_loss": (
        r"\b(data[\s-]+loss|lost (?:all )?(?:our |my |the )?(?:data|files|records|backups)|"
        r"(?:files|records|data|backups) "
        r"(?:is|are|was|were|has been|have been) (?:lost|deleted|missing|gone|wiped)|"
        r"(?:files|records|data|backups) (?:disappeared|vanished))\b"
    ),
    "service_outage": (
        r"\b(outages?|(?:service|system|platform|website|app) "
        r"(?:(?:is|was|went|has gone|has been) )?"
        r"(?:(?:completely|currently|still) )?(?:down|unavailable|offline)|"
        r"(?:no one|nobody) can access (?:the |our )?(?:service|system|platform|website|app))\b"
    ),
    "security_breach": (
        r"\b((?:security|data)[\s-]+breach(?:es)?|(?:accounts?|systems?) "
        r"(?:(?:was|were|is|are|has been|have been) )?(?:hacked|compromised)|"
        r"unauthori[sz]ed access|(?:data|credentials) "
        r"(?:(?:was|were|has been|have been) )?(?:leaked|stolen)|"
        r"stole (?:our |my |the )?credentials)\b"
    ),
}
_CATEGORY_PATTERNS = {
    Category.BILLING: (
        r"\b(refunds?|invoices?|billing|payments?|charges?|charged|receipts?|"
        r"subscriptions?|reimburse(?:ment|d)?|money back|chargebacks?)\b"
    ),
    Category.TECHNICAL: (
        r"\b(sign[\s-]?in|log[\s-]?in|password|account|errors?|bugs?|crashes?|"
        r"access|sync|technical|two[ -]factor|service status)\b"
    ),
    Category.FEEDBACK: r"\b(feedback|suggestions?|feature requests?|improvements?|praise)\b",
}


def escalation_reasons(email: Email, contact_count: int) -> tuple[str, ...]:
    """Flag critical mentions conservatively, including quoted or negated mentions."""
    fields = (" ".join(field.split()) for field in (email.subject, email.body))
    text = "\n".join(fields)
    reasons = [
        reason for reason, pattern in _CRITICAL_PATTERNS.items()
        if re.search(pattern, text, flags=re.IGNORECASE)
    ]
    if contact_count > 3:
        reasons.append("repeat_contact")
    return tuple(reasons)


def classify(email: Email) -> Category:
    """Use keyword matches with stable tie-breaking and a technical default."""
    text = f"{email.subject}\n{email.body}"
    scores = {
        category: len(set(re.findall(pattern, text.casefold())))
        for category, pattern in _CATEGORY_PATTERNS.items()
    }
    return max(scores, key=scores.__getitem__) if any(scores.values()) else Category.TECHNICAL


def window_start(received_at: datetime) -> datetime:
    """Return the inclusive lower bound of the rolling contact window."""
    return received_at - CONTACT_WINDOW
