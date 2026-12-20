"""Node `ask_missing`: a fixed question for the dish, no LLM call, no recommendations (FR-006)."""

from langchain_core.messages import AIMessage, HumanMessage

from sommelier.agent.nodes import ASK_DISH, ask_missing
from sommelier.agent.state import AgentState, PairingRequest


def test_asks_for_the_dish_without_recommending() -> None:
    state: AgentState = {"messages": [HumanMessage("mensaje")], "request": PairingRequest()}
    update = ask_missing(state)
    assert update["messages"] == [AIMessage(content=ASK_DISH)]
    assert update["recommendations"] == []
