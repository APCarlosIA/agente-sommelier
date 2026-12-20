# Data Model: Núcleo conversacional del sommelier

**Feature**: `001-conversational-core` | **Date**: 2026-11-18 | **Plan**: [plan.md](plan.md)

Entidades de la [spec](spec.md) traducidas a estructuras concretas. Los nombres de código van en
inglés (principio VII); las descripciones, en español.

## Mapa de entidades

| Entidad de la spec | Estructura | Dónde vive |
|---|---|---|
| Conversación | `thread_id` del checkpointer + fila de `conversations` | Postgres |
| Mensaje | `HumanMessage` / `AIMessage` de `langchain-core` | Estado del grafo (checkpointer) |
| Petición de maridaje | `PairingRequest` (Pydantic) | Estado del grafo |
| Recomendación | `Recommendation` (Pydantic) | Estado del grafo |
| Figura de calidad | `Appellation` | `catalog/data/appellations.toml` |
| Variedad de uva | `GrapeVariety` | `catalog/data/grape_varieties.toml` |

---

## 1. `AgentState`: estado del grafo

`TypedDict`: la forma más simple y habitual de declarar el estado en LangGraph; pyright lo
comprueba en modo strict.

| Campo | Tipo | Reducer | Descripción |
|---|---|---|---|
| `messages` | `list[AnyMessage]` | `add_messages` (añade) | Historial completo de la conversación (FR-002) |
| `request` | `PairingRequest` | sustituye | Lo que se sabe hasta ahora del plato y las preferencias |
| `intent` | `Intent` | sustituye | Intención del último mensaje del usuario |
| `recommendations` | `list[Recommendation]` | sustituye | Recomendaciones válidas del último turno (vacía si no hubo) |

**Reglas**:
- Solo `messages` acumula; el resto refleja el último turno.
- `request` se *fusiona* en el nodo `understand`: un dato nuevo sustituye al anterior y un dato
  no mencionado conserva el anterior (así "¿y algo más barato?" mantiene el plato).

## 2. `Intent`

`Literal["recommend", "question", "foreign_wine", "off_topic"]`

| Valor | Significado | Nodo destino |
|---|---|---|
| `recommend` | Pide un vino para un plato | `ask_missing` o `recommend` |
| `question` | Pregunta general sobre vino español | `answer` |
| `foreign_wine` | Pregunta por vino no español | `answer` (redirige, FR-018) |
| `off_topic` | Nada que ver con vino ni comida | `answer` (reconduce) |

## 3. `PairingRequest`

| Campo | Tipo | Validación | Descripción |
|---|---|---|---|
| `dish` | `str \| None` | longitud 1–200 si existe | Plato descrito por el usuario |
| `preferences` | `list[str]` | por defecto `[]` | Preferencias en texto libre ("sin mucha madera") |

**Derivado**: `missing_fields() -> list[str]` devuelve `["dish"]` o ninguno
(FR-006).

## 4. `Understanding`: salida estructurada del nodo `understand`

Lo que el LLM devuelve al leer el último mensaje en el contexto de la conversación.

| Campo | Tipo | Descripción |
|---|---|---|
| `intent` | `Intent` | Clasificación del mensaje |
| `dish` | `str \| None` | Plato si se menciona en este mensaje |
| `preferences` | `list[str] \| None` | Preferencias nuevas; `None` = sin cambios |

## 5. `Recommendation` y `RecommendationSet`

`Recommendation` (FR-007):

| Campo | Tipo | Validación del esquema | Validación de negocio |
|---|---|---|---|
| `style` | `str` | 3–120 caracteres | — |
| `appellation` | `str` | no vacío | Debe estar en `appellations.toml` (FR-010) |
| `grape_varieties` | `list[str]` | 1–5 elementos | Cada una en `grape_varieties.toml`, por nombre o sinónimo (FR-020) |
| `justification` | `str` | 20–600 caracteres | — |

`RecommendationSet`: `recommendations: list[Recommendation]` con 2–3 elementos (FR-008).

