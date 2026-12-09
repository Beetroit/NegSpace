"""Hardened async client for SubQ Snap 1.3 (`subq-snap-1.3` /v1/systemone)."""

from __future__ import annotations

import asyncio
import logging
import random
import time

import httpx

from negspace.clients.subq_savant import SubQAPIError
from negspace.config import Settings
from negspace.schemas import DefectClass, SnapScoreResult

logger = logging.getLogger(__name__)

RETRYABLE_STATUS_CODES = frozenset({429, 502, 503, 504})
BACKOFF_SCHEDULE_S = (1.0, 2.0, 4.0, 8.0, 15.0)

SNAP_QUESTIONS: dict[str, dict[str, object]] = {
    "is_real_defect": {
        "type": "noul",
        "instructions": (
            "Is the reported violation an actual, concrete bug, spec contradiction, "
            "or security/contract defect in the provided code and convention context?"
        ),
        "criteria": {
            "true": (
                "Concrete defect supported by the provided source and convention/spec excerpts."
            ),
            "false": "Not a defect, or the cited code actually complies with the rule.",
        },
    },
    "is_guarded_upstream": {
        "type": "noul",
        "instructions": (
            "Is this apparent violation already guarded, validated, or handled upstream "
            "by middleware, a caller, or a helper in the provided 1-hop context?"
        ),
        "criteria": {
            "true": "Upstream guard/middleware/caller already enforces the invariant.",
            "false": "No upstream guard protects this path.",
        },
    },
    "is_intentional_exception": {
        "type": "noul",
        "instructions": (
            "Does the code or documentation explicitly indicate this difference is an "
            "intentional design exception (e.g., public health route, explicit override comment)?"
        ),
        "criteria": {
            "true": "Explicitly intentional exception.",
            "false": "Unintentional omission, drift, or mismatch.",
        },
    },
    "is_test_or_example_only": {
        "type": "noul",
        "instructions": (
            "Does the reported violation occur strictly inside test fixtures, mocks, "
            "or documentation examples rather than production/runtime code or real specs?"
        ),
        "criteria": {
            "true": "Strictly test/fixture/example code with no production impact.",
            "false": "Affects production code, runtime config, or authoritative specs.",
        },
    },
    "requires_whole_system_context": {
        "type": "noul",
        "instructions": (
            "Would detecting this defect require comparing multiple distributed files/specs "
            "across the repository rather than inspecting the violating file in isolation?"
        ),
        "criteria": {
            "true": "Requires cross-file convention or spec-vs-code comparison.",
            "false": "Obvious from reading the single violating file alone.",
        },
    },
    "defect_class": {
        "type": "choice",
        "instructions": "Classify the primary defect category.",
        "criteria": {
            "unwritten_convention_violation": (
                "Violates an unwritten pattern enforced by sibling modules."
            ),
            "spec_vs_code_drift": "Contradicts documented behavior, schema, or architecture spec.",
            "cross_boundary_contract_mismatch": "Mismatch across API/FE/DB/CLI/Config boundaries.",
            "trust_auth_gap": "Missing auth, authz, path sanitization, or SSRF/injection guard.",
            "asymmetric_failure_swallowing": (
                "Swallowed error, missing cleanup/lock/timeout, or partial write."
            ),
            "false_positive": "Not a genuine defect.",
        },
    },
    "severity": {
        "type": "score",
        "instructions": "Rate the severity of this defect from 1 (lowest) to 5 (critical).",
        "criteria": [
            "Negligible or stylistic",
            "Low edge-case impact",
            "Medium functional or doc-drift defect",
            "High reliability or correctness risk",
            "Critical security, auth, or data-integrity defect",
        ],
    },
}


