"""Tests for the audio inspection helper of the end-to-end runs (`tests/e2e/audio_check.py`)."""

from __future__ import annotations

import pytest

from book2audio.audio import encode_mp3, generate_tone_wav, silence_pcm, wav_bytes, wav_frames
from tests.e2e.audio_check import inspect_audio


def test_mp3_is_decoded_completely_and_measured(tmp_path):
    tone = wav_frames(generate_tone_wav(2.0, amplitude=0.25))
    pcm = tone + silence_pcm(1500) + tone
    path = tmp_path / "probe.mp3"
    path.write_bytes(encode_mp3(pcm, title="Probe"))

    report = inspect_audio(path)

    assert report.duration_s == pytest.approx(5.5, abs=0.15)
    assert (report.sample_rate, report.channels) == (24000, 1)
    assert report.file_sample_rate == 24000  # read from the file header (mutagen)
    assert report.size_bytes == path.stat().st_size
    assert report.peak_dbfs == pytest.approx(-12.0, abs=0.6)
    assert -20 < report.rms_dbfs < -12
    assert report.longest_silence_s == pytest.approx(1.5, abs=0.15)
    assert not report.silent
    assert report.as_dict()["duration_s"] == pytest.approx(5.5, abs=0.15)


def test_wav_is_measured_and_digital_silence_is_flagged(tmp_path):
    path = tmp_path / "still.wav"
    path.write_bytes(wav_bytes(silence_pcm(3000)))

    report = inspect_audio(path)

    assert report.duration_s == pytest.approx(3.0, abs=0.01)
    assert report.file_sample_rate == 24000
    assert report.silent


def test_broken_file_raises(tmp_path):
    path = tmp_path / "kaputt.mp3"
    path.write_bytes(b"\x00" * 100)
    with pytest.raises(Exception):  # noqa: B017 - any decoder error is fine
        inspect_audio(path)
