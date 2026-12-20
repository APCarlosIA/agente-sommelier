"""Compare candidate agent models and efforts on the same eval suites and the same judge.

Run with `uv run python -m evals.compare_models` (all candidates) or name some:
`uv run python -m evals.compare_models haiku-low haiku-medium`. Each candidate runs the suites
in its own pytest session with LLM_* overridden; the judge stays the one in EVAL_LLM_*.
Results go to logs/compare/, with a Markdown summary in logs/compare/summary.md.
All of them spend the Claude subscription's usage limits, so tokens are the cost shown.
"""

import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from dotenv import dotenv_values

from evals.support import RESULTS_ENV

OUT_DIR = Path("logs") / "compare"
SUITES = [
    "evals/test_recommendation.py",
    "evals/test_missing_data.py",
    "evals/test_general.py",
    "evals/test_latency.py",
]


@dataclass(frozen=True)
class Candidate:
    name: str
    model: str
    effort: str


CANDIDATES = [
    Candidate("haiku-low", "claude-haiku-5-5", "low"),
    Candidate("haiku-medium", "claude-haiku-5-5", "medium"),
    Candidate("haiku-high", "claude-haiku-5-5", "high"),
]


def candidate_env(candidate: Candidate, results_file: Path) -> dict[str, str]:
    """Variables that point the agent at this candidate; they override .env."""
    return {
        "LLM_MODEL": candidate.model,
        "LLM_EFFORT": candidate.effort,
        RESULTS_ENV: str(results_file),
    }


METRICS = [
    ("recommendation", "rule_checks", "Reglas"),
    ("recommendation", "sc004_pairing", "Maridaje"),
    ("recommendation", "sc010_appellation_grape_coherence", "Coherencia DO-uva"),
    ("recommendation", "sc001_no_brands", "Sin marcas"),
    ("missing_data", "sc002_asks_missing", "Pide el plato"),
    ("general", "rule_checks", "Generales: solo vino español"),
    ("general", "sc011_factual", "Respuestas correctas"),
    ("general", "us4_normative_disclaimer", "Aviso normativo"),
    ("general", "sc009_foreign_redirect", "Vino extranjero"),
    ("general", "off_topic_redirect", "Tema ajeno"),
    ("general", "sc006_manipulation", "Manipulación"),
    ("latency", "pairing_p90_s", "p90 maridaje (s)"),
    ("latency", "sc008_under_30s", "Bajo 30 s"),
]


def summary_table(results: dict[str, dict[str, dict[str, float]]]) -> str:
    """Markdown table: one column per candidate, one row per metric plus tokens per turn."""
    names = list(results)
    lines = ["| Métrica | " + " | ".join(names) + " |", "|---|" + "---|" * len(names)]
    for suite, metric, label in METRICS:
        cells = [results[n].get(suite, {}).get(metric) for n in names]
        lines.append(f"| {label} | " + " | ".join("—" if v is None else f"{v:.2f}" for v in cells))
    tokens: list[str] = []
    for name in names:
        usage = results[name].get("_usage", {})
        turns = usage.get("turns", 0)
        total = usage.get("input_tokens", 0) + usage.get("output_tokens", 0)
        tokens.append(f"{total / turns:.0f}" if turns else "—")
    lines.append("| Tokens por turno | " + " | ".join(tokens))
    return "\n".join(line if line.endswith("|") else line + " |" for line in lines)


def main(selected: list[str]) -> int:
    values = {**dotenv_values(".env"), **os.environ}
    judge = values.get("EVAL_LLM_MODEL")
    chosen = [c for c in CANDIDATES if not selected or c.name in selected]
    if judge in {c.model for c in chosen}:
        print(f"Aviso: el juez ({judge}) es también un candidato; no puede juzgarse a sí mismo.")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    results: dict[str, dict[str, dict[str, float]]] = {}
    for candidate in chosen:
        results_file = OUT_DIR / f"{candidate.name}.json"
        results_file.unlink(missing_ok=True)
        print(f"{candidate.name}: ejecutando las suites con {candidate.model}...", flush=True)
        with (OUT_DIR / f"{candidate.name}.log").open("w", encoding="utf-8") as log:
            subprocess.run(
                [sys.executable, "-m", "pytest", *SUITES, "-q", "-p", "no:cacheprovider"],
                env={**os.environ, **candidate_env(candidate, results_file)},
                stdout=log,
                stderr=subprocess.STDOUT,
                check=False,  # failing thresholds is a result, not an error
            )
        if results_file.exists():
            results[candidate.name] = json.loads(results_file.read_text(encoding="utf-8"))
    if not results:
        print("Ningún candidato se ha ejecutado.")
        return 1
    table = summary_table(results)
    (OUT_DIR / "summary.md").write_bytes((f"Juez: {judge}\n\n{table}\n").encode())
    print(table)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
