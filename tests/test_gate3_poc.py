"""Tests for Gate 3 autonomous PoC runner with anti-false-positive sentinel guard."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from negspace.clients.subq_savant import SubQSavantClient
from negspace.config import Settings
from negspace.gates.gate3_poc import verify_finding_gate3
from negspace.sandbox_server import app as sandbox_app
from negspace.schemas import (
    CitationMatchType,
    DefectClass,
    FindingRecord,
    Gate1Status,
    Gate3Status,
    LensId,
    VerifiedCitation,
)


@pytest.mark.asyncio
async def test_gate3_rejects_syntax_error_and_proves_red_green_after_heal(
    tmp_path: Path, test_settings: Settings
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "calc.py").write_text("def discount(p: int) -> int:\n    return p\n", encoding="utf-8")

    finding = FindingRecord(
        id="fnd_calc",
        lens_id=LensId.UNWRITTEN_CONVENTIONS,
        title="Missing discount cap",
        defect_class=DefectClass.UNWRITTEN_CONVENTION_VIOLATION,
        severity_hint=4,
        summary="discount returns full price",
        why_retrieval_misses_it="missing helper call",
        violation_citation=VerifiedCitation(
            file_path="calc.py",
            line_start=1,
            line_end=2,
            exact_quote="def discount(p: int) -> int:\n    return p",
            role="violation",
            match_type=CitationMatchType.EXACT,
        ),
        convention_citations=[],
        gate1_status=Gate1Status.VERIFIED,
    )

    call_idx = 0
    broken_poc = {
        "proof_strategy": "UNIT_REPRO_TEST",
        "runtime": "python",
        "test_filename": "poc_test.py",
        "test_code": "def broken(:",  # SyntaxError -> must NOT count as RED!
        "minimal_patch_target_file": "calc.py",
        "minimal_patch_search": "    return p",
        "minimal_patch_replace": "    return max(0, p - 10)",
        "rationale": "broken first attempt",
    }
    fixed_poc = {
        "proof_strategy": "UNIT_REPRO_TEST",
        "runtime": "python",
        "test_filename": "poc_test.py",
        "test_code": (
            "import sys\n"
            "from calc import discount\n"
            "if discount(100) != 90:\n"
            "    print('NEGSPACE_ASSERTION_FAILED: discount not applied')\n"
            "    sys.exit(1)\n"
            "print('NEGSPACE_INVARIANT_PASSED')\n"
        ),
        "minimal_patch_target_file": "calc.py",
        "minimal_patch_search": "    return p",
        "minimal_patch_replace": "    return max(0, p - 10)",
        "rationale": "valid poc",
    }

    def savant_handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_idx
        call_idx += 1
        payload_obj = broken_poc if call_idx == 1 else fixed_poc
        chunk = json.dumps(
            {
                "choices": [
                    {"delta": {"content": json.dumps(payload_obj)}, "finish_reason": "stop"}
                ],
                "usage": {"prompt_tokens": 500, "completion_tokens": 100},
            }
        )
        return httpx.Response(
            200,
            text=f"data: {chunk}\n\ndata: [DONE]\n\n",
            headers={"content-type": "text/event-stream"},
        )

    async with (
        SubQSavantClient(test_settings, transport=httpx.MockTransport(savant_handler)) as savant,
        httpx.AsyncClient(
            base_url="http://sandbox", transport=httpx.ASGITransport(app=sandbox_app)
        ) as sandbox_client,
    ):
        res, _ = await verify_finding_gate3(
            finding,
            savant=savant,
            sandbox_client=sandbox_client,
            repo_root=repo,
        )

    assert res.status == Gate3Status.VERIFIED_RED_GREEN
    assert res.self_heal_attempts == 1
    assert res.red_exit_code == 1
    assert res.green_exit_code == 0
