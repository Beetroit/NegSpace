"""Gate 3 — Autonomous executable PoC generator + RED->GREEN sandbox verifier."""

from __future__ import annotations

import difflib
from pathlib import Path

import httpx

from negspace.clients.subq_savant import SubQSavantClient
from negspace.config import Settings
from negspace.gates.gate2_snap import resolve_local_imports
from negspace.packer.token_budget import count_tokens_strict
from negspace.sandbox_server import SandboxExecuteRequest, SandboxExecuteResponse
from negspace.schemas import (
    CallTelemetry,
    FindingRecord,
    Gate2Verdict,
    Gate3Result,
    Gate3Status,
    ProofStrategy,
    SavantPoCResponse,
    savant_poc_json_schema,
)

RED_SENTINEL = "NEGSPACE_ASSERTION_FAILED"
GREEN_SENTINEL = "NEGSPACE_INVARIANT_PASSED"
MAX_SELF_HEAL_ITERS = 2
MAX_POC_PROMPT_TOKENS = 60_000


def _build_unified_diff(target_file: str, search: str, replace: str) -> str:
    if not target_file or not search:
        return ""
    diff_lines = difflib.unified_diff(
        search.splitlines(keepends=True),
        replace.splitlines(keepends=True),
        fromfile=f"a/{target_file}",
        tofile=f"b/{target_file}",
    )
    return "".join(diff_lines)


def _focused_poc_context(finding: FindingRecord, repo_root: Path) -> str:
    v_path = (repo_root / finding.violation_citation.file_path).resolve()
    parts: list[str] = []
    if v_path.is_file() and v_path.is_relative_to(repo_root.resolve()):
        parts.append(
            f"=== VIOLATING FILE: {finding.violation_citation.file_path} ===\n"
            + v_path.read_text(encoding="utf-8", errors="replace")
        )
    one_hop, _ = resolve_local_imports(finding.violation_citation.file_path, repo_root)
    for rel, content in one_hop.items():
        candidate = "\n\n".join([*parts, f"=== LOCAL IMPORT: {rel} ===\n{content}"])
        if count_tokens_strict(candidate) <= MAX_POC_PROMPT_TOKENS - 6_000:
            parts.append(f"=== LOCAL IMPORT: {rel} ===\n{content}")
    return "\n\n".join(parts)


async def _call_sandbox(
    sandbox_client: httpx.AsyncClient,
    req: SandboxExecuteRequest,
) -> SandboxExecuteResponse:
    resp = await sandbox_client.post("/execute", json=req.model_dump())
    resp.raise_for_status()
    return SandboxExecuteResponse.model_validate(resp.json())


