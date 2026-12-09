"""Opt-in live SubQ API contract test (`pytest -m live_subq`)."""

from __future__ import annotations

import pytest
from pydantic import BaseModel

from negspace.clients.subq_savant import SubQSavantClient
from negspace.clients.subq_snap import SubQSnapClient
from negspace.config import get_settings
from negspace.schemas import assert_subq_strict_schema


class _LiveSmoke(BaseModel):
    ok: bool
    note: str


@pytest.mark.live_subq
@pytest.mark.asyncio
async def test_live_subq_savant_and_snap_contract() -> None:
    settings = get_settings()
    if not settings.subq_api_key.strip():
        pytest.skip("SUBQ_API_KEY not configured")

    schema: dict[str, object] = {
        "type": "object",
        "additionalProperties": False,
        "properties": {"ok": {"type": "boolean"}, "note": {"type": "string"}},
        "required": ["ok", "note"],
    }
    assert_subq_strict_schema(schema)

    async with SubQSavantClient(settings) as savant:
        res = await savant.complete_structured(
            messages=[
                {"role": "system", "content": "Return JSON only."},
                {"role": "user", "content": "Set ok=true and note='live'."},
            ],
            schema_name="live_smoke",
            json_schema=schema,
            response_model=_LiveSmoke,
            purpose="live_smoke",
            reasoning_effort="low",
            max_tokens=1024,
        )
        assert res.parsed.ok is True

    async with SubQSnapClient(settings) as snap:
        scores = await snap.evaluate_packet(
            {"summary": "Smoke packet", "violation": "return True", "conventions": ["check()"]},
            estimated_tokens=30,
        )
        assert 0.0 <= scores.is_real_defect <= 1.0
