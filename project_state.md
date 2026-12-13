# NegSpace Project State

---

## Date
2026-12-09

## Slice 1 (Commit `26bb313`) — Repo Scaffold, Python 3.13 `.venv`, Strict Schemas & SubQ Clients

### Overview
Initialized the NegSpace monorepo scaffold with a single root Python 3.13 virtualenv (`.venv` via `uv`), root `pyproject.toml`, root `Makefile`, strict Pydantic v2 domain models/JSON schemas, and hardened async HTTP clients for `subq-savant-1.4` and `subq-snap-1.3`.

### Key Changes
1. **Repo Scaffold & Tooling** (`pyproject.toml`, `Makefile`, `.env.example`, `.gitignore`, `.dockerignore`):
   - Configured Python 3.13 (`requires-python = ">=3.13"`), `ruff`, `pytest`, `typer`, `tiktoken>=0.8.0`, `fastembed>=0.5.0`, `rank-bm25`, `sqlalchemy[asyncio]`, `aiosqlite`, and `httpx`.
   - Standardized root `Makefile` targets (`init`, `dev-backend`, `dev-sandbox`, `dev-frontend`, `up`, `down`, `smoke`, `audit`, `bench`, `export-snapshots`, `test`, `test-live`, `lint`, `clean`).
2. **Configuration & Strict Schemas** (`backend/negspace/config.py`, `backend/negspace/schemas.py`):
   - Added `Settings` with public VPS hardening flags (`NEGSPACE_PUBLIC_MODE`, `NEGSPACE_REQUIRE_BYOK_IN_PUBLIC`, `NEGSPACE_TRUST_PROXY`, `NEGSPACE_ADMIN_TOKEN`, `NEGSPACE_CORS_ORIGINS`, `NEGSPACE_MAX_CONCURRENT_AUDITS_PER_IP`).
   - Implemented `assert_subq_strict_schema()` recursively enforcing `additionalProperties: false`, complete `required` lists, and forbidding `oneOf`/`anyOf`/`allOf`/`format`.
3. **SubQ Clients** (`backend/negspace/clients/subq_savant.py`, `backend/negspace/clients/subq_snap.py`):
   - `SubQSavantClient`: Chat Completions SSE streaming with 240s chunk-idle timeout, `asyncio.Semaphore(1)` for `>200K`-token bundles, omitted `temperature`, `reasoning_effort` guard, jittered exponential backoff on `429`/`5xx`/idle timeout, Files API upload/poll/delete, and post-promo cost calculation.
   - `SubQSnapClient`: `/v1/systemone` client with `asyncio.Semaphore(12)`, strict `180K` token guard, and 7-question structured evaluation.

### Architectural Decisions & Specific Implementation Notes
- Missing provider `usage` fields are recorded as `usage_reported=False` with `None` token/cost fields rather than fabricating estimates.
- Strict JSON parsing retries once with `reasoning_effort="low"` and `max_tokens=110000` on parse/length failure without heuristic JSON repair.

### Verification
- `uvx ruff check backend tests`: All checks passed
- `uvx pyrefly check backend/negspace`: 0 errors
- `uvx ty check backend/negspace`: All checks passed
- `.venv/bin/pytest tests/test_schemas_strict.py tests/test_subq_clients.py -v`: 11 passed

---

## Date
2026-12-09

## Slice 2 (Commit `913525b`) — Deterministic Multimodal Packer, 5 Lenses & Gates 1–2

### Overview
Implemented the deterministic whole-system repository packer, multimodal asset collector, 5 retrieval-impossible negative-space lenses with cache-primed sequential bursting, Gate 1 deterministic citation verifier, and Gate 2 AST/structured 1-hop import resolver + concurrent Snap 1.3 triage.

### Key Changes
1. **Multimodal Packer** (`backend/negspace/packer/repo_loader.py`, `backend/negspace/packer/token_budget.py`, `backend/negspace/packer/multimodal.py`):
   - Enforced SSRF validation on `https://github.com/<owner>/<repo>` URLs (public IP resolution check + `git clone -c protocol.file.allow=never --depth=200`) and `NEGSPACE_ALLOWED_LOCAL_ROOTS` containment for `local_path`.
   - Enforced deterministic `(tier, posix_rel_path)` UTF-8 sorting, strict `tiktoken` `o200k_base` × `1.12` budgeting (no `cl100k_base` fallback), line-indexed framing, and SHA-256 `bundle_hash`.
2. **Multi-Lens Sweeper** (`backend/negspace/lenses/registry.py`, `backend/negspace/lenses/runner.py`):
   - Built immutable `messages[0..1]` prefix structure across all 5 lenses and deduplicated multi-pass candidates by `(violation_file, line_range ±10, defect_class)`.
