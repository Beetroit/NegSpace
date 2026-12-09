"""Deterministic synthetic negative-space benchmark corpus generator."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from negspace.packer.token_budget import count_tokens_strict
from negspace.schemas import LensId


@dataclass(frozen=True, slots=True)
class PlantedDefect:
    """Ground-truth planted negative-space defect with zero-keyword-overlap invariant."""

    defect_id: str
    lens_id: LensId
    title: str
    violating_file: str
    violating_line: int
    convention_files: list[str]


@dataclass(frozen=True, slots=True)
class GeneratedCorpus:
    """Generated deterministic repository and ground-truth defect catalog."""

    root_path: Path
    mode: str
    estimated_tokens: int
    defects: list[PlantedDefect]


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def generate_synthetic_corpus(output_dir: Path, *, mode: str = "quick") -> GeneratedCorpus:
    """Generate a deterministic multi-package TS + Python + Docs + Config repo.

    Contains 12 planted negative-space defects across all 5 lenses where violating
    files share zero keywords with the convention/spec rules they break.
    """
    if mode not in {"quick", "full"}:
        raise ValueError(f"Unsupported corpus mode: {mode}")

    root = output_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)

    # Scale filler domain modules cleanly for quick (~350K) vs full (~2.3M)
    filler_modules = 75 if mode == "quick" else 500
    defects: list[PlantedDefect] = []

    # ------------------------------------------------------------------
    # Lens 1: Unwritten Conventions (3 planted defects)
    # ------------------------------------------------------------------
    # Defect 1: 24 TS route handlers call `requireTenantScope(ctx)` while `ledger_export.ts` omits
    conv_routes: list[str] = []
    for i in range(1, 25):
        rel = f"packages/api/src/routes/resource_{i:02d}.ts"
        conv_routes.append(rel)
        _write(
            root / rel,
            f"import {{ requireTenantScope }} from '../middleware/scope';\n"
            f"export async function handleResource{i:02d}(ctx: {{ orgId: string }}) {{\n"
            f"  requireTenantScope(ctx);\n"
            f"  return {{ ok: true, id: {i} }};\n"
            f"}}\n",
        )
    _write(
        root / "packages/api/src/routes/ledger_export.ts",
        "export async function exportLedgerCsv(ctx: { orgId: string }) {\n"
        "  const rows = [{ item: 'invoice', cents: 4200 }];\n"
        "  return { csv: rows.map((r) => `${r.item},${r.cents}`).join('\\n') };\n"
        "}\n",
    )
    defects.append(
        PlantedDefect(
            defect_id="gt_01",
            lens_id=LensId.UNWRITTEN_CONVENTIONS,
            title="ledger_export omits requireTenantScope",
            violating_file="packages/api/src/routes/ledger_export.ts",
            violating_line=1,
            convention_files=conv_routes[:4],
        )
    )

    # Defect 2: 12 Python workers call `emit_audit_trail(...)` while `billing_reconcile.py` omits it
    conv_workers: list[str] = []
    for i in range(1, 13):
        rel = f"services/workers/jobs/job_{i:02d}.py"
        conv_workers.append(rel)
        _write(
            root / rel,
            "from services.workers.audit import emit_audit_trail\n\n"
            f"def run_job_{i:02d}(payload: dict[str, str]) -> str:\n"
            f"    emit_audit_trail('job_{i:02d}', payload)\n"
            "    return 'done'\n",
        )
    _write(
        root / "services/workers/jobs/billing_reconcile.py",
        "def reconcile_balances(entries: list[int]) -> int:\n    return sum(entries)\n",
    )
    defects.append(
        PlantedDefect(
            defect_id="gt_02",
            lens_id=LensId.UNWRITTEN_CONVENTIONS,
            title="billing_reconcile omits emit_audit_trail",
            violating_file="services/workers/jobs/billing_reconcile.py",
            violating_line=1,
            convention_files=conv_workers[:4],
        )
    )

    # Defect 3: 10 DB repositories enforce `with_soft_delete_filter` except `archive_store.py`
    conv_repos: list[str] = []
    for i in range(1, 11):
        rel = f"services/storage/repos/repo_{i:02d}.py"
        conv_repos.append(rel)
        _write(
            root / rel,
            "from services.storage.filters import with_soft_delete_filter\n\n"
            f"def fetch_records_{i:02d}(rows: list[dict[str, object]]) "
            "-> list[dict[str, object]]:\n"
            "    return with_soft_delete_filter(rows)\n",
        )
    _write(
        root / "services/storage/repos/archive_store.py",
        "def load_archived(rows: list[dict[str, object]]) -> list[dict[str, object]]:\n"
        "    return list(rows)\n",
    )
    defects.append(
        PlantedDefect(
            defect_id="gt_03",
            lens_id=LensId.UNWRITTEN_CONVENTIONS,
            title="archive_store omits soft-delete filter",
            violating_file="services/storage/repos/archive_store.py",
            violating_line=1,
            convention_files=conv_repos[:4],
        )
    )

    # ------------------------------------------------------------------
    # Lens 2: Spec vs Code Drift (3 planted defects)
    # ------------------------------------------------------------------
    _write(
        root / "docs/RATE_LIMITS.md",
        "# Rate Limits & Retry Policy\n\n"
        "- Default API request timeout MUST be **15000 ms**.\n"
        "- Webhook delivery retries MUST cap at **5 attempts**.\n"
        "- Exported CSV downloads MUST redact `tax_id` fields.\n",
    )
    _write(
        root / "packages/sdk/src/http_client.ts",
        "export const CLIENT_CONFIG = {\n  waitMs: 500, // contradicts 15000ms spec\n};\n",
    )
    defects.append(
        PlantedDefect(
            defect_id="gt_04",
            lens_id=LensId.SPEC_VS_CODE_DRIFT,
            title="SDK timeout 500ms contradicts 15000ms doc",
            violating_file="packages/sdk/src/http_client.ts",
            violating_line=2,
            convention_files=["docs/RATE_LIMITS.md"],
        )
    )

    _write(
        root / "services/webhooks/dispatcher.py",
        "MAX_DELIVERY_LOOPS = 1  # contradicts 5 attempts spec\n\n"
        "def send_hook(url: str) -> int:\n"
        "    return MAX_DELIVERY_LOOPS\n",
    )
    defects.append(
        PlantedDefect(
            defect_id="gt_05",
            lens_id=LensId.SPEC_VS_CODE_DRIFT,
            title="Webhook delivery attempts=1 contradicts 5-attempt spec",
            violating_file="services/webhooks/dispatcher.py",
            violating_line=1,
            convention_files=["docs/RATE_LIMITS.md"],
        )
    )

    _write(
        root / "services/exports/tax_csv.py",
        "def format_row(record: dict[str, str]) -> str:\n"
        "    return f\"{record['name']},{record['tax_id']}\"\n",
    )
    defects.append(
        PlantedDefect(
            defect_id="gt_06",
            lens_id=LensId.SPEC_VS_CODE_DRIFT,
            title="tax_csv exports raw tax_id against redaction spec",
            violating_file="services/exports/tax_csv.py",
            violating_line=2,
            convention_files=["docs/RATE_LIMITS.md"],
        )
    )

    # ------------------------------------------------------------------
    # Lens 3: Cross-Boundary Contracts (2 planted defects)
    # ------------------------------------------------------------------
    _write(
        root / "packages/shared/src/order_schema.ts",
        "export interface OrderPayload {\n"
        "  orderReferenceId: string;\n"
        "  settlementCurrency: 'USD' | 'EUR';\n"
        "}\n",
    )
    _write(
        root / "services/api/orders_endpoint.py",
        "def parse_order(body: dict[str, str]) -> str:\n"
        "    return body['order_ref']  # mismatch vs orderReferenceId\n",
    )
    defects.append(
        PlantedDefect(
            defect_id="gt_07",
            lens_id=LensId.CROSS_BOUNDARY_CONTRACTS,
            title="Backend reads order_ref instead of orderReferenceId",
            violating_file="services/api/orders_endpoint.py",
            violating_line=2,
            convention_files=["packages/shared/src/order_schema.ts"],
        )
    )

    _write(
        root / "docker-compose.yml",
        "services:\n  worker:\n    environment:\n      - QUEUE_CONCURRENCY=8\n",
    )
    _write(
        root / "services/workers/boot.py",
        "import os\nCONCURRENCY = int(os.environ.get('WORKER_THREADS', '1'))\n",
    )
    defects.append(
        PlantedDefect(
            defect_id="gt_08",
            lens_id=LensId.CROSS_BOUNDARY_CONTRACTS,
            title="Env var mismatch QUEUE_CONCURRENCY vs WORKER_THREADS",
            violating_file="services/workers/boot.py",
            violating_line=2,
            convention_files=["docker-compose.yml"],
        )
    )

    # ------------------------------------------------------------------
    # Lens 4: Trust & Auth Gaps (2 planted defects)
    # ------------------------------------------------------------------
    _write(
        root / "services/files/safe_reader.py",
        "from pathlib import Path\n"
        "def read_safe(base: Path, rel: str) -> str:\n"
        "    p = (base / rel).resolve()\n"
        "    if not p.is_relative_to(base.resolve()):\n"
        "        raise PermissionError('traversal')\n"
        "    return p.read_text()\n",
    )
    _write(
        root / "services/files/avatar_download.py",
        "from pathlib import Path\n"
        "def fetch_blob(base: Path, name: str) -> bytes:\n"
        "    return (base / name).read_bytes()\n",
    )
    defects.append(
        PlantedDefect(
            defect_id="gt_09",
            lens_id=LensId.TRUST_AUTH_GAPS,
            title="avatar_download lacks path containment check",
            violating_file="services/files/avatar_download.py",
            violating_line=3,
            convention_files=["services/files/safe_reader.py"],
        )
    )

    _write(
        root / "packages/api/src/routes/admin_users.ts",
        "import { assertAdminRole } from '../middleware/auth';\n"
        "export function listUsers(actor: { role: string }) {\n"
        "  assertAdminRole(actor);\n"
        "  return [];\n"
        "}\n",
    )
    _write(
        root / "packages/api/src/routes/admin_impersonate.ts",
        "export function startSession(targetId: string) {\n  return { sessionFor: targetId };\n}\n",
    )
    defects.append(
        PlantedDefect(
            defect_id="gt_10",
            lens_id=LensId.TRUST_AUTH_GAPS,
            title="admin_impersonate omits assertAdminRole",
            violating_file="packages/api/src/routes/admin_impersonate.ts",
            violating_line=1,
            convention_files=["packages/api/src/routes/admin_users.ts"],
        )
    )

    # ------------------------------------------------------------------
    # Lens 5: Asymmetric Failure Paths (2 planted defects)
    # ------------------------------------------------------------------
    _write(
        root / "services/payments/charge.py",
        "import logging\n"
        "def execute_charge(fn):\n"
        "    try:\n"
        "        return fn()\n"
        "    except RuntimeError as exc:\n"
        "        logging.error('charge failed: %s', exc)\n"
        "        raise\n",
    )
    _write(
        root / "services/payments/refund.py",
        "def execute_refund(fn):\n"
        "    try:\n"
        "        return fn()\n"
        "    except Exception:\n"
        "        return None\n",
    )
    defects.append(
        PlantedDefect(
            defect_id="gt_11",
            lens_id=LensId.ASYMMETRIC_FAILURE_PATHS,
            title="execute_refund silently swallows Exception returning None",
            violating_file="services/payments/refund.py",
            violating_line=4,
            convention_files=["services/payments/charge.py"],
        )
    )

    _write(
        root / "packages/queue/src/lock_safe.ts",
        "export async function withLockSafe(lock: { release(): void }, fn: () => Promise<void>) {\n"
        "  try { await fn(); } finally { lock.release(); }\n"
        "}\n",
    )
    _write(
        root / "packages/queue/src/lock_leaky.ts",
        "export async function runWithHandle("
        "lock: { release(): void }, fn: () => Promise<void>) {\n"
        "  await fn();\n"
        "  lock.release();\n"
        "}\n",
    )
    defects.append(
        PlantedDefect(
            defect_id="gt_12",
            lens_id=LensId.ASYMMETRIC_FAILURE_PATHS,
            title="runWithHandle leaks lock on exception (no try/finally)",
            violating_file="packages/queue/src/lock_leaky.ts",
            violating_line=2,
            convention_files=["packages/queue/src/lock_safe.ts"],
        )
    )

    # ------------------------------------------------------------------
    # Realistic Domain Filler Modules (scales corpus to target token budget)
    # ------------------------------------------------------------------
    filler_body = "\n".join(
        f"export function computeMetric_{k:03d}(value: number): number "
        f"{{ return value * {k + 1}; }}"
        for k in range(1, 220)
    )
    for m in range(1, filler_modules + 1):
        _write(
            root / f"packages/domain/src/module_{m:03d}.ts",
            f"// Deterministic domain module {m}\n{filler_body}\n",
        )

    total_tokens = 0
    for fpath in sorted(root.rglob("*")):
        if fpath.is_file():
            total_tokens += count_tokens_strict(fpath.read_text(encoding="utf-8"))

    return GeneratedCorpus(
        root_path=root,
        mode=mode,
        estimated_tokens=total_tokens,
        defects=defects,
    )
