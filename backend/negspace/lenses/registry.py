"""Immutable system prompt and 5 retrieval-impossible negative-space lenses."""

from __future__ import annotations

from dataclasses import dataclass

from negspace.schemas import LensId, MultimodalAssetEntry

SYSTEM_PROMPT = (
    "You are NegSpace, a whole-system forensic software auditor analyzing an entire "
    "repository packed in a single deterministic, line-indexed bundle.\n"
    "Your sole objective is to find RETRIEVAL-IMPOSSIBLE negative-space defects: bugs, "
    "security/trust asymmetries, spec-vs-code contradictions, and cross-boundary contract "
    "mismatches that only become visible when comparing distributed parts of the codebase "
    "simultaneously.\n"
    "STRICT CITATION RULES:\n"
    "1. Every `file_path` MUST match an exact path from `=== FILE: <path> ===`.\n"
    "2. Every `exact_quote` MUST be copied VERBATIM from the file contents (omit the "
    "leading `L0001: ` prefix).\n"
    "3. `line_start` and `line_end` MUST match the exact 1-based line numbers.\n"
    "4. For EVERY finding across ALL 5 lenses, populate `convention_citations` with verbatim "
    "quotes from the sibling, spec, boundary, or protective files establishing the rule "
    "(>=3 for `unwritten_conventions`, >=1 for all other lenses).\n"
    "5. Never report stylistic nits or speculative issues without concrete code/spec quotes.\n"
    "6. Output ONLY valid JSON matching the strict schema."
)


@dataclass(frozen=True, slots=True)
class LensSpec:
    lens_id: LensId
    name: str
    directive: str


LENS_SPECS: dict[LensId, LensSpec] = {
    LensId.UNWRITTEN_CONVENTIONS: LensSpec(
        lens_id=LensId.UNWRITTEN_CONVENTIONS,
        name="Unwritten Conventions",
        directive=(
            "LENS 1 — UNWRITTEN CONVENTIONS (`unwritten_conventions`):\n"
            "Identify invariants, guards, validation calls, cleanup patterns, or context checks "
            "enforced consistently across >=4 sibling modules, routes, or handlers, and pinpoint "
            "the 1-3 silent odd-one-out violations that omit or invert the convention.\n"
            "Requirements:\n"
            "- Cite >=3 convention-following locations (`role='convention'`) AND the violating "
            "location (`role='violation'`).\n"
            "- Explain clearly in `why_retrieval_misses_it` why keyword/RAG search cannot locate "
            "the missing call."
        ),
    ),
    LensId.SPEC_VS_CODE_DRIFT: LensSpec(
        lens_id=LensId.SPEC_VS_CODE_DRIFT,
        name="Spec vs Code Drift",
        directive=(
            "LENS 2 — SPEC VS CODE DRIFT (`spec_vs_code_drift`):\n"
            "Cross-reference ALL documentation, READMEs, OpenAPI/JSON schemas, config docs, "
            "and attached architecture diagrams against actual runtime code.\n"
            "Find material behavioral contradictions: wrong defaults, undocumented breaking "
            "behaviors, documented guards/flags/timeouts ignored or inverted in code, or stale "
            "error semantics.\n"
            "Cite the authoritative spec/doc excerpts in `convention_citations` (`role='spec'`) "
            "and the contradicting runtime code in `violation_citation` (`role='violation'`)."
        ),
    ),
    LensId.CROSS_BOUNDARY_CONTRACTS: LensSpec(
        lens_id=LensId.CROSS_BOUNDARY_CONTRACTS,
        name="Cross-Boundary Contracts",
        directive=(
            "LENS 3 — CROSS-BOUNDARY CONTRACTS (`cross_boundary_contracts`):\n"
            "Trace contracts across module, language, and service boundaries (Frontend <-> "
            "API <-> Schema/Validation <-> DB/Storage <-> Worker/CLI <-> Config/Docker).\n"
            "Find silent mismatches in field names, enum values, HTTP status codes, nullability, "
            "serialization formats, or environment variable names.\n"
            "Cite the producer/contract side in `convention_citations` (`role='convention'`) "
            "and the mismatched consumer in `violation_citation` (`role='violation'`)."
        ),
    ),
    LensId.TRUST_AUTH_GAPS: LensSpec(
        lens_id=LensId.TRUST_AUTH_GAPS,
        name="Trust & Auth Gaps",
        directive=(
            "LENS 4 — TRUST & AUTH GAPS (`trust_auth_gaps`):\n"
            "Trace multi-hop input validation, authentication, authorization, path sanitization, "
            "rate limiting, and SSRF/command-injection boundaries across the whole repo.\n"
            "Focus on asymmetric gaps where sibling endpoints/handlers validate properly and one "
            "bypasses or weakens the check.\n"
            "Cite properly validated sibling handlers in `convention_citations` "
            "(`role='convention'`) and the unprotected handler in `violation_citation`.\n"
            "Set `responsible_disclosure_required=true` for exploitable security vulnerabilities."
        ),
    ),
    LensId.ASYMMETRIC_FAILURE_PATHS: LensSpec(
        lens_id=LensId.ASYMMETRIC_FAILURE_PATHS,
        name="Asymmetric Failure Paths",
        directive=(
            "LENS 5 — ASYMMETRIC FAILURE PATHS (`asymmetric_failure_paths`):\n"
            "Find distributed error-handling asymmetries: silently swallowed promises/exceptions, "
            "missing cleanup/locks/timeouts, non-idempotent retries, or partial-write failure "
            "paths that sibling code explicitly protects against.\n"
            "Cite sibling protective handlers in `convention_citations` (`role='convention'`) "
            "and the unprotected path in `violation_citation` (`role='violation'`)."
        ),
    ),
}


def build_lens_messages(
    bundle_text: str,
    lens_id: LensId,
    multimodal_assets: list[MultimodalAssetEntry] | None = None,
) -> list[dict[str, object]]:
    """Construct exact prefix-cached messages[0..2] for Savant 1.4."""
    spec = LENS_SPECS[lens_id]

    if not multimodal_assets:
        bundle_content: object = bundle_text
    else:
        parts: list[dict[str, object]] = [{"type": "text", "text": bundle_text}]
        for asset in multimodal_assets:
            if asset.inline_data_uri:
                parts.append(
                    {
                        "type": "image_url",
                        "image_url": {"url": asset.inline_data_uri},
                    }
                )
            elif asset.file_id:
                parts.append(
                    {
                        "type": "file",
                        "file": {"file_id": asset.file_id},
                    }
                )
        bundle_content = parts

    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": bundle_content},
        {"role": "user", "content": spec.directive},
    ]
