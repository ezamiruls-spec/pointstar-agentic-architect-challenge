"""Read the bundled Markdown guide and retrieve narrowly matched extractive facts."""

import re
from dataclasses import dataclass
from pathlib import Path


SAMPLE_DOCUMENT = Path(__file__).resolve().parents[2] / "data" / "sample_document.md"
_MAX_BYTES = 32_768


class DocumentError(ValueError):
    """The Markdown document is unavailable or cannot be ingested."""


@dataclass(frozen=True)
class Section:
    heading: str
    source: str
    text: str


@dataclass(frozen=True)
class Evidence:
    source: str
    heading: str
    sentence: str


# Lightweight retrieval schema for this one guide. Answers and amounts come
# from matching document sentences, and unknown or conflicting facts are withheld.
_FACTS = {
    "hours": ("opening-hours", r"The workspace opens [^.]+\."),
    "duration": ("meeting-rooms", r"A standard booking lasts \d+ minutes\."),
    "booking": ("meeting-rooms", r"Members can reserve a meeting room through [^.]+\."),
    "equipment": ("meeting-rooms", r"Rooms have [^.]+\."),
    "price": ("day-passes", r"A day pass costs RM \d{1,6}(?:\.\d{1,2})? per person\."),
    "arrival": ("day-passes", r"Day-pass visitors sign in at [^.]+\."),
}
_TOPICS = {intent: section for intent, (section, _) in _FACTS.items()}
_TOPICS["wifi"] = "day-passes"
_HEADING = re.compile(r"^#{1,6}[ \t]+(.+?)\s*$", re.MULTILINE)


def topic_for(intent: str) -> str:
    return _TOPICS.get(intent, "")


@dataclass(frozen=True)
class Document:
    title: str
    sections: tuple[Section, ...]

    def retrieve(self, intent: str) -> Evidence | None:
        """Return one unambiguous complete sentence for a known intent."""
        if intent == "wifi":
            section_id, pattern = "day-passes", r"Day-pass visitors sign in at [^.]+ and receive guest Wi-Fi details\."
        elif intent in _FACTS:
            section_id, pattern = _FACTS[intent]
        else:
            return None
        matches = []
        for section in self.sections:
            if section.source.rsplit("#", 1)[-1] != section_id:
                continue
            sentences = re.split(r"(?<=\.)\s+(?=[A-Z])", section.text)
            for sentence in sentences:
                if re.fullmatch(pattern, sentence):
                    matches.append(Evidence(section.source, section.heading, sentence))
        if len({match.sentence for match in matches}) != 1:
            return None
        return matches[0]


def load_document(path: Path = SAMPLE_DOCUMENT) -> Document:
    """Load a bounded UTF-8 Markdown file and preserve its section references."""
    try:
        with path.open("rb") as stream:
            raw = stream.read(_MAX_BYTES + 1)
        if len(raw) > _MAX_BYTES:
            raise DocumentError("The guide exceeds the size limit.")
        text = raw.decode("utf-8-sig").strip()
    except (OSError, UnicodeError):
        raise DocumentError("The guide could not be read as UTF-8 Markdown.") from None
    if not text:
        raise DocumentError("The guide is empty.")

    headings = list(_HEADING.finditer(text))
    sections = []
    for index, match in enumerate(headings):
        end = headings[index + 1].start() if index + 1 < len(headings) else len(text)
        body = " ".join(text[match.end():end].split())
        if body:
            heading = match.group(1)
            slug = re.sub(r"[^a-z0-9]+", "-", heading.lower()).strip("-")
            sections.append(Section(heading, f"{path.name}#{slug}", body))
    if not sections:
        raise DocumentError("The guide has no readable Markdown sections.")
    return Document(headings[0].group(1), tuple(sections))


def day_pass_amount(evidence: Evidence) -> str | None:
    """Extract a validated unit price for application-built calculator input."""
    if not evidence.source.endswith("#day-passes"):
        return None
    match = re.fullmatch(r"A day pass costs RM (\d{1,6}(?:\.\d{1,2})?) per person\.", evidence.sentence)
    return match.group(1) if match else None
