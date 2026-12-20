"""Closed lists of Spanish appellations and grape varieties, with tolerant name lookup."""

import re
import tomllib
import unicodedata
from collections.abc import Sequence
from importlib.resources import files
from typing import Literal

from pydantic import BaseModel, ConfigDict, TypeAdapter

AppellationKind = Literal["DOCa", "DO", "VC", "VP", "IGP"]
GrapeColor = Literal["tinta", "blanca", "rosada"]

# Prefixes an LLM may prepend: "DO Rioja", "D.O.Ca. Rioja", "Vino de la Tierra de Cádiz".
_DESIGNATION_PREFIX = re.compile(
    r"^(d\.?o\.?ca\.?|d\.?o\.?q\.?|d\.?o\.?p?\.?|vc|vp|igp|vino de la tierra( de)?|vino de pago)\s+"
)
# A grape followed by another of its names: "Tempranillo (Tinto Fino)".
_NAME_WITH_ALIAS = re.compile(r"^(.+?)\s*\((.+)\)$")


class _NamedEntry(BaseModel):
    # forbid: a misspelled field in the hand-edited TOML must fail loudly, not vanish.
    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    synonyms: tuple[str, ...] = ()


class Appellation(_NamedEntry):
    """A Spanish wine quality designation (see data-model.md, section 6)."""

    kind: AppellationKind
    # Canonical names of the authorized grape varieties; empty means not defined yet (FR-021).
    varieties: tuple[str, ...] = ()
    # Names that mean a different grape here than in the general list: {"Jaén Blanco": "Pardina"}.
    # The key is how this appellation's pliego writes the grape; the value is its canonical name.
    grape_names: dict[str, str] = {}


class GrapeVariety(_NamedEntry):
    """A grape variety with its regional synonyms (see data-model.md, section 7)."""

    color: GrapeColor


class VerifiedFact(BaseModel):
    """Statements about a term, copied from an official source (FR-022)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    topic: str
    keywords: tuple[str, ...]
    statements: tuple[str, ...]
    source: str
    url: str
    version: str


def normalize(text: str) -> str:
    """Lower-case, accent-free, single-spaced form used to compare names."""
    without_accents = "".join(
        char for char in unicodedata.normalize("NFKD", text) if not unicodedata.combining(char)
    )
    return " ".join(without_accents.casefold().split())


def _index[T: _NamedEntry](entries: list[T]) -> dict[str, T]:
    """Map the normalized name and every synonym of each entry to the entry itself."""
    return {normalize(alias): entry for entry in entries for alias in (entry.name, *entry.synonyms)}


def _contains_words(haystack: str, needle: str) -> bool:
    """True if `needle` appears in `haystack` as whole words."""
    return re.search(rf"\b{re.escape(needle)}\b", haystack) is not None


class Catalog:
    """Lookup over the closed lists; returns the canonical entry or None if unknown."""

    def __init__(
        self,
        appellations: list[Appellation],
        varieties: list[GrapeVariety],
        facts: Sequence[VerifiedFact] = (),
    ) -> None:
        self._facts = facts
        self._appellations = _index(appellations)
        self._varieties = _index(varieties)

    @classmethod
    def load(cls) -> "Catalog":
        """Load the TOML lists shipped inside the package."""
        data = files("sommelier.catalog") / "data"
        appellations = tomllib.loads((data / "appellations.toml").read_text(encoding="utf-8"))
        varieties = tomllib.loads((data / "grape_varieties.toml").read_text(encoding="utf-8"))
        facts = tomllib.loads((data / "facts.toml").read_text(encoding="utf-8"))
        return cls(
            TypeAdapter(list[Appellation]).validate_python(appellations["appellation"]),
            TypeAdapter(list[GrapeVariety]).validate_python(varieties["variety"]),
            TypeAdapter(list[VerifiedFact]).validate_python(facts["fact"]),
        )

    def find_appellation(self, name: str) -> Appellation | None:
        key = normalize(name)
        # Try the exact name first so canonical names that start like a prefix still match.
        return self._appellations.get(key) or self._appellations.get(
            _DESIGNATION_PREFIX.sub("", key)
        )

    def find_variety(
        self, name: str, appellation: Appellation | None = None
    ) -> GrapeVariety | None:
        """The grape called `name`; the appellation's own naming wins over the general list."""
        key = normalize(name)
        if appellation is not None:
            local = {
                normalize(local): canonical for local, canonical in appellation.grape_names.items()
            }
            if (canonical := local.get(key)) is not None:
                return self._varieties.get(normalize(canonical))
        if found := self._varieties.get(key):
            return found
        if (match := _NAME_WITH_ALIAS.match(key)) is None:
            return None
        # Both names must be the same grape, or a wrong pairing would pass validation.
        first, second = (self._varieties.get(part) for part in match.groups())
        return first if first is not None and first == second else None

    def varieties_mentioned(self, text: str) -> list[GrapeVariety]:
        """Grapes named in `text`, by canonical name or synonym, as whole words."""
        haystack = normalize(text)
        found: dict[str, GrapeVariety] = {}
        for alias, variety in self._varieties.items():
            if _contains_words(haystack, alias):
                found[variety.name] = variety
        return list(found.values())

    def facts_mentioned(self, text: str) -> list[VerifiedFact]:
        """Verified facts about the terms named in `text`."""
        haystack = normalize(text)
        return [
            fact
            for fact in self._facts
            if any(_contains_words(haystack, normalize(word)) for word in fact.keywords)
        ]
