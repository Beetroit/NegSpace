"use client";

import { useEffect, useMemo, useState } from "react";
import {
  Activity,
  AlertCircle,
  Check,
  CheckCircle2,
  Copy,
  Eye,
  EyeOff,
  FolderGit2,
  KeyRound,
  Layers,
  Loader2,
  Play,
  ShieldCheck,
  Terminal,
} from "lucide-react";

import { canRunLiveAudit, getApiUrl, getRunEventsUrl, startLiveAudit } from "@/lib/dataClient";
import type { LensId, RunSseEvent } from "@/lib/types";

const ALL_LENSES: LensId[] = [
  "unwritten_conventions",
  "spec_vs_code_drift",
  "cross_boundary_contracts",
  "trust_auth_gaps",
  "asymmetric_failure_paths",
];

const QUICK_REPOS = [
  { label: "vercel/ai", url: "https://github.com/vercel/ai" },
  { label: "anomalyco/opencode", url: "https://github.com/anomalyco/opencode" },
];

const PIPELINE_STAGES = [
  { id: "PACKING", label: "Pack" },
  { id: "SWEEPING", label: "Sweep" },
  { id: "GATE1", label: "Ground" },
  { id: "GATE2", label: "Triage" },
  { id: "GATE3", label: "Prove" },
] as const;

function resolveStageIndex(events: RunSseEvent[]): number {
  let maxIdx = -1;
  for (const ev of events) {
    const raw = (ev.phase ?? ev.status ?? ev.event_type ?? "").toUpperCase();
    if (raw.includes("DONE") || raw.includes("COMPLET")) return PIPELINE_STAGES.length;
    if (raw.includes("GATE3") || raw.includes("POC")) maxIdx = Math.max(maxIdx, 4);
    else if (raw.includes("GATE2") || raw.includes("SNAP")) maxIdx = Math.max(maxIdx, 3);
    else if (raw.includes("GATE1") || raw.includes("VERIFY")) maxIdx = Math.max(maxIdx, 2);
    else if (raw.includes("SWEEP") || raw.includes("LENS")) maxIdx = Math.max(maxIdx, 1);
    else if (raw.includes("PACK")) maxIdx = Math.max(maxIdx, 0);
  }
  return maxIdx;
}

function summarizeEvent(ev: RunSseEvent): string {
  if (ev.message) return ev.message;
  const parts: string[] = [];
  if (ev.phase) parts.push(ev.phase);
  if (ev.lens_id) parts.push(ev.lens_id.replace(/_/g, " "));
  if (ev.files !== undefined) parts.push(`${ev.files} files`);
  if (ev.tokens !== undefined) parts.push(`${(ev.tokens / 1_000_000).toFixed(2)}M tokens`);
  if (ev.candidates !== undefined) parts.push(`${ev.candidates} candidates`);
  if (ev.status) parts.push(ev.status);
  return parts.length > 0 ? parts.join(" · ") : ev.event_type;
}