async def verify_finding_gate3(
    finding: FindingRecord,
    *,
    savant: SubQSavantClient,
    sandbox_client: httpx.AsyncClient,
    repo_root: Path,
    repo_rel_dir: str | None = None,
) -> tuple[Gate3Result, list[CallTelemetry]]:
    """Generate and execute a RED->GREEN PoC test for a Gate-2 CONFIRMED finding."""
    telemetries: list[CallTelemetry] = []
    schema = savant_poc_json_schema()
    focused_ctx = _focused_poc_context(finding, repo_root)

    prompt = (
        f"Finding: {finding.title}\n"
        f"Summary: {finding.summary}\n"
        f"Violating citation: {finding.violation_citation.file_path}:"
        f"{finding.violation_citation.line_start}-{finding.violation_citation.line_end}\n\n"
        "Write a standalone executable PoC test (`python` or `node`) that proves this bug.\n"
        "AIR-GAPPED SANDBOX RULES (CRITICAL — NO INTERNET, NO node_modules):\n"
        "- NEVER import uninstalled third-party packages (e.g., `zod`, `hono`, `ai`, `express`, "
        "`pytest`, `fastapi`). The cloned target repo has NO `node_modules` or external venv.\n"
        "- Use ONLY Node 24 built-ins (`node:assert`, `node:fs`, `node:test`, `node:path`) or "
        "Python 3.13 stdlib (`unittest`, `ast`, `pathlib`, `re`, `json`).\n"
        "- Either import pure zero-external-dep local modules OR deterministically isolate and "
        "execute the exact defective function/contract from the cited file.\n"
        "STRICT SENTINEL RULES:\n"
        f"1. When the bug IS present (unpatched), print `{RED_SENTINEL}: <detail>` and exit != 0.\n"
        f"2. When the bug is FIXED (patched), print `{GREEN_SENTINEL}` and exit 0.\n"
        "3. Provide `minimal_patch_target_file`, `minimal_patch_search` (verbatim substring), "
        "and `minimal_patch_replace`.\n"
        "4. If the bug strictly requires external infra/services unavailable in an air-gapped "
        "sandbox, set `proof_strategy='STATIC_ONLY_UNRUNNABLE'`.\n\n"
        f"{focused_ctx}"
    )

    messages: list[dict[str, object]] = [
        {
            "role": "system",
            "content": "You are NegSpace's autonomous executable proof engineer.",
        },
        {"role": "user", "content": prompt},
    ]

    gen_result = await savant.complete_structured(
        messages=messages,
        schema_name="negspace_poc_plan",
        json_schema=schema,
        response_model=SavantPoCResponse,
        purpose=f"gate3_poc:{finding.id}",
        estimated_input_tokens=count_tokens_strict(prompt),
        reasoning_effort="high",
    )
    telemetries.append(gen_result.telemetry)
    poc = gen_result.parsed

    if poc.proof_strategy == ProofStrategy.STATIC_ONLY_UNRUNNABLE:
        return (
            Gate3Result(
                status=Gate3Status.SNAP_VERIFIED_STATIC,
                proof_strategy=poc.proof_strategy,
            ),
            telemetries,
        )

    repo_dir_kwargs: dict[str, str] = (
        {"repo_rel_dir": repo_rel_dir} if repo_rel_dir else {"repo_abs_dir": str(repo_root)}
    )

    # Step A: RED check with up to 2 self-heal iterations on syntax/import errors
    red_resp: SandboxExecuteResponse | None = None
    self_heals = 0
    for attempt in range(MAX_SELF_HEAL_ITERS + 1):
        red_req = SandboxExecuteRequest(
            **repo_dir_kwargs,
            runtime=poc.runtime,
            test_filename=poc.test_filename,
            test_code=poc.test_code,
        )
        try:
            red_resp = await _call_sandbox(sandbox_client, red_req)
        except httpx.HTTPStatusError:
            return (
                Gate3Result(
                    status=Gate3Status.SNAP_VERIFIED_STATIC,
                    proof_strategy=poc.proof_strategy,
                    runtime=poc.runtime,
                    test_filename=poc.test_filename,
                    test_code=poc.test_code,
                    self_heal_attempts=self_heals,
                ),
                telemetries,
            )
        combined = f"{red_resp.stdout}\n{red_resp.stderr}"
        if red_resp.exit_code != 0 and RED_SENTINEL in combined:
            break
        if attempt >= MAX_SELF_HEAL_ITERS:
            return (
                Gate3Result(
                    status=Gate3Status.SNAP_VERIFIED_STATIC,
                    proof_strategy=poc.proof_strategy,
                    runtime=poc.runtime,
                    test_filename=poc.test_filename,
                    test_code=poc.test_code,
                    red_exit_code=red_resp.exit_code,
                    red_stdout=red_resp.stdout,
                    red_stderr=red_resp.stderr,
                    self_heal_attempts=self_heals,
                    duration_ms=red_resp.duration_ms,
                ),
                telemetries,
            )
        self_heals += 1
        heal_msg = (
            f"The PoC exited with code {red_resp.exit_code} without `{RED_SENTINEL}`.\n"
            f"STDOUT:\n{red_resp.stdout}\nSTDERR:\n{red_resp.stderr}\n"
            "Fix imports, syntax, or harness setup and return the corrected JSON."
        )
        heal_res = await savant.complete_structured(
            messages=[
                *messages,
                {"role": "assistant", "content": gen_result.raw_content},
                {"role": "user", "content": heal_msg},
            ],
            schema_name="negspace_poc_plan",
            json_schema=schema,
            response_model=SavantPoCResponse,
            purpose=f"gate3_heal:{finding.id}:{self_heals}",
            estimated_input_tokens=count_tokens_strict(prompt + heal_msg),
            reasoning_effort="low",
        )
        telemetries.append(heal_res.telemetry)
        poc = heal_res.parsed

    assert red_resp is not None

    # Step B: GREEN check if minimal patch provided
    if poc.minimal_patch_target_file and poc.minimal_patch_search:
        green_req = SandboxExecuteRequest(
            **repo_dir_kwargs,
            runtime=poc.runtime,
            test_filename=poc.test_filename,
            test_code=poc.test_code,
            patch_target_file=poc.minimal_patch_target_file,
            patch_search=poc.minimal_patch_search,
            patch_replace=poc.minimal_patch_replace,
        )
        try:
            green_resp = await _call_sandbox(sandbox_client, green_req)
        except httpx.HTTPStatusError:
            return (
                Gate3Result(
                    status=Gate3Status.VERIFIED_RED_ONLY,
                    proof_strategy=poc.proof_strategy,
                    runtime=poc.runtime,
                    test_filename=poc.test_filename,
                    test_code=poc.test_code,
                    red_exit_code=red_resp.exit_code,
                    red_stdout=red_resp.stdout,
                    red_stderr=red_resp.stderr,
                    self_heal_attempts=self_heals,
                    duration_ms=red_resp.duration_ms,
                ),
                telemetries,
            )

        green_combined = f"{green_resp.stdout}\n{green_resp.stderr}"
        patch_diff = _build_unified_diff(
            poc.minimal_patch_target_file, poc.minimal_patch_search, poc.minimal_patch_replace
        )
        if green_resp.exit_code == 0 and GREEN_SENTINEL in green_combined:
            return (
                Gate3Result(
                    status=Gate3Status.VERIFIED_RED_GREEN,
                    proof_strategy=poc.proof_strategy,
                    runtime=poc.runtime,
                    test_filename=poc.test_filename,
                    test_code=poc.test_code,
                    patch_diff=patch_diff,
                    red_exit_code=red_resp.exit_code,
                    red_stdout=red_resp.stdout,
                    red_stderr=red_resp.stderr,
                    green_exit_code=green_resp.exit_code,
                    green_stdout=green_resp.stdout,
                    green_stderr=green_resp.stderr,
                    self_heal_attempts=self_heals,
                    duration_ms=red_resp.duration_ms + green_resp.duration_ms,
                ),
                telemetries,
            )
        return (
            Gate3Result(
                status=Gate3Status.VERIFIED_RED_ONLY,
                proof_strategy=poc.proof_strategy,
                runtime=poc.runtime,
                test_filename=poc.test_filename,
                test_code=poc.test_code,
                patch_diff=patch_diff,
                red_exit_code=red_resp.exit_code,
                red_stdout=red_resp.stdout,
                red_stderr=red_resp.stderr,
                green_exit_code=green_resp.exit_code,
                green_stdout=green_resp.stdout,
                green_stderr=green_resp.stderr,
                self_heal_attempts=self_heals,
                duration_ms=red_resp.duration_ms + green_resp.duration_ms,
            ),
            telemetries,
        )

    return (
        Gate3Result(
            status=Gate3Status.VERIFIED_RED_ONLY,
            proof_strategy=poc.proof_strategy,
            runtime=poc.runtime,
            test_filename=poc.test_filename,
            test_code=poc.test_code,
            red_exit_code=red_resp.exit_code,
            red_stdout=red_resp.stdout,
            red_stderr=red_resp.stderr,
            self_heal_attempts=self_heals,
            duration_ms=red_resp.duration_ms,
        ),
        telemetries,
    )


