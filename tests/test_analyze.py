"""Tests for the book analysis (fake client, no network)."""

from __future__ import annotations

import pytest

from book2audio import config
from book2audio.analyze import AnalysisError, analyze_book
from book2audio.llm import FakeLLMClient, GeminiInvalidResponseError
from book2audio.models import Book, BookProfile, HeadingBlock, ParagraphBlock, SourceFormat

PROFILE = {
    "language": "de",
    "genre": "Populärwissenschaftliches Sachbuch",
    "is_nonfiction": True,
    "subject": "Physik",
    "tone": "leicht, erzählend",
    "audience": "interessierte Laien",
    "summary": "Kurze Einführung in die moderne Physik.",
}


def make_book() -> Book:
    return Book(
        title="Kleine Wärmelehre",
        author="Erika Mustermann",
        language=None,
        source_format=SourceFormat.PDF,
        source_name="waerme.pdf",
        total_chars=1000,
        blocks=[
            HeadingBlock(id="b0005", text="Erstes Kapitel", level=1),
            ParagraphBlock(id="b0006", text="Wärme fließt vom warmen zum kalten Körper."),
            ParagraphBlock(id="b0007", text="Das ist der zweite Hauptsatz, z. B. bei 20 °C."),
        ],
    )


def test_analyze_returns_validated_profile_from_the_fast_model():
    fake = FakeLLMClient(structured_responses={BookProfile: PROFILE})

    profile = analyze_book(make_book(), client=fake)

    assert profile == BookProfile.model_validate(PROFILE)
    assert len(fake.calls) == 1
    call = fake.calls[0]
    assert call.kwargs["schema"] is BookProfile
    assert call.kwargs["model"] == config.MODEL_FAST
    assert call.kwargs["system_instruction"]


def test_analyze_prompt_contains_book_text_and_metadata():
    fake = FakeLLMClient(structured_responses={BookProfile: PROFILE})
    book = make_book()

    analyze_book(book, client=fake)

    prompt = fake.calls[0].prompt
    assert "Kleine Wärmelehre" in prompt
    assert "Erika Mustermann" in prompt
    for block in book.text_blocks():
        assert block.text in prompt
    assert "{{" not in prompt


def test_analyze_retries_exactly_once_on_invalid_answer():
    fake = FakeLLMClient(
        structured_responses={BookProfile: [GeminiInvalidResponseError("x"), PROFILE]}
    )

    assert analyze_book(make_book(), client=fake).language == "de"
    assert len(fake.calls) == 2


def test_analyze_fails_with_german_message_after_two_invalid_answers():
    fake = FakeLLMClient(structured_responses={BookProfile: [{**PROFILE, "language": "Deutsch"}]})

    with pytest.raises(AnalysisError, match="Buchanalyse"):
        analyze_book(make_book(), client=fake)
    assert len(fake.calls) == 2


def test_analyze_rejects_empty_book_without_calling_the_model():
    book = make_book().model_copy(update={"blocks": []})
    fake = FakeLLMClient(structured_responses={BookProfile: PROFILE})

    with pytest.raises(AnalysisError):
        analyze_book(book, client=fake)
    assert fake.calls == []


def test_long_books_are_analysed_on_a_sample():
    # Task_14: whole books – the cheap analysis only needs the opening.
    blocks = [
        ParagraphBlock(id=f"b{i:04d}", text=f"Absatz {i}: " + "Wärme fließt immer weiter. " * 20)
        for i in range(400)
    ]
    book = make_book().model_copy(update={"blocks": blocks})
    assert book.body_chars > 3 * config.ANALYSIS_SAMPLE_CHARS
    fake = FakeLLMClient(structured_responses={BookProfile: PROFILE})

    analyze_book(book, client=fake)

    prompt = fake.calls[0].prompt
    assert "Absatz 0:" in prompt
    assert "Absatz 399:" not in prompt
    assert len(prompt) < config.ANALYSIS_SAMPLE_CHARS + 3000
