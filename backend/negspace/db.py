"""Async SQLAlchemy persistence for audit runs, findings, events, and benchmarks."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, desc, select
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from ulid import ULID

from negspace.schemas import (
    AuditRunReport,
    AuditRunSummary,
    BenchReport,
    BundleManifest,
    EvidenceGraph,
    FindingRecord,
    RunStatus,
    RunTelemetrySummary,
)


class Base(DeclarativeBase):
    """Base ORM class."""


class AuditRunORM(Base):
    __tablename__ = "audit_runs"
    __table_args__ = (Index("ix_audit_runs_created_at", "created_at"),)

    id: Mapped[str] = mapped_column(
        String(50),
        primary_key=True,
        unique=True,
        default=lambda: f"run_{ULID()}",
    )
    repo_label: Mapped[str] = mapped_column(String(255), nullable=False)
    repo_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default=RunStatus.QUEUED.value)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    manifest_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    telemetry_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    evidence_graph_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )

    def __repr__(self) -> str:
        return f"<AuditRunORM id={self.id!r} repo={self.repo_label!r} status={self.status!r}>"

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "repo_label": self.repo_label,
            "repo_url": self.repo_url,
            "status": self.status,
            "created_at": self.created_at.isoformat(),
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
        }


class FindingORM(Base):
    __tablename__ = "findings"
    __table_args__ = (
        Index("ix_findings_run_verdict", "run_id", "gate2_verdict"),
        Index("ix_findings_run_gate3", "run_id", "gate3_status"),
    )

    id: Mapped[str] = mapped_column(
        String(50),
        primary_key=True,
        unique=True,
        default=lambda: f"fnd_{ULID()}",
    )
    run_id: Mapped[str] = mapped_column(
        String(50),
        ForeignKey("audit_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    lens_id: Mapped[str] = mapped_column(String(64), nullable=False)
    gate1_status: Mapped[str] = mapped_column(String(32), nullable=False)
    gate2_verdict: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING")
    gate3_status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING")
    payload_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )

    def __repr__(self) -> str:
        return f"<FindingORM id={self.id!r} run_id={self.run_id!r} lens={self.lens_id!r}>"

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "run_id": self.run_id,
            "lens_id": self.lens_id,
            "gate1_status": self.gate1_status,
            "gate2_verdict": self.gate2_verdict,
            "gate3_status": self.gate3_status,
        }


class RunEventORM(Base):
    __tablename__ = "run_events"
    __table_args__ = (Index("ix_run_events_run_seq", "run_id", "seq"),)

    id: Mapped[str] = mapped_column(
        String(50),
        primary_key=True,
        unique=True,
        default=lambda: f"evt_{ULID()}",
    )
    run_id: Mapped[str] = mapped_column(
        String(50),
        ForeignKey("audit_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )

    def __repr__(self) -> str:
        return f"<RunEventORM id={self.id!r} run_id={self.run_id!r} type={self.event_type!r}>"

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "run_id": self.run_id,
            "seq": self.seq,
            "event_type": self.event_type,
        }


class BenchRunORM(Base):
    __tablename__ = "bench_runs"
    __table_args__ = (Index("ix_bench_runs_created_at", "created_at"),)

    id: Mapped[str] = mapped_column(
        String(50),
        primary_key=True,
        unique=True,
        default=lambda: f"bnch_{ULID()}",
    )
    mode: Mapped[str] = mapped_column(String(32), nullable=False)
    track: Mapped[str] = mapped_column(String(32), nullable=False)
    report_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )

    def __repr__(self) -> str:
        return f"<BenchRunORM id={self.id!r} mode={self.mode!r} track={self.track!r}>"

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "mode": self.mode,
            "track": self.track,
            "created_at": self.created_at.isoformat(),
        }


class Database:
    """Async SQLite repository wrapper."""

    def __init__(self, db_url: str) -> None:
        if db_url.startswith("sqlite+aiosqlite:///"):
            raw_path = db_url.removeprefix("sqlite+aiosqlite:///")
            if raw_path != ":memory:":
                Path(raw_path).parent.mkdir(parents=True, exist_ok=True)
        self.engine: AsyncEngine = create_async_engine(db_url, echo=False)
        self.session_factory: async_sessionmaker[AsyncSession] = async_sessionmaker(
            self.engine, expire_on_commit=False
        )

    async def init_schema(self) -> None:
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    async def close(self) -> None:
        await self.engine.dispose()

    async def create_run(
        self,
        *,
        run_id: str,
        repo_label: str,
        repo_url: str | None,
    ) -> AuditRunORM:
        async with self.session_factory() as session:
            row = AuditRunORM(
                id=run_id,
                repo_label=repo_label,
                repo_url=repo_url,
                status=RunStatus.QUEUED.value,
                telemetry_json=RunTelemetrySummary().model_dump_json(),
                evidence_graph_json=EvidenceGraph(nodes=[], edges=[]).model_dump_json(),
            )
            session.add(row)
            await session.commit()
            return row

    async def update_run_status(
        self,
        run_id: str,
        *,
        status: RunStatus,
        error_message: str | None = None,
        manifest: BundleManifest | None = None,
        telemetry: RunTelemetrySummary | None = None,
        evidence_graph: EvidenceGraph | None = None,
        completed_at: datetime | None = None,
    ) -> None:
        async with self.session_factory() as session:
            row = await session.get(AuditRunORM, run_id)
            if row is None:
                return
            row.status = status.value
            if error_message is not None:
                row.error_message = error_message
            if manifest is not None:
                row.manifest_json = manifest.model_dump_json()
            if telemetry is not None:
                row.telemetry_json = telemetry.model_dump_json()
            if evidence_graph is not None:
                row.evidence_graph_json = evidence_graph.model_dump_json()
            if completed_at is not None:
                row.completed_at = completed_at
            await session.commit()

    async def save_findings(self, run_id: str, findings: list[FindingRecord]) -> None:
        async with self.session_factory() as session:
            for f in findings:
                g2 = f.gate2.verdict.value if f.gate2 else "PENDING"
                g3 = f.gate3.status.value if f.gate3 else "PENDING"
                row = FindingORM(
                    id=f.id,
                    run_id=run_id,
                    lens_id=f.lens_id.value,
                    gate1_status=f.gate1_status.value,
                    gate2_verdict=g2,
                    gate3_status=g3,
                    payload_json=f.model_dump_json(),
                )
                await session.merge(row)
            await session.commit()

    async def append_event(
        self, run_id: str, *, seq: int, event_type: str, payload: dict[str, object]
    ) -> None:
        async with self.session_factory() as session:
            session.add(
                RunEventORM(
                    run_id=run_id,
                    seq=seq,
                    event_type=event_type,
                    payload_json=json.dumps(payload),
                )
            )
            await session.commit()

    async def list_runs(self, *, limit: int = 20, offset: int = 0) -> list[AuditRunSummary]:
        capped_limit = max(1, min(limit, 100))
        safe_offset = max(0, offset)
        async with self.session_factory() as session:
            stmt = (
                select(AuditRunORM)
                .order_by(desc(AuditRunORM.created_at))
                .limit(capped_limit)
                .offset(safe_offset)
            )
            rows = (await session.scalars(stmt)).all()
            return [
                AuditRunSummary(
                    run_id=r.id,
                    repo_label=r.repo_label,
                    repo_url=r.repo_url,
                    status=RunStatus(r.status),
                    created_at=r.created_at,
                    completed_at=r.completed_at,
                    telemetry=RunTelemetrySummary.model_validate_json(r.telemetry_json),
                )
                for r in rows
            ]

    async def get_run_report(self, run_id: str) -> AuditRunReport | None:
        async with self.session_factory() as session:
            row = await session.get(AuditRunORM, run_id)
            if row is None:
                return None
            f_stmt = select(FindingORM).where(FindingORM.run_id == run_id)
            f_rows = (await session.scalars(f_stmt)).all()
            findings = [FindingRecord.model_validate_json(f.payload_json) for f in f_rows]
            manifest = (
                BundleManifest.model_validate_json(row.manifest_json) if row.manifest_json else None
            )
            return AuditRunReport(
                run_id=row.id,
                repo_label=row.repo_label,
                repo_url=row.repo_url,
                status=RunStatus(row.status),
                error_message=row.error_message,
                created_at=row.created_at,
                completed_at=row.completed_at,
                manifest=manifest,
                telemetry=RunTelemetrySummary.model_validate_json(row.telemetry_json),
                findings=findings,
                evidence_graph=EvidenceGraph.model_validate_json(row.evidence_graph_json),
            )

    async def save_bench_report(self, report: BenchReport) -> None:
        async with self.session_factory() as session:
            session.add(
                BenchRunORM(
                    id=report.bench_id,
                    mode=report.mode,
                    track=report.track,
                    report_json=report.model_dump_json(),
                )
            )
            await session.commit()

    async def get_latest_bench_report(self) -> BenchReport | None:
        async with self.session_factory() as session:
            stmt = select(BenchRunORM).order_by(desc(BenchRunORM.created_at)).limit(1)
            row = (await session.scalars(stmt)).first()
            if row is None:
                return None
            return BenchReport.model_validate_json(row.report_json)
