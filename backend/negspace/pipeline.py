"""End-to-end async audit pipeline orchestrator, SSE event bus & snapshot exporter."""

from __future__ import annotations

import asyncio
import json
import logging
import re
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from ulid import ULID

from negspace.clients.subq_savant import SubQSavantClient
from negspace.clients.subq_snap import SubQSnapClient
from negspace.config import Settings
from negspace.db import Database
from negspace.gates.gate1_verifier import verify_findings_gate1
from negspace.gates.gate2_snap import verify_findings_gate2
from negspace.gates.gate3_poc import run_gate3_for_top_findings
from negspace.lenses.runner import run_lens_sweeps
from negspace.packer.multimodal import collect_multimodal_assets
from negspace.packer.repo_loader import load_repository
from negspace.packer.token_budget import pack_repository
from negspace.schemas import (
    AuditRunReport,
    CallTelemetry,
    EvidenceGraph,
    EvidenceGraphEdge,
    EvidenceGraphNode,
    FindingRecord,
    Gate1Status,
    Gate2Verdict,
    Gate3Status,
    LensId,
    RunStatus,
    RunTelemetrySummary,
    SnapshotIndexEntry,
)

logger = logging.getLogger(__name__)
SAFE_SLUG_RE = re.compile(r"[^a-zA-Z0-9._-]+")


class EventBus:
    """In-memory per-run pub/sub for live SSE progress streaming."""

    def __init__(self) -> None:
        self._queues: dict[str, list[asyncio.Queue[dict[str, object]]]] = defaultdict(list)

    def subscribe(self, run_id: str) -> asyncio.Queue[dict[str, object]]:
        q: asyncio.Queue[dict[str, object]] = asyncio.Queue(maxsize=256)
        self._queues[run_id].append(q)
        return q

    def unsubscribe(self, run_id: str, q: asyncio.Queue[dict[str, object]]) -> None:
        subs = self._queues.get(run_id)
        if subs and q in subs:
            subs.remove(q)

    async def publish(self, run_id: str, event: dict[str, object]) -> None:
        for q in list(self._queues.get(run_id, [])):
            if not q.full():
                await q.put(event)


def build_evidence_graph(findings: list[FindingRecord]) -> EvidenceGraph:
    """Build interactive convention -> violation -> proof graph for verified findings."""
    nodes: list[EvidenceGraphNode] = []
    edges: list[EvidenceGraphEdge] = []

    for f in findings:
        if f.gate1_status != Gate1Status.VERIFIED:
            continue
        if f.gate2 and f.gate2.verdict == Gate2Verdict.REJECTED:
            continue

        sev = f.gate2.scores.severity_score if (f.gate2 and f.gate2.scores) else f.severity_hint
        g3_status = f.gate3.status if f.gate3 else None
        v_node_id = f"v_{f.id}"
        nodes.append(
            EvidenceGraphNode(
                id=v_node_id,
                node_type="violation",
                label=f.title,
                file_path=f.violation_citation.file_path,
                line_start=f.violation_citation.line_start,
                finding_id=f.id,
                lens_id=f.lens_id,
                severity=sev,
                gate3_status=g3_status,
            )
        )

        for idx, conv in enumerate(f.convention_citations):
            c_node_id = f"c_{f.id}_{idx}"
            nodes.append(
                EvidenceGraphNode(
                    id=c_node_id,
                    node_type="spec" if conv.role == "spec" else "convention",
                    label=f"{Path(conv.file_path).name}:{conv.line_start}",
                    file_path=conv.file_path,
                    line_start=conv.line_start,
                    finding_id=f.id,
                    lens_id=f.lens_id,
                )
            )
            edges.append(
                EvidenceGraphEdge(
                    id=f"e_{c_node_id}_{v_node_id}",
                    source=c_node_id,
                    target=v_node_id,
                    edge_type="establishes_rule",
                )
            )

        if g3_status in {Gate3Status.VERIFIED_RED_GREEN, Gate3Status.VERIFIED_RED_ONLY}:
            p_node_id = f"p_{f.id}"
            nodes.append(
                EvidenceGraphNode(
                    id=p_node_id,
                    node_type="proof",
                    label=g3_status.value,
                    file_path=f.gate3.test_filename if (f.gate3 and f.gate3.test_filename) else "",
                    finding_id=f.id,
                    lens_id=f.lens_id,
                    gate3_status=g3_status,
                )
            )
            edges.append(
                EvidenceGraphEdge(
                    id=f"e_{v_node_id}_{p_node_id}",
                    source=v_node_id,
                    target=p_node_id,
                    edge_type="proves_violation",
                )
            )

    return EvidenceGraph(nodes=nodes, edges=edges)


