"use client";

import { useEffect, useMemo, useState } from "react";
import {
  CheckCircle2,
  ChevronRight,
  List,
  Loader2,
  Network,
  PanelLeftClose,
  PanelLeftOpen,
} from "lucide-react";

import { EvidenceGraph } from "@/components/EvidenceGraph";
import { ForensicDrawer } from "@/components/ForensicDrawer";
import { TelemetryBar } from "@/components/TelemetryBar";
import { listAvailableRepos, loadRunReport, type RepoOption } from "@/lib/dataClient";
import { LENS_META, severityTone, sortFindings } from "@/lib/format";
import type { AuditRunReport, Gate3Status, LensId } from "@/lib/types";

export default function EvidenceExplorerPage() {
  const [repos, setRepos] = useState<RepoOption[]>([]);
  const [selectedId, setSelectedId] = useState<string>("");
  const [report, setReport] = useState<AuditRunReport | null>(null);
  const [selectedFindingId, setSelectedFindingId] = useState<string | null>(null);
  const [focusNonce, setFocusNonce] = useState<number>(0);
  const [lensFilter, setLensFilter] = useState<LensId | "ALL">("ALL");
  const [proofFilter, setProofFilter] = useState<Gate3Status | "ALL">("ALL");
  const [minSeverity, setMinSeverity] = useState<number>(1);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [railOpen, setRailOpen] = useState<boolean>(true);
  const [mobileView, setMobileView] = useState<"list" | "graph">("list");
  const [mobileSheetOpen, setMobileSheetOpen] = useState<boolean>(false);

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
        const sorted = sortFindings(rep.findings);
        setReport(rep);
        setSelectedFindingId(sorted[0]?.id ?? null);
        setFocusNonce((n) => n + 1);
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

  const sortedFindings = useMemo(
    () => (report ? sortFindings(report.findings) : []),
    [report],
  );

  const filteredFindings = useMemo(() => {
    return sortedFindings.filter((f) => {
      if (lensFilter !== "ALL" && f.lens_id !== lensFilter) return false;
      const g3 = f.gate3?.status ?? "PENDING";
      if (proofFilter !== "ALL" && g3 !== proofFilter) return false;
      const sev = f.gate2?.scores?.severity_score ?? f.severity_hint;
      return sev >= minSeverity;
    });
  }, [sortedFindings, lensFilter, proofFilter, minSeverity]);

  const selectedFinding =
    report?.findings.find((f) => f.id === selectedFindingId) ?? null;

  const publicRedGreenCount = report
    ? report.findings.filter((f) => f.gate3?.status === "VERIFIED_RED_GREEN").length
    : undefined;

  function handleSelectFinding(id: string, openMobile = false) {
    setSelectedFindingId(id);
    setFocusNonce((n) => n + 1);
    if (openMobile) {
      setMobileSheetOpen(true);
    }
  }

  return (
    <div className="flex h-[calc(100dvh-48px)] w-full flex-col overflow-hidden bg-[var(--bg-canvas)]">
      <TelemetryBar
        repos={repos}
        selectedRepoId={selectedId}
        onSelectRepo={setSelectedId}
        report={report}
        publicRedGreenCount={publicRedGreenCount}
      />

      {error ? (
        <div className="border-b border-red-500/30 bg-red-500/10 px-4 py-2 text-xs text-red-700 dark:text-red-300">
          {error}
        </div>
      ) : null}

      {/* Mobile Switcher */}
      <div className="flex items-center justify-between border-b border-[var(--border-hairline)] bg-[var(--bg-surface)] px-3 py-2 lg:hidden">
        <div className="inline-flex rounded-md border border-[var(--border-hairline)] bg-[var(--bg-subtle)] p-0.5">
          <button
            type="button"
            onClick={() => setMobileView("list")}
            className={`inline-flex items-center gap-1.5 rounded px-2.5 py-1 text-xs font-medium transition-colors duration-150 ${
              mobileView === "list"
                ? "bg-[var(--bg-surface)] text-[var(--ink-primary)] shadow-xs"
                : "text-[var(--ink-secondary)] hover:text-[var(--ink-primary)]"
            }`}
          >
            <List className="h-3.5 w-3.5" />
            Findings ({filteredFindings.length})
          </button>
          <button
            type="button"
            onClick={() => setMobileView("graph")}
            className={`inline-flex items-center gap-1.5 rounded px-2.5 py-1 text-xs font-medium transition-colors duration-150 ${
              mobileView === "graph"
                ? "bg-[var(--bg-surface)] text-[var(--ink-primary)] shadow-xs"
                : "text-[var(--ink-secondary)] hover:text-[var(--ink-primary)]"
            }`}
          >
            <Network className="h-3.5 w-3.5" />
            Graph
          </button>
        </div>

        {selectedFinding ? (
          <button
            type="button"
            onClick={() => setMobileSheetOpen(true)}
            className="inline-flex items-center gap-1 rounded-md border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2.5 py-1 text-xs font-medium text-[var(--accent-ink)]"
          >
            Details
            <ChevronRight className="h-3.5 w-3.5" />
          </button>
        ) : null}
      </div>

      {/* Main Split Workbench */}
      <div className="relative flex min-h-0 flex-1 overflow-hidden">
        {/* Left Findings Rail — flat hairline-divided rows (no card inception) */}
        <aside
          className={`${
            mobileView === "list" ? "flex w-full" : "hidden"
          } lg:flex shrink-0 flex-col border-r border-[var(--border-hairline)] bg-[var(--bg-surface)] transition-[width] duration-150 ${
            railOpen ? "lg:w-[272px] xl:w-[292px]" : "lg:w-11"
          }`}
        >
          <div className="hidden items-center justify-between border-b border-[var(--border-hairline)] px-3 py-2.5 lg:flex">
            {railOpen ? (
              <span className="text-xs font-semibold text-[var(--ink-primary)]">
                Findings{" "}
                <span className="tabular-nums ml-1 font-normal text-[var(--ink-tertiary)]">
                  {filteredFindings.length}
                </span>
              </span>
            ) : null}
            <button
              type="button"
              onClick={() => setRailOpen((prev) => !prev)}
              aria-label={railOpen ? "Collapse findings rail" : "Expand findings rail"}
              className="rounded p-1 text-[var(--ink-tertiary)] transition-colors duration-150 hover:bg-[var(--bg-subtle)] hover:text-[var(--ink-primary)]"
            >
              {railOpen ? (
                <PanelLeftClose className="h-4 w-4" />
              ) : (
                <PanelLeftOpen className="h-4 w-4" />
              )}
            </button>
          </div>

          {railOpen || mobileView === "list" ? (
            <div className="flex-1 divide-y divide-[var(--border-hairline)] overflow-y-auto">
              {loading ? (
                <div className="flex items-center justify-center py-12 text-xs text-[var(--ink-tertiary)]">
                  <Loader2 className="mr-2 h-4 w-4 animate-spin text-[var(--accent)]" />
                  Loading…
                </div>
              ) : filteredFindings.length === 0 ? (
                <div className="py-10 text-center text-xs text-[var(--ink-tertiary)]">
                  No findings match filters.
                </div>
              ) : (
                filteredFindings.map((f) => {
                  const active = f.id === selectedFindingId;
                  const sevScore = f.gate2?.scores?.severity_score ?? f.severity_hint;
                  const sev = severityTone(sevScore);
                  const lens = LENS_META[f.lens_id];
                  const hasRedGreen = f.gate3?.status === "VERIFIED_RED_GREEN";

                  return (
                    <button
                      key={f.id}
                      type="button"
                      onClick={() => handleSelectFinding(f.id, true)}
                      className={`w-full px-3.5 py-3 text-left transition-colors duration-150 ${
                        active
                          ? "bg-[var(--accent-tint)]"
                          : "hover:bg-[var(--bg-subtle)]"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className={`text-[11px] font-medium ${lens.color}`}>
                          {lens.shortLabel}
                        </span>
                        <div className="flex items-center gap-1.5">
                          {hasRedGreen ? (
                            <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" />
                          ) : null}
                          <span
                            className={`tabular-nums inline-flex items-center gap-1 text-[11px] font-medium ${sev.text}`}
                          >
                            <span className={`h-1.5 w-1.5 rounded-full ${sev.dot}`} />
                            S{sevScore}
                          </span>
                        </div>
                      </div>
                      <div className="mt-1 line-clamp-2 text-[13px] font-medium leading-snug text-[var(--ink-primary)]">
                        {f.title}
                      </div>
                      <div className="font-mono-code mt-1 truncate text-[11px] text-[var(--ink-tertiary)]">
                        {f.violation_citation.file_path}
                      </div>
                    </button>
                  );
                })
              )}
            </div>
          ) : null}
        </aside>

        {/* Center Evidence Graph */}
        <section
          className={`${
            mobileView === "graph" ? "flex" : "hidden"
          } lg:flex min-w-0 flex-1 flex-col`}
        >
          {loading ? (
            <div className="flex h-full items-center justify-center bg-[var(--bg-canvas)] text-xs text-[var(--ink-tertiary)]">
              <Loader2 className="mr-2 h-4 w-4 animate-spin text-[var(--accent)]" />
              Loading graph…
            </div>
          ) : (
            <EvidenceGraph
              graph={report?.evidence_graph ?? { nodes: [], edges: [] }}
              findings={sortedFindings}
              selectedFindingId={selectedFindingId}
              focusNonce={focusNonce}
              onSelectFinding={(id) => handleSelectFinding(id, true)}
              lensFilter={lensFilter}
              onLensFilterChange={setLensFilter}
              proofFilter={proofFilter}
              onProofFilterChange={setProofFilter}
              minSeverity={minSeverity}
              onMinSeverityChange={setMinSeverity}
            />
          )}
        </section>

        {/* Right Docked Forensic Inspector */}
        <aside className="hidden h-full w-[420px] shrink-0 border-l border-[var(--border-hairline)] lg:block xl:w-[460px]">
          <ForensicDrawer finding={selectedFinding} />
        </aside>

        {/* Mobile Inspector Sheet */}
        {mobileSheetOpen && selectedFinding ? (
          <div className="fixed inset-0 z-50 bg-black/40 lg:hidden">
            <div className="h-full w-full bg-[var(--bg-surface)]">
              <ForensicDrawer
                finding={selectedFinding}
                onCloseMobile={() => setMobileSheetOpen(false)}
              />
            </div>
          </div>
        ) : null}
      </div>
    </div>
  );
}
