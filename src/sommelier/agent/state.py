"""Graph state: the record LangGraph passes between nodes and saves after each one."""

from typing import Annotated, NotRequired, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph import add_messages
from pydantic import BaseModel, Field

from sommelier.agent.schemas import Intent, Recommendation


class PairingRequest(BaseModel):
    """Everything known so far about the dish and the preferences."""

    dish: str | None = Field(default=None, min_length=1, max_length=200)
    preferences: list[str] = Field(default_factory=list)

    def missing_fields(self) -> list[str]:
        """Required data still unknown: ["dish"] or none (FR-006)."""
        return ["dish"] if self.dish is None else []


class AgentState(TypedDict):
    """`messages` accumulates (reducer `add_messages`); the other fields hold the last turn.

    They are NotRequired because a new conversation starts with messages only.
    """

    messages: Annotated[list[AnyMessage], add_messages]
    request: NotRequired[PairingRequest]
    intent: NotRequired[Intent]
    recommendations: NotRequired[list[Recommendation]]
