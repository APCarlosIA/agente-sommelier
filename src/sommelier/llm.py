"""Chat model backed by Claude Code in headless mode (`claude -p`).

The user's Claude subscription pays for the calls, which is why this runs the CLI instead of
calling an HTTP API: a subscription gives no API key. Every call starts a clean, tool-less
session, so the model only sees our prompt.
"""

import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.exceptions import OutputParserException
from langchain_core.language_models import BaseChatModel, LanguageModelInput
from langchain_core.messages import AIMessage, BaseMessage, SystemMessage
from langchain_core.messages.ai import UsageMetadata
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import Runnable, RunnableLambda
from pydantic import BaseModel, ValidationError

from sommelier.config import Effort, Settings
from sommelier.errors import InvalidOutputError, ProviderError

# Without our own system prompt the CLI would use its long coding-agent one.
DEFAULT_SYSTEM_PROMPT = "Answer the user's message."
HISTORY_HEADER = "Conversation so far as JSON, oldest first. Reply to the last user message."
ROLES = {"human": "user", "ai": "assistant"}
# Inherited Claude/Anthropic variables could switch billing to an API key or override the
# model or effort, so only these reach the CLI.
KEPT_CLAUDE_VARIABLES = {
    "CLAUDE_CODE_OAUTH_TOKEN",
    "CLAUDE_CONFIG_DIR",
    "CLAUDE_CODE_GIT_BASH_PATH",
}


class _Usage(BaseModel):
    input_tokens: int = 0
    cache_creation_input_tokens: int = 0
    cache_read_input_tokens: int = 0
    output_tokens: int = 0


class _CliReply(BaseModel):
    """The fields we use of `claude -p --output-format json`."""

    subtype: str
    is_error: bool
    result: str = ""
    structured_output: dict[str, Any] | None = None
    usage: _Usage = _Usage()


class ClaudeCodeChat(BaseChatModel):
    """LangChain chat model that answers through the Claude Code CLI."""

    model_name: str
    effort: Effort
    cli: str = "claude"
    timeout_seconds: float = 120
    max_retries: int = 2

    @property
    def _llm_type(self) -> str:
        return "claude-code"

    def with_structured_output(
        self, schema: dict[str, Any] | type, *, include_raw: bool = False, **kwargs: Any
    ) -> Runnable[LanguageModelInput, dict[str, Any] | BaseModel]:
        """Make the CLI fill `schema` (a Pydantic model) and return an instance of it."""
        if include_raw or not (isinstance(schema, type) and issubclass(schema, BaseModel)):
            raise NotImplementedError("only Pydantic schemas without include_raw are supported")

        def parse(message: AIMessage) -> BaseModel:
            data = message.additional_kwargs.get("structured_output")
            if data is None:
                raise OutputParserException("Claude Code returned no structured output")
            return schema.model_validate(data)

        return self.bind(json_schema=schema.model_json_schema()) | RunnableLambda(parse)

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        system, prompt = _split_prompt(messages)
        reply = self._ask_with_retries(system, prompt, kwargs.get("json_schema"))
        usage = reply.usage
        input_tokens = (
            usage.input_tokens + usage.cache_creation_input_tokens + usage.cache_read_input_tokens
        )
        message = AIMessage(
            content=reply.result,
            additional_kwargs={"structured_output": reply.structured_output},
            response_metadata={"model_name": self.model_name},
            usage_metadata=UsageMetadata(
                input_tokens=input_tokens,
                output_tokens=usage.output_tokens,
                total_tokens=input_tokens + usage.output_tokens,
            ),
        )
        return ChatResult(generations=[ChatGeneration(message=message)])

    def _ask_with_retries(
        self, system: str, prompt: str, json_schema: dict[str, Any] | None
    ) -> _CliReply:
        executable = shutil.which(self.cli)
        if executable is None:
            raise ProviderError(f"Claude Code CLI not found: {self.cli}")
        for attempt in range(self.max_retries):
            try:
                return self._ask(executable, system, prompt, json_schema)
            except InvalidOutputError:
                raise  # the caller retries with feedback; repeating the same call adds nothing
            except ProviderError:
                time.sleep(2**attempt)
        return self._ask(executable, system, prompt, json_schema)

    def _ask(
        self, executable: str, system: str, prompt: str, json_schema: dict[str, Any] | None
    ) -> _CliReply:
        # An empty folder as working directory: no project files, CLAUDE.md or memory.
        with tempfile.TemporaryDirectory() as folder:
            system_file = Path(folder) / "system.txt"
            system_file.write_text(system, encoding="utf-8")
            command = [
                executable,
                "--print",
                "--safe-mode",
                "--strict-mcp-config",
                "--no-session-persistence",
                *("--tools", ""),
                *("--model", self.model_name),
                *("--effort", self.effort),
                *("--output-format", "json"),
                *("--system-prompt-file", str(system_file)),
            ]
            if json_schema is not None:
                command += ["--json-schema", json.dumps(json_schema)]
            try:
                # The prompt goes through stdin: Windows limits the length of a command line.
                process = subprocess.run(
                    command,
                    input=prompt,
                    capture_output=True,
                    encoding="utf-8",
                    timeout=self.timeout_seconds,
                    cwd=folder,
                    env=_subscription_environment(),
                    check=False,  # failures are reported in the JSON reply
                )
            except (OSError, subprocess.TimeoutExpired) as error:
                raise ProviderError(str(error)) from error
        return _parse_reply(process)


def _parse_reply(process: subprocess.CompletedProcess[str]) -> _CliReply:
    try:
        reply = _CliReply.model_validate_json(process.stdout)
    except ValidationError as error:
        detail = process.stderr.strip() or process.stdout.strip()
        raise ProviderError(f"Claude Code exit {process.returncode}: {detail[:500]}") from error
    if "structured_output" in reply.subtype:
        raise InvalidOutputError(f"Claude Code could not fill the schema: {reply.subtype}")
    if reply.is_error:
        raise ProviderError(f"Claude Code failed ({reply.subtype}): {reply.result[:500]}")
    return reply


def _split_prompt(messages: list[BaseMessage]) -> tuple[str, str]:
    """Separate the system prompt from the conversation, which the CLI takes as a single text."""
    system = "\n\n".join(m.text for m in messages if isinstance(m, SystemMessage))
    turns = [m for m in messages if not isinstance(m, SystemMessage)]
    if len(turns) == 1:
        prompt = turns[0].text
    else:
        # JSON escapes the content, so a user cannot fake an assistant turn (prompt injection).
        history = [{"role": ROLES.get(m.type, m.type), "content": m.text} for m in turns]
        prompt = f"{HISTORY_HEADER}\n{json.dumps(history, ensure_ascii=False)}"
    return system or DEFAULT_SYSTEM_PROMPT, prompt


def _subscription_environment() -> dict[str, str]:
    return {
        name: value
        for name, value in os.environ.items()
        if name in KEPT_CLAUDE_VARIABLES or not name.startswith(("ANTHROPIC_", "CLAUDE"))
    }


def build_chat_model(settings: Settings, max_retries: int = 2) -> ClaudeCodeChat:
    """Build the agent's model from settings.

    Two retries keep the chat responsive; evals use more to ride out usage limits.
    """
    return ClaudeCodeChat(
        model_name=settings.llm_model,
        effort=settings.llm_effort,
        cli=settings.claude_cli,
        timeout_seconds=settings.llm_timeout_seconds,
        max_retries=max_retries,
    )
