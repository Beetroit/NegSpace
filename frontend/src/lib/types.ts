export type LensId =
  | "unwritten_conventions"
  | "spec_vs_code_drift"
  | "cross_boundary_contracts"
  | "trust_auth_gaps"
  | "asymmetric_failure_paths";

export type DefectClass =
  | "unwritten_convention_violation"
  | "spec_vs_code_drift"
  | "cross_boundary_contract_mismatch"
  | "trust_auth_gap"
  | "asymmetric_failure_swallowing"
  | "false_positive";

export type CitationMatchType =
  | "PENDING"
  | "EXACT"
  | "WINDOW_SHIFTED"
  | "NORMALIZED"
  | "UNGROUNDED";

export type Gate1Status = "PENDING" | "VERIFIED" | "REJECTED";
export type Gate2Verdict = "PENDING" | "CONFIRMED" | "BORDERLINE" | "REJECTED";
export type Gate3Status =
  | "PENDING"
  | "VERIFIED_RED_GREEN"
  | "VERIFIED_RED_ONLY"
  | "SNAP_VERIFIED_STATIC"
  | "FAILED";

export type RunStatus =
  | "QUEUED"
  | "PACKING"
  | "SWEEPING"
  | "GATE1"
  | "GATE2"
  | "GATE3"
  | "COMPLETED"
  | "FAILED";

export interface CallTelemetry {
  model: string;
  purpose: string;
  prompt_tokens: number | null;
  cached_tokens: number | null;
  completion_tokens: number | null;
  reasoning_tokens: number | null;
  ttft_ms: number | null;
  total_ms: number;
  cache_hit_ratio: number | null;
  equivalent_cost_usd: number | null;
  usage_reported: boolean;
}

export interface SnapScoreResult {
  is_real_defect: number;
  is_guarded_upstream: number;
  is_intentional_exception: number;
  is_test_or_example_only: number;
  requires_whole_system_context: number;
  defect_class: DefectClass;
  defect_class_confidence: number;
  severity_score: number;
  severity_confidence: number;
  severity_probabilities: number[];
  latency_ms: number;
}

export interface VerifiedCitation {
  file_path: string;
  line_start: number;
  line_end: number;
  exact_quote: string;
  role: string;
  match_type: CitationMatchType;
  context_excerpt: string;
}

export interface Gate2Result {
  verdict: Gate2Verdict;
  packet_tokens: number;
  unresolved_imports: string[];
  scores: SnapScoreResult | null;
}

export interface Gate3Result {
  status: Gate3Status;
  proof_strategy: string | null;
  runtime: string | null;
  test_filename: string | null;
  test_code: string | null;
  patch_diff: string | null;
  red_exit_code: number | null;
  red_stdout: string;
  red_stderr: string;
  green_exit_code: number | null;
  green_stdout: string;
  green_stderr: string;
  self_heal_attempts: number;
  duration_ms: number | null;
}

export interface FindingRecord {
  id: string;
  lens_id: LensId;
  title: string;
  defect_class: DefectClass;
  severity_hint: number;
  summary: string;
  why_retrieval_misses_it: string;
  discovery_count: number;
  responsible_disclosure_required: boolean;
  redacted: boolean;
  violation_citation: VerifiedCitation;
  convention_citations: VerifiedCitation[];
  gate1_status: Gate1Status;
  gate1_rejection_reason: string | null;
  gate2: Gate2Result | null;
  gate3: Gate3Result | null;
}

export interface EvidenceGraphNode {
  id: string;
  node_type: "convention" | "spec" | "violation" | "proof";
  label: string;
  file_path: string;
  line_start: number | null;
  finding_id: string;
  lens_id: LensId;
  severity: number | null;
  gate3_status: Gate3Status | null;
}

export interface EvidenceGraphEdge {
  id: string;
  source: string;
  target: string;
  edge_type: string;
}

export interface EvidenceGraph {
  nodes: EvidenceGraphNode[];
  edges: EvidenceGraphEdge[];
}

export interface RunTelemetrySummary {
  tokens_packed: number;
  total_prompt_tokens: number;
  total_cached_tokens: number;
  total_completion_tokens: number;
  total_reasoning_tokens: number;
  cache_hit_ratio: number | null;
  equivalent_cost_usd: number | null;
  total_candidates: number;
  gate1_verified: number;
  gate1_rejected: number;
  gate2_confirmed: number;
  gate2_borderline: number;
  gate2_rejected: number;
  gate3_red_green: number;
  gate3_red_only: number;
  calls: CallTelemetry[];
}

export interface AuditRunSummary {
  run_id: string;
  repo_label: string;
  repo_url: string | null;
  status: RunStatus;
  created_at: string;
  completed_at: string | null;
  telemetry: RunTelemetrySummary;
}

export interface AuditRunReport {
  run_id: string;
  repo_label: string;
  repo_url: string | null;
  status: RunStatus;
  error_message: string | null;
  created_at: string;
  completed_at: string | null;
  telemetry: RunTelemetrySummary;
  findings: FindingRecord[];
  evidence_graph: EvidenceGraph;
}

export interface SnapshotIndexEntry {
  snapshot_id: string;
  repo_label: string;
  filename: string;
  created_at: string;
  tokens_packed: number;
  verified_findings: number;
  red_green_pocs: number;
  cache_hit_ratio: number | null;
  equivalent_cost_usd: number | null;
}

export interface BenchSystemMetrics {
  system_name: string;
  recall_pct: number;
  precision_pct: number;
  f1_score: number;
  hallucination_rate_pct: number;
  total_cost_usd: number | null;
  cache_hit_pct: number | null;
  latency_s: number;
}

export interface BenchMissedCase {
  system_name: string;
  defect_id: string;
  defect_title: string;
  lens_id: LensId;
  failure_mode: string;
  detail: string;
}

export interface BenchReport {
  bench_id: string;
  mode: string;
  track: string;
  created_at: string;
  corpus_tokens: number;
  planted_defects_count: number;
  systems: BenchSystemMetrics[];
  missed_cases: BenchMissedCase[];
  savant_calls?: CallTelemetry[];
}

export interface RunSseEvent {
  seq?: number;
  event_type: string;
  run_id?: string;
  phase?: string;
  lens_id?: string;
  pass?: number;
  candidates?: number;
  tokens?: number;
  files?: number;
  cache_hit_ratio?: number | null;
  equivalent_cost_usd?: number | null;
  status?: string;
  message?: string;
}