def summarize_telemetry(
    *,
    tokens_packed: int,
    calls: list[CallTelemetry],
    findings: list[FindingRecord],
) -> RunTelemetrySummary:
    prompt_sum = sum(c.prompt_tokens or 0 for c in calls)
    cached_sum = sum(c.cached_tokens or 0 for c in calls)
    comp_sum = sum(c.completion_tokens or 0 for c in calls)
    reason_sum = sum(c.reasoning_tokens or 0 for c in calls)
    reported_costs = [c.equivalent_cost_usd for c in calls if c.equivalent_cost_usd is not None]
    total_cost = round(sum(reported_costs), 6) if reported_costs else None
    cache_ratio = round(cached_sum / prompt_sum, 4) if prompt_sum > 0 else None

    return RunTelemetrySummary(
        tokens_packed=tokens_packed,
        total_prompt_tokens=prompt_sum,
        total_cached_tokens=cached_sum,
        total_completion_tokens=comp_sum,
        total_reasoning_tokens=reason_sum,
        cache_hit_ratio=cache_ratio,
        equivalent_cost_usd=total_cost,
        total_candidates=len(findings),
        gate1_verified=sum(1 for f in findings if f.gate1_status == Gate1Status.VERIFIED),
        gate1_rejected=sum(1 for f in findings if f.gate1_status == Gate1Status.REJECTED),
        gate2_confirmed=sum(
            1 for f in findings if f.gate2 and f.gate2.verdict == Gate2Verdict.CONFIRMED
        ),
        gate2_borderline=sum(
            1 for f in findings if f.gate2 and f.gate2.verdict == Gate2Verdict.BORDERLINE
        ),
        gate2_rejected=sum(
            1 for f in findings if f.gate2 and f.gate2.verdict == Gate2Verdict.REJECTED
        ),
        gate3_red_green=sum(
            1 for f in findings if f.gate3 and f.gate3.status == Gate3Status.VERIFIED_RED_GREEN
        ),
        gate3_red_only=sum(
            1 for f in findings if f.gate3 and f.gate3.status == Gate3Status.VERIFIED_RED_ONLY
        ),
        calls=calls,
    )


