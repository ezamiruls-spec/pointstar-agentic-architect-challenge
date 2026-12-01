"""Inbound email validation and public workflow result types."""

import re
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Mapping
from uuid import uuid4


class Category(StrEnum):
    BILLING = "Billing"
    TECHNICAL = "Technical"
    FEEDBACK = "Feedback"


class Status(StrEnum):
    DRAFTED = "drafted"
    FALLBACK = "fallback"
    ESCALATED = "escalated"
    DUPLICATE = "duplicate"
    INVALID = "invalid"
    ERROR = "error"


class InvalidEmail(ValueError):
    """The input does not meet the inbound email contract."""


@dataclass(frozen=True)
class Email:
    message_id: str = field(repr=False)
    sender: str = field(repr=False)
    subject: str = field(repr=False)
    body: str = field(repr=False)


@dataclass(frozen=True)
class Result:
    status: Status
    processing_id: str = field(default_factory=lambda: uuid4().hex)
    category: Category | None = None
    escalation_reasons: tuple[str, ...] = ()
    draft: str | None = None
    sources: tuple[str, ...] = ()


_ADDRESS = re.compile(r"[^\s@<>]+@(?:[A-Za-z0-9-]+\.)+[A-Za-z0-9-]+")


def normalize_email(data: object) -> Email:
    """Validate the trusted inbound mapping and normalize plain text fields."""
    if not isinstance(data, Mapping):
        raise InvalidEmail("Expected a mapping.")

    def read(name: str, limit: int) -> str:
        value = data.get(name, "")
        if not isinstance(value, str) or len(value) > limit or "\x00" in value:
            raise InvalidEmail("Invalid email field.")
        return value.strip()

    message_id = read("message_id", 255)
    sender = read("sender", 254).casefold()
    subject = read("subject", 1000)
    body = read("body", 50_000).replace("\r\n", "\n").replace("\r", "\n")
    if not message_id or any(char.isspace() for char in message_id):
        raise InvalidEmail("A stable message ID is required.")
    if not _ADDRESS.fullmatch(sender) or not (subject or body):
        raise InvalidEmail("A sender and email content are required.")
    return Email(message_id, sender, subject, body)
