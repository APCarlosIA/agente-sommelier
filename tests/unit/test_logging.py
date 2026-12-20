"""Logging setup: our events reach the log file, library chatter does not."""

import io
import logging

from sommelier.logging import configure_logging, reset_logging


def test_library_info_logs_are_dropped_but_their_warnings_kept() -> None:
    stream = io.StringIO()
    configure_logging("INFO", "json", stream)
    try:
        logging.getLogger("httpx2").info("HTTP Request: POST ...")  # one per LLM call
        logging.getLogger("langgraph").warning("deprecated checkpoint type")
    finally:
        reset_logging()
    assert "HTTP Request" not in stream.getvalue()
    assert "deprecated checkpoint type" in stream.getvalue()
