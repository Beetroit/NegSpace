"use client";

import { useState } from "react";
import {
  AlertTriangle,
  BookOpen,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Copy,
  EyeOff,
  FileCode2,
  ShieldCheck,
  Terminal,
  X,
} from "lucide-react";

import { GATE2_LABEL, GATE3_META, LENS_META, severityTone } from "@/lib/format";
import type { FindingRecord } from "@/lib/types";

interface ForensicDrawerProps {
  finding: FindingRecord | null;
  onCloseMobile?: () => void;
}

type InspectorTab = "summary" | "evidence" | "proof";
type TerminalTab = "red" | "patch" | "green";

function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);

  return (
    <button
      type="button"
      onClick={() => {
        void navigator.clipboard.writeText(text);
        setCopied(true);
        setTimeout(() => setCopied(false), 1400);
      }}
      aria-label="Copy snippet"
      className="inline-flex items-center gap-1 rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2 py-0.5 text-[11px] text-[var(--ink-secondary)] transition-colors duration-150 hover:border-[var(--border-strong)] hover:text-[var(--ink-primary)]"
    >
      {copied ? (
        <Check className="h-3 w-3 text-emerald-600 dark:text-emerald-400" />
      ) : (
        <Copy className="h-3 w-3" />
      )}
      <span>{copied ? "Copied" : "Copy"}</span>
    </button>
  );
}

function ConfidenceBar({
  label,
  value,
  invert,
}: {
  label: string;
  value: number;
  invert?: boolean;
}) {
  const pct = Math.round(value * 100);
  const barColor = invert
    ? pct > 35
      ? "bg-red-600 dark:bg-red-400"
      : "bg-emerald-600 dark:bg-emerald-400"
    : pct >= 72
      ? "bg-[var(--accent)]"
      : "bg-amber-600 dark:bg-amber-400";

  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between text-xs">
        <span className="text-[var(--ink-secondary)]">{label}</span>
        <span className="tabular-nums font-medium text-[var(--ink-primary)]">{pct}%</span>
      </div>
      <div className="h-1.5 w-full overflow-hidden rounded-full bg-[var(--bg-subtle)]">
        <div
          className={`h-full rounded-full transition-[width] duration-300 ease-out ${barColor}`}
          style={{ width: `${pct}%` }}
        />
      </div>
    </div>
  );
}

