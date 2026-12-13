import { Terminal } from "lucide-react";

import { LiveRunPanel } from "@/components/LiveRunPanel";

export default function AuditPage() {
  return (
    <div className="w-full px-3 py-5 sm:px-5 lg:px-6">
      <div className="mb-5 flex items-center gap-3 border-b border-[var(--border-hairline)] pb-4">
        <Terminal className="h-5 w-5 text-[var(--accent)]" />
        <div>
          <h1 className="text-lg font-semibold tracking-[-0.02em] text-[var(--ink-primary)] sm:text-xl">
            Live Audit
          </h1>
          <p className="text-xs text-[var(--ink-secondary)]">
            Run a whole-system defect sweep with real-time verification streaming
          </p>
        </div>
      </div>

      <LiveRunPanel />
    </div>
  );
}