3. **Gates 1 & 2** (`backend/negspace/gates/gate1_verifier.py`, `backend/negspace/gates/gate2_snap.py`):
   - Gate 1 verifies manifest membership, strips `L\d+:` prefixes, classifies `EXACT` / `WINDOW_SHIFTED` / `NORMALIZED` / `UNGROUNDED`, and enforces per-lens grounded citation minimums.
   - Gate 2 resolves 1-hop local imports via Python `ast` and TS/JS `tsconfig.json` `paths` + barrel resolution (logging unresolved imports), caps packets `<180K` tokens, and computes deterministic `CONFIRMED` / `BORDERLINE` / `REJECTED` verdicts.

### Architectural Decisions & Specific Implementation Notes
- Replaced regex-only import resolution with language-aware AST/structured resolvers so upstream guards in sibling/imported modules are reliably surfaced to Snap 1.3.

### Verification
- `uvx ruff check backend tests && uvx pyrefly check backend/negspace && uvx ty check backend/negspace`: All passed (0 errors)
- `.venv/bin/pytest tests/ -v -m "not live_subq"`: 19 passed

---

## Date
2026-12-09

## Slice 3 (Commit `1e30871`) — Air-Gapped Sandbox, Gate 3 PoC Runner, Async SQLite, FastAPI & CLI

### Overview
Implemented the air-gapped PoC execution microservice, Gate 3 autonomous RED→GREEN proof runner, async SQLAlchemy persistence, end-to-end pipeline orchestrator with SSE streaming and snapshot redaction, FastAPI backend with public-mode rate/concurrency limits, and Typer CLI.

### Key Changes
1. **Air-Gapped Sandbox & Gate 3** (`backend/negspace/sandbox_server.py`, `backend/negspace/gates/gate3_poc.py`):
   - Ephemeral `/tmp/run_<uuid>` copy from `:ro` repo mount, path-traversal guards, process-group timeout kill (`os.killpg`), 64KB output cap, Python 3.13 & Node 24/`tsx` execution.
   - Gate 3 enforces `NEGSPACE_ASSERTION_FAILED` on RED (rejecting syntax/import failures with up to 2 self-heal retries) and `NEGSPACE_INVARIANT_PASSED` on patched GREEN.
2. **Persistence & Pipeline** (`backend/negspace/db.py`, `backend/negspace/pipeline.py`):
   - Async SQLAlchemy (`sqlite+aiosqlite`) with ULID PKs, UTC `datetime.now(UTC)` timestamps, string-backed enums, composite indexes, and bounded pagination.
   - Added `EventBus`, `build_evidence_graph`, and `export_run_snapshot` (redacting `responsible_disclosure_required` findings by default).
3. **FastAPI & Typer CLI** (`backend/negspace/api.py`, `backend/negspace/cli.py`):
   - Implemented `/health`, `/api/snapshots`, `/api/runs`, `/api/runs/{run_id}`, `/api/runs/{run_id}/events` (SSE), `/api/runs/{run_id}/export-snapshot`, `/api/bench`, `/api/bench/run`.
   - Added `RunRateLimiter` (max 2 concurrent live audits per IP, global cap, sliding-window rate limit) and `NEGSPACE_PUBLIC_MODE` enforcement.

### Architectural Decisions & Specific Implementation Notes
- In `NEGSPACE_PUBLIC_MODE=true`, `local_path` is rejected (`403`), `X-SubQ-Api-Key` is required (`401`), and admin/bench mutation endpoints require `NEGSPACE_ADMIN_TOKEN`.

### Verification
- `uvx ruff check backend tests && .venv/bin/pytest tests/ -v -m "not live_subq"`: 24 passed, 1 deselected

---

## Date
2026-12-09

## Slice 4 (Commit `e02cdc3`) — `NegSpaceBench` Synthetic Corpus & Fair Baselines

### Overview
Implemented `NegSpaceBench` to benchmark `RAG-64K` and `GREP-AGENT-128K` against `NegSpace (Savant 4M + Snap 1.3)` on a deterministic multi-package corpus with 12 zero-shared-keyword negative-space defects.

### Key Changes
1. **Synthetic Corpus Generator** (`backend/negspace/bench/corpus_gen.py`):
   - Generates deterministic TS + Python + Docs + Config repos (`--quick` ~350K tokens, `--full` ~2.3M tokens) with 12 ground-truth defects across all 5 lenses.
