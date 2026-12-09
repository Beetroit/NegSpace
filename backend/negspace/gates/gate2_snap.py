"""Gate 2 — AST/structured 1-hop import resolver & concurrent SubQ Snap 1.3 triage."""

from __future__ import annotations

import ast
import asyncio
import json
import re
from pathlib import Path

from negspace.clients.subq_snap import SubQSnapClient
from negspace.config import Settings
from negspace.packer.token_budget import count_tokens_strict
from negspace.schemas import (
    CitationMatchType,
    DefectClass,
    FindingRecord,
    Gate1Status,
    Gate2Result,
    Gate2Verdict,
    SnapScoreResult,
    VerifiedCitation,
)

MAX_ONE_HOP_TOKENS = 30_000
TS_JS_IMPORT_RE = re.compile(
    r"""(?:import|export)\s+(?:[^'"]*?\s+from\s+)?['"]([^'"]+)['"]|require\(\s*['"]([^'"]+)['"]\s*\)"""
)
GO_IMPORT_RE = re.compile(r'^\s*(?:[A-Za-z_]\w*\s+)?"([^"]+)"', re.MULTILINE)
RUST_MOD_RE = re.compile(r"^\s*(?:pub\s+)?mod\s+([A-Za-z_]\w*)\s*;", re.MULTILINE)


def _load_tsconfig_paths(repo_root: Path) -> dict[str, list[str]]:
    tsconfig = repo_root / "tsconfig.json"
    if not tsconfig.is_file():
        return {}
    try:
        raw = json.loads(tsconfig.read_text(encoding="utf-8"))
        compiler_opts = raw.get("compilerOptions", {})
        paths = compiler_opts.get("paths", {})
        if isinstance(paths, dict):
            return {
                str(k): [str(v) for v in vals]
                for k, vals in paths.items()
                if isinstance(vals, list)
            }
    except (OSError, json.JSONDecodeError):
        return {}
    return {}


def _resolve_ts_specifier(
    spec: str,
    source_dir: Path,
    repo_root: Path,
    tsconfig_paths: dict[str, list[str]],
) -> Path | None:
    candidates: list[Path] = []
    if spec.startswith("."):
        candidates.append((source_dir / spec).resolve())
    else:
        for pattern, targets in tsconfig_paths.items():
            prefix = pattern.rstrip("*")
            if spec.startswith(prefix):
                suffix = spec[len(prefix) :]
                for target in targets:
                    base_target = target.rstrip("*").lstrip("./")
                    candidates.append((repo_root / f"{base_target}{suffix}").resolve())

    exts = ("", ".ts", ".tsx", ".js", ".jsx", ".mts", ".cts")
    for base in candidates:
        for ext in exts:
            p = Path(f"{base}{ext}")
            if p.is_file() and p.is_relative_to(repo_root):
                return p
        for idx_name in ("index.ts", "index.tsx", "index.js", "index.jsx"):
            idx = base / idx_name
            if idx.is_file() and idx.is_relative_to(repo_root):
                return idx
    return None


def _resolve_python_imports(
    source_file: Path,
    source_text: str,
    repo_root: Path,
) -> tuple[list[Path], list[str]]:
    resolved: list[Path] = []
    unresolved: list[str] = []
    try:
        tree = ast.parse(source_text)
    except SyntaxError:
        return resolved, [f"{source_file.name}:syntax_error"]

    def _probe_module(mod_parts: list[str], base_dir: Path) -> Path | None:
        if not mod_parts:
            return None
        direct = (base_dir.joinpath(*mod_parts)).with_suffix(".py").resolve()
        if direct.is_file() and direct.is_relative_to(repo_root):
            return direct
        pkg_init = (base_dir.joinpath(*mod_parts) / "__init__.py").resolve()
        if pkg_init.is_file() and pkg_init.is_relative_to(repo_root):
            return pkg_init
        return None

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                parts = alias.name.split(".")
                found = _probe_module(parts, repo_root) or _probe_module(
                    parts, repo_root / "backend"
                )
                if found is not None:
                    resolved.append(found)
        elif isinstance(node, ast.ImportFrom):
            base_dir = source_file.parent
            if node.level > 0:
                for _ in range(node.level - 1):
                    base_dir = base_dir.parent
                mod_parts = node.module.split(".") if node.module else []
                found = _probe_module(mod_parts, base_dir)
                if found is None and node.names:
                    for alias in node.names:
                        sub = _probe_module([*mod_parts, alias.name], base_dir)
                        if sub is not None:
                            resolved.append(sub)
                elif found is not None:
                    resolved.append(found)
                else:
                    unresolved.append(f".{'.' * (node.level - 1)}{node.module or ''}")
            elif node.module:
                parts = node.module.split(".")
                found = _probe_module(parts, repo_root) or _probe_module(
                    parts, repo_root / "backend"
                )
                if found is not None:
                    resolved.append(found)

    return resolved, unresolved


