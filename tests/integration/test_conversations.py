"""Conversation index used by `sommelier list` and `delete` (FR-016, FR-019, data-model.md §8)."""

import uuid

import psycopg
import pytest
from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg.rows import DictRow

from sommelier import conversations
from sommelier.agent.graph import build_graph, run_turn
from sommelier.agent.schemas import Understanding
from sommelier.catalog import Catalog
from tests.fakes import FakeStructuredChatModel

pytestmark = pytest.mark.integration


def summary_of(
    connection: psycopg.Connection[DictRow], conversation_id: uuid.UUID
) -> conversations.ConversationSummary:
    return next(c for c in conversations.list_recent(connection) if c.id == conversation_id)


def test_touch_creates_the_row_and_later_only_updates_activity(
    connection: psycopg.Connection[DictRow], conversation_id: uuid.UUID
) -> None:
    conversations.touch(connection, conversation_id, "Voy a cenar cordero asado")
    created = summary_of(connection, conversation_id)
    conversations.touch(connection, conversation_id, "¿y algo más barato?")
    updated = summary_of(connection, conversation_id)

    assert created.preview == "Voy a cenar cordero asado"
    assert updated.preview == created.preview  # the preview is the first message
    assert updated.updated_at >= created.updated_at


def test_preview_is_truncated(
    connection: psycopg.Connection[DictRow], conversation_id: uuid.UUID
) -> None:
    conversations.touch(connection, conversation_id, "x" * 200)
    assert len(summary_of(connection, conversation_id).preview) == conversations.PREVIEW_LENGTH


def test_list_is_ordered_by_last_activity(
    connection: psycopg.Connection[DictRow], checkpointer: PostgresSaver
) -> None:
    older, newer = uuid.uuid4(), uuid.uuid4()
    try:
        conversations.touch(connection, older, "primera")
        conversations.touch(connection, newer, "segunda")
        conversations.touch(connection, older, "vuelvo a la primera")
        ids = [c.id for c in conversations.list_recent(connection) if c.id in (older, newer)]
        assert ids == [older, newer]
    finally:
        for conversation in (older, newer):
            conversations.delete(connection, checkpointer, conversation)


def test_delete_removes_the_row_and_the_checkpoints(
    connection: psycopg.Connection[DictRow],
    checkpointer: PostgresSaver,
    conversation_id: uuid.UUID,
) -> None:
    config: RunnableConfig = {"configurable": {"thread_id": str(conversation_id)}}
    llm = FakeStructuredChatModel(structured_replies=[Understanding(intent="recommend")])
    graph = build_graph(llm, Catalog.load(), checkpointer)
    run_turn(graph, {"messages": [HumanMessage("Recomiéndame un vino")]}, config)
    conversations.touch(connection, conversation_id, "Recomiéndame un vino")

    assert conversations.delete(connection, checkpointer, conversation_id) is True

    assert not conversations.exists(connection, conversation_id)
    assert checkpointer.get_tuple(config) is None
    assert conversations.delete(connection, checkpointer, conversation_id) is False
