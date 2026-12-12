"""Tests for the auto mode: `choose_voice_and_style`, fallback rules (fake client, no network)."""

from __future__ import annotations

import typing

import pytest

from book2audio import config
from book2audio.llm import FakeLLMClient, GeminiInvalidResponseError, GeminiUnavailableError
from book2audio.models import BookProfile, ChoiceSource, ConversionMode, VoiceChoice
from book2audio.voice_choice import (
    DEFAULT_CATALOG,
    FALLBACK_RULES,
    SUITABLE_STYLES,
    BookKind,
    Catalog,
    PodcastVoiceChoiceAnswer,
    VoiceChoiceAnswer,
    choose_voice_and_style,
    classify_book,
    fallback_choice,
    offered_voices,
)
from book2audio.voices import (
    LIBRARY_VOICES,
    STYLE_PRESETS,
    VOICES,
    Gender,
    get_voice,
    resolve_style,
    resolve_voice,
)


def profile(**changes: object) -> BookProfile:
    data: dict[str, object] = {
        "language": "de",
        "genre": "Populärwissenschaftliches Sachbuch",
        "is_nonfiction": True,
        "subject": "Physik",
        "tone": "erzählend, verständlich, fasziniert",
        "audience": "interessierte Laien",
        "summary": "Kurze Lektionen über die großen Theorien der Physik.",
    }
    data.update(changes)
    return BookProfile.model_validate(data)


CRIME = profile(
    genre="Kriminalroman",
    is_nonfiction=False,
    subject=None,
    tone="düster, beklemmend, spannungsgeladen",
    audience="Erwachsene Krimileser",
    summary="Ein Kommissar jagt in einer verregneten Hafenstadt einen Serienmörder.",
)

GOOD = {
    "voice": "Rasalgethi",
    "style": "sachlich-klar",
    "reason": "Das Physik-Sachbuch erklärt große Theorien; die gemessene Stimme und der "
    "sachlich-klare Stil tragen die Gedanken ruhig und verständlich.",
}


def fake_with(answer: object, **kwargs) -> FakeLLMClient:
    return FakeLLMClient(structured_responses={VoiceChoiceAnswer: answer}, **kwargs)


def structured_calls(fake: FakeLLMClient) -> list:
    return [c for c in fake.calls if c.method == "generate_structured"]


# --- book kinds and fallback rules ---------------------------------------------------------


@pytest.mark.parametrize(
    ("changes", "kind"),
    [
        ({}, BookKind.NONFICTION),
        ({"genre": "Ratgeber"}, BookKind.NONFICTION),
        ({"genre": "Lehrbuch", "audience": "Studierende"}, BookKind.TEXTBOOK),
        ({"genre": "Fachbuch"}, BookKind.TEXTBOOK),
        ({"genre": "Biografie"}, BookKind.BIOGRAPHY),
        ({"genre": "Memoir", "language": "en"}, BookKind.BIOGRAPHY),
        ({"genre": "Kriminalroman", "is_nonfiction": False}, BookKind.CRIME),
        ({"genre": "Psychothriller", "is_nonfiction": False}, BookKind.CRIME),
        ({"genre": "Lyrik", "is_nonfiction": False}, BookKind.POETRY),
        ({"genre": "Gedichtband", "is_nonfiction": False}, BookKind.POETRY),
        ({"genre": "Kinderbuch", "is_nonfiction": False}, BookKind.CHILDREN),
        ({"genre": "Abenteuerroman", "audience": "Kinder ab 8"}, BookKind.CHILDREN),
        ({"genre": "Satire", "is_nonfiction": False}, BookKind.HUMOR),
        ({"genre": "Roman", "is_nonfiction": False}, BookKind.FICTION),
        ({"genre": "Erzählung", "is_nonfiction": False}, BookKind.FICTION),
        ({"genre": "Novel", "language": "en", "is_nonfiction": False}, BookKind.FICTION),
        ({"genre": "Etwas Unbekanntes", "is_nonfiction": True}, BookKind.NONFICTION),
        ({"genre": "Etwas Unbekanntes", "is_nonfiction": False}, BookKind.FICTION),
    ],
)
def test_classify_book_by_genre(changes: dict, kind: BookKind):
    assert classify_book(profile(**changes)) is kind


