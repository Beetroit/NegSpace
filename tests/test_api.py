"""FastAPI backend integration tests (endpoints, public-mode guards, per-IP limits)."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest

from negspace.api import RunRateLimiter, create_app
from negspace.config import Settings


@pytest.mark.asyncio
async def test_api_health_runs_and_public_mode_guards(tmp_path: Path) -> None:
    pub_settings = Settings(
        subq_api_key="server-key",
        negspace_public_mode=True,
        negspace_require_byok_in_public=True,
        negspace_admin_token="secret-admin",
        negspace_data_dir=tmp_path / "data",
        negspace_snapshots_dir=tmp_path / "snapshots",
        negspace_db_url=f"sqlite+aiosqlite:///{tmp_path / 'api.db'}",
    )
    app = create_app(pub_settings)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(base_url="http://test", transport=httpx.ASGITransport(app=app)) as client,
    ):
        health = await client.get("/health")
        assert health.status_code == 200
        assert health.json()["public_mode"] is True

        # local_path must be rejected in public mode
        local_resp = await client.post(
            "/api/runs",
            json={"local_path": str(tmp_path)},
            headers={"X-SubQ-Api-Key": "byok"},
        )
        assert local_resp.status_code == 403

        # missing X-SubQ-Api-Key must be rejected in public mode
        missing_key = await client.post(
            "/api/runs",
            json={"repo_url": "https://github.com/vercel/ai"},
        )
        assert missing_key.status_code == 401

        # admin-protected bench endpoint
        no_admin = await client.post("/api/bench/run", json={"mode": "quick"})
        assert no_admin.status_code == 403


@pytest.mark.asyncio
async def test_per_ip_concurrency_limit_enforces_max_2(test_settings: Settings) -> None:
    limiter = RunRateLimiter(test_settings)
    await limiter.acquire("203.0.113.10")
    await limiter.acquire("203.0.113.10")
    with pytest.raises(Exception) as exc_info:
        await limiter.acquire("203.0.113.10")
    assert getattr(exc_info.value, "status_code", None) == 429

    await limiter.release("203.0.113.10")
    await limiter.acquire("203.0.113.10")
