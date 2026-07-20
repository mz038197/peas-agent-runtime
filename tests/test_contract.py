from __future__ import annotations

from pathlib import Path

from peas_agent_runtime.contract import check_agent_factory


def test_check_factory_signature_ok(tmp_path: Path) -> None:
    (tmp_path / "main.py").write_text(
        '''
class StudentAgent:
    def chat(self, user_text, *, image_path=None, on_token=None):
        return user_text

def create_agent(session_path=None, host_context=None) -> StudentAgent:
    return StudentAgent()
''',
        encoding="utf-8",
    )
    result = check_agent_factory("main:create_agent", project_root=tmp_path)
    assert result.ok
    hard = [m for m in result.messages if not m.startswith("提示：")]
    assert hard == []


def test_check_missing_host_context(tmp_path: Path) -> None:
    (tmp_path / "main.py").write_text(
        '''
def create_agent(session_path=None):
    return object()
''',
        encoding="utf-8",
    )
    result = check_agent_factory("main:create_agent", project_root=tmp_path)
    assert not result.ok
    assert any("host_context" in m for m in result.messages)


def test_check_missing_factory(tmp_path: Path) -> None:
    (tmp_path / "main.py").write_text("x = 1\n", encoding="utf-8")
    result = check_agent_factory("main:create_agent", project_root=tmp_path)
    assert not result.ok
    assert any("create_agent" in m for m in result.messages)


def test_invoke_checks_chat(tmp_path: Path) -> None:
    (tmp_path / "main.py").write_text(
        '''
class StudentAgent:
    def chat(self, user_text, *, image_path=None, on_token=None):
        return "ok"

def create_agent(session_path=None, host_context=None):
    return StudentAgent()
''',
        encoding="utf-8",
    )
    result = check_agent_factory(
        "main:create_agent",
        invoke=True,
        project_root=tmp_path,
    )
    assert result.ok
