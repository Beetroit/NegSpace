"""Root Typer CLI for NegSpace (`negspace smoke|audit|bench|export-snapshots`)."""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Literal

import httpx
import typer
from rich.console import Console
from rich.table import Table

from negspace.clients.subq_savant import SubQSavantClient
from negspace.clients.subq_snap import SubQSnapClient
from negspace.config import get_settings
from negspace.db import Database
from negspace.pipeline import EventBus, export_run_snapshot, new_run_id, run_audit_pipeline
from negspace.schemas import (
    BaseModel,
    BenchReport,
    CallTelemetry,
    LensId,
    RunStatus,
    assert_subq_strict_schema,
)

app = typer.Typer(name="negspace", help="NegSpace Whole-System Negative-Space Audit Engine")
console = Console()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


class _SmokeResponse(BaseModel):
    ok: bool
    message: str


def parse_lenses_arg(raw: str | None) -> list[LensId] | None:
    """Parse comma-separated lens IDs from CLI --lenses flag."""
    if raw is None or not raw.strip():
        return None
    parsed: list[LensId] = []
    for part in raw.split(","):
        item = part.strip()
        if not item:
            continue
        try:
            lens = LensId(item)
        except ValueError as exc:
            valid = ", ".join(lid.value for lid in LensId)
            raise typer.BadParameter(f"Unknown lens '{item}'. Valid lenses: {valid}") from exc
        if lens not in parsed:
            parsed.append(lens)
    if not parsed:
        raise typer.BadParameter("--lenses must specify at least one valid lens ID")
    return parsed


def _print_cache_telemetry_table(calls: list[CallTelemetry], title: str) -> None:
    if not calls:
        return
    table = Table(title=title)
    table.add_column("Purpose / Lens", style="cyan")
    table.add_column("Prompt", justify="right")
    table.add_column("Cached", justify="right")
    table.add_column("Cache Hit %", justify="right", style="green")
    table.add_column("Reasoning", justify="right")
    table.add_column("TTFT (ms)", justify="right")
    table.add_column("Equiv USD", justify="right", style="yellow")
    for c in calls:
        hit = f"{c.cache_hit_ratio * 100:.1f}%" if c.cache_hit_ratio is not None else "—"
        cost = f"${c.equivalent_cost_usd:.4f}" if c.equivalent_cost_usd is not None else "—"
        ttft = f"{c.ttft_ms:.0f}" if c.ttft_ms is not None else "—"
        table.add_row(
            c.purpose,
            str(c.prompt_tokens) if c.prompt_tokens is not None else "—",
            str(c.cached_tokens) if c.cached_tokens is not None else "—",
            hit,
            str(c.reasoning_tokens) if c.reasoning_tokens is not None else "—",
            ttft,
            cost,
        )
    console.print(table)


def _print_bench_table(report: BenchReport) -> None:
    table = Table(title=f"NegSpaceBench ({report.mode} · {report.corpus_tokens:,} tokens)")
    table.add_column("System", style="cyan")
    table.add_column("Recall %", justify="right")
    table.add_column("Precision %", justify="right")
    table.add_column("F1", justify="right")
    table.add_column("Cost ($)", justify="right", style="yellow")
    table.add_column("Cache Hit %", justify="right", style="green")
    table.add_column("Latency (s)", justify="right")
    for s in report.systems:
        table.add_row(
            s.system_name,
            f"{s.recall_pct:.1f}%",
            f"{s.precision_pct:.1f}%",
            f"{s.f1_score:.1f}",
            f"${s.total_cost_usd:.4f}" if s.total_cost_usd is not None else "—",
            f"{s.cache_hit_pct:.1f}%" if s.cache_hit_pct is not None else "—",
            f"{s.latency_s:.1f}s",
        )
    console.print(table)


@app.command()
def smoke() -> None:
    """Verify live SubQ Savant 1.4, Snap 1.3, and Sandbox contracts."""

    async def _run() -> None:
        settings = get_settings()
        if not settings.subq_api_key.strip():
            console.print("[red]SUBQ_API_KEY is not set in environment/.env[/red]")
            raise typer.Exit(code=1)

        smoke_schema: dict[str, object] = {
            "type": "object",
            "additionalProperties": False,
            "properties": {"ok": {"type": "boolean"}, "message": {"type": "string"}},
            "required": ["ok", "message"],
        }
        assert_subq_strict_schema(smoke_schema)

        async with SubQSavantClient(settings) as savant:
            res = await savant.complete_structured(
                messages=[
                    {"role": "system", "content": "Respond strictly with JSON."},
                    {"role": "user", "content": "Confirm ok=true and message='savant-ready'."},
                ],
                schema_name="negspace_smoke",
                json_schema=smoke_schema,
                response_model=_SmokeResponse,
                purpose="smoke_test",
                reasoning_effort="low",
                max_tokens=1024,
            )
            console.print(
                f"[green]Savant 1.4 OK[/green] ok={res.parsed.ok} "
                f"ttft_ms={res.telemetry.ttft_ms} usage_reported={res.telemetry.usage_reported}"
            )

        async with SubQSnapClient(settings) as snap:
            scores = await snap.evaluate_packet(
                {
                    "summary": "Smoke test verification packet",
                    "violation": "def f(): return 1",
                    "conventions": ["def g(): check(); return 1"],
                },
                estimated_tokens=50,
            )
            console.print(
                f"[green]Snap 1.3 OK[/green] is_real_defect={scores.is_real_defect:.2f} "
                f"latency_ms={scores.latency_ms}"
            )

        async with httpx.AsyncClient(timeout=2.0) as client:
            try:
                r = await client.get(f"{settings.negspace_sandbox_url.rstrip('/')}/health")
                if r.status_code == 200:
                    console.print("[green]Sandbox OK[/green]")
                else:
                    console.print(f"[yellow]Sandbox returned HTTP {r.status_code}[/yellow]")
            except httpx.HTTPError as exc:
                console.print(f"[yellow]Sandbox unreachable: {exc}[/yellow]")

    asyncio.run(_run())


