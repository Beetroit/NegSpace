import { LiveRunPanel } from "@/components/LiveRunPanel";

export default function AuditPage() {
  return (
    <div className="mx-auto max-w-[1100px] space-y-6 px-4 py-6">
      <div className="border-b border-slate-800 pb-4">
        <h1 className="text-xl font-bold text-white">Live 4M-Context Audit Console</h1>
        <p className="mt-1 text-xs text-slate-400">
          Submit any public GitHub repository with your own SubQ API key (`X-SubQ-Api-Key`), stream
          cache-primed Savant 1.4 sweeps, Snap 1.3 triage, and air-gapped RED→GREEN PoCs in real
          time.
        </p>
      </div>
      <LiveRunPanel />
    </div>
  );
}
