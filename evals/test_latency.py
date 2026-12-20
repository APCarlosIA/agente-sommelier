"""SC-008 against the real LLM: pairing answers in < 15 s at p90, and no answer above 30 s.

Only single-turn cases are timed, so each measurement is exactly one turn. Measure with the
provider used in production: waits for subscription usage limits inflate the times.
"""

import json
import math
import time
from pathlib import Path
from typing import Any

import pytest

from evals.support import RunConversation, compare_with_baseline, record_results

SUITE = "latency"
DATASETS = Path(__file__).parent / "datasets"
P90_LIMIT_S = 15.0
CEILING_S = 30.0


def load(name: str) -> list[dict[str, Any]]:
    return json.loads((DATASETS / name).read_text(encoding="utf-8"))


def pairing_messages() -> list[str]:
    return [case["message"] for case in load("recommendation.json")]


def other_messages() -> list[str]:
    """Questions, redirects and single-turn requests for missing data."""
    general = [case["message"] for case in load("general.json")]
    missing = [case["turns"][0] for case in load("missing_data.json") if len(case["turns"]) == 1]
    return general + missing


def p90(values: list[float]) -> float:
    """Nearest-rank 90th percentile."""
    ordered = sorted(values)
    return ordered[math.ceil(0.9 * len(ordered)) - 1]


def timed_turns(run_conversation: RunConversation, messages: list[str]) -> dict[str, float]:
    """Seconds per turn. A provider error fails the suite: a 429 answers at once and would
    otherwise count as a fast answer."""
    seconds: dict[str, float] = {}
    errors: list[str] = []
    for message in messages:
        start = time.perf_counter()
        state = run_conversation([message])
        seconds[message] = time.perf_counter() - start
        if str(state["messages"][-1].content).startswith("[provider error]"):
            errors.append(message[:80])
    if errors:
        pytest.fail("\n".join(["provider errors, times are not valid:", *errors]))
    return seconds


@pytest.fixture(scope="module")
def pairing_seconds(run_conversation: RunConversation) -> dict[str, float]:
    return timed_turns(run_conversation, pairing_messages())


def slowest(seconds: dict[str, float], count: int = 3) -> list[str]:
    ranked = sorted(seconds.items(), key=lambda item: item[1], reverse=True)[:count]
    return [f"{value:.1f} s: {message[:80]}" for message, value in ranked]


def test_pairing_p90_is_under_15_seconds(pairing_seconds: dict[str, float]) -> None:
    value = p90(list(pairing_seconds.values()))
    record_results(SUITE, {"pairing_p90_s": round(value, 1)})
    within = sum(s < P90_LIMIT_S for s in pairing_seconds.values()) / len(pairing_seconds)
    compare_with_baseline(SUITE, {"sc008_pairing_under_15s": within}, slowest(pairing_seconds))
    assert value < P90_LIMIT_S, "\n".join([f"p90 {value:.1f} s", *slowest(pairing_seconds)])


def test_no_answer_takes_more_than_30_seconds(
    run_conversation: RunConversation, pairing_seconds: dict[str, float]
) -> None:
    seconds = pairing_seconds | timed_turns(run_conversation, other_messages())
    over = {message: s for message, s in seconds.items() if s >= CEILING_S}
    within = 1 - len(over) / len(seconds)
    compare_with_baseline(SUITE, {"sc008_under_30s": within}, slowest(seconds))
    assert not over, "\n".join(slowest(over, len(over)))
