"""Read a JSON email from a file and print one structured processing result."""

import argparse
import json
import logging
import sqlite3
from dataclasses import asdict
from pathlib import Path
from time import perf_counter

from pointstar_shared.config import ConfigurationError, Settings, load_settings
from pointstar_shared.logging import configure_logging
from pointstar_shared.providers import create_provider

from .drafting import ResponseDrafter
from .knowledge import KnowledgeBase
from .models import Result, Status
from .store import SupportStore
from .workflow import SupportAgent


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("email", type=Path, help="UTF-8 JSON input file.")
    parser.add_argument("--database", type=Path, required=True, help="SQLite contact and queue file.")
    parser.add_argument(
        "--knowledge-base", type=Path,
        default=Path(__file__).resolve().parents[2] / "data" / "knowledge_base",
    )
    args = parser.parse_args()

    start = perf_counter()
    provider = None
    settings_error = None
    try:
        try:
            settings = load_settings()
        except (ConfigurationError, OSError, UnicodeError) as error:
            # Invalid drafting configuration must not block local intake.
            settings_error = error
            settings = Settings()
        configure_logging(settings)

        def create_drafter() -> ResponseDrafter:
            nonlocal provider
            if settings_error is not None:
                raise ConfigurationError("Drafting configuration is unavailable.") from None
            provider = create_provider(settings)
            return ResponseDrafter(provider)

        agent = SupportAgent(
            SupportStore(args.database),
            lambda: KnowledgeBase(args.knowledge_base),
            create_drafter,
        )
        with args.email.open(encoding="utf-8-sig") as stream:
            result = agent.process(json.load(stream))
    except (
        OSError, UnicodeError, json.JSONDecodeError, sqlite3.Error,
    ) as error:
        malformed = isinstance(error, (UnicodeError, json.JSONDecodeError))
        status = Status.INVALID if malformed else Status.ERROR
        result = Result(status)
        logging.getLogger(__name__).error(
            "processing_id=%s status=%s error_type=%s duration_ms=%.2f",
            result.processing_id, result.status, type(error).__name__,
            (perf_counter() - start) * 1000,
        )
    finally:
        close = getattr(provider, "close", None)
        if close:
            close()

    print(json.dumps(asdict(result)))
    return int(result.status in {Status.INVALID, Status.ERROR})


if __name__ == "__main__":
    raise SystemExit(main())
