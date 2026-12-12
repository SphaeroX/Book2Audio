"""Tests for splitting the audiobook script into TTS chunks (`book2audio.tts`)."""

from __future__ import annotations

import re

import pytest

from book2audio import config
from book2audio.models import Script, ScriptSegment, SegmentKind
from book2audio.tts import (
    PAUSE_FIGURE_MS,
    PAUSE_HEADING_MS,
    PAUSE_PARAGRAPH_MS,
    PAUSE_WITHIN_SEGMENT_MS,
    pause_between,
    split_script,
    split_text,
)

SENTENCE = "Die Wärme fließt vom warmen zum kalten Körper, und das gilt überall in der Natur. "


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def make_script(*segments: tuple[str, str]) -> Script:
    return Script(
        title="Titel",
        author="Autor",
        language="de",
        source_name="x.pdf",
        source_chars=100,
        max_chars=130,
        segments=[
            ScriptSegment(id=f"s{i:03d}", kind=SegmentKind(kind), text=text)
            for i, (kind, text) in enumerate(segments, start=1)
        ],
    )


def test_short_text_is_one_chunk():
    assert split_text("Ein kurzer Satz.", 100) == ["Ein kurzer Satz."]


def test_long_text_is_split_at_sentence_boundaries_and_complete():
    text = (SENTENCE * 12).strip()
    parts = split_text(text, 300)
    assert len(parts) > 1
    assert all(len(p) <= 300 for p in parts)
    assert all(p.endswith(".") for p in parts)  # cut after a sentence
    assert norm(" ".join(parts)) == norm(text)


def test_paragraph_boundaries_are_preferred():
    first = (SENTENCE * 2).strip()
    second = (SENTENCE * 2).strip()
    parts = split_text(f"{first}\n{second}", 2 * len(first))
    assert parts == [first, second]


def test_overlong_sentence_falls_back_to_word_boundaries():
    text = " ".join(["Wort"] * 200)  # no sentence end at all
    parts = split_text(text, 120)
    assert all(len(p) <= 120 for p in parts)
    assert norm(" ".join(parts)) == norm(text)
    assert all(not p.startswith(" ") and not p.endswith(" ") for p in parts)


def test_tags_are_never_cut():
    text = " ".join(["Wort"] * 18) + " <long pause> " + " ".join(["Wort"] * 18)
    for limit in range(40, 120, 3):
        parts = split_text(text, limit)
        for part in parts:
            assert part.count("<") == part.count(">"), (limit, part)
            assert "<long" not in part or "<long pause>" in part
        assert norm(" ".join(parts)) == norm(text)


def test_tag_stays_with_the_preceding_sentence():
    text = "Erster Satz ist hier. <short pause> Zweiter Satz folgt."
    parts = split_text(text, 40)
    assert parts[0] == "Erster Satz ist hier. <short pause>"
    assert parts[1] == "Zweiter Satz folgt."


def test_split_script_one_chunk_per_segment_in_order():
    script = make_script(
        ("announcement", "Titel, von Autor."),
        ("transition", "Vorwort."),
        ("narration", SENTENCE.strip()),
    )
    chunks = split_script(script)
    assert [c.segment_id for c in chunks] == ["s001", "s002", "s003"]
    assert [c.id for c in chunks] == ["c001", "c002", "c003"]
    assert [c.text for c in chunks] == [s.text for s in script.segments]
    assert chunks[-1].pause_after_ms == 0


def test_split_script_respects_target_size_and_keeps_text_complete():
    long_text = (SENTENCE * 40).strip()
    script = make_script(("announcement", "Titel."), ("narration", long_text))
    chunks = split_script(script, max_chars=500)
    assert all(len(c.text) <= 500 for c in chunks)
    narration = [c for c in chunks if c.segment_id == "s002"]
    assert len(narration) > 1
    assert [c.part for c in narration] == list(range(1, len(narration) + 1))
    assert all(c.parts == len(narration) for c in narration)
    assert norm(" ".join(c.text for c in narration)) == norm(long_text)
    assert all(c.pause_after_ms == PAUSE_WITHIN_SEGMENT_MS for c in narration[:-1])


def test_default_target_is_far_below_the_token_limit():
    assert config.TTS_CHUNK_CHARS <= 2000  # 8,192 input tokens ≈ 25,000+ characters
    script = make_script(("narration", (SENTENCE * 60).strip()))
    assert all(len(c.text) <= config.TTS_CHUNK_CHARS for c in split_script(script))


def test_split_script_rejects_nonsense_target():
    with pytest.raises(ValueError):
        split_script(make_script(("narration", "Text.")), max_chars=20)


@pytest.mark.parametrize(
    ("before", "after", "expected"),
    [
        ("narration", "narration", PAUSE_PARAGRAPH_MS),
        ("announcement", "transition", PAUSE_HEADING_MS),
        ("transition", "narration", PAUSE_HEADING_MS),
        ("narration", "transition", PAUSE_HEADING_MS),
        ("narration", "figure", PAUSE_FIGURE_MS),
        ("table", "narration", PAUSE_FIGURE_MS),
    ],
)
def test_pauses_between_segments(before: str, after: str, expected: int):
    assert pause_between(SegmentKind(before), SegmentKind(after)) == expected


def test_pause_lengths_are_ordered():
    assert PAUSE_WITHIN_SEGMENT_MS < PAUSE_PARAGRAPH_MS < PAUSE_FIGURE_MS <= PAUSE_HEADING_MS
    assert PAUSE_HEADING_MS <= 1500
