"""US3 evals against the real LLM: follow-up turns use the conversation's context (SC-005).

Resuming after a restart is covered by tests/integration/test_persistence.py: the LLM receives
the same state either way, so here we measure how it uses that context.
"""

import json
from pathlib import Path
from typing import Any

from evals.support import RunConversation, compare_with_baseline, has_preference
from sommelier.agent.state import AgentState, PairingRequest

SUITE = "memory"
CASES: list[dict[str, Any]] = json.loads(
    (Path(__file__).parent / "datasets" / "memory.json").read_text(encoding="utf-8")
)


def case_failure(case: dict[str, Any], state: AgentState) -> str | None:
    """Why the final turn ignored the context, or None if it used it."""
    request = state.get("request", PairingRequest())
    if not state.get("recommendations"):
        return f"no recommendation: {str(state['messages'][-1].content)[:120]!r}"
    if case["dish_contains"] not in (request.dish or "").lower():
        return f"dish lost: {request.dish!r}"
    if not has_preference(request, case["preference_contains"]):
        return f"new preference not applied: {request.preferences}"
    return None


def test_follow_ups_use_the_context(run_conversation: RunConversation) -> None:
    """SC-005: 100% of follow-up turns keep the dish and apply the new constraint."""
    failures = {
        case["id"]: problem
        for case in CASES
        if (problem := case_failure(case, run_conversation(case["turns"])))
    }
    compare_with_baseline(SUITE, {"sc005_uses_context": 1 - len(failures) / len(CASES)})
    assert not failures, "\n".join(f"{case_id}: {problem}" for case_id, problem in failures.items())
