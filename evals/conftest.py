"""Eval fixtures. Evals call real models and spend the Claude subscription's usage limits."""

import shutil
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from langchain_core.callbacks import UsageMetadataCallbackHandler
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import InMemorySaver

from evals.support import ClaudeCodeJudge, RunConversation, record_results
from sommelier.agent.graph import build_graph, checkpoint_serializer, run_turn
from sommelier.agent.state import AgentState
from sommelier.catalog import Catalog
from sommelier.config import Settings, load_settings
from sommelier.errors import ConfigError, ProviderError
from sommelier.llm import ClaudeCodeChat, build_chat_model
from sommelier.logging import configure_logging

# Subscription limits are temporary: wait and retry rather than fail the case.
EVAL_MAX_RETRIES = 6
LOG_FILE = Path("logs") / "evals.log"


@pytest.fixture(scope="session", autouse=True)
def eval_log() -> Iterator[None]:
    """Send the agent's structured logs (e.g. rejected recommendations) to logs/evals.log."""
    LOG_FILE.parent.mkdir(exist_ok=True)
    with LOG_FILE.open("a", encoding="utf-8") as stream:
        configure_logging("INFO", "json", stream)
        yield


@pytest.fixture(scope="session")
def settings() -> Settings:
    try:
        settings = load_settings()
    except ConfigError as error:
        pytest.skip(f"evals need a valid .env: {error}")
    if shutil.which(settings.claude_cli) is None or settings.eval_llm_model is None:
        pytest.skip("evals need the Claude Code CLI and EVAL_LLM_MODEL in .env")
    return settings


@pytest.fixture(scope="session")
def catalog() -> Catalog:
    return Catalog.load()


@pytest.fixture(scope="session")
def judge(settings: Settings) -> ClaudeCodeJudge:
    """Judge model for GEval metrics, configured with EVAL_LLM_* (it may differ from the agent)."""
    return ClaudeCodeJudge(
        ClaudeCodeChat(
            model_name=settings.eval_llm_model or "",
            effort=settings.eval_llm_effort,
            cli=settings.claude_cli,
            timeout_seconds=settings.llm_timeout_seconds,
            max_retries=EVAL_MAX_RETRIES,
        )
    )


@pytest.fixture(scope="session")
def run_conversation(settings: Settings, catalog: Catalog) -> Iterator[RunConversation]:
    """Run the real agent over some user turns in a fresh conversation; return the final state.

    The checkpointer lives in memory: evals measure the agent, not PostgreSQL. A provider
    failure is recorded as the reply of that case instead of aborting the whole suite. The
    agent's token usage is added up and recorded at the end, so model comparisons show cost.
    """
    usage = UsageMetadataCallbackHandler()
    answered: list[str] = []  # one entry per agent turn, to get the cost per answer
    graph = build_graph(
        build_chat_model(settings, max_retries=EVAL_MAX_RETRIES),
        catalog,
        InMemorySaver(serde=checkpoint_serializer()),
    )

    def run(turns: list[str]) -> AgentState:
        config: RunnableConfig = {
            "configurable": {"thread_id": str(uuid.uuid4())},
            "callbacks": [usage],
        }
        state: AgentState | None = None
        for turn in turns:
            try:
                state = run_turn(graph, {"messages": [HumanMessage(turn)]}, config)
                answered.append(turn)
            except ProviderError as error:
                return {"messages": [AIMessage(f"[provider error] {error}")], "recommendations": []}
        assert state is not None, "run_conversation needs at least one turn"
        return state

    yield run
    totals = usage.usage_metadata.values()
    record_results(
        "_usage",
        {
            "input_tokens": sum(t["input_tokens"] for t in totals),
            "output_tokens": sum(t["output_tokens"] for t in totals),
            "turns": len(answered),
        },
    )
