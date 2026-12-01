"""Load approved FAQ records and conservatively match complete questions."""

import re
from dataclasses import dataclass
from pathlib import Path

from .models import Category, Email


class KnowledgeError(ValueError):
    """An approved knowledge source could not be read or validated."""


@dataclass(frozen=True)
class Evidence:
    source: str
    answer: str


def normalize_question(text: str) -> str:
    """Normalize case, punctuation and whitespace while retaining all words."""
    return " ".join(re.findall(r"\w+", text.casefold()))


_RECORD = re.compile(
    r"^Category:[ \t]*(?P<category>[^\n]+)\n"
    r"(?P<questions>(?:Question:[^\n]+\n)+)"
    r"Answer:[ \t]*(?P<answer>.+?)"
    r"(?=^Category:|^#{1,6} |\Z)",
    re.MULTILINE | re.DOTALL,
)
_REFUND = re.compile(r"\b(refunds?|reimburse(?:ment|d)?|money back|chargebacks?)\b", re.I)


class KnowledgeBase:
    """Index explicitly approved FAQ questions with source-level references."""

    def __init__(self, root: Path) -> None:
        self._entries: dict[tuple[Category, str], list[Evidence]] = {}
        try:
            if not root.is_dir():
                raise KnowledgeError("Knowledge base directory is unavailable.")
            for path in sorted((root / "faqs").glob("*.md")):
                self._index(path.read_text(encoding="utf-8"), path.relative_to(root).as_posix())
            for path in sorted((root / "pdfs").glob("*.pdf")):
                from pypdf import PdfReader

                source = path.relative_to(root).as_posix()
                with path.open("rb") as stream:
                    for number, page in enumerate(PdfReader(stream).pages, start=1):
                        self._index(page.extract_text() or "", f"{source}#page={number}")
        except Exception:
            raise KnowledgeError("Could not load approved knowledge base records.") from None

    def _index(self, text: str, source: str) -> None:
        text = text.replace("\r\n", "\n")
        for match in _RECORD.finditer(text):
            category = Category(match["category"].strip())
            evidence = Evidence(source, match["answer"].strip())
            if not evidence.answer:
                raise KnowledgeError("An approved record is missing its answer.")
            for line in match["questions"].splitlines():
                question = normalize_question(line.removeprefix("Question:"))
                if not question:
                    raise KnowledgeError("An approved record is missing its question.")
                self._entries.setdefault((category, question), []).append(evidence)

    def retrieve(self, email: Email, category: Category) -> tuple[Evidence, ...]:
        """Require a complete approved question and reject conflicting answers."""
        question = normalize_question(email.body or email.subject)
        matches = self._entries.get((category, question), [])
        if _REFUND.search(f"{email.subject}\n{email.body}"):
            matches = [
                item for item in matches
                if category == Category.BILLING
                and item.source.split("#", 1)[0] in {"faqs/refunds.md", "pdfs/refunds.pdf"}
                and _REFUND.search(question)
            ]
        if len({item.answer for item in matches}) != 1:
            return ()
        return tuple(dict.fromkeys(matches))
