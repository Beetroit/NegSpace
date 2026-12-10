"""Fair Hybrid BM25 + Local ONNX Dense Embedding (fastembed) RAG-64K baseline."""

from __future__ import annotations

import asyncio
import re
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from fastembed import TextEmbedding
from pydantic import BaseModel, ConfigDict
from rank_bm25 import BM25Okapi

from negspace.clients.subq_savant import SubQSavantClient
from negspace.config import Settings
from negspace.lenses.registry import LENS_SPECS, SYSTEM_PROMPT
from negspace.packer.token_budget import count_tokens_strict
from negspace.schemas import (
    CallTelemetry,
    LensId,
    SavantCandidateFinding,
    SavantLensResponse,
    assert_subq_strict_schema,
    savant_lens_json_schema,
)

CHUNK_CHARS = 1200
CHUNK_OVERLAP = 200
RAG_CONTEXT_CAP_TOKENS = 64_000
TOKEN_SPLIT_RE = re.compile(r"[A-Za-z0-9_]+")


@dataclass(frozen=True, slots=True)
class RepoChunk:
    posix_path: str
    start_line: int
    end_line: int
    text: str
    tokens: int


class _QueryPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    queries: list[str]


def _query_plan_schema() -> dict[str, object]:
    schema: dict[str, object] = {
        "type": "object",
        "additionalProperties": False,
        "properties": {"queries": {"type": "array", "items": {"type": "string"}}},
        "required": ["queries"],
    }
    assert_subq_strict_schema(schema)
    return schema


def chunk_repository(repo_root: Path) -> list[RepoChunk]:
    """Chunk repository files into 1200-char windows with 200-char overlap."""
    chunks: list[RepoChunk] = []
    step = CHUNK_CHARS - CHUNK_OVERLAP
    for fpath in sorted(repo_root.rglob("*")):
        if not fpath.is_file():
            continue
        rel = fpath.relative_to(repo_root).as_posix()
        text = fpath.read_text(encoding="utf-8", errors="replace")
        if not text:
            continue
        pos = 0
        while pos < len(text):
            end = min(len(text), pos + CHUNK_CHARS)
            snippet = text[pos:end]
            start_line = text[:pos].count("\n") + 1
            end_line = start_line + snippet.count("\n")
            framed = f"// {rel} (L{start_line}-L{end_line})\n{snippet}"
            chunks.append(
                RepoChunk(
                    posix_path=rel,
                    start_line=start_line,
                    end_line=end_line,
                    text=framed,
                    tokens=count_tokens_strict(framed),
                )
            )
            if end >= len(text):
                break
            pos += step
    return chunks


class HybridRagIndex:
    """BM25 + fastembed ONNX dense vector index fused with Reciprocal Rank Fusion (RRF)."""

    def __init__(self, chunks: list[RepoChunk], embed_model_name: str) -> None:
        self.chunks = chunks
        tokenized = [TOKEN_SPLIT_RE.findall(c.text.lower()) for c in chunks]
        self._bm25 = BM25Okapi(tokenized) if tokenized else None
        self._embedder = TextEmbedding(model_name=embed_model_name, threads=4)
        if chunks:
            vecs: list[np.ndarray] = []
            batch_sz = 64
            for i in range(0, len(chunks), batch_sz):
                batch_texts = [c.text for c in chunks[i : i + batch_sz]]
                vecs.extend(self._embedder.embed(batch_texts, batch_size=batch_sz))
                done = min(i + batch_sz, len(chunks))
                if done == len(chunks) or done % 256 == 0:
                    print(f"[RAG-64K] Embedded {done}/{len(chunks)} chunks...", flush=True)
            mat = np.asarray(vecs, dtype=np.float32)
            norms = np.linalg.norm(mat, axis=1, keepdims=True)
            norms = np.where(norms == 0.0, 1.0, norms)
            self._doc_matrix: np.ndarray | None = mat / norms
        else:
            self._doc_matrix = None

    def retrieve(
        self, queries: list[str], *, max_tokens: int = RAG_CONTEXT_CAP_TOKENS
    ) -> list[RepoChunk]:
        if not self.chunks or self._bm25 is None or self._doc_matrix is None:
            return []

        rrf_scores = np.zeros(len(self.chunks), dtype=np.float64)
        k_rrf = 60.0

        query_vecs = list(self._embedder.embed(queries))
        for q_idx, q in enumerate(queries):
            bm25_scores = np.asarray(self._bm25.get_scores(TOKEN_SPLIT_RE.findall(q.lower())))
            bm25_ranks = np.argsort(-bm25_scores)
            for rank, doc_idx in enumerate(bm25_ranks[:50]):
                rrf_scores[doc_idx] += 1.0 / (k_rrf + rank + 1)

            q_vec = np.asarray(query_vecs[q_idx], dtype=np.float32)
            q_norm = float(np.linalg.norm(q_vec))
            if q_norm > 0:
                q_vec = q_vec / q_norm
            dense_scores = self._doc_matrix @ q_vec
            dense_ranks = np.argsort(-dense_scores)
            for rank, doc_idx in enumerate(dense_ranks[:50]):
                rrf_scores[doc_idx] += 1.0 / (k_rrf + rank + 1)

        ordered = np.argsort(-rrf_scores)
        selected: list[RepoChunk] = []
        used_tokens = 0
        for idx in ordered:
            chunk = self.chunks[int(idx)]
            if used_tokens + chunk.tokens > max_tokens:
                continue
            selected.append(chunk)
            used_tokens += chunk.tokens
            if used_tokens >= max_tokens - 500:
                break
        return selected


