import type { FindingRecord, Gate2Verdict, Gate3Status, LensId } from "./types";

export const LENS_META: Record<
  LensId,
  { label: string; shortLabel: string; color: string; dot: string }
> = {
  unwritten_conventions: {
    label: "Unwritten Conventions",
    shortLabel: "Conventions",
    color: "text-blue-700 dark:text-blue-300",
    dot: "bg-blue-600 dark:bg-blue-400",
  },
  spec_vs_code_drift: {
    label: "Spec vs Code Drift",
    shortLabel: "Spec Drift",
    color: "text-amber-700 dark:text-amber-300",
    dot: "bg-amber-600 dark:bg-amber-400",
  },
  cross_boundary_contracts: {
    label: "Cross-Boundary Contracts",
    shortLabel: "Contracts",
    color: "text-violet-700 dark:text-violet-300",
    dot: "bg-violet-600 dark:bg-violet-400",
  },
  trust_auth_gaps: {
    label: "Trust & Auth Gaps",
    shortLabel: "Trust & Auth",
    color: "text-red-700 dark:text-red-300",
    dot: "bg-red-600 dark:bg-red-400",
  },
  asymmetric_failure_paths: {
    label: "Asymmetric Failures",
    shortLabel: "Failures",
    color: "text-orange-700 dark:text-orange-300",
    dot: "bg-orange-600 dark:bg-orange-400",
  },
};

export const GATE3_META: Record<
  Gate3Status,
  { label: string; shortLabel: string; color: string }
> = {
  VERIFIED_RED_GREEN: {
    label: "Verified RED → GREEN",
    shortLabel: "RED → GREEN",
    color: "text-emerald-700 dark:text-emerald-300",
  },
  VERIFIED_RED_ONLY: {
    label: "Verified RED Only",
    shortLabel: "RED Only",
    color: "text-amber-700 dark:text-amber-300",
  },
  SNAP_VERIFIED_STATIC: {
    label: "Static Check",
    shortLabel: "Static",
    color: "text-blue-700 dark:text-blue-300",
  },
  FAILED: {
    label: "Proof Failed",
    shortLabel: "Failed",
    color: "text-red-700 dark:text-red-300",
  },
  PENDING: {
    label: "Pending",
    shortLabel: "Pending",
    color: "text-[var(--ink-tertiary)]",
  },
};

export const GATE2_LABEL: Record<Gate2Verdict, string> = {
  CONFIRMED: "Confirmed",
  BORDERLINE: "Borderline",
  REJECTED: "Rejected",
  PENDING: "Pending",
};

export const FAILURE_MODE_LABEL: Record<string, string> = {
  NEVER_RETRIEVED_VIOLATING_FILE: "Violating file never retrieved",
  TURN_OR_CONTEXT_BUDGET_EXHAUSTED: "Context or turn budget exhausted",
  NEVER_RETRIEVED_CONVENTION: "Convention context missing",
  HALLUCINATED_CITATION: "Ungrounded citation",
  MISSED_BY_MODEL: "Missed within retrieved window",
};

export function humanizeFailureMode(mode: string): string {
  if (FAILURE_MODE_LABEL[mode]) {
    return FAILURE_MODE_LABEL[mode];
  }
  const clean = mode.toLowerCase().replace(/_/g, " ");
  return clean ? clean[0].toUpperCase() + clean.slice(1) : mode;
}

export function formatTokensCompact(tokens: number): string {
  if (tokens >= 1_000_000) {
    return `${(tokens / 1_000_000).toFixed(2)}M`;
  }
  if (tokens >= 100_000) {
    return `${Math.round(tokens / 1_000)}K`;
  }
  if (tokens >= 1_000) {
    return `${(tokens / 1_000).toFixed(1)}K`;
  }
  return `${tokens}`;
}

function findingTier(f: FindingRecord): number {
  const isRedacted = Boolean(f.redacted || f.responsible_disclosure_required);
  if (isRedacted) return 3;
  if (f.gate3?.status === "VERIFIED_RED_GREEN") return 0;
  if (f.gate2?.verdict === "CONFIRMED") return 1;
  return 2;
}

export function sortFindings(findings: FindingRecord[]): FindingRecord[] {
  return [...findings].sort((a, b) => {
    const tierDiff = findingTier(a) - findingTier(b);
    if (tierDiff !== 0) return tierDiff;
    const sevA = a.gate2?.scores?.severity_score ?? a.severity_hint;
    const sevB = b.gate2?.scores?.severity_score ?? b.severity_hint;
    if (sevB !== sevA) return sevB - sevA;
    const realA = a.gate2?.scores?.is_real_defect ?? 0;
    const realB = b.gate2?.scores?.is_real_defect ?? 0;
    return realB - realA;
  });
}

export function formatDuration(seconds: number): string {
  if (seconds < 60) {
    return `${seconds.toFixed(0)}s`;
  }
  const mins = Math.floor(seconds / 60);
  const rem = Math.round(seconds % 60);
  return rem > 0 ? `${mins}m ${rem}s` : `${mins}m`;
}

export function formatCost(usd: number | null): string {
  if (usd === null) return "—";
  if (usd < 0.01) return `$${usd.toFixed(4)}`;
  return `$${usd.toFixed(2)}`;
}

export function formatRepoSlug(label: string): string {
  return label.replace(/^https?:\/\/(www\.)?github\.com\//i, "");
}

export function severityTone(sev: number): {
  text: string;
  dot: string;
} {
  if (sev >= 5) {
    return {
      text: "text-red-700 dark:text-red-300",
      dot: "bg-red-600 dark:bg-red-400",
    };
  }
  if (sev >= 4) {
    return {
      text: "text-orange-700 dark:text-orange-300",
      dot: "bg-orange-600 dark:bg-orange-400",
    };
  }
  if (sev >= 3) {
    return {
      text: "text-amber-700 dark:text-amber-300",
      dot: "bg-amber-600 dark:bg-amber-400",
    };
  }
  return {
    text: "text-blue-700 dark:text-blue-300",
    dot: "bg-blue-600 dark:bg-blue-400",
  };
}
