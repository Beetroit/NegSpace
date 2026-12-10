"""Fair 15-turn agentic grep/read-file baseline capped at 128K context."""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

from negspace.bench.rag_baseline import BaselineRunOutput
from negspace.clients.subq_savant import SubQSavantClient
from negspace.lenses.registry import LENS_SPECS, SYSTEM_PROMPT
from negspace.packer.token_budget import count_tokens_strict
from negspace.schemas import (
    CallTelemetry,
    LensId,
    SavantCandidateFinding,
    SavantLensResponse,
    assert_subq_strict_schema,
    savant_lens_json_schema,
)

MAX_AGENT_TURNS = 15
AGENT_CONTEXT_CAP_TOKENS = 128_000


class _AgentAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["list_dir", "search_regex", "read_file_lines", "finish"]
    path_or_pattern: str
    start_line: int
    end_line: int


def _agent_action_schema() -> dict[str, object]:
    schema: dict[str, object] = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "action": {
                "type": "string",
                "enum": ["list_dir", "search_regex", "read_file_lines", "finish"],
            },
            "path_or_pattern": {"type": "string"},
            "start_line": {"type": "integer"},
            "end_line": {"type": "integer"},
        },
        "required": ["action", "path_or_pattern", "start_line", "end_line"],
    }
    assert_subq_strict_schema(schema)
    return schema


def _exec_tool(
    repo_root: Path,
    action: _AgentAction,
    visited_files: set[str],
) -> str:
    root = repo_root.resolve()
    if action.action == "list_dir":
        rel = action.path_or_pattern.strip().lstrip("/") or "."
        target = (root / rel).resolve()
        if not target.is_relative_to(root) or not target.is_dir():
            return f"Invalid directory: {rel}"
        entries = sorted(f"{p.name}/" if p.is_dir() else p.name for p in target.iterdir())
        return "\n".join(entries[:120])

    if action.action == "search_regex":
        try:
            pattern = re.compile(action.path_or_pattern)
        except re.error as exc:
            return f"Invalid regex: {exc}"
        hits: list[str] = []
        for fpath in sorted(root.rglob("*")):
            if not fpath.is_file():
                continue
            rel = fpath.relative_to(root).as_posix()
            for idx, line in enumerate(
                fpath.read_text(encoding="utf-8", errors="replace").splitlines(), start=1
            ):
                if pattern.search(line):
                    hits.append(f"{rel}:{idx}: {line[:160]}")
                    visited_files.add(rel)
                    if len(hits) >= 40:
                        return "\n".join(hits)
        return "\n".join(hits) if hits else "(no matches)"

    if action.action == "read_file_lines":
        rel = action.path_or_pattern.strip().lstrip("/")
        target = (root / rel).resolve()
        if not target.is_relative_to(root) or not target.is_file():
            return f"File not found: {rel}"
        visited_files.add(rel)
        lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
        lo = max(1, action.start_line)
        hi = min(len(lines), max(lo, action.end_line))
        return "\n".join(f"L{i}: {lines[i - 1]}" for i in range(lo, hi + 1))

    return ""


async def run_grep_baseline(
    savant: SubQSavantClient,
    *,
    repo_root: Path,
    lenses: list[LensId],
) -> BaselineRunOutput:
    """Run 15-turn agentic grep/read-file baseline capped at 128K tokens."""
    started = time.perf_counter()
    findings: list[tuple[LensId, SavantCandidateFinding]] = []
    calls: list[CallTelemetry] = []
    retrieved_files: dict[LensId, set[str]] = {}
    exhausted: dict[LensId, bool] = {}

    action_schema = _agent_action_schema()
    lens_schema = savant_lens_json_schema()

    for lens_id in lenses:
        spec = LENS_SPECS[lens_id]
        print(f"[GREP-AGENT-128K] Exploring {lens_id.value}...", flush=True)
        visited: set[str] = set()
        transcript: list[str] = [f"Repository root ready. Objective:\n{spec.directive}"]
        hit_budget = False
        finished_early = False

        for turn in range(1, MAX_AGENT_TURNS + 1):
            joined = "\n\n".join(transcript)
            if count_tokens_strict(joined) >= AGENT_CONTEXT_CAP_TOKENS - 4_000:
                hit_budget = True
                break

            step_res = await savant.complete_structured(
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "You are exploring a repository via tools (`list_dir`, `search_regex`, "
                            "`read_file_lines`, or `finish`). Output strictly JSON."
                        ),
                    },
                    {"role": "user", "content": joined},
                ],
                schema_name="grep_agent_step",
                json_schema=action_schema,
                response_model=_AgentAction,
                purpose=f"grep_turn:{lens_id.value}:{turn}",
                estimated_input_tokens=count_tokens_strict(joined),
                reasoning_effort="low",
                max_tokens=8192,
            )
            calls.append(step_res.telemetry)
            act = step_res.parsed
            if act.action == "finish":
                finished_early = True
                break
            tool_out = _exec_tool(repo_root, act, visited)
            transcript.append(
                f"Turn {turn}: {act.action}({act.path_or_pattern}, "
                f"{act.start_line}-{act.end_line})\n{tool_out}"
            )

        retrieved_files[lens_id] = visited
        exhausted[lens_id] = hit_budget or not finished_early

        final_context = "\n\n".join(transcript)
        final_res = await savant.complete_structured(
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": final_context},
                {"role": "user", "content": spec.directive},
            ],
            schema_name="negspace_lens_findings",
            json_schema=lens_schema,
            response_model=SavantLensResponse,
            purpose=f"grep_final:{lens_id.value}",
            estimated_input_tokens=count_tokens_strict(final_context),
            reasoning_effort="high",
        )
        calls.append(final_res.telemetry)
        for item in final_res.parsed.findings:
            findings.append((lens_id, item))

    return BaselineRunOutput(
        findings=findings,
        calls=calls,
        retrieved_files_by_lens=retrieved_files,
        exhausted_by_lens=exhausted,
        latency_s=round(time.perf_counter() - started, 2),
    )
