"""Compare the hypothetical baseline and improved design on one labeled fixture."""

import argparse
import json
from collections import Counter
from pathlib import Path
from statistics import median

from bs4 import BeautifulSoup

from .baseline import run
from .extract import extract_blocks
from .fetch import read_fixture
from .pipeline import process
from .summarize import Limits, OfflineProvider, word_count


def _relevance(text: str, expected: Counter) -> dict[str, int]:
    words = Counter(text.casefold().split())
    matched = sum((words & expected).values())
    return {"relevant_words": matched, "extra_words": sum(words.values()) - matched,
            "missing_relevant_words": sum(expected.values()) - matched}


def compare(fixture: Path, runs: int = 5) -> dict:
    """Measure deterministic size/count signals and median local stage timings."""
    provider = OfflineProvider()
    page = read_fixture(fixture)
    soup = BeautifulSoup(page.content, "html.parser")
    labeled = soup.select("[data-relevant]")
    if not labeled:
        raise ValueError("The benchmark fixture needs independently labeled relevant blocks.")
    expected = Counter(" ".join(node.get_text(" ", strip=True) for node in labeled).casefold().split())
    baseline_times = []
    improved_times = []
    limits = Limits(words=150, chunk_chars=2_400)
    for _ in range(runs):
        text, summary, prompt_size, times = run(fixture, provider)
        baseline_times.append(times)
        result = process(fixture, provider, limits)
        if result.error:
            raise ValueError(result.error)
        metrics = result.metrics
        improved_times.append((metrics.fetch_ms, metrics.extraction_ms, metrics.summarization_ms))

    def timings(samples: list[tuple[float, ...]]) -> dict[str, float]:
        return dict(zip(("fetch_ms", "extraction_ms", "summarization_ms"),
                        (round(median(values), 3) for values in zip(*samples))))

    extracted = "\n\n".join(extract_blocks(page))
    return {
        "runs": runs,
        "summary_word_limit": limits.words,
        "chunk_character_limit": limits.chunk_chars,
        "baseline": {
            "extracted_chars": len(text), "extracted_words": word_count(text),
            **_relevance(text, expected),
            "provider_calls": 1, "largest_prompt_chars": prompt_size,
            "final_words": word_count(summary), "median": timings(baseline_times),
        },
        "improved": {
            "extracted_chars": metrics.extracted_chars, "extracted_words": metrics.extracted_words,
            **_relevance(extracted, expected),
            "chunks": metrics.chunks, "provider_calls": metrics.provider_calls,
            "largest_prompt_chars": metrics.largest_prompt_chars, "final_words": metrics.final_words,
            "guardrail": metrics.guardrail, "median": timings(improved_times),
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", type=Path, required=True)
    parser.add_argument("--runs", type=int, default=5, choices=range(1, 51), metavar="1–50")
    args = parser.parse_args()
    print(json.dumps(compare(args.fixture, args.runs), indent=2))


if __name__ == "__main__":
    main()
