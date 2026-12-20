"""Model comparison helpers and result recording (no LLM involved)."""

import json
from pathlib import Path

import pytest

from evals.compare_models import CANDIDATES, candidate_env, summary_table
from evals.support import RESULTS_ENV, record_results

HAIKU_MEDIUM = next(c for c in CANDIDATES if c.name == "haiku-medium")


def test_record_results_merges_suites_into_the_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "run.json"
    monkeypatch.setenv(RESULTS_ENV, str(target))
    record_results("recommendation", {"rule_checks": 1.0})
    record_results("recommendation", {"sc004_pairing": 0.8})
    record_results("latency", {"pairing_p90_s": 6.2})
    assert json.loads(target.read_text(encoding="utf-8")) == {
        "recommendation": {"rule_checks": 1.0, "sc004_pairing": 0.8},
        "latency": {"pairing_p90_s": 6.2},
    }


def test_record_results_does_nothing_without_the_variable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(RESULTS_ENV, raising=False)
    monkeypatch.chdir(tmp_path)
    record_results("recommendation", {"rule_checks": 1.0})
    assert list(tmp_path.iterdir()) == []


def test_candidate_env_points_the_agent_at_the_candidate(tmp_path: Path) -> None:
    env = candidate_env(HAIKU_MEDIUM, tmp_path / "r.json")
    assert env["LLM_MODEL"] == "claude-haiku-5-5"
    assert env["LLM_EFFORT"] == "medium"
    assert env[RESULTS_ENV] == str(tmp_path / "r.json")


def test_summary_table_shows_metrics_and_tokens_per_turn() -> None:
    table = summary_table(
        {
            "haiku-medium": {
                "recommendation": {"sc004_pairing": 0.8},
                "_usage": {"input_tokens": 6000, "output_tokens": 1500, "turns": 3},
            }
        }
    )
    assert "| Maridaje | 0.80 |" in table
    assert "| Tokens por turno | 2500 |" in table
    assert "| Reglas | — |" in table
