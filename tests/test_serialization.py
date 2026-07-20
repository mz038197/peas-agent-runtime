from __future__ import annotations

import json

import pytest

from peas_agent_runtime.errors import SessionCorruptError
from peas_agent_runtime.serialization import (
    default_metadata,
    dumps_session_dict_lines,
    prepare_message_row_for_disk,
    validate_message_row,
)


def test_validate_user_assistant_tool() -> None:
    validate_message_row({"role": "user", "content": "12 × 5 是多少？"})
    validate_message_row(
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "name": "calculator",
                    "args": {"a": 12, "b": 5, "operation": "multiply"},
                    "id": "call_123",
                }
            ],
        }
    )
    validate_message_row(
        {
            "role": "tool",
            "content": "60",
            "tool_call_id": "call_123",
            "name": "calculator",
        }
    )
    validate_message_row({"role": "assistant", "content": "答案是 60。"})


def test_system_skipped_by_prepare() -> None:
    assert prepare_message_row_for_disk({"role": "system", "content": "sys"}) is None


def test_image_path_fields_preserved() -> None:
    row = {
        "role": "user",
        "content": "see this",
        "image_path": "images/x.png",
        "media_type": "image/png",
    }
    prepared = prepare_message_row_for_disk(row)
    assert prepared is not None
    assert prepared["content"] == "see this"
    assert prepared["image_path"] == "images/x.png"
    assert prepared["media_type"] == "image/png"
    assert prepared.get("timestamp")


def test_tool_missing_id_raises() -> None:
    with pytest.raises(SessionCorruptError, match="tool_call_id"):
        validate_message_row({"role": "tool", "content": "x"})


def test_unknown_role_raises() -> None:
    with pytest.raises(SessionCorruptError, match="role"):
        validate_message_row({"role": "function", "content": "x"})


def test_tool_calls_must_be_list() -> None:
    with pytest.raises(SessionCorruptError, match="tool_calls"):
        validate_message_row(
            {"role": "assistant", "content": "", "tool_calls": {"name": "x"}}
        )


def test_dumps_session_dict_lines() -> None:
    meta = default_metadata(created_at="2026-01-01T00:00:00")
    text = dumps_session_dict_lines(
        [
            {"role": "system", "content": "ignore"},
            {"role": "user", "content": "hi"},
            {"role": "assistant", "content": "yo"},
        ],
        meta,
    )
    lines = [json.loads(line) for line in text.strip().splitlines()]
    assert lines[0]["_type"] == "metadata"
    assert lines[1]["role"] == "user"
    assert lines[1]["content"] == "hi"
    assert lines[2]["role"] == "assistant"
    assert len(lines) == 3
