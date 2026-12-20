"""CLI without a database: chat loop with a fake model, list formatting, ID validation."""

import uuid
from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import InMemorySaver

from sommelier.agent.graph import build_graph
from sommelier.agent.schemas import Understanding
from sommelier.catalog import Catalog
from sommelier.cli import (
    EXIT_OK,
    EXIT_USER_ERROR,
    NO_CONVERSATIONS,
    chat,
    format_conversations,
    main,
)
from sommelier.conversations import ConversationSummary
from sommelier.errors import ProviderError
from tests.fakes import FakeStructuredChatModel
from tests.samples import PAIR


def type_lines(monkeypatch: pytest.MonkeyPatch, lines: list[str]) -> None:
    """Make input() return these lines in order, then behave like Ctrl+D."""
    queue: Iterator[str] = iter(lines)

    def fake_input(prompt: str = "") -> str:
        try:
            return next(queue)
        except StopIteration:
            raise EOFError from None

    monkeypatch.setattr("builtins.input", fake_input)


def test_retry_resumes_the_failed_turn_without_duplicating_the_message(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    llm = FakeStructuredChatModel(
        structured_replies=[
            ProviderError("rate limit"),  # first attempt of `understand` fails
            Understanding(intent="recommend", dish="cordero asado"),
            PAIR,
        ]
    )
    graph = build_graph(llm, Catalog.load(), InMemorySaver())
    type_lines(monkeypatch, ["Cordero asado", "/reintentar", "/salir"])
    recorded: list[str] = []

    assert chat(graph, uuid.uuid4(), record_turn=recorded.append) == EXIT_OK

    output = capsys.readouterr().out
    assert "Conversación nueva: " in output
    assert "No he podido contactar con el modelo (ProviderError)" in output
    assert "1. tinto crianza de corte clásico — DOCa Rioja" in output
    assert "Para continuar: sommelier chat --resume " in output
    resumed_call = llm.calls[1]
    assert sum(isinstance(m, HumanMessage) for m in resumed_call) == 1
    assert recorded == ["Cordero asado"]  # /reintentar is not a new message


def test_retry_without_a_failed_turn_does_nothing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    llm = FakeStructuredChatModel()
    graph = build_graph(llm, Catalog.load(), InMemorySaver())
    type_lines(monkeypatch, ["/reintentar"])

    assert chat(graph, uuid.uuid4(), record_turn=lambda _: None) == EXIT_OK  # then Ctrl+D

    assert "No hay nada pendiente de reintentar." in capsys.readouterr().out
    assert llm.calls == []


def summary(preview: str) -> ConversationSummary:
    moment = datetime(2026, 11, 18, 20, 4, tzinfo=UTC)
    return ConversationSummary(
        id=uuid.UUID(int=1), created_at=moment, updated_at=moment, preview=preview
    )


def test_list_without_conversations_says_so() -> None:
    assert format_conversations([]) == NO_CONVERSATIONS


def test_list_shows_id_and_truncated_preview() -> None:
    text = format_conversations([summary("Voy a cenar cordero asado, tengo unos 25 € por botella")])
    header, row = text.splitlines()
    assert header.startswith("ID")
    assert "ÚLTIMA ACTIVIDAD" in header
    assert row.startswith("00000000-0000-0000-0000-000000000001")
    assert row.endswith("Voy a cenar cordero asado, tengo unos 2…")


def test_invalid_id_is_rejected_before_touching_the_database(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["delete", "no-es-un-uuid"]) == EXIT_USER_ERROR
    assert "no-es-un-uuid no es un identificador de conversación válido." in capsys.readouterr().err