async def run_gate3_for_top_findings(
    findings: list[FindingRecord],
    *,
    savant: SubQSavantClient,
    settings: Settings,
    repo_root: Path,
    repo_rel_dir: str | None = None,
    max_poc: int = 10,
    sandbox_transport: httpx.AsyncBaseTransport | None = None,
) -> tuple[list[FindingRecord], list[CallTelemetry]]:
    """Run Gate 3 PoC verification on top `CONFIRMED` findings."""
    confirmed = [
        f
        for f in findings
        if f.gate2 is not None and f.gate2.verdict == Gate2Verdict.CONFIRMED and f.gate2.scores
    ]
    confirmed.sort(
        key=lambda f: (
            (f.gate2.scores.severity_score * f.gate2.scores.is_real_defect)
            if (f.gate2 and f.gate2.scores)
            else 0.0
        ),
        reverse=True,
    )

    all_telemetry: list[CallTelemetry] = []
    async with httpx.AsyncClient(
        base_url=settings.negspace_sandbox_url.rstrip("/"),
        timeout=httpx.Timeout(connect=10.0, read=60.0, write=30.0, pool=10.0),
        transport=sandbox_transport,
    ) as sandbox_client:
        for finding in confirmed[:max_poc]:
            res, tels = await verify_finding_gate3(
                finding,
                savant=savant,
                sandbox_client=sandbox_client,
                repo_root=repo_root,
                repo_rel_dir=repo_rel_dir,
            )
            finding.gate3 = res
            all_telemetry.extend(tels)

    return findings, all_telemetry