@dataclass(slots=True)
class BaselineRunOutput:
    findings: list[tuple[LensId, SavantCandidateFinding]]
    calls: list[CallTelemetry]
    retrieved_files_by_lens: dict[LensId, set[str]]
    exhausted_by_lens: dict[LensId, bool]
    latency_s: float


async def run_rag_baseline(
    savant: SubQSavantClient,
    *,
    repo_root: Path,
    settings: Settings,
    lenses: list[LensId],
) -> BaselineRunOutput:
    """Run RAG-64K baseline using the same `subq-savant-1.4` model."""
    started = time.perf_counter()
    chunks = await asyncio.to_thread(chunk_repository, repo_root)
    index = await asyncio.to_thread(HybridRagIndex, chunks, settings.negspace_embed_model)

    findings: list[tuple[LensId, SavantCandidateFinding]] = []
    calls: list[CallTelemetry] = []
    retrieved_files: dict[LensId, set[str]] = {}
    exhausted: dict[LensId, bool] = {}
    q_schema = _query_plan_schema()
    lens_schema = savant_lens_json_schema()

    for lens_id in lenses:
        spec = LENS_SPECS[lens_id]
        print(f"[RAG-64K] Querying & auditing {lens_id.value}...", flush=True)
        q_res = await savant.complete_structured(
            messages=[
                {
                    "role": "system",
                    "content": "Generate 8 targeted code/doc search queries for this audit lens.",
                },
                {"role": "user", "content": spec.directive},
            ],
            schema_name="rag_search_queries",
            json_schema=q_schema,
            response_model=_QueryPlan,
            purpose=f"rag_queries:{lens_id.value}",
            reasoning_effort="low",
            max_tokens=8192,
        )
        calls.append(q_res.telemetry)
        queries = q_res.parsed.queries[:8] or [spec.name]

        top_chunks = await asyncio.to_thread(index.retrieve, queries)
        retrieved_files[lens_id] = {c.posix_path for c in top_chunks}
        exhausted[lens_id] = False
        packed_ctx = "\n\n".join(c.text for c in top_chunks)

        res = await savant.complete_structured(
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": packed_ctx},
                {"role": "user", "content": spec.directive},
            ],
            schema_name="negspace_lens_findings",
            json_schema=lens_schema,
            response_model=SavantLensResponse,
            purpose=f"rag_audit:{lens_id.value}",
            estimated_input_tokens=count_tokens_strict(packed_ctx),
            reasoning_effort="high",
        )
        calls.append(res.telemetry)
        for item in res.parsed.findings:
            findings.append((lens_id, item))

    return BaselineRunOutput(
        findings=findings,
        calls=calls,
        retrieved_files_by_lens=retrieved_files,
        exhausted_by_lens=exhausted,
        latency_s=round(time.perf_counter() - started, 2),
    )
