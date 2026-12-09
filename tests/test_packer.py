"""Tests for deterministic whole-system multimodal packer."""

from __future__ import annotations

from pathlib import Path

import pytest

from negspace.config import Settings
from negspace.packer.repo_loader import (
    RepoAccessError,
    validate_local_path,
    validate_public_github_url,
)
from negspace.packer.token_budget import pack_repository


def test_packer_is_byte_identical_and_excludes_secrets(tmp_path: Path) -> None:
    repo = tmp_path / "sample_repo"
    repo.mkdir()
    (repo / "src").mkdir()
    (repo / "tests").mkdir()
    (repo / "node_modules").mkdir()

    (repo / "src" / "alpha.py").write_text("def a():\n    return 1\n", encoding="utf-8")
    (repo / "src" / "beta.ts").write_text("export const b = 2;\n", encoding="utf-8")
    (repo / "README.md").write_text("# Sample Repo\n", encoding="utf-8")
    (repo / "tests" / "test_alpha.py").write_text(
        "def test_a():\n    assert True\n", encoding="utf-8"
    )
    (repo / ".env").write_text("SECRET_KEY=super_secret\n", encoding="utf-8")
    (repo / ".env.example").write_text("SECRET_KEY=\n", encoding="utf-8")
    (repo / "package-lock.json").write_text("{}", encoding="utf-8")
    (repo / "node_modules" / "junk.js").write_text("console.log(1)\n", encoding="utf-8")
    (repo / "bin.dat").write_bytes(b"\x00\x01\x02hello")

    p1 = pack_repository(repo, repo_label="sample/repo", git_history_log="abc123 init")
    p2 = pack_repository(repo, repo_label="sample/repo", git_history_log="abc123 init")

    assert p1.bundle_text == p2.bundle_text
    assert p1.manifest.bundle_hash == p2.manifest.bundle_hash
    included = {f.posix_path for f in p1.manifest.included_files}
    assert "src/alpha.py" in included
    assert "src/beta.ts" in included
    assert "README.md" in included
    assert "__GIT_HISTORY__.log" in included
    assert "tests/test_alpha.py" in included
    assert ".env" not in included
    assert "package-lock.json" not in included
    assert "node_modules/junk.js" not in included
    assert "bin.dat" not in included
    assert "L0001: def a():" in p1.bundle_text


def test_packer_trims_tests_before_core_code_under_budget(tmp_path: Path) -> None:
    repo = tmp_path / "budget_repo"
    repo.mkdir()
    (repo / "core.py").write_text("def core():\n    return 42\n", encoding="utf-8")
    (repo / "test_huge.py").write_text("x = 1\n" * 500, encoding="utf-8")

    packed = pack_repository(repo, repo_label="budget/repo", max_token_budget=120)
    included = {f.posix_path for f in packed.manifest.included_files}
    excluded = {f.posix_path: f.reason for f in packed.manifest.excluded_files}

    assert "core.py" in included
    assert "test_huge.py" not in included
    assert excluded["test_huge.py"] == "excluded_budget"


def test_repo_loader_rejects_non_github_and_local_in_public_mode(tmp_path: Path) -> None:
    with pytest.raises(RepoAccessError):
        validate_public_github_url("http://127.0.0.1/owner/repo")
    with pytest.raises(RepoAccessError):
        validate_public_github_url("file:///etc/passwd")

    pub_settings = Settings(
        subq_api_key="x",
        negspace_public_mode=True,
        negspace_allowed_local_roots=str(tmp_path),
    )
    with pytest.raises(PermissionError):
        validate_local_path(str(tmp_path), pub_settings)
