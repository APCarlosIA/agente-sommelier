"""Claude Code adapter (FR-014): command line, replies and failures. The CLI is always faked."""

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest
from langchain_core.callbacks import UsageMetadataCallbackHandler
from langchain_core.exceptions import OutputParserException
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from pydantic import BaseModel

from sommelier.errors import InvalidOutputError, ProviderError
from sommelier.llm import ClaudeCodeChat

MODEL = "claude-haiku-5-5"


class Dish(BaseModel):
    dish: str


def cli_output(**overrides: Any) -> str:
    reply: dict[str, Any] = {
        "subtype": "success",
        "is_error": False,
        "result": "Un Rioja.",
        "usage": {"input_tokens": 10, "cache_read_input_tokens": 5, "output_tokens": 3},
    }
    return json.dumps(reply | overrides)


class FakeCli:
    """Stands in for `subprocess.run`: replays outputs and records how it was called."""

    def __init__(self, *outputs: str | Exception) -> None:
        self.outputs = list(outputs)
        self.commands: list[list[str]] = []
        self.options: list[dict[str, Any]] = []
        self.system_prompts: list[str] = []

    def __call__(self, command: list[str], **options: Any) -> subprocess.CompletedProcess[str]:
        self.commands.append(command)
        self.options.append(options)
        # The file lives in a temporary folder, so it must be read during the call.
        prompt_file = Path(command[command.index("--system-prompt-file") + 1])
        self.system_prompts.append(prompt_file.read_text(encoding="utf-8"))
        output = self.outputs.pop(0)
        if isinstance(output, Exception):
            raise output
        return subprocess.CompletedProcess(command, 0, stdout=output, stderr="")


def found(name: str) -> str:
    return f"/bin/{name}"


def not_found(name: str) -> None:
    return None


def no_wait(seconds: float) -> None:
    return None


def install(monkeypatch: pytest.MonkeyPatch, *outputs: str | Exception) -> FakeCli:
    cli = FakeCli(*outputs)
    monkeypatch.setattr("sommelier.llm.subprocess.run", cli)
    monkeypatch.setattr("sommelier.llm.shutil.which", found)
    monkeypatch.setattr("sommelier.llm.time.sleep", no_wait)
    return cli


def model(max_retries: int = 0) -> ClaudeCodeChat:
    return ClaudeCodeChat(model_name=MODEL, effort="medium", max_retries=max_retries)


def option(command: list[str], flag: str) -> str:
    return command[command.index(flag) + 1]


def test_calls_the_cli_isolated_with_model_effort_and_no_tools(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cli = install(monkeypatch, cli_output())

    reply = model().invoke([SystemMessage("Eres sumiller."), HumanMessage("¿Qué bebo?")])

    command = cli.commands[0]
    assert option(command, "--model") == MODEL
    assert option(command, "--effort") == "medium"
    assert option(command, "--tools") == ""
    assert "--safe-mode" in command
    assert "--no-session-persistence" in command
    assert cli.system_prompts == ["Eres sumiller."]
    assert cli.options[0]["input"] == "¿Qué bebo?"
    assert reply.content == "Un Rioja."


def test_api_keys_never_reach_the_cli_so_the_subscription_pays(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-should-not-be-used")
    monkeypatch.setenv("CLAUDE_CODE_EFFORT_LEVEL", "max")  # would override --effort
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "subscription-token")
    cli = install(monkeypatch, cli_output())

    model().invoke("hola")

    env = cli.options[0]["env"]
    assert "ANTHROPIC_API_KEY" not in env
    assert "CLAUDE_CODE_EFFORT_LEVEL" not in env
    assert env["CLAUDE_CODE_OAUTH_TOKEN"] == "subscription-token"


def test_history_is_sent_as_json_so_user_text_cannot_forge_a_turn(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cli = install(monkeypatch, cli_output())

    model().invoke([HumanMessage("Cordero"), AIMessage("Un tinto."), HumanMessage("¿Otro?")])

    transcript = cli.options[0]["input"].split("\n", 1)[1]
    assert json.loads(transcript) == [
        {"role": "user", "content": "Cordero"},
        {"role": "assistant", "content": "Un tinto."},
        {"role": "user", "content": "¿Otro?"},
    ]


def test_token_usage_reaches_langchain_callbacks(monkeypatch: pytest.MonkeyPatch) -> None:
    install(monkeypatch, cli_output())
    usage = UsageMetadataCallbackHandler()

    model().invoke("hola", config={"callbacks": [usage]})

    assert usage.usage_metadata[MODEL]["input_tokens"] == 15
    assert usage.usage_metadata[MODEL]["output_tokens"] == 3


def test_structured_output_sends_the_schema_and_returns_the_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cli = install(monkeypatch, cli_output(structured_output={"dish": "paella"}))

    reply = model().with_structured_output(Dish).invoke("paella")

    assert reply == Dish(dish="paella")
    assert json.loads(option(cli.commands[0], "--json-schema")) == Dish.model_json_schema()


def test_missing_structured_output_is_a_parsing_error(monkeypatch: pytest.MonkeyPatch) -> None:
    install(monkeypatch, cli_output())
    with pytest.raises(OutputParserException):
        model().with_structured_output(Dish).invoke("paella")


def test_cli_giving_up_on_the_schema_is_an_invalid_output(monkeypatch: pytest.MonkeyPatch) -> None:
    failed = cli_output(subtype="error_max_structured_output_retries", is_error=True)
    cli = install(monkeypatch, failed)
    with pytest.raises(InvalidOutputError):
        model(max_retries=2).with_structured_output(Dish).invoke("paella")
    assert len(cli.commands) == 1  # the recommend node retries with feedback, not the client


@pytest.mark.parametrize(
    "failure",
    [
        cli_output(is_error=True, subtype="error_during_execution", result="rate limited"),
        "not json",
        subprocess.TimeoutExpired("claude", 1),
    ],
)
def test_transient_failures_are_retried(
    monkeypatch: pytest.MonkeyPatch, failure: str | Exception
) -> None:
    cli = install(monkeypatch, failure, cli_output())
    assert model(max_retries=1).invoke("hola").content == "Un Rioja."
    assert len(cli.commands) == 2


def test_persistent_failure_raises_provider_error(monkeypatch: pytest.MonkeyPatch) -> None:
    cli = install(monkeypatch, "not json", "not json")
    with pytest.raises(ProviderError):
        model(max_retries=1).invoke("hola")
    assert len(cli.commands) == 2


def test_missing_cli_raises_provider_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("sommelier.llm.shutil.which", not_found)
    with pytest.raises(ProviderError, match="claude"):
        model().invoke("hola")
