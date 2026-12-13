"""Head-to-head NegSpaceBench evaluator and retrieval failure taxonomy classifier."""

from __future__ import annotations

import asyncio
import time
from datetime import UTC, datetime
from pathlib import Path

from ulid import ULID

from negspace.bench.corpus_gen import GeneratedCorpus, PlantedDefect, generate_synthetic_corpus
from negspace.bench.grep_baseline import run_grep_baseline
from negspace.bench.rag_baseline import BaselineRunOutput, run_rag_baseline
from negspace.clients.subq_savant import SubQSavantClient
from negspace.clients.subq_snap import SubQSnapClient
from negspace.config import Settings
from negspace.gates.gate1_verifier import verify_findings_gate1
from negspace.gates.gate2_snap import verify_findings_gate2
from negspace.lenses.runner import run_lens_sweeps
from negspace.packer.token_budget import pack_repository
from negspace.schemas import (
    BenchMissedCase,
    BenchReport,
    BenchSystemMetrics,
    CallTelemetry,
    FailureTaxonomy,
    Gate1Status,
    Gate2Verdict,
    LensId,
)


def classify_failure_mode(
    defect: PlantedDefect,
    *,
    retrieved_files: set[str],
    exhausted: bool,
) -> tuple[FailureTaxonomy, str]:
    """Classify why RAG-64K or GREP-AGENT-128K missed a planted ground-truth defect."""
    if exhausted and defect.violating_file not in retrieved_files:
        return (
            FailureTaxonomy.TURN_OR_CONTEXT_BUDGET_EXHAUSTED,
            f"Exhausted turn/context budget before visiting {defect.violating_file}",
        )
    if defect.violating_file not in retrieved_files:
        return (
            FailureTaxonomy.NEVER_RETRIEVED_VIOLATING_FILE,
            f"Violating file {defect.violating_file} was never retrieved",
        )
    conv_hits = sum(1 for cf in defect.convention_files if cf in retrieved_files)
    if conv_hits == 0 or (len(defect.convention_files) >= 2 and conv_hits < 2):
        return (
            FailureTaxonomy.NEVER_RETRIEVED_CONVENTION_MAJORITY,
            f"Retrieved {conv_hits}/{len(defect.convention_files)} convention/spec files",
        )
    return (
        FailureTaxonomy.RETRIEVED_BOTH_MISSED_SYNTHESIS,
        "Retrieved both violating and convention files but missed cross-file synthesis",
    )


def score_predictions(
    *,
    system_name: str,
    defects: list[PlantedDefect],
    predicted_files_and_lenses: list[tuple[str, LensId]],
    hallucinated_count: int,
    calls: list[CallTelemetry],
    latency_s: float,
    retrieved_by_lens: dict[LensId, set[str]] | None = None,
    exhausted_by_lens: dict[LensId, bool] | None = None,
) -> tuple[BenchSystemMetrics, list[BenchMissedCase]]:
    """Compute Recall, Precision, F1, Hallucination Rate, Cost, and Missed Cases."""
    matched_gt: set[str] = set()
    tp = 0
    for pred_file, _pred_lens in predicted_files_and_lenses:
        for d in defects:
            if d.defect_id not in matched_gt and d.violating_file == pred_file:
                matched_gt.add(d.defect_id)
                tp += 1
                break

    total_preds = len(predicted_files_and_lenses)
    recall = (tp / len(defects) * 100.0) if defects else 0.0
    precision = (tp / total_preds * 100.0) if total_preds > 0 else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    hall_rate = (hallucinated_count / total_preds * 100.0) if total_preds > 0 else 0.0

    reported_costs = [c.equivalent_cost_usd for c in calls if c.equivalent_cost_usd is not None]
    total_cost = round(sum(reported_costs), 6) if reported_costs else None
    prompt_sum = sum(c.prompt_tokens or 0 for c in calls)
    cached_sum = sum(c.cached_tokens or 0 for c in calls)
    cache_pct = round(cached_sum / prompt_sum * 100.0, 2) if prompt_sum > 0 else None

    missed: list[BenchMissedCase] = []
    if retrieved_by_lens is not None and exhausted_by_lens is not None:
        for d in defects:
            if d.defect_id not in matched_gt:
                mode, detail = classify_failure_mode(
                    d,
                    retrieved_files=retrieved_by_lens.get(d.lens_id, set()),
                    exhausted=exhausted_by_lens.get(d.lens_id, False),
                )
                missed.append(
                    BenchMissedCase(
                        system_name=system_name,
                        defect_id=d.defect_id,
                        defect_title=d.title,
                        lens_id=d.lens_id,
                        failure_mode=mode,
                        detail=detail,
                    )
                )

    metrics = BenchSystemMetrics(
        system_name=system_name,
        recall_pct=round(recall, 2),
        precision_pct=round(precision, 2),
        f1_score=round(f1, 2),
        hallucination_rate_pct=round(hall_rate, 2),
        total_cost_usd=total_cost,
        cache_hit_pct=cache_pct,
        latency_s=latency_s,
    )
    return metrics, missed


