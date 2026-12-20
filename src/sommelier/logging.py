"""Structured logging with structlog: one JSON object per line, tagged with the conversation."""

import logging
from typing import TextIO

import structlog


def configure_logging(level: str, fmt: str, stream: TextIO) -> None:
    """Configure structlog once at startup; libraries' stdlib logging goes to the same stream.

    Bind the conversation with `structlog.contextvars.bind_contextvars(conversation_id=...)`
    and every later log line includes it automatically.
    """
    renderer = (
        structlog.processors.JSONRenderer() if fmt == "json" else structlog.dev.ConsoleRenderer()
    )
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.format_exc_info,
            renderer,
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.getLevelNamesMapping()[level]),
        logger_factory=structlog.PrintLoggerFactory(file=stream),
        cache_logger_on_first_use=True,
    )
    # Libraries such as LangGraph log with the standard module; without this their warnings
    # would be printed in the middle of the chat. WARNING and up only: at INFO the HTTP client
    # writes one line per request, which buries our own events.
    logging.basicConfig(stream=stream, level=logging.WARNING, force=True)


def reset_logging() -> None:
    """Undo `configure_logging` before its stream is closed, so no logger keeps writing to it."""
    structlog.reset_defaults()
    logging.getLogger().handlers.clear()