def resolve_local_imports(
    violating_rel_path: str,
    repo_root: Path,
) -> tuple[dict[str, str], list[str]]:
    """Resolve 1-hop local helper/middleware files imported by `violating_rel_path`."""
    resolved_root = repo_root.resolve()
    target = (resolved_root / violating_rel_path).resolve()
    if not target.is_relative_to(resolved_root) or not target.is_file():
        return {}, [violating_rel_path]

    text = target.read_text(encoding="utf-8", errors="replace")
    ext = target.suffix.lower()
    candidate_paths: list[Path] = []
    unresolved: list[str] = []

    if ext == ".py":
        candidate_paths, unresolved = _resolve_python_imports(target, text, resolved_root)
    elif ext in {".ts", ".tsx", ".js", ".jsx", ".mts", ".cts"}:
        tsconfig_paths = _load_tsconfig_paths(resolved_root)
        for m1, m2 in TS_JS_IMPORT_RE.findall(text):
            spec = m1 or m2
            if not spec:
                continue
            found = _resolve_ts_specifier(spec, target.parent, resolved_root, tsconfig_paths)
            if found is not None:
                candidate_paths.append(found)
            elif spec.startswith(".") or spec.startswith("@/"):
                unresolved.append(spec)
    elif ext == ".go":
        for pkg_path in GO_IMPORT_RE.findall(text):
            local_dir = (resolved_root / pkg_path.split("/")[-1]).resolve()
            if local_dir.is_dir() and local_dir.is_relative_to(resolved_root):
                candidate_paths.extend(sorted(local_dir.glob("*.go"))[:3])
    elif ext == ".rs":
        for mod_name in RUST_MOD_RE.findall(text):
            rs_file = (target.parent / f"{mod_name}.rs").resolve()
            rs_mod = (target.parent / mod_name / "mod.rs").resolve()
            if rs_file.is_file() and rs_file.is_relative_to(resolved_root):
                candidate_paths.append(rs_file)
            elif rs_mod.is_file() and rs_mod.is_relative_to(resolved_root):
                candidate_paths.append(rs_mod)

    context_map: dict[str, str] = {}
    used_tokens = 0
    seen: set[Path] = {target}
    for path in candidate_paths:
        if path in seen:
            continue
        seen.add(path)
        rel = path.relative_to(resolved_root).as_posix()
        content = path.read_text(encoding="utf-8", errors="replace")
        toks = count_tokens_strict(content)
        if used_tokens + toks > MAX_ONE_HOP_TOKENS:
            break
        context_map[rel] = content
        used_tokens += toks

    return context_map, sorted(set(unresolved))


def _read_window(repo_root: Path, rel_path: str, start: int, end: int, radius: int) -> str:
    if rel_path == "__GIT_HISTORY__.log":
        return ""
    target = (repo_root / rel_path).resolve()
    if not target.is_relative_to(repo_root.resolve()) or not target.is_file():
        return ""
    lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
    lo = max(1, start - radius)
    hi = min(len(lines), end + radius)
    return "\n".join(f"L{idx}: {lines[idx - 1]}" for idx in range(lo, hi + 1))


