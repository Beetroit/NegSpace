"""Tests for Gate 1 deterministic citation, line-shift, and hallucination rejection."""

from __future__ import annotations

from pathlib import Path

from negspace.gates.gate1_verifier import verify_findings_gate1
from negspace.lenses.runner import MergedCandidate
from negspace.packer.token_budget import pack_repository
from negspace.schemas import (
    CitationMatchType,
    DefectClass,
    Gate1Status,
    LensId,
    SavantCandidateFinding,
    SavantCitation,
)


def _make_candidate(
    *,
    lens_id: LensId,
    v_file: str,
    v_start: int,
    v_end: int,
    v_quote: str,
    convs: list[tuple[str, int, int, str]],
) -> MergedCandidate:
    return MergedCandidate(
        lens_id=lens_id,
        finding=SavantCandidateFinding(
            title="Missing tenant check",
            defect_class=DefectClass.UNWRITTEN_CONVENTION_VIOLATION,
            severity_hint=4,
            summary="Handler omits tenant guard",
            why_retrieval_misses_it="Keyword is absent in violating file",
            violation_citation=SavantCitation(
                file_path=v_file,
                line_start=v_start,
                line_end=v_end,
                exact_quote=v_quote,
                role="violation",
            ),
            convention_citations=[
                SavantCitation(
                    file_path=fp,
                    line_start=ls,
                    line_end=le,
                    exact_quote=q,
                    role="convention",
                )
                for fp, ls, le, q in convs
            ],
            responsible_disclosure_required=True,
        ),
    )


def test_gate1_exact_shifted_and_l_prefix_stripped(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "a.py").write_text("def a():\n    require_tenant()\n    return 1\n", encoding="utf-8")
    (repo / "b.py").write_text("def b():\n    require_tenant()\n    return 2\n", encoding="utf-8")
    (repo / "bad.py").write_text("\n" * 18 + "def bad():\n    return 99\n", encoding="utf-8")

    packed = pack_repository(repo, repo_label="test/repo")
    cand = _make_candidate(
        lens_id=LensId.UNWRITTEN_CONVENTIONS,
        v_file="bad.py",
        v_start=2,  # shifted by ~17 lines -> WINDOW_SHIFTED
        v_end=3,
        v_quote="L0019: def bad():\nL0020:     return 99",
        convs=[
            ("a.py", 1, 2, "L0001: def a():\nL0002:     require_tenant()"),
            ("b.py", 1, 2, "def b():\n    require_tenant()"),
        ],
    )

    verified = verify_findings_gate1([cand], manifest=packed.manifest, repo_root=repo)
    assert len(verified) == 1
    f = verified[0]
    assert f.gate1_status == Gate1Status.VERIFIED
    assert f.violation_citation.match_type == CitationMatchType.WINDOW_SHIFTED
    assert f.violation_citation.line_start == 19
    assert f.convention_citations[0].match_type == CitationMatchType.EXACT


def test_gate1_rejects_hallucinated_quote_and_insufficient_conventions(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "a.py").write_text("def a():\n    require_tenant()\n", encoding="utf-8")
    (repo / "bad.py").write_text("def bad():\n    return 1\n", encoding="utf-8")

    packed = pack_repository(repo, repo_label="test/repo")
    hallucinated = _make_candidate(
        lens_id=LensId.UNWRITTEN_CONVENTIONS,
        v_file="bad.py",
        v_start=1,
        v_end=2,
        v_quote="def nonexistent_fn(): pass",
        convs=[("a.py", 1, 2, "def a():\n    require_tenant()")],
    )
    too_few_convs = _make_candidate(
        lens_id=LensId.UNWRITTEN_CONVENTIONS,
        v_file="bad.py",
        v_start=1,
        v_end=2,
        v_quote="def bad():\n    return 1",
        convs=[("a.py", 1, 2, "def a():\n    require_tenant()")],
    )

    verified = verify_findings_gate1(
        [hallucinated, too_few_convs], manifest=packed.manifest, repo_root=repo
    )
    assert verified[0].gate1_status == Gate1Status.REJECTED
    assert "ungrounded" in (verified[0].gate1_rejection_reason or "").lower()
    assert verified[1].gate1_status == Gate1Status.REJECTED
    assert ">=2 grounded" in (verified[1].gate1_rejection_reason or "")
