"""NegSpaceBench — Empirical head-to-head ablation (RAG-64K vs Grep-128K vs Savant-4M)."""

from negspace.bench.corpus_gen import GeneratedCorpus, PlantedDefect, generate_synthetic_corpus
from negspace.bench.runner import run_negspace_bench

__all__ = [
    "GeneratedCorpus",
    "PlantedDefect",
    "generate_synthetic_corpus",
    "run_negspace_bench",
]
