from __future__ import annotations

import json
from pathlib import Path

import pytest

from peas_agent_runtime.errors import SessionCorruptError, SessionPathError
from peas_agent_runtime.session import SessionStore, validate_shell_session_relpath


def test_memory_mode_round_trip() -> None:
    store = SessionStore(None)
    history = [
        {"role": "user", "content": "hi"},
        {"role": "assistant", "content": "yo"},
    ]
    store.save(history)
    loaded = store.load()
    assert len(loaded) == 2
    assert loaded[0]["content"] == "hi"
    assert "timestamp" in loaded[0]
    assert history[0]["timestamp"] == loaded[0]["timestamp"]


def test_file_round_trip_with_tool_calls(tmp_path: Path) -> None:
    path = tmp_path / "sessions" / "session_demo.jsonl"
    path.parent.mkdir(parents=True)
    path.touch()

    store = SessionStore(path, base_dir=tmp_path)
    history = [
        {"role": "user", "content": "算一下"},
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "name": "calculator",
                    "args": {"a": 2, "b": 3, "operation": "add"},
                    "id": "c1",
                },
                {
                    "name": "calculator",
                    "args": {"a": 1, "b": 1, "operation": "add"},
                    "id": "c2",
                },
            ],
        },
        {
            "role": "tool",
            "content": "5",
            "tool_call_id": "c1",
            "name": "calculator",
        },
        {
            "role": "tool",
            "content": "2",
            "tool_call_id": "c2",
            "name": "calculator",
        },
        {"role": "assistant", "content": "5 與 2"},
    ]
    store.save(history)

    store2 = SessionStore(path, base_dir=tmp_path)
    loaded = store2.load()
    assert len(loaded) == 5
    assert loaded[1]["tool_calls"][0]["id"] == "c1"
    assert loaded[1]["tool_calls"][1]["id"] == "c2"
    assert loaded[2]["tool_call_id"] == "c1"
    assert "timestamp" in loaded[0]
    assert store2.session_meta is not None
    assert store2.session_meta["_type"] == "metadata"
    assert store2.session_meta["last_consolidated"] == 0

    text = path.read_text(encoding="utf-8")
    first = json.loads(text.splitlines()[0])
    assert first["_type"] == "metadata"


def test_save_preserves_existing_timestamp(tmp_path: Path) -> None:
    path = tmp_path / "sessions" / "ts.jsonl"
    path.parent.mkdir()
    path.touch()
    store = SessionStore(path, base_dir=tmp_path)
    history = [
        {
            "role": "user",
            "content": "hi",
            "timestamp": "2020-01-01T00:00:00",
        }
    ]
    store.save(history)
    loaded = store.load()
    assert loaded[0]["timestamp"] == "2020-01-01T00:00:00"
    store.save(loaded)
    loaded2 = store.load()
    assert loaded2[0]["timestamp"] == "2020-01-01T00:00:00"


def test_empty_file_loads_empty(tmp_path: Path) -> None:
    path = tmp_path / "sessions" / "empty.jsonl"
    path.parent.mkdir()
    path.touch()
    store = SessionStore(path, base_dir=tmp_path)
    assert store.load() == []


def test_corrupt_json_raises(tmp_path: Path) -> None:
    path = tmp_path / "sessions" / "bad.jsonl"
    path.parent.mkdir()
    path.write_text('{"_type":"metadata","key":"session"}\nnot-json\n', encoding="utf-8")
    with pytest.raises(SessionCorruptError, match="合法 JSON"):
        SessionStore(path, base_dir=tmp_path)


def test_path_escape_rejected(tmp_path: Path) -> None:
    with pytest.raises(SessionPathError, match=r"\.\."):
        SessionStore("../outside.jsonl", base_dir=tmp_path)


def test_validate_shell_session_relpath(tmp_path: Path) -> None:
    rel = "dataset_streamlit_shell/sessions/session_20260719_000000_abc123.jsonl"
    target = tmp_path / rel
    target.parent.mkdir(parents=True)
    target.touch()
    resolved = validate_shell_session_relpath(rel, base_dir=tmp_path)
    assert resolved == target.resolve()

    with pytest.raises(SessionPathError, match="sessions"):
        validate_shell_session_relpath("foo/bar.jsonl", base_dir=tmp_path)
