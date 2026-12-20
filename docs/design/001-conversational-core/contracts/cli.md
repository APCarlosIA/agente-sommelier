# Contract: CLI `sommelier`

**Feature**: `001-conversational-core` | Cubre FR-001, FR-003, FR-015, FR-016, FR-019

Comando instalado por `[project.scripts]`; se ejecuta con `uv run sommelier <subcomando>`.
Los textos para el usuario están en español; los nombres de comandos y opciones, en inglés.

## Subcomandos

### `sommelier chat [--resume ID]`

Abre una sesión de chat interactiva.

- Sin `--resume`: crea una conversación nueva y muestra su identificador al empezar:
  `Conversación nueva: <uuid>`.
- Con `--resume ID`: retoma esa conversación con todo su contexto.
  - Si `ID` no existe: `No existe la conversación <ID>. Empieza una nueva con: sommelier chat`
    y código de salida `1`.
- Bucle: prompt `tú> `, respuesta precedida de `sommelier> `.
- Salir: escribir `/salir` o pulsar `Ctrl+C` / `Ctrl+D`. Al salir muestra
  `Para continuar: sommelier chat --resume <uuid>`. Código de salida `0`.
- Error del proveedor del LLM (FR-015): muestra
  `No he podido contactar con el modelo (<motivo breve>). Tu conversación está guardada. Escribe /reintentar para volver a intentarlo.`
  y sigue en el bucle. `/reintentar` reanuda el turno desde el último punto guardado sin
  duplicar tu mensaje; si escribes otra cosa, se envía como mensaje nuevo.

**Formato de una recomendación** (FR-007, FR-008):

```text
1. Tinto crianza de corte clásico — DOCa Rioja
   Uvas: Tempranillo, Graciano
   Por qué: ...
```

Se muestran 2 o 3 recomendaciones, sin precios.

### `sommelier list`

Lista las conversaciones guardadas, de la más reciente a la más antigua.

```text
ID                                    ÚLTIMA ACTIVIDAD   INICIO
3f2a…-…                               2026-11-18 21:04   Voy a cenar cordero asado, tengo unos…
```

- Sin conversaciones: `No hay conversaciones guardadas.`
- Código de salida `0`.

### `sommelier delete ID [--yes]`

Borra una conversación de forma definitiva (FR-019).

- Pide confirmación: `¿Borrar definitivamente la conversación <ID>? [s/N] `. Solo `s` o `S`
  confirman; cualquier otra respuesta cancela (`Cancelado.`, código `0`).
- `--yes` omite la confirmación (para scripts y tests).
- Borrada: `Conversación <ID> borrada.` (código `0`).
- `ID` inexistente: `No existe la conversación <ID>.` (código `1`).

## Errores comunes a todos los subcomandos

| Situación | Mensaje | Código |
|---|---|---|
| Configuración inválida o falta `.env` | `Configuración inválida: <campo> <motivo>. Revisa tu .env (ver .env.example).` | `2` |
| Base de datos no disponible | `No puedo conectar con la base de datos. ¿Está levantada? (docker compose up -d db)` | `2` |
| `ID` con formato no válido | `<ID> no es un identificador de conversación válido.` | `1` |

Ninguna salida muestra trazas de Python al usuario; el detalle técnico va al log estructurado.