2. **Fair Baselines & Evaluator** (`backend/negspace/bench/rag_baseline.py`, `backend/negspace/bench/grep_baseline.py`, `backend/negspace/bench/runner.py`):
   - `RAG-64K`: 1,200-char/200-overlap chunks indexed with `rank-bm25` + `fastembed` ONNX dense embeddings (`NEGSPACE_EMBED_MODEL`, default `BAAI/bge-small-en-v1.5`) fused via Reciprocal Rank Fusion (RRF), capped at 64K tokens.
   - `GREP-AGENT-128K`: 15-turn tool-calling agent (`list_dir`, `search_regex`, `read_file_lines`) capped at 128K tokens.
   - `runner.py`: Scores Recall, Precision, F1, Hallucination Rate, Cost, Cache Hit %, Latency, and classifies missed defects into `FailureTaxonomy`.

### Architectural Decisions & Specific Implementation Notes
- Used genuine `fastembed` ONNX dense embeddings rather than TF-IDF so `RAG-64K` represents a fair hybrid lexical+semantic baseline.
- No pre-baked synthetic benchmark JSON is generated; snapshots are produced strictly from real executions.

### Verification
- `uvx ruff check backend tests && uvx pyrefly check backend/negspace && uvx ty check backend/negspace`: All passed (0 errors)
- `.venv/bin/pytest tests/ -v -m "not live_subq"`: 26 passed, 1 deselected

---

## Date
2026-12-09

## Slice 5 (Commit `d389a63`) — Next.js Evidence Graph UI, Dockerfiles, Compose Stack & Caddy Config

### Overview
Built the Next.js 15 App Router frontend (Node 24 + `pnpm`), multi-stage Dockerfiles with BuildKit cache mounts, root `docker-compose.yml` with air-gapped `sandbox_internal` networking, and Caddy reverse-proxy config for `api.negspace.ckellz.dev`.

### Key Changes
1. **Next.js Frontend** (`frontend/src/lib/types.ts`, `frontend/src/lib/dataClient.ts`, `frontend/src/components/*`, `frontend/src/app/*`):
   - Strict TypeScript types mirroring backend schemas (zero `any`).
   - Explicit `NEXT_PUBLIC_DATA_MODE=live | static` handling (zero silent fallback to snapshots when `live` fails).
   - Built `/` Evidence Graph Explorer (`@xyflow/react`) + 3-pane `ForensicDrawer`, `/bench` (`recharts`), and `/audit` (live SSE + static CLI command builder).
   - Left `frontend/public/snapshots/index.json` cleanly empty (`[]`).
2. **Containers & VPS Proxy** (`backend/Dockerfile`, `frontend/Dockerfile`, `frontend/.dockerignore`, `docker-compose.yml`, `deploy/Caddyfile`):
   - `backend/Dockerfile`: `# syntax=docker/dockerfile:1.7`, `python:3.13-slim`, Node 24 LTS + `tsx`, `uv`, BuildKit cache mounts, non-root `sandbox` user (`10001`).
   - `frontend/Dockerfile`: `# syntax=docker/dockerfile:1.7`, `node:24-alpine`, `pnpm` BuildKit cache, standalone runner.
   - `docker-compose.yml`: `app_net` + `internal: true` `sandbox_internal`, shared snapshots mount on both `backend` and `frontend`.
   - `deploy/Caddyfile`: Reverse proxy for `api.negspace.ckellz.dev` with `flush_interval -1` for SSE streaming.

### Architectural Decisions & Specific Implementation Notes
- Added `frontend/.dockerignore` to exclude `node_modules/` and `.next/`, reducing frontend Docker build context from ~646MB to <1MB.
- Used `env_file` `required: false` in `docker-compose.yml` so `docker compose config` validates cleanly even before `.env` is created.

### Verification
- `pnpm --dir frontend lint && pnpm --dir frontend exec tsc --noEmit --skipLibCheck && pnpm --dir frontend build`: Passed (6/6 static pages)
- `docker compose config --quiet && docker compose build`: All 3 images built cleanly
- `docker compose up -d` smoke check: `/health` returned `{"status":"ok","sandbox_ok":true,"subq_configured":false,"public_mode":false}`, frontend HTTP `200`, `negspace-sandbox` had `0` `SUBQ_API_KEY` env vars and outbound HTTPS blocked (`Temporary failure in name resolution`)

---

## Date
2026-12-09

## Slice 6 (Commit `9e6cdcb`) & Live SubQ Verification

### Overview
Completed `README.md` documentation covering local workflows and the Vercel (`negspace.ckellz.dev`) + VPS (`ssh ck`, `api.negspace.ckellz.dev`) split deployment, and verified live `subq-savant-1.4` + `subq-snap-1.3` API contracts after `SUBQ_API_KEY` was configured.

