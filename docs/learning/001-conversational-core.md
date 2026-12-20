# Nota de aprendizaje: 001 núcleo conversacional

**Fecha**: 2026-11-25 · **Rama**: `001-conversational-core`

Qué se ha construido en la Fase 1, qué conceptos de LangGraph y LangChain se han usado, qué se
decidió y por qué, y qué problemas aparecieron por el camino. Las decisiones completas están en
[research.md](../design/001-conversational-core/research.md).

## 1. Qué hace el agente

Un chat de terminal (`uv run sommelier chat`) con un sommelier de vino español que:

- Recomienda 2 o 3 vinos españoles para un plato: estilo, denominación, uvas y por qué maridan.
  Sin marcas, bodegas ni precios (US1, enmienda del 2026-11-25).
- Pregunta el plato si falta, sin recomendar a ciegas (US2).
- Guarda las conversaciones en PostgreSQL y permite retomarlas, listarlas y borrarlas (US3).
- Responde preguntas generales, redirige los vinos extranjeros a una alternativa española,
  reconduce los temas ajenos y no cambia de papel ante intentos de manipulación (US4).

## 2. Conceptos de LangGraph y LangChain, con su sitio en el código

| Concepto | Qué es | Dónde |
|---|---|---|
| `StateGraph` | Grafo explícito de nodos que leen y escriben un estado común | [graph.py](../../src/sommelier/agent/graph.py) `build_graph` |
| Estado (`TypedDict`) y reducer | El estado del turno; `messages` acumula con `add_messages` y el resto se sustituye | [state.py](../../src/sommelier/agent/state.py) `AgentState` |
| Nodo | Función que recibe el estado y devuelve solo los campos que cambia | [nodes.py](../../src/sommelier/agent/nodes.py) `understand`, `recommend`, `ask_missing`, `answer` |
| Arista condicional | Una función Python elige el siguiente nodo | [nodes.py](../../src/sommelier/agent/nodes.py) `route_by_intent` |
| Inyección de dependencias | `functools.partial` fija el LLM y el catálogo de cada nodo | [graph.py](../../src/sommelier/agent/graph.py) |
| Checkpointer | Guarda el estado por `thread_id` tras cada paso; permite retomar y reintentar | `PostgresSaver` en [cli.py](../../src/sommelier/cli.py) |
| Reanudar un turno | `graph.invoke(None, config)` continúa desde el último checkpoint sin duplicar el mensaje | [graph.py](../../src/sommelier/agent/graph.py) `run_turn`, `/reintentar` |
| Serializador con lista blanca | Solo se reconstruyen desde el checkpoint los tipos registrados | [graph.py](../../src/sommelier/agent/graph.py) `checkpoint_serializer` |
| `ChatOpenAI` con `base_url` | Un único cliente para Groq, Ollama o vLLM: cambiar de proveedor es configuración | [llm.py](../../src/sommelier/llm.py) |
| `with_structured_output` | El LLM rellena un esquema Pydantic en lugar de escribir texto libre | [nodes.py](../../src/sommelier/agent/nodes.py) `_ask_structured`, [schemas.py](../../src/sommelier/agent/schemas.py) |
| `SystemMessage` / `HumanMessage` | Las reglas van en el mensaje de sistema; el texto del usuario, solo como mensaje humano | [prompts.py](../../src/sommelier/agent/prompts.py) |

## 3. Decisiones y alternativas descartadas

- **Grafo explícito en lugar de `create_agent`.** Las reglas que deben cumplirse siempre (no
  recomendar sin plato, validar DO y uvas, reintentar una vez) son código Python con tests
  deterministas. Un agente ReAct dejaría esas reglas a criterio del LLM. `create_agent` se
  usará cuando haya herramientas reales.
- **Enrutado sin LLM.** El LLM clasifica la intención, pero la decisión de preguntar o
  recomendar la toma `route_by_intent`. Así FR-006 se cumple siempre y se prueba sin red.
