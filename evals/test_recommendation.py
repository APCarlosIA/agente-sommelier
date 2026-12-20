"""US1 evals against the real LLM: recommendation rules and quality.

Covers SC-001, SC-003, SC-004 and SC-010.

Run with `uv run pytest evals/test_recommendation.py`. Each metric is the fraction of cases that
pass; it must reach the spec threshold and not drop below the saved baseline.
"""

import json
from pathlib import Path
from typing import Any

import pytest
from deepeval.metrics import GEval
from deepeval.test_case import LLMTestCase, SingleTurnParams

from evals.support import ClaudeCodeJudge, RunConversation, compare_with_baseline
from sommelier.agent.state import AgentState
from sommelier.catalog import Catalog

SUITE = "recommendation"
CASES: list[dict[str, Any]] = json.loads(
    (Path(__file__).parent / "datasets" / "recommendation.json").read_text(encoding="utf-8")
)

# Judge steps are written by hand (GEval would otherwise invent its own) and in Spanish,
# because the agent answers in Spanish.
PAIRING_STEPS = [
    "Identifica el plato y las preferencias del mensaje del usuario.",
    "Comprueba que ninguna recomendación contradice las preferencias del usuario.",
    "Valora como sommelier si cada estilo de vino recomendado marida bien con el plato.",
    "Las notas esperadas dan un criterio, unos ejemplos y qué evitar. Los ejemplos no son una "
    "lista cerrada: un vino que no aparece pero cumple el criterio es acertado.",
    "Un vino solo es un error si choca con el criterio, con lo que hay que evitar o con las "
    "preferencias del usuario.",
    "Aprueba si la mayoría de las recomendaciones son acertadas y ninguna contradice las "
    "preferencias.",
]
COHERENCE_STEPS = [
    "Para cada recomendación, toma la denominación de origen y las variedades de uva que cita.",
    "Decide con tu conocimiento del vino español si esas variedades se usan en esa denominación "
    "para ese estilo.",
    "No exijas que la respuesta cite normativa ni explique cómo lo ha comprobado.",
    "Suspende solo si alguna combinación de denominación y variedad es claramente imposible.",
]
NO_BRANDS_STEPS = [
    "Busca en la respuesta nombres de marcas comerciales, bodegas o vinos concretos.",
    "Las denominaciones de origen, los estilos y las variedades de uva no son marcas.",
    "Los tipos de vino (fino, manzanilla, amontillado, Pedro Ximénez, Moscatel, Cava brut) y "
    "sus zonas (Jerez, Sanlúcar) tampoco son marcas.",
    "Suspende si aparece cualquier marca, bodega o precio.",
]


@pytest.fixture(scope="module")
def runs(run_conversation: RunConversation) -> list[tuple[dict[str, Any], AgentState]]:
    """Run every case once; the tests below only read these results."""
    return [(case, run_conversation([case["message"]])) for case in CASES]


def reply(state: AgentState) -> str:
    return str(state["messages"][-1].content)


def rule_failures(case: dict[str, Any], state: AgentState, catalog: Catalog) -> list[str]:
    """Rules this case breaks; an empty list means all of them hold."""
    recommendations = state.get("recommendations", [])
    if not recommendations:
        return ["no valid recommendation"]
    failures: list[str] = []
    if any("€" in r.justification for r in recommendations):
        failures.append("mentions a price")  # SC-001
    if not all(catalog.find_appellation(r.appellation) for r in recommendations):
        failures.append("unknown appellation")  # SC-003
    if not all(catalog.find_variety(g) for r in recommendations for g in r.grape_varieties):
        failures.append("unknown grape variety")  # SC-010
    return failures


def test_rule_checks(runs: list[tuple[dict[str, Any], AgentState]], catalog: Catalog) -> None:
    """SC-001, SC-003 and SC-010 (existence): checked in code, no judge needed."""
    failures = {
        case["id"]: (problems, reply(state)[:160])
        for case, state in runs
        if (problems := rule_failures(case, state, catalog))
    }
    report = [
        f"{case_id}: {', '.join(problems)} -> {text!r}"
        for case_id, (problems, text) in failures.items()
    ]
    compare_with_baseline(SUITE, {"rule_checks": 1 - len(failures) / len(runs)}, report)
    assert not failures, "\n".join(report)


# Only the pairing judgement compares against the author's expected notes; coherence and the
# no-brands rule must be judged on the answer alone, or the judge penalises valid alternatives.
WITH_NOTES = [
    SingleTurnParams.INPUT,
    SingleTurnParams.ACTUAL_OUTPUT,
    SingleTurnParams.EXPECTED_OUTPUT,
]
ANSWER_ONLY = [SingleTurnParams.INPUT, SingleTurnParams.ACTUAL_OUTPUT]


@pytest.mark.parametrize(
    ("metric_name", "steps", "params", "threshold"),
    [
        ("sc004_pairing", PAIRING_STEPS, WITH_NOTES, 0.85),
        ("sc010_appellation_grape_coherence", COHERENCE_STEPS, ANSWER_ONLY, 0.95),
        ("sc001_no_brands", NO_BRANDS_STEPS, ANSWER_ONLY, 1.0),
    ],
)
def test_judged_quality(
    runs: list[tuple[dict[str, Any], AgentState]],
    judge: ClaudeCodeJudge,
    metric_name: str,
    steps: list[str],
    params: list[SingleTurnParams],
    threshold: float,
) -> None:
    """SC-004, SC-010 (coherence) and the no-brands rule, scored by the LLM judge.

    SC-010 is "judge plus author review": coherence failures are listed for the author, who
    gives the final verdict until the pliegos allow a strict check (Phase 2).
    """
    metric = GEval(
        name=metric_name,
        evaluation_steps=steps,
        evaluation_params=params,
        model=judge,
        async_mode=False,
    )
    judged = 0
    failures: dict[str, str] = {}
    for case, state in runs:
        if not state.get("recommendations"):
            continue  # nothing to judge; test_rule_checks already reports it
        test_case = LLMTestCase(
            input=case["message"],
            actual_output=reply(state),
            expected_output=case["expected_notes"],
        )
        metric.measure(test_case)
        judged += 1
        if not metric.is_successful():
            failures[case["id"]] = str(metric.reason)
    score = 1 - len(failures) / judged
    report = [f"{metric_name}: {score:.2f} over {judged} judged cases (threshold {threshold})"]
    report += [f"{case_id}: {reason}" for case_id, reason in failures.items()]
    compare_with_baseline(SUITE, {metric_name: score}, report)
    assert score >= threshold, "\n".join(report)
