"""Gate 1 — Deterministic citation, line-number, and manifest verifier."""

from __future__ import annotations

import re
from pathlib import Path

from ulid import ULID

from negspace.lenses.runner import MergedCandidate
from negspace.schemas import (
    BundleManifest,
    CitationMatchType,
    FindingRecord,
    Gate1Status,
    LensId,
    SavantCitation,
    VerifiedCitation,
)

LINE_PREFIX_RE = re.compile(r"^L\d+:\s?")
WHITESPACE_RE = re.compile(r"\s+")


def strip_line_prefixes(quote: str) -> str:
    """Strip accidental `L0001: ` prefixes emitted by LLMs from each line."""
    lines = quote.splitlines()
    stripped = [LINE_PREFIX_RE.sub("", line) for line in lines]
    return "\n".join(stripped).strip("\n")


def _extract_context(lines: list[str], start_line: int, end_line: int, radius: int = 20) -> str:
    lo = max(1, start_line - radius)
    hi = min(len(lines), end_line + radius)
    return "\n".join(f"L{idx}: {lines[idx - 1]}" for idx in range(lo, hi + 1))


def _find_line_span_in_window(
    lines: list[str],
    cleaned_quote: str,
    win_start: int,
    win_end: int,
) -> tuple[int, int] | None:
    if not cleaned_quote:
        return None
    lo = max(1, win_start)
    hi = min(len(lines), win_end)
    if lo > hi:
        return None
    window_lines = lines[lo - 1 : hi]
    joined = "\n".join(window_lines)
    idx = joined.find(cleaned_quote)
    if idx == -1:
        return None
    prefix = joined[:idx]
    start_offset = prefix.count("\n")
    quote_line_count = cleaned_quote.count("\n")
    matched_start = lo + start_offset
    matched_end = matched_start + quote_line_count
    return matched_start, matched_end


def _find_normalized_span(lines: list[str], cleaned_quote: str) -> tuple[int, int] | None:
    target = WHITESPACE_RE.sub(" ", cleaned_quote).strip()
    if not target:
        return None

    # Build character-to-line mapping across normalized file lines
    norm_parts: list[str] = []
    char_to_line: list[int] = []
    for line_no, raw_line in enumerate(lines, start=1):
        norm_line = WHITESPACE_RE.sub(" ", raw_line).strip()
        if not norm_line:
            continue
        if norm_parts:
            norm_parts.append(" ")
            char_to_line.append(line_no)
        norm_parts.append(norm_line)
        char_to_line.extend([line_no] * len(norm_line))

    full_norm = "".join(norm_parts)
    idx = full_norm.find(target)
    if idx == -1:
        return None
    start_line = char_to_line[idx]
    end_idx = min(len(char_to_line) - 1, idx + len(target) - 1)
    end_line = char_to_line[end_idx]
    return start_line, end_line


