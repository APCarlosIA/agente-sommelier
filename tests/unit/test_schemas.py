"""Shape of the LLM's recommendation form: 2 or 3 options, no price fields (FR-007, FR-008)."""

import pytest
from pydantic import ValidationError

from sommelier.agent.schemas import Recommendation, RecommendationSet
from tests.samples import CAVA, RIAS_BAIXAS, RIOJA


@pytest.mark.parametrize("count", [2, 3])
def test_two_or_three_recommendations_are_accepted(count: int) -> None:
    options = [RIOJA, RIAS_BAIXAS, CAVA][:count]
    assert len(RecommendationSet(recommendations=options).recommendations) == count


@pytest.mark.parametrize("options", [[RIOJA], [RIOJA, RIAS_BAIXAS, CAVA, RIOJA]])
def test_one_or_four_recommendations_are_rejected(options: list[Recommendation]) -> None:
    with pytest.raises(ValidationError):
        RecommendationSet(recommendations=options)


def test_recommendations_have_no_price_fields() -> None:
    assert not any("price" in name for name in Recommendation.model_fields)
