"use client";

import { useEffect, useRef, useState } from "react";
import {
  CheckCircle2,
  FolderGit2,
  Info,
  Layers,
  ShieldAlert,
  X,
  Zap,
} from "lucide-react";

import type { RepoOption } from "@/lib/dataClient";
import { formatCost, formatRepoSlug, formatTokensCompact } from "@/lib/format";
import type { AuditRunReport } from "@/lib/types";

interface TelemetryBarProps {
  repos: RepoOption[];
  selectedRepoId: string;
  onSelectRepo: (id: string) => void;
  report: AuditRunReport | null;
  publicRedGreenCount?: number;
}

export function TelemetryBar({
  repos,
  selectedRepoId,
  onSelectRepo,
  report,
  publicRedGreenCount,
}: TelemetryBarProps) {
  const [metaOpen, setMetaOpen] = useState(false);
  const popoverRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!metaOpen) return;
    function handleOutside(e: MouseEvent) {
      if (popoverRef.current && !popoverRef.current.contains(e.target as Node)) {
        setMetaOpen(false);
      }
    }
    function handleEsc(e: KeyboardEvent) {
      if (e.key === "Escape") setMetaOpen(false);
    }
    document.addEventListener("mousedown", handleOutside);
    document.addEventListener("keydown", handleEsc);
    return () => {
      document.removeEventListener("mousedown", handleOutside);
      document.removeEventListener("keydown", handleEsc);
    };
  }, [metaOpen]);

  const telemetry = report?.telemetry ?? null;
  const tokensStr = telemetry ? formatTokensCompact(telemetry.tokens_packed) : "—";
  const cacheStr =
    telemetry && telemetry.cache_hit_ratio !== null
      ? `${(telemetry.cache_hit_ratio * 100).toFixed(0)}%`
      : "—";
  const costStr = telemetry ? formatCost(telemetry.equivalent_cost_usd) : "—";
  const redactedPocCount =
    telemetry && publicRedGreenCount !== undefined
      ? Math.max(0, telemetry.gate3_red_green - publicRedGreenCount)
      : 0;

  return (
    <div className="relative z-30 flex w-full flex-wrap items-center justify-between gap-3 border-b border-[var(--border-hairline)] bg-[var(--bg-canvas)] px-3 py-2 sm:px-5">
      {/* Left: Target Repository Selector */}
      <div className="flex min-w-0 items-center gap-2">
        <FolderGit2 className="h-4 w-4 shrink-0 text-[var(--ink-tertiary)]" />
        <label htmlFor="repo-select" className="sr-only">
          Repository
        </label>
        <select
          id="repo-select"
          name="repoSelect"
          value={selectedRepoId}
          onChange={(e) => onSelectRepo(e.target.value)}
          className="font-mono-code max-w-[220px] truncate rounded-md border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2.5 py-1 text-xs font-medium text-[var(--ink-primary)] transition-colors duration-150 hover:border-[var(--border-strong)] focus:border-[var(--accent)] focus:outline-none sm:max-w-[340px]"
        >
          {repos.length === 0 ? (
            <option value="">No runs available</option>
          ) : (
            repos.map((r) => {
              const slug = formatRepoSlug(r.label);
              const label =
                r.tokensPacked && r.tokensPacked > 0
                  ? `${slug} · ${formatTokensCompact(r.tokensPacked)}`
                  : slug;
              return (
                <option key={r.id} value={r.id}>
                  {label}
                </option>
              );
            })
          )}
        </select>
      </div>

      {/* Right: Clean Hairline Summary + Metadata Popover */}
      <div className="flex items-center gap-3 overflow-x-auto no-scrollbar">
        {telemetry ? (
          <div className="flex items-center divide-x divide-[var(--border-hairline)] text-xs text-[var(--ink-secondary)]">
            <div className="flex items-center gap-1.5 pr-3">
              <Layers className="h-3.5 w-3.5 text-[var(--ink-tertiary)]" />
              <span className="tabular-nums font-semibold text-[var(--ink-primary)]">
                {tokensStr}
              </span>
              <span className="hidden sm:inline">tokens</span>
            </div>

            <div className="flex items-center gap-1.5 px-3">
              <ShieldAlert className="h-3.5 w-3.5 text-red-600 dark:text-red-400" />
              <span className="tabular-nums font-semibold text-[var(--ink-primary)]">
                {telemetry.gate2_confirmed}
              </span>
              <span className="hidden sm:inline">verified</span>
            </div>

            <div className="flex items-center gap-1.5 px-3">
              <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" />
              <span className="tabular-nums font-semibold text-emerald-700 dark:text-emerald-300">
                {telemetry.gate3_red_green}
              </span>
              <span className="hidden sm:inline">proofs</span>
            </div>

            <div className="hidden items-center gap-1.5 pl-3 md:flex">
              <Zap className="h-3.5 w-3.5 text-[var(--accent)]" />
              <span className="tabular-nums font-semibold text-[var(--ink-primary)]">
                {cacheStr}
              </span>
              <span>cache</span>
            </div>
          </div>
        ) : null}

        {report && telemetry ? (
          <div className="relative" ref={popoverRef}>
            <button
              type="button"
              onClick={() => setMetaOpen((prev) => !prev)}
              aria-expanded={metaOpen}
              className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs font-medium transition-colors duration-150 ${
                metaOpen
                  ? "border-[var(--accent)] bg-[var(--accent-tint)] text-[var(--accent-ink)]"
                  : "border-[var(--border-hairline)] bg-[var(--bg-surface)] text-[var(--ink-secondary)] hover:border-[var(--border-strong)] hover:text-[var(--ink-primary)]"
              }`}
            >
              <Info className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Run details</span>
            </button>

            {metaOpen ? (
              <div className="animate-panel-enter fixed right-3 top-24 z-50 w-[min(360px,calc(100vw-24px))] overflow-hidden rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)] shadow-lg sm:absolute sm:right-0 sm:top-9">
                <div className="flex items-center justify-between border-b border-[var(--border-hairline)] px-3.5 py-2.5">
                  <span className="text-xs font-semibold text-[var(--ink-primary)]">
                    Run Metadata
                  </span>
                  <button
                    type="button"
                    onClick={() => setMetaOpen(false)}
                    aria-label="Close run details"
                    className="rounded p-1 text-[var(--ink-tertiary)] hover:bg-[var(--bg-subtle)] hover:text-[var(--ink-primary)]"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>

                {/* Hairline-divided 2x2 grid (no nested rounded boxes) */}
                <dl className="grid grid-cols-2 gap-px bg-[var(--border-hairline)] text-xs">
                  <div className="bg-[var(--bg-surface)] p-3">
                    <dt className="text-[11px] text-[var(--ink-tertiary)]">Run ID</dt>
                    <dd className="font-mono-code mt-0.5 truncate text-[var(--ink-primary)]">
                      {report.run_id}
                    </dd>
                  </div>
                  <div className="bg-[var(--bg-surface)] p-3">
                    <dt className="text-[11px] text-[var(--ink-tertiary)]">Estimated Cost</dt>
                    <dd className="tabular-nums mt-0.5 font-semibold text-[var(--ink-primary)]">
                      {costStr}
                    </dd>
                  </div>
                  <div className="bg-[var(--bg-surface)] p-3">
                    <dt className="text-[11px] text-[var(--ink-tertiary)]">Prompt / Cached</dt>
                    <dd className="tabular-nums mt-0.5 text-[var(--ink-primary)]">
                      {formatTokensCompact(telemetry.total_prompt_tokens)} /{" "}
                      {formatTokensCompact(telemetry.total_cached_tokens)}
                    </dd>
                  </div>
                  <div className="bg-[var(--bg-surface)] p-3">
                    <dt className="text-[11px] text-[var(--ink-tertiary)]">Model Calls</dt>
                    <dd className="tabular-nums mt-0.5 text-[var(--ink-primary)]">
                      {telemetry.calls.length} calls ({cacheStr} hit)
                    </dd>
                  </div>
                </dl>

                {/* Funnel Row */}
                <div className="border-t border-[var(--border-hairline)] px-3.5 py-3">
                  <div className="mb-2 text-[11px] font-medium text-[var(--ink-tertiary)]">
                    Verification Funnel
                  </div>
                  <div className="grid grid-cols-4 divide-x divide-[var(--border-hairline)] text-center text-xs">
                    <div>
                      <div className="tabular-nums font-semibold text-[var(--ink-primary)]">
                        {telemetry.total_candidates}
                      </div>
                      <div className="text-[11px] text-[var(--ink-tertiary)]">Raw</div>
                    </div>
                    <div>
                      <div className="tabular-nums font-semibold text-[var(--ink-primary)]">
                        {telemetry.gate1_verified}
                      </div>
                      <div className="text-[11px] text-[var(--ink-tertiary)]">Grounded</div>
                    </div>
                    <div>
                      <div className="tabular-nums font-semibold text-[var(--ink-primary)]">
                        {telemetry.gate2_confirmed}
                      </div>
                      <div className="text-[11px] text-[var(--ink-tertiary)]">Triaged</div>
                    </div>
                    <div>
                      <div className="tabular-nums font-semibold text-emerald-700 dark:text-emerald-300">
                        {telemetry.gate3_red_green}
                      </div>
                      <div className="text-[11px] text-[var(--ink-tertiary)]">Proved</div>
                    </div>
                  </div>

                  {redactedPocCount > 0 && publicRedGreenCount !== undefined ? (
                    <div className="mt-2.5 border-t border-[var(--border-hairline)] pt-2 text-[11px] text-[var(--ink-tertiary)]">
                      {publicRedGreenCount} public · {redactedPocCount} redacted for disclosure
                    </div>
                  ) : null}
                </div>
              </div>
            ) : null}
          </div>
        ) : null}
      </div>
    </div>
  );
}
