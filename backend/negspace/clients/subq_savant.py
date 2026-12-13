"""Hardened async client for SubQ Savant 1.4 (`subq-savant-1.4`)."""

from __future__ import annotations

import asyncio
import json
import logging
import random
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from negspace.config import Settings
from negspace.schemas import CallTelemetry, assert_subq_strict_schema

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

RETRYABLE_STATUS_CODES = frozenset({429, 502, 503, 504})
BACKOFF_SCHEDULE_S = (10.0, 20.0, 40.0, 60.0, 90.0, 90.0)

# Published SubQ post-promo rates (USD per 1M tokens)
UNCACHED_INPUT_RATE_PER_M = 0.10
CACHED_INPUT_RATE_PER_M = 0.01
OUTPUT_RATE_PER_M = 0.50


class SubQAPIError(RuntimeError):
    """Raised when SubQ API fails after retries or returns an invalid contract."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True, slots=True)
class SavantCallResult[T]:
    """Structured output and verified telemetry from a Savant call."""

    parsed: T
    reasoning_text: str
    raw_content: str
    finish_reason: str | None
    telemetry: CallTelemetry


def compute_equivalent_cost_usd(
    prompt_tokens: int | None,
    cached_tokens: int | None,
    completion_tokens: int | None,
) -> float | None:
    """Compute equivalent post-promo USD cost when provider usage is reported."""
    if prompt_tokens is None or completion_tokens is None:
        return None
    cached = max(0, cached_tokens or 0)
    uncached = max(0, prompt_tokens - cached)
    cost = (
        uncached * UNCACHED_INPUT_RATE_PER_M
        + cached * CACHED_INPUT_RATE_PER_M
        + completion_tokens * OUTPUT_RATE_PER_M
    ) / 1_000_000.0
    return round(cost, 6)


class SubQSavantClient:
    """Hardened Chat Completions + Files API client for `subq-savant-1.4`."""

    def __init__(
        self,
        settings: Settings,
        api_key: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._settings = settings
        self._api_key = (api_key if api_key is not None else settings.subq_api_key).strip()
        if not self._api_key:
            raise ValueError("SUBQ_API_KEY is required to initialize SubQSavantClient")
        self._base_url = settings.subq_base_url.rstrip("/")
        self._model = settings.savant_model
        if self._model.endswith("-latest"):
            raise ValueError("Pinned model required; '-latest' aliases are forbidden")
        self._large_bundle_sem = asyncio.Semaphore(1)
        self._timeout = httpx.Timeout(
            connect=30.0,
            read=settings.savant_chunk_idle_timeout_s,
            write=60.0,
            pool=30.0,
        )
        self._client = httpx.AsyncClient(
            base_url=self._base_url,
            timeout=self._timeout,
            transport=transport,
            headers={
                "Authorization": f"Bearer {self._api_key}",
            },
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def __aenter__(self) -> SubQSavantClient:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()

    def build_chat_payload(
        self,
        messages: list[dict[str, object]],
        schema_name: str,
        json_schema: dict[str, object],
        *,
        reasoning_effort: Literal["low", "medium", "high"] = "high",
        max_tokens: int = 64_000,
    ) -> dict[str, object]:
        """Build a contract-compliant Savant Chat Completions payload."""
        if reasoning_effort not in {"low", "medium", "high"}:
            raise ValueError(f"Unsupported reasoning_effort: {reasoning_effort}")
        if not (1 <= max_tokens <= 110_000):
            raise ValueError(f"max_tokens must be within [1, 110000], got {max_tokens}")
        assert_subq_strict_schema(json_schema)

        # NOTE: Never pass `temperature` — Savant 1.4 rejects any value != 1 with HTTP 400.
        payload: dict[str, object] = {
            "model": self._model,
            "messages": messages,
            "reasoning_effort": reasoning_effort,
            "max_tokens": max_tokens,
            "stream": True,
            "stream_options": {"include_usage": True},
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": schema_name,
                    "strict": True,
                    "schema": json_schema,
                },
            },
        }
        return payload

    async def complete_structured(
        self,
        messages: list[dict[str, object]],
        schema_name: str,
        json_schema: dict[str, object],
        response_model: type[T],
        *,
        purpose: str,
        estimated_input_tokens: int = 0,
        reasoning_effort: Literal["low", "medium", "high"] = "high",
        max_tokens: int | None = None,
        session_id: str | None = None,
    ) -> SavantCallResult[T]:
        """Execute streaming Chat Completions and validate strict structured JSON output."""
        target_max_tokens = (
            max_tokens if max_tokens is not None else self._settings.savant_default_max_tokens
        )

        async def _execute_once(
            effort: Literal["low", "medium", "high"],
            tokens_cap: int,
        ) -> tuple[str, str, str | None, CallTelemetry]:
            payload = self.build_chat_payload(
                messages=messages,
                schema_name=schema_name,
                json_schema=json_schema,
                reasoning_effort=effort,
                max_tokens=tokens_cap,
            )
            if estimated_input_tokens >= self._settings.savant_large_bundle_threshold_tokens:
                async with self._large_bundle_sem:
                    return await self._stream_with_retries(
                        payload, purpose=purpose, session_id=session_id
                    )
            return await self._stream_with_retries(payload, purpose=purpose, session_id=session_id)

        content, reasoning, finish_reason, telemetry = await _execute_once(
            reasoning_effort, target_max_tokens
        )

        try:
            parsed = self._parse_strict_json(content, response_model)
            return SavantCallResult(
                parsed=parsed,
                reasoning_text=reasoning,
                raw_content=content,
                finish_reason=finish_reason,
                telemetry=telemetry,
            )
        except (ValidationError, json.JSONDecodeError) as first_err:
            logger.warning(
                "Savant structured parse failed (purpose=%s, finish_reason=%s, "
                "reasoning_tokens=%s): %s. Retrying once with reasoning_effort='low'.",
                purpose,
                finish_reason,
                telemetry.reasoning_tokens,
                first_err,
            )
            content2, reasoning2, finish_reason2, telemetry2 = await _execute_once(
                "low", self._settings.savant_retry_max_tokens
            )
            try:
                parsed2 = self._parse_strict_json(content2, response_model)
            except (ValidationError, json.JSONDecodeError) as second_err:
                raise SubQAPIError(
                    f"Savant returned invalid structured JSON after retry ({purpose}): {second_err}"
                ) from second_err
            return SavantCallResult(
                parsed=parsed2,
                reasoning_text=reasoning2,
                raw_content=content2,
                finish_reason=finish_reason2,
                telemetry=telemetry2,
            )

    @staticmethod
    def _parse_strict_json(raw_content: str, response_model: type[T]) -> T:
        cleaned = raw_content.strip()
        if not cleaned:
            raise json.JSONDecodeError("Empty response content", raw_content, 0)
        return response_model.model_validate_json(cleaned)

    async def _stream_with_retries(
        self,
        payload: dict[str, object],
        *,
        purpose: str,
        session_id: str | None = None,
    ) -> tuple[str, str, str | None, CallTelemetry]:
        last_error: Exception | None = None
        for attempt in range(len(BACKOFF_SCHEDULE_S) + 1):
            try:
                return await self._stream_once(payload, purpose=purpose, session_id=session_id)
            except SubQAPIError as exc:
                if exc.status_code not in RETRYABLE_STATUS_CODES:
                    raise
                last_error = exc
            except (httpx.ReadTimeout, httpx.ConnectError, httpx.RemoteProtocolError) as exc:
                last_error = exc

            if attempt >= len(BACKOFF_SCHEDULE_S):
                break
            base_delay = BACKOFF_SCHEDULE_S[attempt]
            jittered = base_delay * random.uniform(0.85, 1.15)  # noqa: S311
            logger.warning(
                "Savant transient failure (purpose=%s, attempt=%d/%d): %s. Sleeping %.1fs.",
                purpose,
                attempt + 1,
                len(BACKOFF_SCHEDULE_S),
                last_error,
                jittered,
            )
            await asyncio.sleep(jittered)

        raise SubQAPIError(f"Savant request failed after retries ({purpose}): {last_error}")

    async def _stream_once(
        self,
        payload: dict[str, object],
        *,
        purpose: str,
        session_id: str | None = None,
    ) -> tuple[str, str, str | None, CallTelemetry]:
        started = time.perf_counter()
        ttft_ms: float | None = None
        content_parts: list[str] = []
        reasoning_parts: list[str] = []
        finish_reason: str | None = None
        usage_obj: dict[str, object] | None = None

        extra_headers = {"x-session-id": session_id} if session_id else None
        async with self._client.stream(
            "POST", "/chat/completions", json=payload, headers=extra_headers
        ) as resp:
            if resp.status_code >= 400:
                body_bytes = await resp.aread()
                body_text = body_bytes.decode("utf-8", errors="replace")[:500]
                raise SubQAPIError(
                    f"Savant HTTP {resp.status_code}: {body_text}",
                    status_code=resp.status_code,
                )

            async for raw_line in resp.aiter_lines():
                wall_cap = self._settings.savant_stream_wall_timeout_s
                if (time.perf_counter() - started) > wall_cap:
                    raise httpx.ReadTimeout(
                        f"Savant stream exceeded {wall_cap:.0f}s wall-clock cap"
                    )
                line = raw_line.strip()
                if not line or not line.startswith("data:"):
                    continue
                data_str = line[5:].strip()
                if data_str == "[DONE]":
                    break
                chunk = json.loads(data_str)
                if not isinstance(chunk, dict):
                    continue

                maybe_usage = chunk.get("usage")
                if isinstance(maybe_usage, dict):
                    usage_obj = maybe_usage

                choices = chunk.get("choices")
                if not isinstance(choices, list) or not choices:
                    continue
                choice0 = choices[0]
                if not isinstance(choice0, dict):
                    continue
                if choice0.get("finish_reason") is not None:
                    finish_reason = str(choice0["finish_reason"])

                delta = choice0.get("delta")
                if not isinstance(delta, dict):
                    continue
                delta_content = delta.get("content")
                if isinstance(delta_content, str) and delta_content:
                    if ttft_ms is None:
                        ttft_ms = round((time.perf_counter() - started) * 1000.0, 2)
                        logger.info("Savant TTFT (purpose=%s): %.0fms", purpose, ttft_ms)
                    content_parts.append(delta_content)

                delta_reasoning = delta.get("reasoning") or delta.get("reasoning_content")
                if isinstance(delta_reasoning, str) and delta_reasoning:
                    if ttft_ms is None:
                        ttft_ms = round((time.perf_counter() - started) * 1000.0, 2)
                        logger.info("Savant TTFT (purpose=%s): %.0fms", purpose, ttft_ms)
                    reasoning_parts.append(delta_reasoning)

        total_ms = round((time.perf_counter() - started) * 1000.0, 2)
        telemetry = self._build_telemetry(
            purpose=purpose,
            usage_obj=usage_obj,
            ttft_ms=ttft_ms,
            total_ms=total_ms,
        )
        return "".join(content_parts), "".join(reasoning_parts), finish_reason, telemetry

    def _build_telemetry(
        self,
        *,
        purpose: str,
        usage_obj: dict[str, object] | None,
        ttft_ms: float | None,
        total_ms: float,
    ) -> CallTelemetry:
        if usage_obj is None:
            return CallTelemetry(
                model=self._model,
                purpose=purpose,
                ttft_ms=ttft_ms,
                total_ms=total_ms,
                usage_reported=False,
            )

        prompt_tokens = _as_int_or_none(usage_obj.get("prompt_tokens"))
        completion_tokens = _as_int_or_none(usage_obj.get("completion_tokens"))

        cached_tokens: int | None = None
        prompt_details = usage_obj.get("prompt_tokens_details")
        if isinstance(prompt_details, dict):
            cached_tokens = _as_int_or_none(prompt_details.get("cached_tokens"))

        reasoning_tokens: int | None = None
        completion_details = usage_obj.get("completion_tokens_details")
        if isinstance(completion_details, dict):
            reasoning_tokens = _as_int_or_none(completion_details.get("reasoning_tokens"))

        cache_hit_ratio: float | None = None
        if prompt_tokens is not None and prompt_tokens > 0 and cached_tokens is not None:
            cache_hit_ratio = round(cached_tokens / prompt_tokens, 4)

        return CallTelemetry(
            model=self._model,
            purpose=purpose,
            prompt_tokens=prompt_tokens,
            cached_tokens=cached_tokens,
            completion_tokens=completion_tokens,
            reasoning_tokens=reasoning_tokens,
            ttft_ms=ttft_ms,
            total_ms=total_ms,
            cache_hit_ratio=cache_hit_ratio,
            equivalent_cost_usd=compute_equivalent_cost_usd(
                prompt_tokens=prompt_tokens,
                cached_tokens=cached_tokens,
                completion_tokens=completion_tokens,
            ),
            usage_reported=True,
        )

    # -----------------------------------------------------------------------
    # Files API (`POST /v1/files`, `GET /v1/files/{id}`, `DELETE /v1/files/{id}`)
    # -----------------------------------------------------------------------

    async def upload_file(
        self,
        file_path: Path,
        *,
        purpose: str = "assistants",
        poll_timeout_s: float = 60.0,
    ) -> str:
        """Upload a PDF/image to SubQ Files API and wait until `processed`."""
        data = await asyncio.to_thread(file_path.read_bytes)
        resp = await self._client.post(
            "/files",
            headers={"Authorization": f"Bearer {self._api_key}"},
            data={"purpose": purpose},
            files={"file": (file_path.name, data)},
        )
        if resp.status_code >= 400:
            raise SubQAPIError(
                f"Files API upload failed ({resp.status_code}): {resp.text[:300]}",
                status_code=resp.status_code,
            )
        payload = resp.json()
        file_id = str(payload["id"])

        deadline = time.perf_counter() + poll_timeout_s
        while time.perf_counter() < deadline:
            status_resp = await self._client.get(f"/files/{file_id}")
            if status_resp.status_code >= 400:
                raise SubQAPIError(
                    f"Files API status check failed ({status_resp.status_code})",
                    status_code=status_resp.status_code,
                )
            info = status_resp.json()
            status = str(info.get("status", ""))
            if status == "processed":
                return file_id
            if status in {"error", "failed"}:
                raise SubQAPIError(f"Files API processing failed for {file_id}: {info}")
            await asyncio.sleep(1.0)

        raise SubQAPIError(f"Timed out waiting for SubQ file {file_id} to process")

    async def delete_file(self, file_id: str) -> None:
        """Best-effort cleanup of uploaded SubQ file."""
        resp = await self._client.delete(f"/files/{file_id}")
        if resp.status_code >= 400 and resp.status_code != 404:
            logger.warning("Failed to delete SubQ file %s: HTTP %d", file_id, resp.status_code)


def _as_int_or_none(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    return None