@app.command()
def audit(
    target: str = typer.Argument(..., help="Public GitHub URL or local directory path"),
    passes: int = typer.Option(1, "--passes", min=1, max=3),
    max_tokens: int = typer.Option(3_650_000, "--max-tokens", min=10_000, max=3_850_000),
    poc: bool = typer.Option(True, "--poc/--no-poc"),
    multimodal: bool = typer.Option(True, "--multimodal/--no-multimodal"),
    lenses: str | None = typer.Option(
        None, "--lenses", help="Comma-separated lens IDs (default: all 5)"
    ),
    effort: Literal["low", "medium", "high"] | None = typer.Option(
        None, "--effort", help="Override Savant reasoning_effort (low|medium|high)"
    ),
    export_snapshot: bool = typer.Option(False, "--export-snapshot"),
) -> None:
    """Run a full 4M-context negative-space audit on a repository."""
    parsed_lenses = parse_lenses_arg(lenses)

    async def _run() -> None:
        settings = get_settings()
        db = Database(settings.negspace_db_url)
        await db.init_schema()
        bus = EventBus()
        run_id = new_run_id()
        is_url = target.startswith("https://")
        await db.create_run(
            run_id=run_id,
            repo_label=target if is_url else Path(target).name,
            repo_url=target if is_url else None,
        )
        try:
            report = await run_audit_pipeline(
                run_id=run_id,
                settings=settings,
                db=db,
                event_bus=bus,
                repo_url=target if is_url else None,
                local_path=None if is_url else target,
                lenses=parsed_lenses,
                passes_per_lens=passes,
                max_tokens=max_tokens,
                reasoning_effort=effort,
                run_poc=poc,
                include_multimodal=multimodal,
            )
            _print_cache_telemetry_table(
                report.telemetry.calls,
                f"Savant Telemetry ({report.repo_label})",
            )
            console.print(
                f"[green]Audit {report.run_id} completed:[/green] "
                f"tokens={report.telemetry.tokens_packed}, "
                f"confirmed={report.telemetry.gate2_confirmed}, "
                f"red_green={report.telemetry.gate3_red_green}"
            )
            if export_snapshot:
                out = export_run_snapshot(report, settings.negspace_snapshots_dir)
                console.print(f"[cyan]Exported snapshot:[/cyan] {out}")
        finally:
            await db.close()

    asyncio.run(_run())


@app.command()
def bench(
    mode: str = typer.Option("quick", "--mode", help="Benchmark mode: quick or full"),
    export_snapshot: bool = typer.Option(False, "--export-snapshot"),
) -> None:
    """Run NegSpaceBench head-to-head ablation."""
    from negspace.bench.runner import run_negspace_bench

    async def _run() -> None:
        settings = get_settings()
        db = Database(settings.negspace_db_url)
        await db.init_schema()
        try:
            report = await run_negspace_bench(settings=settings, mode=mode)
            _print_cache_telemetry_table(
                report.savant_calls,
                f"Savant 4M Cache Telemetry ({report.mode})",
            )
            _print_bench_table(report)
            await db.save_bench_report(report)
            if export_snapshot:
                settings.negspace_snapshots_dir.mkdir(parents=True, exist_ok=True)
                out = settings.negspace_snapshots_dir / "bench-latest.json"
                out.write_text(report.model_dump_json(indent=2), encoding="utf-8")
                console.print(f"[cyan]Exported bench snapshot:[/cyan] {out}")
        finally:
            await db.close()

    asyncio.run(_run())


@app.command("export-snapshots")
def export_snapshots(
    include_sensitive: bool = typer.Option(False, "--include-sensitive"),
) -> None:
    """Export all completed audit runs and latest bench to frontend/public/snapshots/."""

    async def _run() -> None:
        settings = get_settings()
        db = Database(settings.negspace_db_url)
        await db.init_schema()
        try:
            summaries = await db.list_runs(limit=100, offset=0)
            count = 0
            for summary in summaries:
                if summary.status != RunStatus.COMPLETED:
                    continue
                report = await db.get_run_report(summary.run_id)
                if report is not None:
                    export_run_snapshot(
                        report,
                        settings.negspace_snapshots_dir,
                        include_sensitive=include_sensitive,
                    )
                    count += 1
            bench_report = await db.get_latest_bench_report()
            if bench_report is not None:
                settings.negspace_snapshots_dir.mkdir(parents=True, exist_ok=True)
                (settings.negspace_snapshots_dir / "bench-latest.json").write_text(
                    bench_report.model_dump_json(indent=2), encoding="utf-8"
                )
            console.print(f"[green]Exported {count} completed run snapshots.[/green]")
        finally:
            await db.close()

    asyncio.run(_run())