export function ForensicDrawer({ finding, onCloseMobile }: ForensicDrawerProps) {
  const [activeTab, setActiveTab] = useState<InspectorTab>("summary");
  const [termTab, setTermTab] = useState<TerminalTab>("red");
  const [whyOpen, setWhyOpen] = useState(false);

  if (!finding) {
    return (
      <div className="flex h-full flex-col items-center justify-center bg-[var(--bg-surface)] p-8 text-center">
        <FileCode2 className="h-6 w-6 text-[var(--ink-tertiary)]" />
        <p className="mt-3 text-sm font-medium text-[var(--ink-primary)]">No finding selected</p>
        <p className="mt-1 max-w-[240px] text-xs text-[var(--ink-tertiary)]">
          Select a node in the graph or a row from the findings list.
        </p>
      </div>
    );
  }

  const lens = LENS_META[finding.lens_id];
  const sevScore = finding.gate2?.scores?.severity_score ?? finding.severity_hint;
  const sev = severityTone(sevScore);
  const snap = finding.gate2?.scores ?? null;
  const g3 = finding.gate3;
  const g3Meta = g3 ? GATE3_META[g3.status] : null;

  const hasRed = Boolean(g3 && (g3.red_stdout || g3.red_stderr));
  const hasPatch = Boolean(g3 && g3.patch_diff);
  const hasGreen = Boolean(g3 && g3.green_stdout);

  return (
    <div
      key={finding.id}
      className="animate-panel-enter flex h-full flex-col bg-[var(--bg-surface)] text-[var(--ink-primary)]"
    >
      {/* Header */}
      <div className="shrink-0 border-b border-[var(--border-hairline)] px-4 py-3.5">
        <div className="flex items-start justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className={`inline-flex items-center gap-1.5 font-medium ${lens.color}`}>
              <span className={`h-1.5 w-1.5 rounded-full ${lens.dot}`} />
              {lens.shortLabel}
            </span>
            <span className="text-[var(--border-strong)]">·</span>
            <span className={`tabular-nums font-medium ${sev.text}`}>
              Severity {sevScore}/5
            </span>
            {g3Meta ? (
              <>
                <span className="text-[var(--border-strong)]">·</span>
                <span className={`inline-flex items-center gap-1 font-medium ${g3Meta.color}`}>
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  {g3Meta.shortLabel}
                </span>
              </>
            ) : null}
          </div>

          {onCloseMobile ? (
            <button
              type="button"
              onClick={onCloseMobile}
              aria-label="Close inspector"
              className="rounded-md border border-[var(--border-hairline)] bg-[var(--bg-subtle)] p-1 text-[var(--ink-secondary)] lg:hidden"
            >
              <X className="h-4 w-4" />
            </button>
          ) : null}
        </div>

        <h2 className="mt-2 text-[15px] font-semibold leading-snug text-[var(--ink-primary)]">
          {finding.title}
        </h2>

        <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-[var(--ink-tertiary)]">
          <span className="inline-flex items-center gap-1">
            <FileCode2 className="h-3.5 w-3.5" />
            Citation: {finding.violation_citation.match_type.toLowerCase()}
          </span>
          {finding.gate2 ? (
            <>
              <span>·</span>
              <span className="inline-flex items-center gap-1">
                <ShieldCheck className="h-3.5 w-3.5" />
                Triage: {GATE2_LABEL[finding.gate2.verdict]}
              </span>
            </>
          ) : null}
        </div>
      </div>

      {/* Underline Tab Bar (matches TopNav grammar) */}
      <div className="flex shrink-0 border-b border-[var(--border-hairline)] px-4">
        {(
          [
            { id: "summary", label: "Violation", icon: AlertTriangle },
            {
              id: "evidence",
              label: `Evidence (${finding.convention_citations.length})`,
              icon: BookOpen,
            },
            { id: "proof", label: "Proof", icon: Terminal },
          ] as const
        ).map(({ id, label, icon: Icon }) => {
          const active = activeTab === id;
          return (
            <button
              key={id}
              type="button"
              onClick={() => setActiveTab(id)}
              className={`relative inline-flex items-center gap-1.5 py-2.5 pr-4 text-xs font-medium transition-colors duration-150 ${
                active
                  ? "text-[var(--ink-primary)]"
                  : "text-[var(--ink-tertiary)] hover:text-[var(--ink-primary)]"
              }`}
            >
              <Icon
                className={`h-3.5 w-3.5 ${
                  active ? "text-[var(--accent)]" : "text-[var(--ink-tertiary)]"
                }`}
              />
              {label}
              {active ? (
                <span
                  aria-hidden="true"
                  className="absolute inset-x-0 bottom-0 right-4 h-[2px] bg-[var(--accent)]"
                />
              ) : null}
            </button>
          );
        })}
      </div>

      {/* Tab Content */}
      <div className="flex-1 overflow-y-auto">
        {activeTab === "summary" ? (
          <div className="divide-y divide-[var(--border-hairline)]">
            <div className="p-4">
              <p className="text-[13px] leading-relaxed text-[var(--ink-secondary)]">
                {finding.summary}
              </p>

              {/* Violation Source Frame */}
              <div className="mt-4 overflow-hidden rounded-lg border border-[var(--border-hairline)] bg-[var(--code-bg)]">
                <div className="flex items-center justify-between gap-2 border-b border-[var(--border-hairline)] bg-[var(--bg-subtle)] px-3 py-2">
                  <span className="font-mono-code truncate text-[11px] font-medium text-red-700 dark:text-red-300">
                    {finding.violation_citation.file_path}:{finding.violation_citation.line_start}–
                    {finding.violation_citation.line_end}
                  </span>
                  <CopyButton text={finding.violation_citation.exact_quote} />
                </div>
                <pre className="font-mono-code overflow-x-auto p-3 text-xs leading-relaxed text-[var(--ink-primary)]">
                  {finding.violation_citation.exact_quote}
                </pre>
              </div>
            </div>

            {/* Collapsible Retrieval Gap Explanation */}
            <div>
              <button
                type="button"
                onClick={() => setWhyOpen((prev) => !prev)}
                className="flex w-full items-center justify-between px-4 py-3 text-left text-xs font-medium text-[var(--ink-secondary)] transition-colors duration-150 hover:bg-[var(--bg-subtle)] hover:text-[var(--ink-primary)]"
              >
                <span className="inline-flex items-center gap-2">
                  <EyeOff className="h-3.5 w-3.5 text-[var(--ink-tertiary)]" />
                  Why keyword & RAG retrieval misses this
                </span>
                {whyOpen ? (
                  <ChevronUp className="h-3.5 w-3.5 text-[var(--ink-tertiary)]" />
                ) : (
                  <ChevronDown className="h-3.5 w-3.5 text-[var(--ink-tertiary)]" />
                )}
              </button>
              {whyOpen ? (
                <div className="px-4 pb-4 text-xs leading-relaxed text-[var(--ink-secondary)]">
                  {finding.why_retrieval_misses_it}
                </div>
              ) : null}
            </div>
          </div>
        ) : null}

        {activeTab === "evidence" ? (
          <div className="divide-y divide-[var(--border-hairline)]">
            {finding.convention_citations.map((c, idx) => (
              <div key={`${c.file_path}-${idx}`} className="p-4">
                <div className="overflow-hidden rounded-lg border border-[var(--border-hairline)] bg-[var(--code-bg)]">
                  <div className="flex items-center justify-between gap-2 border-b border-[var(--border-hairline)] bg-[var(--bg-subtle)] px-3 py-2">
                    <span className="font-mono-code truncate text-[11px] font-medium text-[var(--ink-primary)]">
                      {c.file_path}:{c.line_start}–{c.line_end}
                    </span>
                    <CopyButton text={c.exact_quote} />
                  </div>
                  <pre className="font-mono-code overflow-x-auto p-3 text-xs leading-relaxed text-[var(--ink-primary)]">
                    {c.exact_quote}
                  </pre>
                </div>
              </div>
            ))}
          </div>
        ) : null}

        {activeTab === "proof" ? (
          <div className="divide-y divide-[var(--border-hairline)]">
            {snap ? (
              <div className="space-y-3 p-4">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold text-[var(--ink-primary)]">
                    Verification Scores
                  </span>
                  <span className="tabular-nums text-[11px] text-[var(--ink-tertiary)]">
                    {Math.round(snap.severity_confidence * 100)}% conf · {snap.latency_ms}ms
                  </span>
                </div>
                <ConfidenceBar label="Real defect probability" value={snap.is_real_defect} />
                <ConfidenceBar
                  label="Whole-system context required"
                  value={snap.requires_whole_system_context}
                />
                <ConfidenceBar label="Guarded upstream" value={snap.is_guarded_upstream} invert />
                <ConfidenceBar
                  label="Intentional exception"
                  value={snap.is_intentional_exception}
                  invert
                />
              </div>
            ) : null}

            {g3 ? (
              <div className="p-4">
                <div className="overflow-hidden rounded-lg border border-[var(--border-hairline)] bg-[var(--code-bg)]">
                  <div className="flex items-center justify-between border-b border-[var(--border-hairline)] bg-[var(--bg-subtle)] px-3 py-1.5">
                    <div className="flex items-center gap-1">
                      {hasRed ? (
                        <button
                          type="button"
                          onClick={() => setTermTab("red")}
                          className={`rounded px-2 py-1 text-[11px] font-medium transition-colors duration-150 ${
                            termTab === "red"
                              ? "bg-red-600/15 text-red-700 dark:bg-red-500/20 dark:text-red-300"
                              : "text-[var(--ink-tertiary)] hover:text-[var(--ink-primary)]"
                          }`}
                        >
                          RED
                        </button>
                      ) : null}
                      {hasPatch ? (
                        <button
                          type="button"
                          onClick={() => setTermTab("patch")}
                          className={`rounded px-2 py-1 text-[11px] font-medium transition-colors duration-150 ${
                            termTab === "patch"
                              ? "bg-[var(--accent-tint)] text-[var(--accent-ink)]"
                              : "text-[var(--ink-tertiary)] hover:text-[var(--ink-primary)]"
                          }`}
                        >
                          Patch
                        </button>
                      ) : null}
                      {hasGreen ? (
                        <button
                          type="button"
                          onClick={() => setTermTab("green")}
                          className={`rounded px-2 py-1 text-[11px] font-medium transition-colors duration-150 ${
                            termTab === "green"
                              ? "bg-emerald-600/15 text-emerald-700 dark:bg-emerald-500/20 dark:text-emerald-300"
                              : "text-[var(--ink-tertiary)] hover:text-[var(--ink-primary)]"
                          }`}
                        >
                          GREEN
                        </button>
                      ) : null}
                    </div>
                    <span className="font-mono-code text-[11px] text-[var(--ink-tertiary)]">
                      {g3.runtime ?? "static"}
                    </span>
                  </div>

                  <div className="p-3">
                    {termTab === "red" && hasRed ? (
                      <pre className="font-mono-code max-h-60 overflow-auto text-[11px] leading-relaxed text-red-700 dark:text-red-300">
                        {`exit=${g3.red_exit_code}\n${g3.red_stdout}${g3.red_stderr}`}
                      </pre>
                    ) : null}
                    {termTab === "patch" && hasPatch ? (
                      <pre className="font-mono-code max-h-60 overflow-auto text-[11px] leading-relaxed text-[var(--ink-primary)]">
                        {g3.patch_diff}
                      </pre>
                    ) : null}
                    {termTab === "green" && hasGreen ? (
                      <pre className="font-mono-code max-h-60 overflow-auto text-[11px] leading-relaxed text-emerald-700 dark:text-emerald-300">
                        {`exit=${g3.green_exit_code}\n${g3.green_stdout}`}
                      </pre>
                    ) : null}
                    {!hasRed && !hasPatch && !hasGreen ? (
                      <p className="text-xs text-[var(--ink-secondary)]">
                        Static proof verified ({g3Meta?.label ?? g3.status}).
                      </p>
                    ) : null}
                  </div>
                </div>
              </div>
            ) : null}
          </div>
        ) : null}
      </div>
    </div>
  );
}