### Key Changes
1. **Documentation** (`README.md`):
   - Documented architecture, `make` commands, `NEGSPACE_PUBLIC_MODE` VPS settings, and Caddy/Vercel deployment steps.

### Verification
- `make lint`: `ruff check`, `ruff format --check` (38 files), `pyrefly check` (0 errors), `ty check`, and `next lint` all passed
- `make test`: `26 passed, 1 deselected` (`pytest`), `tsc --noEmit`, and `next build` all passed
- `.venv/bin/negspace smoke` (with live `SUBQ_API_KEY`): `Savant 1.4 OK ok=True ttft_ms=1663.47 usage_reported=True`, `Snap 1.3 OK is_real_defect=0.19 latency_ms=1280.2` (`Sandbox unreachable` while local compose stack is stopped)
- `.venv/bin/pytest -m live_subq -v`: `1 passed, 26 deselected` (`test_live_subq_savant_and_snap_contract PASSED`)

---

## Date
2026-12-10

## Hardening Pass (`c42eb45`..`fix(bench)`), GitHub Metadata & `--quick` Prefix-Cache Verification

### Overview
Completed the 4-item production hardening micro-patch, updated `Beetroit/NegSpace` GitHub repository metadata via `chrome-devtools-win`, brought up the 3-service Compose stack, and ran `make bench MODE=quick` against live `subq-savant-1.4` and `subq-snap-1.3`.

### Key Changes
1. **Frontend Hybrid Mode & Header Badge** (`c42eb45` — `frontend/src/lib/dataClient.ts`, `frontend/src/components/LiveRunPanel.tsx`, `frontend/src/components/ModeBadge.tsx`, `frontend/src/app/layout.tsx`):
   - Added `"hybrid"` mode to `NEXT_PUBLIC_DATA_MODE` so `/` and `/bench` serve exclusively from `/snapshots/*.json` while `/audit` connects live to `NEXT_PUBLIC_API_URL`.
2. **Gate 3 Zero-Dep PoC Prompt & Repo Hygiene** (`c42eb45` — `backend/negspace/gates/gate3_poc.py`, `LICENSE`, `README.md`):
   - Instructed Savant to avoid uninstalled third-party imports in air-gapped PoCs (preferring Node 24 built-ins / Python 3.13 stdlib).
   - Added MIT `LICENSE` and replaced local SSH alias in `README.md` with `<your-vps>`.
3. **Bench Schema, Threading & DB Permissions** (`backend/negspace/schemas.py`, `backend/negspace/gates/gate1_verifier.py`, `backend/negspace/bench/rag_baseline.py`, `backend/negspace/bench/grep_baseline.py`, `backend/negspace/bench/runner.py`, `backend/negspace/cli.py`, `docker-compose.yml`):
   - Pinned `"severity_hint": {"type": "integer", "enum": [1, 2, 3, 4, 5]}` in `savant_lens_json_schema()` and clamped `SavantCitation` line bounds.
   - Added `threads=4, batch_size=64` + progress logging to `fastembed` in `HybridRagIndex`, raised `max_tokens=8192` on `grep_turn`/`rag_queries`, and pinned `user: "1000:1000"` on `backend` in `docker-compose.yml`.
4. **GitHub About Metadata** (`github.com/Beetroit/NegSpace`):
   - Updated Description, Website (`https://negspace.ckellz.dev`), and 8 Topics (`subq`, `long-context`, `ai-agents`, `static-analysis`, `benchmark`, `fastapi`, `nextjs`, `builtwithsavant`).

### Verification & Checkpoint Notes
- `docker exec negspace-backend negspace smoke`: `Savant 1.4 OK`, `Snap 1.3 OK`, `Sandbox OK`.
- `make bench MODE=quick` (`433,994` tokens):
  - Prefix cache hit jumped from `0.0%` on Lens 1 (`unwritten_conventions`, `388,595` tokens) to **99.9%–100.0%** (`388,352` cached tokens) on Lenses 2–5 (`$0.0047`–`$0.0063` per cached lens).
  - Baseline comparison: `RAG-64K` (91.7% recall, 68.8% precision, $0.0398), `GREP-AGENT-128K` (50.0% recall, 85.7% precision, $0.0232), `NegSpace (Savant 4M + Snap 1.3)` (33.3% recall, 100.0% precision, $0.0608, 80.0% overall cache hit).
