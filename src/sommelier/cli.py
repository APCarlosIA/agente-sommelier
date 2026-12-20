"""Command line: `sommelier chat [--resume ID]`, `sommelier list` and `sommelier delete ID`.

Texts for the user are printed to the terminal: that is the interface, not logging. Diagnostics
go to the structured log file. All user texts follow
docs/design/001-conversational-core/contracts/cli.md.
"""

import argparse
import sys
import uuid
from collections.abc import Callable
from pathlib import Path

import psycopg
import structlog
from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg.rows import DictRow, dict_row

from sommelier import conversations
from sommelier.agent.graph import AgentGraph, build_graph, checkpoint_serializer, run_turn
from sommelier.agent.state import AgentState
from sommelier.catalog import Catalog
from sommelier.config import Settings, load_settings
from sommelier.errors import ConfigError, ProviderError
from sommelier.llm import build_chat_model
from sommelier.logging import configure_logging, reset_logging

EXIT_OK, EXIT_USER_ERROR, EXIT_SETUP_ERROR = 0, 1, 2
QUIT, RETRY = "/salir", "/reintentar"
LOG_FILE = Path("logs") / "sommelier.log"
LIST_PREVIEW_LENGTH = 40

INVALID_CONFIG = "Configuración inválida: {error}. Revisa tu .env (ver .env.example)."
DB_UNAVAILABLE = (
    "No puedo conectar con la base de datos. ¿Está levantada? (docker compose up -d db)"
)
INVALID_ID = "{id} no es un identificador de conversación válido."
NOT_FOUND = "No existe la conversación {id}."
START_NEW = " Empieza una nueva con: sommelier chat"
NO_CONVERSATIONS = "No hay conversaciones guardadas."

log = structlog.get_logger()


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    conversation_id: uuid.UUID | None = None
    if args.id is not None:
        conversation_id = _parse_id(args.id)
        if conversation_id is None:
            print(INVALID_ID.format(id=args.id), file=sys.stderr)
            return EXIT_USER_ERROR

    try:
        settings = load_settings()
    except ConfigError as error:
        print(INVALID_CONFIG.format(error=error), file=sys.stderr)
        return EXIT_SETUP_ERROR

    LOG_FILE.parent.mkdir(exist_ok=True)
    with LOG_FILE.open("a", encoding="utf-8") as log_stream:
        configure_logging(settings.log_level, settings.log_format, log_stream)
        try:
            with psycopg.Connection[DictRow].connect(
                settings.postgres_dsn, autocommit=True, row_factory=dict_row
            ) as conn:
                checkpointer = PostgresSaver(conn, serde=checkpoint_serializer())
                checkpointer.setup()  # creates LangGraph's tables the first time
                conversations.ensure_table(conn)
                return _run_command(
                    args.command, conversation_id, args, settings, conn, checkpointer
                )
        except psycopg.OperationalError:
            log.exception("database_unavailable")
            print(DB_UNAVAILABLE, file=sys.stderr)
            return EXIT_SETUP_ERROR
        finally:
            reset_logging()  # the log file closes when this block ends


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="sommelier", description="Sommelier de vinos españoles.")
    commands = parser.add_subparsers(dest="command", required=True)
    chat_parser = commands.add_parser("chat", help="Abre una conversación nueva o retoma una.")
    chat_parser.add_argument("--resume", dest="id", metavar="ID", help="Retoma esta conversación.")
    commands.add_parser("list", help="Lista las conversaciones guardadas.").set_defaults(id=None)
    delete_parser = commands.add_parser("delete", help="Borra una conversación definitivamente.")
    delete_parser.add_argument("id", metavar="ID")
    delete_parser.add_argument("--yes", action="store_true", help="No pide confirmación.")
    return parser


