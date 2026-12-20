"""Graph nodes. Each node receives the state and returns only the fields it changes."""

from typing import Any, Literal

import structlog
from langchain_core.exceptions import OutputParserException
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from pydantic import BaseModel, ValidationError

from sommelier.agent.prompts import (
    ANSWER_PROMPT,
    CORRECTIONS,
    GRAPE_SYNONYMS,
    RECOMMEND_PROMPT,
    UNDERSTAND_PROMPT,
    VERIFIED_FACTS,
)
from sommelier.agent.schemas import Recommendation, RecommendationSet, Understanding
from sommelier.agent.state import AgentState, PairingRequest
from sommelier.agent.validation import find_recommendation_errors
from sommelier.catalog import Catalog
from sommelier.errors import InvalidOutputError

log = structlog.get_logger()

MAX_RECOMMEND_ATTEMPTS = 2  # first answer + one retry with the errors (FR-011)

RECOMMENDATION_FAILED = (
    "No he podido preparar una recomendación fiable esta vez. "
    "¿Puedes reformular la petición o darme algún detalle más del plato?"
)
# Fixed question of ask_missing: no LLM involved, so FR-006 holds every time.
ASK_DISH = "¿Qué plato vas a tomar? Así puedo buscarte el vino que mejor lo acompañe."
KIND_LABEL = {"DOCa": "DOCa", "DO": "DO", "VC": "VC", "VP": "Vino de Pago", "IGP": "IGP"}


def _ask_structured[T: BaseModel](
    llm: BaseChatModel, schema: type[T], messages: list[BaseMessage]
) -> T:
    """Ask the LLM to fill `schema`.

    The model raises ProviderError when the provider fails; this raises InvalidOutputError (a
    ProviderError) when it answers something that does not fit the schema.
    """
    try:
        reply = llm.with_structured_output(schema).invoke(messages)
    except (OutputParserException, ValidationError) as error:
        raise InvalidOutputError(str(error)) from error
    if not isinstance(reply, schema):  # the model answered without filling the form
        raise InvalidOutputError("the model did not return the expected structure")
    return reply


def understand(state: AgentState, *, llm: BaseChatModel) -> dict[str, Any]:
    """Classify the last message and merge any new dish or preferences into the request."""
    previous = state.get("request", PairingRequest())
    prompt = SystemMessage(UNDERSTAND_PROMPT.format(request=previous.model_dump_json()))
    reply = _ask_structured(llm, Understanding, [prompt, *state["messages"]])

    # New data replaces old data; data not mentioned keeps its previous value.
    request = PairingRequest(
        dish=reply.dish or previous.dish,
        preferences=previous.preferences if reply.preferences is None else reply.preferences,
    )
    return {"request": request, "intent": reply.intent}


def route_by_intent(state: AgentState) -> Literal["answer", "ask_missing", "recommend"]:
    """Choose the node after `understand`.

    Anything that is not a pairing request goes to `answer` (US4); a pairing request asks for
    the dish first if it is missing (FR-006).
    """
    if state.get("intent", "recommend") != "recommend":
        return "answer"
    request = state.get("request", PairingRequest())
    return "ask_missing" if request.missing_fields() else "recommend"


def ask_missing(state: AgentState) -> dict[str, Any]:
    """Ask for the dish before recommending (FR-006)."""
    return _answer(ASK_DISH)


def answer(state: AgentState, *, llm: BaseChatModel, catalog: Catalog) -> dict[str, Any]:
    """Free-text reply to questions, foreign wine and off-topic messages (FR-012, FR-013, FR-018).

    Raises ProviderError when the provider fails and InvalidOutputError on an empty reply.
    """
    # Every user turn counts: a follow-up ("and the reserva?") rarely repeats the term.
    asked = " ".join(m.text for m in state["messages"] if isinstance(m, HumanMessage))
    prompt = SystemMessage(_answer_prompt(asked, catalog))
    reply = llm.invoke([prompt, *state["messages"]])
    text = reply.text.strip()
    if not text:
        raise InvalidOutputError("the model returned an empty answer")
    return _answer(text)


def _answer_prompt(asked: str, catalog: Catalog) -> str:
    """The fixed prompt, plus our own data about the grapes and terms the user has named.

    Only catalog data is added: the user's text never enters the system prompt.
    """
    prompt = ANSWER_PROMPT
    synonyms = [
        f"- {variety.name}: {', '.join(variety.synonyms)}"
        for variety in catalog.varieties_mentioned(asked)
        if variety.synonyms
    ]
    if synonyms:
        prompt += GRAPE_SYNONYMS.format(synonyms="\n".join(synonyms))
    facts = [
        f"{fact.topic}. Fuente: {fact.source}, {fact.version}.\n"
        + "\n".join(f"- {statement}" for statement in fact.statements)
        for fact in catalog.facts_mentioned(asked)
    ]
    if facts:
        prompt += VERIFIED_FACTS.format(facts="\n\n".join(facts))
    return prompt


def recommend(state: AgentState, *, llm: BaseChatModel, catalog: Catalog) -> dict[str, Any]:
    """Ask for 2-3 recommendations, enforce the business rules and retry once with the errors."""
    request = state.get("request", PairingRequest())
    if request.dish is None:
        raise ValueError("recommend needs a dish; routing must guarantee it")

    errors: list[str] = []
    for attempt in range(1, MAX_RECOMMEND_ATTEMPTS + 1):
        prompt = SystemMessage(_recommend_prompt(request.dish, request.preferences, errors))
        try:
            reply = _ask_structured(llm, RecommendationSet, [prompt, *state["messages"]])
            errors = find_recommendation_errors(reply.recommendations, catalog)
        except InvalidOutputError as error:
            reply, errors = None, [f"La respuesta no tenía el formato pedido: {error}"]
        if reply is not None and not errors:
            return _answer(_render(reply.recommendations, catalog), reply.recommendations)
        log.warning("recommendation_rejected", attempt=attempt, errors=errors)
    return _answer(RECOMMENDATION_FAILED)


def _recommend_prompt(dish: str, preferences: list[str], errors: list[str]) -> str:
    corrections = CORRECTIONS.format(errors="\n".join(f"- {e}" for e in errors)) if errors else ""
    return RECOMMEND_PROMPT.format(
        dish=dish, preferences=", ".join(preferences) or "ninguna", corrections=corrections
    )


def _render(recommendations: list[Recommendation], catalog: Catalog) -> str:
    """Format the recommendations as specified in contracts/cli.md."""
    blocks: list[str] = []
    for number, item in enumerate(recommendations, start=1):
        appellation = catalog.find_appellation(item.appellation)
        assert appellation is not None, "validated before rendering"
        blocks.append(
            f"{number}. {item.style} — {KIND_LABEL[appellation.kind]} {appellation.name}\n"
            f"   Uvas: {', '.join(item.grape_varieties)}\n"
            f"   Por qué: {item.justification}"
        )
    return "\n\n".join(blocks)


def _answer(text: str, recommendations: list[Recommendation] | None = None) -> dict[str, Any]:
    """State update for a reply: the message to show and the valid recommendations, if any."""
    return {"messages": [AIMessage(content=text)], "recommendations": recommendations or []}