class SubQSnapClient:
    """Hardened `/v1/systemone` client for `subq-snap-1.3`."""

    def __init__(
        self,
        settings: Settings,
        api_key: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._settings = settings
        self._api_key = (api_key if api_key is not None else settings.subq_api_key).strip()
        if not self._api_key:
            raise ValueError("SUBQ_API_KEY is required to initialize SubQSnapClient")
        self._base_url = settings.subq_base_url.rstrip("/")
        self._model = settings.snap_model
        self._sem = asyncio.Semaphore(settings.snap_concurrency)
        self._client = httpx.AsyncClient(
            base_url=self._base_url,
            timeout=httpx.Timeout(connect=15.0, read=60.0, write=30.0, pool=15.0),
            transport=transport,
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
            },
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def __aenter__(self) -> SubQSnapClient:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()

    def build_payload(self, verification_packet: dict[str, object]) -> dict[str, object]:
        return {
            "model": self._model,
            "state": verification_packet,
            "questions": SNAP_QUESTIONS,
        }

    async def evaluate_packet(
        self,
        verification_packet: dict[str, object],
        *,
        estimated_tokens: int,
    ) -> SnapScoreResult:
        """Evaluate a Gate 2 Verification Packet against `subq-snap-1.3`."""
        if estimated_tokens > self._settings.snap_hard_packet_cap:
            raise ValueError(
                f"Snap verification packet ({estimated_tokens} tokens) exceeds hard cap "
                f"{self._settings.snap_hard_packet_cap}"
            )
        payload = self.build_payload(verification_packet)

        async with self._sem:
            raw_json, latency_ms = await self._post_with_retries(payload)

        return self._parse_answers(raw_json, latency_ms=latency_ms)

    async def _post_with_retries(
        self, payload: dict[str, object]
    ) -> tuple[dict[str, object], float]:
        last_error: Exception | None = None
        for attempt in range(len(BACKOFF_SCHEDULE_S) + 1):
            started = time.perf_counter()
            try:
                resp = await self._client.post("/systemone", json=payload)
                latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
                if resp.status_code >= 400:
                    err = SubQAPIError(
                        f"Snap HTTP {resp.status_code}: {resp.text[:400]}",
                        status_code=resp.status_code,
                    )
                    if resp.status_code in RETRYABLE_STATUS_CODES:
                        last_error = err
                    else:
                        raise err
                else:
                    body = resp.json()
                    if not isinstance(body, dict):
                        raise SubQAPIError("Snap response body must be a JSON object")
                    return body, latency_ms
            except (httpx.ReadTimeout, httpx.ConnectError, httpx.RemoteProtocolError) as exc:
                last_error = exc

            if attempt >= len(BACKOFF_SCHEDULE_S):
                break
            delay = BACKOFF_SCHEDULE_S[attempt] * random.uniform(0.85, 1.15)  # noqa: S311
            await asyncio.sleep(delay)

        raise SubQAPIError(f"Snap request failed after retries: {last_error}")

    @staticmethod
    def _parse_answers(raw_json: dict[str, object], *, latency_ms: float) -> SnapScoreResult:
        answers = raw_json.get("answers")
        if not isinstance(answers, dict):
            raise SubQAPIError("Snap response missing 'answers' object")

        def _noul(key: str) -> float:
            item = answers.get(key)
            if not isinstance(item, dict) or "noul" not in item:
                raise SubQAPIError(f"Snap response missing answers.{key}.noul")
            val = item["noul"]
            if isinstance(val, bool) or not isinstance(val, (int, float)):
                raise SubQAPIError(f"Snap answers.{key}.noul must be numeric")
            return max(0.0, min(1.0, float(val)))

        defect_item = answers.get("defect_class")
        if not isinstance(defect_item, dict) or "choice" not in defect_item:
            raise SubQAPIError("Snap response missing answers.defect_class.choice")
        choice_str = str(defect_item["choice"])
        try:
            defect_class = DefectClass(choice_str)
        except ValueError as exc:
            raise SubQAPIError(f"Unknown Snap defect_class choice: {choice_str}") from exc
        defect_conf = float(defect_item.get("confidence", 0.0))

        sev_item = answers.get("severity")
        if not isinstance(sev_item, dict) or "score" not in sev_item:
            raise SubQAPIError("Snap response missing answers.severity.score")
        raw_score = int(sev_item["score"])
        severity_score = max(1, min(5, raw_score))
        sev_conf = float(sev_item.get("confidence", 0.0))
        raw_probs = sev_item.get("probabilities", [])
        probs = (
            [float(p) for p in raw_probs if isinstance(p, (int, float)) and not isinstance(p, bool)]
            if isinstance(raw_probs, list)
            else []
        )

        return SnapScoreResult(
            is_real_defect=_noul("is_real_defect"),
            is_guarded_upstream=_noul("is_guarded_upstream"),
            is_intentional_exception=_noul("is_intentional_exception"),
            is_test_or_example_only=_noul("is_test_or_example_only"),
            requires_whole_system_context=_noul("requires_whole_system_context"),
            defect_class=defect_class,
            defect_class_confidence=max(0.0, min(1.0, defect_conf)),
            severity_score=severity_score,
            severity_confidence=max(0.0, min(1.0, sev_conf)),
            severity_probabilities=probs,
            latency_ms=latency_ms,
        )