@pytest.mark.parametrize(
    ("kind", "voice", "style"),
    [
        (BookKind.NONFICTION, "Rasalgethi", "sachlich-klar"),
        (BookKind.TEXTBOOK, "Sadaltager", "didaktisch"),
        (BookKind.BIOGRAPHY, "Sulafat", "warm-erzählend"),
        (BookKind.FICTION, "Kore", "warm-erzählend"),
        (BookKind.CRIME, "Algenib", "dramatisch"),
        (BookKind.POETRY, "Achernar", "ruhig"),
        (BookKind.CHILDREN, "Leda", "lebendig"),
        (BookKind.HUMOR, "Puck", "lebendig"),
    ],
)
def test_fallback_rule_per_kind(kind: BookKind, voice: str, style: str):
    assert FALLBACK_RULES[kind] == (voice, style)
    assert resolve_voice(voice).language is None  # rules only use multilingual voices
    assert resolve_style(style).preset_id == style
    assert style in SUITABLE_STYLES[kind]


def test_every_kind_has_a_rule_and_suitable_styles():
    assert set(FALLBACK_RULES) == set(BookKind) == set(SUITABLE_STYLES)
    preset_ids = {p.id for p in STYLE_PRESETS}
    assert all(set(styles) <= preset_ids for styles in SUITABLE_STYLES.values())


def test_fallback_choice_for_nonfiction_names_the_book():
    choice = fallback_choice(profile(), note="Gemini nicht erreichbar.")
    assert (choice.voice, choice.style) == ("Rasalgethi", "sachlich-klar")
    assert choice.source is ChoiceSource.RULES and choice.auto is True
    assert choice.manual == []
    assert choice.book_kind == BookKind.NONFICTION.value
    assert "Populärwissenschaftliches Sachbuch" in choice.reason
    assert choice.style_instruction.startswith("sachlich und klar")
    assert choice.fallback_note == "Gemini nicht erreichbar."


def test_fallback_choice_for_crime_novel():
    choice = fallback_choice(CRIME)
    assert (choice.voice, choice.style) == ("Algenib", "dramatisch")
    assert "Kriminalroman" in choice.reason


def test_fallback_keeps_manual_parts():
    kore = resolve_voice("Kore")
    choice = fallback_choice(CRIME, voice=kore)
    assert (choice.voice, choice.style) == ("Kore", "dramatisch")
    assert choice.manual == ["voice"]
    ruhig = resolve_style("ruhig")
    choice = fallback_choice(CRIME, style=ruhig)
    assert (choice.voice, choice.style) == ("Algenib", "ruhig")
    assert choice.manual == ["style"]


def test_fallback_uses_an_offered_voice_if_the_rule_voice_is_missing():
    catalog = Catalog(voices=(resolve_voice("Charon"), resolve_voice("Kore")), styles=STYLE_PRESETS)
    choice = fallback_choice(profile(), catalog)
    assert choice.voice == "Charon"


def test_podcast_fallback_has_two_contrasting_voices():
    for book in (profile(), CRIME, profile(genre="Roman", is_nonfiction=False)):
        choice = fallback_choice(book, mode=ConversionMode.PODCAST)
        assert choice.mode is ConversionMode.PODCAST
        assert choice.second_voice and choice.second_voice != choice.voice
        first, second = get_voice(choice.voice), get_voice(choice.second_voice)
        assert first.gender != second.gender
        assert choice.second_voice_name == second.name
    assert fallback_choice(profile(), mode=ConversionMode.PODCAST).style == "lebendig"
    assert fallback_choice(CRIME, mode=ConversionMode.PODCAST).style == "dramatisch"


def test_podcast_fallback_partner_contrasts_with_a_manual_voice():
    kore = resolve_voice("Kore")  # female
    choice = fallback_choice(profile(), mode=ConversionMode.PODCAST, voice=kore)
    assert choice.voice == "Kore"
    assert get_voice(choice.second_voice).gender is not Gender.FEMALE


