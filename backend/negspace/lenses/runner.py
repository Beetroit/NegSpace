"""Sequential cache-warm lens burst runner and multi-pass deduplicator."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Literal

from negspace.clients.subq_savant import SubQSavantClient
from negspace.lenses.registry import build_lens_messages
from negspace.schemas import (
    CallTelemetry,
    DefectClass,
    LensId,
    MultimodalAssetEntry,
    SavantCandidateFinding,
    SavantCitation,
    SavantLensResponse,
    savant_lens_json_schema,
)

FLAGSHIP_MULTI_PASS_LENSES = frozenset({LensId.UNWRITTEN_CONVENTIONS, LensId.SPEC_VS_CODE_DRIFT})


@dataclass(slots=True)
class MergedCandidate:
    """Deduplicated candidate finding across lenses and stochastic passes."""

    lens_id: LensId
    finding: SavantCandidateFinding
    discovery_count: int = 1


def merge_candidates(
    raw_items: list[tuple[LensId, SavantCandidateFinding]],
) -> list[MergedCandidate]:
    """Deduplicate by (violation_file, overlapping line_range ±10, defect_class)."""
    merged: list[MergedCandidate] = []
    for lens_id, cand in raw_items:
        v_file = cand.violation_citation.file_path.strip()
        v_start = cand.violation_citation.line_start
        v_end = cand.violation_citation.line_end
        matched: MergedCandidate | None = None

        for existing in merged:
            ev = existing.finding.violation_citation
            if (
                ev.file_path.strip() == v_file
                and existing.finding.defect_class == cand.defect_class
                and not (v_end + 10 < ev.line_start or v_start - 10 > ev.line_end)
            ):
                matched = existing
                break

        if matched is None:
            merged.append(MergedCandidate(lens_id=lens_id, finding=cand, discovery_count=1))
        else:
            matched.discovery_count += 1
            if cand.severity_hint > matched.finding.severity_hint:
                matched.finding.severity_hint = cand.severity_hint
            matched.finding.responsible_disclosure_required = (
                matched.finding.responsible_disclosure_required
                or cand.responsible_disclosure_required
            )
            # Union of convention citations by (file_path, line_start, line_end)
            seen_cites: set[tuple[str, int, int]] = {
                (c.file_path, c.line_start, c.line_end)
                for c in matched.finding.convention_citations
            }
            extra_cites: list[SavantCitation] = []
            for cite in cand.convention_citations:
                key = (cite.file_path, cite.line_start, cite.line_end)
                if key not in seen_cites:
                    seen_cites.add(key)
                    extra_cites.append(cite)
            if extra_cites:
                matched.finding.convention_citations.extend(extra_cites)

    return merged


async def run_lens_sweeps(
    savant: SubQSavantClient,
    *,
    bundle_text: str,
    estimated_bundle_tokens: int,
    lenses: list[LensId],
    passes_per_lens: int = 1,
    reasoning_effort: Literal["low", "medium", "high"] | None = None,
    multimodal_assets: list[MultimodalAssetEntry] | None = None,
    session_id: str | None = None,
    on_call_complete: Callable[[LensId, int, CallTelemetry, int], Awaitable[None]] | None = None,
) -> tuple[list[MergedCandidate], list[CallTelemetry]]:
    """Run sequential cache-warmed Savant sweeps across selected lenses."""
    schema = savant_lens_json_schema()
    raw_candidates: list[tuple[LensId, SavantCandidateFinding]] = []
    telemetries: list[CallTelemetry] = []
    # Per SubQ Savant 1.4 docs, reasoning_effort='medium' aliases to 'high'.
    effort: Literal["low", "medium", "high"] = (
        reasoning_effort
        if reasoning_effort is not None
        else ("low" if estimated_bundle_tokens >= 1_500_000 else "high")
    )

    for lens_id in lenses:
        passes = passes_per_lens if lens_id in FLAGSHIP_MULTI_PASS_LENSES else 1
        for pass_idx in range(1, passes + 1):
            messages = build_lens_messages(
                bundle_text=bundle_text,
                lens_id=lens_id,
                multimodal_assets=multimodal_assets,
            )
            result = await savant.complete_structured(
                messages=messages,
                schema_name="negspace_lens_findings",
                json_schema=schema,
                response_model=SavantLensResponse,
                purpose=f"lens:{lens_id.value}:pass_{pass_idx}",
                estimated_input_tokens=estimated_bundle_tokens,
                reasoning_effort=effort,
                session_id=session_id,
            )
            telemetries.append(result.telemetry)
            for finding in result.parsed.findings:
                if finding.defect_class != DefectClass.FALSE_POSITIVE:
                    raw_candidates.append((lens_id, finding))

            if on_call_complete is not None:
                await on_call_complete(
                    lens_id, pass_idx, result.telemetry, len(result.parsed.findings)
                )

    return merge_candidates(raw_candidates), telemetries
