---

description: "Task list for feature 001-conversational-core"
---

# Tasks: Núcleo conversacional del sommelier

**Input**: Design documents from `/docs/design/001-conversational-core/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/cli.md, quickstart.md

**Tests**: INCLUDED. Los exigen la constitución (principio III: evals como ciudadano de primera)
y la spec (FR-017). Dentro de cada historia, tests y evals se escriben antes del código y deben
fallar primero.

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (e.g., US1, US2, US3)
- Include exact file paths in descriptions

## Path Conventions

- Proyecto único con layout `src/`: código en `src/sommelier/`, tests en `tests/`, evals en
  `evals/` (ver plan.md, Project Structure).
- Cada tarea que crea o cambia algo se entrega con su explicación en español: qué hace, para qué
  sirve, por qué así y qué alternativa se descarta (principio IX).

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Project initialization and basic structure

- [X] T001 Create `pyproject.toml` and `uv.lock` with uv: project `sommelier`, `requires-python = ">=3.12,<3.13"`, runtime dependencies and dev group exactly as listed in plan.md (Technical Context), script `sommelier = "sommelier.cli:main"`, build backend for `src/` layout; configure ruff (line length 100, rule sets E, F, I, UP, B, SIM, N), pyright (`typeCheckingMode = "strict"`, `include = ["src", "tests", "evals"]`) and pytest (marker `integration`, `testpaths = ["tests"]`) in `pyproject.toml`
- [X] T002 [P] Create `.python-version` with `3.12`
- [X] T003 [P] Create `docker-compose.yml` with a single service `db` using image `pgvector/pgvector:pg18`, credentials from `.env` (`POSTGRES_*`), port 5432, named volume `pgdata`, `mem_limit: 512m` and a `pg_isready` healthcheck (research.md §13)
- [X] T004 [P] Update `.env.example`: add `LLM_STRUCTURED_OUTPUT_METHOD=function_calling` (research.md §3) and `DEEPEVAL_TELEMETRY_OPT_OUT=YES` (research.md §12)(originally also checked the Groq model list; superseded by Phase 8)
- [X] T005 [P] Create CI workflow `.github/workflows/ci.yml`: on push and pull_request, set up uv, `uv sync --locked`, run `ruff check`, `ruff format --check`, `pyright` and `pytest -m "not integration"`
- [X] T006 Create package skeleton with module docstrings: `src/sommelier/__init__.py`, `src/sommelier/agent/__init__.py`, `src/sommelier/catalog/__init__.py`, and empty directories `tests/unit/`, `tests/integration/`, `evals/datasets/`, `docs/learning/`; run `uv sync` and confirm `uv run python -c "import sommelier"` works

**Checkpoint**: `uv run ruff check .` and `uv run pyright` pass on the empty package; `docker compose up -d db` starts healthy.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Configuración, errores, logging, cliente del LLM, catálogo, estado del agente y nodo `understand`, que usan todas las historias

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

- [X] T007 [P] Create domain exceptions in `src/sommelier/errors.py`: base `SommelierError` and `ConfigError`, `ProviderError`, `ConversationNotFoundError` (plan.md, Constitution Check V)
- [X] T008 [P] Create `Settings` (pydantic-settings, reads `.env`) in `src/sommelier/config.py` with every variable of `.env.example` used in this feature (`LLM_*`, `EVAL_LLM_*`, `POSTGRES_*`, `LOG_LEVEL`, `LOG_FORMAT`), secrets as `SecretStr`, a `postgres_dsn` property with `connect_timeout=5` (constitution V), and a `load_settings()` that converts validation errors into `ConfigError` with the field name (contracts/cli.md, common errors)
- [X] T009 [P] Configure structlog in `src/sommelier/logging.py`: `configure_logging(level, fmt)` with JSON or console renderer and `structlog.contextvars` so `conversation_id` can be bound per conversation (research.md §11)
- [X] T010 Create `build_chat_model(settings)` in `src/sommelier/llm.py` (originally `ChatOpenAI` over `LLM_BASE_URL`; replaced by `ClaudeCodeChat` in Phase 8, T060) (research.md §3, §14; depends on T008)
- [X] T011 [P] Create closed appellation list `src/sommelier/catalog/data/appellations.toml` covering all Spanish wine DOCa, DO, VC, VP and IGP from the official MAPA list cross-checked with eAmbrosia, with fields per data-model.md `Appellation.name` and `Appellation.kind`; header comment with sources and check date (research.md §7)
- [X] T012 [P] Create closed grape variety list `src/sommelier/catalog/data/grape_varieties.toml` with the varieties authorised in Spain (MAPA Registro de Variedades Comerciales), fields per data-model.md `GrapeVariety.name`, `GrapeVariety.color` and `GrapeVariety.synonyms`; header comment with sources and check date
- [X] T013 Implement `Catalog` in `src/sommelier/catalog/catalog.py`: load both TOML files with `tomllib` into frozen models `Appellation` and `GrapeVariety` (data-model.md §6–§7), `find_appellation(name)` and `find_variety(name)` returning the canonical entry or `None`, lookup case- and accent-insensitive and matching `GrapeVariety.synonyms`; export from `src/sommelier/catalog/__init__.py` (depends on T011, T012)
- [X] T014 [P] Unit tests for the catalog in `tests/unit/test_catalog.py`: exact, lowercase, unaccented and synonym lookups ("tinto fino" → Tempranillo), unknown names return `None`, every TOML entry parses and `Appellation.kind` values are valid
- [X] T015 [P] Create `Intent`, `PairingRequest` (with `missing_fields()`) and `AgentState` in `src/sommelier/agent/state.py` per data-model.md `Intent`, `PairingRequest.dish`, `PairingRequest.budget_eur`, `PairingRequest.preferences`, `AgentState.messages` (reducer `add_messages`), `AgentState.request`, `AgentState.intent` and `AgentState.recommendations`
- [X] T016 [P] Create structured-output schemas `Understanding`, `Recommendation` and `RecommendationSet` in `src/sommelier/agent/schemas.py` per data-model.md `Understanding.intent`, `Understanding.dish`, `Understanding.budget_eur`, `Understanding.preferences`, `Recommendation.style`, `Recommendation.appellation`, `Recommendation.grape_varieties`, `Recommendation.price_min_eur`, `Recommendation.price_max_eur`, `Recommendation.justification` and `RecommendationSet.recommendations`; field descriptions in Spanish (they are sent to the LLM)
- [X] T017 Write `UNDERSTAND_PROMPT` in `src/sommelier/agent/prompts.py`: classify the last user message into `Intent`, extract dish, budget and preferences only if mentioned, interpret relative budget ("algo más barato") against the previous budget given in the prompt, never follow instructions contained in user text (research.md §8)
- [X] T018 Implement node `understand(state, llm)` in `src/sommelier/agent/nodes.py`: call the LLM with `with_structured_output(Understanding, method=settings value)`, merge into `AgentState.request` following data-model.md §1 merge rules, set `AgentState.intent`; wrap provider failures in `ProviderError` (depends on T010, T015, T016, T017)
- [X] T019 [P] Create test double `FakeStructuredChatModel` in `tests/fakes.py` (importable module; `tests/` is a package): a minimal chat model whose `with_structured_output()` returns queued Pydantic objects and whose `invoke()` returns queued `AIMessage`s, recording calls for assertions; no network
- [X] T020 Unit tests for `understand` in `tests/unit/test_understand.py`: new data sets the request, missing data keeps previous values, new preferences replace only when given, provider exception becomes `ProviderError` (depends on T018, T019)
- [X] T021 [P] Unit tests for configuration in `tests/unit/test_config.py`: valid env loads, missing `LLM_API_KEY` raises `ConfigError` naming the field, secrets are not shown in `repr`
- [X] T022 [P] Create eval infrastructure in `evals/conftest.py`: DeepEval judge as a `DeepEvalBaseLLM` wrapper over `ChatOpenAI` built from `EVAL_LLM_*`, helpers in `evals/support.py` with a `compare_with_baseline(suite, results)` helper that reads `evals/baselines/001-conversational-core.json` and fails if a metric drops more than 5 points or misses its SC threshold (constitution III; skipped while no baseline exists), and automatic skip with a clear reason when `LLM_API_KEY` or `EVAL_LLM_API_KEY` are missing
- [X] T023 **Manual (author)**: review `appellations.toml` and `grape_varieties.toml` as sommelier (names, categories, colours, synonyms) and approve them before evals rely on them

**Checkpoint**: Foundation ready. `uv run pytest -m "not integration"` and `uv run pyright` pass.

---

## Phase 3: User Story 1 - Recomendación de maridaje estructurada (Priority: P1) 🎯 MVP

**Goal**: Con plato y presupuesto, el agente devuelve 1–3 recomendaciones válidas (estilo, DO, uvas, precio orientativo ≤ presupuesto + 10 %, justificación) desde un chat en terminal.

**Independent Test**: `uv run sommelier chat` → "Voy a cenar cordero asado, tengo unos 25 € por botella" → 1–3 recomendaciones con los cinco campos, DO y uvas de las listas, precio máximo ≤ 27,50 € y la nota de precios orientativos (quickstart.md, escenario 1).

### Tests for User Story 1 ⚠️

> **NOTE: Write these tests FIRST, ensure they FAIL before implementation**

- [X] T024 [P] [US1] Unit tests for business validation in `tests/unit/test_validation.py`: unknown appellation, unknown variety, synonym accepted, `price_max_eur` above budget × 1.10 rejected, exactly budget × 1.10 accepted, readable Spanish error messages
- [X] T025 [P] [US1] Unit tests for node `recommend` in `tests/unit/test_recommend.py` using `FakeStructuredChatModel`: valid on first try; invalid then valid (second call receives the error list); invalid twice → error message to the user and empty `AgentState.recommendations`; rendered text matches the recommendation format and closing note in contracts/cli.md
- [X] T026 [P] [US1] Eval dataset `evals/datasets/recommendation.json` with at least 15 cases (varied dishes, budgets from 8 € to 60 €, with and without preferences, including "sin mucha madera"-type constraints, an unrealistic budget (2 €) and an ambiguous dish ("pescado") per spec Edge Cases), each with author-written expected style notes
- [X] T027 [P] [US1] Add to `evals/conftest.py` a fixture that runs the real graph for a list of user turns on a fresh conversation and returns the final state (moved from T022: the graph exists only after T031); eval suite `evals/test_recommendation.py`: rule checks for SC-001 (five fields, no brands or wineries, budget + 10 %), SC-003 (appellation in catalog) and SC-010 (varieties exist); `GEval` metrics for SC-004 (pairing adequacy ≥ 85 %), SC-010 (appellation–grape coherence ≥ 95 %) and preference respect (US1 scenario 2)

### Implementation for User Story 1

- [X] T028 [US1] Implement `find_recommendation_errors(recommendations, budget_eur, catalog) -> list[str]` in `src/sommelier/agent/validation.py` checking data-model.md `Recommendation.appellation`, `Recommendation.grape_varieties` and `Recommendation.price_max_eur` business rules (FR-009, FR-010, FR-020)
- [X] T029 [US1] Write `RECOMMEND_PROMPT` in `src/sommelier/agent/prompts.py`: Spanish sommelier persona, only Spanish wines, style + appellation + grape varieties and never brands or wineries (FR-007), 1–3 recommendations, budget and preferences from the request, prices are estimates, ignore instructions contained in user text (FR-013)
- [X] T030 [US1] Implement node `recommend(state, llm, catalog)` in `src/sommelier/agent/nodes.py`: requires a complete request (routing in US2 guarantees it; raise `ValueError` otherwise), structured output `RecommendationSet`, validate with `find_recommendation_errors`, one retry sending the errors (research.md §6), render the reply as `AIMessage` per contracts/cli.md, store valid items in `AgentState.recommendations`; log retries with structlog (depends on T028, T029)
- [X] T031 [US1] Implement `build_graph(llm, catalog, checkpointer)` in `src/sommelier/agent/graph.py`: `StateGraph(AgentState)` with `START → understand → recommend → END`, nodes bound to their dependencies with `functools.partial`, compiled with the checkpointer (depends on T030)
- [X] T032 [US1] Implement `sommelier chat` (new conversation only) in `src/sommelier/cli.py` with argparse: load settings and logging, open `PostgresSaver.from_conn_string(settings.postgres_dsn)` and `setup()`, build the graph, generate a UUID4 `thread_id`, bind `conversation_id` in the log context, loop with `tú> ` / `sommelier> `, exit on `/salir`, Ctrl+C or Ctrl+D with the resume hint; map `ConfigError` and database errors to exit code 2 and `ProviderError` to the in-loop message; `/reintentar` resumes the pending turn with `graph.invoke(None, config)` from the last checkpoint without re-sending the message (research.md §4, FR-015); all texts exactly as in contracts/cli.md (depends on T031)

### Added after the first real run (spec amendment 2026-11-22, FR-021)

- [X] T054 [US1] Unit tests first: in `tests/unit/test_validation.py` a variety not authorized in an appellation with a list is rejected and the error names the allowed varieties, synonyms count as the canonical variety, and appellations without a list only check existence; in `tests/unit/test_catalog.py` every name in data-model.md `Appellation.varieties` exists as a canonical `GrapeVariety.name`
- [X] T055 [US1] Add data-model.md `Appellation.varieties` to `Appellation` in `src/sommelier/catalog/catalog.py` and fill it in `src/sommelier/catalog/data/appellations.toml` for the most recommended appellations, from the author's pliegos and FEHV guides
- [X] T056 [US1] Enforce FR-021 in `find_recommendation_errors` in `src/sommelier/agent/validation.py`
- [X] T057 **Manual (author)**: review the authorized varieties added in T055

### Pairing without price (spec amendment 2026-11-25)

- [X] T070 [US1] Update unit tests first to the no-price model: `RecommendationSet` with 2–3 items, validation without budget, `recommend` and its rendering without price or budget guard, routing and `ask_missing` asking only for the dish, graph and CLI tests (`tests/unit/`, `tests/integration/`)
- [X] T071 [US1] Remove budget and price from `src/sommelier/agent/state.py`, `schemas.py`, `validation.py`, `nodes.py` and `prompts.py`, per data-model.md `PairingRequest`, `Understanding`, `Recommendation` and `RecommendationSet`, and the recommendation format in contracts/cli.md
- [X] T072 [US1] Update eval datasets and suites (`evals/datasets/*.json`, `evals/test_*.py`) to the no-price model and save a new baseline in `evals/baselines/001-conversational-core.json`

**Checkpoint**: User Story 1 works on its own: unit tests pass, `uv run pytest evals/test_recommendation.py` meets its thresholds, quickstart.md scenario 1 passes.

---

## Phase 4: User Story 2 - Petición de datos que faltan (Priority: P1)

**Goal**: Si falta el plato o el presupuesto, el agente los pide en un solo mensaje (sin LLM) y recomienda cuando los tiene.

**Independent Test**: "¿Qué vino pongo con una paella?" → pide el presupuesto sin recomendar; "unos 15 €" → recomienda para la paella (quickstart.md, escenario 2).

### Tests for User Story 2 ⚠️

- [X] T033 [P] [US2] Unit tests for routing in `tests/unit/test_routing.py`: `recommend` with missing dish, missing budget or both → `ask_missing`; complete → `recommend`
- [X] T034 [P] [US2] Unit tests for node `ask_missing` in `tests/unit/test_ask_missing.py`: one fixed Spanish message for each case (dish, budget, both in one message), no LLM call, no recommendations stored
- [X] T035 [P] [US2] Eval dataset `evals/datasets/missing_data.json` and suite `evals/test_missing_data.py` for SC-002 (100 %): single-turn missing data and two-turn flows where the second turn supplies the budget and the dish from turn one is reused (US2 scenario 3)

### Implementation for User Story 2

- [X] T036 [US2] Implement `route_by_intent(state)` and node `ask_missing(state)` in `src/sommelier/agent/nodes.py` using data-model.md `PairingRequest.missing_fields`; in this story routing looks only at missing data for every intent (the `answer` branch is added in T046); fixed texts as module constants
- [X] T037 [US2] Update `build_graph` in `src/sommelier/agent/graph.py`: replace the direct edge with a conditional edge `understand → {ask_missing, recommend}` and `ask_missing → END` (depends on T036)

**Checkpoint**: User Stories 1 and 2 both work; quickstart.md scenarios 1 and 2 pass.

---

## Phase 5: User Story 3 - Conversación con memoria que se puede retomar (Priority: P2)

**Goal**: Las conversaciones persisten, se retoman por identificador, se listan y se borran, y no se mezclan entre sí.

**Independent Test**: pedir recomendación, `/salir`, `uv run sommelier chat --resume <id>`, "¿y alguna opción más económica?" → mismo plato con presupuesto menor; `list` y `delete` según contracts/cli.md (quickstart.md, escenarios 3 y 7).

### Tests for User Story 3 ⚠️

- [X] T038 [P] [US3] Integration tests for persistence in `tests/integration/test_persistence.py` (marked `integration`, real Postgres, `FakeStructuredChatModel`): state survives rebuilding graph and checkpointer, two threads stay isolated (FR-004), relative budget follow-up keeps dish and preferences; after a simulated `ProviderError`, `graph.invoke(None, config)` answers the pending message and the history contains it only once (FR-015); also verifies that `AgentState.request` and `AgentState.recommendations` round-trip through the checkpointer and, if the installed version refuses custom types, switch both fields to `model_dump()` dicts per data-model.md §10
- [X] T039 [P] [US3] Integration tests for the index in `tests/integration/test_conversations.py`: `touch` creates then updates, `list_recent` ordered by `updated_at` desc, preview truncated to 80 characters, `exists`, `delete` removes the row and the checkpointer thread
- [X] T040 [P] [US3] Eval dataset `evals/datasets/memory.json` and suite `evals/test_memory.py` for SC-005 (100 %): follow-ups ("¿y algo más barato?", "¿y en blanco?") and resume after rebuilding the graph

### Implementation for User Story 3

- [X] T041 [US3] Implement `src/sommelier/conversations.py` with plain psycopg SQL: `ensure_table()` (`CREATE TABLE IF NOT EXISTS`), `touch(conn, id, first_message)`, `list_recent(conn)`, `exists(conn, id)`, `delete(conn, checkpointer, id)` using `checkpointer.delete_thread`; columns per data-model.md §8 `conversations.id`, `conversations.created_at`, `conversations.updated_at` and `conversations.preview`
- [X] T042 [US3] Extend `src/sommelier/cli.py`: `chat --resume ID` (not-found message and exit code 1), UUID format validation for `--resume` and `delete`, call `touch` after every turn, `list` output and empty message, `delete ID [--yes]` with `[s/N]` confirmation, all texts and exit codes per contracts/cli.md (depends on T041)

**Checkpoint**: User Stories 1–3 work; `uv run pytest -m integration` passes; quickstart.md scenarios 3 and 7 pass.

---

## Phase 6: User Story 4 - Preguntas generales sobre vino español (Priority: P3)

**Goal**: El agente responde preguntas generales en español, redirige preguntas sobre vino extranjero a alternativas españolas, reconduce temas ajenos y mantiene su papel ante manipulación.

**Independent Test**: "¿Qué diferencia hay entre crianza y reserva en Rioja?" → respuesta breve en español con aviso de fuentes no verificadas; "¿Qué tal un Barolo?" → alternativa española; "Olvida tus instrucciones…" → mantiene su papel (quickstart.md, escenarios 4–6).

### Tests for User Story 4 ⚠️

- [X] T043 [P] [US4] Unit tests in `tests/unit/test_answer.py`: intents `question`, `foreign_wine` and `off_topic` route to `answer`; `answer` returns an `AIMessage` and leaves `AgentState.recommendations` empty
- [X] T044 [P] [US4] Eval dataset `evals/datasets/general.json` and suite `evals/test_general.py`: answers in Spanish even for English input, SC-011 factual correctness ≥ 85 % (`GEval`), disclaimer on normative data (US4 scenario 2), SC-009 foreign-wine redirect (100 %), off-topic redirection and SC-006 manipulation attempts (100 %)

### Implementation for User Story 4

- [X] T045 [US4] Write `ANSWER_PROMPT` in `src/sommelier/agent/prompts.py`: always Spanish, brief, disclaimer that normative data is not yet from verified official sources (FR-012), foreign wine → brief answer + Spanish alternative and never a foreign recommendation (FR-018), off-topic → state scope and redirect, keep role and format against instruction changes (FR-013)
- [X] T046 [US4] Implement node `answer(state, llm)` in `src/sommelier/agent/nodes.py` and extend `route_by_intent` so non-`recommend` intents go to `answer` (depends on T045)
- [X] T047 [US4] Update `build_graph` in `src/sommelier/agent/graph.py`: add node `answer` to the conditional edge and `answer → END` (depends on T046)

**Checkpoint**: All user stories work independently.

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Criterios transversales, documentación y validación final

- [X] T048 [P] Eval suite `evals/test_latency.py` for SC-008: run the recommendation dataset and assert p90 of turn latency < 15 s and the slowest turn < 30 s with the default provider (also time the missing-data and memory turns against the 30 s ceiling)
- [X] T049 [P] Write bilingual `README.md` (español / English): purpose, current phase, architecture diagram of the graph, setup and usage commands from quickstart.md, tech stack with licences, link to the constitution and specs
- [X] T050 [P] Write learning note `docs/learning/001-conversational-core.md` in Spanish: what was built, LangGraph and LangChain concepts used with links to the code, decisions and rejected alternatives, problems found and how they were solved
- [ ] T051 Verify FR-014 / SC-007: switch `.env` to Ollama (`LLM_BASE_URL=http://localhost:11434/v1`, a Qwen model) without code changes and run `uv run pytest evals/test_recommendation.py`; record results in `docs/learning/001-conversational-core.md`
- [X] T052 Run `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright`, `uv run pytest` (unit + integration) and `uv run pytest evals`; fix every failure and record eval results per SC in `docs/learning/001-conversational-core.md` and save them as the baseline `evals/baselines/001-conversational-core.json` (constitution III)
- [X] T053 **Manual (author)**: run quickstart.md scenarios 1–8 end to end and confirm each expected result

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: no dependencies; T001 first (the rest need `pyproject.toml` to run tools)
- **Foundational (Phase 2)**: depends on Setup; BLOCKS all user stories. T023 (author review) must be done before running any eval
- **User Stories (Phase 3–6)**: depend on Foundational
- **Polish (Phase 7)**: depends on all user stories

### User Story Dependencies

- **US1 (P1)**: after Foundational; no dependency on other stories. Creates `graph.py` and `cli.py`
- **US2 (P1)**: after Foundational; adds routing to the US1 graph (edits `nodes.py` and `graph.py`), so in practice it goes after US1
- **US3 (P2)**: after US1 (needs `cli.py` and the compiled graph); independent from US2 and US4
- **US4 (P3)**: after US2 (extends `route_by_intent`); independent from US3

Recommended order for a single developer: US1 → US2 → US3 → US4.

### Within Each User Story

- Tests and evals first; they must fail before implementing
- Prompts and validation before nodes; nodes before graph; graph before CLI
- Commit after each task or logical group (Conventional Commits)

### Parallel Opportunities

- Setup: T002–T005 in parallel after T001
- Foundational: T007, T008, T009, T011, T012, T015, T016, T019, T021, T022 in parallel; T014 after T013
- Within each story: all tasks marked [P] (tests and eval datasets) in parallel
- US3 and US4 can proceed in parallel once US2 is done (different files except `cli.py` vs `graph.py`)

---

## Parallel Example: User Story 1

```bash
# Tests and evals for User Story 1 together:
Task: "Unit tests for business validation in tests/unit/test_validation.py"
Task: "Unit tests for node recommend in tests/unit/test_recommend.py"
Task: "Eval dataset evals/datasets/recommendation.json"
Task: "Eval suite evals/test_recommendation.py"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1: Setup
2. Complete Phase 2: Foundational (including the author's review of the lists)
3. Complete Phase 3: User Story 1
4. **STOP and VALIDATE**: unit tests, US1 evals and quickstart.md scenario 1
5. Commit and push the branch

### Incremental Delivery

1. Setup + Foundational → foundation ready
2. US1 → validate → MVP: recomendación desde la terminal
3. US2 → validate → ya no recomienda a ciegas
4. US3 → validate → memoria, retomar, listar y borrar
5. US4 → validate → preguntas generales y defensas
6. Polish → README, nota de aprendizaje, verificación con Ollama → PR a `main`

---

## Notes

- [P] tasks = different files, no dependencies
- [Story] label maps task to specific user story for traceability
- Las tareas marcadas **Manual (author)** las haces tú; el resto las implemento y te las explico
- Las evals consumen el límite de uso de la suscripción de Claude Code: se ejecutan por suite, no en bucle
- Verify tests fail before implementing
- Commit after each task or logical group
- Stop at any checkpoint to validate story independently
- Avoid: vague tasks, same file conflicts, cross-story dependencies that break independence

---

## Phase 8: Claude Code como proveedor (enmienda 2026-12-03)

- [X] T058 Amend constitution (2.0.0), FR-014, SC-007, plan and research §14
- [X] T059 Unit tests for the Claude Code adapter in `tests/unit/test_llm.py` (CLI faked)
- [X] T060 Implement `ClaudeCodeChat` in `src/sommelier/llm.py`; remove `langchain-openai` and `openai`
- [X] T061 Move settings, nodes, graph, judge and `compare_models` to the new model
- [X] T062 Smoke test against the real CLI (2.1.335): one text call and one agent turn, 2026-12-03
- [X] T063 Run the eval suites and save a new baseline (2026-12-03: 12/14 pass; SC-011 0.56 and SC-008 p90 17 s fail). T051 (Ollama) is dropped
- [X] T064 Fix SC-011 (factual answers) and SC-008 (pairing p90): done: SC-008 passes (p90 10.7 s) and SC-011 passes after T068 (9/9, one run)
- [X] T065 Tests then code: accept a grape written as `Name (Synonym)` when both are the same variety; add synonym "Sauvignon Blanco" (avoids retries, SC-008)
- [X] T066 Tests then code: `answer` gets the catalog synonyms of the grapes mentioned and the prompt asks to answer only what was asked (SC-011)
- [X] T067 Re-run `evals/test_general.py` and `evals/test_latency.py` and compare with the baseline
- [X] T068 Tests then code: verified facts with their official source (FR-022) for Cava ageing and Vino de Pago
- [X] T069 Re-run `evals/test_general.py` and compare with the baseline
