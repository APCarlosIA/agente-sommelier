"""Node `understand`: classification and merge of the pairing request (FR-002, FR-005)."""

import pytest
from langchain_core.exceptions import OutputParserException
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel

from sommelier.agent.nodes import understand
from sommelier.agent.schemas import Understanding
from sommelier.agent.state import AgentState, PairingRequest
from sommelier.errors import ProviderError
from tests.fakes import FakeStructuredChatModel


def run_understand(
    reply: BaseModel | Exception, request: PairingRequest | None = None
) -> tuple[dict[str, object], FakeStructuredChatModel]:
    llm = FakeStructuredChatModel(structured_replies=[reply])
    state: AgentState = {"messages": [HumanMessage("mensaje del usuario")]}
    if request is not None:
        state["request"] = request
    return understand(state, llm=llm), llm


def test_new_data_fills_an_empty_request() -> None:
    update, _ = run_understand(
        Understanding(intent="recommend", dish="cordero asado", preferences=["tinto"])
    )
    assert update == {
        "request": PairingRequest(dish="cordero asado", preferences=["tinto"]),
        "intent": "recommend",
    }


def test_data_not_mentioned_keeps_previous_values() -> None:
    previous = PairingRequest(dish="cordero asado", preferences=["poca madera"])
    update, _ = run_understand(Understanding(intent="recommend"), previous)
    assert update["request"] == previous


def test_new_preferences_replace_previous_ones() -> None:
    previous = PairingRequest(dish="paella", preferences=["tinto"])
    update, _ = run_understand(Understanding(intent="recommend", preferences=["blanco"]), previous)
    assert update["request"] == PairingRequest(dish="paella", preferences=["blanco"])


def test_known_request_goes_in_system_prompt_and_user_text_stays_separate() -> None:
    _, llm = run_understand(Understanding(intent="question"), PairingRequest(dish="paella"))
    system, user = llm.calls[0]
    assert isinstance(system, SystemMessage)
    assert "paella" in str(system.content)
    assert user == HumanMessage("mensaje del usuario")


def test_provider_failure_becomes_provider_error() -> None:
    with pytest.raises(ProviderError):
        run_understand(OutputParserException("not valid JSON"))


def test_unexpected_structure_becomes_provider_error() -> None:
    with pytest.raises(ProviderError):
        run_understand(PairingRequest())
