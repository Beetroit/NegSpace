"""Repository loader with SSRF protection, shallow git cloning, and path allowlisting."""

from __future__ import annotations

import asyncio
import ipaddress
import re
import shutil
import socket
import subprocess
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

from negspace.config import Settings

GITHUB_HTTPS_RE = re.compile(
    r"^https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$"
)


class RepoAccessError(ValueError):
    """Raised when a repository URL or local path fails security or validation checks."""


@dataclass(frozen=True, slots=True)
class LoadedRepo:
    """Resolved repository root on disk with deterministic metadata."""

    repo_label: str
    root_path: Path
    commit_sha: str | None
    git_history_log: str
    repo_url: str | None


def validate_public_github_url(repo_url: str) -> tuple[str, str, str]:
    """Validate an HTTPS GitHub URL and guard against SSRF to private/internal IPs."""
    cleaned = repo_url.strip()
    match = GITHUB_HTTPS_RE.match(cleaned)
    if not match:
        raise RepoAccessError("Only public https://github.com/<owner>/<repo> URLs are permitted")
    owner, repo = match.group(1), match.group(2)
    if owner in {".", ".."} or repo in {".", ".."}:
        raise RepoAccessError("Invalid GitHub owner or repository name")

    parsed = urlparse(cleaned)
    hostname = parsed.hostname
    if not hostname or hostname.lower() != "github.com":
        raise RepoAccessError("Repository host must be github.com")

    try:
        addr_infos = socket.getaddrinfo(hostname, 443, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise RepoAccessError(f"Failed to resolve {hostname}: {exc}") from exc

    for info in addr_infos:
        ip_str = str(info[4][0])
        ip_obj = ipaddress.ip_address(ip_str)
        if (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_multicast
            or ip_obj.is_reserved
            or ip_obj.is_unspecified
        ):
            raise RepoAccessError(f"Refusing non-public resolved IP for {hostname}: {ip_str}")

    canonical_url = f"https://github.com/{owner}/{repo}.git"
    return owner, repo, canonical_url


def validate_local_path(local_path: str, settings: Settings) -> Path:
    """Resolve local_path and verify containment within configured allowed roots."""
    if settings.negspace_public_mode:
        raise PermissionError("local_path audits are disabled when NEGSPACE_PUBLIC_MODE=true")
    allowed_roots = settings.allowed_local_roots_list
    if not allowed_roots:
        raise PermissionError(
            "local_path audits require NEGSPACE_ALLOWED_LOCAL_ROOTS to be configured"
        )
    candidate = Path(local_path).expanduser().resolve(strict=True)
    if not candidate.is_dir():
        raise RepoAccessError(f"local_path is not a directory: {candidate}")
    if not any(candidate.is_relative_to(root) for root in allowed_roots):
        raise PermissionError(f"local_path '{candidate}' is outside NEGSPACE_ALLOWED_LOCAL_ROOTS")
    return candidate


def _run_git(args: list[str], cwd: Path | None = None) -> str:
    proc = subprocess.run(  # noqa: S603
        ["git", *args],  # noqa: S607
        cwd=str(cwd) if cwd is not None else None,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RepoAccessError(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc.stdout


def _extract_git_metadata(repo_dir: Path) -> tuple[str | None, str]:
    if not (repo_dir / ".git").exists():
        return None, ""
    sha = _run_git(["rev-parse", "HEAD"], cwd=repo_dir).strip()
    history = _run_git(
        ["log", "-n", "150", "--stat", "--no-merges", "--format=%H %s"],
        cwd=repo_dir,
    )
    return sha, history


async def load_repository(
    settings: Settings,
    *,
    repo_url: str | None = None,
    local_path: str | None = None,
    ref: str | None = None,
) -> LoadedRepo:
    """Load a local directory or shallow-clone a public GitHub repository."""
    if bool(repo_url) == bool(local_path):
        raise RepoAccessError("Provide exactly one of repo_url or local_path")

    if local_path is not None:
        resolved = validate_local_path(local_path, settings)
        sha, history = await asyncio.to_thread(_extract_git_metadata, resolved)
        return LoadedRepo(
            repo_label=resolved.name,
            root_path=resolved,
            commit_sha=sha,
            git_history_log=history,
            repo_url=None,
        )

    assert repo_url is not None
    owner, repo, canonical_url = await asyncio.to_thread(validate_public_github_url, repo_url)
    repos_root = settings.repos_dir.resolve()
    repos_root.mkdir(parents=True, exist_ok=True)

    staging_dir = repos_root / f"__staging_{owner}__{repo}"
    if staging_dir.exists():
        await asyncio.to_thread(shutil.rmtree, staging_dir)

    clone_args = [
        "clone",
        "-c",
        "protocol.file.allow=never",
        "--depth=200",
        "--no-single-branch",
    ]
    if ref:
        if ref.startswith("-"):
            raise RepoAccessError("Invalid git ref")
        clone_args.extend(["--branch", ref])
    clone_args.extend(["--", canonical_url, str(staging_dir)])

    await asyncio.to_thread(_run_git, clone_args)
    sha, history = await asyncio.to_thread(_extract_git_metadata, staging_dir)
    short_sha = (sha or "head")[:12]
    target_dir = (repos_root / f"{owner}__{repo}@{short_sha}").resolve()
    if not target_dir.is_relative_to(repos_root):
        raise RepoAccessError("Resolved clone path escapes repos directory")

    if target_dir.exists():
        await asyncio.to_thread(shutil.rmtree, staging_dir)
    else:
        await asyncio.to_thread(staging_dir.rename, target_dir)

    return LoadedRepo(
        repo_label=f"{owner}/{repo}",
        root_path=target_dir,
        commit_sha=sha,
        git_history_log=history,
        repo_url=canonical_url,
    )
