# peas-agent-runtime

輕量執行期：Session JSONL（格式對齊 `peas-agent-core`，**不依賴** core／LangChain）與 `create_agent` 契約檢查。公開與內部皆為 role 字典。

**不含**長期記憶（見獨立套件 `peas-agent-memory`）。

## Contract

學生專案提供：

```python
def create_agent(session_path=None, host_context=None):
    ...
```

回傳物件須有：

```python
def chat(self, user_text, *, image_path=None, on_token=None) -> str:
    ...
```

預設檢查只驗 signature，不呼叫 factory、不打 LLM。

```powershell
uv run peas-agent-runtime-check main:create_agent
# vans 參考專案：
uv run peas-agent-runtime-check main_shell:create_agent
```

## Session JSONL（core-compatible）

1. 首行 metadata（`_type == "metadata"`）
2. 其後每行 `role`: `user` / `assistant` / `tool`

```python
from peas_agent_runtime import SessionStore

store = SessionStore(path)  # path=None → 純記憶體
history = store.load()  # list[dict]，含 role / content / timestamp …
# Agent 用 main.py 風格的 dict 操作歷史即可；不必帶 timestamp
history.append({"role": "user", "content": "你好"})
store.save(history)  # 寫檔時補 timestamp（已有則保留）
```

## Install（開發）

```powershell
uv add --editable ../peas-agent-runtime
```
