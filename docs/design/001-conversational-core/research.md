# Research: Núcleo conversacional del sommelier

**Feature**: `001-conversational-core` | **Date**: 2026-11-18 | **Plan**: [plan.md](plan.md)

Cada decisión sigue el formato Decisión / Por qué / Alternativas descartadas (principio IX).
Versiones y licencias comprobadas en PyPI el 2026-11-18.

---

> **Enmienda 2026-11-25 (maridaje sin precio)**: se recomienda por el plato, 2 o 3 opciones,
> sin precio ni presupuesto (spec, sesión 2026-11-25). Donde este documento hable de
> presupuesto, precio o FR-009, queda sustituido por esa enmienda.

## 0. Conceptos previos (glosario para principiantes)

Antes de las decisiones, los conceptos que aparecen en todo el plan:

| Concepto | Qué es | Analogía de bodega |
|---|---|---|
| **LLM / modelo de chat** | Modelo de lenguaje al que se envían mensajes y devuelve texto | El enólogo al que consultas |
| **Endpoint compatible con OpenAI** | URL que acepta el mismo formato de petición que la API de OpenAI. Groq, Ollama y vLLM lo ofrecen | Un enchufe estándar: cualquier aparato encaja |
| **Mensajes** | Lista ordenada de turnos: `SystemMessage` (instrucciones fijas del agente), `HumanMessage` (usuario), `AIMessage` (respuesta del modelo) | El cuaderno de la conversación |
| **Salida estructurada** | Pedir al LLM que responda rellenando un modelo Pydantic en vez de texto libre; LangChain lo valida y devuelve un objeto Python | Una ficha de cata con casillas obligatorias |
| **Grafo (LangGraph)** | El agente dibujado como un diagrama de flujo: cajas (nodos) unidas por flechas (aristas) | El proceso de elaboración: vendimia → fermentación → crianza |
| **Estado** | Objeto tipado que recorre el grafo; cada nodo lo lee y devuelve los cambios | La ficha del lote que pasa de depósito en depósito |
| **Reducer** | Regla que dice cómo se combinan los cambios de un campo del estado. `add_messages` *añade* mensajes en lugar de sustituir la lista | "Anotar al final del cuaderno" frente a "arrancar la hoja" |
| **Nodo** | Función Python `(estado) -> cambios` | Un paso del proceso |
| **Arista condicional** | Función que mira el estado y decide a qué nodo ir | "Si falta el presupuesto, pregunta; si no, recomienda" |
| **Checkpointer** | Componente que guarda el estado completo tras cada paso, identificado por un `thread_id` | El libro de registro de bodega: cada lote, con su historial |
| **Thread** | Una conversación en el checkpointer; su `thread_id` es el identificador de conversación de la spec (FR-003) | El número de lote |

---

## 1. Orquestación: `StateGraph` explícito de LangGraph

- **Decisión**: construir el agente como un `StateGraph` propio con 4 nodos
  (`understand`, `ask_missing`, `recommend`, `answer`) y una arista condicional.
- **Por qué**: la spec exige comportamientos que *deben* cumplirse siempre, no "casi siempre":
  no recomendar si falta plato o presupuesto (FR-006), validar contra listas cerradas
  (FR-010, FR-020) y reintentar una vez (FR-011). En un grafo explícito esas reglas son código
  Python normal (una función de enrutado y una de validación) que se prueba con tests
  deterministas, y el LLM solo se usa donde aporta: entender el mensaje y redactar.
- **Alternativas descartadas**:
  - `create_agent` de LangChain v1 (agente ReAct prefabricado: el LLM decide en bucle qué
    herramienta llamar). Menos código, pero las reglas críticas quedarían a criterio del LLM y
    aprenderías menos de LangGraph. Lo usaremos cuando haya herramientas reales (Fase 2–3).
  - Un único prompt grande sin grafo: imposible garantizar FR-006 y reintentos de forma
    verificable.

## 2. Qué paquetes de LangChain usar

- **Decisión**: `langchain-core` (mensajes, interfaz común de modelos) y `langchain-openai`
  (`ChatOpenAI`). **No** se instala el paquete `langchain` completo en esta fase.
- **Por qué**: `langchain` v1 aporta sobre todo `create_agent` y middleware, que no usamos
  (decisión 1). Principio VIII: no añadir dependencias sin uso. Se añadirá cuando haga falta.
- **Alternativas descartadas**: `langchain-groq` / `langchain-ollama` (un paquete por
  proveedor): romperían FR-014, porque cambiar de proveedor obligaría a cambiar código.
  `ChatOpenAI` con `base_url` funciona con los tres.

## 3. Cliente del LLM y salida estructurada

- **Decisión**: `ChatOpenAI(base_url, api_key, model, temperature, timeout, max_retries=2)`
  construido desde la configuración. Salida estructurada con
  `with_structured_output(Schema, method="function_calling")`.
