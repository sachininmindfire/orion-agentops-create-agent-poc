import json
from types import SimpleNamespace

import pytest

from hr_leave import foundry, ops
from hr_leave.spec import load_spec


def test_plan_definition_is_json_serializable():
    spec, instructions = load_spec()
    value = ops._definition_dict(spec, instructions)
    assert json.loads(json.dumps(value))["tools"][0]["name"] == "get_leave_balance"


def test_drift_detects_changed_version_metadata(tmp_path, monkeypatch):
    spec, instructions = load_spec()
    record = {
        "name": spec["metadata"]["name"], "version": "1", "git_sha": "a" * 40,
        "project_endpoint": "https://example.test", "definition": ops._definition_dict(spec, instructions),
    }
    path = tmp_path / "record.json"
    path.write_text(json.dumps(record), encoding="utf-8")
    class Client:
        agents = SimpleNamespace(
            get_version=lambda *_: SimpleNamespace(
                definition=ops.definition(spec, instructions), metadata={"git_sha": "b" * 40}
            ),
            get=lambda *_: SimpleNamespace(versions=SimpleNamespace(latest=SimpleNamespace(version="1"))),
        )
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass
    monkeypatch.setenv("FOUNDRY_PROJECT_ENDPOINT", record["project_endpoint"])
    monkeypatch.setattr(ops, "project", Client)
    with pytest.raises(RuntimeError, match="DRIFT"):
        ops.drift(path)


def test_agent_request_is_explicitly_version_pinned(monkeypatch):
    seen = {}
    class OpenAI:
        responses = SimpleNamespace(create=lambda **kwargs: seen.update(kwargs) or SimpleNamespace(
            status="completed", output=[SimpleNamespace(type="function_call", name="get_leave_balance")]
        ))
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass
    class Client:
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass
        def get_openai_client(self):
            return OpenAI()
    monkeypatch.setenv("FOUNDRY_AGENT_NAME", "hr-leave-assistant")
    monkeypatch.setenv("FOUNDRY_AGENT_VERSION", "42")
    monkeypatch.setattr(foundry, "project", Client)
    assert len(foundry.request_tool("question")) == 1
    assert seen["extra_body"]["agent_reference"] == {
        "name": "hr-leave-assistant", "version": "42", "type": "agent_reference"
    }
