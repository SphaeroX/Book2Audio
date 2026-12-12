"""Tests for prompt files and their placeholder rendering."""

from __future__ import annotations

import pytest

from book2audio.prompts import load_prompt, render_prompt

PROMPT_NAMES = ("analyze_system", "analyze", "rewrite_system", "rewrite")


@pytest.mark.parametrize("name", PROMPT_NAMES)
def test_prompt_files_exist_and_are_not_empty(name: str):
    assert len(load_prompt(name).strip()) > 50


def test_render_replaces_all_placeholders():
    text = render_prompt("analyze", title="T", author="A", language="de", body="Text")

    assert "{{" not in text
    assert "Text" in text


def test_render_rejects_missing_values():
    with pytest.raises(KeyError):
        render_prompt("analyze", title="T")


def test_render_rejects_unknown_values():
    with pytest.raises(KeyError):
        render_prompt("analyze", title="T", author="A", language="de", body="x", extra="y")


def test_unknown_prompt_raises():
    with pytest.raises(FileNotFoundError):
        load_prompt("gibt_es_nicht")


def test_pause_tags_in_rewrite_rules_are_the_documented_english_form():
    rules = load_prompt("rewrite_system")

    assert "<short pause>" in rules
    assert "<long pause>" in rules
    assert "<kurze Pause>" not in rules


def test_auto_mode_reason_is_written_in_the_language_of_the_book():
    """Task_13: an English book gets an English reason (shown in the English interface)."""
    rules = load_prompt("voice_choice_system")
    reason_rule = next(line for line in rules.splitlines() if line.startswith("- `reason`"))

    assert "Sprache des Buchs" in reason_rule
    assert "auf Deutsch" not in reason_rule


@pytest.mark.parametrize("name", ["analyze_system", "voice_choice_system"])
def test_language_rules_say_that_german_instructions_do_not_set_the_language(name: str):
    """Task_13: an English book got a German profile and reason because the prompts are German."""
    assert "auch wenn diese Anweisungen deutsch sind" in load_prompt(name)
