"""Tests for air-gapped sandbox execution microservice."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from negspace.sandbox_server import app


def test_sandbox_red_green_patch_and_timeout(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "auth.py").write_text(
        "def authorize(role: str) -> bool:\n    return True  # BUG: missing check\n",
        encoding="utf-8",
    )

    client = TestClient(app)

    test_code = (
        "import sys\n"
        "from auth import authorize\n"
        "if authorize('guest'):\n"
        "    print('NEGSPACE_ASSERTION_FAILED: guest was authorized')\n"
        "    sys.exit(1)\n"
        "print('NEGSPACE_INVARIANT_PASSED')\n"
    )

    # Step 1: RED on unpatched repo
    red = client.post(
        "/execute",
        json={
            "repo_abs_dir": str(repo),
            "runtime": "python",
            "test_filename": "negspace_poc_test.py",
            "test_code": test_code,
        },
    )
    assert red.status_code == 200
    red_data = red.json()
    assert red_data["exit_code"] == 1
    assert "NEGSPACE_ASSERTION_FAILED" in red_data["stdout"]

    # Step 2: GREEN with minimal patch (original repo on disk remains untouched!)
    green = client.post(
        "/execute",
        json={
            "repo_abs_dir": str(repo),
            "runtime": "python",
            "test_filename": "negspace_poc_test.py",
            "test_code": test_code,
            "patch_target_file": "auth.py",
            "patch_search": "    return True  # BUG: missing check",
            "patch_replace": "    return role == 'admin'",
        },
    )
    assert green.status_code == 200
    green_data = green.json()
    assert green_data["exit_code"] == 0
    assert green_data["patch_applied"] is True
    assert "NEGSPACE_INVARIANT_PASSED" in green_data["stdout"]
    assert "BUG: missing check" in (repo / "auth.py").read_text(encoding="utf-8")


def test_sandbox_enforces_timeout_and_blocks_traversal(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    client = TestClient(app)

    bad_path = client.post(
        "/execute",
        json={
            "repo_abs_dir": str(repo),
            "runtime": "python",
            "test_filename": "../../escape.py",
            "test_code": "print(1)",
        },
    )
    assert bad_path.status_code == 400

    timed = client.post(
        "/execute",
        json={
            "repo_abs_dir": str(repo),
            "runtime": "python",
            "test_filename": "hang.py",
            "test_code": "import time; time.sleep(5)",
            "timeout_s": 1.0,
        },
    )
    assert timed.status_code == 200
    assert timed.json()["timed_out"] is True
    assert timed.json()["exit_code"] == 124


def test_sandbox_ignores_dangling_and_escaping_symlinks(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    outside = tmp_path / "secret.txt"
    outside.write_text("TOP_SECRET", encoding="utf-8")

    (repo / "dangling.md").symlink_to(repo / "does_not_exist.md")
    (repo / "escape.txt").symlink_to(outside)

    client = TestClient(app)
    res = client.post(
        "/execute",
        json={
            "repo_abs_dir": str(repo),
            "runtime": "python",
            "test_filename": "check_links.py",
            "test_code": (
                "from pathlib import Path\n"
                "assert not Path('dangling.md').exists()\n"
                "assert not Path('escape.txt').exists()\n"
                "print('LINKS_SAFE')\n"
            ),
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["exit_code"] == 0
    assert "LINKS_SAFE" in data["stdout"]
