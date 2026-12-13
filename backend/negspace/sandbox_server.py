"""Air-gapped PoC execution HTTP microservice (port 8090)."""

from __future__ import annotations

import contextlib
import os
import shutil
import signal
import subprocess
import time
import uuid
from collections.abc import Callable
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from negspace.config import get_settings
from negspace.schemas import ProofRuntime

MAX_OUTPUT_BYTES = 64 * 1024
DEFAULT_TIMEOUT_S = 30.0
IGNORED_DIR_NAMES = frozenset({".git", "node_modules", ".venv", "__pycache__"})


def _build_safe_copy_ignore(source_root: Path) -> Callable[[str, list[str]], set[str]]:
    """Ignore build/VCS artifacts plus dangling or escaping symlinks during copytree."""
    resolved_root = source_root.resolve()

    def _ignore(directory: str, entries: list[str]) -> set[str]:
        ignored: set[str] = set()
        dir_path = Path(directory)
        for name in entries:
            if name in IGNORED_DIR_NAMES:
                ignored.add(name)
                continue
            candidate = dir_path / name
            if candidate.is_symlink():
                try:
                    resolved = candidate.resolve(strict=True)
                except OSError:
                    ignored.add(name)
                    continue
                if not resolved.is_relative_to(resolved_root):
                    ignored.add(name)
        return ignored

    return _ignore


app = FastAPI(title="NegSpace Air-Gapped Sandbox", version="0.1.0")


class SandboxExecuteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    repo_rel_dir: str | None = None
    repo_abs_dir: str | None = None
    runtime: ProofRuntime
    test_filename: str = Field(min_length=1, max_length=120)
    test_code: str = Field(min_length=1, max_length=200_000)
    patch_target_file: str = ""
    patch_search: str = ""
    patch_replace: str = ""
    timeout_s: float = Field(default=DEFAULT_TIMEOUT_S, ge=1.0, le=60.0)


class SandboxExecuteResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    exit_code: int
    stdout: str
    stderr: str
    timed_out: bool
    duration_ms: float
    patch_applied: bool


def _resolve_repo_source(req: SandboxExecuteRequest) -> Path:
    settings = get_settings()
    repos_root = settings.repos_dir.resolve()
    if req.repo_rel_dir:
        candidate = (repos_root / req.repo_rel_dir).resolve()
        if not candidate.is_relative_to(repos_root) or not candidate.is_dir():
            raise HTTPException(status_code=400, detail="Invalid repo_rel_dir")
        return candidate
    if req.repo_abs_dir:
        candidate = Path(req.repo_abs_dir).resolve()
        if not candidate.is_dir():
            raise HTTPException(status_code=400, detail="Invalid repo_abs_dir")
        return candidate
    raise HTTPException(status_code=400, detail="Provide repo_rel_dir or repo_abs_dir")


def _safe_work_path(work_dir: Path, rel_path: str) -> Path:
    cleaned = rel_path.strip().lstrip("/")
    if not cleaned or ".." in Path(cleaned).parts:
        raise HTTPException(status_code=400, detail=f"Unsafe relative path: {rel_path}")
    target = (work_dir / cleaned).resolve()
    if not target.is_relative_to(work_dir.resolve()):
        raise HTTPException(status_code=400, detail=f"Path escapes sandbox workdir: {rel_path}")
    return target


def _truncate_output(raw: bytes | str | None) -> str:
    if raw is None:
        return ""
    encoded = raw.encode("utf-8", errors="replace") if isinstance(raw, str) else raw
    if len(encoded) <= MAX_OUTPUT_BYTES:
        return encoded.decode("utf-8", errors="replace")
    return (
        encoded[:MAX_OUTPUT_BYTES].decode("utf-8", errors="replace") + "\n...[TRUNCATED AT 64KB]..."
    )


def _sanitized_env(work_dir: Path) -> dict[str, str]:
    env: dict[str, str] = {
        "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
        "HOME": str(work_dir),
        "TMPDIR": str(work_dir),
        "PYTHONPATH": f"{work_dir}:{work_dir / 'backend'}",
        "PYTHONDONTWRITEBYTECODE": "1",
        "NODE_ENV": "test",
    }
    return env


@app.get("/health")
def health() -> dict[str, object]:
    return {"status": "ok", "sandbox": True}


@app.post("/execute", response_model=SandboxExecuteResponse)
def execute_poc(req: SandboxExecuteRequest) -> SandboxExecuteResponse:
    """Execute a PoC test inside an ephemeral /tmp/run_<uuid> copy of the target repo."""
    source_dir = _resolve_repo_source(req)
    work_dir = Path("/tmp") / f"run_{uuid.uuid4().hex}"  # noqa: S108
    started = time.perf_counter()

    try:
        shutil.copytree(
            source_dir,
            work_dir,
            ignore=_build_safe_copy_ignore(source_dir),
            symlinks=False,
            ignore_dangling_symlinks=True,
        )
        patch_applied = False

        if req.patch_target_file and req.patch_search:
            patch_path = _safe_work_path(work_dir, req.patch_target_file)
            if not patch_path.is_file():
                raise HTTPException(
                    status_code=400,
                    detail=f"Patch target file not found: {req.patch_target_file}",
                )
            original = patch_path.read_text(encoding="utf-8")
            if req.patch_search not in original:
                raise HTTPException(
                    status_code=422,
                    detail="patch_search snippet not found in target file",
                )
            patched = original.replace(req.patch_search, req.patch_replace, 1)
            patch_path.write_text(patched, encoding="utf-8")
            patch_applied = True

        test_path = _safe_work_path(work_dir, req.test_filename)
        test_path.parent.mkdir(parents=True, exist_ok=True)
        test_path.write_text(req.test_code, encoding="utf-8")

        if req.runtime == ProofRuntime.PYTHON:
            cmd = ["python3", str(test_path)]
        else:
            tsx_bin = shutil.which("tsx")
            cmd = [tsx_bin, str(test_path)] if tsx_bin else ["node", str(test_path)]

        proc = subprocess.Popen(  # noqa: S603
            cmd,
            cwd=str(work_dir),
            env=_sanitized_env(work_dir),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
        timed_out = False
        try:
            out_bytes, err_bytes = proc.communicate(timeout=req.timeout_s)
            exit_code = int(proc.returncode or 0)
        except subprocess.TimeoutExpired:
            timed_out = True
            with contextlib.suppress(ProcessLookupError):
                os.killpg(proc.pid, signal.SIGKILL)
            out_bytes, err_bytes = proc.communicate()
            exit_code = 124

        duration_ms = round((time.perf_counter() - started) * 1000.0, 2)
        return SandboxExecuteResponse(
            exit_code=exit_code,
            stdout=_truncate_output(out_bytes),
            stderr=_truncate_output(err_bytes),
            timed_out=timed_out,
            duration_ms=duration_ms,
            patch_applied=patch_applied,
        )
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


def main() -> None:
    uvicorn.run(app, host="0.0.0.0", port=8090)  # noqa: S104


if __name__ == "__main__":
    main()
