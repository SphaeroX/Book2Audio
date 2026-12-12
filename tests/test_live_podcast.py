"""Live test: `book2audio convert ebook.pdf --mode podcast` (`uv run pytest -m live`, Task_09).

One full podcast run against the real API (1 analysis + 1 voice choice + 1 dialogue call +
a few multi-speaker TTS requests, about three minutes of audio, a few cents). Results go to
a temporary directory (`output/` is reserved for deliberate CLI runs).
"""

from __future__ import annotations

import re
from pathlib import Path

import miniaudio
import pytest
from typer.testing import CliRunner

from book2audio import cli
from book2audio.audio import levels, longest_silence_s, read_wav_info
from book2audio.config import MissingApiKeyError, Settings
from book2audio.models import (
    ConversionMode,
    ConversionResult,
    PodcastScript,
    SpeakerRole,
    SpeechReport,
)
from book2audio.podcast import MIN_PODCAST_TURNS
from book2audio.tts import plausible_duration_range
from book2audio.voices import get_voice
from tests.conftest import PROJECT_ROOT

pytestmark = pytest.mark.live

SAMPLE = PROJECT_ROOT / "ebook.pdf"


@pytest.fixture(scope="module")
def monkeypatch_module():
    with pytest.MonkeyPatch.context() as patch:
        yield patch


@pytest.fixture(scope="module")
def out(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return tmp_path_factory.mktemp("ebook-podcast")


@pytest.fixture(scope="module")
def run(monkeypatch_module: pytest.MonkeyPatch, out: Path) -> str:
    if not SAMPLE.is_file():
        pytest.skip("ebook.pdf fehlt – Live-Test übersprungen.")
    monkeypatch_module.chdir(PROJECT_ROOT)
    try:
        Settings().require_api_key()
    except MissingApiKeyError:
        pytest.skip("Kein GOOGLE_API_KEY gesetzt – Live-Test übersprungen.")
    result = CliRunner().invoke(
        cli.app,
        ["convert", str(SAMPLE), "--mode", "podcast", "--out", str(out), "--max-chars", "2500"],
    )
    print(result.output)
    assert result.exit_code == 0, result.output
    return result.output


def test_mp3_is_playable_and_between_one_and_five_minutes(run: str, out: Path):
    decoded = miniaudio.mp3_read_file_s16(str(out / "podcast.mp3"))
    duration = decoded.num_frames / decoded.sample_rate
    assert (decoded.sample_rate, decoded.nchannels) == (24000, 1)
    assert 60 <= duration <= 300
    result = ConversionResult.load(out / "result.json")
    assert result.mode is ConversionMode.PODCAST
    assert duration == pytest.approx(result.duration_s, abs=0.2)
    pcm = decoded.samples.tobytes()
    assert longest_silence_s(pcm) < 4.0
    assert levels(pcm).peak_dbfs < -0.1
    assert "podcast.mp3" in run and "Sprecher:" in run


def test_script_has_enough_turns_both_speakers_title_and_author(run: str, out: Path):
    script = PodcastScript.load(out / "podcast_script.json")
    print((out / "podcast_script.md").read_text(encoding="utf-8"))
    assert len(script.turns) >= MIN_PODCAST_TURNS
    assert {turn.speaker for turn in script.turns} == {SpeakerRole.HOST, SpeakerRole.EXPERT}
    text = script.full_text().lower()
    assert script.author and script.author.split()[-1].lower() in text
    title_words = [w for w in re.findall(r"\w+", script.title.lower()) if len(w) >= 4]
    assert sum(w in text for w in title_words) / len(title_words) >= 0.6
    assert not re.search(r"\d", script.full_text())


def test_both_voices_differ_and_every_part_is_plausible(run: str, out: Path):
    result = ConversionResult.load(out / "result.json")
    host, expert = result.speakers
    assert host.voice != expert.voice
    assert get_voice(host.voice) is not None and get_voice(expert.voice) is not None
    speech = SpeechReport.load(out / "speech.json")
    assert speech.speakers == {host.name: host.voice, expert.name: expert.voice}
    for chunk in speech.chunks:
        info = read_wav_info((out / chunk.file).read_bytes())
        assert (info.sample_rate, info.channels, info.sample_width_bits) == (24000, 1, 16)
        if not chunk.per_turn:
            low, high = plausible_duration_range(chunk.text, turns=len(chunk.turn_ids))
            assert low <= chunk.duration_s <= high, chunk.id
