"""Transport-level tests for SubQSavantClient and SubQSnapClient."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from negspace.clients.subq_savant import SubQSavantClient, compute_equivalent_cost_usd
from negspace.clients.subq_snap import SubQSnapClient
from negspace.config import Settings
from negspace.schemas import DefectClass, LensId, SavantLensResponse, savant_lens_json_schema


def test_cost_calculation_exact() -> None:
    # 1M uncached = $0.10, 1M cached = $0.01, 1M output = $0.50
    cost = compute_equivalent_cost_usd(
        prompt_tokens=2_000_000,
        cached_tokens=1_000_000,
        completion_tokens=1_000_000,
    )
    assert cost == pytest.approx(0.61)


def test_savant_payload_omits_temperature_and_uses_strict_schema(test_settings: Settings) -> None:
    client = SubQSavantClient(test_settings)
    payload = client.build_chat_payload(
        messages=[{"role": "user", "content": "hi"}],
        schema_name="negspace_lens_findings",
        json_schema=savant_lens_json_schema(),
    )
    assert "temperature" not in payload
    assert payload["model"] == "subq-savant-1.4"
    assert payload["reasoning_effort"] == "high"
    assert payload["stream"] is True


@pytest.mark.asyncio
async def test_savant_streaming_parses_reasoning_and_cached_usage(
    test_settings: Settings,
) -> None:
    valid_json = json.dumps({"lens_id": "unwritten_conventions", "findings": []})
    delta_chunk = json.dumps(
        {
            "choices": [
                {"delta": {"content": valid_json}, "finish_reason": "stop"},
            ],
            "usage": {
                "prompt_tokens": 1000000,
                "completion_tokens": 5000,
                "prompt_tokens_details": {"cached_tokens": 900000},
                "completion_tokens_details": {"reasoning_tokens": 4000},
            },
        }
    )
    sse_body = (
        'data: {"choices":[{"delta":{"reasoning":"checking siblings..."}}]}\n\n'
        f"data: {delta_chunk}\n\n"
        "data: [DONE]\n\n"
    )

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/chat/completions"
        sent = json.loads(request.content)
        assert "temperature" not in sent
        assert sent["model"] == "subq-savant-1.4"
        return httpx.Response(200, text=sse_body, headers={"content-type": "text/event-stream"})

    transport = httpx.MockTransport(handler)
    async with SubQSavantClient(test_settings, transport=transport) as client:
        result = await client.complete_structured(
            messages=[{"role": "user", "content": "audit"}],
            schema_name="negspace_lens_findings",
            json_schema=savant_lens_json_schema(),
            response_model=SavantLensResponse,
            purpose="test_lens",
        )

    assert result.parsed.lens_id == LensId.UNWRITTEN_CONVENTIONS
    assert result.reasoning_text == "checking siblings..."
    assert result.telemetry.usage_reported is True
    assert result.telemetry.cached_tokens == 900_000
    assert result.telemetry.reasoning_tokens == 4_000
    assert result.telemetry.cache_hit_ratio == pytest.approx(0.9)


@pytest.mark.asyncio
async def test_snap_rejects_oversized_packet(test_settings: Settings) -> None:
    async with SubQSnapClient(test_settings) as client:
        with pytest.raises(ValueError, match="exceeds hard cap"):
            await client.evaluate_packet({"summary": "too big"}, estimated_tokens=180_001)


@pytest.mark.asyncio
async def test_snap_parses_7_questions_cleanly(test_settings: Settings) -> None:
    snap_response = {
        "answers": {
            "is_real_defect": {"noul": 0.92},
            "is_guarded_upstream": {"noul": 0.08},
            "is_intentional_exception": {"noul": 0.05},
            "is_test_or_example_only": {"noul": 0.02},
            "requires_whole_system_context": {"noul": 0.95},
            "defect_class": {"choice": "unwritten_convention_violation", "confidence": 0.91},
            "severity": {
                "score": 4,
                "confidence": 0.87,
                "probabilities": [0.01, 0.02, 0.05, 0.72, 0.20],
            },
        }
    }

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/systemone"
        body = json.loads(request.content)
        assert body["model"] == "subq-snap-1.3"
        assert len(body["questions"]) == 7
        return httpx.Response(200, json=snap_response)

    async with SubQSnapClient(test_settings, transport=httpx.MockTransport(handler)) as client:
        scores = await client.evaluate_packet({"summary": "test"}, estimated_tokens=2_500)

    assert scores.is_real_defect == pytest.approx(0.92)
    assert scores.defect_class == DefectClass.UNWRITTEN_CONVENTION_VIOLATION
    assert scores.severity_score == 4


@pytest.mark.asyncio
async def test_savant_upload_file_uses_multipart_not_json(
    tmp_path: Path, test_settings: Settings
) -> None:
    pdf = tmp_path / "arch.pdf"
    pdf.write_bytes(b"%PDF-1.4\n%%EOF\n")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST" and request.url.path == "/v1/files":
            ct = request.headers.get("content-type", "")
            assert ct.startswith("multipart/form-data"), f"Unexpected content-type: {ct}"
            return httpx.Response(200, json={"id": "file_123", "status": "uploaded"})
        if request.method == "GET" and request.url.path == "/v1/files/file_123":
            return httpx.Response(200, json={"id": "file_123", "status": "processed"})
        return httpx.Response(404)

    async with SubQSavantClient(test_settings, transport=httpx.MockTransport(handler)) as client:
        fid = await client.upload_file(pdf)
    assert fid == "file_123"


@pytest.mark.asyncio
async def test_savant_sends_session_id_and_adaptive_low_effort(
    test_settings: Settings,
) -> None:
    from negspace.lenses.runner import run_lens_sweeps
    from negspace.schemas import savant_lens_json_schema

    seen_headers: list[str | None] = []
    seen_efforts: list[str] = []
    valid_json = json.dumps({"lens_id": "spec_vs_code_drift", "findings": []})
    chunk_json = json.dumps(
        {"choices": [{"delta": {"content": valid_json}, "finish_reason": "stop"}]}
    )
    sse_body = f"data: {chunk_json}\n\ndata: [DONE]\n\n"

    def handler(request: httpx.Request) -> httpx.Response:
        seen_headers.append(request.headers.get("x-session-id"))
        sent = json.loads(request.content)
        seen_efforts.append(sent["reasoning_effort"])
        return httpx.Response(200, text=sse_body, headers={"content-type": "text/event-stream"})

    assert test_settings.savant_stream_wall_timeout_s == pytest.approx(1200.0)
    async with SubQSavantClient(test_settings, transport=httpx.MockTransport(handler)) as client:
        await run_lens_sweeps(
            client,
            bundle_text="// bundle",
            estimated_bundle_tokens=1_800_000,
            lenses=[LensId.SPEC_VS_CODE_DRIFT],
            session_id="bundle_abc123",
        )
        assert savant_lens_json_schema()["type"] == "object"

    assert seen_headers == ["bundle_abc123"]
    assert seen_efforts == ["low"]


def test_cli_parse_lenses_arg() -> None:
    import typer

    from negspace.cli import parse_lenses_arg

    assert parse_lenses_arg(None) is None
    assert parse_lenses_arg("spec_vs_code_drift, unwritten_conventions, spec_vs_code_drift") == [
        LensId.SPEC_VS_CODE_DRIFT,
        LensId.UNWRITTEN_CONVENTIONS,
    ]
    with pytest.raises(typer.BadParameter):
        parse_lenses_arg("not_a_real_lens")
