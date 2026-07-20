"""Runtime 自訂錯誤。"""

from __future__ import annotations


class RuntimeErrorBase(Exception):
    """peas-agent-runtime 錯誤基底。"""


class SessionError(RuntimeErrorBase):
    """Session 讀寫／路徑錯誤。"""


class SessionCorruptError(SessionError):
    """JSONL 損壞或訊息列缺欄位（不靜默略過）。"""


class SessionPathError(SessionError):
    """Session 路徑不合法。"""


class ContractError(RuntimeErrorBase):
    """create_agent／chat 契約不符。"""
