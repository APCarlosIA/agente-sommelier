"""Index of conversations behind `sommelier list` and `delete` (data-model.md, section 8).

LangGraph's checkpoint tables are internal and store serialized state, so listing reads this
small table instead; its id is the checkpointer's thread_id.
"""

import uuid
from datetime import datetime
from typing import Any

import psycopg
from langgraph.checkpoint.base import BaseCheckpointSaver
from psycopg import sql
from psycopg.rows import class_row
from pydantic import BaseModel

PREVIEW_LENGTH = 80

# Values go into SQL through psycopg.sql, never f-strings: psycopg only accepts literal query
# text or composed queries, which is its guard against SQL injection.
_SCHEMA = sql.SQL("""
CREATE TABLE IF NOT EXISTS conversations (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    preview text NOT NULL CHECK (char_length(preview) <= {length})
)
""").format(length=sql.Literal(PREVIEW_LENGTH))


class ConversationSummary(BaseModel):
    """One row of `sommelier list`."""

    id: uuid.UUID
    created_at: datetime
    updated_at: datetime
    preview: str


def ensure_table(conn: psycopg.Connection[Any]) -> None:
    conn.execute(_SCHEMA)


def touch(conn: psycopg.Connection[Any], conversation_id: uuid.UUID, message: str) -> None:
    """Create the row with `message` as preview, or only refresh its last activity."""
    conn.execute(
        "INSERT INTO conversations (id, preview) VALUES (%s, %s) "
        "ON CONFLICT (id) DO UPDATE SET updated_at = now()",
        (conversation_id, message[:PREVIEW_LENGTH]),
    )


def list_recent(conn: psycopg.Connection[Any]) -> list[ConversationSummary]:
    """All conversations, most recent activity first."""
    with conn.cursor(row_factory=class_row(ConversationSummary)) as cursor:
        cursor.execute(
            "SELECT id, created_at, updated_at, preview FROM conversations ORDER BY updated_at DESC"
        )
        return cursor.fetchall()


def exists(conn: psycopg.Connection[Any], conversation_id: uuid.UUID) -> bool:
    row = conn.execute("SELECT 1 FROM conversations WHERE id = %s", (conversation_id,)).fetchone()
    return row is not None


def delete(
    conn: psycopg.Connection[Any],
    checkpointer: BaseCheckpointSaver[Any],
    conversation_id: uuid.UUID,
) -> bool:
    """Delete the conversation for good: its checkpoints and its row (FR-019).

    Returns False when there was no such conversation.
    """
    checkpointer.delete_thread(str(conversation_id))
    cursor = conn.execute("DELETE FROM conversations WHERE id = %s", (conversation_id,))
    return cursor.rowcount == 1
