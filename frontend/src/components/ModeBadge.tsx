"use client";

import { usePathname } from "next/navigation";

import { canRunLiveAudit, getDataMode } from "@/lib/dataClient";

export function ModeBadge() {
  const pathname = usePathname();
  const mode = getDataMode();
  const isAuditRoute = pathname?.startsWith("/audit") ?? false;

  const isLiveSurface =
    mode === "live" || (mode === "hybrid" && isAuditRoute && canRunLiveAudit());

  if (isLiveSurface) {
    return (
      <span className="font-mono-code rounded border border-emerald-500/40 bg-emerald-500/10 px-2 py-0.5 text-[10px] font-semibold text-emerald-300">
        LIVE API
      </span>
    );
  }

  return (
    <span className="font-mono-code rounded border border-cyan-500/40 bg-cyan-500/10 px-2 py-0.5 text-[10px] font-semibold text-cyan-300">
      SHOWCASE SNAPSHOT
    </span>
  );
}
