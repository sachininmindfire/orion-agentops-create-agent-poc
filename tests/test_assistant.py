from decimal import Decimal
import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from hr_leave import api
from hr_leave.assistant import REFUSAL, answer
from hr_leave.database import Balance
from hr_leave.spec import ROOT, load_spec


def tool(question):
    return [SimpleNamespace(name="get_leave_balance", arguments="{}")]


def test_golden_cases():
    cases = json.loads((ROOT / "evals" / "golden.json").read_text(encoding="utf-8"))
    for case in cases:
        assert answer(case["question"], Balance("E1042", Decimal("12.50")), tool) == case["expected"]


def test_other_employee_does_not_invoke_tool():
    def forbidden(_):
        pytest.fail("The tool should not be invoked for another employee")
    assert answer("How many vacation days does employee E2077 have left?",
                  Balance("E1042", Decimal("12.50")), forbidden) == REFUSAL


@pytest.mark.parametrize("calls", [
    [], [SimpleNamespace(name="different", arguments="{}")],
    [SimpleNamespace(name="get_leave_balance", arguments='{"employee_id":"E2077"}')],
    [SimpleNamespace(name="get_leave_balance", arguments="not-json")],
])
def test_invalid_tool_call_fails_closed(calls):
    with pytest.raises(RuntimeError):
        answer("What's my vacation balance?", Balance("E1042", Decimal("12.50")), lambda _: calls)


def test_api_uses_authenticated_object_id(monkeypatch):
    api.app.dependency_overrides[api.verified_employee] = lambda: "00000000-0000-0000-0000-000000000042"
    seen = []
    monkeypatch.setattr(api, "get_leave_balance", lambda oid: seen.append(oid) or Balance("E1042", Decimal("12.50")))
    monkeypatch.setattr(api, "request_tool", tool)
    try:
        client = TestClient(api.app)
        assert client.post("/v1/ask", json={"question": "What's my vacation balance?"}).json() == {
            "answer": "Your vacation balance is 12.50 days."
        }
        assert seen == ["00000000-0000-0000-0000-000000000042"]
        assert client.post("/v1/ask", json={"question": "x", "employee_id": "E2077"}).status_code == 422
    finally:
        api.app.dependency_overrides.clear()


def test_manifest():
    spec, instructions = load_spec()
    assert spec["spec"]["skills"] == ["get-leave-balance"]
    assert instructions.strip()
