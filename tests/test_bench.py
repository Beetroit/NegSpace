"""Tests for NegSpaceBench synthetic corpus generator, RAG chunker, and scoring."""

from __future__ import annotations

from pathlib import Path

from negspace.bench.corpus_gen import generate_synthetic_corpus
from negspace.bench.rag_baseline import chunk_repository
from negspace.bench.runner import classify_failure_mode, score_predictions
from negspace.schemas import FailureTaxonomy, LensId


def test_synthetic_corpus_has_12_defects_and_zero_keyword_overlap(tmp_path: Path) -> None:
    corpus = generate_synthetic_corpus(tmp_path / "corpus", mode="quick")
    assert len(corpus.defects) == 12
    assert {d.lens_id for d in corpus.defects} == set(LensId)
    assert corpus.estimated_tokens >= 300_000

    # Verify zero shared convention keyword in violating files
    forbidden_keywords = {
        "gt_01": "requireTenantScope",
        "gt_02": "emit_audit_trail",
        "gt_03": "with_soft_delete_filter",
        "gt_10": "assertAdminRole",
    }
    for d in corpus.defects:
        v_path = corpus.root_path / d.violating_file
        assert v_path.is_file()
        text = v_path.read_text(encoding="utf-8")
        if d.defect_id in forbidden_keywords:
            assert forbidden_keywords[d.defect_id] not in text


def test_chunk_repository_and_failure_taxonomy(tmp_path: Path) -> None:
    corpus = generate_synthetic_corpus(tmp_path / "corpus", mode="quick")
    chunks = chunk_repository(corpus.root_path)
    assert len(chunks) > 50

    d0 = corpus.defects[0]
    mode1, _ = classify_failure_mode(d0, retrieved_files=set(), exhausted=True)
    assert mode1 == FailureTaxonomy.TURN_OR_CONTEXT_BUDGET_EXHAUSTED

    mode2, _ = classify_failure_mode(d0, retrieved_files=set(), exhausted=False)
    assert mode2 == FailureTaxonomy.NEVER_RETRIEVED_VIOLATING_FILE

    mode3, _ = classify_failure_mode(d0, retrieved_files={d0.violating_file}, exhausted=False)
    assert mode3 == FailureTaxonomy.NEVER_RETRIEVED_CONVENTION_MAJORITY

    mode4, _ = classify_failure_mode(
        d0,
        retrieved_files={d0.violating_file, *d0.convention_files},
        exhausted=False,
    )
    assert mode4 == FailureTaxonomy.RETRIEVED_BOTH_MISSED_SYNTHESIS

    metrics, missed = score_predictions(
        system_name="RAG-64K",
        defects=corpus.defects,
        predicted_files_and_lenses=[(d0.violating_file, d0.lens_id)],
        hallucinated_count=0,
        calls=[],
        latency_s=1.5,
        retrieved_by_lens={lid: set() for lid in LensId},
        exhausted_by_lens={lid: False for lid in LensId},
    )
    assert metrics.recall_pct == round(1 / 12 * 100.0, 2)
    assert metrics.precision_pct == 100.0
    assert len(missed) == 11
