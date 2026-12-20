# Implementation Plan: Núcleo conversacional del sommelier

**Branch**: `001-conversational-core` | **Date**: 2026-11-18 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/docs/design/001-conversational-core/spec.md`

**Note**: This template is filled in by the `/speckit-plan` command; its definition describes the execution workflow.

> **Enmienda 2026-11-25 (maridaje sin precio)**: se recomienda por el plato, 2 o 3 opciones,
> sin precio ni presupuesto (spec, sesión 2026-11-25). Donde este documento hable de
> presupuesto, precio o FR-009, queda sustituido por esa enmienda.

## Summary

Agente conversacional en español que recomienda vinos españoles (estilo + DO + uvas + precio
orientativo + justificación) para un plato y un presupuesto, pide los datos que faltan, recuerda
y retoma conversaciones, y se usa desde la terminal. Se implementa como un **grafo de LangGraph**
de 4 nodos con estado persistido en **Postgres** mediante el checkpointer. El LLM se usa
mediante `ChatOpenAI` de LangChain contra cualquier endpoint compatible con OpenAI (Groq por
defecto). Las reglas críticas (datos que faltan, listas cerradas de DO y variedades,
presupuesto + 10 %, 1 reintento) son **código Python determinista y probado**; el LLM solo
entiende y redacta. Detalle de cada decisión en [research.md](research.md).

### Cómo funciona el grafo

```text
                 ┌──────────────┐
  mensaje ──────►│  understand  │  LLM con salida estructurada → intent + plato/presupuesto/preferencias
                 └──────┬───────┘  (fusiona con lo que ya sabía el estado)
                        │ route_by_intent (función Python, sin LLM)
        ┌───────────────┼──────────────────────┐
        ▼               ▼                      ▼
 ┌─────────────┐ ┌─────────────┐        ┌────────────┐
 │ ask_missing │ │  recommend  │        │   answer   │
 │ sin LLM:    │ │ LLM → valida│        │ LLM: texto │
 │ pide plato/ │ │ → 1 reintento│       │ (pregunta, │
 │ presupuesto │ │ → formatea  │        │ extranjero,│
 └──────┬──────┘ └──────┬──────┘        │ fuera tema)│
        │               │               └─────┬──────┘
        └───────────────┴──────────►  END  ◄──┘
  checkpointer (Postgres) guarda el estado tras cada nodo, por thread_id = id de conversación
```

- `route_by_intent`: `recommend` + faltan datos → `ask_missing`; `recommend` completo →
  `recommend`; resto → `answer`.
- `ask_missing` no llama al LLM: el texto de la pregunta es fijo, así que FR-006 se cumple
  siempre y gratis.

> **Enmienda 2026-12-03 (constitución 2.0.0)**: el LLM ya no es `ChatOpenAI` contra un endpoint
> compatible con OpenAI. Es `ClaudeCodeChat` (`src/sommelier/llm.py`), que ejecuta `claude -p` con
> la suscripción: agente `claude-haiku-5-5` esfuerzo medio, juez `claude-sonnet-5-5`. Se eliminan
> las dependencias `langchain-openai` y `openai`. Donde este plan hable de Groq u Ollama como
> proveedor vigente, manda [research.md §14](research.md).

## Technical Context

**Language/Version**: Python 3.12 (`.python-version`), gestionado con `uv`

**Primary Dependencies**: `langgraph` 1.2, `langgraph-checkpoint-postgres` 3.2,
`langchain-core` 1.8 (`langchain-openai` y `openai` retirados el 2026-12-03), `psycopg[binary]` 3.3, `pydantic` 2.14,
`pydantic-settings` 2.16, `structlog` 26.1. Desarrollo: `pytest` 9.2, `ruff` 0.17,
`pyright` 1.1.414, `deepeval` 4.3

**Storage**: PostgreSQL 18 (imagen `pgvector/pgvector:pg18`): tablas del checkpointer de
LangGraph + tabla propia `conversations`. Listas cerradas en TOML dentro del paquete.

**Testing**: pytest (unitarios sin red; integración marcada `integration` contra Postgres);
evals con DeepEval en `evals/`

**Target Platform**: Windows 11 (desarrollo) y Linux (servidor); Postgres en Docker Compose

**Project Type**: CLI + librería (paquete `sommelier` con layout `src/`)

**Performance Goals**: respuesta a una petición de maridaje en < 15 s en el 90 % de los casos con
el proveedor por defecto, Claude Code (SC-008); como máximo 3 llamadas al LLM por turno (understand + recommend + 1 reintento)

**Constraints**: sin GPU en esta fase; Postgres limitado a 512 MB de RAM; límite de uso de la
suscripción de Claude Code (las evals se ejecutan por suite, no en bucle)

**Scale/Scope**: 1 usuario, decenas de conversaciones; ~140 figuras de calidad y ~200
variedades en las listas cerradas

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| # | Principio | Cumplimiento en este plan | Estado |
|---|---|---|---|
| I | Open source y proveedor intercambiable | Todas las dependencias con licencia OSI (MIT, Apache-2.0, LGPL-3.0 en psycopg); `ClaudeCodeChat` (`claude -p`) con `LLM_MODEL`/`LLM_EFFORT` en `.env` (FR-014, SC-007) | ✅ |
| II | Spec antes que código | specify → clarify → plan completados; siguen tasks → analyze → implement | ✅ |
| III | Evals como ciudadano de primera | `evals/` con DeepEval, métricas y umbrales SC-001…SC-011; línea base versionada en `evals/baselines/`; en CI corren los tests unitarios y los evals bajo demanda (research §12) | ✅ |
| IV | Seguridad | Secretos solo en `.env`; Pydantic en toda frontera (configuración, salida del LLM, IDs de la CLI); texto de usuario solo en `HumanMessage`; evals de manipulación. **LLM Guard diferido** (ver Complexity Tracking). Sin scraping en esta fase | ⚠️ justificado |
| V | Errores, logging, tipado | Excepciones de dominio (`ProviderError`, `ConversationNotFoundError`, `ConfigError`); timeout + reintentos en el cliente LLM y `connect_timeout` en Postgres; `/reintentar` tras fallo del proveedor; structlog JSON con `conversation_id`; pyright strict + ruff | ✅ |
| VI | Hardware | Sin GPU; Postgres ≤ 512 MB; estimación en research §13 | ✅ |
| VII | Idiomas | Código/commits en inglés; specs y nota de aprendizaje en español; README bilingüe creado en esta funcionalidad; agente siempre en español | ✅ |
| VIII | Código claro y mínimo | 4 nodos; sin ORM, sin framework de CLI, sin `langchain` completo; módulos de una sola responsabilidad | ✅ |
| IX | Aprendizaje explícito | Glosario y decisiones en research.md; nota en `docs/learning/001-conversational-core.md` | ✅ |
| — | Quality gates en GitHub Actions | Workflow `ci.yml` mínimo (ruff, pyright, tests unitarios) incluido en esta funcionalidad, para que la integración en `main` ya cumpla la constitución | ✅ |

**Resultado (antes y después del diseño)**: PASS con una desviación justificada.

## Project Structure

### Documentation (this feature)

```text
docs/design/001-conversational-core/
├── plan.md              # Este archivo
├── research.md          # Fase 0: decisiones y glosario
├── data-model.md        # Fase 1: entidades y estado del grafo
├── quickstart.md        # Fase 1: guía de validación
├── contracts/
│   └── cli.md           # Fase 1: contrato de la CLI
├── checklists/
│   └── requirements.md  # Checklist de calidad de la spec
└── tasks.md             # Fase 2 (/speckit-tasks)
```

### Source Code (repository root)

```text
pyproject.toml                # dependencias, script `sommelier`, config de ruff/pyright/pytest
.python-version               # 3.12
docker-compose.yml            # servicio `db` (Postgres + pgvector)
README.md                     # bilingüe ES/EN
.github/workflows/ci.yml      # ruff + pyright + pytest -m "not integration"

