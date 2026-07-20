"""SessionStore：core-compatible JSONL 讀寫（公開 API 為 role 字典）。"""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

from peas_agent_runtime.errors import SessionCorruptError, SessionPathError
from peas_agent_runtime.serialization import (
    default_metadata,
    prepare_message_row_for_disk,
    validate_message_row,
)


def validate_shell_session_relpath(
    value: str,
    *,
    base_dir: str | Path,
) -> Path:
    """Shell 傳入 create_agent 的相對路徑規則（§1.6 P1-3）。"""
    if not value or not value.endswith(".jsonl"):
        raise SessionPathError(
            f"session_path 必須是以 .jsonl 結尾的相對路徑字串，收到：{value!r}"
        )
    parts = Path(value).parts
    if "sessions" not in parts:
        raise SessionPathError(
            "session_path 的路徑片段必須包含 sessions "
            f"（例：dataset_streamlit_shell/sessions/session_….jsonl），收到：{value!r}"
        )
    if ".." in parts:
        raise SessionPathError(f"session_path 不可包含 '..'：{value!r}")

    root = Path(base_dir).resolve()
    resolved = (root / value).resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise SessionPathError(
            f"session_path 必須落在專案根目錄之下：{value!r}"
        ) from exc
    if not resolved.is_file():
        raise SessionPathError(
            f"session 檔案必須已存在（由 Shell 先建立空檔）：{value!r}"
        )
    return resolved


class SessionStore:
    def __init__(
        self,
        path: str | Path | None = None,
        *,
        base_dir: str | Path | None = None,
    ) -> None:
        self._memory_mode = path is None
        self._base_dir = Path(base_dir).resolve() if base_dir is not None else Path.cwd()
        self._path: Path | None = None
        self.session_meta: dict[str, Any] | None = None
        self._history: list[dict[str, Any]] = []

        if path is not None:
            self._path = self._resolve_path(path)
            self._history, self.session_meta = self._read_file(self._path)

    @property
    def path(self) -> Path | None:
        return self._path

    def load(self) -> list[dict[str, Any]]:
        if self._memory_mode:
            return list(self._history)
        assert self._path is not None
        self._history, self.session_meta = self._read_file(self._path)
        return list(self._history)

    def save(self, history: list[dict[str, Any]]) -> None:
        normalized: list[dict[str, Any]] = []
        for row in history:
            if not isinstance(row, dict):
                raise SessionCorruptError(
                    f"history 項目必須是 dict，收到：{type(row).__name__}"
                )
            prepared = prepare_message_row_for_disk(row)
            if prepared is not None:
                normalized.append(prepared)

        self._history = normalized
        now = datetime.now().isoformat()
        if self.session_meta is None:
            meta = default_metadata(created_at=now)
        else:
            meta = dict(self.session_meta)
            meta["_type"] = "metadata"
            meta["key"] = meta.get("key", "session")
            if "created_at" not in meta:
                meta["created_at"] = now
            meta["updated_at"] = now
            if "metadata" not in meta or not isinstance(meta["metadata"], dict):
                meta["metadata"] = {}
            if "last_consolidated" not in meta:
                meta["last_consolidated"] = 0
        meta["updated_at"] = now
        self.session_meta = meta

        if self._memory_mode:
            return

        assert self._path is not None
        self._path.parent.mkdir(parents=True, exist_ok=True)
        lines = [json.dumps(meta, ensure_ascii=False)]
        for row in self._history:
            lines.append(json.dumps(row, ensure_ascii=False))
        payload = "\n".join(lines) + "\n"
        self._atomic_write(self._path, payload)

    def _resolve_path(self, path: str | Path) -> Path:
        p = Path(path)
        if ".." in p.parts:
            raise SessionPathError(f"session_path 不可包含 '..'：{path!r}")
        if p.is_absolute():
            resolved = p.resolve()
        else:
            resolved = (self._base_dir / p).resolve()
            try:
                resolved.relative_to(self._base_dir)
            except ValueError as exc:
                raise SessionPathError(
                    f"相對 session_path 必須落在 base_dir 之下：{path!r}"
                ) from exc
        return resolved

    def _read_file(
        self, path: Path
    ) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
        if not path.exists():
            return [], None
        if path.stat().st_size == 0:
            return [], None

        messages: list[dict[str, Any]] = []
        meta: dict[str, Any] | None = None
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            raise SessionCorruptError(f"無法讀取 session：{path}") from exc

        for line_no, raw in enumerate(text.splitlines(), start=1):
            line = raw.strip()
            if not line:
                continue
            try:
                obj: Any = json.loads(line)
            except json.JSONDecodeError as exc:
                raise SessionCorruptError(
                    f"第 {line_no} 行不是合法 JSON：{path}"
                ) from exc
            if not isinstance(obj, dict):
                raise SessionCorruptError(
                    f"第 {line_no} 行必須是 JSON 物件：{path}"
                )
            if obj.get("_type") == "metadata":
                meta = obj
                continue
            try:
                validate_message_row(obj)
            except SessionCorruptError as exc:
                raise SessionCorruptError(
                    f"第 {line_no} 行訊息列無效：{exc}"
                ) from exc
            messages.append(dict(obj))
        return messages, meta

    @staticmethod
    def _atomic_write(path: Path, payload: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(
            prefix=f".{path.name}.",
            suffix=".tmp",
            dir=str(path.parent),
        )
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(payload)
            tmp_path.replace(path)
        except Exception:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
            raise
