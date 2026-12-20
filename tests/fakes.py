"""Test doubles. Unit tests never touch the network: they use this fake chat model."""

from typing import Any

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models import BaseChatModel, LanguageModelInput
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import Runnable, RunnableLambda
from pydantic import BaseModel, Field


class FakeStructuredChatModel(BaseChatModel):
    """Chat model that answers from queues and records every call.

    - `structured_replies`: returned by `with_structured_output(...).invoke()`, in order;
      an Exception in the queue is raised instead, to simulate provider failures.
    - `text_replies`: returned by plain `invoke()` as AIMessage content; an Exception is raised.
    - `calls`: the message list received by each call, for assertions.
    """

    structured_replies: list[BaseModel | Exception] = Field(
        default_factory=list[BaseModel | Exception]
    )
    text_replies: list[str | Exception] = Field(default_factory=list[str | Exception])
    calls: list[list[BaseMessage]] = Field(default_factory=list[list[BaseMessage]])

    @property
    def _llm_type(self) -> str:
        return "fake-structured"

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        self.calls.append(messages)
        item = self.text_replies.pop(0)
        if isinstance(item, Exception):
            raise item
        message = AIMessage(content=item)
        return ChatResult(generations=[ChatGeneration(message=message)])

    def with_structured_output(
        self, schema: dict[str, Any] | type, *, include_raw: bool = False, **kwargs: Any
    ) -> Runnable[LanguageModelInput, dict[str, Any] | BaseModel]:
        def reply(model_input: LanguageModelInput) -> BaseModel:
            self.calls.append(self._convert_input(model_input).to_messages())
            item = self.structured_replies.pop(0)
            if isinstance(item, Exception):
                raise item
            return item

        return RunnableLambda(reply)
