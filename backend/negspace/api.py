"""FastAPI backend for NegSpace (REST, SSE live streaming, public VPS hardening)."""

from __future__ import annotations

import asyncio
import json
import time
from collections import defaultdict, deque
from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from negspace.config import Settings, get_settings
from negspace.db import Database
from negspace.packer.repo_loader import (
    RepoAccessError,
    validate_local_path,
    validate_public_github_url,
)
from negspace.pipeline import EventBus, export_run_snapshot, new_run_id, run_audit_pipeline
from negspace.schemas import (
    AuditRunReport,
    AuditRunSummary,
    BenchReport,
    LensId,
    RunStatus,
    SnapshotIndexEntry,
)


class RunCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    repo_url: str | None = None
    local_path: str | None = None
    ref: str | None = None
    lenses: list[LensId] = Field(default_factory=lambda: list(LensId))
    passes_per_lens: int = Field(default=1, ge=1, le=3)
    max_tokens: int = Field(default=3_650_000, ge=10_000, le=3_850_000)
    run_poc: bool = True
    max_poc: int = Field(default=10, ge=1, le=25)
    include_multimodal: bool = True


class BenchRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: str = Field(default="quick", pattern="^(quick|full)$")


class RunRateLimiter:
    """Per-IP concurrency and sliding-window rate limiter for `POST /api/runs`."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._active_by_ip: dict[str, int] = defaultdict(int)
        self._active_global = 0
        self._history_by_ip: dict[str, deque[float]] = defaultdict(deque)
        self._lock = asyncio.Lock()

    async def acquire(self, client_ip: str) -> None:
        async with self._lock:
            now = time.monotonic()
            window = self._settings.negspace_rate_limit_window_s
            hist = self._history_by_ip[client_ip]
            while hist and now - hist[0] > window:
                hist.popleft()

            if len(hist) >= self._settings.negspace_rate_limit_max_requests:
                raise HTTPException(
                    status_code=429,
                    detail="Rate limit exceeded for audit creation",
                    headers={"Retry-After": str(window)},
                )
            if (
                self._active_by_ip[client_ip]
                >= self._settings.negspace_max_concurrent_audits_per_ip
            ):
                raise HTTPException(
                    status_code=429,
                    detail=(
                        f"Max {self._settings.negspace_max_concurrent_audits_per_ip} "
                        "concurrent live audits per IP exceeded"
                    ),
                    headers={"Retry-After": "30"},
                )
            if self._active_global >= self._settings.negspace_max_global_audits:
                raise HTTPException(
                    status_code=429,
                    detail="Server audit capacity reached; retry shortly",
                    headers={"Retry-After": "30"},
                )
            hist.append(now)
            self._active_by_ip[client_ip] += 1
            self._active_global += 1

    async def release(self, client_ip: str) -> None:
        async with self._lock:
            if self._active_by_ip[client_ip] > 0:
                self._active_by_ip[client_ip] -= 1
            if self._active_global > 0:
                self._active_global -= 1


def _extract_client_ip(request: Request, settings: Settings) -> str:
    if settings.negspace_trust_proxy:
        xff = request.headers.get("x-forwarded-for")
        if xff:
            return xff.split(",")[0].strip()
        xri = request.headers.get("x-real-ip")
        if xri:
            return xri.strip()
    return request.client.host if request.client else "unknown"


def _require_admin_if_public(
    settings: Settings,
    authorization: str | None,
) -> None:
    if not settings.negspace_public_mode:
        return
    expected = settings.negspace_admin_token.strip()
    if not expected:
        raise HTTPException(
            status_code=403,
            detail="Admin endpoint disabled in public mode without NEGSPACE_ADMIN_TOKEN",
        )
    if authorization != f"Bearer {expected}":
        raise HTTPException(status_code=403, detail="Invalid or missing admin bearer token")


def create_app(settings_override: Settings | None = None) -> FastAPI:
    cfg = settings_override or get_settings()
    db = Database(cfg.negspace_db_url)
    event_bus = EventBus()
    limiter = RunRateLimiter(cfg)
    bg_tasks: set[asyncio.Task[object]] = set()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
        await db.init_schema()
        yield
        for task in list(bg_tasks):
            task.cancel()
        await db.close()

    app = FastAPI(title="NegSpace API", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "X-SubQ-Api-Key"],
    )

    def _get_cfg() -> Settings:
        return cfg

    @app.get("/health")
    async def health() -> dict[str, object]:
        settings = cfg
        sandbox_ok = False
        try:
            async with httpx.AsyncClient(timeout=2.0) as client:
                resp = await client.get(f"{settings.negspace_sandbox_url.rstrip('/')}/health")
                sandbox_ok = resp.status_code == 200
        except httpx.HTTPError:
            sandbox_ok = False

        return {
            "status": "ok",
            "sandbox_ok": sandbox_ok,
            "subq_configured": bool(settings.subq_api_key.strip()),
            "public_mode": settings.negspace_public_mode,
        }

    @app.get("/api/snapshots", response_model=list[SnapshotIndexEntry])
    async def list_snapshots() -> list[SnapshotIndexEntry]:
        settings = cfg
        index_path = settings.negspace_snapshots_dir / "index.json"
        if not index_path.is_file():
            return []
        raw = json.loads(index_path.read_text(encoding="utf-8"))
        if not isinstance(raw, list):
            return []
        return [SnapshotIndexEntry.model_validate(item) for item in raw]

    @app.get("/api/runs", response_model=list[AuditRunSummary])
    async def list_runs(
        limit: int = Query(default=20, ge=1, le=100),
        offset: int = Query(default=0, ge=0),
    ) -> list[AuditRunSummary]:
        return await db.list_runs(limit=limit, offset=offset)

    @app.post("/api/runs", response_model=AuditRunSummary, status_code=202)
    async def create_run(
        req: RunCreateRequest,
        request: Request,
        x_subq_api_key: str | None = Header(default=None),
    ) -> AuditRunSummary:
        settings = cfg
        if bool(req.repo_url) == bool(req.local_path):
            raise HTTPException(
                status_code=422, detail="Provide exactly one of repo_url or local_path"
            )

        if settings.negspace_public_mode:
            if req.local_path is not None:
                raise HTTPException(
                    status_code=403,
                    detail="local_path is disabled when NEGSPACE_PUBLIC_MODE=true",
                )
            if settings.negspace_require_byok_in_public and not (
                x_subq_api_key and x_subq_api_key.strip()
            ):
                raise HTTPException(
                    status_code=401,
                    detail="X-SubQ-Api-Key header is required in public mode",
                )

        effective_key = (
            x_subq_api_key.strip() if x_subq_api_key and x_subq_api_key.strip() else None
        )
        if effective_key is None and not settings.subq_api_key.strip():
            raise HTTPException(
                status_code=401,
                detail="No SubQ API key configured or provided via X-SubQ-Api-Key",
            )

        # Validate repository target upfront before spawning background work
        try:
            if req.repo_url is not None:
                owner, repo, canonical = await asyncio.to_thread(
                    validate_public_github_url, req.repo_url
                )
                repo_label = f"{owner}/{repo}"
                repo_url_val: str | None = canonical
            else:
                assert req.local_path is not None
                resolved = validate_local_path(req.local_path, settings)
                repo_label = resolved.name
                repo_url_val = None
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except RepoAccessError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        client_ip = _extract_client_ip(request, settings)
        await limiter.acquire(client_ip)

        run_id = new_run_id()
        await db.create_run(run_id=run_id, repo_label=repo_label, repo_url=repo_url_val)

        async def _runner() -> None:
            try:
                await run_audit_pipeline(
                    run_id=run_id,
                    settings=settings,
                    db=db,
                    event_bus=event_bus,
                    repo_url=req.repo_url,
                    local_path=req.local_path,
                    ref=req.ref,
                    lenses=req.lenses,
                    passes_per_lens=req.passes_per_lens,
                    max_tokens=req.max_tokens,
                    run_poc=req.run_poc,
                    max_poc=req.max_poc,
                    include_multimodal=req.include_multimodal,
                    api_key_override=effective_key,
                )
            finally:
                await limiter.release(client_ip)

        task = asyncio.create_task(_runner())
        bg_tasks.add(task)
        task.add_done_callback(bg_tasks.discard)

        report = await db.get_run_report(run_id)
        assert report is not None
        return AuditRunSummary(
            run_id=report.run_id,
            repo_label=report.repo_label,
            repo_url=report.repo_url,
            status=report.status,
            created_at=report.created_at,
            completed_at=report.completed_at,
            telemetry=report.telemetry,
        )

    @app.get("/api/runs/{run_id}", response_model=AuditRunReport)
    async def get_run(run_id: str) -> AuditRunReport:
        report = await db.get_run_report(run_id)
        if report is None:
            raise HTTPException(status_code=404, detail="Audit run not found")
        return report

    @app.get("/api/runs/{run_id}/events")
    async def stream_run_events(run_id: str) -> StreamingResponse:
        report = await db.get_run_report(run_id)
        if report is None:
            raise HTTPException(status_code=404, detail="Audit run not found")

        async def _event_generator() -> AsyncIterator[str]:
            if report.status in {RunStatus.COMPLETED, RunStatus.FAILED}:
                done_payload = json.dumps({"event_type": "done", "status": report.status.value})
                yield f"data: {done_payload}\n\n"
                return

            q = event_bus.subscribe(run_id)
            try:
                while True:
                    try:
                        evt = await asyncio.wait_for(q.get(), timeout=15.0)
                        yield f"data: {json.dumps(evt)}\n\n"
                        if evt.get("event_type") in {"done", "error"}:
                            break
                    except TimeoutError:
                        yield ": keep-alive\n\n"
            finally:
                event_bus.unsubscribe(run_id, q)

        return StreamingResponse(
            _event_generator(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @app.post("/api/runs/{run_id}/export-snapshot")
    async def export_snapshot(
        run_id: str,
        include_sensitive: bool = False,
        authorization: str | None = Header(default=None),
    ) -> dict[str, str]:
        settings = cfg
        _require_admin_if_public(settings, authorization)
        report = await db.get_run_report(run_id)
        if report is None:
            raise HTTPException(status_code=404, detail="Audit run not found")
        path = export_run_snapshot(
            report,
            settings.negspace_snapshots_dir,
            include_sensitive=include_sensitive,
        )
        return {"snapshot_path": str(path)}

    @app.get("/api/bench", response_model=BenchReport | None)
    async def get_bench() -> BenchReport | None:
        return await db.get_latest_bench_report()

    @app.post("/api/bench/run", status_code=202)
    async def trigger_bench(
        req: BenchRunRequest,
        authorization: str | None = Header(default=None),
    ) -> dict[str, str]:
        settings = cfg
        _require_admin_if_public(settings, authorization)
        if not settings.subq_api_key.strip():
            raise HTTPException(status_code=401, detail="SUBQ_API_KEY is required for bench runs")
        from negspace.bench.runner import run_negspace_bench

        async def _bench_task() -> None:
            report = await run_negspace_bench(settings=settings, mode=req.mode)
            await db.save_bench_report(report)

        task = asyncio.create_task(_bench_task())
        bg_tasks.add(task)
        task.add_done_callback(bg_tasks.discard)
        return {"status": "accepted", "mode": req.mode}

    return app


app = create_app()
