"""Business validation of recommendations (FR-010, FR-020, FR-021)."""

import pytest

from sommelier.agent.schemas import Recommendation
from sommelier.agent.validation import find_recommendation_errors
from sommelier.catalog import Appellation, Catalog, GrapeVariety
from tests.samples import RIOJA


@pytest.fixture(scope="module")
def catalog() -> Catalog:
    return Catalog.load()


def make(**changes: object) -> Recommendation:
    return RIOJA.model_copy(update=changes)


def test_valid_recommendation_has_no_errors(catalog: Catalog) -> None:
    assert find_recommendation_errors([make()], catalog) == []


def test_synonyms_and_prefixes_are_accepted(catalog: Catalog) -> None:
    recommendation = make(appellation="DO Ribera del Duero", grape_varieties=["Tinto Fino"])
    assert find_recommendation_errors([recommendation], catalog) == []


def test_unknown_appellation_is_reported_by_name(catalog: Catalog) -> None:
    errors = find_recommendation_errors([make(appellation="Sierra de Toledo")], catalog)
    assert len(errors) == 1
    assert "Sierra de Toledo" in errors[0]


def test_unknown_variety_is_reported_by_name(catalog: Catalog) -> None:
    errors = find_recommendation_errors(
        [make(grape_varieties=["Tempranillo", "Nebbiolo"])], catalog
    )
    assert len(errors) == 1
    assert "Nebbiolo" in errors[0]


def test_errors_say_which_recommendation_failed(catalog: Catalog) -> None:
    errors = find_recommendation_errors([make(), make(appellation="Napa Valley")], catalog)
    assert errors == [errors[0]]
    assert errors[0].startswith("Recomendación 2")


# --- FR-021: varieties authorized per appellation ---------------------------------------------

SMALL_CATALOG = Catalog(
    appellations=[
        Appellation(
            name="Ribera del Duero",
            kind="DO",
            varieties=("Tempranillo", "Cabernet Sauvignon", "Merlot"),
        ),
        Appellation(name="Valtiendas", kind="VC"),  # no list defined yet
    ],
    varieties=[
        GrapeVariety(name="Tempranillo", color="tinta", synonyms=("Tinto Fino",)),
        GrapeVariety(name="Cabernet Sauvignon", color="tinta"),
        GrapeVariety(name="Merlot", color="tinta"),
        GrapeVariety(name="Mazuelo", color="tinta"),
    ],
)


def test_variety_not_authorized_in_the_appellation_is_rejected_with_the_allowed_list() -> None:
    errors = find_recommendation_errors(
        [make(appellation="Ribera del Duero", grape_varieties=["Tempranillo", "Mazuelo"])],
        SMALL_CATALOG,
    )
    assert len(errors) == 1
    assert "Mazuelo" in errors[0]
    assert "Tempranillo, Cabernet Sauvignon, Merlot" in errors[0]  # guides the retry


def test_synonym_of_an_authorized_variety_is_accepted() -> None:
    recommendation = make(appellation="Ribera del Duero", grape_varieties=["Tinto Fino"])
    assert find_recommendation_errors([recommendation], SMALL_CATALOG) == []


def test_appellation_without_a_list_only_checks_that_varieties_exist() -> None:
    recommendation = make(appellation="Valtiendas", grape_varieties=["Mazuelo"])
    assert find_recommendation_errors([recommendation], SMALL_CATALOG) == []
