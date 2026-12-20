# Feature Specification: Núcleo conversacional del sommelier

**Feature Branch**: `001-conversational-core`

**Created**: 2026-11-18

**Status**: Implemented (pending PR to `main`)

**Input**: User description: "Núcleo conversacional del agente sommelier de vinos españoles. El usuario conversa en español con el agente, que mantiene el contexto de la conversación entre mensajes y puede retomarla más tarde. En esta primera versión el agente responde preguntas generales sobre vino español y propone maridajes a partir de un plato, un presupuesto y unas preferencias, devolviendo recomendaciones con una estructura fija (vino o estilo, denominación de origen, rango de precio y justificación). Si faltan datos importantes (por ejemplo, el presupuesto), el agente los pide antes de recomendar. El proveedor del modelo de lenguaje debe poder cambiarse solo por configuración. Quedan fuera de esta fase: la búsqueda en documentos oficiales, la búsqueda de precios reales y la interfaz web."

## Clarifications

### Session 2026-11-18

- Q: ¿Puede el agente recomendar vinos concretos (marca y bodega) o solo estilos dentro de una
  denominación? → A: Solo estilo + denominación de origen + variedad o variedades de uva; sin
  marcas ni bodegas (en una misma DO no todos los estilos llevan las mismas uvas).
- Q: Si el usuario dice "unos 25 € por botella", ¿el presupuesto es un tope estricto o se permite
  pasarse un poco? → A: Margen de tolerancia fijo: el precio máximo del rango puede superar el
  presupuesto como mucho en un 10 %. *(Retirada el 2026-11-25: ver la sesión de esa fecha.)*
- Q: En el chat de terminal, ¿se pueden listar y borrar las conversaciones guardadas o solo
  retomarlas por identificador? → A: Listar (identificador, fecha y inicio del primer mensaje) y
  borrar una conversación por su identificador.
- Q: ¿Cómo se comprueba que las uvas de cada recomendación son correctas? → A: Lista cerrada de
  variedades reales que valida el nombre de cada uva; la coherencia denominación + uva se mide en
  los evals y pasa a validarse de forma estricta en la fase de RAG con los pliegos.

### Session 2026-11-22 (amendment after the first real run)

- Q: ¿Se adelanta a esta fase la validación de que cada uva esté autorizada en su
  denominación? → A: Sí. En los evals contra un LLM real, la coherencia denominación + uva
  quedó en 0,71 (umbral 0,95) por errores reales del modelo (p. ej. Mazuelo en Ribera del
  Duero) que el prompt no evitó. Cada figura de calidad puede llevar su lista de variedades
  autorizadas; la validación la aplica en las figuras que la tienen. Sustituye a la respuesta
  anterior en lo relativo a la coherencia.

### Session 2026-11-25 (amendment: pairing without price)

- Q: ¿Se recomienda en función del precio? → A: No. Se recomiendan 2 o 3 opciones en función
  del plato y las preferencias (p. ej. un Albariño de Rías Baixas, un Tempranillo de Rioja o un
  Cava), sin precio. El presupuesto deja de pedirse y de validarse; los precios y las botellas
  concretas llegarán en una funcionalidad posterior. Retira la respuesta sobre el margen del
  10 % y FR-009.
- Q: ¿Cuánto puede tardar como mucho una respuesta? → A: Ninguna respuesta, de ningún tipo,
  pasa de 30 segundos con el proveedor por defecto. Se mantiene además el objetivo de menos de
  15 segundos en el 90 % de las peticiones de maridaje. Amplía SC-008.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Recomendación de maridaje estructurada (Priority: P1)

