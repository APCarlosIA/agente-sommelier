"""US4: questions, foreign wine and off-topic messages go to `answer` (FR-012, FR-013, FR-018)."""

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from sommelier.agent.nodes import answer, route_by_intent
from sommelier.agent.prompts import ANSWER_PROMPT
from sommelier.agent.schemas import Intent
from sommelier.agent.state import AgentState, PairingRequest
from sommelier.catalog import Catalog
from sommelier.errors import InvalidOutputError, ProviderError
from tests.fakes import FakeStructuredChatModel

QUESTION = "¿Qué diferencia hay entre crianza y reserva en Rioja?"


@pytest.fixture(scope="module")
def catalog() -> Catalog:
    return Catalog.load()


def state_with(intent: Intent, request: PairingRequest | None = None) -> AgentState:
    return {
        "messages": [HumanMessage(QUESTION)],
        "request": request or PairingRequest(),
        "intent": intent,
    }


@pytest.mark.parametrize("intent", ["question", "foreign_wine", "off_topic"])
def test_non_recommend_intents_go_to_answer(intent: Intent) -> None:
    assert route_by_intent(state_with(intent)) == "answer"


def test_a_known_dish_does_not_turn_a_question_into_a_recommendation() -> None:
    assert route_by_intent(state_with("question", PairingRequest(dish="paella"))) == "answer"


def test_answer_replies_with_the_model_text_and_no_recommendations(catalog: Catalog) -> None:
    llm = FakeStructuredChatModel(text_replies=["  El reserva pasa más tiempo en barrica.  "])

    update = answer(state_with("question"), llm=llm, catalog=catalog)

    assert update["messages"] == [AIMessage(content="El reserva pasa más tiempo en barrica.")]
    assert update["recommendations"] == []


def test_answer_sends_the_fixed_prompt_and_the_user_text_only_as_a_human_message(
    catalog: Catalog,
) -> None:
    llm = FakeStructuredChatModel(text_replies=["Respuesta"])

    answer(state_with("foreign_wine"), llm=llm, catalog=catalog)

    system, *rest = llm.calls[0]
    assert isinstance(system, SystemMessage)
    assert system.content == ANSWER_PROMPT
    assert QUESTION not in str(system.content)  # prompt-injection defence
    assert rest == [HumanMessage(QUESTION)]


def test_provider_failure_raises_provider_error(catalog: Catalog) -> None:
    llm = FakeStructuredChatModel(text_replies=[ProviderError("provider down")])
    with pytest.raises(ProviderError):
        answer(state_with("question"), llm=llm, catalog=catalog)


def test_empty_answer_is_an_invalid_output(catalog: Catalog) -> None:
    llm = FakeStructuredChatModel(text_replies=["   "])
    with pytest.raises(InvalidOutputError):
        answer(state_with("question"), llm=llm, catalog=catalog)


def test_answer_gives_the_model_the_catalog_synonyms_of_the_grapes_mentioned(
    catalog: Catalog,
) -> None:
    llm = FakeStructuredChatModel(text_replies=["Respuesta"])
    state: AgentState = {"messages": [HumanMessage("¿Qué otros nombres tiene la Tempranillo?")]}

    answer(state, llm=llm, catalog=catalog)

    system = str(llm.calls[0][0].content)
    assert system.startswith(ANSWER_PROMPT)
    assert "Tempranillo: Tinto Fino, Tinta del País" in system


def test_a_follow_up_still_gets_the_verified_facts_with_their_source(catalog: Catalog) -> None:
    llm = FakeStructuredChatModel(text_replies=["Respuesta"])
    state: AgentState = {
        "messages": [HumanMessage("El cava"), AIMessage("..."), HumanMessage("¿Y el reserva?")]
    }

    answer(state, llm=llm, catalog=catalog)

    system = str(llm.calls[0][0].content)
    assert "18 meses" in system
    assert "Pliego de condiciones de la DOP Cava" in system
