"""Tests for Gate 2 AST/structured 1-hop import resolver and Snap 1.3 verdicts."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest

from negspace.clients.subq_snap import SubQSnapClient
from negspace.config import Settings
from negspace.gates.gate2_snap import (
    compute_gate2_verdict,
    resolve_local_imports,
    verify_findings_gate2,
)
from negspace.schemas import (
    CitationMatchType,
    DefectClass,
    FindingRecord,
    Gate1Status,
    Gate2Verdict,
    LensId,
    SnapScoreResult,
    VerifiedCitation,
)


def test_resolve_local_imports_python_and_ts(tmp_path: Path) -> None:
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "pkg" / "guard.py").write_text("def check(): pass\n", encoding="utf-8")
    (tmp_path / "pkg" / "route.py").write_text("from .guard import check\n", encoding="utf-8")

    py_ctx, py_unres = resolve_local_imports("pkg/route.py", tmp_path)
    assert "pkg/guard.py" in py_ctx
    assert py_unres == []

    (tmp_path / "tsconfig.json").write_text(
        '{"compilerOptions":{"paths":{"@/*":["src/*"]}}}', encoding="utf-8"
    )
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "auth.ts").write_text("export const auth = () => true;\n", encoding="utf-8")
    (tmp_path / "src" / "handler.ts").write_text(
        'import { auth } from "@/auth";\nimport { missing } from "./nope";\n',
        encoding="utf-8",
    )

    ts_ctx, ts_unres = resolve_local_imports("src/handler.ts", tmp_path)
    assert "src/auth.ts" in ts_ctx
    assert "./nope" in ts_unres


def test_gate2_verdict_thresholds() -> None:
    confirmed = SnapScoreResult(
        is_real_defect=0.88,
        is_guarded_upstream=0.10,
        is_intentional_exception=0.05,
        is_test_or_example_only=0.02,
        requires_whole_system_context=0.95,
        defect_class=DefectClass.TRUST_AUTH_GAP,
        defect_class_confidence=0.9,
        severity_score=5,
        severity_confidence=0.9,
        latency_ms=120.0,
    )
    assert compute_gate2_verdict(confirmed) == Gate2Verdict.CONFIRMED

    guarded = confirmed.model_copy(update={"is_guarded_upstream": 0.65})
    assert compute_gate2_verdict(guarded) == Gate2Verdict.REJECTED


@pytest.mark.asyncio
async def test_verify_findings_gate2_populates_scores(
    tmp_path: Path, test_settings: Settings
) -> None:
    (tmp_path / "bad.py").write_text("def bad():\n    return 1\n", encoding="utf-8")
    (tmp_path / "good.py").write_text("def good():\n    check()\n    return 1\n", encoding="utf-8")

    finding = FindingRecord(
        id="fnd_1",
        lens_id=LensId.TRUST_AUTH_GAPS,
        title="Missing check",
        defect_class=DefectClass.TRUST_AUTH_GAP,
        severity_hint=4,
        summary="Missing auth check",
        why_retrieval_misses_it="Keyword absent",
        violation_citation=VerifiedCitation(
            file_path="bad.py",
            line_start=1,
            line_end=2,
            exact_quote="def bad():\n    return 1",
            role="violation",
            match_type=CitationMatchType.EXACT,
        ),
        convention_citations=[
            VerifiedCitation(
                file_path="good.py",
                line_start=1,
                line_end=2,
                exact_quote="def good():\n    check()",
                role="convention",
                match_type=CitationMatchType.EXACT,
            )
        ],
        gate1_status=Gate1Status.VERIFIED,
    )

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "answers": {
                    "is_real_defect": {"noul": 0.91},
                    "is_guarded_upstream": {"noul": 0.05},
                    "is_intentional_exception": {"noul": 0.04},
                    "is_test_or_example_only": {"noul": 0.01},
                    "requires_whole_system_context": {"noul": 0.93},
                    "defect_class": {"choice": "trust_auth_gap", "confidence": 0.92},
                    "severity": {"score": 4, "confidence": 0.89, "probabilities": [0, 0, 0, 1, 0]},
                }
            },
        )

    async with SubQSnapClient(test_settings, transport=httpx.MockTransport(handler)) as snap:
        out = await verify_findings_gate2(
            [finding], snap_client=snap, repo_root=tmp_path, settings=test_settings
        )

    assert out[0].gate2 is not None
    assert out[0].gate2.verdict == Gate2Verdict.CONFIRMED
    assert out[0].gate2.packet_tokens < test_settings.snap_hard_packet_cap
