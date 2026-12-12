"""Recommended voices (Task_12): a short preselection per mode for the voice fields of the UI."""

from __future__ import annotations

from fastapi.testclient import TestClient

from book2audio import config
from book2audio.config import Settings
from book2audio.voices import VOICES, catalog, recommended_voices
from book2audio.web.app import create_app

DESIGN_SIX = ["Kore", "Rasalgethi", "Charon", "Puck", "Sulafat", "Gacrux"]
GERMAN_STORYTELLERS = {"de-de-storyteller-1", "de-de-storyteller-3", "de-de-storyteller-4"}
GERMAN_PODCASTERS = {f"de-de-podcaster-{n}" for n in range(1, 5)}


def ids(mode: str) -> list[str]:
    return [voice.id for voice in recommended_voices(mode)]


def test_audiobook_recommends_the_six_design_voices_and_three_german_storytellers():
    recommended = ids("audiobook")
    assert set(recommended) == set(DESIGN_SIX) | GERMAN_STORYTELLERS
    assert len(recommended) == 9


def test_podcast_additionally_recommends_the_german_podcast_voices():
    assert set(ids("podcast")) == set(ids("audiobook")) | GERMAN_PODCASTERS


def test_recommended_voices_keep_catalog_order_and_include_the_default_voice():
    order = [voice.id for voice in VOICES]
    for mode in ("audiobook", "podcast"):
        recommended = ids(mode)
        assert recommended == sorted(recommended, key=order.index)
        assert config.DEFAULT_VOICE in recommended


def test_every_voice_carries_its_recommended_modes():
    for voice in VOICES:
        expected = [m for m in ("audiobook", "podcast") if voice.id in ids(m)]
        assert list(voice.recommended) == expected


def test_catalog_json_contains_the_recommended_field():
    voices = {voice["id"]: voice for voice in catalog()["voices"]}
    assert voices["Kore"]["recommended"] == ["audiobook", "podcast"]
    assert voices["de-de-podcaster-1"]["recommended"] == ["podcast"]
    assert voices["Achird"]["recommended"] == []


def test_api_options_deliver_the_recommended_field(tmp_path):
    settings = Settings(fake_llm=True, data_dir=tmp_path / "data", google_api_key=None)
    with TestClient(create_app(settings)) as client:
        voices = client.get("/api/options").json()["voices"]
    assert len(voices) == len(VOICES)
    recommended = [v["id"] for v in voices if "audiobook" in v["recommended"]]
    assert recommended == ids("audiobook")