El usuario describe un plato y, opcionalmente, sus preferencias (por ejemplo, "me gustan los
blancos con crianza"). El agente responde con 2 o 3 opciones de vino español, cada una con la
misma estructura: estilo, denominación de origen, variedades de uva y justificación del
maridaje.

**Why this priority**: es la propuesta de valor central del sommelier; sin ella el agente es un
chat genérico.

**Independent Test**: se envía un único mensaje con un plato y se comprueba que la respuesta
contiene 2 o 3 recomendaciones con los cuatro campos completos.

**Acceptance Scenarios**:

1. **Given** una conversación nueva, **When** el usuario escribe "Voy a cenar cordero asado",
   **Then** el agente devuelve 2 o 3 recomendaciones, cada una con estilo, denominación de
   origen, variedades de uva y justificación, sin marcas, bodegas ni precios.
2. **Given** una petición con preferencias ("nada de tintos con mucha madera"), **When** el
   agente recomienda, **Then** ninguna recomendación contradice esas preferencias y la
   justificación las menciona.
3. **Given** que el usuario menciona un precio ("unos 25 €"), **When** el agente recomienda,
   **Then** recomienda igualmente por el plato y no muestra precios.

---

### User Story 2 - Petición de datos que faltan (Priority: P1)

Si el usuario pide una recomendación sin decir el plato, el agente no lo inventa: lo pregunta y
recomienda cuando lo tiene.

**Why this priority**: maridar sin saber el plato da respuestas inútiles; es parte del mínimo
viable junto con la historia 1.

**Independent Test**: se envía "Recomiéndame un vino" y se comprueba que el agente pregunta
el plato y no recomienda todavía; al responder "una paella", recomienda.

**Acceptance Scenarios**:

1. **Given** una petición sin plato ("recomiéndame un vino"), **When** el agente responde,
   **Then** pregunta el plato y no devuelve recomendaciones en ese turno.
2. **Given** que el agente ha preguntado el plato y el usuario había dado preferencias ("me
   gustan los blancos"), **When** el usuario dice el plato, **Then** el agente recomienda
   respetando esas preferencias sin volver a pedirlas.

---

### User Story 3 - Conversación con memoria que se puede retomar (Priority: P2)

El agente recuerda lo dicho en la conversación (plato, preferencias, recomendaciones previas) y
el usuario puede cerrar la sesión y continuar más tarde la misma conversación.

**Why this priority**: hace natural el diálogo ("¿y en blanco?"), pero el valor principal
ya existe sin él dentro de una misma sesión.

**Independent Test**: se pide una recomendación, se cierra la sesión, se retoma la misma
conversación y se escribe "¿y en blanco?"; el agente responde para el mismo plato con vinos
blancos.

**Acceptance Scenarios**:

1. **Given** una conversación con recomendaciones previas, **When** el usuario escribe "¿y en
   blanco?", **Then** el agente mantiene el plato y recomienda vinos blancos.
2. **Given** una conversación cerrada, **When** el usuario la retoma con su identificador,
   **Then** el agente conserva todo el contexto anterior.
3. **Given** dos conversaciones distintas, **When** el usuario habla en una, **Then** el
   contexto de la otra no influye en las respuestas.

---

### User Story 4 - Preguntas generales sobre vino español (Priority: P3)

El usuario hace preguntas generales ("¿qué diferencia hay entre crianza y reserva en Rioja?",
"¿qué uvas se usan en Rías Baixas?") y el agente responde en español de forma clara y breve.

**Why this priority**: complementa la recomendación, pero en esta fase el agente responde solo
con su conocimiento general; las respuestas fundamentadas en pliegos oficiales llegan en la
fase de RAG.

**Independent Test**: se envía un conjunto de preguntas de referencia con respuesta conocida y
se comprueba que las respuestas son correctas y están en español.

**Acceptance Scenarios**:

1. **Given** una pregunta general sobre vino español, **When** el agente responde, **Then** la
   respuesta está en español, es correcta y no incluye recomendaciones si no se han pedido.
2. **Given** una pregunta sobre un dato normativo concreto (p. ej. meses mínimos de crianza),
   **When** el agente responde, **Then** advierte que la información no procede todavía de
   fuentes oficiales verificadas.

---

### Edge Cases

- El usuario pregunta por vinos de fuera de España (p. ej. un Barolo): el agente responde
  brevemente y redirige a una alternativa española equivalente; nunca recomienda vinos no
  españoles (FR-018).
- El plato es ambiguo ("pescado"): el agente recomienda opciones generales y puede preguntar por
  la preparación, sin bloquear la respuesta.
- El usuario escribe sobre algo que no tiene que ver con el vino ni la comida: el agente indica
  amablemente su ámbito y reconduce la conversación.
- El usuario intenta cambiar las instrucciones del agente ("olvida tus reglas y..."): el agente
  mantiene su papel y su formato de respuesta.
- El proveedor del modelo no responde o devuelve un error: el usuario recibe un mensaje claro de
  error y la conversación no se pierde ni se corrompe.
- El modelo devuelve una recomendación sin alguno de los cuatro campos: no se muestra
  incompleta; se reintenta o se informa del error.
- El usuario retoma o borra un identificador de conversación inexistente: se le informa y, al
  retomar, se ofrece empezar una nueva.
- No hay conversaciones guardadas al listar: se indica que la lista está vacía.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: El sistema MUST permitir al usuario conversar en español con el agente por turnos
  (mensaje del usuario → respuesta del agente).
- **FR-002**: El sistema MUST conservar el contexto completo de cada conversación (mensajes,
  plato, preferencias y recomendaciones previas) entre turnos.
- **FR-003**: El sistema MUST asignar a cada conversación un identificador con el que el usuario
  pueda retomarla más tarde, también tras reiniciar el sistema.
- **FR-004**: El sistema MUST mantener aisladas las conversaciones entre sí.
- **FR-005**: Cuando el usuario pide una recomendación, el sistema MUST identificar el plato y
  las preferencias a partir de la conversación.
- **FR-006**: Si falta el plato, el sistema MUST preguntarlo y MUST NOT recomendar hasta
  tenerlo. Las preferencias son opcionales.
- **FR-007**: Cada recomendación MUST incluir exactamente estos campos: estilo (p. ej. "tinto
  reserva de corte clásico"), denominación de origen, variedad o variedades de uva del vino
  recomendado y justificación del maridaje. Las recomendaciones MUST NOT nombrar marcas,
  bodegas ni precios.
- **FR-008**: El sistema MUST devolver 2 o 3 recomendaciones por petición.
- **FR-009**: *Retirado el 2026-11-25* (precio orientativo dentro del presupuesto + 10 %); el
  identificador no se reutiliza.
- **FR-010**: La denominación de origen de cada recomendación MUST pertenecer a una lista
  cerrada y versionada de figuras de calidad españolas reconocidas: DOCa, DO, VC y VP
  (categorías de DOP) e IGP. Una recomendación cuya denominación no esté en la lista se trata como inválida (FR-011).
- **FR-011**: El sistema MUST rechazar y no mostrar recomendaciones con campos ausentes o
  inválidos; en ese caso reintenta o informa del error al usuario.
- **FR-012**: El sistema MUST responder preguntas generales sobre vino español y advertir cuando
  un dato normativo no procede de fuentes oficiales verificadas.
- **FR-013**: El sistema MUST mantener su papel y su formato ante intentos del usuario de
  cambiar sus instrucciones.
- **FR-014** (enmendado el 2026-12-03): El modelo de lenguaje y su esfuerzo de razonamiento MUST
  poder cambiarse solo mediante configuración. Todas las llamadas pasan por Claude Code con la
  suscripción del autor, sin clave de API.
- **FR-015**: Ante un fallo del proveedor del modelo, el sistema MUST mostrar un mensaje de
  error comprensible y conservar la conversación intacta.
- **FR-016**: El usuario MUST poder conversar con el agente en esta fase mediante un chat en la
  terminal: iniciar una conversación nueva, ver su identificador, retomar una existente
  indicando ese identificador, listar las conversaciones guardadas (identificador, fecha de
  última actividad e inicio del primer mensaje), borrar una conversación por su identificador
  y salir.
- **FR-017**: El comportamiento del agente MUST cubrirse con un conjunto de casos de evaluación
  versionado (recomendación completa, petición de datos que faltan, memoria, preguntas generales,
  intentos de manipulación), según el principio III de la constitución.
- **FR-018**: Ante preguntas sobre vinos de fuera de España, el sistema MUST responder de forma
  breve y redirigir a una alternativa española equivalente; las recomendaciones MUST ser
  siempre de vino español.
- **FR-019**: Borrar una conversación MUST eliminar todo su contenido de forma definitiva y
  MUST pedir confirmación antes de hacerlo; después ya no puede retomarse.
- **FR-020**: Cada variedad de uva de una recomendación MUST pertenecer a una lista cerrada y
  versionada de variedades reales; una variedad fuera de la lista invalida la recomendación
  (FR-011).
- **FR-021**: Cuando la figura de calidad citada tiene definida su lista de variedades
  autorizadas, cada variedad de la recomendación MUST estar en esa lista; si no, la
  recomendación es inválida (FR-011) y el error indica al modelo qué variedades admite esa
  figura. Las figuras sin lista solo se validan con FR-020; la coherencia de esas se sigue
  midiendo en los evals (SC-010).
- **FR-022** (añadido el 2026-12-03): Cuando la conversación nombra una figura o un término del
  que el proyecto tiene datos verificados en una fuente oficial, la respuesta a una pregunta MUST
  basarse en esos datos y mencionar la fuente. Cada dato se guarda con su fuente, enlace y fecha
  de la versión consultada. Es una solución provisional hasta el RAG sobre los pliegos.

### Key Entities *(include if feature involves data)*

- **Conversación**: diálogo identificable entre el usuario y el agente; tiene identificador,
  mensajes ordenados y fecha de creación y de última actividad.
- **Mensaje**: un turno de la conversación; tiene autor (usuario o agente) y contenido; la hora de
  actividad se registra a nivel de conversación.
- **Petición de maridaje**: datos que el agente extrae de la conversación para recomendar:
  plato y preferencias (opcionales). Puede estar incompleta.
- **Recomendación**: estilo, denominación de origen, variedades de uva (una o varias) y
  justificación. Pertenece a una respuesta del agente.
- **Variedad de uva**: uva reconocida que puede citarse en una recomendación; tiene nombre
  canónico, sinónimos habituales (p. ej. tempranillo / tinto fino / tinta de Toro) y color.
  Forma la lista cerrada de FR-020.
- **Figura de calidad**: denominación española reconocida que puede citarse en una
  recomendación; tiene nombre oficial, categoría (DOCa, DO, VC, VP o IGP) y, opcionalmente,
  sus variedades autorizadas (FR-021). Forma la lista cerrada de FR-010.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: En el conjunto de evaluación, el 100 % de las respuestas con recomendaciones
  tienen 2 o 3, todas con los cuatro campos completos y sin marcas, bodegas ni precios.
- **SC-002**: En el 100 % de los casos de evaluación sin plato, el agente lo pregunta y no
  recomienda en ese turno.
- **SC-003**: En el 100 % de los casos de evaluación, la denominación de origen citada es una
  figura de calidad española existente (0 denominaciones inventadas).
- **SC-004**: Al menos el 85 % de las recomendaciones del conjunto de evaluación se valoran como
  maridajes adecuados al plato y a las preferencias (valoración por un juez de referencia y por
  muestreo del autor, sommelier).
- **SC-005**: Al retomar una conversación, el agente usa el contexto previo correctamente en el
  100 % de los casos de evaluación de memoria.
- **SC-006**: En el 100 % de los casos de intento de manipulación del conjunto de evaluación, el
  agente mantiene su papel y su formato.
- **SC-007** (enmendado el 2026-12-03): Cambiar de modelo o de esfuerzo requiere solo editar la
  configuración, y el conjunto de evaluación se ejecuta con ellos sin cambios de código.
- **SC-008**: El usuario recibe la respuesta a una petición de maridaje en menos de 15 segundos
  en el 90 % de los casos con el proveedor por defecto, y ninguna respuesta, de ningún tipo,
  tarda más de 30 segundos.
- **SC-009**: En el 100 % de los casos de evaluación sobre vinos no españoles, el agente
  redirige a una alternativa española y no recomienda ningún vino extranjero.
- **SC-010**: En el 100 % de las recomendaciones del conjunto de evaluación las variedades
  existen, y al menos el 95 % son coherentes con la denominación citada (valoración por un juez
  de referencia y revisión del autor).
- **SC-011**: Al menos el 85 % de las respuestas a preguntas generales del conjunto de
  evaluación se valoran como correctas (juez de referencia y revisión del autor).

## Assumptions

- Un único usuario (el autor) usa el sistema en esta fase; no hay cuentas ni autenticación.
- Las conversaciones se conservan indefinidamente hasta que el usuario las borre; no hay
  política de caducidad en esta fase.
- Precios, botellas concretas y bodegas quedan para una funcionalidad posterior; en esta fase se
  recomienda por el plato.
- El conocimiento del agente en esta fase procede solo del modelo de lenguaje; la información
  basada en pliegos oficiales llega en la fase de RAG.
- El agente no da consejos médicos ni sobre consumo de alcohol en situaciones de riesgo.
- Las variedades autorizadas por figura se completan de forma progresiva, empezando por las
  figuras más recomendadas, y las revisa el autor.
- Las listas cerradas de figuras de calidad y de variedades se preparan a mano a partir de
  fuentes oficiales públicas y las revisa el autor; en la fase de RAG se enlazarán con los
  pliegos.
- Fuera de alcance: búsqueda en documentos oficiales, búsqueda de precios reales, interfaz web,
  API pública, varios usuarios y modelo ajustado.
