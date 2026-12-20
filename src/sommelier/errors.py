"""Domain exceptions. Each error shown to the user maps to one of these classes."""


class SommelierError(Exception):
    """Base class for every error raised by this package."""


class ConfigError(SommelierError):
    """The `.env` configuration is missing or invalid."""


class ProviderError(SommelierError):
    """The LLM provider failed: network error, rate limit or unusable response."""


class InvalidOutputError(ProviderError):
    """The LLM answered, but not with the expected structure; worth retrying with feedback."""


class ConversationNotFoundError(SommelierError):
    """No conversation exists with the given id."""
