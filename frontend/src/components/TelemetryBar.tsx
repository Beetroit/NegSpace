"use client";

import type { RepoOption } from "@/lib/dataClient";
import type { RunTelemetrySummary } from "@/lib/types";

interface TelemetryBarProps {
  repos: RepoOption[];
  selectedRepoId: string;
  onSelectRepo: (id: string) => void;
  telemetry: RunTelemetrySummary | null;
  repoLabel: string;
  publicRedGreenCount?: number;
}

export function TelemetryBar({
  repos,
  selectedRepoId,
  onSelectRepo,
  telemetry,
  repoLabel,
  publicRedGreenCount,
}: TelemetryBarProps) {
  const tokensM = telemetry ? (telemetry.tokens_packed / 1_000_000).toFixed(2) : "0.00";
  const cachePct =
    telemetry && telemetry.cache_hit_ratio !== null
      ? `${(telemetry.cache_hit_ratio * 100).toFixed(1)}%`
      : "—";
  const costStr =
    telemetry && telemetry.equivalent_cost_usd !== null
      ? `$${telemetry.equivalent_cost_usd.toFixed(2)}`
      : "—";
  const redactedPocCount =
    telemetry && publicRedGreenCount !== undefined
      ? Math.max(0, telemetry.gate3_red_green - publicRedGreenCount)
      : 0;

  return (
    <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800/80 bg-[#0D1119] px-4 py-3">
      <div className="flex items-center gap-3">
        <label htmlFor="repo-select" className="font-mono-code text-xs uppercase text-slate-400">
          Target Repo
        </label>
        <select
          id="repo-select"
          value={selectedRepoId}
          onChange={(e) => onSelectRepo(e.target.value)}
          className="font-mono-code rounded-md border border-slate-700 bg-[#090B10] px-3 py-1.5 text-xs text-slate-100 focus:border-cyan-400 focus:outline-none"
        >
          {repos.length === 0 ? (
            <option value="">No completed runs or snapshots yet</option>
          ) : (
            repos.map((r) => (
              <option key={r.id} value={r.id}>
                {r.label}
              </option>
            ))
          )}
        </select>
        {repoLabel ? (
          <span className="font-mono-code hidden text-xs text-slate-500 md:inline">
            {repoLabel}
          </span>
        ) : null}
      </div>

      {telemetry ? (
        <div className="font-mono-code flex flex-wrap items-center gap-3 text-xs">
          <span className="rounded border border-slate-700/80 bg-slate-900/70 px-2.5 py-1 text-cyan-300">
            {tokensM}M Tokens Packed
          </span>
          <span className="rounded border border-slate-700/80 bg-slate-900/70 px-2.5 py-1 text-slate-200">
            {telemetry.calls.length} Calls
          </span>
          <span className="rounded border border-slate-700/80 bg-slate-900/70 px-2.5 py-1 text-cyan-200">
            {cachePct} Cache Hit
          </span>
          <span className="rounded border border-slate-700/80 bg-slate-900/70 px-2.5 py-1 text-amber-300">
            {costStr} Post-Promo Cost
          </span>
          <span className="rounded border border-rose-500/40 bg-rose-500/10 px-2.5 py-1 text-rose-300">
            {telemetry.gate2_confirmed} Verified Findings
          </span>
          <span className="rounded border border-emerald-500/40 bg-emerald-500/10 px-2.5 py-1 text-emerald-300">
            {telemetry.gate3_red_green} RED→GREEN PoCs
            {redactedPocCount > 0 && publicRedGreenCount !== undefined
              ? ` (${publicRedGreenCount} public · ${redactedPocCount} redacted)`
              : ""}
          </span>
        </div>
      ) : null}
    </div>
  );
}