- **Next Morning Resume Point:**
  - `NegSpace` had `9` candidates rejected by Gate 1 on `--quick`. Run the Gate 1/Gate 2 diagnostic on `data/bench_corpus_quick` to inspect the exact `gate1_rejection_reason`s, tune Gate 1 / lens citation prompt if needed, then run `make up` → `make bench MODE=full` → `make audit` on `anomalyco/opencode`, `vercel/ai`, and `pydantic/pydantic-ai` → `make export-snapshots`.

---

## Date
2026-12-10

## Gate 1 Recall Breakthrough (`a224766`), Live `opencode` Diagnostics & Quota-Safe Checkpoint

### Overview
Resolved the Gate 1 rejection bottleneck on `--quick` (raising NegSpace 4M recall from `33.33%` to `91.67%` with `0.0%` hallucination), verified live SubQ Files API and 2.2M–3.65M streaming behavior on `anomalyco/opencode`, and paused cleanly to preserve remaining SubQ quota.

### Key Changes
1. **Gate 1 & Multi-Lens Prompt Alignment** (`a224766` — `backend/negspace/lenses/registry.py`, `backend/negspace/gates/gate1_verifier.py`):
   - Instructed Savant in `SYSTEM_PROMPT` and all 5 lens directives to populate `convention_citations` across all lenses (`>=3` for `unwritten_conventions`, `>=1` for Lenses 2–5).
   - Aligned `gate1_verifier.py` with the spec: require `>=2` grounded `convention_citations` for `unwritten_conventions`, `>=1` for `spec_vs_code_drift`, and reject Lenses 3–5 only if provided `convention_citations` are ungrounded hallucinations.
2. **Live SubQ Files API, Clone Speed & Stream Observability** (`backend/negspace/clients/subq_savant.py`, `backend/negspace/packer/repo_loader.py`, `backend/negspace/lenses/runner.py`, `backend/negspace/pipeline.py`, `backend/negspace/cli.py`, `tests/test_subq_clients.py`):
   - Removed `"Content-Type": "application/json"` from `SubQSavantClient` default headers so `/v1/files` sends proper `multipart/form-data`, and updated `upload_file` `purpose="assistants"` (verified against live SubQ API error contract).
   - Changed `git clone` to `--depth=150 --single-branch` (cutting `anomalyco/opencode` clone time from ~8m to ~40s).
   - Added 600s per-stream wall-clock guard, `Savant TTFT` `INFO` logging, adaptive `reasoning_effort="medium"` for `>=1.5M`-token bundles, and CLI `--effort` override.

### Verification & Checkpoint Notes
- `uvx ruff check backend tests && uvx pyrefly check backend/negspace && uvx ty check backend/negspace && .venv/bin/pytest -m "not live_subq"`: 27 passed, 1 deselected (0 errors).
- `--quick` Gate 1+2 verification (`data/bench_corpus_quick`): `Recall=91.67%`, `Precision=78.57%`, `F1=84.62`, `Hallucination=0.0%`, `Cost=$0.0659` (`79.97%` cache hit).
- Live `anomalyco/opencode` (`2,199,980` tokens, `--effort low`): Lens 1 TTFT `398,244ms`, completed (`1` candidate, `$0.2146`); paused on Lens 2 + `docker compose down` to preserve remaining 8% quota.
- **Next Resume Point:**
  - When quota/emergency budget is ready: run `make up` → `docker exec negspace-backend negspace audit "https://github.com/vercel/ai" --max-tokens 1400000 --no-multimodal --effort low --export-snapshot` (1.4M tokens completes much faster than 2.2M–3.65M) and `pydantic/pydantic-ai`, then `make export-snapshots`.

---

## Date
2026-12-13

## Container Cache Fix, Refreshed `NegSpaceBench --quick` & Partner Repo Audits (In Progress)

### Overview
Fixed non-root container cache permissions for `fastembed`/HuggingFace inside `negspace-backend`, refreshed the showcase `NegSpaceBench --quick` snapshot with our Gate 1 + multi-lens fixes, and kicked off live partner repository audits (`anomalyco/opencode` -> `vercel/ai` -> `pydantic/pydantic-ai`) with Gate 3 air-gapped Sandbox PoCs.

### Key Changes
1. **Container Cache Persistence & Non-Root Permissions** (`docker-compose.yml`, committed in `ad967fc`):
   - Added `HOME=/app/data`, `XDG_CACHE_HOME=/app/data/.cache`, `HF_HOME=/app/data/.cache/huggingface`, and `FASTEMBED_CACHE_PATH=/app/data/.cache/fastembed` to `backend` so `fastembed`/`huggingface_hub` writes cleanly under `user: "1000:1000"` and persists ONNX model weights across container rebuilds.
