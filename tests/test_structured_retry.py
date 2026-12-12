"""Tests for the validated structured call with exactly one retry, and the fake's answer queues."""

from __future__ import annotations

import pytest
from pydantic import BaseModel

from book2audio.llm import (
    FakeLLMClient,
    GeminiInvalidResponseError,
    GeminiUnavailableError,
    InvalidAnswerError,
    generate_validated,
)


class Answer(BaseModel):
    value: int


def test_fake_structured_answers_can_be_a_queue_with_errors():
    fake = FakeLLMClient(
        structured_responses={
            Answer: [GeminiInvalidResponseError("kaputt"), {"value": 1}, {"value": 2}]
        }
    )

    with pytest.raises(GeminiInvalidResponseError):
        fake.generate_structured("x", Answer)
    assert fake.generate_structured("x", Answer).value == 1
    assert fake.generate_structured("x", Answer).value == 2
    assert fake.generate_structured("x", Answer).value == 2  # last answer repeats
    assert len(fake.calls) == 4


def test_valid_answer_needs_one_call():
    fake = FakeLLMClient(structured_responses={Answer: {"value": 7}})

    result = generate_validated(fake, "frage", Answer, system_instruction="sys", model="m")

    assert result.value == 7
    assert len(fake.calls) == 1
    call = fake.calls[0]
    assert call.prompt == "frage"
    assert call.kwargs["system_instruction"] == "sys"
    assert call.kwargs["model"] == "m"


def test_invalid_json_is_retried_exactly_once_then_succeeds():
    fake = FakeLLMClient(
        structured_responses={Answer: [GeminiInvalidResponseError("kaputt"), {"value": 3}]}
    )

    assert generate_validated(fake, "frage", Answer).value == 3
    assert len(fake.calls) == 2
    assert fake.calls[1].prompt.startswith("frage")
    assert "ungültig" in fake.calls[1].prompt  # the retry tells the model what went wrong


def test_two_invalid_answers_raise_after_exactly_two_calls():
    fake = FakeLLMClient(structured_responses={Answer: [GeminiInvalidResponseError("kaputt")]})

    with pytest.raises(GeminiInvalidResponseError):
        generate_validated(fake, "frage", Answer)
    assert len(fake.calls) == 2


def test_local_validation_failure_is_retried_with_the_reason():
    def check(answer: Answer) -> None:
        if answer.value < 0:
            raise InvalidAnswerError("Der Wert darf nicht negativ sein.")

    fake = FakeLLMClient(structured_responses={Answer: [{"value": -1}, {"value": 5}]})

    assert generate_validated(fake, "frage", Answer, validate=check).value == 5
    assert len(fake.calls) == 2
    assert "Der Wert darf nicht negativ sein." in fake.calls[1].prompt


def test_local_validation_failing_twice_raises_with_the_reason():
    def check(answer: Answer) -> None:
        raise InvalidAnswerError("immer falsch")

    fake = FakeLLMClient(structured_responses={Answer: {"value": 1}})

    with pytest.raises(InvalidAnswerError, match="immer falsch"):
        generate_validated(fake, "frage", Answer, validate=check)
    assert len(fake.calls) == 2


def test_other_gemini_errors_are_not_retried_here():
    fake = FakeLLMClient(error=GeminiUnavailableError("überlastet"))

    with pytest.raises(GeminiUnavailableError):
        generate_validated(fake, "frage", Answer)
    assert len(fake.calls) == 1


def test_images_are_passed_on_every_attempt():
    from book2audio.llm import ImageInput

    image = ImageInput(data=b"\x89PNG", mime_type="image/png")
    fake = FakeLLMClient(
        structured_responses={Answer: [GeminiInvalidResponseError("kaputt"), {"value": 3}]}
    )

    generate_validated(fake, "frage", Answer, images=[image])

    assert [call.kwargs["images"] for call in fake.calls] == [[image], [image]]
