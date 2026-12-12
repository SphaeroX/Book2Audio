"""Tests for the podcast script data model (Task_09)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from book2audio.models import (
    ROLE_LABELS,
    PodcastScript,
    PodcastSpeaker,
    PodcastTurn,
    SpeakerRole,
)

SPEAKERS = [
    PodcastSpeaker(role=SpeakerRole.HOST, name="Lena"),
    PodcastSpeaker(role=SpeakerRole.EXPERT, name="Jonas"),
]


def turn(number: int, role: SpeakerRole, text: str, **kwargs) -> PodcastTurn:
    return PodcastTurn(id=f"t{number:03d}", speaker=role, text=text, **kwargs)


def make_script(turns: list[PodcastTurn], speakers=SPEAKERS) -> PodcastScript:
    return PodcastScript(
        title="Kleine Wärmelehre",
        author="Erika Muster",
        language="de",
        source_name="waerme.pdf",
        source_chars=200,
        max_chars=260,
        speakers=speakers,
        turns=turns,
    )


def test_script_has_two_speakers_turns_and_counts_characters():
    script = make_script(
        [
            turn(1, SpeakerRole.HOST, "Willkommen! Heute: Kleine Wärmelehre von Erika Muster."),
            turn(2, SpeakerRole.EXPERT, "Danke, Lena.", style="freundlich"),
        ]
    )
    assert script.full_text() == (
        "Willkommen! Heute: Kleine Wärmelehre von Erika Muster.\n\nDanke, Lena."
    )
    assert script.script_chars == len(script.full_text())
    assert script.speaker(SpeakerRole.EXPERT).name == "Jonas"
    assert ROLE_LABELS[SpeakerRole.HOST] == "Gastgeber"
    assert ROLE_LABELS[SpeakerRole.EXPERT] == "Fachperson"


def test_script_round_trips_through_json(tmp_path):
    script = make_script([turn(1, SpeakerRole.HOST, "Hallo."), turn(2, SpeakerRole.EXPERT, "Hi.")])
    script.save(tmp_path / "podcast_script.json")
    assert PodcastScript.load(tmp_path / "podcast_script.json") == script


@pytest.mark.parametrize(
    "speakers",
    [
        [SPEAKERS[0]],
        [SPEAKERS[0], SPEAKERS[0]],
        [SPEAKERS[0], PodcastSpeaker(role=SpeakerRole.EXPERT, name="Lena")],
        [*SPEAKERS, PodcastSpeaker(role=SpeakerRole.EXPERT, name="Max")],
    ],
)
def test_exactly_two_speakers_with_different_roles_and_names(speakers):
    with pytest.raises(ValidationError):
        make_script([turn(1, SpeakerRole.HOST, "Hallo.")], speakers=speakers)


def test_turn_text_must_not_be_blank():
    with pytest.raises(ValidationError):
        turn(1, SpeakerRole.HOST, "   ")


def test_markdown_names_speakers_with_roles():
    script = make_script(
        [turn(1, SpeakerRole.HOST, "Hallo Jonas."), turn(2, SpeakerRole.EXPERT, "Hallo Lena.")]
    )
    script.warnings = ["Ein Hinweis."]
    markdown = script.to_markdown()
    assert markdown.startswith("# Kleine Wärmelehre")
    assert "Podcast" in markdown
    assert "Lena (Gastgeber)" in markdown and "Jonas (Fachperson)" in markdown
    assert "**Lena:** Hallo Jonas." in markdown
    assert "**Jonas:** Hallo Lena." in markdown
    assert "- Ein Hinweis." in markdown
