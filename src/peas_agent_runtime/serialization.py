"""Session JSONL 的 role 字典驗證與寫盤整理（on-disk 對齊 peas-agent-core，不依賴 core）。"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from peas_agent_runtime.errors import SessionCorruptError

_ALLOWED_ROLES = frozenset({"user", "assistant", "tool"})


def default_metadata(created_at: str | None = None) -> dict[str, Any]:
    now = datetime.now().isoformat()
    return {
        "_type": "metadata",
        "key": "session",
        "created_at": created_at or now,
        "updated_at": now,
        "metadata": {},
        "last_consolidated": 0,
    }


def serialize_tool_calls(tc: Any) -> list[dict[str, Any]]:
    if not tc:
        return []
    out: list[dict[str, Any]] = []
    for item in tc:
        if isinstance(item, dict):
            out.append(
                {
                    "name": item.get("name", ""),
                    "args": dict(item.get("args") or {}),
                    "id": str(item.get("id", "")),
                }
            )
    return out


def validate_message_row(obj: dict[str, Any]) -> None:
    """驗證 role 訊息列；無效則拋 SessionCorruptError。"""
    role = obj.get("role")
    if role not in _ALLOWED_ROLES:
        raise SessionCorruptError(f"未知或不支援的 role：{role!r}")
    if role == "assistant":
        tc = obj.get("tool_calls")
        if tc is not None and not isinstance(tc, list):
            raise SessionCorruptError("assistant.tool_calls 必須是 list")
    elif role == "tool":
        tid = obj.get("tool_call_id")
        if tid is None or tid == "":
            raise SessionCorruptError("tool 列缺少 tool_call_id")


def prepare_message_row_for_disk(obj: dict[str, Any]) -> dict[str, Any] | None:
    """把呼叫端的 role 字典整理成可寫入 JSONL 的列。

    - ``role == "system"``：略過（與 core 不寫 system 列相同）
    - ``timestamp``：已有則保留，否則就地補上 ``now``（mutate 呼叫端 dict）
    """
    role = obj.get("role")
    if role == "system":
        return None
    validate_message_row(obj)
    if not obj.get("timestamp"):
        obj["timestamp"] = datetime.now().isoformat()
    row = dict(obj)
    if role == "assistant" and row.get("tool_calls"):
        row["tool_calls"] = serialize_tool_calls(row["tool_calls"])
    return row


def dumps_session_dict_lines(
    messages: list[dict[str, Any]],
    meta: dict[str, Any],
) -> str:
    lines: list[str] = [json.dumps(meta, ensure_ascii=False)]
    for m in messages:
        prepared = prepare_message_row_for_disk(m)
        if prepared is not None:
            lines.append(json.dumps(prepared, ensure_ascii=False))
    return "\n".join(lines) + ("\n" if lines else "")
