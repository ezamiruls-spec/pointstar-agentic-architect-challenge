"""Summarize a public webpage or local HTML fixture."""

import argparse
import logging
import sys
from pathlib import Path

from pointstar_shared.config import ConfigurationError, load_settings
from pointstar_shared.logging import configure_logging
from pointstar_shared.providers import create_provider

from .pipeline import process
from .summarize import Limits, OfflineProvider, SummaryError


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sources = parser.add_mutually_exclusive_group(required=True)
    sources.add_argument("--url", help="Public HTTP or HTTPS URL.")
    sources.add_argument("--fixture", type=Path, help="Local HTML file for an offline demo.")
    parser.add_argument("--max-words", type=int, default=150)
    parser.add_argument("--chunk-chars", type=int, default=4_000)
    parser.add_argument("--max-calls", type=int, default=32)
    args = parser.parse_args()

    try:
        limits = Limits(args.max_words, args.chunk_chars, args.max_calls)
        settings = load_settings()
        configure_logging(settings)
    except (ConfigurationError, SummaryError) as error:
        parser.exit(2, f"Error: {error}\n")
    except (OSError, UnicodeError):
        parser.exit(2, "Error: Could not read local configuration.\n")

    # Suppress SDK/transport logs that may include request details in debug mode.
    for name in ("google_genai", "google.genai", "httpx", "httpcore", "urllib3"):
        logging.getLogger(name).setLevel(logging.WARNING)
    try:
        provider = OfflineProvider() if settings.provider == "mock" else create_provider(settings)
    except Exception:
        parser.exit(2, "Error: Could not initialize the summarization provider.\n")

    try:
        result = process(args.fixture if args.fixture is not None else args.url, provider, limits)
    finally:
        close = getattr(provider, "close", None)
        if close:
            close()
    if result.error:
        print(f"Error: {result.error}", file=sys.stderr)
        return 1
    print(result.summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
