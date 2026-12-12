"""Live test: full conversion of `ebook.pdf` into an MP3 (`uv run pytest -m live`).

Runs `book2audio convert ebook.pdf --voice Rasalgethi --style sachlich-klar` once against the
real API (1 analysis + 1 script call + one TTS call per segment, about 3 minutes of audio,
a few cents) and checks the audio technically. Results go to a temporary directory
(`output/` is reserved for deliberate CLI runs).
"""

from __future__ import annotations

from pathlib import Path

import miniaudio
import pytest
from typer.testing import CliRunner

from book2audio import cli, config
from book2audio.audio import levels, longest_silence_s, read_wav_info, wav_frames
from book2audio.config import MissingApiKeyError, Settings
from book2audio.models import ConversionResult, Script, SpeechReport
from book2audio.tts import plausible_duration_range
from tests.conftest import PROJECT_ROOT

pytestmark = pytest.mark.live

SAMPLE = PROJECT_ROOT / "ebook.pdf"


@pytest.fixture(scope="module")
def out(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return tmp_path_factory.mktemp("ebook")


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
        [
            "convert",
            str(SAMPLE),
            "--max-chars",
            "2500",  # Task_14: live runs stay short (config.PREVIEW_CHARS)
            "--voice",
            "Rasalgethi",
            "--style",
            "sachlich-klar",
            "--out",
            str(out),
        ],
    )
    print(result.output)
    assert result.exit_code == 0, result.output
    return result.output


@pytest.fixture(scope="module")
def monkeypatch_module():
    with pytest.MonkeyPatch.context() as patch:
        yield patch


def test_mp3_is_playable_and_between_one_and_five_minutes(run: str, out: Path):
    audio = out / "audiobook.mp3"
    decoded = miniaudio.mp3_read_file_s16(str(audio))
    duration = decoded.num_frames / decoded.sample_rate
    assert (decoded.sample_rate, decoded.nchannels) == (24000, 1)
    assert 60 <= duration <= 300
    result = ConversionResult.load(out / "result.json")
    assert duration == pytest.approx(result.duration_s, abs=0.2)
    assert (result.voice, result.style) == ("Rasalgethi", "sachlich-klar")
    pcm = decoded.samples.tobytes()
    assert longest_silence_s(pcm) < 3.0  # no silent holes (longest inserted pause: 1.1 s)
    assert levels(pcm).peak_dbfs < -0.1  # not clipped


def test_every_part_is_plausible_for_its_text(run: str, out: Path):
    speech = SpeechReport.load(out / "speech.json")
    script = Script.load(out / "script.json")
    assert {c.segment_id for c in speech.chunks} == {s.id for s in script.segments}
    for chunk in speech.chunks:
        wav = (out / chunk.file).read_bytes()
        info = read_wav_info(wav)
        assert (info.sample_rate, info.channels, info.sample_width_bits) == (24000, 1, 16)
        low, high = plausible_duration_range(chunk.text)
        assert low <= chunk.duration_s <= high, chunk.id
        assert longest_silence_s(wav_frames(wav)) <= config.TTS_MAX_SILENCE_S, chunk.id


def test_script_and_intermediate_results_exist(run: str, out: Path):
    for name in ("book.json", "profile.json", "figures.json", "script.json", "script.md"):
        assert (out / name).is_file(), name
    assert "audiobook.mp3" in run and "Minuten" in run
