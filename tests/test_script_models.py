"""Tests for the profile and script data models (no network)."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from book2audio.models import BookProfile, Script, ScriptSegment, SegmentKind


def make_profile(**overrides: object) -> BookProfile:
    data: dict[str, object] = {
        "language": "de",
        "genre": "Populärwissenschaftliches Sachbuch",
        "is_nonfiction": True,
        "subject": "Physik",
        "tone": "leicht, erzählend, staunend",
        "audience": "interessierte Laien",
        "summary": "Kurze Einführung in die moderne Physik.",
    }
    data.update(overrides)
    return BookProfile.model_validate(data)


def make_script() -> Script:
    return Script(
        title="Sieben kurze Lektionen über Physik",
        author="Carlo Rovelli",
        language="de",
        source_name="ebook.pdf",
        source_chars=100,
        max_chars=130,
        segments=[
            ScriptSegment(id="s001", kind=SegmentKind.ANNOUNCEMENT, text="Ansage."),
            ScriptSegment(
                id="s002", kind=SegmentKind.TRANSITION, text="Vorwort.", source_block_ids=["b1"]
            ),
            ScriptSegment(
                id="s003",
                kind=SegmentKind.NARRATION,
                text="Ein Satz. <short pause> Noch einer.",
                source_block_ids=["b2", "b3"],
            ),
        ],
    )


def test_profile_normalizes_language_code():
    assert make_profile(language=" DE-de ").language == "de-DE"
    assert make_profile(language="en").language == "en"


@pytest.mark.parametrize("bad", ["Deutsch", "", "d", "german language"])
def test_profile_rejects_language_names(bad: str):
    with pytest.raises(ValidationError):
        make_profile(language=bad)


def test_profile_subject_is_optional():
    assert make_profile(subject=None).subject is None


def test_segment_kinds_cover_announcement_transition_narration_figure_table():
    assert {k.value for k in SegmentKind} == {
        "announcement",
        "transition",
        "narration",
        "figure",
        "table",
    }


def test_segment_text_must_not_be_blank():
    with pytest.raises(ValidationError):
        ScriptSegment(id="s001", kind=SegmentKind.NARRATION, text="   ")


def test_script_full_text_and_char_count():
    script = make_script()

    assert script.full_text() == "Ansage.\n\nVorwort.\n\nEin Satz. <short pause> Noch einer."
    assert script.script_chars == len(script.full_text())


def test_script_json_round_trip(tmp_path: Path):
    script = make_script()
    path = tmp_path / "script.json"

    script.save(path)
    loaded = Script.load(path)

    assert loaded == script
    raw = path.read_text(encoding="utf-8")
    assert "Lektionen über Physik" in raw  # unescaped UTF-8
    assert '"script_chars"' in raw


def test_script_markdown_lists_segments_in_order_with_kind_and_sources():
    md = make_script().to_markdown()

    assert md.startswith("# Sieben kurze Lektionen über Physik")
    assert "Carlo Rovelli" in md
    first, second, third = (md.index(s) for s in ("s001", "s002", "s003"))
    assert first < second < third
    assert "Ansage" in md and "Überleitung" in md and "Erzähltext" in md
    assert "b2, b3" in md
    assert "Ein Satz. <short pause> Noch einer." in md


def test_profile_json_round_trip(tmp_path: Path):
    profile = make_profile()
    path = tmp_path / "profile.json"

    profile.save(path)

    assert BookProfile.load(path) == profile