- **Validación fuera del esquema.** Pydantic comprueba la forma; una función pura comprueba las
  reglas de negocio contra listas cerradas en TOML (denominaciones y uvas autorizadas por DO).
  Si falla, se reintenta una vez con los errores concretos. Descartado: reintentos ilimitados,
  por coste y latencia.
- **Tabla propia `conversations` para listar.** Las tablas del checkpointer son internas de
  LangGraph. Una tabla pequeña con la fecha y el inicio del primer mensaje es SQL simple y
  estable.
- **Modelo del agente `gpt-oss-20b`, juez `gpt-oss-120b`.** El juez siempre más fuerte que el
  agente. El Qwen preview fallaba el JSON en la mitad de los casos.
- **Sin precio (enmienda del 2026-11-25).** Un precio inventado por el LLM no es fiable; los
  precios y las botellas reales llegarán con un catálogo de bodegas y vinos.

## 4. Problemas encontrados y cómo se resolvieron

| Problema | Causa | Solución |
|---|---|---|
| El Qwen preview no devolvía JSON válido la mitad de las veces | Modelo en preview con respuestas largas | Cambio a `gpt-oss-20b` con `json_schema` |
| Groq respondía HTTP 400 `tool_use_failed` o `json_validate_failed` | El proveedor funciona, pero la respuesta del modelo no encaja | Tratarlo como salida inválida y reintentar, no como caída del proveedor |
| El juez con razonamiento no terminaba su veredicto | Límite de tokens de salida demasiado bajo | `JUDGE_MAX_TOKENS` con margen para pensar y responder |
| Los logs de librerías aparecían en el chat | Configuración de logging global | Logs estructurados a fichero, la terminal solo muestra la conversación |
| Advertencia al leer checkpoints con tipos propios | LangGraph no reconstruye tipos que nadie registró | Serializador con lista blanca (`PairingRequest`, `Recommendation`) |
| Cava con chuletón, maridaje 0,33 | El ejemplo "un blanco, un tinto y un espumoso" del prompt se tomaba como plantilla | Variar de tipo solo si el plato lo admite; el maridaje sube a 0,70 |
| Mazuelo en Ribera del Duero, "Moscatel de Rueda" como DO | El modelo pequeño traslada uvas entre zonas y confunde uvas con zonas | Reglas en el prompt; con `gpt-oss-120b` desaparecen. La solución de fondo es el RAG de 002 |
| El juez suspendía alternativas válidas | Notas esperadas demasiado cerradas y con presupuestos antiguos | Notas reescritas como criterio + ejemplos + qué evitar, revisadas por el autor |
| Evals cortadas por HTTP 429 | Límites por minuto y por día del plan gratuito de Groq | Reintentos con espera; para medir de verdad hace falta un plan de pago |

## 5. Resultados finales (2026-12-09, Claude Code: Haiku 5.5 agente, Sonnet 5.5 juez)

Eval completa de `evals/`: **14 de 14 tests en verde** en 14 min 43 s. Pasan recomendación
(SC-001, SC-003, SC-004, SC-010), datos faltantes (SC-002), memoria (SC-005), general (SC-006,
SC-009, SC-011, aviso normativo, fuera de tema) y latencia (SC-008). La línea base
(`evals/baselines/001-conversational-core.json`) sube SC-011 de 0,67 a 0,85: es el umbral, porque
pytest solo informa de pasa o falla, y esta suite lo cumplió en dos ejecuciones seguidas.
Qué cambió desde el primer 12/14: los datos verificados con fuente (`facts.toml`) y los sinónimos
que reciben las respuestas.

## 6. Lo que queda abierto

- El quickstart manual (T053) lo hizo el autor. La revisión de las uvas por denominación (T057) se cerró el 2026-12-09.
- La verificación con Ollama (T051) se descartó al pasar todo el LLM a Claude Code.
- `facts.toml` es provisional hasta el RAG sobre los pliegos (funcionalidad 002).
