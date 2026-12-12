"""Exceptions of the Gemini wrapper. Messages are German and meant for the user."""

from __future__ import annotations


class GeminiError(Exception):
    """Base class for all Gemini call failures."""


class GeminiUnavailableError(GeminiError):
    """Rate limit, server or network errors persisted through all retries."""


class GeminiRequestError(GeminiError):
    """The API rejected the request (4xx other than auth/not found); not retried."""


class GeminiAuthError(GeminiRequestError):
    """The API key was rejected (401/403)."""


class GeminiModelNotFoundError(GeminiRequestError):
    """The requested model does not exist for this key/API version (404)."""


class GeminiEmptyResponseError(GeminiError):
    """The API answered, but without usable text or audio."""


class GeminiInvalidResponseError(GeminiError):
    """The answer could not be parsed into the requested structure."""


class InvalidAnswerError(GeminiInvalidResponseError):
    """The answer matched the schema but failed a stage's own checks (message = reason)."""