src/sommelier/
├── __init__.py
├── config.py                 # Settings (pydantic-settings): lee y valida .env
├── logging.py                # configuración de structlog (JSON + conversation_id)
├── errors.py                 # excepciones de dominio
├── llm.py                    # ClaudeCodeChat: modelo de chat sobre `claude -p`
├── catalog/
│   ├── __init__.py
│   ├── catalog.py            # Catalog: carga TOML, búsqueda normalizada de DO y variedades
│   └── data/
│       ├── appellations.toml
│       └── grape_varieties.toml
├── agent/
│   ├── __init__.py
│   ├── state.py              # AgentState, PairingRequest, Intent
│   ├── schemas.py            # Understanding, Recommendation, RecommendationSet
│   ├── prompts.py            # prompts de sistema (en español)
│   ├── validation.py         # find_recommendation_errors()
│   ├── nodes.py              # understand, ask_missing, recommend, answer, route_by_intent
│   └── graph.py              # build_graph(llm, catalog, checkpointer)
├── conversations.py          # tabla `conversations`: touch, list, exists, delete
└── cli.py                    # argparse: chat, list, delete

tests/
├── conftest.py
├── unit/                     # catálogo, validación, enrutado, nodos con modelo falso, config
└── integration/              # persistencia, retomar, aislamiento, borrar (Postgres)

evals/
├── datasets/                 # casos en JSON por historia de usuario
├── baselines/                # resultados de referencia por SC (principio III)
├── conftest.py               # juez DeepEval contra EVAL_LLM_* (endpoint compatible OpenAI)
└── test_*.py                 # una suite por grupo de criterios SC

docs/learning/
└── 001-conversational-core.md
```

**Structure Decision**: proyecto único con layout `src/`. Se evita que los tests importen por
accidente el código sin instalar y es el estándar recomendado por `uv` y PyPA. Los paquetes son
por dominio (`agent`, `catalog`) y no por capa técnica (`models/`, `services/`): así cada
carpeta responde a "¿de qué trata?", que escala mejor cuando lleguen `rag/` (Fase 2) y `api/`
(Fase 3).

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| Principio IV: sin escáneres de LLM Guard en esta fase | LLM Guard está planificado para la Fase 4 (calidad); sus modelos de detección pesan y ocupan RAM, y en esta fase no hay contenido externo (ni RAG ni web), solo texto del usuario | Integrarlo ya adelantaría la Fase 4 sin poder medir su efecto. Mitigación ahora: separación System/Human, salida estructurada, validación con listas cerradas y evals de manipulación (SC-006). Se revisa al empezar la Fase 2, cuando entra contenido externo |