def build_verification_packet(
    finding: FindingRecord,
    *,
    repo_root: Path,
    max_tokens: int,
) -> tuple[dict[str, object], int, list[str]]:
    """Assemble a compact <180K-token Verification Packet for `subq-snap-1.3`."""
    grounded_convs: list[VerifiedCitation] = [
        c for c in finding.convention_citations if c.match_type != CitationMatchType.UNGROUNDED
    ]
    one_hop, unresolved = resolve_local_imports(finding.violation_citation.file_path, repo_root)

    def _assemble(radius: int, include_one_hop: bool) -> dict[str, object]:
        return {
            "finding_id": finding.id,
            "lens_id": finding.lens_id.value,
            "title": finding.title,
            "summary": finding.summary,
            "why_retrieval_misses_it": finding.why_retrieval_misses_it,
            "violation": {
                "file_path": finding.violation_citation.file_path,
                "line_start": finding.violation_citation.line_start,
                "line_end": finding.violation_citation.line_end,
                "exact_quote": finding.violation_citation.exact_quote,
                "context": _read_window(
                    repo_root,
                    finding.violation_citation.file_path,
                    finding.violation_citation.line_start,
                    finding.violation_citation.line_end,
                    radius,
                ),
            },
            "conventions_or_specs": [
                {
                    "file_path": c.file_path,
                    "line_start": c.line_start,
                    "line_end": c.line_end,
                    "role": c.role,
                    "exact_quote": c.exact_quote,
                    "context": _read_window(
                        repo_root, c.file_path, c.line_start, c.line_end, radius
                    ),
                }
                for c in grounded_convs[:8]
            ],
            "one_hop_local_context": one_hop if include_one_hop else {},
        }

    for radius, include_hop in ((60, True), (60, False), (30, False), (10, False)):
        packet = _assemble(radius, include_hop)
        tokens = count_tokens_strict(json.dumps(packet))
        if tokens <= max_tokens:
            return packet, tokens, unresolved

    # Final tight cap if conventions list is very large
    packet = _assemble(10, False)
    packet["conventions_or_specs"] = [
        {
            "file_path": c.file_path,
            "line_start": c.line_start,
            "line_end": c.line_end,
            "exact_quote": c.exact_quote[:1000],
        }
        for c in grounded_convs[:4]
    ]
    tokens = count_tokens_strict(json.dumps(packet))
    return packet, tokens, unresolved


def compute_gate2_verdict(scores: SnapScoreResult) -> Gate2Verdict:
    """Compute deterministic Gate 2 verdict from Snap 1.3 calibrated scores."""
    if scores.defect_class == DefectClass.FALSE_POSITIVE:
        return Gate2Verdict.REJECTED
    if (
        scores.is_real_defect >= 0.72
        and scores.is_guarded_upstream <= 0.35
        and scores.is_intentional_exception <= 0.35
        and scores.is_test_or_example_only <= 0.30
    ):
        return Gate2Verdict.CONFIRMED
    if scores.is_real_defect >= 0.45 and scores.is_guarded_upstream <= 0.55:
        return Gate2Verdict.BORDERLINE
    return Gate2Verdict.REJECTED


async def verify_findings_gate2(
    findings: list[FindingRecord],
    *,
    snap_client: SubQSnapClient,
    repo_root: Path,
    settings: Settings,
) -> list[FindingRecord]:
    """Run concurrent Gate 2 Snap 1.3 verification on all Gate-1-verified findings."""

    async def _evaluate_one(finding: FindingRecord) -> None:
        if finding.gate1_status != Gate1Status.VERIFIED:
            return
        packet, tokens, unresolved = build_verification_packet(
            finding,
            repo_root=repo_root,
            max_tokens=settings.snap_hard_packet_cap,
        )
        scores = await snap_client.evaluate_packet(packet, estimated_tokens=tokens)
        verdict = compute_gate2_verdict(scores)
        finding.gate2 = Gate2Result(
            verdict=verdict,
            packet_tokens=tokens,
            unresolved_imports=unresolved,
            scores=scores,
        )

    await asyncio.gather(*(_evaluate_one(f) for f in findings))
    return findings
