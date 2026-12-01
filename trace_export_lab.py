"""In-process synthetic trace ingestion and evaluation export.

Spans and scores are synthetic. Ingestion, the span/evaluation join, and
parquet export call the pinned arize-phoenix library. This module does not
open a port or call a model.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from uuid import UUID

import pandas as pd

from phoenix.trace.schemas import Span, SpanContext, SpanKind, SpanStatusCode
from phoenix.trace.span_evaluations import SpanEvaluations
from phoenix.trace.trace_dataset import TraceDataset

PINNED_SHA = "035a04d34271d63fb905a302632e56545b4a5b0b"
EVAL_NAME = "citation_present"
CITATION = "SRC-14"
TRACE_ID = "trace-ticket-14"


def _span(
    name: str,
    span_id: str,
    parent_id: str | None,
    kind: SpanKind,
    status: SpanStatusCode,
    start: datetime,
    end: datetime,
    attributes: dict[str, str],
) -> Span:
    return Span(
        name=name,
        context=SpanContext(trace_id=TRACE_ID, span_id=span_id),
        span_kind=kind,
        parent_id=parent_id,
        start_time=start,
        end_time=end,
        status_code=status,
        status_message="",
        attributes=attributes,
        events=[],
        conversation=None,
    )


def build_synthetic_trace() -> list[Span]:
    """One support-ticket trace: a chain, a retriever, and two LLM drafts.

    Times are whole seconds and timezone-naive. The pinned normalizer parses
    one shared ISO format, and mixed fractional seconds fail that parse.
    """
    start = datetime(2026, 10, 30, 15, 0, 0)
    root = _span(
        "ticket.answer",
        "span-root",
        None,
        SpanKind.CHAIN,
        SpanStatusCode.OK,
        start,
        start + timedelta(seconds=3),
        {"ticket_id": "T-14"},
    )
    retrieve = _span(
        "ticket.retrieve",
        "span-retrieve",
        "span-root",
        SpanKind.RETRIEVER,
        SpanStatusCode.OK,
        start + timedelta(seconds=1),
        start + timedelta(seconds=2),
        {"document_id": "doc-14"},
    )
    cited = _span(
        "ticket.draft",
        "span-draft",
        "span-root",
        SpanKind.LLM,
        SpanStatusCode.OK,
        start + timedelta(seconds=1),
        start + timedelta(seconds=2),
        {
            "citation_id": CITATION,
            "output_text": "Reset the kiosk from the admin menu. Source SRC-14.",
        },
    )
    bare = _span(
        "ticket.draft_uncited",
        "span-bare",
        "span-root",
        SpanKind.LLM,
        SpanStatusCode.OK,
        start + timedelta(seconds=2),
        start + timedelta(seconds=3),
        {"output_text": "Try turning it off and on again."},
    )
    return [root, retrieve, cited, bare]


def ingest(spans: list[Span]) -> TraceDataset:
    """Ingest spans through the pinned TraceDataset constructor."""
    return TraceDataset.from_spans(list(spans))


def score_citation(dataset: TraceDataset) -> SpanEvaluations:
    """Score LLM spans after a real span round trip. 1 only when SRC-14 is present."""
    rows: list[dict[str, object]] = []
    for span in dataset.to_spans():
        if span.span_kind is not SpanKind.LLM:
            continue
        cited = span.attributes.get("citation_id") == CITATION
        rows.append(
            {
                "context.span_id": span.context.span_id,
                "score": 1.0 if cited else 0.0,
                "label": "cited" if cited else "uncited",
                "explanation": (
                    "synthetic citation token present"
                    if cited
                    else "synthetic citation token absent"
                ),
            }
        )
    frame = pd.DataFrame(rows).set_index("context.span_id")
    return SpanEvaluations(eval_name=EVAL_NAME, dataframe=frame)


def export_bundle(
    dataset: TraceDataset,
    evaluations: SpanEvaluations,
    directory: Path,
) -> UUID:
    """Append evaluations and write the pinned parquet bundle."""
    dataset.append_evaluations(evaluations)
    return dataset.save(directory)
