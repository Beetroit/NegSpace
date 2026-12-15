import type {
  AuditRunReport,
  AuditRunSummary,
  BenchReport,
  LensId,
  SnapshotIndexEntry,
} from "./types";

export type DataMode = "live" | "static" | "hybrid";

const RAW_API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "").trim().replace(/\/+$/, "");
const EXPLICIT_MODE = (process.env.NEXT_PUBLIC_DATA_MODE ?? "").trim().toLowerCase();

export function getDataMode(): DataMode {
  if (EXPLICIT_MODE === "hybrid") {
    return "hybrid";
  }
  if (EXPLICIT_MODE === "static" || !RAW_API_URL) {
    return "static";
  }
  return "live";
}

export function getApiUrl(): string {
  return RAW_API_URL;
}

export function canRunLiveAudit(): boolean {
  const mode = getDataMode();
  return (mode === "live" || mode === "hybrid") && Boolean(RAW_API_URL);
}

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, { ...init, cache: "no-store" });
  if (!res.ok) {
    const body = await res.text();
    throw new Error(`HTTP ${res.status}: ${body.slice(0, 300)}`);
  }
  return (await res.json()) as T;
}

export interface RepoOption {
  id: string;
  label: string;
  source: "live_run" | "snapshot";
  filename?: string;
  tokensPacked?: number;
}

export async function listAvailableRepos(): Promise<RepoOption[]> {
  const mode = getDataMode();
  if (mode === "static" || mode === "hybrid") {
    const snaps = await fetchJson<SnapshotIndexEntry[]>("/snapshots/index.json");
    return snaps.map((s) => ({
      id: s.snapshot_id,
      label: s.repo_label,
      source: "snapshot" as const,
      filename: s.filename,
      tokensPacked: s.tokens_packed,
    }));
  }

  const [runs, snaps] = await Promise.all([
    fetchJson<AuditRunSummary[]>(`${RAW_API_URL}/api/runs?limit=50`),
    fetchJson<SnapshotIndexEntry[]>(`${RAW_API_URL}/api/snapshots`),
  ]);

  const seen = new Set<string>();
  const out: RepoOption[] = [];
  for (const r of runs) {
    if (r.status === "COMPLETED") {
      seen.add(r.run_id);
      out.push({
        id: r.run_id,
        label: r.repo_label,
        source: "live_run",
        tokensPacked: r.telemetry.tokens_packed,
      });
    }
  }
  for (const s of snaps) {
    if (!seen.has(s.snapshot_id)) {
      out.push({
        id: s.snapshot_id,
        label: `${s.repo_label} (snapshot)`,
        source: "snapshot",
        filename: s.filename,
        tokensPacked: s.tokens_packed,
      });
    }
  }
  return out;
}

export async function loadRunReport(option: RepoOption): Promise<AuditRunReport> {
  if (option.source === "snapshot") {
    if (!option.filename) {
      throw new Error("Snapshot filename missing");
    }
    return fetchJson<AuditRunReport>(`/snapshots/${encodeURIComponent(option.filename)}`);
  }
  return fetchJson<AuditRunReport>(`${RAW_API_URL}/api/runs/${encodeURIComponent(option.id)}`);
}

export async function loadBenchReport(): Promise<BenchReport | null> {
  const mode = getDataMode();
  if (mode === "static" || mode === "hybrid") {
    const res = await fetch("/snapshots/bench-latest.json", { cache: "no-store" });
    if (res.status === 404) {
      return null;
    }
    if (!res.ok) {
      throw new Error(`HTTP ${res.status} loading bench-latest.json`);
    }
    return (await res.json()) as BenchReport;
  }
  return fetchJson<BenchReport | null>(`${RAW_API_URL}/api/bench`);
}

export interface StartRunPayload {
  repo_url: string;
  lenses: LensId[];
  passes_per_lens: number;
  run_poc: boolean;
  include_multimodal: boolean;
}

export async function startLiveAudit(
  payload: StartRunPayload,
  subqApiKey: string,
): Promise<AuditRunSummary> {
  const apiBase = getApiUrl();
  if (!apiBase) {
    throw new Error("NEXT_PUBLIC_API_URL is not configured for live audits");
  }
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (subqApiKey.trim()) {
    headers["X-SubQ-Api-Key"] = subqApiKey.trim();
  }
  return fetchJson<AuditRunSummary>(`${apiBase}/api/runs`, {
    method: "POST",
    headers,
    body: JSON.stringify(payload),
  });
}

export function getRunEventsUrl(runId: string): string {
  return `${getApiUrl()}/api/runs/${encodeURIComponent(runId)}/events`;
}
