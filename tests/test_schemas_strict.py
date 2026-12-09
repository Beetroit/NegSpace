"""Strict SubQ JSON Schema recursive validation tests."""

from __future__ import annotations

import pytest

from negspace.schemas import (
    StrictSchemaValidationError,
    assert_subq_strict_schema,
    savant_lens_json_schema,
    savant_poc_json_schema,
)


def test_savant_lens_schema_is_strict() -> None:
    schema = savant_lens_json_schema()
    assert_subq_strict_schema(schema)


def test_savant_poc_schema_is_strict() -> None:
    schema = savant_poc_json_schema()
    assert_subq_strict_schema(schema)


@pytest.mark.parametrize(
    "bad_schema",
    [
        {
            "type": "object",
            "properties": {"a": {"type": "string"}},
            "required": ["a"],
            # missing additionalProperties: false
        },
        {
            "type": "object",
            "additionalProperties": False,
            "properties": {"a": {"type": "string"}, "b": {"type": "integer"}},
            "required": ["a"],  # missing b
        },
        {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "nested": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "additionalProperties": False,
                        "properties": {"x": {"type": "string", "format": "uri"}},
                        "required": ["x"],
                    },
                }
            },
            "required": ["nested"],
        },
        {
            "type": "object",
            "additionalProperties": False,
            "properties": {"val": {"anyOf": [{"type": "string"}, {"type": "integer"}]}},
            "required": ["val"],
        },
    ],
)
def test_assert_subq_strict_schema_rejects_violations(bad_schema: dict[str, object]) -> None:
    with pytest.raises(StrictSchemaValidationError):
        assert_subq_strict_schema(bad_schema)
