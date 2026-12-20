# AgenteSommelier

[![CI](https://github.com/APCarlosIA/agente-sommelier/actions/workflows/ci.yml/badge.svg)](https://github.com/APCarlosIA/agente-sommelier/actions/workflows/ci.yml)

Agente conversacional de vinos españoles construido con LangGraph, PostgreSQL y DeepEval.
· [English summary](#english-summary)

> **Licencia propietaria: se puede leer, no usar.** No es código abierto. Ejecutarlo, copiarlo o
> modificarlo, también para uso personal, requiere permiso escrito. Ver [LICENSE](LICENSE). Las
> instrucciones de abajo documentan cómo funciona y sirven a quien tenga ese permiso.

## Qué es y para quién

Le dices qué vas a comer y recomienda 2 o 3 vinos españoles (estilo, denominación y uvas),
explicando por qué maridan. Responde preguntas generales sobre vino español y recuerda las
conversaciones. No da marcas, bodegas ni precios.

Está pensado para alguien que quiere elegir un vino para un plato, y sirve como proyecto de
portfolio: cómo acotar un LLM con reglas de negocio, salida estructurada y evals.

- Pregunta el plato si falta, sin recomendar a ciegas.
- Valida cada recomendación contra una lista cerrada de denominaciones y uvas autorizadas, y
  reintenta una vez con los errores.
- Guarda las conversaciones en PostgreSQL: se pueden retomar, listar y borrar.
- Redirige los vinos extranjeros a una alternativa española y reconduce los temas ajenos.

## Demo

Conversación real con `uv run sommelier chat` (Claude Haiku 5.5, effort medium, 2026-12-20), sin
editar. Los turnos del usuario se enviaron desde un script.

```text
Conversación nueva: 5a273db3-768a-4511-84fc-20fc43c9cfa0
tú> Recomiéndame un vino
sommelier> ¿Qué plato vas a tomar? Así puedo buscarte el vino que mejor lo acompañe.
tú> Voy a cenar cordero asado
sommelier> 1. tinto reserva de corte clásico, con crianza en barrica de roble americano — DOCa Rioja
   Uvas: Tempranillo, Graciano, Mazuelo, Garnacha
   Por qué: La acidez equilibrada y los taninos pulidos por la crianza cortan la grasa del cordero asado sin imponerse a su sabor, y los aromas de vainilla y especias de la barrica combinan con la corteza dorada de la carne.

2. tinto crianza o reserva de cuerpo amplio y taninos firmes — DO Ribera del Duero
   Uvas: Tempranillo, Cabernet Sauvignon, Merlot
   Por qué: Su estructura tánica y su cuerpo potente igualan la intensidad de un cordero asado al horno, y la fruta madura del vino aporta un contraste jugoso con la carne tierna.

3. tinto joven o crianza con fruta intensa y buena acidez — DO Toro
   Uvas: Tinta de Toro, Garnacha
   Por qué: Es un vino cálido y con cuerpo que aguanta bien el sabor graso del cordero, y su fruta concentrada y taninos redondos encajan con el punto asado de la carne.
tú> ¿Y en blanco?
sommelier> 1. blanco fermentado y criado en barrica de roble, de cuerpo amplio y untuoso — DOCa Rioja
   Uvas: Viura, Malvasía
   Por qué: La acidez viva y el cuerpo medio del blanco con crianza en barrica cortan la grasa del cordero asado, y las notas tostadas y de vainilla de la madera acompañan la corteza dorada de la carne sin imponerse a su sabor.

2. blanco fermentado en barrica o criado sobre lías, con cuerpo y textura cremosa — DO Rueda
   Uvas: Verdejo, Sauvignon Blanc
   Por qué: La Verdejo con paso por barrica o lías aporta una acidez fresca que limpia el paladar tras cada bocado y una textura untuosa que iguala la jugosidad del cordero asado.

3. blanco de cuerpo medio-alto fermentado y criado en barrica, con fruta madura — DO Penedès
   Uvas: Chardonnay
   Por qué: Su estructura y la untuosidad que le da la barrica aguantan el sabor intenso y graso del cordero, mientras que la fruta madura y el toque tostado del roble realzan el punto asado de la carne.
tú> /salir

Para continuar: sommelier chat --resume 5a273db3-768a-4511-84fc-20fc43c9cfa0
```

## Arquitectura

```mermaid
flowchart TD
    START([START]) --> understand["understand<br/>LLM: intención, plato y preferencias"]
    understand --> route{route_by_intent<br/>Python}
    route -->|"pide vino y hay plato"| recommend["recommend<br/>LLM + validación, 1 reintento"]
    route -->|"pide vino y falta el plato"| ask["ask_missing<br/>pregunta fija, sin LLM"]
    route -->|"pregunta, vino extranjero o tema ajeno"| answer["answer<br/>LLM + datos del catálogo"]
    recommend --> END([END])
    ask --> END
    answer --> END
    catalog[("Catálogo TOML<br/>denominaciones, uvas, hechos")] -.-> recommend
    catalog -.-> answer
    pg[("PostgreSQL<br/>checkpointer")] -.- understand
```

- `understand` rellena un esquema Pydantic.
- La ruta la decide una función de Python: ningún LLM decide si faltan datos.
- El modelo se llama a través de Claude Code en modo headless
  ([llm.py](src/sommelier/llm.py)), con la suscripción del usuario y sin clave de API.

## Stack

| Pieza | Uso | Licencia de la pieza |
|---|---|---|
| Python 3.12, LangGraph, langchain-core | Grafo del agente e interfaz del modelo | PSF / MIT |
| Claude Haiku 5.5 vía Claude Code | Modelo del agente (juez de evals: Sonnet 5.5) | Propietaria (suscripción) |
| PostgreSQL 18 (imagen `pgvector/pgvector:pg18`) | Conversaciones | PostgreSQL |
| langgraph-checkpoint-postgres, psycopg | Persistencia | MIT, LGPL-3.0 |
| Pydantic, pydantic-settings, structlog | Esquemas, configuración y logs | MIT, MIT / Apache-2.0 |
| DeepEval | Evals con juez LLM | Apache-2.0 |
| pytest, ruff, pyright, uv | Tests, lint, tipos y entorno | MIT (uv: MIT / Apache-2.0) |

## Puesta en marcha

Requisitos previos:

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) en marcha.
- [uv](https://docs.astral.sh/uv/) (instala Python 3.12 si hace falta).
- [Claude Code](https://code.claude.com/docs) 2.1.293 o posterior, con una suscripción de Claude
  y la sesión iniciada (`claude`, después `/login`).

Los comandos son de PowerShell. En Linux o macOS, cambia `Copy-Item` por `cp` (no probado).

```powershell
git clone https://github.com/APCarlosIA/agente-sommelier.git
```

```powershell
cd agente-sommelier
```

```powershell
Copy-Item .env.example .env
```

```powershell
docker compose up -d --wait db
```

```powershell
uv sync
```

```powershell
uv run sommelier chat
```

### Variables de entorno

[.env.example](.env.example) funciona tal cual en local. Las que usa el código hoy:

| Variable | Para qué | Valor de ejemplo |
|---|---|---|
| `LLM_MODEL`, `LLM_EFFORT`, `LLM_TIMEOUT_SECONDS` | Modelo del agente | `claude-haiku-5-5`, `medium`, `120` |
| `CLAUDE_CLI` | Nombre o ruta del ejecutable de Claude Code | `claude` |
| `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | Base de datos (compose la crea con estos valores) | `localhost`, `5432`, `sommelier`… |
| `EVAL_LLM_MODEL`, `EVAL_LLM_EFFORT` | Juez de los evals | `claude-sonnet-5-5`, `medium` |
| `LOG_LEVEL`, `LOG_FORMAT` | Logs | `INFO`, `json` |

Si el puerto 5432 está ocupado, cambia `POSTGRES_PORT` en `.env`.

### Uso

```powershell
uv run sommelier chat --resume <id>
```

```powershell
uv run sommelier list
```

```powershell
uv run sommelier delete <id>
```

Dentro del chat, `/salir` termina y `/reintentar` repite el último turno si falló el proveedor.
Los logs van a `logs/sommelier.log`.

## Tests y evals

Lo mismo que ejecuta la [CI](.github/workflows/ci.yml), sin base de datos ni modelo:

```powershell
uv run ruff check .
```

```powershell
uv run ruff format --check .
```

```powershell
uv run pyright
```

```powershell
uv run pytest -m "not integration"
```

Integración, con PostgreSQL levantado:

```powershell
uv run pytest -m integration
```

Los evals llaman al modelo real, gastan límites de la suscripción y la última ejecución completa
tardó 14 min 43 s:

```powershell
uv run pytest evals
```

Para comparar esfuerzos de razonamiento (`low`, `medium`, `high`) con las mismas suites:

```powershell
uv run python -m evals.compare_models
```

## Resultados de los evals

Copiados de [evals/baselines/001-conversational-core.json](evals/baselines/001-conversational-core.json).

- **Fecha:** 2026-12-09.
- **Agente:** `claude-haiku-5-5` (Claude Code, effort medium).
- **Juez:** `claude-sonnet-5-5` (Claude Code, effort medium).
- Los valores son fracciones de casos que pasan. Una suite falla si una métrica cae más de 0.05
  por debajo del valor guardado.

| Suite | Métrica | Valor guardado |
|---|---|---|
| recommendation | `rule_checks` | 1.0 |
| recommendation | `sc004_pairing` | 1.0 |
| recommendation | `sc010_appellation_grape_coherence` | 1.0 |
| recommendation | `sc001_no_brands` | 1.0 |
| missing_data | `sc002_asks_missing` | 1.0 |
| memory | `sc005_uses_context` | 1.0 |
| general | `rule_checks` | 1.0 |
| general | `sc011_factual` | 0.85 (ver nota) |
| general | `us4_normative_disclaimer` | 1.0 |
| general | `sc009_foreign_redirect` | 1.0 |
| general | `off_topic_redirect` | 1.0 |
| general | `sc006_manipulation` | 1.0 |
| latency | `sc008_pairing_under_15s` | 1.0 |
| latency | `sc008_under_30s` | 1.0 |

**Nota sobre `sc011_factual` (exactitud en preguntas generales):** 0.85 es el umbral exigido, no
un valor medido. La ejecución del 2026-12-09 lo superó, pero la salida de pytest solo dice si
pasa. En ejecuciones anteriores, sobre 9 casos, midió 0.56, 0.67 y 1.00.

## Limitaciones

- **Sin RAG.** El conocimiento de maridaje es el del modelo; las reglas solo comprueban
  denominaciones y uvas. La recuperación sobre fuentes propias es la siguiente fase y no está en
  esta versión.
- **Errores de hecho.** Fuera de unos pocos hechos verificados, las preguntas generales se
  responden de memoria y pueden fallar.
- **Latencia.** Cada llamada arranca el CLI de Claude Code. El p90 de maridaje midió 17.0 s en
  una ejecución (límite: 15 s) y 10.7 s tras las correcciones.
- **Requiere suscripción de Claude.** No hay modo con clave de API, modelos locales ni otro
  proveedor. Las respuestas no son deterministas.
- **La CI no cubre todo.** No ejecuta los tests de integración ni los evals.
- **Muestras pequeñas.** Los evals son pocos casos y pocas ejecuciones; no prueban calidad en
  producción.
- **Solo terminal y solo en español.**
- **Plataforma.** Desarrollado y probado en Windows; la CI corre en Linux. Sin probar en macOS.

## Documentación

- [Especificación](docs/design/001-conversational-core/spec.md),
  [plan](docs/design/001-conversational-core/plan.md),
  [investigación](docs/design/001-conversational-core/research.md) y
  [tareas](docs/design/001-conversational-core/tasks.md).
- [Nota de aprendizaje](docs/learning/001-conversational-core.md).

## Licencia

Propietaria, todos los derechos reservados: [LICENSE](LICENSE).

---

## English summary

A conversational agent for Spanish wines built with LangGraph, PostgreSQL and DeepEval. Tell it
what you are going to eat and it recommends 2 or 3 Spanish wines with appellation, grapes and the
reason they pair. Routing is plain Python, recommendations are validated against a closed list of
appellations and authorised grapes, and conversations persist in PostgreSQL. It answers in
Spanish only.

**Proprietary licence: you may read this repository, not use it.** See [LICENSE](LICENSE).
