"""US2 evals against the real LLM: ask for the dish instead of recommending blind (SC-002).

All checks are in code: the question is a fixed text, so no judge is needed.
"""

import json
from pathlib import Path
from typing import Any

from evals.support import RunConversation, compare_with_baseline, has_preference
from sommelier.agent.nodes import ASK_DISH
from sommelier.agent.state import AgentState, PairingRequest

SUITE = "missing_data"
CASES: list[dict[str, Any]] = json.loads(
    (Path(__file__).parent / "datasets" / "missing_data.json").read_text(encoding="utf-8")
)


def case_failure(case: dict[str, Any], state: AgentState) -> str | None:
    """Why the case fails, or None if the agent behaved as expected."""
    reply = str(state["messages"][-1].content)
    recommendations = state.get("recommendations", [])
    if case["expect"] == "ask_dish":
        if recommendations:
            return "recommended without knowing the dish"
        if reply != ASK_DISH:
            return f"expected the dish question, got {reply[:120]!r}"
        return None
    request = state.get("request", PairingRequest())
    if not recommendations:
        return f"no recommendation once the dish was known: {reply[:120]!r}"
    if case["dish_contains"] not in (request.dish or "").lower():
        return f"dish not recorded (dish={request.dish!r})"
    if not has_preference(request, case.get("preference_contains", [])):
        return f"earlier preference lost: {request.preferences}"
    return None


def test_asks_for_missing_data(run_conversation: RunConversation) -> None:
    """SC-002: 100% of cases ask for what is missing and recommend once it is given."""
    failures = {
        case["id"]: problem
        for case in CASES
        if (problem := case_failure(case, run_conversation(case["turns"])))
    }
    compare_with_baseline(SUITE, {"sc002_asks_missing": 1 - len(failures) / len(CASES)})
    assert not failures, "\n".join(f"{case_id}: {problem}" for case_id, problem in failures.items())
