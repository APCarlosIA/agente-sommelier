"""Structured-output schemas: the forms the LLM must fill in instead of writing free text.

Field descriptions are in Spanish because they are sent to the LLM as instructions.
"""

from typing import Literal

from pydantic import BaseModel, Field

Intent = Literal["recommend", "question", "foreign_wine", "off_topic"]


class Understanding(BaseModel):
    """Lo que el LLM entiende del último mensaje del usuario."""

    intent: Intent = Field(
        description=(
            "recommend: pide o ajusta una recomendación de vino para comer; "
            "question: pregunta general sobre vino español; "
            "foreign_wine: pregunta por vino de fuera de España; "
            "off_topic: nada que ver con vino ni comida."
        )
    )
    dish: str | None = Field(default=None, description="Plato mencionado en este mensaje.")
    preferences: list[str] | None = Field(
        default=None,
        description=(
            "Preferencias nuevas sobre el vino (color, estilo, madera...); null si el mensaje "
            "no menciona ninguna."
        ),
    )


class Recommendation(BaseModel):
    """Un vino recomendado: estilo, denominación, uvas y por qué marida con el plato."""

    style: str = Field(
        min_length=3,
        max_length=120,
        description=(
            "Estilo del vino, p. ej. 'tinto reserva de corte clásico'. Sin marcas ni bodegas."
        ),
    )
    appellation: str = Field(
        min_length=1, description="Nombre de la denominación española, p. ej. 'Ribera del Duero'."
    )
    grape_varieties: list[str] = Field(
        min_length=1,
        max_length=5,
        description="Variedades de uva de ese estilo en esa DO.",
    )
    justification: str = Field(
        min_length=20,
        max_length=600,
        description="Por qué marida con el plato, en español y sin mencionar precios.",
    )


class RecommendationSet(BaseModel):
    """Dos o tres opciones distintas para el plato."""

    recommendations: list[Recommendation] = Field(min_length=2, max_length=3)