def verify_single_citation(
    citation: SavantCitation,
    *,
    manifest_paths: set[str],
    repo_root: Path,
    git_history_log: str,
) -> VerifiedCitation:
    """Verify one citation against manifest and real file contents on disk."""
    rel_path = citation.file_path.strip()
    cleaned_quote = strip_line_prefixes(citation.exact_quote)
    safe_start = max(1, citation.line_start)
    safe_end = max(safe_start, citation.line_end)

    if rel_path not in manifest_paths:
        return VerifiedCitation(
            file_path=rel_path,
            line_start=safe_start,
            line_end=safe_end,
            exact_quote=cleaned_quote,
            role=citation.role,
            match_type=CitationMatchType.UNGROUNDED,
        )

    if rel_path == "__GIT_HISTORY__.log":
        lines = git_history_log.splitlines()
    else:
        target = (repo_root / rel_path).resolve()
        if not target.is_relative_to(repo_root.resolve()) or not target.is_file():
            return VerifiedCitation(
                file_path=rel_path,
                line_start=safe_start,
                line_end=safe_end,
                exact_quote=cleaned_quote,
                role=citation.role,
                match_type=CitationMatchType.UNGROUNDED,
            )
        lines = target.read_text(encoding="utf-8", errors="replace").splitlines()

    # Priority 1: Exact substring within [line_start - 5, line_end + 5]
    span = _find_line_span_in_window(lines, cleaned_quote, safe_start - 5, safe_end + 5)
    if span is not None:
        return VerifiedCitation(
            file_path=rel_path,
            line_start=span[0],
            line_end=span[1],
            exact_quote=cleaned_quote,
            role=citation.role,
            match_type=CitationMatchType.EXACT,
            context_excerpt=_extract_context(lines, span[0], span[1]),
        )

    # Priority 2: Exact substring within [line_start - 30, line_end + 30]
    span = _find_line_span_in_window(lines, cleaned_quote, safe_start - 30, safe_end + 30)
    if span is not None:
        return VerifiedCitation(
            file_path=rel_path,
            line_start=span[0],
            line_end=span[1],
            exact_quote=cleaned_quote,
            role=citation.role,
            match_type=CitationMatchType.WINDOW_SHIFTED,
            context_excerpt=_extract_context(lines, span[0], span[1]),
        )

    # Priority 3: Whitespace-collapsed match anywhere in file
    span = _find_normalized_span(lines, cleaned_quote)
    if span is not None:
        return VerifiedCitation(
            file_path=rel_path,
            line_start=span[0],
            line_end=span[1],
            exact_quote=cleaned_quote,
            role=citation.role,
            match_type=CitationMatchType.NORMALIZED,
            context_excerpt=_extract_context(lines, span[0], span[1]),
        )

    return VerifiedCitation(
        file_path=rel_path,
        line_start=safe_start,
        line_end=safe_end,
        exact_quote=cleaned_quote,
        role=citation.role,
        match_type=CitationMatchType.UNGROUNDED,
    )


def verify_findings_gate1(
    candidates: list[MergedCandidate],
    *,
    manifest: BundleManifest,
    repo_root: Path,
    git_history_log: str = "",
) -> list[FindingRecord]:
    """Run deterministic Gate 1 verification on all candidate findings."""
    manifest_paths = {f.posix_path for f in manifest.included_files}
    results: list[FindingRecord] = []

    for item in candidates:
        cand = item.finding
        verified_violation = verify_single_citation(
            cand.violation_citation,
            manifest_paths=manifest_paths,
            repo_root=repo_root,
            git_history_log=git_history_log,
        )
        verified_conventions = [
            verify_single_citation(
                c,
                manifest_paths=manifest_paths,
                repo_root=repo_root,
                git_history_log=git_history_log,
            )
            for c in cand.convention_citations
        ]

        grounded_conventions = [
            c for c in verified_conventions if c.match_type != CitationMatchType.UNGROUNDED
        ]

        rejection_reason: str | None = None
        if verified_violation.match_type == CitationMatchType.UNGROUNDED:
            rejection_reason = (
                f"Violation citation ungrounded: {verified_violation.file_path}:"
                f"{verified_violation.line_start}"
            )
        elif item.lens_id == LensId.UNWRITTEN_CONVENTIONS and len(grounded_conventions) < 2:
            rejection_reason = (
                f"unwritten_conventions requires >=2 grounded convention citations, "
                f"got {len(grounded_conventions)}"
            )
        elif item.lens_id == LensId.SPEC_VS_CODE_DRIFT and len(grounded_conventions) < 1:
            rejection_reason = "spec_vs_code_drift requires >=1 grounded spec/convention citation"
        elif verified_conventions and len(grounded_conventions) < 1:
            rejection_reason = (
                f"{item.lens_id.value} had {len(verified_conventions)} convention/boundary "
                "citation(s) and all were ungrounded"
            )

        status = Gate1Status.VERIFIED if rejection_reason is None else Gate1Status.REJECTED
        results.append(
            FindingRecord(
                id=f"fnd_{ULID()}",
                lens_id=item.lens_id,
                title=cand.title,
                defect_class=cand.defect_class,
                severity_hint=cand.severity_hint,
                summary=cand.summary,
                why_retrieval_misses_it=cand.why_retrieval_misses_it,
                discovery_count=item.discovery_count,
                responsible_disclosure_required=cand.responsible_disclosure_required,
                violation_citation=verified_violation,
                convention_citations=verified_conventions,
                gate1_status=status,
                gate1_rejection_reason=rejection_reason,
            )
        )

    return results
