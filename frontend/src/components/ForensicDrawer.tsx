"use client";

import type { FindingRecord } from "@/lib/types";

interface ForensicDrawerProps {
  finding: FindingRecord | null;
}

function ProbBar({ label, value, invert }: { label: string; value: number; invert?: boolean }) {
  const pct = Math.round(value * 100);
  const color = invert
    ? pct > 35
      ? "bg-rose-500"
      : "bg-emerald-500"
    : pct >= 72
      ? "bg-cyan-400"
      : "bg-amber-400";

  return (
    <div className="space-y-1">
      <div className="font-mono-code flex justify-between text-[11px] text-slate-300">
        <span>{label}</span>
        <span>{pct}%</span>
      </div>
      <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
        <div className={`h-full ${color}`} style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

export function ForensicDrawer({ finding }: ForensicDrawerProps) {
  if (!finding) {
    return (
      <div className="rounded-lg border border-slate-800 bg-[#0D1119] p-6 text-center text-xs text-slate-400">
        Select any node in the Evidence Graph to inspect the Unwritten Law, Dark-Matter Violation,
        and Triple-Gate Proof.
      </div>
    );
  }

  const snap = finding.gate2?.scores ?? null;
  const g3 = finding.gate3;

  return (
    <div className="rounded-lg border border-slate-800 bg-[#0D1119] p-4">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
        <div>
          <span className="font-mono-code rounded border border-cyan-500/30 bg-cyan-500/10 px-2 py-0.5 text-[10px] uppercase text-cyan-300">
            {finding.lens_id}
          </span>
          <h2 className="mt-1 text-base font-semibold text-white">{finding.title}</h2>
        </div>
        <div className="font-mono-code flex items-center gap-2 text-[11px]">
          <span className="rounded border border-slate-700 bg-slate-900 px-2 py-1 text-cyan-300">
            Gate 1: {finding.violation_citation.match_type}
          </span>
          {finding.gate2 ? (
            <span className="rounded border border-slate-700 bg-slate-900 px-2 py-1 text-amber-300">
              Gate 2: {finding.gate2.verdict}
            </span>
          ) : null}
          {g3 ? (
            <span className="rounded border border-emerald-500/40 bg-emerald-500/10 px-2 py-1 text-emerald-300">
              Gate 3: {g3.status}
            </span>
          ) : null}
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        {/* Column 1: Unwritten Law / Spec */}
        <div className="space-y-3 rounded-md border border-cyan-500/20 bg-[#090B10] p-3">
          <h3 className="font-mono-code text-xs font-semibold uppercase text-cyan-400">
            1. The Unwritten Law / Spec ({finding.convention_citations.length})
          </h3>
          <div className="max-h-[340px] space-y-2.5 overflow-y-auto pr-1">
            {finding.convention_citations.map((c, idx) => (
              <div key={`${c.file_path}-${idx}`} className="rounded border border-slate-800 bg-[#0E131D] p-2">
                <div className="font-mono-code flex items-center justify-between text-[11px] text-cyan-300">
                  <span className="truncate">
                    {c.file_path}:{c.line_start}-{c.line_end}
                  </span>
                  <span className="text-[10px] text-slate-400">{c.match_type}</span>
                </div>
                <pre className="font-mono-code mt-1.5 overflow-x-auto whitespace-pre-wrap text-[11px] text-slate-200">
                  {c.exact_quote}
                </pre>
              </div>
            ))}
          </div>
        </div>

        {/* Column 2: Dark Matter Violation */}
        <div className="space-y-3 rounded-md border border-rose-500/25 bg-[#090B10] p-3">
          <h3 className="font-mono-code text-xs font-semibold uppercase text-rose-400">
            2. Dark-Matter Violation
          </h3>
          <p className="text-xs leading-relaxed text-slate-300">{finding.summary}</p>
          <div className="rounded border border-amber-500/20 bg-amber-500/5 p-2 text-xs text-amber-200">
            <span className="font-mono-code block text-[10px] uppercase text-amber-400">
              Why Retrieval Misses It
            </span>
            {finding.why_retrieval_misses_it}
          </div>
          <div className="rounded border border-rose-500/30 bg-[#180B12] p-2">
            <div className="font-mono-code text-[11px] text-rose-300">
              {finding.violation_citation.file_path}:{finding.violation_citation.line_start}-
              {finding.violation_citation.line_end}
            </div>
            <pre className="font-mono-code mt-1.5 overflow-x-auto whitespace-pre-wrap text-[11px] text-slate-100">
              {finding.violation_citation.exact_quote}
            </pre>
          </div>
        </div>

        {/* Column 3: Triple-Gate Proof & Snap 1.3 */}
        <div className="space-y-3 rounded-md border border-emerald-500/20 bg-[#090B10] p-3">
          <h3 className="font-mono-code text-xs font-semibold uppercase text-emerald-400">
            3. Triple-Gate Proof & Snap 1.3
          </h3>
          {snap ? (
            <div className="space-y-2 rounded border border-slate-800 bg-[#0E131D] p-2.5">
              <ProbBar label="is_real_defect" value={snap.is_real_defect} />
              <ProbBar
                label="requires_whole_system_context"
                value={snap.requires_whole_system_context}
              />
              <ProbBar label="is_guarded_upstream" value={snap.is_guarded_upstream} invert />
              <ProbBar
                label="is_intentional_exception"
                value={snap.is_intentional_exception}
                invert
              />
              <div className="font-mono-code pt-1 text-[11px] text-slate-400">
                Severity: {snap.severity_score}/5 ({Math.round(snap.severity_confidence * 100)}%
                conf) · {snap.latency_ms}ms
              </div>
            </div>
          ) : null}

          {g3 ? (
            <div className="space-y-2 rounded border border-slate-800 bg-[#0E131D] p-2.5">
              <div className="font-mono-code text-[11px] text-emerald-300">
                PoC Terminal ({g3.runtime ?? "static"}) · {g3.status}
              </div>
              {g3.red_stdout || g3.red_stderr ? (
                <pre className="font-mono-code max-h-24 overflow-auto rounded bg-rose-950/40 p-2 text-[10px] text-rose-200">
                  {`[RED exit=${g3.red_exit_code}]\n${g3.red_stdout}${g3.red_stderr}`}
                </pre>
              ) : null}
              {g3.patch_diff ? (
                <pre className="font-mono-code max-h-24 overflow-auto rounded bg-slate-900 p-2 text-[10px] text-cyan-200">
                  {g3.patch_diff}
                </pre>
              ) : null}
              {g3.green_stdout ? (
                <pre className="font-mono-code max-h-24 overflow-auto rounded bg-emerald-950/40 p-2 text-[10px] text-emerald-200">
                  {`[GREEN exit=${g3.green_exit_code}]\n${g3.green_stdout}`}
                </pre>
              ) : null}
            </div>
          ) : null}
        </div>
      </div>
    </div>
  );
}
