"use client";

import { useEffect, useState } from "react";

import { BenchCharts } from "@/components/BenchCharts";
import { loadBenchReport } from "@/lib/dataClient";
import type { BenchReport } from "@/lib/types";

export default function BenchPage() {
  const [report, setReport] = useState<BenchReport | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    loadBenchReport()
      .then((res) => {
        if (!active) return;
        setReport(res);
        setLoading(false);
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Failed to load NegSpaceBench report");
        setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <div className="mx-auto max-w-[1400px] space-y-6 px-4 py-6">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <h1 className="text-xl font-bold text-white">
            NegSpaceBench — Retrieval vs 4M Whole-System Context
          </h1>
          <p className="mt-1 text-xs text-slate-400">
            Head-to-head ablation using the exact same `subq-savant-1.4` model across RAG-64K
            (BM25 + fastembed ONNX), GREP-AGENT-128K (15 turns), and NegSpace (Savant 4M + Snap 1.3).
          </p>
        </div>
        {report ? (
          <div className="font-mono-code rounded border border-cyan-500/30 bg-cyan-500/10 px-3 py-1.5 text-xs text-cyan-300">
            {report.mode.toUpperCase()} · {(report.corpus_tokens / 1_000_000).toFixed(2)}M tokens ·{" "}
            {report.planted_defects_count} ground-truth defects
          </div>
        ) : null}
      </div>

      {error ? (
        <div className="font-mono-code rounded border border-rose-500/40 bg-rose-500/10 p-4 text-xs text-rose-200">
          {error}
        </div>
      ) : null}

      {loading ? (
        <div className="font-mono-code py-16 text-center text-xs text-slate-400">
          Loading NegSpaceBench results...
        </div>
      ) : report ? (
        <BenchCharts report={report} />
      ) : (
        <div className="rounded-lg border border-slate-800 bg-[#0D1119] p-8 text-center">
          <p className="font-mono-code text-sm text-slate-300">
            No benchmark runs recorded yet.
          </p>
          <p className="mt-2 text-xs text-slate-500">
            Run <code className="text-cyan-400">make bench MODE=quick</code> and{" "}
            <code className="text-cyan-400">make export-snapshots</code> to populate empirical
            results.
          </p>
        </div>
      )}
    </div>
  );
}
