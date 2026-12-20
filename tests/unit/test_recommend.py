"""Node `recommend`: validation, one retry and rendering (FR-007, FR-008, FR-010, FR-011)."""

import pytest
from langchain_core.exceptions import OutputParserException
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from sommelier.agent.nodes import RECOMMENDATION_FAILED, recommend
from sommelier.agent.schemas import RecommendationSet
from sommelier.agent.state import AgentState, PairingRequest
from sommelier.catalog import Catalog
from sommelier.errors import InvalidOutputError
from tests.fakes import FakeStructuredChatModel
from tests.samples import PAIR, RIAS_BAIXAS, RIOJA

REQUEST = PairingRequest(dish="cordero asado")
WITH_UNKNOWN_DO = RecommendationSet(
    recommendations=[RIOJA.model_copy(update={"appellation": "Sierra de Toledo"}), RIAS_BAIXAS]
)


@pytest.fixture(scope="module")
def catalog() -> Catalog:
    return Catalog.load()


def run_recommend(
    replies: list[RecommendationSet | Exception],
    catalog: Catalog,
    request: PairingRequest = REQUEST,
) -> tuple[dict[str, object], FakeStructuredChatModel]:
    llm = FakeStructuredChatModel(structured_replies=list(replies))
    state: AgentState = {"messages": [HumanMessage("Cordero asado")], "request": request}
    return recommend(state, llm=llm, catalog=catalog), llm


def reply_text(update: dict[str, object]) -> str:
    messages = update["messages"]
    assert isinstance(messages, list)
    message = messages[-1]  # pyright: ignore[reportUnknownVariableType]
    assert isinstance(message, AIMessage)
    return str(message.content)


def test_valid_first_answer_is_stored_and_rendered_without_prices(catalog: Catalog) -> None:
    update, llm = run_recommend([PAIR], catalog)
    assert update["recommendations"] == PAIR.recommendations
    assert len(llm.calls) == 1
    text = reply_text(update)
    assert "1. tinto crianza de corte clásico — DOCa Rioja" in text
    assert "Uvas: Tempranillo, Graciano" in text
    assert "Por qué: Los taninos suaves" in text
    assert "2. blanco joven — DO Rías Baixas" in text
    assert "€" not in text
    assert "Precio" not in text


def test_invalid_answer_is_retried_with_the_errors(catalog: Catalog) -> None:
    update, llm = run_recommend([WITH_UNKNOWN_DO, PAIR], catalog)
    assert update["recommendations"] == PAIR.recommendations
    assert len(llm.calls) == 2
    retry_prompt = llm.calls[1][0]
    assert isinstance(retry_prompt, SystemMessage)  # corrections go in the single system prompt
    assert "Sierra de Toledo" in str(retry_prompt.content)


def test_unparseable_answer_is_also_retried(catalog: Catalog) -> None:
    update, llm = run_recommend([OutputParserException("not JSON"), PAIR], catalog)
    assert update["recommendations"] == PAIR.recommendations
    assert len(llm.calls) == 2


def test_cli_giving_up_on_the_schema_is_also_retried(catalog: Catalog) -> None:
    replies: list[RecommendationSet | Exception] = [InvalidOutputError("no schema"), PAIR]
    update, llm = run_recommend(replies, catalog)
    assert update["recommendations"] == PAIR.recommendations
    assert len(llm.calls) == 2


def test_two_invalid_answers_give_a_clear_message_and_no_recommendations(catalog: Catalog) -> None:
    update, llm = run_recommend([WITH_UNKNOWN_DO, WITH_UNKNOWN_DO], catalog)
    assert update["recommendations"] == []
    assert reply_text(update) == RECOMMENDATION_FAILED
    assert len(llm.calls) == 2


def test_request_without_dish_is_a_programming_error(catalog: Catalog) -> None:
    with pytest.raises(ValueError, match="needs a dish"):
        run_recommend([], catalog, PairingRequest())