async def run_audit_pipeline(
    *,
    run_id: str,
    settings: Settings,
    db: Database,
    event_bus: EventBus,
    repo_url: str | None = None,
    local_path: str | None = None,
    ref: str | None = None,
    lenses: list[LensId] | None = None,
    passes_per_lens: int = 1,
    max_tokens: int | None = None,
    reasoning_effort: Literal["low", "medium", "high"] | None = None,
    run_poc: bool = True,
    max_poc: int = 10,
    include_multimodal: bool = True,
    api_key_override: str | None = None,
) -> AuditRunReport:
    """Execute full NegSpace pipeline: Load -> Pack -> Lenses -> Gate1 -> Gate2 -> Gate3."""
    selected_lenses = lenses or list(LensId)
    budget = max_tokens or settings.default_max_bundle_tokens
    seq = 0

    async def _emit(event_type: str, payload: dict[str, object]) -> None:
        nonlocal seq
        seq += 1
        evt = {"seq": seq, "event_type": event_type, "run_id": run_id, **payload}
        await db.append_event(run_id, seq=seq, event_type=event_type, payload=evt)
        await event_bus.publish(run_id, evt)

    uploaded_file_ids: list[str] = []
    calls: list[CallTelemetry] = []

    try:
        await db.update_run_status(run_id, status=RunStatus.PACKING)
        await _emit("phase", {"phase": RunStatus.PACKING.value})

        loaded = await load_repository(settings, repo_url=repo_url, local_path=local_path, ref=ref)
        packed = await asyncio.to_thread(
            pack_repository,
            loaded.root_path,
            repo_label=loaded.repo_label,
            commit_sha=loaded.commit_sha,
            git_history_log=loaded.git_history_log,
            max_token_budget=budget,
        )

        async with (
            SubQSavantClient(settings, api_key=api_key_override) as savant,
            SubQSnapClient(settings, api_key=api_key_override) as snap,
        ):
            if include_multimodal:

                async def _upload(path: Path) -> str:
                    fid = await savant.upload_file(path)
                    uploaded_file_ids.append(fid)
                    return fid

                assets = await collect_multimodal_assets(loaded.root_path, upload_fn=_upload)
                packed.manifest.multimodal_assets = assets

            await _emit(
                "packed",
                {
                    "tokens": packed.manifest.total_tokens,
                    "files": len(packed.manifest.included_files),
                    "bundle_hash": packed.manifest.bundle_hash,
                },
            )

            await db.update_run_status(run_id, status=RunStatus.SWEEPING, manifest=packed.manifest)
            await _emit("phase", {"phase": RunStatus.SWEEPING.value})

            async def _on_lens_call(
                lens_id: LensId, pass_idx: int, tel: CallTelemetry, count: int
            ) -> None:
                hit_pct = (
                    f"{tel.cache_hit_ratio * 100:.1f}%" if tel.cache_hit_ratio is not None else "—"
                )
                print(
                    f"[NegSpace] {lens_id.value} (pass {pass_idx}) -> {count} candidates | "
                    f"cache={hit_pct} | cost=${tel.equivalent_cost_usd or 0:.4f}",
                    flush=True,
                )
                await _emit(
                    "lens",
                    {
                        "lens_id": lens_id.value,
                        "pass": pass_idx,
                        "candidates": count,
                        "cache_hit_ratio": tel.cache_hit_ratio,
                        "equivalent_cost_usd": tel.equivalent_cost_usd,
                    },
                )

            candidates, lens_calls = await run_lens_sweeps(
                savant,
                bundle_text=packed.bundle_text,
                estimated_bundle_tokens=packed.manifest.total_tokens,
                lenses=selected_lenses,
                passes_per_lens=passes_per_lens,
                reasoning_effort=reasoning_effort,
                multimodal_assets=packed.manifest.multimodal_assets,
                session_id=packed.manifest.bundle_hash,
                on_call_complete=_on_lens_call,
            )
            calls.extend(lens_calls)

            await db.update_run_status(run_id, status=RunStatus.GATE1)
            await _emit("phase", {"phase": RunStatus.GATE1.value})
            findings = verify_findings_gate1(
                candidates,
                manifest=packed.manifest,
                repo_root=loaded.root_path,
                git_history_log=loaded.git_history_log,
            )

            await db.update_run_status(run_id, status=RunStatus.GATE2)
            await _emit("phase", {"phase": RunStatus.GATE2.value})
            findings = await verify_findings_gate2(
                findings,
                snap_client=snap,
                repo_root=loaded.root_path,
                settings=settings,
            )

            if run_poc:
                await db.update_run_status(run_id, status=RunStatus.GATE3)
                await _emit("phase", {"phase": RunStatus.GATE3.value})
                rel_dir: str | None = None
                repos_root = settings.repos_dir.resolve()
                if loaded.root_path.resolve().is_relative_to(repos_root):
                    rel_dir = loaded.root_path.resolve().relative_to(repos_root).as_posix()
                findings, gate3_calls = await run_gate3_for_top_findings(
                    findings,
                    savant=savant,
                    settings=settings,
                    repo_root=loaded.root_path,
                    repo_rel_dir=rel_dir,
                    max_poc=max_poc,
                )
                calls.extend(gate3_calls)

            for fid in uploaded_file_ids:
                await savant.delete_file(fid)

        graph = build_evidence_graph(findings)
        telemetry = summarize_telemetry(
            tokens_packed=packed.manifest.total_tokens, calls=calls, findings=findings
        )
        await db.save_findings(run_id, findings)
        await db.update_run_status(
            run_id,
            status=RunStatus.COMPLETED,
            manifest=packed.manifest,
            telemetry=telemetry,
            evidence_graph=graph,
            completed_at=datetime.now(UTC),
        )
        await _emit(
            "done",
            {
                "status": RunStatus.COMPLETED.value,
                "gate2_confirmed": telemetry.gate2_confirmed,
                "gate3_red_green": telemetry.gate3_red_green,
            },
        )
        report = await db.get_run_report(run_id)
        assert report is not None
        return report

    except Exception as exc:
        logger.exception("Audit run %s failed", run_id)
        await db.update_run_status(
            run_id,
            status=RunStatus.FAILED,
            error_message=str(exc),
            completed_at=datetime.now(UTC),
        )
        await _emit("error", {"message": str(exc)})
        raise


