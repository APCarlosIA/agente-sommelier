"""Sample recommendations shared by the tests; all valid against the real catalog."""

from sommelier.agent.schemas import Recommendation, RecommendationSet

RIOJA = Recommendation(
    style="tinto crianza de corte clásico",
    appellation="Rioja",
    grape_varieties=["Tempranillo", "Graciano"],
    justification="Los taninos suaves acompañan la grasa del cordero sin taparlo.",
)
RIAS_BAIXAS = Recommendation(
    style="blanco joven",
    appellation="Rías Baixas",
    grape_varieties=["Albariño"],
    justification="Su acidez alta limpia el paladar y realza el sabor del marisco.",
)
CAVA = Recommendation(
    style="espumoso brut nature",
    appellation="Cava",
    grape_varieties=["Macabeo", "Xarel·lo", "Parellada"],
    justification="La burbuja y la acidez cortan la grasa de los fritos y refrescan.",
)

PAIR = RecommendationSet(recommendations=[RIOJA, RIAS_BAIXAS])
TRIO = RecommendationSet(recommendations=[RIOJA, RIAS_BAIXAS, CAVA])
