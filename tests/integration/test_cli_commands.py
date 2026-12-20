"""`sommelier list`, `delete` and `chat --resume` against the real database (contracts/cli.md)."""

import uuid

import psycopg
import pytest
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg.rows import DictRow

from sommelier import conversations
from sommelier.cli import EXIT_OK, EXIT_USER_ERROR, main

pytestmark = pytest.mark.integration


def test_list_shows_a_recorded_conversation(
    connection: psycopg.Connection[DictRow],
    conversation_id: uuid.UUID,
    capsys: pytest.CaptureFixture[str],
) -> None:
    conversations.touch(connection, conversation_id, "Voy a cenar cordero asado")
    assert main(["list"]) == EXIT_OK
    assert f"{conversation_id}" in capsys.readouterr().out


def test_delete_with_yes_removes_the_conversation(
    connection: psycopg.Connection[DictRow],
    checkpointer: PostgresSaver,
    conversation_id: uuid.UUID,
    capsys: pytest.CaptureFixture[str],
) -> None:
    conversations.touch(connection, conversation_id, "Paella")
    assert main(["delete", str(conversation_id), "--yes"]) == EXIT_OK
    assert f"Conversación {conversation_id} borrada." in capsys.readouterr().out
    assert not conversations.exists(connection, conversation_id)


def test_delete_asks_and_cancels_unless_the_answer_is_s(
    connection: psycopg.Connection[DictRow],
    conversation_id: uuid.UUID,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    conversations.touch(connection, conversation_id, "Paella")
    monkeypatch.setattr("builtins.input", lambda prompt="": "n")
    assert main(["delete", str(conversation_id)]) == EXIT_OK
    assert "Cancelado." in capsys.readouterr().out
    assert conversations.exists(connection, conversation_id)


@pytest.mark.parametrize("command", [["delete"], ["chat", "--resume"]])
def test_unknown_conversation_is_an_error(
    command: list[str], checkpointer: PostgresSaver, capsys: pytest.CaptureFixture[str]
) -> None:
    missing = uuid.uuid4()
    assert main([*command, str(missing)]) == EXIT_USER_ERROR
    assert f"No existe la conversación {missing}." in capsys.readouterr().err
