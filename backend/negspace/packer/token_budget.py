"""Deterministic tiered packer with strict `o200k_base` token budgeting."""

from __future__ import annotations

import hashlib
import math
import os
from dataclasses import dataclass
from pathlib import Path

import tiktoken

from negspace.schemas import BundleFileEntry, BundleManifest, ExcludedFileEntry

SAFETY_MULTIPLIER = 1.12
MAX_FILE_BYTES = 400 * 1024  # 400 KB

EXCLUDED_DIRS = frozenset(
    {
        ".git",
        "node_modules",
        ".venv",
        "venv",
        "__pycache__",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
        ".pyrefly",
        ".next",
        "dist",
        "build",
        "out",
        "target",
        "coverage",
        ".turbo",
        "vendor",
        ".idea",
        ".vscode",
    }
)

LOCKFILES = frozenset(
    {
        "package-lock.json",
        "pnpm-lock.yaml",
        "yarn.lock",
        "bun.lockb",
        "bun.lock",
        "Cargo.lock",
        "poetry.lock",
        "uv.lock",
        "go.sum",
    }
)

TIER1_EXTS = frozenset(
    {
        ".ts",
        ".tsx",
        ".js",
        ".jsx",
        ".py",
        ".go",
        ".rs",
        ".java",
        ".rb",
        ".sql",
        ".graphql",
        ".proto",
        ".sol",
    }
)

TIER2_EXTS = frozenset({".md", ".mdx", ".rst"})
TIER2_PREFIXES = ("readme", "contributing", "security", "changelog", "openapi", "swagger", "schema")

TIER3_NAMES = frozenset({"package.json", "pyproject.toml"})

_ENCODER: tiktoken.Encoding | None = None


def _get_encoder() -> tiktoken.Encoding:
    global _ENCODER
    if _ENCODER is None:
        _ENCODER = tiktoken.get_encoding("o200k_base")
    return _ENCODER


def count_tokens_strict(text: str) -> int:
    """Count tokens using `o200k_base` with 1.12x safety multiplier (no fallback)."""
    raw = len(_get_encoder().encode(text, disallowed_special=()))
    return int(math.ceil(raw * SAFETY_MULTIPLIER))


def _is_secret_file(name_lower: str) -> bool:
    if name_lower == ".env.example":
        return False
    if name_lower == ".env" or name_lower.startswith(".env."):
        return True
    if name_lower.endswith((".pem", ".key")) or name_lower.startswith("id_rsa"):
        return True
    return "secret" in name_lower


def _is_excluded_file(rel_posix: str, path: Path) -> str | None:
    name = path.name
    name_lower = name.lower()
    if name in LOCKFILES:
        return "excluded_lockfile"
    if name_lower.endswith((".min.js", ".min.css", ".map")):
        return "excluded_minified"
    if _is_secret_file(name_lower):
        return "excluded_secret"
    size = path.stat().st_size
    if size > MAX_FILE_BYTES:
        return "excluded_oversize"
    with path.open("rb") as fh:
        head = fh.read(8192)
    if b"\x00" in head:
        return "excluded_binary"
    return None


def _classify_tier(rel_posix: str) -> int | None:
    lower = rel_posix.lower()
    parts = lower.split("/")
    name = parts[-1]
    stem_ext = Path(name)
    ext = stem_ext.suffix

    # Tier 5: Tests (checked first so test files are trimmed before core code/docs)
    if (
        "__tests__" in parts
        or "test" in name
        or "spec" in name
        or any(p in {"tests", "test", "__tests__"} for p in parts[:-1])
    ) and ext in TIER1_EXTS:
        return 5

    # Tier 1: Primary source code
    if ext in TIER1_EXTS:
        return 1

    # Tier 2: Docs, specs, API contracts
    if (ext in TIER2_EXTS or any(name.startswith(p) for p in TIER2_PREFIXES)) and ext in {
        ".md",
        ".mdx",
        ".rst",
        ".yaml",
        ".yml",
        ".json",
        ".txt",
        "",
    }:
        return 2

    # Tier 3: Infra, CI/CD, config
    if (
        name.startswith("dockerfile")
        or name.startswith("docker-compose")
        or ".github/workflows/" in lower
        or ext == ".tf"
        or name in TIER3_NAMES
        or (name.startswith("tsconfig") and ext == ".json")
    ):
        return 3

    return None