# --- language of the book --------------------------------------------------------------------


def test_library_voices_only_for_books_in_their_language():
    german = offered_voices(VOICES, "de")
    assert {v.id for v in LIBRARY_VOICES} <= {v.id for v in german}
    assert len(german) == len(VOICES)
    assert {v.id for v in offered_voices(VOICES, "de-AT")} == {v.id for v in german}
    english = offered_voices(VOICES, "en")
    assert all(v.language is None for v in english)
    assert len(english) == 30


def test_schema_offers_only_catalog_values_for_the_book_language():
    fake = fake_with(GOOD)
    choose_voice_and_style(profile(language="en", genre="Popular science"), client=fake)
    schema = structured_calls(fake)[0].kwargs["schema"]
    assert issubclass(schema, VoiceChoiceAnswer)
    json_schema = schema.model_json_schema()
    voices = json_schema["properties"]["voice"]["enum"]
    assert set(voices) == {v.id for v in VOICES if v.language is None}
    assert json_schema["properties"]["style"]["enum"] == [p.id for p in STYLE_PRESETS]
    german = fake_with(GOOD)
    choose_voice_and_style(profile(), client=german)
    german_schema = structured_calls(german)[0].kwargs["schema"].model_json_schema()
    assert "de-de-storyteller-3" in german_schema["properties"]["voice"]["enum"]


def test_library_voice_for_english_book_is_rejected_and_rules_apply():
    answer = dict(GOOD, voice="de-de-storyteller-3")
    fake = fake_with(answer)
    choice = choose_voice_and_style(profile(language="en", genre="Popular science"), client=fake)
    assert len(structured_calls(fake)) == 2  # one retry, then the rules
    assert choice.source is ChoiceSource.RULES
    assert choice.voice == "Rasalgethi"


# --- choice with Gemini ------------------------------------------------------------------------


def test_valid_choice_is_taken_over():
    fake = fake_with(GOOD)
    choice = choose_voice_and_style(
        profile(), DEFAULT_CATALOG, ConversionMode.AUDIOBOOK, client=fake
    )

    assert isinstance(choice, VoiceChoice)
    assert (choice.voice, choice.voice_name) == ("Rasalgethi", "Rasalgethi")
    assert (choice.style, choice.style_label) == ("sachlich-klar", "sachlich-klar")
    assert choice.style_instruction.startswith("sachlich und klar")
    assert choice.reason == GOOD["reason"]
    assert choice.source is ChoiceSource.GEMINI
    assert choice.auto is True and choice.manual == []
    assert choice.fallback_note is None
    assert choice.second_voice is None
    call = structured_calls(fake)[0]
    assert call.kwargs["model"] == config.MODEL_FAST
    assert call.kwargs["system_instruction"]


def test_prompt_contains_profile_catalog_and_styles():
    fake = fake_with(GOOD)
    choose_voice_and_style(profile(narration="sachlich erklärend", pace="ruhig"), client=fake)
    prompt = structured_calls(fake)[0].prompt
    for text in (
        "Populärwissenschaftliches Sachbuch",
        "Physik",
        "erzählend, verständlich, fasziniert",
        "interessierte Laien",
        "Kurze Lektionen",
        "sachlich erklärend",
        "Rasalgethi",
        "für Hörbücher empfohlen",
        "de-de-storyteller-3",
        "Erzähler 3",
        "sachlich-klar",
        "für Sach- und Fachbücher",
    ):
        assert text in prompt, text


def test_library_voice_choice_keeps_its_display_name():
    fake = fake_with(dict(GOOD, voice="de-de-storyteller-5"))
    choice = choose_voice_and_style(profile(), client=fake)
    assert (choice.voice, choice.voice_name) == ("de-de-storyteller-5", "Erzähler 5")


def test_unknown_voice_name_leads_to_the_fallback_rule():
    fake = fake_with(dict(GOOD, voice="Gandalf"))
    choice = choose_voice_and_style(CRIME, client=fake)
    assert len(structured_calls(fake)) == 2
    assert choice.source is ChoiceSource.RULES and choice.auto is True
    assert (choice.voice, choice.style) == ("Algenib", "dramatisch")
    assert choice.fallback_note


