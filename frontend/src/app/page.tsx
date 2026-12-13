"use client";

import { useEffect, useState } from "react";

import { EvidenceGraph } from "@/components/EvidenceGraph";
import { ForensicDrawer } from "@/components/ForensicDrawer";
import { TelemetryBar } from "@/components/TelemetryBar";
import { listAvailableRepos, loadRunReport, type RepoOption } from "@/lib/dataClient";
import type { AuditRunReport, Gate3Status, LensId } from "@/lib/types";

export default function EvidenceExplorerPage() {
  const [repos, setRepos] = useState<RepoOption[]>([]);
  const [selectedId, setSelectedId] = useState<string>("");
  const [report, setReport] = useState<AuditRunReport | null>(null);
  const [selectedFindingId, setSelectedFindingId] = useState<string | null>(null);
  const [lensFilter, setLensFilter] = useState<LensId | "ALL">("ALL");
  const [proofFilter, setProofFilter] = useState<Gate3Status | "ALL">("ALL");
  const [minSeverity, setMinSeverity] = useState<number>(1);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState<boolean>(true);

  useEffect(() => {
    let active = true;
    listAvailableRepos()
      .then((items) => {
        if (!active) return;
        setRepos(items);
        if (items.length > 0) {
          setSelectedId(items[0].id);
        } else {
          setLoading(false);
        }
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Failed to load repositories");
        setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    const opt = repos.find((r) => r.id === selectedId);
    if (!opt) return;
    let active = true;
    setLoading(true);
    setError(null);
    loadRunReport(opt)
      .then((rep) => {
        if (!active) return;
        setReport(rep);
        setSelectedFindingId(rep.findings[0]?.id ?? null);
        setLoading(false);
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Failed to load audit report");
        setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [repos, selectedId]);

  const selectedFinding =
    report?.findings.find((f) => f.id === selectedFindingId) ?? null;
  const publicRedGreenCount = report
    ? report.findings.filter((f) => f.gate3?.status === "VERIFIED_RED_GREEN").length
    : undefined;

  return (
    <div className="min-h-screen">
      <TelemetryBar
        repos={repos}
        selectedRepoId={selectedId}
        onSelectRepo={setSelectedId}
        telemetry={report?.telemetry ?? null}
        repoLabel={report?.repo_label ?? ""}
        publicRedGreenCount={publicRedGreenCount}
      />

      <div className="mx-auto max-w-[1600px] space-y-4 px-4 py-4">
        {/* Filter Bar */}
        <div className="font-mono-code flex flex-wrap items-center gap-4 rounded-lg border border-slate-800 bg-[#0D1119] px-4 py-2.5 text-xs">
          <label htmlFor="lens-filter" className="flex items-center gap-2 text-slate-300">
            <span className="text-slate-400">Lens:</span>
            <select
              id="lens-filter"
              name="lensFilter"
              value={lensFilter}
              onChange={(e) => setLensFilter(e.target.value as LensId | "ALL")}
              className="rounded border border-slate-700 bg-[#090B10] px-2 py-1 text-slate-100"
            >
              <option value="ALL">All 5 Lenses</option>
              <option value="unwritten_conventions">Unwritten Conventions</option>
              <option value="spec_vs_code_drift">Spec vs Code Drift</option>
              <option value="cross_boundary_contracts">Cross-Boundary Contracts</option>
              <option value="trust_auth_gaps">Trust & Auth Gaps</option>
              <option value="asymmetric_failure_paths">Asymmetric Failure Paths</option>
            </select>
          </label>

          <label htmlFor="proof-filter" className="flex items-center gap-2 text-slate-300">
            <span className="text-slate-400">Proof Status:</span>
            <select
              id="proof-filter"
              name="proofFilter"
              value={proofFilter}
              onChange={(e) => setProofFilter(e.target.value as Gate3Status | "ALL")}
              className="rounded border border-slate-700 bg-[#090B10] px-2 py-1 text-slate-100"
            >
              <option value="ALL">All Statuses</option>
              <option value="VERIFIED_RED_GREEN">VERIFIED_RED_GREEN</option>
              <option value="VERIFIED_RED_ONLY">VERIFIED_RED_ONLY</option>
              <option value="SNAP_VERIFIED_STATIC">SNAP_VERIFIED_STATIC</option>
            </select>
          </label>

          <label htmlFor="severity-filter" className="flex items-center gap-2 text-slate-300">
            <span className="text-slate-400">Min Severity:</span>
            <select
              id="severity-filter"
              name="minSeverity"
              value={minSeverity}
              onChange={(e) => setMinSeverity(Number(e.target.value))}
              className="rounded border border-slate-700 bg-[#090B10] px-2 py-1 text-slate-100"
            >
              {[1, 2, 3, 4, 5].map((s) => (
                <option key={s} value={s}>
                  {s}+ / 5
                </option>
              ))}
            </select>
          </label>
        </div>

        {error ? (
          <div className="font-mono-code rounded-lg border border-rose-500/40 bg-rose-500/10 p-4 text-xs text-rose-200">
            {error}
          </div>
        ) : null}

        {loading ? (
          <div className="font-mono-code flex h-[420px] items-center justify-center rounded-lg border border-slate-800 bg-[#0B0F17] text-xs text-slate-400">
            Loading Evidence Graph...
          </div>
        ) : (
          <EvidenceGraph
            graph={report?.evidence_graph ?? { nodes: [], edges: [] }}
            findings={report?.findings ?? []}
            selectedFindingId={selectedFindingId}
            onSelectFinding={setSelectedFindingId}
            lensFilter={lensFilter}
            proofFilter={proofFilter}
            minSeverity={minSeverity}
          />
        )}

        <ForensicDrawer finding={selectedFinding} />
      </div>
    </div>
  );
}
