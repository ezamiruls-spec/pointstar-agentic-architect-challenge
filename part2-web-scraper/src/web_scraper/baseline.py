"""Hypothetical assessment baseline. PointStar did not provide a starter script."""

import argparse
from pathlib import Path
from time import perf_counter

from bs4 import BeautifulSoup

from pointstar_shared.providers import TextProvider

from .fetch import fetch_html, read_fixture


def run(source: str | Path, provider: TextProvider) -> tuple[str, str, int, tuple[float, ...]]:
    """Scrape all text and send one prompt, with minimal workflow error handling."""
    start = perf_counter()
    page = read_fixture(source) if isinstance(source, Path) else fetch_html(source)
    fetched = perf_counter()
    text = BeautifulSoup(page.content, "html.parser", from_encoding=page.encoding).get_text(" ", strip=True)
    prompt = f"Summarize this website:\n{text}"
    extracted = perf_counter()
    summary = provider.generate(prompt)
    return text, summary, len(prompt), (
        (fetched - start) * 1000,
        (extracted - fetched) * 1000,
        (perf_counter() - extracted) * 1000,
    )


def main() -> None:
    from .summarize import OfflineProvider

    parser = argparse.ArgumentParser(description=__doc__)
    sources = parser.add_mutually_exclusive_group(required=True)
    sources.add_argument("--url")
    sources.add_argument("--fixture", type=Path)
    args = parser.parse_args()
    print(run(args.fixture if args.fixture is not None else args.url, OfflineProvider())[1])


if __name__ == "__main__":
    main()