def _run_command(
    command: str,
    conversation_id: uuid.UUID | None,
    args: argparse.Namespace,
    settings: Settings,
    conn: psycopg.Connection[DictRow],
    checkpointer: PostgresSaver,
) -> int:
    if command == "list":
        print(format_conversations(conversations.list_recent(conn)))
        return EXIT_OK
    if conversation_id is not None and not conversations.exists(conn, conversation_id):
        hint = START_NEW if command == "chat" else ""
        print(NOT_FOUND.format(id=conversation_id) + hint, file=sys.stderr)
        return EXIT_USER_ERROR
    if command == "delete":
        assert conversation_id is not None, "argparse requires the ID"
        return _delete(conn, checkpointer, conversation_id, assume_yes=args.yes)

    # Only chatting needs the LLM, so list and delete never build it.
    graph = build_graph(build_chat_model(settings), Catalog.load(), checkpointer)
    resumed = conversation_id is not None
    conversation_id = conversation_id or uuid.uuid4()
    return chat(
        graph,
        conversation_id,
        record_turn=lambda text: conversations.touch(conn, conversation_id, text),
        resumed=resumed,
    )


def chat(
    graph: AgentGraph,
    conversation_id: uuid.UUID,
    record_turn: Callable[[str], None],
    resumed: bool = False,
) -> int:
    """Interactive loop until /salir or Ctrl+C/D; `record_turn` updates the conversation index."""
    structlog.contextvars.bind_contextvars(conversation_id=str(conversation_id))
    config: RunnableConfig = {"configurable": {"thread_id": str(conversation_id)}}
    print(f"{'Conversación retomada' if resumed else 'Conversación nueva'}: {conversation_id}")

    pending_turn = False  # the last turn failed and can be resumed with /reintentar
    while True:
        try:
            text = input("tú> ").strip()
        except (EOFError, KeyboardInterrupt):
            text = QUIT
        if text == QUIT:
            print(f"\nPara continuar: sommelier chat --resume {conversation_id}")
            return EXIT_OK
        if not text:
            continue
        if text == RETRY and not pending_turn:
            print("sommelier> No hay nada pendiente de reintentar.")
            continue

        # None resumes the failed turn from its checkpoint, so the message is not added twice.
        graph_input: AgentState | None = None
        if text != RETRY:
            graph_input = {"messages": [HumanMessage(text)]}
            record_turn(text)
        try:
            state = run_turn(graph, graph_input, config)
        except ProviderError as error:
            pending_turn = True
            log.warning("provider_failed", error=str(error))
            reason = type(error.__cause__ or error).__name__
            print(
                f"sommelier> No he podido contactar con el modelo ({reason}). Tu conversación "
                f"está guardada. Escribe {RETRY} para volver a intentarlo."
            )
            continue
        pending_turn = False
        print(f"sommelier> {state['messages'][-1].content}")


def format_conversations(rows: list[conversations.ConversationSummary]) -> str:
    """Table for `sommelier list`, most recent first; times in the computer's local zone."""
    if not rows:
        return NO_CONVERSATIONS
    lines = [f"{'ID':<36}  {'ÚLTIMA ACTIVIDAD':<16}  INICIO"]
    for row in rows:
        preview = row.preview
        if len(preview) > LIST_PREVIEW_LENGTH:
            preview = preview[: LIST_PREVIEW_LENGTH - 1] + "…"
        lines.append(f"{row.id}  {row.updated_at.astimezone():%Y-%m-%d %H:%M}  {preview}")
    return "\n".join(lines)


def _delete(
    conn: psycopg.Connection[DictRow],
    checkpointer: PostgresSaver,
    conversation_id: uuid.UUID,
    assume_yes: bool,
) -> int:
    """Delete after an explicit "s" (FR-019); anything else cancels."""
    question = f"¿Borrar definitivamente la conversación {conversation_id}? [s/N] "
    if not assume_yes and input(question).strip().lower() != "s":
        print("Cancelado.")
        return EXIT_OK
    conversations.delete(conn, checkpointer, conversation_id)
    print(f"Conversación {conversation_id} borrada.")
    return EXIT_OK


def _parse_id(text: str) -> uuid.UUID | None:
    try:
        return uuid.UUID(text)
    except ValueError:
        return None
