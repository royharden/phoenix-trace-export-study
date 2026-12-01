"""Offline checks for synthetic Phoenix trace ingestion and evaluation export."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq
import pytest

import phoenix
from phoenix.trace.errors import InvalidParquetMetadataError
from phoenix.trace.span_evaluations import SpanEvaluations
from phoenix.trace.trace_dataset import TraceDataset

from trace_export_lab import (
    EVAL_NAME,
    PINNED_SHA,
    build_synthetic_trace,
    export_bundle,
    ingest,
    score_citation,
)

SCORE_COLUMN = f"eval.{EVAL_NAME}.score"
LABEL_COLUMN = f"eval.{EVAL_NAME}.label"


def _joined(dataset: TraceDataset) -> pd.DataFrame:
    return dataset.get_spans_dataframe(include_evaluations=True)


def test_pinned_library_is_the_checkout() -> None:
    """What this catches: a substitute module or a different checkout."""
    checkout = os.environ.get("OSI_PHOENIX_UPSTREAM")
    assert checkout, "Set OSI_PHOENIX_UPSTREAM to the pinned Phoenix checkout."
    upstream = Path(checkout).resolve()
    location = Path(phoenix.__file__).resolve()
    assert location.is_relative_to((upstream / "src").resolve())
    assert phoenix.__version__ == "21.0.0"
    completed = subprocess.run(
        ["git", "-C", str(upstream), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.strip() == PINNED_SHA
    assert TraceDataset.from_spans.__module__ == "phoenix.trace.trace_dataset"


def test_synthetic_trace_round_trips_citation_scores(tmp_path: Path) -> None:
    """What this catches: ingestion or export dropping spans or scores."""
    spans = build_synthetic_trace()
    dataset = ingest(spans)
    assert len(dataset.dataframe) == 4
    evaluations = score_citation(dataset)
    assert evaluations.dataframe.loc["span-draft", "score"] == 1.0
    assert evaluations.dataframe.loc["span-bare", "score"] == 0.0
    dataset_id = export_bundle(dataset, evaluations, tmp_path)
    loaded = TraceDataset.load(dataset_id, tmp_path)
    joined = _joined(loaded)
    assert set(joined["name"]) == {
        "ticket.answer",
        "ticket.retrieve",
        "ticket.draft",
        "ticket.draft_uncited",
    }
    assert joined.loc["span-draft", SCORE_COLUMN] == 1.0
    assert joined.loc["span-draft", LABEL_COLUMN] == "cited"
    assert joined.loc["span-bare", SCORE_COLUMN] == 0.0
    assert joined.loc["span-bare", LABEL_COLUMN] == "uncited"


def test_retriever_does_not_inherit_llm_score(tmp_path: Path) -> None:
    """What this catches: evaluation scores applied by row position instead of span id."""
    dataset = ingest(build_synthetic_trace())
    export_bundle(dataset, score_citation(dataset), tmp_path)
    saved = next(tmp_path.glob("trace_dataset-*.parquet"))
    dataset_id = saved.name.removeprefix("trace_dataset-").removesuffix(".parquet")
    loaded = TraceDataset.load(dataset_id, tmp_path)
    joined = _joined(loaded)
    assert pd.isna(joined.loc["span-retrieve", SCORE_COLUMN])
    assert pd.isna(joined.loc["span-root", SCORE_COLUMN])
    assert joined.loc["span-draft", SCORE_COLUMN] == 1.0


def test_incomplete_span_frame_is_rejected() -> None:
    """What this catches: TraceDataset accepting a frame that cannot identify spans."""
    frame = ingest(build_synthetic_trace()).dataframe.drop(columns=["context.span_id"])
    with pytest.raises(ValueError, match="required columns"):
        TraceDataset(frame)


def test_evaluation_without_result_column_is_rejected() -> None:
    """What this catches: SpanEvaluations accepting a frame with no score, label, or explanation."""
    frame = pd.DataFrame({"context.span_id": ["span-draft"], "note": ["missing"]}).set_index(
        "context.span_id"
    )
    with pytest.raises(ValueError, match="must contain one of these columns"):
        SpanEvaluations(eval_name=EVAL_NAME, dataframe=frame)


def test_tampered_export_metadata_is_rejected(tmp_path: Path) -> None:
    """What this catches: load trusting a parquet file whose embedded dataset id was changed."""
    dataset = ingest(build_synthetic_trace())
    dataset_id = export_bundle(dataset, score_citation(dataset), tmp_path)
    path = tmp_path / f"trace_dataset-{dataset_id}.parquet"
    table = pq.read_table(path)
    metadata = dict(table.schema.metadata or {})
    payload = json.loads(metadata[b"arize"])
    payload["dataset_id"] = "00000000-0000-0000-0000-000000000014"
    metadata[b"arize"] = json.dumps(payload).encode("utf-8")
    pq.write_table(table.replace_schema_metadata(metadata), path)
    with pytest.raises(InvalidParquetMetadataError):
        TraceDataset.load(dataset_id, tmp_path)