def test_unknown_style_leads_to_the_fallback_rule():
    fake = fake_with(dict(GOOD, style="opernhaft"))
    choice = choose_voice_and_style(profile(), client=fake)
    assert choice.source is ChoiceSource.RULES


def test_invalid_first_answer_is_retried_once():
    fake = fake_with([dict(GOOD, voice="Gandalf"), GOOD])
    choice = choose_voice_and_style(profile(), client=fake)
    assert len(structured_calls(fake)) == 2
    assert choice.source is ChoiceSource.GEMINI and choice.voice == "Rasalgethi"


def test_empty_or_overlong_reason_is_rejected():
    fake = fake_with([dict(GOOD, reason="  "), dict(GOOD, reason="x" * 600)])
    choice = choose_voice_and_style(profile(), client=fake)
    assert len(structured_calls(fake)) == 2
    assert "Begründung" in structured_calls(fake)[1].prompt
    assert choice.source is ChoiceSource.RULES


def test_api_failure_never_fails_the_choice():
    fake = fake_with(GOOD, error=GeminiUnavailableError("überlastet"))
    choice = choose_voice_and_style(profile(), client=fake)
    assert choice.source is ChoiceSource.RULES
    assert (choice.voice, choice.style) == ("Rasalgethi", "sachlich-klar")
    unconfigured = FakeLLMClient()  # raises LookupError: unexpected errors are caught, too
    assert choose_voice_and_style(CRIME, client=unconfigured).voice == "Algenib"


def test_invalid_json_twice_falls_back():
    broken = GeminiInvalidResponseError("kein JSON")
    choice = choose_voice_and_style(profile(), client=fake_with([broken, broken]))
    assert choice.source is ChoiceSource.RULES


def test_manual_voice_with_automatic_style():
    kore = resolve_voice("Kore")
    fake = fake_with(dict(GOOD, voice="Kore", style="didaktisch"))
    choice = choose_voice_and_style(profile(), client=fake, voice=kore)

    assert (choice.voice, choice.style) == ("Kore", "didaktisch")
    assert choice.manual == ["voice"] and choice.auto is True
    assert choice.source is ChoiceSource.GEMINI
    call = structured_calls(fake)[0]
    assert call.kwargs["schema"].model_json_schema()["properties"]["voice"]["enum"] == ["Kore"]
    assert "Kore" in call.prompt and "vorgegeben" in call.prompt


def test_manual_voice_wins_even_if_the_answer_names_another():
    kore = resolve_voice("Kore")
    fake = fake_with(dict(GOOD, voice="Rasalgethi"))  # not allowed by the schema → retry
    choice = choose_voice_and_style(profile(), client=fake, voice=kore)
    assert choice.voice == "Kore"
    assert choice.source is ChoiceSource.RULES and choice.style == "sachlich-klar"


def test_manual_style_with_automatic_voice():
    free = "ruhig, mit kleinen Pausen nach jedem Gedanken"
    style = resolve_style(free)
    fake = fake_with(dict(GOOD, voice="Achernar", style=free))  # the manual part is echoed
    choice = choose_voice_and_style(profile(), client=fake, style=style)

    assert choice.voice == "Achernar"
    assert choice.style is None and choice.style_label == "eigener Stil"
    assert choice.style_instruction == free
    assert choice.manual == ["style"]
    assert choice.source is ChoiceSource.GEMINI
    call = structured_calls(fake)[0]
    assert free in call.prompt and "vorgegeben" in call.prompt
    assert call.kwargs["schema"].model_json_schema()["properties"]["style"]["enum"] == [free]
    preset = fake_with(dict(GOOD, voice="Achernar", style="ruhig"))
    choose_voice_and_style(profile(), client=preset, style=resolve_style("ruhig"))
    schema = structured_calls(preset)[0].kwargs["schema"].model_json_schema()
    assert schema["properties"]["style"]["enum"] == ["ruhig"]


