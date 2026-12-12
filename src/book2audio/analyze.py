"""Book analysis: language, genre, non-fiction, subject, tone, audience (one Gemini call)."""

from __future__ import annotations

import logging

from book2audio import config
from book2audio.llm import GeminiInvalidResponseError, LLMClient, generate_validated
from book2audio.models import BODY_SEPARATOR, Book, BookProfile
from book2audio.prompts import load_prompt, render_prompt

logger = logging.getLogger(__name__)


class AnalysisError(Exception):
    """The book analysis failed; German message for the user."""


def analyze_book(book: Book, *, client: LLMClient) -> BookProfile:
    """Classify the book with the cheap model; retries once on invalid answers.

    Long books are classified on their opening (`ANALYSIS_SAMPLE_CHARS`, cut at a block
    boundary where possible).
    """
    body = _sample(book.body_text(), config.ANALYSIS_SAMPLE_CHARS)
    if not body.strip():
        raise AnalysisError("Buchanalyse nicht möglich: Das Buch enthält keinen Fließtext.")
    prompt = render_prompt(
        "analyze",
        title=book.title,
        author=book.author or "unbekannt",
        language=book.language or "unbekannt",
        body=body,
    )
    try:
        profile = generate_validated(
            client,
            prompt,
            BookProfile,
            system_instruction=load_prompt("analyze_system"),
            model=config.MODEL_FAST,
        )
    except GeminiInvalidResponseError as exc:
        raise AnalysisError(
            f"Die Buchanalyse ist fehlgeschlagen: Gemini hat zweimal keine gültige Antwort "
            f"geliefert ({exc})"
        ) from exc
    logger.info("Book profile: %s", profile.model_dump())
    return profile


def _sample(body: str, max_chars: int) -> str:
    if len(body) <= max_chars:
        return body
    cut = body.rfind(BODY_SEPARATOR, 0, max_chars)
    return body[:cut] if cut > max_chars // 2 else body[:max_chars]