2. **Refreshed `NegSpaceBench --quick` Showcase Snapshot** (`frontend/public/snapshots/bench-latest.json`, committed in `ad967fc`):
   - Replaced stale pre-fix `bench-latest.json` (`33.3%` recall) with verified post-fix benchmark results (`433,994` tokens, `12` planted defects):
     - **NegSpace (Savant 4M + Snap 1.3):** `83.3%` recall, `90.9%` precision, **`87.0` F1**, `0.0%` hallucination, `$0.0639`, `260.1s` total (`100.0%` prefix cache hit on Lenses 2–5, `80.0%` overall).
     - **RAG-64K:** `83.3%` recall, `58.8%` precision, `69.0` F1, `0.0%` hallucination, `$0.0439`, `529.8s`.
     - **GREP-AGENT-128K:** `41.7%` recall, `83.3%` precision, `55.6` F1, `0.0%` hallucination, `$0.0176`, `493.2s`.
3. **Live Partner Repo Audit — `anomalyco/opencode`** (`run_01M9Q4HKQC8SVKWV6W515RCGJG`):
   - At `1.4M` tokens (`--effort low`), Lens 1 took `382s` (`>6m`) and Lens 2 exceeded the `600s` per-stream cap twice; pivoted to `--max-tokens 750000 --no-multimodal --effort low --export-snapshot` (`749,975` tokens, `150` files).
   - Completed all 5 lenses (`26` raw candidates; `99.97%` prefix cache hit on Lenses 3 & 5), Gate 1, and Gate 2 (`Snap 1.3`); currently completing Gate 3 air-gapped Sandbox PoCs.

### Architectural Decisions & Specific Implementation Notes
- Cleaned stale aborted `SWEEPING` rows in `data/negspace.db` to `FAILED` so run tracking stays accurate.
- Verified VPS (`ssh ck`) runs Docker 29 + Compose v5.8 + Nginx (ports 80/443 with Certbot TLS) and confirmed `cloudflare` MCP authentication for `ckellz.dev` DNS provisioning.

### Verification
- `docker exec negspace-backend negspace smoke`: `Savant 1.4 OK`, `Snap 1.3 OK`, `Sandbox OK`.
- `docker exec negspace-backend negspace bench --mode quick --export-snapshot`: exited 0 (`87.0` F1, `0.0%` hallucination, `100.0%` cached Lenses 2–5).

---

## Date
2026-12-13

## Live Benchmarks, Real-Repo Audits, Sandbox Hardening & Production Deployment

### Overview
Completed live `NegSpaceBench`, audited SubQ contest-partner repositories (`anomalyco/opencode` and `vercel/ai`) with verified Gate 1–3 RED→GREEN proofs, patched production container cache/symlink bugs surfaced during live execution, and deployed the production split architecture (`https://negspace.ckellz.dev` + `https://negspace-api.ckellz.dev`).

### Key Changes
1. **Container Cache & Symlink Hardening** (`docker-compose.yml`, `backend/negspace/sandbox_server.py`, `backend/negspace/gates/gate3_poc.py`, `tests/test_sandbox.py`):
   - Set `HOME`, `XDG_CACHE_HOME`, `HF_HOME`, and `FASTEMBED_CACHE_PATH` inside `/app/data` in `docker-compose.yml` so `fastembed`/`huggingface_hub` run cleanly under `user: "1000:1000"`.
   - Added `_build_safe_copy_ignore` + `ignore_dangling_symlinks=True` in `sandbox_server.py` so dangling monorepo symlinks (e.g., `vercel/ai/README.md`) and repo-escaping symlinks never crash `shutil.copytree`, plus Step A `httpx.HTTPStatusError` resilience in `gate3_poc.py` and a regression test in `tests/test_sandbox.py`.
2. **Live Benchmarks & Partner Repo Snapshots** (`frontend/public/snapshots/`):
   - Refreshed `bench-latest.json` (`quick`, `433,994` tokens, `12` planted defects): NegSpace (Savant 4M + Snap 1.3) scored `83.33%` recall, `90.91%` precision, `86.96` F1, `0.0%` hallucination, `100.0%` prefix caching on Lenses 2–5 (`79.97%` overall), `$0.0639` equivalent cost, `260.15s` latency (vs. `68.97` F1 / `529.81s` for `RAG-64K` and `55.56` F1 / `493.21s` for `GREP-AGENT-128K`).
   - Audited `https://github.com/anomalyco/opencode` (`749,975` tokens): `19` Snap-confirmed findings, `1` air-gapped `VERIFIED_RED_GREEN` PoC (`poc.cjs`), `$0.3504` equivalent cost.
   - Audited `https://github.com/vercel/ai` (`549,964` tokens): `7` Snap-confirmed findings, `5` air-gapped `VERIFIED_RED_GREEN` PoCs, `100.0%` per-lens prefix caching (`98.91%` overall), `$0.0967` equivalent cost.
