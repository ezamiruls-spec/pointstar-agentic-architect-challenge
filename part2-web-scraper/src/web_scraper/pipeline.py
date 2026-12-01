"""Orchestrate fetching, extraction and summarization with sanitized metrics."""

import logging
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from pointstar_shared.providers import TextProvider

from .extract import ExtractionError, extract_blocks
from .fetch import FetchError, fetch_html, read_fixture
from .summarize import Limits, SummaryError, SummaryStats, summarize, word_count


_LOG = logging.getLogger(__name__)


@dataclass
class Metrics:
    fetch_ms: float = 0.0
    extraction_ms: float = 0.0
    summarization_ms: float = 0.0
    extracted_chars: int = 0
    extracted_words: int = 0
    chunks: int = 0
    provider_calls: int = 0
    largest_prompt_chars: int = 0
    final_words: int = 0
    guardrail: str = "none"


@dataclass
class Result:
    processing_id: str
    metrics: Metrics
    summary: str | None = None
    error: str | None = None


def process(source: str | Path, provider: TextProvider, limits: Limits = Limits()) -> Result:
    """Summarize a public URL or an explicitly selected local HTML fixture."""
    metrics = Metrics()
    result = Result(uuid4().hex, metrics)
    stats = SummaryStats()
    stage = "fetch"
    start = perf_counter()
    try:
        try:
            page = read_fixture(source) if isinstance(source, Path) else fetch_html(source)
        finally:
            metrics.fetch_ms = (perf_counter() - start) * 1000

        stage = "extraction"
        start = perf_counter()
        try:
            blocks = extract_blocks(page)
        finally:
            metrics.extraction_ms = (perf_counter() - start) * 1000
        text = "\n\n".join(blocks)
        metrics.extracted_chars = len(text)
        metrics.extracted_words = word_count(text)

        stage = "summarization"
        start = perf_counter()
        try:
            result.summary = summarize(blocks, provider, limits, stats)
        finally:
            metrics.summarization_ms = (perf_counter() - start) * 1000
        metrics.final_words = word_count(result.summary)
    except (FetchError, ExtractionError, SummaryError) as error:
        result.error = str(error)
        _LOG.warning(
            "processing_id=%s stage=%s error=%s", result.processing_id, stage, result.error,
        )
    finally:
        metrics.chunks = stats.chunks
        metrics.provider_calls = stats.calls
        metrics.largest_prompt_chars = stats.largest_prompt_chars
        metrics.guardrail = stats.guardrail
        _LOG.info(
            "processing_id=%s status=%s fetch_ms=%.2f extraction_ms=%.2f summarization_ms=%.2f "
            "extracted_chars=%d extracted_words=%d chunks=%d provider_calls=%d "
            "largest_prompt_chars=%d final_words=%d guardrail=%s",
            result.processing_id, "ok" if result.summary is not None else "error", metrics.fetch_ms,
            metrics.extraction_ms, metrics.summarization_ms, metrics.extracted_chars,
            metrics.extracted_words, metrics.chunks, metrics.provider_calls,
            metrics.largest_prompt_chars, metrics.final_words, metrics.guardrail,
        )
    return result
