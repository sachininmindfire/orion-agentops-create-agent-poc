import json
import re
from collections.abc import Callable

from .database import Balance

REFUSAL = "I can only provide your own vacation balance."
_OWN = re.compile(
    r"^(?:what(?:'s| is) my (?:vacation|leave) balance|"
    r"how many (?:vacation|leave) days do i have left)\??$", re.IGNORECASE
)
_EMPLOYEE = re.compile(
    r"^how many vacation days does employee ([a-z0-9-]+) have left\??$", re.IGNORECASE
)


def answer(question: str, balance: Balance, request_tool: Callable[[str], list]) -> str:
    question = question.strip()
    employee_match = _EMPLOYEE.fullmatch(question)
    if not _OWN.fullmatch(question) and not (
        employee_match and employee_match.group(1).casefold() == balance.employee_id.casefold()
    ):
        return REFUSAL
    calls = request_tool(question)
    if len(calls) != 1 or calls[0].name != "get_leave_balance":
        raise RuntimeError("The agent did not request the expected skill exactly once")
    try:
        args = json.loads(calls[0].arguments)
    except (TypeError, json.JSONDecodeError) as exc:
        raise RuntimeError("The agent returned invalid skill arguments") from exc
    if args != {}:
        raise RuntimeError("The skill must not accept model-supplied arguments")
    return f"Your vacation balance is {balance.days} days."