3. **Frontend Polish & Split Production Deployment** (`frontend/next.config.ts`, `frontend/src/app/icon.svg`, `frontend/src/app/page.tsx`, `frontend/src/components/LiveRunPanel.tsx`, `deploy/docker-compose.vps.yml`, `deploy/Caddyfile`, `README.md`):
   - Added `icon.svg` (clearing favicon 404), explicit form `id`/`name`/`htmlFor`/`autoComplete` attributes, and `NEXT_OUTPUT_MODE=export` toggle in `frontend/next.config.ts`.
   - Deployed `backend`, `sandbox`, and `cloudflared` on the VPS (`deploy/docker-compose.vps.yml`, UID `1001:1001`, host `127.0.0.1:8010`) exposing `https://negspace-api.ckellz.dev` (`NEGSPACE_PUBLIC_MODE=true`, BYOK enforced).
   - Built static `hybrid` frontend (`NEXT_PUBLIC_DATA_MODE=hybrid`, `NEXT_PUBLIC_API_URL=https://negspace-api.ckellz.dev`) and deployed to Cloudflare Pages (`negspace.ckellz.dev`).

### Architectural Decisions & Specific Implementation Notes
- Used `negspace-api.ckellz.dev` (single-level subdomain) and a Cloudflare Tunnel container (`cloudflare/cloudflared`) running on the VPS `app_net` network because Cloudflare Universal SSL wildcard covers `*.ckellz.dev` (not 2nd-level `api.negspace.ckellz.dev`), and `cloudflared` avoids host `sudo` requirements while preserving long-lived SSE connections via 15s keepalive heartbeats.
- Aborted the `pydantic/pydantic-ai` (`350K`) run cleanly after Lens 2 (`100.0%` cache hit) when Lens 3 approached the 10-minute cap near the 4-hour delivery cutoff, keeping SQLite state clean.

### Verification
- `make lint`: `ruff check`, `ruff format --check` (38 files), `pyrefly check` (0 errors), `ty check`, and `next lint` all passed.
- `.venv/bin/pytest -m "not live_subq"`: `28 passed, 1 deselected` in `4.65s`.
- `pnpm --dir frontend build`: `7/7` static routes built (`/` `165 kB`, `/bench` `212 kB`, `/audit` `106 kB`).
- Live endpoints verified via `curl` and `chrome-devtools-win`: `https://negspace.ckellz.dev/` (`/`, `/bench`, `/audit`) returned HTTP 200 with zero console errors; `https://negspace-api.ckellz.dev/health` and CORS preflight (`Origin: https://negspace.ckellz.dev`) returned HTTP 200 (`sandbox_ok: true`, `public_mode: true`).


<!-- === PHASE 2: GRAND-PRIZE >2M-TOKEN & SHOWCASE UPGRADE === -->

---

## Date
2026-12-13

## Grand-Prize >2M-Token Upgrade (`NegSpaceBench --full`, `1.8M` `opencode`, `x-session-id`, `README.md` & Redeploy)

### Overview
Closed the final submission gaps before free `subq-savant-1.4` quota expiration: added `x-session-id` KV-cache replica affinity, adaptive `low` reasoning effort for `>=1.5M`-token bundles, a configurable `1200s` stream wall-clock timeout, CLI `--lenses` filtering, and transparent public-vs-redacted PoC counts; ran **`NegSpaceBench --full` (`2,854,369` tokens)** and a **`1,799,985`-token `anomalyco/opencode` audit**; captured live screenshots into `docs/screenshots/`; upgraded `README.md`; and redeployed the static hybrid showcase to `https://negspace.ckellz.dev`.

### Key Changes
1. **Savant 4M Long-Sweep Hardening & CLI Filtering** (`backend/negspace/config.py`, `backend/negspace/clients/subq_savant.py`, `backend/negspace/lenses/runner.py`, `backend/negspace/pipeline.py`, `backend/negspace/bench/runner.py`, `backend/negspace/cli.py`, `tests/test_subq_clients.py`):
   - Added `savant_stream_wall_timeout_s: float = 1200.0` in `Settings` and replaced the hardcoded `600.0`s wall-clock cap in `SubQSavantClient._stream_once()`.
   - Added `session_id` plumbing from `packed.manifest.bundle_hash` into `x-session-id` request headers across `run_lens_sweeps()`, `pipeline.py`, and `bench/runner.py`.
   - Switched `>=1.5M`-token adaptive `reasoning_effort` in `run_lens_sweeps()` from `"medium"` (which aliases to `"high"` on SubQ) to `"low"`.
   - Exposed `--lenses` comma-separated `LensId` filtering (`parse_lenses_arg()`) on `negspace audit`, plus unit tests in `tests/test_subq_clients.py`.