async def run_negspace_bench(
    *,
    settings: Settings,
    mode: str = "quick",
    corpus_dir: Path | None = None,
) -> BenchReport:
    """Execute Track A synthetic NegSpaceBench across RAG-64K, Grep-128K, and Savant-4M."""
    target_dir = corpus_dir or (settings.negspace_data_dir / f"bench_corpus_{mode}")
    corpus: GeneratedCorpus = await asyncio.to_thread(
        generate_synthetic_corpus, target_dir, mode=mode
    )
    lenses = list(LensId)

    async with (
        SubQSavantClient(settings) as savant,
        SubQSnapClient(settings) as snap,
    ):
        # 1. RAG-64K
        print("[NegSpaceBench] [1/3] Running RAG-64K (BM25 + fastembed ONNX)...", flush=True)
        rag_out: BaselineRunOutput = await run_rag_baseline(
            savant, repo_root=corpus.root_path, settings=settings, lenses=lenses
        )
        rag_preds = [(f.violation_citation.file_path, lid) for lid, f in rag_out.findings]
        rag_metrics, rag_missed = score_predictions(
            system_name="RAG-64K",
            defects=corpus.defects,
            predicted_files_and_lenses=rag_preds,
            hallucinated_count=0,
            calls=rag_out.calls,
            latency_s=rag_out.latency_s,
            retrieved_by_lens=rag_out.retrieved_files_by_lens,
            exhausted_by_lens=rag_out.exhausted_by_lens,
        )

        # 2. GREP-AGENT-128K
        print("[NegSpaceBench] [2/3] Running GREP-AGENT-128K (15-turn tool agent)...", flush=True)
        grep_out: BaselineRunOutput = await run_grep_baseline(
            savant, repo_root=corpus.root_path, lenses=lenses
        )
        grep_preds = [(f.violation_citation.file_path, lid) for lid, f in grep_out.findings]
        grep_metrics, grep_missed = score_predictions(
            system_name="GREP-AGENT-128K",
            defects=corpus.defects,
            predicted_files_and_lenses=grep_preds,
            hallucinated_count=0,
            calls=grep_out.calls,
            latency_s=grep_out.latency_s,
            retrieved_by_lens=grep_out.retrieved_files_by_lens,
            exhausted_by_lens=grep_out.exhausted_by_lens,
        )

        # 3. NegSpace (Savant 4M + Gate 1 + Gate 2 Snap 1.3)
        print(
            "[NegSpaceBench] [3/3] Running NegSpace (Savant 4M + Gate 1 + Snap 1.3)...", flush=True
        )
        ns_started = time.perf_counter()
        packed = await asyncio.to_thread(
            pack_repository,
            corpus.root_path,
            repo_label=f"negspace-bench-{mode}",
            max_token_budget=settings.default_max_bundle_tokens,
        )
        candidates, ns_calls = await run_lens_sweeps(
            savant,
            bundle_text=packed.bundle_text,
            estimated_bundle_tokens=packed.manifest.total_tokens,
            lenses=lenses,
            passes_per_lens=1,
            session_id=packed.manifest.bundle_hash,
        )
        g1 = verify_findings_gate1(candidates, manifest=packed.manifest, repo_root=corpus.root_path)
        g2 = await verify_findings_gate2(
            g1, snap_client=snap, repo_root=corpus.root_path, settings=settings
        )
        ns_latency = round(time.perf_counter() - ns_started, 2)

        confirmed = [
            f
            for f in g2
            if f.gate1_status == Gate1Status.VERIFIED
            and f.gate2 is not None
            and f.gate2.verdict == Gate2Verdict.CONFIRMED
        ]
        g1_rejected = sum(1 for f in g2 if f.gate1_status == Gate1Status.REJECTED)
        ns_preds = [(f.violation_citation.file_path, f.lens_id) for f in confirmed]
        ns_metrics, _ = score_predictions(
            system_name="NegSpace (Savant 4M + Snap 1.3)",
            defects=corpus.defects,
            predicted_files_and_lenses=ns_preds,
            hallucinated_count=g1_rejected,
            calls=ns_calls,
            latency_s=ns_latency,
        )

    return BenchReport(
        bench_id=f"bnch_{ULID()}",
        mode=mode,
        track="synthetic_track_a",
        created_at=datetime.now(UTC),
        corpus_tokens=packed.manifest.total_tokens,
        planted_defects_count=len(corpus.defects),
        systems=[rag_metrics, grep_metrics, ns_metrics],
        missed_cases=[*rag_missed, *grep_missed],
        savant_calls=ns_calls,
    )
