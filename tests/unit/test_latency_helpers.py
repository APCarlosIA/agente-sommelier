"""Pure helpers of the latency eval (no LLM involved)."""

import pytest
from langchain_core.messages import AIMessage

from evals.test_latency import other_messages, p90, pairing_messages, timed_turns


def test_p90_uses_the_nearest_rank() -> None:
    assert p90([float(n) for n in range(1, 11)]) == 9.0
    assert p90([3.0]) == 3.0


def test_timed_cases_come_from_the_versioned_datasets() -> None:
    assert len(pairing_messages()) == 15
    assert "¿Qué es la crianza biológica?" in other_messages()
    assert "Recomiéndame un vino" in other_messages()


def test_a_provider_error_invalidates_the_timing() -> None:
    def run(turns: list[str]) -> dict[str, object]:
        return {"messages": [AIMessage("[provider error] Error code: 429")]}

    with pytest.raises(pytest.fail.Exception, match="provider errors"):
        timed_turns(run, ["Tengo paella"])  # type: ignore[arg-type]


def test_normal_answers_are_timed() -> None:
    def run(turns: list[str]) -> dict[str, object]:
        return {"messages": [AIMessage("Un albariño de Rías Baixas.")]}

    assert set(timed_turns(run, ["Tengo pulpo"])) == {"Tengo pulpo"}  # type: ignore[arg-type]