export function LiveRunPanel() {
  const liveEnabled = canRunLiveAudit();
  const [repoUrl, setRepoUrl] = useState("https://github.com/vercel/ai");
  const [apiKey, setApiKey] = useState("");
  const [showKey, setShowKey] = useState(false);
  const [passes, setPasses] = useState(1);
  const [runPoc, setRunPoc] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [activeRunId, setActiveRunId] = useState<string | null>(null);
  const [events, setEvents] = useState<RunSseEvent[]>([]);
  const [copied, setCopied] = useState(false);
  const [showRaw, setShowRaw] = useState(false);
  const [sandboxState, setSandboxState] = useState<
    "checking" | "ready" | "degraded" | "offline"
  >(liveEnabled ? "checking" : "offline");

  useEffect(() => {
    const apiBase = getApiUrl();
    if (!liveEnabled || !apiBase) {
      setSandboxState("offline");
      return;
    }
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 5000);
    fetch(`${apiBase}/health`, { cache: "no-store", signal: ctrl.signal })
      .then(async (res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data = (await res.json()) as { status?: string; sandbox_ok?: boolean };
        if (data.status === "ok" && data.sandbox_ok) {
          setSandboxState("ready");
        } else if (data.status === "ok") {
          setSandboxState("degraded");
        } else {
          setSandboxState("offline");
        }
      })
      .catch(() => {
        if (!ctrl.signal.aborted) {
          setSandboxState("offline");
        }
      })
      .finally(() => clearTimeout(timer));
    return () => {
      clearTimeout(timer);
      ctrl.abort();
    };
  }, [liveEnabled]);

  useEffect(() => {
    if (!activeRunId || !liveEnabled) return;
    const src = new EventSource(getRunEventsUrl(activeRunId));
    src.onmessage = (ev) => {
      try {
        const parsed = JSON.parse(ev.data) as RunSseEvent;
        setEvents((prev) => [...prev, parsed]);
        if (parsed.event_type === "done" || parsed.event_type === "error") {
          src.close();
        }
      } catch {
        // ignore keep-alive or malformed event
      }
    };
    src.onerror = () => {
      src.close();
    };
    return () => src.close();
  }, [activeRunId, liveEnabled]);

  const stageIdx = useMemo(() => resolveStageIndex(events), [events]);
  const cliCommand = `make audit REPO="${repoUrl}"`;

  async function handleStart(e: React.FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    setEvents([]);
    try {
      const summary = await startLiveAudit(
        {
          repo_url: repoUrl,
          lenses: ALL_LENSES,
          passes_per_lens: passes,
          run_poc: runPoc,
          include_multimodal: true,
        },
        apiKey,
      );
      setActiveRunId(summary.run_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to start audit");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
      {/* Left Column: Launch Form */}
      <div className="space-y-4 xl:col-span-5">
        <form
          onSubmit={handleStart}
          className="space-y-4 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-5"
        >
          <div>
            <div className="mb-1.5 flex items-center justify-between gap-2">
              <label
                htmlFor="audit-repo-url"
                className="inline-flex items-center gap-1.5 text-xs font-medium text-[var(--ink-primary)]"
              >
                <FolderGit2 className="h-3.5 w-3.5 text-[var(--ink-tertiary)]" />
                Repository URL
              </label>
              <div className="flex items-center gap-1.5">
                {QUICK_REPOS.map((q) => (
                  <button
                    key={q.label}
                    type="button"
                    onClick={() => setRepoUrl(q.url)}
                    className="font-mono-code rounded border border-[var(--border-hairline)] bg-[var(--bg-subtle)] px-1.5 py-0.5 text-[11px] text-[var(--ink-secondary)] transition-colors duration-150 hover:border-[var(--border-strong)] hover:text-[var(--ink-primary)]"
                  >
                    {q.label}
                  </button>
                ))}
              </div>
            </div>
            <input
              id="audit-repo-url"
              name="repoUrl"
              type="url"
              required
              value={repoUrl}
              onChange={(e) => setRepoUrl(e.target.value)}
              placeholder="https://github.com/owner/repo"
              className="font-mono-code w-full rounded-md border border-[var(--border-hairline)] bg-[var(--bg-canvas)] px-3 py-2 text-xs text-[var(--ink-primary)] placeholder:text-[var(--ink-tertiary)] focus:border-[var(--accent)] focus:outline-none"
            />
          </div>

          <div>
            <label
              htmlFor="audit-api-key"
              className="mb-1.5 inline-flex items-center gap-1.5 text-xs font-medium text-[var(--ink-primary)]"
            >
              <KeyRound className="h-3.5 w-3.5 text-[var(--ink-tertiary)]" />
              API Key
              <span className="font-normal text-[var(--ink-tertiary)]">
                (sent per request, never saved)
              </span>
            </label>
            <div className="relative">
              <input
                id="audit-api-key"
                name="subqApiKey"
                type={showKey ? "text" : "password"}
                autoComplete="off"
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                placeholder="subq_..."
                className="font-mono-code w-full rounded-md border border-[var(--border-hairline)] bg-[var(--bg-canvas)] py-2 pl-3 pr-9 text-xs text-[var(--ink-primary)] placeholder:text-[var(--ink-tertiary)] focus:border-[var(--accent)] focus:outline-none"
              />
              <button
                type="button"
                onClick={() => setShowKey((prev) => !prev)}
                aria-label={showKey ? "Hide API key" : "Show API key"}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded p-1 text-[var(--ink-tertiary)] hover:text-[var(--ink-primary)]"
              >
                {showKey ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
              </button>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <div className="mb-1.5 flex items-center gap-1.5 text-xs font-medium text-[var(--ink-primary)]">
                <Layers className="h-3.5 w-3.5 text-[var(--ink-tertiary)]" />
                Sweep Depth
              </div>
              <div className="grid grid-cols-2 rounded-md border border-[var(--border-hairline)] bg-[var(--bg-subtle)] p-0.5 text-xs">
                {[
                  { val: 1, label: "1 Pass" },
                  { val: 2, label: "2 Passes" },
                ].map((opt) => (
                  <button
                    key={opt.val}
                    type="button"
                    onClick={() => setPasses(opt.val)}
                    className={`rounded py-1.5 font-medium transition-colors duration-150 ${
                      passes === opt.val
                        ? "bg-[var(--bg-surface)] text-[var(--ink-primary)] shadow-xs"
                        : "text-[var(--ink-secondary)] hover:text-[var(--ink-primary)]"
                    }`}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>
            </div>

            <div className="flex flex-col justify-end">
              <label
                htmlFor="audit-run-poc"
                className="flex cursor-pointer items-center justify-between rounded-md border border-[var(--border-hairline)] bg-[var(--bg-canvas)] px-3 py-2"
              >
                <span className="inline-flex items-center gap-1.5 text-xs font-medium text-[var(--ink-primary)]">
                  <ShieldCheck className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" />
                  Run PoC Sandbox
                </span>
                <input
                  id="audit-run-poc"
                  name="runPoc"
                  type="checkbox"
                  checked={runPoc}
                  onChange={(e) => setRunPoc(e.target.checked)}
                  className="h-4 w-4 accent-[var(--accent)]"
                />
              </label>
            </div>
          </div>

          <button
            type="submit"
            disabled={submitting || !liveEnabled}
            className="inline-flex w-full items-center justify-center gap-2 rounded-md border border-transparent bg-[var(--accent)] px-4 py-2.5 text-xs font-semibold text-white transition-colors duration-150 hover:bg-[var(--accent-hover)] disabled:cursor-not-allowed disabled:border-[var(--border-hairline)] disabled:bg-[var(--bg-subtle)] disabled:text-[var(--ink-tertiary)]"
          >
            {submitting ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Play className="h-3.5 w-3.5 fill-current" />
            )}
            {submitting ? "Starting audit…" : "Start Audit"}
          </button>

          {liveEnabled ? (
            <div className="flex items-center justify-between gap-2 pt-0.5 text-[11px] text-[var(--ink-tertiary)]">
              <span className="truncate">
                Or run locally via CLI:{" "}
                <code className="font-mono-code text-[var(--ink-secondary)]">{cliCommand}</code>
              </span>
              <button
                type="button"
                onClick={() => {
                  void navigator.clipboard.writeText(cliCommand);
                  setCopied(true);
                  setTimeout(() => setCopied(false), 1500);
                }}
                className="inline-flex shrink-0 items-center gap-1 rounded px-1.5 py-0.5 text-[11px] text-[var(--ink-secondary)] hover:bg-[var(--bg-subtle)] hover:text-[var(--ink-primary)]"
              >
                {copied ? (
                  <Check className="h-3 w-3 text-emerald-600 dark:text-emerald-400" />
                ) : (
                  <Copy className="h-3 w-3" />
                )}
                {copied ? "Copied" : "Copy"}
              </button>
            </div>
          ) : (
            <div className="border-t border-[var(--border-hairline)] pt-4">
              <div className="mb-2 flex items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 text-xs text-[var(--ink-secondary)]">
                  <Terminal className="h-3.5 w-3.5 text-[var(--ink-tertiary)]" />
                  Run via CLI
                </span>
                <button
                  type="button"
                  onClick={() => {
                    void navigator.clipboard.writeText(cliCommand);
                    setCopied(true);
                    setTimeout(() => setCopied(false), 1500);
                  }}
                  className="inline-flex items-center gap-1 rounded border border-[var(--border-hairline)] bg-[var(--bg-subtle)] px-2 py-0.5 text-[11px] font-medium text-[var(--ink-secondary)] hover:text-[var(--ink-primary)]"
                >
                  {copied ? (
                    <Check className="h-3 w-3 text-emerald-600 dark:text-emerald-400" />
                  ) : (
                    <Copy className="h-3 w-3" />
                  )}
                  {copied ? "Copied" : "Copy"}
                </button>
              </div>
              <pre className="font-mono-code overflow-x-auto rounded-md border border-[var(--border-hairline)] bg-[var(--code-bg)] px-3 py-2 text-xs text-[var(--ink-primary)]">
                {cliCommand}
              </pre>
            </div>
          )}

          {error ? (
            <div className="flex items-start gap-2 rounded-md border border-red-500/30 bg-red-500/10 p-3 text-xs text-red-700 dark:text-red-300">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
          ) : null}
        </form>
      </div>

      {/* Right Column: Progress & Stream */}
      <div className="flex flex-col rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-5 xl:col-span-7">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Activity className="h-4 w-4 text-[var(--ink-tertiary)]" />
            <h2 className="text-sm font-semibold text-[var(--ink-primary)]">Execution Stream</h2>
            {activeRunId ? (
              <span className="font-mono-code rounded border border-[var(--border-hairline)] bg-[var(--bg-subtle)] px-2 py-0.5 text-[11px] text-[var(--ink-secondary)]">
                {activeRunId}
              </span>
            ) : null}
          </div>

          <div className="flex items-center gap-2">
            {sandboxState === "ready" ? (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5 text-[11px] font-medium text-emerald-700 dark:text-emerald-300">
                <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
                Live Air-Gapped Sandbox Ready
              </span>
            ) : sandboxState === "degraded" ? (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-500/30 bg-amber-500/10 px-2.5 py-0.5 text-[11px] font-medium text-amber-700 dark:text-amber-300">
                <span className="h-1.5 w-1.5 rounded-full bg-amber-500" />
                API Online · Sandbox Unavailable
              </span>
            ) : sandboxState === "checking" ? (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border-hairline)] bg-[var(--bg-subtle)] px-2.5 py-0.5 text-[11px] text-[var(--ink-tertiary)]">
                Checking Sandbox…
              </span>
            ) : null}

            {events.length > 0 ? (
              <button
                type="button"
                onClick={() => setShowRaw((prev) => !prev)}
                className="rounded border border-[var(--border-hairline)] bg-[var(--bg-subtle)] px-2.5 py-1 text-xs text-[var(--ink-secondary)] hover:text-[var(--ink-primary)]"
              >
                {showRaw ? "Formatted" : "Raw JSON"}
              </button>
            ) : null}
          </div>
        </div>

        {/* Hairline 5-Stage Stepper */}
        <div className="mb-4 grid grid-cols-5 gap-px overflow-hidden rounded-md border border-[var(--border-hairline)] bg-[var(--border-hairline)]">
          {PIPELINE_STAGES.map((stage, idx) => {
            const done = stageIdx > idx;
            const active = activeRunId !== null && stageIdx === idx;
            return (
              <div
                key={stage.id}
                className={`px-2 py-2 text-center text-xs ${
                  done
                    ? "bg-emerald-500/10 font-medium text-emerald-700 dark:text-emerald-300"
                    : active
                      ? "bg-[var(--accent-tint)] font-medium text-[var(--accent-ink)]"
                      : "bg-[var(--bg-canvas)] text-[var(--ink-tertiary)]"
                }`}
              >
                <div className="flex items-center justify-center gap-1">
                  {done ? (
                    <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" />
                  ) : active ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin text-[var(--accent)]" />
                  ) : null}
                  <span className="truncate">{stage.label}</span>
                </div>
              </div>
            );
          })}
        </div>

        {/* Output Window */}
        <div className="flex-1 rounded-md border border-[var(--border-hairline)] bg-[var(--code-bg)] p-3">
          {!activeRunId ? (
            <div className="flex h-64 flex-col items-center justify-center text-center">
              <Terminal className="h-5 w-5 text-[var(--ink-tertiary)]" />
              <p className="mt-2.5 text-xs font-medium text-[var(--ink-primary)]">
                No active audit stream
              </p>
              <p className="mt-1 text-xs text-[var(--ink-tertiary)]">
                {liveEnabled
                  ? "Submit a GitHub URL on the left to stream live pipeline events."
                  : "Start an audit locally with the CLI command to export a snapshot."}
              </p>
            </div>
          ) : events.length === 0 ? (
            <div className="flex h-64 items-center justify-center text-xs text-[var(--ink-secondary)]">
              <Loader2 className="mr-2 h-4 w-4 animate-spin text-[var(--accent)]" />
              Waiting for pipeline events…
            </div>
          ) : (
            <div className="max-h-[360px] divide-y divide-[var(--border-hairline)] overflow-y-auto">
              {events.map((ev, i) => (
                <div key={`${ev.seq ?? i}`} className="flex items-start gap-2.5 py-2 text-xs">
                  <span className="font-mono-code shrink-0 text-[11px] font-medium text-[var(--accent-ink)]">
                    [{ev.event_type}]
                  </span>
                  <span className="font-mono-code break-all text-xs text-[var(--ink-primary)]">
                    {showRaw ? JSON.stringify(ev) : summarizeEvent(ev)}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
