# NegSpace

**Whole-System "Negative-Space" Bug, Spec-Drift & Executable Proof Engine** built for SubQ (`subq-savant-1.4` 4M-context model + `subq-snap-1.3` Decision model).

NegSpace packs an entire repository (code, docs, specs, CI/infra, recent git history, and architecture diagrams) into a deterministic, byte-identical line-indexed bundle (`o200k_base` × `1.12`), runs 5 cache-primed retrieval-impossible lenses on `subq-savant-1.4`, verifies every citation against disk, triages via `subq-snap-1.3`, and proves top defects with **RED → GREEN** executable PoCs inside an air-gapped Docker sandbox.

## Architecture

1. **Deterministic Multimodal Packer (`backend/negspace/packer/`)**
   - SSRF-safe `https://github.com/...` shallow cloning (`git clone -c protocol.file.allow=never --depth=200`) and allowlist-gated local directory loading.
   - Strict `(tier, posix_rel_path)` UTF-8 ordering, zero timestamps in bundle, SHA-256 `bundle_hash`, `o200k_base` token budgeting (`3,650,000` default cap).
2. **Cache-Primed Multi-Lens Sweeper (`backend/negspace/lenses/`)**
   - Immutable `messages[0..1]` prefix across 5 lenses (`unwritten_conventions`, `spec_vs_code_drift`, `cross_boundary_contracts`, `trust_auth_gaps`, `asymmetric_failure_paths`) with multi-pass deduplication.
3. **Zero-Hallucination Triple-Gate Pipeline (`backend/negspace/gates/`)**
   - **Gate 1 (`gate1_verifier.py`):** Deterministic manifest + verbatim quote/line verifier (`EXACT`, `WINDOW_SHIFTED`, `NORMALIZED`, `UNGROUNDED`).
   - **Gate 2 (`gate2_snap.py`):** AST/structured 1-hop import resolver (`<180K` packet) + concurrent `subq-snap-1.3` 7-question triage (`Semaphore(12)`).
   - **Gate 3 (`gate3_poc.py` + `sandbox_server.py`):** Air-gapped Docker microservice (`internal: true` network, non-root `10001`, `read_only: true`, `cap_drop: [ALL]`, no `SUBQ_API_KEY`) executing Python 3.13 & Node 24/`tsx` PoCs with `NEGSPACE_ASSERTION_FAILED` / `NEGSPACE_INVARIANT_PASSED` sentinel verification.
4. **`NegSpaceBench` (`backend/negspace/bench/`)**
   - Deterministic synthetic corpus (`--quick` ~350K tokens, `--full` ~2.3M tokens) with 12 zero-shared-keyword defects, comparing `RAG-64K` (BM25 + `fastembed` ONNX dense embeddings via `NEGSPACE_EMBED_MODEL` + RRF), `GREP-AGENT-128K` (15-turn tool agent), and `NegSpace (Savant 4M + Snap 1.3)`.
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
make bench MODE=quick
make export-snapshots
```

## Production Split Deployment (`negspace.ckellz.dev` + `negspace-api.ckellz.dev`)

- **Static CDN Showcase (`negspace.ckellz.dev` — Cloudflare Pages or Vercel):**
  - Connect repo with root directory `frontend/` (or deploy `NEXT_OUTPUT_MODE=export` build to Cloudflare Pages).
  - Set `NEXT_PUBLIC_DATA_MODE=hybrid` and `NEXT_PUBLIC_API_URL=https://negspace-api.ckellz.dev` so `/` and `/bench` serve static `/snapshots/*.json` from global edge CDN while `/audit` streams live BYOK audits from your VPS.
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
