# NegSpace

**Whole-System "Negative-Space" Bug, Spec-Drift & Executable Proof Engine** built on SubQ (`subq-savant-1.4` 4M-context model + `subq-snap-1.3` Decision model).

> **Live Demo:** **[https://negspace.ckellz.dev](https://negspace.ckellz.dev)** · **Benchmarks (`/bench`):** **[https://negspace.ckellz.dev/bench](https://negspace.ckellz.dev/bench)** · **Live Audit (`/audit`):** **[https://negspace.ckellz.dev/audit](https://negspace.ckellz.dev/audit)** · **API Health:** **[https://negspace-api.ckellz.dev/health](https://negspace-api.ckellz.dev/health)**

**2.85M tokens in ONE request (impossible on 1M-context frontier models) · `100.0%` Recall / `92.31` F1 (`+13.74` F1 over Hybrid ONNX RAG, `+65.64` F1 over 15-turn Grep Agent) · `99.9%–100.0%` prefix cache hit · `6` verified `RED → GREEN` PoCs (`4` public · `2` responsibly redacted) on `anomalyco/opencode` & `vercel/ai`.**

NegSpace packs an entire repository (code, docs, specs, CI/infra, recent git history, and architecture diagrams) into a deterministic, byte-identical line-indexed bundle (`o200k_base` × `1.12`), runs cache-primed retrieval-impossible lenses on `subq-savant-1.4` pinned by `x-session-id` cache affinity, verifies every citation against disk, triages via `subq-snap-1.3`, and proves top defects with **RED → GREEN** executable PoCs inside an air-gapped Docker sandbox.

---

## Live Showcase Previews

### Interactive Evidence Graph & 3-Pane Forensic Drawer (`RED → GREEN` Terminal)
![NegSpace Evidence Graph and Forensic Drawer on vercel/ai](docs/screenshots/evidence-vercel-ai.png)

### `NegSpaceBench --full` (`2,854,369` Tokens · `100.0%` Recall vs RAG-64K & Grep-128K)
![NegSpaceBench Full 2.85M Token Results Dashboard](docs/screenshots/negspace-bench-full.png)

### `1.80M`-Token Single-Request Audit (`anomalyco/opencode`)
![NegSpace 1.80M Token Audit on anomalyco/opencode](docs/screenshots/evidence-opencode-1.8m.png)

---

## `NegSpaceBench` Empirical Results

Head-to-head ablation using the exact same `subq-savant-1.4` model on deterministic multi-package TypeScript + Python repositories containing **12 planted negative-space defects with zero shared keywords** between violating files and the conventions/specs they break.

### `--full` Mode (`2,854,369` Corpus Tokens — Impossible in 1 Request on 1M Models)

| System | Recall | Precision | F1 | Hallucination | Cache Hit | Equiv. Cost | Latency |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **NegSpace (`subq-savant-1.4` + `subq-snap-1.3`)** | **100.0%** | **85.7%** | **92.3** | **0%** | **80.0%** (`99.99%–100.0%` Lenses 2–5) | `$0.37` | `22m 30s` |
| `RAG-64K` (BM25 + ONNX `fastembed` + RRF) | 91.7% | 68.8% | 78.6 | 0% | 0.0% | `$0.04` | `21m 30s` |
| `GREP-AGENT-128K` (15-turn tool agent) | 16.7% | 66.7% | 26.7 | 0% | 7.5% | `$0.01` | `4m 10s` |

- **Win at 2.85M tokens:** **`+13.74` F1** over Hybrid ONNX RAG and **`+65.64` F1** over 15-turn Grep Agent (`100.0%` recall vs `16.67%` recall — Grep missed 10/12 defects via `NEVER_RETRIEVED_VIOLATING_FILE` and `TURN_OR_CONTEXT_BUDGET_EXHAUSTED`).
- **Prefix Cache Proof (`2,551,048` prompt tokens):** Lens 1 uncached `$0.2570` (`102.3s` TTFT) → Lenses 2–5 **`99.99%–100.0%` cached** (`2,550,912–2,551,040` cached tokens), **`$0.0264–$0.0293` per lens** (`33.0s–36.8s` TTFT on cached lenses).

### `--quick` Mode (`433,994` Corpus Tokens · 2× Faster Than Retrieval Baselines)

| System | Recall | Precision | F1 | Hallucination | Cache Hit | Equiv. Cost | Latency |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **NegSpace (`subq-savant-1.4` + `subq-snap-1.3`)** | **83.33%** | **90.91%** | **86.96** | **0.0%** | **79.97%** (`99.95%–99.96%` Lenses 2–5) | `$0.0639` | `260.15s` |
| `RAG-64K` (BM25 + ONNX `fastembed` + RRF) | 83.33% | 58.82% | 68.97 | 0.0% | 0.0% | `$0.0439` | `529.81s` |
| `GREP-AGENT-128K` (15-turn tool agent) | 41.67% | 83.33% | 55.56 | 0.0% | 5.85% | `$0.0176` | `493.21s` |

- **Win at 434K tokens:** **`+17.99` F1** over Hybrid ONNX RAG, **`+31.40` F1** over 15-turn Grep Agent, and **`~2.0×` faster** end-to-end (`260.15s` vs `529.81s` / `493.21s`).

---

## Real Audited Partner Repositories (`anomalyco/opencode` + `vercel/ai`)

All partner audits are published as static snapshots on **[https://negspace.ckellz.dev](https://negspace.ckellz.dev)** with deterministic Gate 1 verification, `subq-snap-1.3` triage scores, and Gate 3 air-gapped Docker PoC logs (**`6` verified `RED → GREEN` PoCs total: `4` public · `2` responsibly redacted**):

| Repository | Tokens Packed | Lenses Run | Cache Hit | Equiv. Cost | Gate-2 Confirmed | Verified `RED → GREEN` PoCs |
| --- | ---: | --- | ---: | ---: | ---: | --- |
| [`anomalyco/opencode`](https://github.com/anomalyco/opencode) | **`1,799,985` (`1.80M`)** | 3 lenses (`--effort low`) | `66.65%` (**`100.0%`** Lenses 2–3) | `$0.2544` | `1` | **`1`** (`1` public) |
| [`vercel/ai`](https://github.com/vercel/ai) | `549,964` (`0.55M`) | All 5 lenses | **`98.91%`** (`100.0%` cached lenses) | `$0.0967` | `7` | **`5`** (`3` public · `2` redacted) |

### Public Verified `RED → GREEN` PoCs (Inspectable on `negspace.ckellz.dev`)

| Repo | Finding | Location (`Gate 1: EXACT`) | Snap `is_real_defect` | Upstream Issue | PoC Summary (`RED exit=1` → `GREEN exit=0`) |
| --- | --- | --- | ---: | --- | --- |
| `anomalyco/opencode` | GitHub PR search tool advertises rich PR results it never returns | `.opencode/tool/github-pr-search.ts:60` | `1.00` | [`#71336`](https://github.com/anomalyco/opencode/issues/71336) *(confirmed; closed as internal tooling)* | Description promises PR number, author, state, labels, snippet & state filter; code hardcodes `state:open` and formats only `title` + `html_url`. |
| `vercel/ai` | Speech player uses 10-second skip icons but skips 2 seconds | `apps/docs/components/home/hero-interactive/speech-generation.tsx:10` | `0.99` | [`#26255`](https://github.com/vercel/ai/issues/26255) | Renders `IconRewind10Seconds` / `IconForward10Seconds` (sibling `core-preview` uses `seek(±10)`), but sets `const SKIP_SECONDS = 2;`. |
| `vercel/ai` | Changeset error text claims only patch bumps are allowed, while pre-release allows minor & major | `.github/workflows/actions/verify-changesets/index.js:174` | `0.91` | [`#26256`](https://github.com/vercel/ai/issues/26256) | Logic permits `patch`, `minor`, and `major` in pre-release mode, contradicting hardcoded `"only 'patch' is allowed"` error text. |
| `vercel/ai` | Reply copy button leaves the clipboard promise unhandled | `apps/playground/components/model-column.tsx:236` | `0.98` | — | Calls `navigator.clipboard.writeText(text).then(...)` with no availability guard or `.catch()`, causing unhandled rejections. |

*(Plus `2` `responsible_disclosure_required=True` PoCs in `vercel/ai` — `examples/ai-e2e-next/app/api/files/route.ts` and `examples/ai-e2e-next/app/api/chat/mcp-elicitation/elicitation-store.ts` — whose `gate3` payloads are automatically redacted in the public snapshot export via `redact_report_for_snapshot()`.)*

---

## How NegSpace Uses `subq-savant-1.4` & `subq-snap-1.3`

NegSpace is engineered specifically around SubQ's dual-model architecture and KV-cache economics:

1. **Byte-Identical Prefix Caching + `x-session-id` Affinity (`99.9%–100.0%` Cache Hit):**
   - `build_lens_messages()` places the immutable repository bundle in `messages[0..1]` across all 5 lenses (`unwritten_conventions`, `spec_vs_code_drift`, `cross_boundary_contracts`, `trust_auth_gaps`, `asymmetric_failure_paths`), putting only the short lens directive in the final message.
   - `SubQSavantClient` explicitly targets **`/v1/chat/completions`** (not `/v1/responses`, where live probing confirmed `cached_tokens=0`) and attaches **`x-session-id: <bundle_hash>`** so sequential lenses stay pinned to the same KV-cache replica (`$0.01/M` cached input vs `$0.10/M` uncached).
2. **Strict JSON Schema + Locked `temperature=1` Handling:**
   - Every Savant call uses `response_format: { type: "json_schema", strict: true }` validated upfront by `assert_subq_strict_schema()` (recursive `additionalProperties: false`, explicit `required`, no unsupported constraints).
   - `temperature` is omitted (`subq-savant-1.4` rejects `temperature != 1` with HTTP 400); variance across stochastic sweeps is handled by multi-pass deduplication (`merge_candidates()`) keyed on `(file_path, line_range ±10, defect_class)`.
3. **Adaptive Effort & Long-Stream Resilience for 2M–4M Sweeps:**
   - Bundles `>= 1.5M` tokens default to `reasoning_effort="low"` (avoiding `medium`, which aliases to `high`, while preserving `--effort` CLI override) under a `1200s` per-stream wall-clock cap and `240s` chunk-idle timeout.
4. **Savant Discovery + Snap 1.3 Triage (`subq-savant-1.4` × `subq-snap-1.3`):**
   - `subq-savant-1.4` performs whole-system negative-space discovery across up to `3,650,000` packed tokens (`4,194,304` context limit).
   - Every Gate-1 grounded finding is packed into a compact `<180K`-token AST/structured 1-hop import neighborhood packet and scored concurrently (`Semaphore(12)`) by **`subq-snap-1.3`** (`/v1/systemone`) across 7 calibrated probability rubrics (`is_real_defect`, `is_guarded_upstream`, `is_intentional_exception`, `is_test_or_example_only`, `requires_whole_system_context`, `defect_class`, `severity`), eliminating false positives before Gate 3 air-gapped PoC synthesis.

---

## Architecture

1. **Deterministic Multimodal Packer (`backend/negspace/packer/`)**
   - SSRF-safe `https://github.com/...` shallow cloning (`git clone -c protocol.file.allow=never --depth=150 --single-branch`) and allowlist-gated local directory loading.
   - Strict `(tier, posix_rel_path)` UTF-8 ordering, zero timestamps in bundle, SHA-256 `bundle_hash`, `o200k_base` token budgeting (`3,650,000` default cap).
2. **Cache-Primed Multi-Lens Sweeper (`backend/negspace/lenses/`)**
   - Immutable `messages[0..1]` prefix across 5 lenses (`unwritten_conventions`, `spec_vs_code_drift`, `cross_boundary_contracts`, `trust_auth_gaps`, `asymmetric_failure_paths`) with multi-pass deduplication and `--lenses` filtering.
3. **Zero-Hallucination Triple-Gate Pipeline (`backend/negspace/gates/`)**
   - **Gate 1 (`gate1_verifier.py`):** Deterministic manifest + verbatim quote/line verifier (`EXACT`, `WINDOW_SHIFTED`, `NORMALIZED`, `UNGROUNDED`).
   - **Gate 2 (`gate2_snap.py`):** AST/structured 1-hop import resolver (`<180K` packet) + concurrent `subq-snap-1.3` 7-question triage (`Semaphore(12)`).
   - **Gate 3 (`gate3_poc.py` + `sandbox_server.py`):** Air-gapped Docker microservice (`internal: true` network, non-root `10001`, `read_only: true`, `cap_drop: [ALL]`, no `SUBQ_API_KEY`) executing Python 3.13 & Node 24/`tsx` PoCs with `NEGSPACE_ASSERTION_FAILED` / `NEGSPACE_INVARIANT_PASSED` sentinel verification.
4. **`NegSpaceBench` (`backend/negspace/bench/`)**
   - Deterministic synthetic corpus (`--quick` ~434K tokens, `--full` ~2.85M tokens) with 12 zero-shared-keyword defects, comparing `RAG-64K` (BM25 + `fastembed` ONNX dense embeddings via `NEGSPACE_EMBED_MODEL` + RRF), `GREP-AGENT-128K` (15-turn tool agent), and `NegSpace (Savant 4M + Snap 1.3)`.
5. **Next.js Evidence Graph UI (`frontend/`)**
   - `/` Cross-System Evidence Graph (`@xyflow/react`) + 3-pane Forensic Drawer
   - `/bench` `NegSpaceBench` comparison charts (`recharts`)
   - `/audit` Live 4M-context SSE audit runner + static-mode CLI builder

## Quick Start (Local)

```bash
make init          # Creates Python 3.13 .venv via uv, installs backend + pnpm frontend deps, copies .env.example -> .env
# Add SUBQ_API_KEY=... to .env
make smoke         # Verifies live Savant 1.4, Snap 1.3 & Sandbox contracts
make test          # Runs pytest (excluding live_subq), tsc --noEmit, and next build
make lint          # Runs ruff, pyrefly, ty, eslint, and tsc --noEmit
```

Run a real 4M-context audit and export sanitized snapshots:

```bash
make audit REPO="https://github.com/vercel/ai"
make bench MODE=full
make export-snapshots
```

## Production Split Deployment (`negspace.ckellz.dev` + `negspace-api.ckellz.dev`)

- **Static CDN Showcase (`negspace.ckellz.dev` — Cloudflare Pages):**
  - Build static export from `frontend/` with `NEXT_OUTPUT_MODE=export NEXT_PUBLIC_DATA_MODE=hybrid NEXT_PUBLIC_API_URL=https://negspace-api.ckellz.dev`.
  - `/` and `/bench` serve static `/snapshots/*.json` from Cloudflare's edge CDN while `/audit` streams live BYOK audits from the VPS.
- **VPS Backend + Air-Gapped Sandbox (`<your-vps>`, `negspace-api.ckellz.dev`):**
  - Configure `.env` on VPS:
    ```env
    NEGSPACE_PUBLIC_MODE=true
    NEGSPACE_REQUIRE_BYOK_IN_PUBLIC=true
    NEGSPACE_TRUST_PROXY=true
    NEGSPACE_ADMIN_TOKEN=<strong-random-token>
    NEGSPACE_CORS_ORIGINS=https://negspace.ckellz.dev
    NEGSPACE_MAX_CONCURRENT_AUDITS_PER_IP=2
    ```
  - Start the production VPS stack via Cloudflare Tunnel (`deploy/docker-compose.vps.yml`): `docker compose -f docker-compose.yml -f deploy/docker-compose.vps.yml up --build -d backend sandbox cloudflared`, or front `127.0.0.1:8000` with Caddy (`deploy/Caddyfile`) using `flush_interval -1` for real-time SSE streaming.
