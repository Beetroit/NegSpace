"""Domain models, strict SubQ JSON schemas, and recursive schema validation."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class LensId(StrEnum):
    UNWRITTEN_CONVENTIONS = "unwritten_conventions"
    SPEC_VS_CODE_DRIFT = "spec_vs_code_drift"
    CROSS_BOUNDARY_CONTRACTS = "cross_boundary_contracts"
    TRUST_AUTH_GAPS = "trust_auth_gaps"
    ASYMMETRIC_FAILURE_PATHS = "asymmetric_failure_paths"


class DefectClass(StrEnum):
    UNWRITTEN_CONVENTION_VIOLATION = "unwritten_convention_violation"
    SPEC_VS_CODE_DRIFT = "spec_vs_code_drift"
    CROSS_BOUNDARY_CONTRACT_MISMATCH = "cross_boundary_contract_mismatch"
    TRUST_AUTH_GAP = "trust_auth_gap"
    ASYMMETRIC_FAILURE_SWALLOWING = "asymmetric_failure_swallowing"
    FALSE_POSITIVE = "false_positive"


class CitationMatchType(StrEnum):
    PENDING = "PENDING"
    EXACT = "EXACT"
    WINDOW_SHIFTED = "WINDOW_SHIFTED"
    NORMALIZED = "NORMALIZED"
    UNGROUNDED = "UNGROUNDED"


class Gate1Status(StrEnum):
    PENDING = "PENDING"
    VERIFIED = "VERIFIED"
    REJECTED = "REJECTED"


class Gate2Verdict(StrEnum):
    PENDING = "PENDING"
    CONFIRMED = "CONFIRMED"
    BORDERLINE = "BORDERLINE"
    REJECTED = "REJECTED"


class Gate3Status(StrEnum):
    PENDING = "PENDING"
    VERIFIED_RED_GREEN = "VERIFIED_RED_GREEN"
    VERIFIED_RED_ONLY = "VERIFIED_RED_ONLY"
    SNAP_VERIFIED_STATIC = "SNAP_VERIFIED_STATIC"
    FAILED = "FAILED"


class ProofStrategy(StrEnum):
    UNIT_REPRO_TEST = "UNIT_REPRO_TEST"
    RUNTIME_BEHAVIOR_PROBE = "RUNTIME_BEHAVIOR_PROBE"
    STATIC_ONLY_UNRUNNABLE = "STATIC_ONLY_UNRUNNABLE"


class ProofRuntime(StrEnum):
    PYTHON = "python"
    NODE = "node"


class RunStatus(StrEnum):
    QUEUED = "QUEUED"
    PACKING = "PACKING"
    SWEEPING = "SWEEPING"
    GATE1 = "GATE1"
    GATE2 = "GATE2"
    GATE3 = "GATE3"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class FailureTaxonomy(StrEnum):
    NEVER_RETRIEVED_VIOLATING_FILE = "NEVER_RETRIEVED_VIOLATING_FILE"
    NEVER_RETRIEVED_CONVENTION_MAJORITY = "NEVER_RETRIEVED_CONVENTION_MAJORITY"
    RETRIEVED_BOTH_MISSED_SYNTHESIS = "RETRIEVED_BOTH_MISSED_SYNTHESIS"
    TURN_OR_CONTEXT_BUDGET_EXHAUSTED = "TURN_OR_CONTEXT_BUDGET_EXHAUSTED"


# ---------------------------------------------------------------------------
# Strict SubQ JSON Schema Validator & Schemas
# ---------------------------------------------------------------------------

FORBIDDEN_SCHEMA_KEYWORDS = frozenset({"oneOf", "anyOf", "allOf", "format"})


class StrictSchemaValidationError(ValueError):
    """Raised when a JSON schema violates SubQ strict-mode requirements."""


def assert_subq_strict_schema(schema: object, path: str = "$") -> None:
    """Recursively validate SubQ strict JSON Schema constraints.

    Rules:
    - No `oneOf`, `anyOf`, `allOf`, or `format` anywhere.
    - Every `type: "object"` must set `additionalProperties: false` and list
      every key from `properties` in `required`.
    """
    if not isinstance(schema, dict):
        raise StrictSchemaValidationError(f"{path}: schema node must be a dict")

    for forbidden in FORBIDDEN_SCHEMA_KEYWORDS:
        if forbidden in schema:
            raise StrictSchemaValidationError(
                f"{path}: forbidden SubQ schema keyword '{forbidden}'"
            )

    node_type = schema.get("type")
    if node_type == "object":
        if schema.get("additionalProperties") is not False:
            raise StrictSchemaValidationError(
                f"{path}: object must specify additionalProperties=false"
            )
        properties = schema.get("properties")
        if not isinstance(properties, dict):
            raise StrictSchemaValidationError(f"{path}: object must define properties dict")
        required = schema.get("required")
        if not isinstance(required, list):
            raise StrictSchemaValidationError(f"{path}: object must define required list")
        prop_keys = set(properties.keys())
        req_keys = set(required)
        missing = prop_keys - req_keys
        if missing:
            raise StrictSchemaValidationError(
                f"{path}: required is missing property keys: {sorted(missing)}"
            )
        extra = req_keys - prop_keys
        if extra:
            raise StrictSchemaValidationError(
                f"{path}: required lists unknown keys: {sorted(extra)}"
            )
        for prop_name, prop_schema in properties.items():
            assert_subq_strict_schema(prop_schema, f"{path}.properties.{prop_name}")

    elif node_type == "array":
        items = schema.get("items")
        if items is None:
            raise StrictSchemaValidationError(f"{path}: array must define items")
        assert_subq_strict_schema(items, f"{path}.items")


def savant_lens_json_schema() -> dict[str, object]:
    """Return strict JSON Schema for `subq-savant-1.4` lens findings."""
    citation_schema: dict[str, object] = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "file_path": {"type": "string"},
            "line_start": {"type": "integer"},
            "line_end": {"type": "integer"},
            "exact_quote": {"type": "string"},
            "role": {"type": "string", "enum": ["violation", "convention", "spec"]},
        },
        "required": ["file_path", "line_start", "line_end", "exact_quote", "role"],
    }
    finding_schema: dict[str, object] = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "title": {"type": "string"},
            "defect_class": {
                "type": "string",
                "enum": [
                    DefectClass.UNWRITTEN_CONVENTION_VIOLATION.value,
                    DefectClass.SPEC_VS_CODE_DRIFT.value,
                    DefectClass.CROSS_BOUNDARY_CONTRACT_MISMATCH.value,
                    DefectClass.TRUST_AUTH_GAP.value,
                    DefectClass.ASYMMETRIC_FAILURE_SWALLOWING.value,
                ],
            },
            "severity_hint": {"type": "integer", "enum": [1, 2, 3, 4, 5]},
            "summary": {"type": "string"},
            "why_retrieval_misses_it": {"type": "string"},
            "violation_citation": citation_schema,
            "convention_citations": {"type": "array", "items": citation_schema},
            "responsible_disclosure_required": {"type": "boolean"},
        },
        "required": [
            "title",
            "defect_class",
            "severity_hint",
            "summary",
            "why_retrieval_misses_it",
            "violation_citation",
            "convention_citations",
            "responsible_disclosure_required",
        ],
    }
    root: dict[str, object] = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "lens_id": {
                "type": "string",
                "enum": [lens.value for lens in LensId],
            },
            "findings": {"type": "array", "items": finding_schema},
        },
        "required": ["lens_id", "findings"],
    }
    assert_subq_strict_schema(root)
    return root


def savant_poc_json_schema() -> dict[str, object]:
    """Return strict JSON Schema for `subq-savant-1.4` executable PoC generation."""
    root: dict[str, object] = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "proof_strategy": {
                "type": "string",
                "enum": [s.value for s in ProofStrategy],
            },
            "runtime": {
                "type": "string",
                "enum": [r.value for r in ProofRuntime],
            },
            "test_filename": {"type": "string"},
            "test_code": {"type": "string"},
            "minimal_patch_target_file": {"type": "string"},
            "minimal_patch_search": {"type": "string"},
            "minimal_patch_replace": {"type": "string"},
            "rationale": {"type": "string"},
        },
        "required": [
            "proof_strategy",
            "runtime",
            "test_filename",
            "test_code",
            "minimal_patch_target_file",
            "minimal_patch_search",
            "minimal_patch_replace",
            "rationale",
        ],
    }
    assert_subq_strict_schema(root)
    return root


# ---------------------------------------------------------------------------
# Savant & Snap Structured Output Models
# ---------------------------------------------------------------------------


class SavantCitation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    file_path: str
    line_start: int = Field(ge=0)
    line_end: int = Field(ge=0)
    exact_quote: str
    role: str


class SavantCandidateFinding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    defect_class: DefectClass
    severity_hint: int = Field(ge=1, le=5)
    summary: str
    why_retrieval_misses_it: str
    violation_citation: SavantCitation
    convention_citations: list[SavantCitation]
    responsible_disclosure_required: bool


class SavantLensResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lens_id: LensId
    findings: list[SavantCandidateFinding]


class SavantPoCResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    proof_strategy: ProofStrategy
    runtime: ProofRuntime
    test_filename: str
    test_code: str
    minimal_patch_target_file: str
    minimal_patch_search: str
    minimal_patch_replace: str
    rationale: str


class CallTelemetry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model: str
    purpose: str
    prompt_tokens: int | None = None
    cached_tokens: int | None = None
    completion_tokens: int | None = None
    reasoning_tokens: int | None = None
    ttft_ms: float | None = None
    total_ms: float
    cache_hit_ratio: float | None = None
    equivalent_cost_usd: float | None = None
    usage_reported: bool = False


class SnapScoreResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_real_defect: float = Field(ge=0.0, le=1.0)
    is_guarded_upstream: float = Field(ge=0.0, le=1.0)
    is_intentional_exception: float = Field(ge=0.0, le=1.0)
    is_test_or_example_only: float = Field(ge=0.0, le=1.0)
    requires_whole_system_context: float = Field(ge=0.0, le=1.0)
    defect_class: DefectClass
    defect_class_confidence: float = Field(ge=0.0, le=1.0)
    severity_score: int = Field(ge=1, le=5)
    severity_confidence: float = Field(ge=0.0, le=1.0)
    severity_probabilities: list[float] = Field(default_factory=list)
    latency_ms: float


# ---------------------------------------------------------------------------
# Packer, Gate, Evidence Graph & API Report Models
# ---------------------------------------------------------------------------


class BundleFileEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    posix_path: str
    tier: int = Field(ge=1, le=5)
    lines: int = Field(ge=0)
    bytes_size: int = Field(ge=0)
    estimated_tokens: int = Field(ge=0)
    sha256: str


class ExcludedFileEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    posix_path: str
    reason: str


class MultimodalAssetEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    posix_path: str
    media_type: str
    bytes_size: int = Field(ge=0)
    file_id: str | None = None
    inline_data_uri: str | None = None


class BundleManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    repo_label: str
    commit_sha: str | None = None
    bundle_hash: str
    total_tokens: int = Field(ge=0)
    max_token_budget: int = Field(ge=1)
    tier_tokens: dict[str, int]
    included_files: list[BundleFileEntry]
    excluded_files: list[ExcludedFileEntry]
    multimodal_assets: list[MultimodalAssetEntry] = Field(default_factory=list)


class VerifiedCitation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    file_path: str
    line_start: int = Field(ge=0)
    line_end: int = Field(ge=0)
    exact_quote: str
    role: str
    match_type: CitationMatchType
    context_excerpt: str = ""


class Gate2Result(BaseModel):
    model_config = ConfigDict(extra="forbid")

    verdict: Gate2Verdict
    packet_tokens: int = Field(ge=0)
    unresolved_imports: list[str] = Field(default_factory=list)
    scores: SnapScoreResult | None = None


class Gate3Result(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Gate3Status
    proof_strategy: ProofStrategy | None = None
    runtime: ProofRuntime | None = None
    test_filename: str | None = None
    test_code: str | None = None
    patch_diff: str | None = None
    red_exit_code: int | None = None
    red_stdout: str = ""
    red_stderr: str = ""
    green_exit_code: int | None = None
    green_stdout: str = ""
    green_stderr: str = ""
    self_heal_attempts: int = 0
    duration_ms: float | None = None


class FindingRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    lens_id: LensId
    title: str
    defect_class: DefectClass
    severity_hint: int = Field(ge=1, le=5)
    summary: str
    why_retrieval_misses_it: str
    discovery_count: int = Field(default=1, ge=1)
    responsible_disclosure_required: bool = False
    redacted: bool = False
    violation_citation: VerifiedCitation
    convention_citations: list[VerifiedCitation]
    gate1_status: Gate1Status
    gate1_rejection_reason: str | None = None
    gate2: Gate2Result | None = None
    gate3: Gate3Result | None = None


class EvidenceGraphNode(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    node_type: str  # "convention" | "spec" | "violation" | "proof"
    label: str
    file_path: str
    line_start: int | None = None
    finding_id: str
    lens_id: LensId
    severity: int | None = None
    gate3_status: Gate3Status | None = None


class EvidenceGraphEdge(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    source: str
    target: str
    edge_type: str  # "establishes_rule" | "proves_violation"


class EvidenceGraph(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nodes: list[EvidenceGraphNode]
    edges: list[EvidenceGraphEdge]


class RunTelemetrySummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tokens_packed: int = 0
    total_prompt_tokens: int = 0
    total_cached_tokens: int = 0
    total_completion_tokens: int = 0
    total_reasoning_tokens: int = 0
    cache_hit_ratio: float | None = None
    equivalent_cost_usd: float | None = None
    total_candidates: int = 0
    gate1_verified: int = 0
    gate1_rejected: int = 0
    gate2_confirmed: int = 0
    gate2_borderline: int = 0
    gate2_rejected: int = 0
    gate3_red_green: int = 0
    gate3_red_only: int = 0
    calls: list[CallTelemetry] = Field(default_factory=list)


class AuditRunSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    repo_label: str
    repo_url: str | None = None
    status: RunStatus
    created_at: datetime
    completed_at: datetime | None = None
    telemetry: RunTelemetrySummary


class AuditRunReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    repo_label: str
    repo_url: str | None = None
    status: RunStatus
    error_message: str | None = None
    created_at: datetime
    completed_at: datetime | None = None
    manifest: BundleManifest | None = None
    telemetry: RunTelemetrySummary
    findings: list[FindingRecord] = Field(default_factory=list)
    evidence_graph: EvidenceGraph = Field(default_factory=lambda: EvidenceGraph(nodes=[], edges=[]))


class SnapshotIndexEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    snapshot_id: str
    repo_label: str
    filename: str
    created_at: datetime
    tokens_packed: int
    verified_findings: int
    red_green_pocs: int
    cache_hit_ratio: float | None = None
    equivalent_cost_usd: float | None = None


class BenchSystemMetrics(BaseModel):
    model_config = ConfigDict(extra="forbid")

    system_name: str
    recall_pct: float
    precision_pct: float
    f1_score: float
    hallucination_rate_pct: float
    total_cost_usd: float | None = None
    cache_hit_pct: float | None = None
    latency_s: float


class BenchMissedCase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    system_name: str
    defect_id: str
    defect_title: str
    lens_id: LensId
    failure_mode: FailureTaxonomy
    detail: str


class BenchReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bench_id: str
    mode: str
    track: str
    created_at: datetime
    corpus_tokens: int
    planted_defects_count: int
    systems: list[BenchSystemMetrics]
    missed_cases: list[BenchMissedCase]
    savant_calls: list[CallTelemetry] = Field(default_factory=list)
