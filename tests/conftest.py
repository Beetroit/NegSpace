"""Shared pytest fixtures for NegSpace."""

from __future__ import annotations

from pathlib import Path

import pytest

from negspace.config import Settings


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    return Settings(
        subq_api_key="test-subq-key-not-real",
        subq_base_url="https://api.subq.ai/v1",
        negspace_data_dir=tmp_path / "data",
        negspace_snapshots_dir=tmp_path / "snapshots",
        negspace_db_url=f"sqlite+aiosqlite:///{tmp_path / 'test.db'}",
        negspace_allowed_local_roots=str(tmp_path),
    )
