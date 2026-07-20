"""create_agent／chat 契約檢查（預設不 invoke、不需 API key）。"""

from __future__ import annotations

import argparse
import contextlib
import importlib
import inspect
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from peas_agent_runtime.errors import ContractError


@dataclass(frozen=True)
class ContractCheckResult:
    factory_ref: str
    factory_name: str
    ok: bool
    messages: tuple[str, ...]


def _parse_factory_ref(factory_ref: str) -> tuple[str, str]:
    if ":" not in factory_ref:
        raise ContractError(
            f"factory 格式應為 module:callable，例如 main:create_agent，收到：{factory_ref!r}"
        )
    module_name, attr = factory_ref.split(":", 1)
    if not module_name or not attr:
        raise ContractError(f"factory 格式無效：{factory_ref!r}")
    return module_name, attr


def _accepts_keyword(sig: inspect.Signature, name: str) -> bool:
    if name in sig.parameters:
        return True
    return any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values())


def _load_factory(factory_ref: str) -> Callable[..., Any]:
    module_name, attr = _parse_factory_ref(factory_ref)
    # 教學／Installer 常改 main.py 後立刻重跑檢查；丟掉快取再 import
    sys.modules.pop(module_name, None)
    try:
        module = importlib.import_module(module_name)
    except Exception as exc:
        raise ContractError(f"無法 import {module_name!r}：{exc}") from exc
    factory = getattr(module, attr, None)
    if factory is None or not callable(factory):
        raise ContractError(
            f"{module_name!r} 找不到 callable `{attr}`（需要 create_agent）"
        )
    return factory


def _check_factory_signature(factory: Callable[..., Any]) -> list[str]:
    errors: list[str] = []
    sig = inspect.signature(factory)
    for name in ("session_path", "host_context"):
        if not _accepts_keyword(sig, name):
            errors.append(
                f"create_agent 必須接受 keyword `{name}`（可預設 None）"
            )
    return errors


def _check_chat_signature(chat: Callable[..., Any]) -> list[str]:
    errors: list[str] = []
    sig = inspect.signature(chat)
    params = list(sig.parameters.values())
    # 允許 self + user_text
    positional = [
        p
        for p in params
        if p.kind
        in (
            inspect.Parameter.POSITIONAL_ONLY,
            inspect.Parameter.POSITIONAL_OR_KEYWORD,
        )
        and p.name != "self"
    ]
    if not positional or positional[0].name != "user_text":
        if "user_text" not in sig.parameters:
            errors.append("chat 必須有參數 user_text")
    for name in ("image_path", "on_token"):
        if not _accepts_keyword(sig, name):
            errors.append(f"chat 應相容 keyword `{name}`")
    return errors


def _find_chat_on_annotations(factory: Callable[..., Any]) -> Callable[..., Any] | None:
    hints = getattr(factory, "__annotations__", {}) or {}
    ret = hints.get("return")
    if ret is None:
        return None
    if isinstance(ret, type):
        chat = getattr(ret, "chat", None)
        return chat if callable(chat) else None
    return None


def check_agent_factory(
    factory_ref: str = "main:create_agent",
    *,
    invoke: bool = False,
    project_root: str | Path | None = None,
) -> ContractCheckResult:
    """
    預設：只做 import + signature，不呼叫 create_agent／chat。
    invoke=True：才實例化 factory（可能需要 API key）。
    """
    messages: list[str] = []
    root = Path(project_root).resolve() if project_root else Path.cwd()
    root_text = str(root)
    inserted = False
    if root_text not in sys.path:
        sys.path.insert(0, root_text)
        inserted = True

    try:
        factory = _load_factory(factory_ref)
        messages.extend(_check_factory_signature(factory))

        chat_fn = _find_chat_on_annotations(factory)
        if chat_fn is not None:
            messages.extend(_check_chat_signature(chat_fn))
        else:
            messages.append(
                "提示：無法從回傳型別註解找到 chat；"
                "預設模式不呼叫 create_agent()。"
                "若要以 invoke=True 深檢，請備妥環境／fake LLM。"
            )

        if invoke:
            agent = factory(session_path=None, host_context=None)
            chat = getattr(agent, "chat", None)
            if chat is None or not callable(chat):
                messages.append("create_agent() 回傳物件缺少 callable chat")
            else:
                messages.extend(_check_chat_signature(chat))

        # 「提示」不算失敗
        hard = [m for m in messages if not m.startswith("提示：")]
        ok = not hard
        return ContractCheckResult(
            factory_ref=factory_ref,
            factory_name=factory_ref,
            ok=ok,
            messages=tuple(messages),
        )
    except ContractError as exc:
        return ContractCheckResult(
            factory_ref=factory_ref,
            factory_name=factory_ref,
            ok=False,
            messages=(str(exc),),
        )
    finally:
        if inserted:
            with contextlib.suppress(ValueError):
                sys.path.remove(root_text)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="檢查 create_agent 契約（預設不呼叫 factory）"
    )
    parser.add_argument(
        "factory",
        nargs="?",
        default="main:create_agent",
        help="module:callable（預設 main:create_agent）",
    )
    parser.add_argument(
        "--invoke",
        action="store_true",
        help="實例化 factory（可能需要 API key）",
    )
    parser.add_argument(
        "--project-root",
        type=Path,
        default=None,
        help="專案根目錄（預設 cwd）",
    )
    args = parser.parse_args(argv)
    result = check_agent_factory(
        args.factory,
        invoke=args.invoke,
        project_root=args.project_root,
    )
    for msg in result.messages:
        print(msg)
    if result.ok:
        print(f"OK: {result.factory_ref}")
        raise SystemExit(0)
    print(f"FAIL: {result.factory_ref}")
    raise SystemExit(1)


if __name__ == "__main__":
    main()
