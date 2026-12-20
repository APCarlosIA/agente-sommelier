"""Business rules for recommendations: checked in code so they hold 100% of the time.

Error messages are in Spanish because they are sent back to the LLM so it can correct itself.
"""

from sommelier.agent.schemas import Recommendation
from sommelier.catalog import Catalog


def find_recommendation_errors(
    recommendations: list[Recommendation], catalog: Catalog
) -> list[str]:
    """Return one readable error per broken rule; an empty list means every rule holds."""
    errors: list[str] = []
    for number, recommendation in enumerate(recommendations, start=1):
        prefix = f"Recomendación {number}"
        appellation = catalog.find_appellation(recommendation.appellation)
        if appellation is None:
            errors.append(
                f"{prefix}: '{recommendation.appellation}' no es una denominación española "
                "reconocida."
            )
        for grape in recommendation.grape_varieties:
            variety = catalog.find_variety(grape, appellation)
            if variety is None:
                errors.append(f"{prefix}: '{grape}' no es una variedad de uva reconocida.")
            elif (
                appellation and appellation.varieties and variety.name not in appellation.varieties
            ):
                errors.append(
                    f"{prefix}: '{grape}' no está autorizada en {appellation.name}. "
                    f"Variedades admitidas: {', '.join(appellation.varieties)}."
                )
    return errors
