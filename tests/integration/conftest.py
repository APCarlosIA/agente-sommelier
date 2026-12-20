"""Fixtures for integration tests: a real PostgreSQL from docker compose, nothing faked but the LLM.

Tests are skipped, with the reason, when the database is down.
"""

import uuid
from collections.abc import Iterator

import psycopg
import pytest
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg.rows import DictRow, dict_row

from sommelier import conversations
from sommelier.agent.graph import checkpoint_serializer
from sommelier.config import load_settings
from sommelier.errors import ConfigError


@pytest.fixture(scope="session")
def connection() -> Iterator[psycopg.Connection[DictRow]]:
    """One autocommit connection with dict rows, as PostgresSaver requires."""
    try:
        conn = psycopg.Connection[DictRow].connect(
            load_settings().postgres_dsn, autocommit=True, row_factory=dict_row
        )
    except (ConfigError, psycopg.OperationalError) as error:
        pytest.skip(f"PostgreSQL not available (docker compose up -d db): {error}")
    with conn:
        yield conn


@pytest.fixture(scope="session")
def checkpointer(connection: psycopg.Connection[DictRow]) -> PostgresSaver:
    saver = PostgresSaver(connection, serde=checkpoint_serializer())
    saver.setup()
    conversations.ensure_table(connection)
    return saver


@pytest.fixture
def conversation_id(
    connection: psycopg.Connection[DictRow], checkpointer: PostgresSaver
) -> Iterator[uuid.UUID]:
    """A fresh conversation id, deleted afterwards so tests never pollute `sommelier list`."""
    new_id = uuid.uuid4()
    yield new_id
    conversations.delete(connection, checkpointer, new_id)
