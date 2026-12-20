"""The compiled graph runs a full turn and keeps the conversation per thread_id."""

from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import InMemorySaver

from sommelier.agent.graph import build_graph, run_turn
from sommelier.agent.nodes import ASK_DISH
from sommelier.agent.schemas import Understanding
from sommelier.agent.state import PairingRequest
from sommelier.catalog import Catalog
from tests.fakes import FakeStructuredChatModel
from tests.samples import PAIR


def test_one_turn_goes_through_understand_and_recommend() -> None:
    llm = FakeStructuredChatModel(
        structured_replies=[Understanding(intent="recommend", dish="cordero asado"), PAIR]
    )
    graph = build_graph(llm, Catalog.load(), InMemorySaver())
    config: RunnableConfig = {"configurable": {"thread_id": "test-thread"}}

    state = run_turn(graph, {"messages": [HumanMessage("Cordero asado")]}, config)

    assert state.get("recommendations") == PAIR.recommendations
    assert isinstance(state["messages"][-1], AIMessage)
    assert len(state["messages"]) == 2  # the user's message plus the agent's reply


def test_a_question_goes_through_understand_and_answer() -> None:
    """US4: a general question gets a text answer, never recommendations."""
    llm = FakeStructuredChatModel(
        structured_replies=[Understanding(intent="question")],
        text_replies=["El reserva pasa más tiempo en barrica y en botella."],
    )
    graph = build_graph(llm, Catalog.load(), InMemorySaver())
    config: RunnableConfig = {"configurable": {"thread_id": "us4-thread"}}

    state = run_turn(graph, {"messages": [HumanMessage("¿Crianza o reserva?")]}, config)

    assert state["messages"][-1].content == "El reserva pasa más tiempo en barrica y en botella."
    assert state.get("recommendations") == []
    assert len(llm.calls) == 2  # understand + answer


def test_missing_dish_is_asked_and_preferences_are_kept_for_the_next_turn() -> None:
    """US2 scenario 2: the second turn gives the dish and keeps the first turn's preferences."""
    llm = FakeStructuredChatModel(
        structured_replies=[
            Understanding(intent="recommend", preferences=["blanco"]),  # turn 1: no dish
            Understanding(intent="recommend", dish="pulpo a la gallega"),  # turn 2: dish only
            PAIR,
        ]
    )
    graph = build_graph(llm, Catalog.load(), InMemorySaver())
    config: RunnableConfig = {"configurable": {"thread_id": "us2-thread"}}

    first = run_turn(graph, {"messages": [HumanMessage("Me gustan los blancos")]}, config)
    second = run_turn(graph, {"messages": [HumanMessage("Pulpo a la gallega")]}, config)

    assert first["messages"][-1].content == ASK_DISH
    assert first.get("recommendations") == []
    assert second.get("recommendations") == PAIR.recommendations
    assert second.get("request") == PairingRequest(
        dish="pulpo a la gallega", preferences=["blanco"]
    )
