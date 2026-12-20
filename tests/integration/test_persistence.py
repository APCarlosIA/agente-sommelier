"""Conversations survive in PostgreSQL (FR-002 to FR-004); a failed turn resumes once (FR-015)."""

import uuid

import pytest
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.postgres import PostgresSaver
from pydantic import BaseModel

from sommelier.agent.graph import AgentGraph, build_graph, run_turn, saved_state
from sommelier.agent.schemas import RecommendationSet, Understanding
from sommelier.agent.state import AgentState, PairingRequest
from sommelier.catalog import Catalog
from sommelier.errors import ProviderError
from tests.fakes import FakeStructuredChatModel
from tests.samples import CAVA, PAIR, RIAS_BAIXAS

pytestmark = pytest.mark.integration

WHITES = RecommendationSet(recommendations=[RIAS_BAIXAS, CAVA])


def graph_with(checkpointer: PostgresSaver, *replies: BaseModel | Exception) -> AgentGraph:
    llm = FakeStructuredChatModel(structured_replies=list(replies))
    return build_graph(llm, Catalog.load(), checkpointer)


def config_for(conversation_id: uuid.UUID) -> RunnableConfig:
    return {"configurable": {"thread_id": str(conversation_id)}}


def say(text: str) -> AgentState:
    return {"messages": [HumanMessage(text)]}


def test_state_survives_a_restart_and_typed_fields_round_trip(
    checkpointer: PostgresSaver, conversation_id: uuid.UUID
) -> None:
    """A new graph object plays the role of a restarted program reading the same database."""
    config = config_for(conversation_id)
    first_run = graph_with(
        checkpointer, Understanding(intent="recommend", dish="cordero asado"), PAIR
    )
    run_turn(first_run, say("Cordero asado"), config)

    state = saved_state(graph_with(checkpointer), config)

    assert state.get("request") == PairingRequest(dish="cordero asado")
    assert state.get("recommendations") == PAIR.recommendations  # models come back as models
    assert [type(m) for m in state["messages"]] == [HumanMessage, AIMessage]


def test_white_wine_follow_up_keeps_the_dish(
    checkpointer: PostgresSaver, conversation_id: uuid.UUID
) -> None:
    """US3 scenario 1: "¿y en blanco?" keeps the dish and changes the preferences."""
    config = config_for(conversation_id)
    graph = graph_with(
        checkpointer,
        Understanding(intent="recommend", dish="cordero asado"),
        PAIR,
        Understanding(intent="recommend", preferences=["blanco"]),
        WHITES,
    )
    run_turn(graph, say("Cordero asado"), config)
    state = run_turn(graph, say("¿y en blanco?"), config)

    assert state.get("request") == PairingRequest(dish="cordero asado", preferences=["blanco"])
    assert state.get("recommendations") == WHITES.recommendations


def test_two_conversations_do_not_share_context(checkpointer: PostgresSaver) -> None:
    """FR-004: each thread_id has its own state."""
    lamb, paella = uuid.uuid4(), uuid.uuid4()
    graph = graph_with(
        checkpointer,
        Understanding(intent="recommend", preferences=["tinto"]),
        Understanding(intent="recommend", preferences=["blanco"]),
    )
    try:
        run_turn(graph, say("Me gustan los tintos"), config_for(lamb))
        state = run_turn(graph, say("Me gustan los blancos"), config_for(paella))
        assert state.get("request") == PairingRequest(preferences=["blanco"])
        assert len(state["messages"]) == 2  # no messages from the other conversation
    finally:
        for thread in (lamb, paella):
            checkpointer.delete_thread(str(thread))


def test_retry_after_provider_error_answers_the_pending_message_once(
    checkpointer: PostgresSaver, conversation_id: uuid.UUID
) -> None:
    """FR-015: /reintentar resumes from the checkpoint; the user's message is not duplicated."""
    config = config_for(conversation_id)
    graph = graph_with(
        checkpointer,
        ProviderError("rate limit"),
        Understanding(intent="recommend", dish="cordero asado"),
        PAIR,
    )
    with pytest.raises(ProviderError):
        run_turn(graph, say("Cordero asado"), config)

    state = run_turn(graph, None, config)

    assert [type(m) for m in state["messages"]] == [HumanMessage, AIMessage]
    assert state.get("recommendations") == PAIR.recommendations


def test_state_types_are_registered_with_the_serializer(
    checkpointer: PostgresSaver, conversation_id: uuid.UUID, caplog: pytest.LogCaptureFixture
) -> None:
    """Unregistered types are deprecated in checkpoints and will be blocked by LangGraph."""
    config = config_for(conversation_id)
    graph = graph_with(checkpointer, Understanding(intent="recommend", dish="cordero asado"), PAIR)
    run_turn(graph, say("Cordero asado"), config)

    saved_state(graph_with(checkpointer), config)

    assert "unregistered type" not in caplog.text
