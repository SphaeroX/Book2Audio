"""Tests for WAV handling."""

from __future__ import annotations

import io
import wave
from pathlib import Path

import pytest

from book2audio.audio import (
    AudioFormatError,
    WavInfo,
    generate_tone_wav,
    read_wav_info,
    require_expected_format,
    save_wav,
)


def make_wav(seconds: float, rate: int = 24000, channels: int = 1, width: int = 2) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(width)
        w.setframerate(rate)
        w.writeframes(b"\x00" * int(seconds * rate) * channels * width)
    return buffer.getvalue()


def test_valid_gemini_wav_is_recognized_with_duration():
    info = read_wav_info(make_wav(2.5))

    assert info == WavInfo(sample_rate=24000, channels=1, sample_width_bits=16, frames=60000)
    assert info.duration_s == pytest.approx(2.5)
    require_expected_format(info)  # does not raise


def test_other_format_is_read_but_rejected_as_unexpected():
    info = read_wav_info(make_wav(1.0, rate=44100, channels=2))

    assert info.sample_rate == 44100
    assert info.channels == 2
    with pytest.raises(AudioFormatError) as excinfo:
        require_expected_format(info)
    assert "24" in str(excinfo.value)


@pytest.mark.parametrize("data", [b"", b"not a wav file at all", b"RIFF\x00\x00\x00\x00WAVEjunk"])
def test_broken_bytes_raise_audio_format_error(data: bytes):
    with pytest.raises(AudioFormatError):
        read_wav_info(data)


def test_save_wav_writes_file_and_creates_parent_dirs(tmp_path: Path):
    target = tmp_path / "nested" / "dir" / "out.wav"
    data = make_wav(1.2)

    info = save_wav(data, target)

    assert target.read_bytes() == data
    assert info.duration_s == pytest.approx(1.2)


def test_save_wav_refuses_broken_bytes_and_writes_nothing(tmp_path: Path):
    target = tmp_path / "out.wav"

    with pytest.raises(AudioFormatError):
        save_wav(b"garbage", target)

    assert not target.exists()


def test_generate_tone_wav_has_expected_format_and_duration():
    info = read_wav_info(generate_tone_wav(1.5))

    require_expected_format(info)
    assert info.duration_s == pytest.approx(1.5)