- **Por qué**: `function_calling` (el LLM "rellena" un esquema como si llamara a una función) es
  el método con soporte más amplio entre Groq, Ollama y vLLM. `json_schema` (modo estricto) es
  mejor cuando el proveedor lo soporta, pero el soporte varía por modelo en Groq.
  `max_retries=2` lo gestiona el cliente para errores de red y límites de uso (429), sin
  código propio.
- **Alternativas descartadas**: `json_schema` como valor fijo (falla en modelos sin soporte);
  pedir JSON en el prompt y parsearlo a mano (más código y más frágil).
- **Configuración**: `LLM_STRUCTURED_OUTPUT_METHOD` en `.env` para poder cambiar de método
  cambiando solo `.env` (principio I).
- **Revisión tras la primera ejecución real (2026-11-22)**: el valor por defecto pasa a
  `json_schema`. Con `function_calling`, `qwen/qwen3.8-27b` en Groq llegó a "llamar" a una
  herramienta inexistente (`Lies`) y Groq rechazó la petición con un 400 `tool_use_failed`. Con
  `json_schema` Groq ajusta la salida al esquema y el fallo no se repitió en 17 conversaciones.
  `function_calling` sigue disponible en `.env` para proveedores sin `json_schema`.
- **Modelo por defecto**: un Qwen open-weight servido por Groq con soporte de *tool calling*.
  El identificador exacto se comprueba en la tarea de configuración contra el listado de
  modelos de Groq de ese día (cambia con frecuencia) y se documenta en `.env.example`.
- **Revisión del modelo (2026-11-22)**, comparando los evals de US1 con el mismo juez:
  - Agente `qwen/qwen3.8-27b` (preview): 8/16 casos cumplen las reglas; el resto falla con
    "Failed to generate JSON" de forma intermitente.
  - Agente `openai/gpt-oss-20b` (Apache-2.0, producción): 15/16.
  - **Decisión**: agente `openai/gpt-oss-20b`; juez `openai/gpt-oss-120b` con
    `reasoning_effort=low`. El juez debe ser más capaz que el agente y nunca el mismo modelo.
  - Qwen sigue siendo el modelo previsto para inferencia local (Ollama/vLLM, fases 3 y 5).
- **Límite del juez**: los modelos de razonamiento cuentan su razonamiento dentro de los tokens
  de salida; con un tope bajo la respuesta del juez se corta a mitad del JSON.
- **SC-010 (coherencia DO + uva) hasta la Fase 2**: el juez se equivocó con la normativa
  (dio por no autorizadas Cabernet Sauvignon en Ribera del Duero y Mencía en Rías Baixas). Los
  casos que suspenda se presentan al autor, que da el veredicto final, como ya prevé la spec
  ("juez de referencia y revisión del autor"). La comprobación estricta llega con los pliegos.
- **Pasos del juez**: se escriben a mano (`evaluation_steps`); con solo un criterio, DeepEval
  generaba pasos incoherentes ("identifica las uvas citadas en la pregunta").

## 4. Memoria persistente: checkpointer de Postgres

- **Decisión**: `PostgresSaver` de `langgraph-checkpoint-postgres` (versión síncrona), con
  `thread_id` = identificador de conversación (UUID4). `setup()` crea sus tablas al arrancar.
  Borrar = `checkpointer.delete_thread(thread_id)`.
- **Fallo a mitad de turno (FR-015)**: LangGraph guarda el mensaje del usuario en el checkpoint
  antes de ejecutar los nodos. Si el LLM falla, `/reintentar` reanuda con
  `graph.invoke(None, config)` desde ese checkpoint, sin reenviar el mensaje (no se duplica).
  Si el usuario escribe otra cosa, se envía como mensaje nuevo.
- **Por qué**: cumple FR-002/FR-003/FR-004 sin código propio: LangGraph guarda y recupera el
  estado entero por `thread_id`, y Postgres ya es la base de datos del proyecto (Fase 2:
  pgvector).
- **Alternativas descartadas**: `InMemorySaver` (se pierde al cerrar: incumple FR-003);
  `SqliteSaver` (funciona, pero añade una segunda base de datos que habría que migrar);
  versión asíncrona `AsyncPostgresSaver` (la CLI es síncrona; se cambiará en la Fase 3 con
  FastAPI, un cambio pequeño y localizado en el módulo de construcción del grafo).

## 5. Listar conversaciones: tabla propia `conversations`

- **Decisión**: una tabla pequeña `conversations(id, created_at, updated_at, preview)`
  gestionada por nuestro código, que se actualiza en cada turno.
