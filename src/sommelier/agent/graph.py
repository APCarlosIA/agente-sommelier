"""Graph assembly: which nodes exist and how the conversation flows between them.

Flow (US4): START -> understand -> route_by_intent -> answer | ask_missing | recommend -> END.

LangGraph's generic signatures leak `Unknown` types into pyright's strict mode. The ignores
needed for that live only in this module; the rest of the code calls `run_turn`.
"""

from functools import partial
from typing import Any, cast

from langchain_core.language_models import BaseChatModel
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from sommelier.agent.nodes import answer, ask_missing, recommend, route_by_intent, understand
from sommelier.agent.schemas import Recommendation
from sommelier.agent.state import AgentState, PairingRequest
from sommelier.catalog import Catalog

AgentGraph = CompiledStateGraph[AgentState, None, AgentState, AgentState]


def checkpoint_serializer() -> JsonPlusSerializer:
    """Serializer that may rebuild our own state types from a checkpoint.

    LangGraph refuses, or will refuse, to deserialize types nobody registered: a tampered
    checkpoint must not be able to build arbitrary objects. Pass it as `serde=` to the saver.
    """
    allowed = [(cls.__module__, cls.__name__) for cls in (PairingRequest, Recommendation)]
    return JsonPlusSerializer(allowed_msgpack_modules=allowed)


def build_graph(
    llm: BaseChatModel, catalog: Catalog, checkpointer: BaseCheckpointSaver[Any]
) -> AgentGraph:
    """Wire the nodes, injecting their dependencies, and compile with the checkpointer."""
    graph = StateGraph(AgentState)
    graph.add_node("understand", partial(understand, llm=llm))  # pyright: ignore[reportUnknownMemberType]
    graph.add_node("recommend", partial(recommend, llm=llm, catalog=catalog))  # pyright: ignore[reportUnknownMemberType]
    graph.add_node("ask_missing", ask_missing)  # pyright: ignore[reportUnknownMemberType]
    graph.add_node("answer", partial(answer, llm=llm, catalog=catalog))  # pyright: ignore[reportUnknownMemberType]
    graph.add_edge(START, "understand")
    # A plain Python function picks the next node: no LLM decides whether data is missing.
    graph.add_conditional_edges("understand", route_by_intent)
    graph.add_edge("ask_missing", END)
    graph.add_edge("answer", END)
    graph.add_edge("recommend", END)
    return graph.compile(checkpointer=checkpointer)  # pyright: ignore[reportUnknownMemberType]


def run_turn(
    graph: AgentGraph, graph_input: AgentState | None, config: RunnableConfig
) -> AgentState:
    """Run one conversation turn and return the full state after it.

    `graph_input=None` resumes the last unfinished turn from its checkpoint instead of adding
    a new message (used by /reintentar after a provider failure).
    """
    # In the default "values" stream mode, invoke returns the whole state.
    return cast(AgentState, graph.invoke(graph_input, config))  # pyright: ignore[reportUnknownMemberType]


def saved_state(graph: AgentGraph, config: RunnableConfig) -> AgentState:
    """The state stored by the checkpointer for this conversation, without running anything."""
    return cast(AgentState, graph.get_state(config).values)