def test_everything_manual_needs_no_call():
    fake = FakeLLMClient()
    choice = choose_voice_and_style(
        profile(), client=fake, voice=resolve_voice("Sulafat"), style=resolve_style("lebendig")
    )
    assert fake.calls == []
    assert (choice.voice, choice.style) == ("Sulafat", "lebendig")
    assert choice.source is ChoiceSource.MANUAL and choice.auto is False
    assert choice.manual == ["voice", "style"]
    assert "manuell" in choice.reason


# --- podcast preparation (Task_09) -------------------------------------------------------------

PODCAST = {
    "voice": "Kore",
    "second_voice": "Puck",
    "style": "lebendig",
    "reason": "Für das Physik-Sachbuch führt eine klare Gastgeberin durch das Gespräch, ein "
    "munterer Partner stellt die Fragen der Laien.",
}


def test_podcast_mode_chooses_two_different_voices():
    fake = FakeLLMClient(structured_responses={PodcastVoiceChoiceAnswer: PODCAST})
    choice = choose_voice_and_style(profile(), mode=ConversionMode.PODCAST, client=fake)

    assert choice.mode is ConversionMode.PODCAST
    assert (choice.voice, choice.second_voice, choice.style) == ("Kore", "Puck", "lebendig")
    assert choice.second_voice_name == "Puck"
    assert choice.source is ChoiceSource.GEMINI
    schema = structured_calls(fake)[0].kwargs["schema"]
    assert issubclass(schema, PodcastVoiceChoiceAnswer)
    assert "zwei" in structured_calls(fake)[0].prompt.lower()


@pytest.mark.parametrize(
    "answer",
    [
        dict(PODCAST, second_voice="Kore"),  # same voice twice → retry, then the rules
        dict(PODCAST, second_voice="Zephyr"),  # both female, but different pitch → accepted
    ],
)
def test_podcast_voices_must_differ(answer: dict):
    fake = FakeLLMClient(structured_responses={PodcastVoiceChoiceAnswer: answer})
    choice = choose_voice_and_style(profile(), mode=ConversionMode.PODCAST, client=fake)
    first, second = get_voice(choice.voice), get_voice(choice.second_voice)
    assert choice.voice != choice.second_voice
    assert (first.gender, first.pitch) != (second.gender, second.pitch)


def test_podcast_voices_without_contrast_fall_back():
    # Kore and Gacrux: both female, both medium pitch – not distinguishable enough
    fake = FakeLLMClient(
        structured_responses={PodcastVoiceChoiceAnswer: dict(PODCAST, second_voice="Gacrux")}
    )
    choice = choose_voice_and_style(profile(), mode=ConversionMode.PODCAST, client=fake)
    assert len(structured_calls(fake)) == 2
    assert choice.source is ChoiceSource.RULES
    assert get_voice(choice.voice).gender != get_voice(choice.second_voice).gender


def test_voice_choice_json_round_trip(tmp_path):
    choice = choose_voice_and_style(profile(), client=fake_with(GOOD))
    choice.save(tmp_path / "voice_choice.json")
    loaded = VoiceChoice.load(tmp_path / "voice_choice.json")
    assert loaded == choice
    raw = (tmp_path / "voice_choice.json").read_text(encoding="utf-8")
    assert "sachlich-klare" in raw  # unescaped UTF-8


def test_fake_answers_for_a_base_schema_serve_subclasses():
    class Sub(VoiceChoiceAnswer):
        voice: typing.Literal["Kore"]  # type: ignore[assignment]

    fake = fake_with(dict(GOOD, voice="Kore"))
    assert fake.generate_structured("x", Sub).voice == "Kore"
    with pytest.raises(GeminiInvalidResponseError):
        fake_with(GOOD).generate_structured("x", Sub)  # Rasalgethi is not allowed


def test_analysis_asks_for_narration_and_pace():
    from book2audio.prompts import load_prompt

    rules = load_prompt("analyze_system")
    assert "`narration`" in rules and "`pace`" in rules
    old = BookProfile.model_validate(
        {k: v for k, v in profile().model_dump().items() if k not in ("narration", "pace")}
    )
    assert old.narration is None and old.pace is None  # older profile.json files still load