- **Por qué**: FR-016 pide listar con fecha y el inicio del primer mensaje. Las tablas del
  checkpointer son internas de LangGraph (su formato puede cambiar entre versiones) y guardan
  el estado serializado, no pensado para consultas. Una tabla propia es una consulta SQL
  trivial y estable.
- **Alternativas descartadas**: `checkpointer.list()` recorriendo todos los checkpoints
  (lento y acoplado al formato interno); un ORM como SQLAlchemy (demasiado para una tabla:
  psycopg y SQL directo bastan).

## 6. Validación de las recomendaciones y reintento

- **Decisión**: modelos Pydantic para la salida del LLM + una función pura
  `find_recommendation_errors(recommendations, budget, catalog) -> list[str]` que comprueba
  DO (FR-010), variedades (FR-020) y precio ≤ presupuesto × 1,10 (FR-009). Si hay errores, el
  nodo `recommend` reintenta **una vez** enviando los errores al LLM; si vuelve a fallar,
  responde con un mensaje de error comprensible (FR-011) sin guardar recomendaciones inválidas.
- **Por qué**: separar "pedir al LLM" de "comprobar reglas" hace que las reglas se prueben con
  tests unitarios sin LLM. Devolver al LLM la lista de errores concretos ("'DO Sierra de
  Toledo' no existe") suele bastar para que corrija en el segundo intento.
- **Alternativas descartadas**: validadores de Pydantic con contexto (mezcla reglas de negocio
  con el esquema y complica los mensajes de error); reintentos ilimitados (coste y latencia,
  SC-008).
- **Resuelve** la duda pendiente de la sesión de clarificación: **1 reintento**.

## 7. Listas cerradas: TOML versionado en el paquete

- **Decisión**: `appellations.toml` y `grape_varieties.toml` dentro de
  `src/sommelier/catalog/data/`, leídos con `tomllib` (biblioteca estándar). Comparación
  insensible a mayúsculas y tildes; las variedades admiten sinónimos.
- **Por qué**: TOML es legible y editable a mano (las revisas tú, como sommelier), admite
  listas (sinónimos) y no necesita dependencias. Se versiona con git: cada cambio queda
  registrado.
- **Fuentes**: listado oficial de DOP/IGP de vino del Ministerio de Agricultura (MAPA) y
  registro eAmbrosia de la UE para denominaciones; Registro de Variedades Comerciales del
  MAPA para variedades.
- **Alternativas descartadas**: tabla en Postgres (obliga a migraciones para editar una lista
  y a tener la base de datos levantada para tests unitarios; se hará en la Fase 2 junto a los
  pliegos); CSV (no admite listas de sinónimos limpiamente); YAML (necesita dependencia).

## 8. Comportamiento conversacional y defensas

- **Idioma**: el agente responde siempre en español, aunque el usuario escriba en otro idioma
  (principio VII). Resuelve la segunda duda pendiente de la clarificación.
- **Prompt injection (FR-013)**: instrucciones fijas solo en `SystemMessage`; el texto del
  usuario va siempre en `HumanMessage` y nunca se concatena en el prompt de sistema; la salida
  estructurada y la validación limitan lo que el LLM puede devolver. LLM Guard llega en la
  Fase 4 (ver Complexity Tracking del plan).
- **Clasificación**: el nodo `understand` clasifica la intención en `recommend`, `question`,
  `foreign_wine` u `off_topic` y extrae plato, presupuesto y preferencias, combinándolos con lo
  ya conocido en el estado (para "¿y algo más barato?").

## 9. Configuración

- **Decisión**: `pydantic-settings` (`BaseSettings`) lee `.env` y valida tipos al arrancar.
- **Por qué**: un error de configuración (p. ej. URL vacía) falla al inicio con un mensaje claro
  y no a mitad de conversación. Es de la misma familia que Pydantic (ya en el stack).
- **Alternativas descartadas**: `os.environ` + `python-dotenv` (sin validación ni tipos).

## 10. CLI

- **Decisión**: `argparse` (biblioteca estándar) con subcomandos `chat`, `list`, `delete`,
  expuesta como comando `sommelier` mediante `[project.scripts]` en `pyproject.toml`.
- **Por qué**: tres subcomandos simples no justifican una dependencia; la CLI es temporal hasta
  Gradio (Fase 3).
- **Alternativas descartadas**: Typer/Click (mejor experiencia, pero dependencia extra para algo
  temporal); Rich (formato bonito, no necesario).
- **Salida al usuario**: la CLI escribe con `print` solo en `cli.py`. Es interfaz, no logging:
  el principio V prohíbe `print` como sustituto del log, y todo el diagnóstico va a structlog.

## 11. Logging estructurado

- **Decisión**: `structlog` con salida JSON y `conversation_id` vinculado por contexto
  (`contextvars`) en cada línea de log.
- **Por qué**: cumple el principio V (JSON + identificador de correlación) en unas pocas líneas
  de configuración; licencia MIT/Apache-2.0.
- **Alternativas descartadas**: `logging` estándar + formateador JSON propio (reimplementar lo que
  ya existe, principio VIII); `python-json-logger` (no gestiona contexto por conversación).

## 12. Tests y evals

- **Tests (pytest)**: unitarios sin red ni base de datos (catálogo, validación, enrutado,
  configuración, nodos con un modelo falso de `langchain-core`); de integración marcados con
  `@pytest.mark.integration` contra el Postgres de Docker Compose (persistencia, retomar,
  aislamiento, borrar).
- **Evals (DeepEval, Apache-2.0)** en `evals/`, ejecutados bajo demanda contra el LLM real:
  - Métricas de reglas (sin juez): campos completos, presupuesto, DO y variedades en lista,
    pide datos que faltan, no recomienda vino extranjero, mantiene formato ante manipulación
    (SC-001, 002, 003, 005, 006, 009 y la parte "existen" de SC-010).
  - Métricas con LLM juez (`GEval`): adecuación del maridaje (SC-004) y coherencia DO + uva
    (SC-010) y corrección de las preguntas generales (SC-011), con el juez configurado por `EVAL_LLM_*`.
- **Privacidad**: DeepEval envía telemetría por defecto; se desactiva con
  `DEEPEVAL_TELEMETRY_OPT_OUT=YES` en `.env.example`. No se usa Confident AI (su nube de pago).
- **Qué corre en CI (principio III)**: los tests unitarios, que son los deterministas. Los evals
  necesitan el LLM real y una API key, así que se ejecutan bajo demanda.
- **Línea base (principio III)**: los resultados por SC se guardan en
  `evals/baselines/001-conversational-core.json`; cada suite falla si una métrica baja más de
  5 puntos respecto a la línea base o no alcanza el umbral de la spec.
- **Alternativas descartadas**: Ragas como base (está orientado a RAG, que llega en la Fase 2).

## 13. Infraestructura y hardware

- **Decisión**: `docker-compose.yml` solo con Postgres, imagen `pgvector/pgvector:pg18`, límite
  de memoria de 512 MB y volumen con nombre.
- **Por qué**: la imagen con pgvector cuesta lo mismo hoy y evita cambiar de imagen y de volumen
  en la Fase 2. Esta fase no usa GPU (el LLM está en Groq); Ollama local es opcional.
- **Huella estimada (principio VI)**: Postgres ≈ 100–200 MB de RAM; agente + CLI ≈ 150 MB; GPU:
  0 GB (o el modelo de Ollama si se elige ese proveedor, p. ej. Qwen 4B Q4 ≈ 3 GB de VRAM).

## 14. Python

- **Decisión**: Python 3.12, fijado en `.python-version` y en `requires-python = ">=3.12,<3.13"`.
- **Por qué**: mejor compatibilidad con el ecosistema de ML de fases posteriores (PyTorch,
  Unsloth, vLLM). Todas las dependencias de esta fase la soportan.
- **Alternativas descartadas**: 3.13 (ventajas que no usamos y más riesgo de que falten paquetes
  compilados en fases de GPU).

## 14. Proveedor del LLM: Claude Code (2026-12-03)

- **Decisión**: un modelo de chat propio, `ClaudeCodeChat`, que ejecuta `claude -p` (modo no
  interactivo: recibe un texto, responde y termina) y traduce la respuesta a mensajes de
  LangChain. Sustituye a `ChatOpenAI`; Groq, Ollama y vLLM dejan de usarse.
- **Por qué**: lo decide el autor. La suscripción de Claude no da clave de API, así que la única vía
  es la propia herramienta.
- **Alternativas descartadas**: la API de Anthropic con clave (se factura aparte); el Claude Agent
  SDK (añade una dependencia para envolver el mismo ejecutable).
- **Aislamiento de cada llamada**: `--safe-mode` (sin CLAUDE.md, skills ni hooks), `--tools ""`,
  `--strict-mcp-config`, `--no-session-persistence`, carpeta temporal vacía y sin variables
  `ANTHROPIC_*` (una clave de API tendría prioridad sobre la suscripción). `--bare` no sirve:
  ignora el inicio de sesión de la suscripción.
- **Salida estructurada**: `--json-schema` con el esquema Pydantic; sustituye a
  `LLM_STRUCTURED_OUTPUT_METHOD`.
- **Requisito**: Claude Code 2.1.293 o posterior para Haiku 5.5.
- **Límites**: no hay `temperature`, así que las respuestas varían más entre ejecuciones; arrancar
  el proceso añade latencia (revisar SC-008); los evals gastan los límites de uso de la
  suscripción; la línea base de Groq ya no es comparable y hay que guardar una nueva.
- **Juez**: `claude-sonnet-5-5` esfuerzo medio, más capaz que el agente.