2. **Transparent PoC Redaction Telemetry** (`frontend/src/components/TelemetryBar.tsx`, `frontend/src/app/page.tsx`):
   - Passed `publicRedGreenCount` from `page.tsx` to `TelemetryBar` so snapshots with `responsible_disclosure_required=True` PoCs display exact counts (e.g., `5 RED→GREEN PoCs (3 public · 2 redacted)` on `vercel/ai`).
3. **`>2M`-Token Benchmark & `1.8M` Real-Repo Proof** (`frontend/public/snapshots/bench-quick.json`, `frontend/public/snapshots/bench-latest.json`, `frontend/public/snapshots/index.json`):
   - Preserved `--quick` results (`433,994` tokens, `86.96` F1) in `bench-quick.json` and completed `NegSpaceBench --full` (`2,854,369` tokens, `12` defects): **NegSpace scored `100.0%` recall, `85.71%` precision, `92.31` F1, `0.0%` hallucination, `80.0%` cache hit (`99.99%–100.0%` on Lenses 2–5), `$0.3659` equiv. cost, `1349.88s`** (vs. `RAG-64K` `78.57` F1 / `1289.64s` and `GREP-AGENT-128K` `16.67%` recall / `26.67` F1 / `249.50s`).
   - Audited `https://github.com/anomalyco/opencode` at **`1,799,985` tokens (`1.80M`)** across 3 lenses (`--effort low`): `100.0%` prefix cache hit on Lenses 2–3 (`66.65%` overall), `$0.2544` equiv. cost, `1` Gate-2 confirmed finding, `1` `VERIFIED_RED_GREEN` PoC (`.opencode/tool/github-pr-search.ts`); replaced the `750K` `opencode` entry in `index.json` while keeping `vercel/ai` (`549,964` tokens, `5` PoCs) intact.
4. **Showcase `README.md`, Screenshots & Cloudflare Pages Redeploy** (`README.md`, `docs/screenshots/evidence-vercel-ai.png`, `docs/screenshots/negspace-bench-full.png`, `docs/screenshots/evidence-opencode-1.8m.png`):
   - Captured full-page live screenshots via `chrome-devtools-win`, upgraded `README.md` with empirical tables, partner repo results, and SubQ Savant 1.4 / Snap 1.3 craft breakdown, and redeployed `frontend/out` to `https://negspace.ckellz.dev`.

### Architectural Decisions & Specific Implementation Notes
- Raising the wall-clock cap from `600s` to `1200s` proved critical in practice: Lens 3 (`cross_boundary_contracts`) on the `1.80M`-token `opencode` sweep had a `616.2s` TTFT (`616,183ms`) and completed cleanly with `100.0%` prefix cache hit.
- Recharts `fullPage: true` screenshot capture triggers a viewport resize that restarts bar animation; capturing `/bench` at `1440x960` with `fullPage: false` after settling produced crisp full-height bar charts.

### Verification
- `uvx ruff format backend tests && uvx ruff check --fix backend tests && uvx pyrefly check backend/negspace && uvx ty check backend/negspace`: Passed (0 errors).
- `.venv/bin/pytest -m "not live_subq"`: `30 passed, 1 deselected` in `5.02s`.
- `pnpm --dir frontend lint && pnpm --dir frontend exec tsc --noEmit --skipLibCheck`: Passed (0 warnings/errors).
- `docker compose up --build -d backend && docker exec negspace-backend negspace smoke`: `Savant 1.4 OK`, `Snap 1.3 OK`, `Sandbox OK`.
- `NEXT_OUTPUT_MODE=export NEXT_PUBLIC_DATA_MODE=hybrid NEXT_PUBLIC_API_URL=https://negspace-api.ckellz.dev pnpm --dir frontend build` + `wrangler pages deploy frontend/out --project-name negspace --branch main --commit-dirty=true`: Deployed cleanly (`https://8d43c06c.negspace-2m6.pages.dev` / `https://negspace.ckellz.dev`).
- `chrome-devtools-win` verification across `/`, `/bench`, and `/audit` on `https://negspace.ckellz.dev`: Zero console errors; `1.80M` `opencode`, `vercel/ai` (`3 public · 2 redacted`), and `2.85M` `NegSpaceBench --full` rendered cleanly.
