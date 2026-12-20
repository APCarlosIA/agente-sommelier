"""Catalog lookups and integrity of the shipped TOML lists."""

import tomllib
from importlib.resources import files

import pytest

from sommelier.catalog import Catalog
from sommelier.catalog.catalog import normalize


@pytest.fixture(scope="module")
def catalog() -> Catalog:
    return Catalog.load()


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("Rioja", "Rioja"),
        ("rioja", "Rioja"),
        ("DO Ribera del Duero", "Ribera del Duero"),
        ("D.O.Ca. Rioja", "Rioja"),
        ("Rias Baixas", "Rías Baixas"),  # without accent
        ("Priorato", "Priorat"),  # synonym
        ("Vino de la Tierra de Cádiz", "Cádiz"),
        ("Pago Florentino", "Pago Florentino"),  # canonical name that starts like a prefix
        ("Manzanilla de Sanlúcar", "Manzanilla-Sanlúcar de Barrameda"),  # seen in evals
    ],
)
def test_find_appellation_tolerates_case_accents_prefixes_and_synonyms(
    catalog: Catalog, query: str, expected: str
) -> None:
    found = catalog.find_appellation(query)
    assert found is not None
    assert found.name == expected


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("Tempranillo", "Tempranillo"),
        ("tinto fino", "Tempranillo"),
        ("Cencibel", "Tempranillo"),
        ("Viura", "Macabeo"),
        ("albarino", "Albariño"),
        ("Giró", "Garnacha Tinta"),  # Alicante name, from its pliego
        ("Mandó", "Garró"),
        ("Bastardo Negro", "Baboso Negro"),  # Canarian meaning, not Merenzao
    ],
)
def test_find_variety_tolerates_case_accents_and_synonyms(
    catalog: Catalog, query: str, expected: str
) -> None:
    found = catalog.find_variety(query)
    assert found is not None
    assert found.name == expected


@pytest.mark.parametrize("query", ["Sierra de Toledo", "Napa Valley", ""])
def test_unknown_appellation_returns_none(catalog: Catalog, query: str) -> None:
    assert catalog.find_appellation(query) is None


def test_unknown_variety_returns_none(catalog: Catalog) -> None:
    assert catalog.find_variety("Nebbiolo") is None


def test_regionally_ambiguous_names_stay_generic(catalog: Catalog) -> None:
    """Names such as "Albillo" or "Bastardo" mean different grapes by region: never map them."""
    albillo = catalog.find_variety("Albillo")
    assert albillo is not None
    assert albillo.name == "Albillo"
    assert catalog.find_variety("Bastardo") is None


@pytest.mark.parametrize(
    ("file_name", "table"),
    [("appellations.toml", "appellation"), ("grape_varieties.toml", "variety")],
)
def test_no_alias_is_shared_by_two_entries(file_name: str, table: str) -> None:
    """A shared alias would make lookups depend on file order, so it must never happen."""
    text = (files("sommelier.catalog") / "data" / file_name).read_text(encoding="utf-8")
    entries = tomllib.loads(text)[table]
    aliases = [
        normalize(alias)
        for entry in entries
        for alias in [entry["name"], *entry.get("synonyms", [])]
    ]
    assert len(aliases) == len(set(aliases))


def test_authorized_varieties_use_canonical_variety_names(catalog: Catalog) -> None:
    """A typo such as "Tempranilo" in an appellation's list would silently reject good wines."""
    text = (files("sommelier.catalog") / "data" / "appellations.toml").read_text(encoding="utf-8")
    unknown = [
        f"{entry['name']}: {variety}"
        for entry in tomllib.loads(text)["appellation"]
        for variety in entry.get("varieties", [])
        if (found := catalog.find_variety(variety)) is None or found.name != variety
    ]
    assert unknown == []


@pytest.mark.parametrize(
    "written",
    ["Tempranillo (Tinto Fino)", "Tinta de Toro (Tempranillo)", "tempranillo (Tinta del País)"],
)
def test_a_variety_written_with_its_synonym_in_brackets_is_recognised(
    catalog: Catalog, written: str
) -> None:
    found = catalog.find_variety(written)
    assert found is not None
    assert found.name == "Tempranillo"


@pytest.mark.parametrize(
    "written", ["Tempranillo (Albariño)", "Tempranillo (inventada)", "Inventada (Tempranillo)"]
)
def test_brackets_must_name_the_same_variety(catalog: Catalog, written: str) -> None:
    assert catalog.find_variety(written) is None


def test_sauvignon_blanco_is_a_synonym(catalog: Catalog) -> None:
    found = catalog.find_variety("Sauvignon Blanco")
    assert found is not None
    assert found.name == "Sauvignon Blanc"


def test_varieties_mentioned_in_a_text_are_found_by_name_or_synonym(catalog: Catalog) -> None:
    found = catalog.varieties_mentioned("¿La cencibel y la Albariño se parecen?")
    assert sorted(v.name for v in found) == ["Albariño", "Tempranillo"]


def test_a_name_inside_another_word_is_not_a_mention(catalog: Catalog) -> None:
    assert catalog.varieties_mentioned("Tempranillos aparte, ¿qué es el velo de flor?") == []


def test_facts_are_found_for_the_terms_a_text_names(catalog: Catalog) -> None:
    assert [f.topic for f in catalog.facts_mentioned("¿Cuánto envejece un cava?")] == ["Cava"]
    assert [f.topic for f in catalog.facts_mentioned("Qué son los Vinos de Pago")] == [
        "Vino de Pago"
    ]
    assert catalog.facts_mentioned("¿Qué es una cavidad?") == []
    assert [f.topic for f in catalog.facts_mentioned("¿Qué es el vino naranja?")] == [
        "Vino Naranja del Condado de Huelva"
    ]


def test_every_fact_cites_an_official_source(catalog: Catalog) -> None:
    facts = catalog.facts_mentioned("cava y vino de pago")
    assert len(facts) == 2
    for fact in facts:
        assert fact.statements and fact.source and fact.version
        assert fact.url.startswith(("https://www.boe.es/", "https://www.mapa.gob.es/"))


def test_a_grape_name_can_mean_a_different_variety_in_one_appellation(catalog: Catalog) -> None:
    sierras = catalog.find_appellation("Sierras de Málaga")
    granada = catalog.find_appellation("Granada")
    assert sierras is not None and granada is not None
    # Its pliego writes "Pardina (Jaén Blanco)"; the others (Granada, Jaén) say Baladí.
    assert (v := catalog.find_variety("Jaén Blanco")) and v.name == "Baladí"
    assert (v := catalog.find_variety("Jaén Blanco", granada)) and v.name == "Baladí"
    assert (v := catalog.find_variety("Jaén Blanco", sierras)) and v.name == "Pardina"


def test_varieties_the_official_classification_lists_apart_stay_apart(catalog: Catalog) -> None:
    # RD 1338/2018, annex XXI.
    for first, second in [("Cayetana Blanca", "Pardina"), ("Tintilla de Rota", "Graciano")]:
        assert (one := catalog.find_variety(first)) and (other := catalog.find_variety(second))
        assert one.name != other.name


def test_local_grape_names_point_to_authorized_canonical_varieties(catalog: Catalog) -> None:
    data = files("sommelier.catalog") / "data" / "appellations.toml"
    for entry in tomllib.loads(data.read_text(encoding="utf-8"))["appellation"]:
        for local, canonical in entry.get("grape_names", {}).items():
            assert canonical in entry["varieties"], (entry["name"], local)
            assert catalog.find_variety(canonical) is not None, (entry["name"], local)
