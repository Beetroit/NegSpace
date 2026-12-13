"use client";

import { useEffect, useState } from "react";

import { canRunLiveAudit, getRunEventsUrl, startLiveAudit } from "@/lib/dataClient";
import type { LensId, RunSseEvent } from "@/lib/types";

const ALL_LENSES: LensId[] = [
  "unwritten_conventions",
  "spec_vs_code_drift",
  "cross_boundary_contracts",
  "trust_auth_gaps",
  "asymmetric_failure_paths",
];

export function LiveRunPanel() {
  const liveEnabled = canRunLiveAudit();
  const [repoUrl, setRepoUrl] = useState("https://github.com/vercel/ai");
  const [apiKey, setApiKey] = useState("");
  const [passes, setPasses] = useState(1);
  const [runPoc, setRunPoc] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [activeRunId, setActiveRunId] = useState<string | null>(null);
  const [events, setEvents] = useState<RunSseEvent[]>([]);
  const [copied, setCopied] = useState(false);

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
    <div className="space-y-6">
      {!liveEnabled ? (
        <div className="rounded-lg border border-amber-500/30 bg-amber-500/5 p-5">
          <h2 className="font-mono-code text-sm font-semibold text-amber-300">
            Static Showcase Mode (Vercel CDN)
          </h2>
          <p className="mt-1 text-xs text-slate-300">
            No live backend URL is configured on this deployment. Run NegSpace locally or via
            Docker Compose in 30 seconds:
          </p>
          <div className="mt-3 flex items-center gap-2">
            <code className="font-mono-code flex-1 rounded border border-slate-800 bg-[#090B10] px-3 py-2 text-xs text-cyan-300">
              {cliCommand}
            </code>
            <button
              type="button"
              onClick={() => {
                void navigator.clipboard.writeText(cliCommand);
                setCopied(true);
                setTimeout(() => setCopied(false), 1500);
              }}
              className="font-mono-code rounded border border-cyan-500/40 bg-cyan-500/10 px-3 py-2 text-xs text-cyan-200 hover:bg-cyan-500/20"
            >
              {copied ? "Copied" : "Copy"}
            </button>
          </div>
        </div>
      ) : null}

      <form
        onSubmit={handleStart}
        className="space-y-4 rounded-lg border border-slate-800 bg-[#0D1119] p-5"
      >
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <div>
            <label htmlFor="audit-repo-url" className="font-mono-code mb-1 block text-xs text-slate-400">
              Public GitHub Repository URL
            </label>
            <input
              id="audit-repo-url"
              name="repoUrl"
              type="url"
              required
              value={repoUrl}
              onChange={(e) => setRepoUrl(e.target.value)}
              placeholder="https://github.com/owner/repo"
              className="font-mono-code w-full rounded border border-slate-700 bg-[#090B10] px-3 py-2 text-xs text-white focus:border-cyan-400 focus:outline-none"
            />
          </div>
          <div>
            <label htmlFor="audit-api-key" className="font-mono-code mb-1 block text-xs text-slate-400">
              BYO SUBQ_API_KEY (sent via X-SubQ-Api-Key header, never persisted)
            </label>
            <input
              id="audit-api-key"
              name="subqApiKey"
              type="password"
              autoComplete="off"
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              placeholder="subq_..."
              className="font-mono-code w-full rounded border border-slate-700 bg-[#090B10] px-3 py-2 text-xs text-white focus:border-cyan-400 focus:outline-none"
            />
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-6 text-xs text-slate-300">
          <label htmlFor="audit-passes" className="flex items-center gap-2">
            <span>Flagship Passes:</span>
            <select
              id="audit-passes"
              name="passes"
              value={passes}
              onChange={(e) => setPasses(Number(e.target.value))}
              className="font-mono-code rounded border border-slate-700 bg-[#090B10] px-2 py-1"
            >
              <option value={1}>1 pass (fast)</option>
              <option value={2}>2 passes (flagship)</option>
            </select>
          </label>
          <label htmlFor="audit-run-poc" className="flex items-center gap-2">
            <input
              id="audit-run-poc"
              name="runPoc"
              type="checkbox"
              checked={runPoc}
              onChange={(e) => setRunPoc(e.target.checked)}
            />
            <span>Run Gate 3 Air-Gapped RED→GREEN PoCs</span>
          </label>
          <button
            type="submit"
            disabled={submitting || !liveEnabled}
            className="font-mono-code ml-auto rounded bg-cyan-500 px-4 py-2 text-xs font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:opacity-40"
          >
            {submitting ? "Starting..." : "Run 4M Context Audit"}
          </button>
        </div>

        {error ? (
          <div className="font-mono-code rounded border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-200">
            {error}
          </div>
        ) : null}
      </form>

      {activeRunId ? (
        <div className="rounded-lg border border-slate-800 bg-[#0D1119] p-4">
          <div className="font-mono-code mb-2 text-xs text-cyan-300">
            Live SSE Stream · Run {activeRunId}
          </div>
          <div className="font-mono-code max-h-72 space-y-1.5 overflow-y-auto rounded bg-[#090B10] p-3 text-xs">
            {events.length === 0 ? (
              <div className="text-slate-500">Waiting for pipeline events...</div>
            ) : (
              events.map((ev, i) => (
                <div key={i} className="text-slate-200">
                  <span className="text-cyan-400">[{ev.event_type}]</span>{" "}
                  {JSON.stringify(ev)}
                </div>
              ))
            )}
          </div>
        </div>
      ) : null}
    </div>
  );
}