def format_line_indexed_file(rel_posix: str, tier: int, content: str) -> tuple[str, int]:
    """Wrap file content with deterministic L0001 line-indexed framing."""
    lines = content.splitlines()
    width = max(4, len(str(len(lines))))
    numbered = [f"L{idx:0{width}d}: {line}" for idx, line in enumerate(lines, start=1)]
    body = "\n".join(numbered)
    framed = (
        f"=== FILE: {rel_posix} (tier={tier}, lines={len(lines)}) ===\n"
        f"{body}\n"
        f"=== END FILE: {rel_posix} ===\n"
    )
    return framed, len(lines)


@dataclass(frozen=True, slots=True)
class PackedBundle:
    """Deterministic packed whole-system bundle and its manifest."""

    bundle_text: str
    manifest: BundleManifest


def pack_repository(
    root_path: Path,
    *,
    repo_label: str,
    commit_sha: str | None = None,
    git_history_log: str = "",
    max_token_budget: int = 3_650_000,
) -> PackedBundle:
    """Deterministically pack a repository into a single line-indexed context bundle."""
    candidates: list[tuple[int, str, Path]] = []
    excluded: list[ExcludedFileEntry] = []

    for dirpath, dirnames, filenames in os.walk(root_path, followlinks=False):
        dirnames[:] = sorted(d for d in dirnames if d not in EXCLUDED_DIRS)
        current = Path(dirpath)
        for fname in sorted(filenames):
            fpath = current / fname
            if fpath.is_symlink():
                rel = fpath.relative_to(root_path).as_posix()
                excluded.append(ExcludedFileEntry(posix_path=rel, reason="excluded_symlink"))
                continue
            rel_posix = fpath.relative_to(root_path).as_posix()
            reason = _is_excluded_file(rel_posix, fpath)
            if reason is not None:
                excluded.append(ExcludedFileEntry(posix_path=rel_posix, reason=reason))
                continue
            tier = _classify_tier(rel_posix)
            if tier is None:
                excluded.append(
                    ExcludedFileEntry(posix_path=rel_posix, reason="excluded_untracked_type")
                )
                continue
            candidates.append((tier, rel_posix, fpath))

    # Strict UTF-8 lexicographical sort by (tier, posix_rel_path)
    candidates.sort(key=lambda item: (item[0], item[1].encode("utf-8")))

    included_entries: list[BundleFileEntry] = []
    framed_chunks: list[str] = []
    tier_tokens: dict[str, int] = {"1": 0, "2": 0, "3": 0, "4": 0, "5": 0}
    total_tokens = 0
    git_inserted = False

    def _try_add_artifact(rel_posix: str, tier: int, raw_text: str) -> bool:
        nonlocal total_tokens
        framed, line_count = format_line_indexed_file(rel_posix, tier, raw_text)
        tokens = count_tokens_strict(framed)
        if total_tokens + tokens > max_token_budget:
            excluded.append(ExcludedFileEntry(posix_path=rel_posix, reason="excluded_budget"))
            return False
        framed_chunks.append(framed)
        total_tokens += tokens
        tier_tokens[str(tier)] += tokens
        raw_bytes = raw_text.encode("utf-8")
        included_entries.append(
            BundleFileEntry(
                posix_path=rel_posix,
                tier=tier,
                lines=line_count,
                bytes_size=len(raw_bytes),
                estimated_tokens=tokens,
                sha256=hashlib.sha256(raw_bytes).hexdigest(),
            )
        )
        return True

    for tier, rel_posix, fpath in candidates:
        if tier == 5 and not git_inserted and git_history_log.strip():
            _try_add_artifact("__GIT_HISTORY__.log", 4, git_history_log)
            git_inserted = True
        try:
            text = fpath.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            excluded.append(ExcludedFileEntry(posix_path=rel_posix, reason="excluded_non_utf8"))
            continue
        _try_add_artifact(rel_posix, tier, text)

    if not git_inserted and git_history_log.strip():
        _try_add_artifact("__GIT_HISTORY__.log", 4, git_history_log)

    bundle_text = "\n".join(framed_chunks)
    bundle_hash = hashlib.sha256(bundle_text.encode("utf-8")).hexdigest()
    excluded.sort(key=lambda e: e.posix_path.encode("utf-8"))

    manifest = BundleManifest(
        repo_label=repo_label,
        commit_sha=commit_sha,
        bundle_hash=bundle_hash,
        total_tokens=total_tokens,
        max_token_budget=max_token_budget,
        tier_tokens=tier_tokens,
        included_files=included_entries,
        excluded_files=excluded,
    )
    return PackedBundle(bundle_text=bundle_text, manifest=manifest)