- **Validación del esquema**: la hace Pydantic al recibir la salida del LLM.
- **Validación de negocio**: `find_recommendation_errors(...)` devuelve la lista de errores
  legibles que se envía al LLM en el reintento (ver research, decisión 6).
- La prohibición de marcas y bodegas (FR-007) se expresa en el prompt y se mide en los evals;
  no se puede validar con una lista.

## 6. `Appellation` (figura de calidad)

| Campo | Tipo | Descripción |
|---|---|---|
| `name` | `str` | Nombre oficial ("Rioja", "Ribera del Duero", "Dehesa del Carrizal") |
| `kind` | `Literal["DOCa", "DO", "VC", "VP", "IGP"]` | Categoría legal |
| `synonyms` | `list[str]` | Otros nombres aceptados ("Priorato", "Ampurdán", "Chacolí de Getaria") |
| `varieties` | `list[str]` | Variedades autorizadas, por su nombre canónico de `grape_varieties.toml`; vacía = sin definir (FR-021) |

**Búsqueda**: insensible a mayúsculas y tildes, por nombre o sinónimo, e ignorando prefijos como
"DO", "D.O.Ca." o "Vino de la Tierra de". *(Añadido en la implementación: un LLM usa a menudo el
nombre castellano o con prefijo, y sin esto rechazaríamos DO reales.)*

> **Precisión de dominio**: en la normativa española, DOCa, DO, VC (Vino de Calidad con
> Indicación Geográfica) y VP (Vino de Pago) son categorías de **DOP**; IGP corresponde a los
> "Vinos de la Tierra". El modelo usa la categoría concreta, que es más útil que "DOP".

Formato TOML:

```toml
[[appellation]]
name = "Rioja"
kind = "DOCa"
```

## 7. `GrapeVariety`

| Campo | Tipo | Descripción |
|---|---|---|
| `name` | `str` | Nombre canónico ("Tempranillo") |
| `color` | `Literal["tinta", "blanca", "rosada"]` | Color de la baya |
| `synonyms` | `list[str]` | Sinónimos reconocidos ("Tinto Fino", "Tinta de Toro", "Cencibel") |

**Búsqueda**: insensible a mayúsculas y tildes, por nombre o por sinónimo.

## 8. Tabla `conversations`

Índice propio para listar conversaciones (research, decisión 5).

| Columna | Tipo | Restricciones | Descripción |
|---|---|---|---|
| `id` | `uuid` | PK | Igual al `thread_id` del checkpointer |
| `created_at` | `timestamptz` | not null, default `now()` | Inicio de la conversación |
| `updated_at` | `timestamptz` | not null | Último turno (se actualiza en cada mensaje) |
| `preview` | `text` | not null, ≤ 80 caracteres | Inicio del primer mensaje del usuario |

Se crea con `CREATE TABLE IF NOT EXISTS` al arrancar, igual que las tablas del checkpointer: en
esta fase no hace falta una herramienta de migraciones para una tabla.

## 9. Ciclo de vida de una conversación

```text
(no existe) --chat nuevo--> activa --cada turno--> activa (updated_at)
activa --delete + confirmación--> (no existe)   # borra checkpoints + fila (FR-019)
```

Retomar un `id` inexistente o borrado → mensaje de error y oferta de conversación nueva.

## 10. Riesgo técnico a comprobar en la implementación

El checkpointer serializa el estado. Si la versión instalada restringe la deserialización de
tipos propios (modelos Pydantic), `request` y `recommendations` se guardarán como `dict`
(`model_dump()`) y se reconstruirán al leer. Se verifica con el test de integración de retomar
una conversación.

**Resuelto (2026-11-24, US3)**: `langgraph-checkpoint` 3.x sí deserializa los modelos Pydantic,
pero avisa de que los tipos no registrados se bloquearán en una versión futura (protección ante
checkpoints manipulados). En lugar del plan B (`dict`), se registran explícitamente
`PairingRequest` y `Recommendation` con `checkpoint_serializer()` en `agent/graph.py`; un test de
integración comprueba que no aparece el aviso.
