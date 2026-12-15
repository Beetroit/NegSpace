"use client";

import { useEffect, useRef, useState } from "react";
import { BarChart3, Info, Layers, Loader2, Target, X } from "lucide-react";

import { BenchCharts } from "@/components/BenchCharts";
import { loadBenchReport } from "@/lib/dataClient";
import { formatTokensCompact } from "@/lib/format";
import type { BenchReport } from "@/lib/types";

export default function BenchPage() {
  const [report, setReport] = useState<BenchReport | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [metaOpen, setMetaOpen] = useState(false);
  const popoverRef = useRef<HTMLDivElement>(null);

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
        setError(err instanceof Error ? err.message : "Failed to load benchmark report");
        setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!metaOpen) return;
    function onDocClick(e: MouseEvent) {
      if (popoverRef.current && !popoverRef.current.contains(e.target as Node)) {
        setMetaOpen(false);
      }
    }
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") setMetaOpen(false);
    }
    document.addEventListener("mousedown", onDocClick);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDocClick);
      document.removeEventListener("keydown", onKey);
    };
  }, [metaOpen]);

  return (
    <div className="w-full px-3 py-5 sm:px-5 lg:px-6">
      {/* Page Header */}
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-hairline)] pb-4">
        <div className="flex items-center gap-3">
          <BarChart3 className="h-5 w-5 text-[var(--accent)]" />
          <div>
            <h1 className="text-lg font-semibold tracking-[-0.02em] text-[var(--ink-primary)] sm:text-xl">
              NegSpaceBench
            </h1>
            <p className="text-xs text-[var(--ink-secondary)]">
              {report
                ? `Controlled ${formatTokensCompact(report.corpus_tokens)}-token ablation${
                    report.corpus_tokens > 1_000_000
                      ? ` (${(report.corpus_tokens / 1_000_000).toFixed(2)}× beyond 1M models)`
                      : ""
                  } · Same SubQ Savant 1.4 backbone · ${report.planted_defects_count} zero-keyword defects.`
                : "Retrieval baselines vs. whole-system context across planted defects"}
            </p>
          </div>
        </div>

        {report ? (
          <div className="flex flex-wrap items-center gap-3">
            <div className="tabular-nums inline-flex items-center gap-2 text-xs text-[var(--ink-secondary)]">
              <Layers className="h-3.5 w-3.5 text-[var(--ink-tertiary)]" />
              <span>{formatTokensCompact(report.corpus_tokens)} tokens</span>
              <span className="text-[var(--border-strong)]">·</span>
              <Target className="h-3.5 w-3.5 text-[var(--ink-tertiary)]" />
              <span>{report.planted_defects_count} defects</span>
            </div>

            <div className="relative" ref={popoverRef}>
              <button
                type="button"
                onClick={() => setMetaOpen((prev) => !prev)}
                aria-expanded={metaOpen}
                className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1.5 text-xs font-medium transition-colors duration-150 ${
                  metaOpen
                    ? "border-[var(--accent)] bg-[var(--accent-tint)] text-[var(--accent-ink)]"
                    : "border-[var(--border-hairline)] bg-[var(--bg-surface)] text-[var(--ink-secondary)] hover:border-[var(--border-strong)] hover:text-[var(--ink-primary)]"
                }`}
              >
                <Info className="h-3.5 w-3.5" />
                <span>Metadata</span>
              </button>

              {metaOpen ? (
                <div className="animate-panel-enter absolute right-0 top-10 z-40 w-[min(340px,calc(100vw-24px))] overflow-hidden rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)] shadow-lg">
                  <div className="flex items-center justify-between border-b border-[var(--border-hairline)] px-3.5 py-2.5">
                    <span className="text-xs font-semibold text-[var(--ink-primary)]">
                      Benchmark Metadata
                    </span>
                    <button
                      type="button"
                      onClick={() => setMetaOpen(false)}
                      aria-label="Close metadata"
                      className="rounded p-1 text-[var(--ink-tertiary)] hover:bg-[var(--bg-subtle)] hover:text-[var(--ink-primary)]"
                    >
                      <X className="h-3.5 w-3.5" />
                    </button>
                  </div>
                  <dl className="grid grid-cols-2 gap-px bg-[var(--border-hairline)] text-xs">
                    <div className="bg-[var(--bg-surface)] p-3">
                      <dt className="text-[11px] text-[var(--ink-tertiary)]">Bench ID</dt>
                      <dd className="font-mono-code mt-0.5 truncate text-[var(--ink-primary)]">
                        {report.bench_id}
                      </dd>
                    </div>
                    <div className="bg-[var(--bg-surface)] p-3">
                      <dt className="text-[11px] text-[var(--ink-tertiary)]">Mode</dt>
                      <dd className="mt-0.5 font-medium capitalize text-[var(--ink-primary)]">
                        {report.mode}
                      </dd>
                    </div>
                    <div className="bg-[var(--bg-surface)] p-3">
                      <dt className="text-[11px] text-[var(--ink-tertiary)]">Track</dt>
                      <dd className="font-mono-code mt-0.5 truncate text-[var(--ink-primary)]">
                        {report.track}
                      </dd>
                    </div>
                    <div className="bg-[var(--bg-surface)] p-3">
                      <dt className="text-[11px] text-[var(--ink-tertiary)]">Systems</dt>
                      <dd className="tabular-nums mt-0.5 text-[var(--ink-primary)]">
                        {report.systems.length} evaluated
                      </dd>
                    </div>
                  </dl>
                </div>
              ) : null}
            </div>
          </div>
        ) : null}
      </div>

      {error ? (
        <div className="mb-4 rounded-lg border border-red-500/30 bg-red-500/10 p-4 text-xs text-red-700 dark:text-red-300">
          {error}
        </div>
      ) : null}

      {loading ? (
        <div className="flex h-72 items-center justify-center text-xs text-[var(--ink-tertiary)]">
          <Loader2 className="mr-2 h-4 w-4 animate-spin text-[var(--accent)]" />
          Loading benchmarks…
        </div>
      ) : report ? (
        <BenchCharts report={report} />
      ) : (
        <div className="rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-10 text-center">
          <p className="text-sm font-medium text-[var(--ink-primary)]">
            No benchmark runs recorded
          </p>
          <p className="font-mono-code mt-2 text-xs text-[var(--ink-tertiary)]">
            make bench MODE=quick &amp;&amp; make export-snapshots
          </p>
        </div>
      )}
    </div>
  );
}
