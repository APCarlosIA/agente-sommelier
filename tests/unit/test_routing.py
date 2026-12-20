"""Routing after `understand`: never recommend without a dish (FR-006)."""

from langchain_core.messages import HumanMessage

from sommelier.agent.nodes import route_by_intent
from sommelier.agent.state import AgentState, PairingRequest


def state_with(request: PairingRequest) -> AgentState:
    return {"messages": [HumanMessage("mensaje")], "request": request, "intent": "recommend"}


def test_missing_dish_goes_to_ask_missing() -> None:
    assert route_by_intent(state_with(PairingRequest(preferences=["blanco"]))) == "ask_missing"


def test_dish_is_enough_to_recommend() -> None:
    assert route_by_intent(state_with(PairingRequest(dish="paella"))) == "recommend"
