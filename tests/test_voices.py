"""Tests for the voice and style catalog (`book2audio.voices`)."""

from __future__ import annotations

import json

import pytest

from book2audio import config, voices
from book2audio.voices import (
    CLASSIC_VOICES,
    MAX_STYLE_CHARS,
    STYLE_PRESETS,
    VOICES,
    Gender,
    Pitch,
    StyleError,
    UnknownVoiceError,
    VoiceSource,
    resolve_style,
    resolve_voice,
)

CLASSIC_NAMES = {
    "Achernar", "Achird", "Algenib", "Algieba", "Alnilam", "Aoede", "Autonoe", "Callirrhoe",
    "Charon", "Despina", "Enceladus", "Erinome", "Fenrir", "Gacrux", "Iapetus", "Kore",
    "Laomedeia", "Leda", "Orus", "Puck", "Pulcherrima", "Rasalgethi", "Sadachbia",
    "Sadaltager", "Schedar", "Sulafat", "Umbriel", "Vindemiatrix", "Zephyr", "Zubenelgenubi",
}  # fmt: skip


def test_catalog_contains_the_30_classic_voices_with_properties():
    assert {v.id for v in CLASSIC_VOICES} == CLASSIC_NAMES
    for voice in CLASSIC_VOICES:
        assert voice.source is VoiceSource.CLASSIC
        assert voice.name == voice.id
        assert isinstance(voice.gender, Gender)
        assert isinstance(voice.pitch, Pitch)
        assert voice.persona
        assert voice.description  # German short description
        assert voice.language is None  # multilingual


def test_classic_voice_properties_match_the_research_table():
    rasalgethi = resolve_voice("Rasalgethi")
    assert (rasalgethi.gender, rasalgethi.pitch) == (Gender.MALE, Pitch.MEDIUM)
    assert rasalgethi.persona == "Educational Tutor"
    assert "Hörbüch" in rasalgethi.description
    kore = resolve_voice("Kore")
    assert (kore.gender, kore.pitch, kore.persona) == (
        Gender.FEMALE,
        Pitch.MEDIUM,
        "News & Podcast Host",
    )
    assert resolve_voice("Pulcherrima").gender is Gender.NEUTRAL
    assert resolve_voice("Achernar").pitch is Pitch.HIGH


def test_catalog_contains_curated_german_library_voices():
    library = [v for v in VOICES if v.source is VoiceSource.LIBRARY]
    assert 4 <= len(library) <= 12
    ids = {v.id for v in library}
    assert "de-de-storyteller-3" in ids  # verified by a live probe call in Task_07
    assert any(i.startswith("de-de-podcaster-") for i in ids)
    for voice in library:
        assert voice.language == "de-DE"
        assert voice.description and voice.persona


def test_voice_ids_are_unique_and_default_voice_exists():
    ids = [v.id.lower() for v in VOICES]
    assert len(ids) == len(set(ids))
    assert resolve_voice(config.DEFAULT_VOICE).id == config.DEFAULT_VOICE


def test_resolve_voice_is_case_insensitive():
    assert resolve_voice("rasalgethi").id == "Rasalgethi"
    assert resolve_voice("  KORE ").id == "Kore"
    assert resolve_voice("DE-DE-Storyteller-3").id == "de-de-storyteller-3"


def test_unknown_voice_raises_error_with_suggestions():
    with pytest.raises(UnknownVoiceError) as info:
        resolve_voice("Rasalgeti")
    message = str(info.value)
    assert "Rasalgeti" in message
    assert "Rasalgethi" in message
    assert info.value.suggestions[0] == "Rasalgethi"
    assert "book2audio voices" in message


def test_unknown_voice_without_close_match_still_suggests_voices():
    with pytest.raises(UnknownVoiceError) as info:
        resolve_voice("xyz")
    assert info.value.suggestions  # never an empty hint
    assert all(resolve_voice(s) for s in info.value.suggestions)


def test_style_presets_have_stable_ids_matching_the_design():
    assert [p.id for p in STYLE_PRESETS] == [
        "sachlich-klar",
        "warm-erzählend",
        "lebendig",
        "dramatisch",
        "ruhig",
        "didaktisch",
    ]
    for preset in STYLE_PRESETS:
        assert preset.label
        assert preset.description
        assert 10 <= len(preset.instruction) <= 120  # short instruction (drift)
    assert resolve_style(config.DEFAULT_STYLE).preset_id == config.DEFAULT_STYLE


def test_resolve_style_preset_by_id_case_and_umlaut_insensitive():
    style = resolve_style("Sachlich-Klar")
    assert style.preset_id == "sachlich-klar"
    assert style.instruction == STYLE_PRESETS[0].instruction
    assert resolve_style("warm-erzaehlend").preset_id == "warm-erzählend"
    assert resolve_style("warm-erzahlend").preset_id == "warm-erzählend"


def test_resolve_style_free_text():
    style = resolve_style("  ruhig, mit kleinen Pausen nach jedem Gedanken  ")
    assert style.preset_id is None
    assert style.instruction == "ruhig, mit kleinen Pausen nach jedem Gedanken"
    assert style.label == "eigener Stil"


def test_resolve_style_free_text_too_long():
    with pytest.raises(StyleError) as info:
        resolve_style("x" * (MAX_STYLE_CHARS + 5))
    assert "200" in str(info.value)
    assert "5" in str(info.value)
    assert MAX_STYLE_CHARS == 200


def test_resolve_style_empty_means_no_style():
    for value in (None, "", "   "):
        style = resolve_style(value)
        assert style.instruction is None
        assert style.preset_id is None


def test_catalog_serializes_for_the_web_api():
    data = voices.catalog()
    assert len(data["voices"]) == len(VOICES)
    assert {"id", "name", "gender", "pitch", "persona", "description", "language", "source"} <= set(
        data["voices"][0]
    )
    assert data["styles"][0]["id"] == "sachlich-klar"
    assert data["default_voice"] == config.DEFAULT_VOICE
    assert data["default_style"] == config.DEFAULT_STYLE
    assert data["max_style_chars"] == MAX_STYLE_CHARS
    json.dumps(data)  # JSON-serializable
