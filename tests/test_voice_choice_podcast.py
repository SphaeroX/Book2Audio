"""Auto mode for the podcast: manual second voice and partner rules (Task_09, fake client)."""

from __future__ import annotations

from book2audio.llm import FakeLLMClient
from book2audio.models import ChoiceSource, ConversionMode
from book2audio.voice_choice import (
    PodcastVoiceChoiceAnswer,
    choose_voice_and_style,
    fallback_choice,
    podcast_partner,
)
from book2audio.voices import CLASSIC_VOICES, get_voice, resolve_style, resolve_voice
from tests.test_voice_choice import profile

PODCAST = ConversionMode.PODCAST
REASON = (
    "Für das Physik-Sachbuch passt ein lebendiges Gespräch zweier gut unterscheidbarer Stimmen."
)


def schemas(fake: FakeLLMClient) -> list:
    return [c.kwargs["schema"] for c in fake.calls if c.method == "generate_structured"]


def test_manual_second_voice_is_the_only_allowed_value_and_is_kept():
    answer = {"voice": "Charon", "second_voice": "Kore", "style": "lebendig", "reason": REASON}
    fake = FakeLLMClient(structured_responses={PodcastVoiceChoiceAnswer: answer})
    choice = choose_voice_and_style(
        profile(), mode=PODCAST, client=fake, second_voice=resolve_voice("Kore")
    )
    [schema] = schemas(fake)
    properties = schema.model_json_schema()["properties"]
    assert properties["second_voice"]["enum"] == ["Kore"]
    assert "Kore" not in properties["voice"]["enum"]
    assert (choice.voice, choice.second_voice) == ("Charon", "Kore")
    assert choice.manual == ["second_voice"]
    assert choice.source is ChoiceSource.GEMINI and choice.auto is True
    assert "Kore" in fake.calls[0].prompt  # the requirement is stated in the prompt


def test_everything_manual_in_podcast_mode_needs_no_call():
    fake = FakeLLMClient()
    choice = choose_voice_and_style(
        profile(),
        mode=PODCAST,
        client=fake,
        voice=resolve_voice("Puck"),
        second_voice=resolve_voice("Kore"),
        style=resolve_style("lebendig"),
    )
    assert fake.calls == []
    assert (choice.voice, choice.second_voice, choice.style) == ("Puck", "Kore", "lebendig")
    assert choice.source is ChoiceSource.MANUAL and choice.auto is False
    assert choice.manual == ["voice", "second_voice", "style"]
    assert choice.second_voice_name == "Kore"


def test_two_manual_voices_without_contrast_are_accepted():
    # Kore and Erinome: both female, medium pitch. A manual choice is never overruled.
    answer = {"voice": "Kore", "second_voice": "Erinome", "style": "lebendig", "reason": REASON}
    fake = FakeLLMClient(structured_responses={PodcastVoiceChoiceAnswer: answer})
    choice = choose_voice_and_style(
        profile(),
        mode=PODCAST,
        client=fake,
        voice=resolve_voice("Kore"),
        second_voice=resolve_voice("Erinome"),
    )
    assert choice.source is ChoiceSource.GEMINI
    assert (choice.voice, choice.second_voice) == ("Kore", "Erinome")
    assert len(fake.calls) == 1


def test_fallback_keeps_a_manual_second_voice_and_picks_a_contrasting_first():
    kore = resolve_voice("Kore")
    choice = fallback_choice(profile(), mode=PODCAST, second_voice=kore)
    first = get_voice(choice.voice)
    assert choice.second_voice == "Kore"
    assert first is not None and first.id != "Kore" and first.gender != kore.gender
    assert choice.manual == ["second_voice"]


def test_fallback_keeps_both_manual_voices():
    choice = fallback_choice(
        profile(), mode=PODCAST, voice=resolve_voice("Puck"), second_voice=resolve_voice("Leda")
    )
    assert (choice.voice, choice.second_voice) == ("Puck", "Leda")


def test_gemini_failure_with_manual_second_voice_falls_back_to_rules():
    fake = FakeLLMClient()  # no answer configured → LookupError → rules
    choice = choose_voice_and_style(
        profile(), mode=PODCAST, client=fake, second_voice=resolve_voice("Charon")
    )
    assert choice.source is ChoiceSource.RULES
    assert choice.second_voice == "Charon" and choice.voice != "Charon"


def test_podcast_partner_contrasts_and_never_repeats_the_voice():
    for voice in CLASSIC_VOICES:
        partner = podcast_partner(voice)
        assert partner.id != voice.id
        assert (partner.gender, partner.pitch) != (voice.gender, voice.pitch)
