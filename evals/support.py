"""Eval helpers: an LLM judge running on Claude Code and the baseline check."""

import json
import os
from collections.abc import Callable
from pathlib import Path

import pytest
from deepeval.models import DeepEvalBaseLLM

from sommelier.agent.state import AgentState, PairingRequest
from sommelier.llm import ClaudeCodeChat

BASELINE_FILE = Path(__file__).parent / "baselines" / "001-conversational-core.json"
# Runs the real agent over some user turns and returns the final state (fixture in conftest.py).
RunConversation = Callable[[list[str]], AgentState]

MAX_DROP = 0.05  # a metric may not fall more than 5 points below the baseline (regression gate)
# When set, every measured value is also written to this JSON file (used by compare_models.py).
RESULTS_ENV = "EVAL_RESULTS_FILE"


class ClaudeCodeJudge(DeepEvalBaseLLM):
    """Lets DeepEval use a Claude Code model as judge."""

    def __init__(self, chat: ClaudeCodeChat) -> None:
        self._chat = chat
        # DeepEval's base __init__ has untyped *args; it only stores the name and calls load_model.
        super().__init__(chat.model_name)  # pyright: ignore[reportUnknownMemberType]

    def load_model(self) -> DeepEvalBaseLLM:
        # DeepEval types this as returning a DeepEvalBaseLLM; we call self._chat directly instead.
        return self

    def generate(self, prompt: str) -> str:
        return str(self._chat.invoke(prompt).content)

    async def a_generate(self, prompt: str) -> str:
        return str((await self._chat.ainvoke(prompt)).content)

    def get_model_name(self) -> str:
        return self._chat.model_name


def compare_with_baseline(
    suite: str, results: dict[str, float], details: list[str] | None = None
) -> None:
    """Fail if any metric dropped more than MAX_DROP below the saved baseline for this suite.

    Results are fractions between 0 and 1. Without a baseline file there is nothing to compare.
    `details` (the failing cases) go into the failure message, so a regression shows its causes.
    """
    record_results(suite, results)
    if not BASELINE_FILE.exists():
        return
    baseline: dict[str, float] = json.loads(BASELINE_FILE.read_text(encoding="utf-8")).get(
        suite, {}
    )
    drops = [
        f"{metric}: {baseline[metric]:.2f} -> {value:.2f}"
        for metric, value in results.items()
        if metric in baseline and value < baseline[metric] - MAX_DROP
    ]
    if drops:
        message = f"{suite} regressed against the baseline: " + "; ".join(drops)
        pytest.fail("\n".join([message, *(details or [])]))


def record_results(suite: str, results: dict[str, float]) -> None:
    """Merge these values into the file named by EVAL_RESULTS_FILE; do nothing if it is unset."""
    target = os.environ.get(RESULTS_ENV)
    if not target:
        return
    path = Path(target)
    saved: dict[str, dict[str, float]] = (
        json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    )
    saved.setdefault(suite, {}).update(results)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(json.dumps(saved, indent=2, ensure_ascii=False).encode("utf-8"))


def has_preference(request: PairingRequest, fragments: list[str]) -> bool:
    """True if no fragment is required, or some saved preference contains one of them.

    Fragments are lower-case word stems ("blanc", "espum") so "blanco" and "blancos" both match.
    """
    return not fragments or any(f in p.lower() for p in request.preferences for f in fragments)