def redact_report_for_snapshot(
    report: AuditRunReport, *, include_sensitive: bool = False
) -> AuditRunReport:
    """Redact findings flagged `responsible_disclosure_required` for public snapshots."""
    if include_sensitive:
        return report
    sanitized_findings: list[FindingRecord] = []
    for f in report.findings:
        if f.responsible_disclosure_required:
            redacted = f.model_copy(
                update={
                    "redacted": True,
                    "summary": "[REDACTED FOR RESPONSIBLE DISCLOSURE]",
                    "why_retrieval_misses_it": "[REDACTED]",
                    "violation_citation": f.violation_citation.model_copy(
                        update={"exact_quote": "[REDACTED]", "context_excerpt": ""}
                    ),
                    "gate3": None,
                }
            )
            sanitized_findings.append(redacted)
        else:
            sanitized_findings.append(f)
    return report.model_copy(
        update={
            "findings": sanitized_findings,
            "evidence_graph": build_evidence_graph(sanitized_findings),
        }
    )


def export_run_snapshot(
    report: AuditRunReport,
    snapshots_dir: Path,
    *,
    include_sensitive: bool = False,
) -> Path:
    """Write sanitized static JSON snapshot and update `index.json`."""
    snapshots_dir.mkdir(parents=True, exist_ok=True)
    safe_slug = SAFE_SLUG_RE.sub("-", report.repo_label.replace("/", "__")).strip("-")
    filename = f"{safe_slug}--{report.run_id}.json"
    target = (snapshots_dir / filename).resolve()
    if not target.is_relative_to(snapshots_dir.resolve()):
        raise ValueError("Invalid snapshot filename")

    sanitized = redact_report_for_snapshot(report, include_sensitive=include_sensitive)
    target.write_text(sanitized.model_dump_json(indent=2), encoding="utf-8")

    index_path = snapshots_dir / "index.json"
    entries: list[SnapshotIndexEntry] = []
    if index_path.is_file():
        raw_list = json.loads(index_path.read_text(encoding="utf-8"))
        if isinstance(raw_list, list):
            entries = [
                SnapshotIndexEntry.model_validate(item)
                for item in raw_list
                if item.get("snapshot_id") != report.run_id
            ]

    entries.insert(
        0,
        SnapshotIndexEntry(
            snapshot_id=report.run_id,
            repo_label=report.repo_label,
            filename=filename,
            created_at=report.created_at,
            tokens_packed=report.telemetry.tokens_packed,
            verified_findings=report.telemetry.gate2_confirmed,
            red_green_pocs=report.telemetry.gate3_red_green,
            cache_hit_ratio=report.telemetry.cache_hit_ratio,
            equivalent_cost_usd=report.telemetry.equivalent_cost_usd,
        ),
    )
    index_path.write_text(
        json.dumps([e.model_dump(mode="json") for e in entries], indent=2),
        encoding="utf-8",
    )
    return target


def new_run_id() -> str:
    return f"run_{ULID()}"
