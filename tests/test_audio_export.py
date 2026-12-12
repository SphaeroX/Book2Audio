"""Tests for joining TTS parts and exporting MP3/WAV (`book2audio.audio`, Task_07)."""

from __future__ import annotations

import io
import struct
import wave
from pathlib import Path

import miniaudio
import pytest
from mutagen.id3 import ID3
from mutagen.mp3 import MP3

from book2audio.audio import (
    EXPECTED_SAMPLE_RATE,
    AudioFormatError,
    concat_pcm,
    encode_mp3,
    export_audio,
    export_parts,
    generate_tone_wav,
    levels,
    longest_silence_s,
    pcm_duration_s,
    read_wav_info,
    silence_pcm,
    trim_silence,
    wav_bytes,
    wav_frames,
)

TITLE = "Sieben kurze Lektionen über Physik"
AUTHOR = "Carlo Rovelli"


def tone(seconds: float) -> bytes:
    return wav_frames(generate_tone_wav(seconds))


def test_wav_frames_strips_the_header_and_checks_the_format():
    wav = generate_tone_wav(0.5)
    pcm = wav_frames(wav)
    assert len(pcm) == len(wav) - 44
    assert pcm_duration_s(pcm) == pytest.approx(0.5)


def test_wav_frames_rejects_other_formats():
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(44100)
        w.writeframes(b"\0\0\0\0" * 100)
    with pytest.raises(AudioFormatError):
        wav_frames(buffer.getvalue())
    with pytest.raises(AudioFormatError):
        wav_frames(b"")


def test_silence_has_exact_length():
    assert pcm_duration_s(silence_pcm(750)) == pytest.approx(0.75)
    assert set(silence_pcm(10)) == {0}


def test_concat_duration_is_sum_of_parts_plus_pauses():
    parts = [(tone(1.0), 700), (tone(2.0), 1100), (tone(0.5), 0)]
    pcm = concat_pcm(parts, lead_in_ms=250, tail_ms=600)
    expected = 1.0 + 0.7 + 2.0 + 1.1 + 0.5 + 0.25 + 0.6
    assert pcm_duration_s(pcm) == pytest.approx(expected, abs=1e-3)


def test_trim_silence_removes_edges_but_keeps_a_margin():
    pcm = silence_pcm(800) + tone(1.0) + silence_pcm(1200)
    trimmed = trim_silence(pcm, keep_ms=80)
    assert pcm_duration_s(trimmed) == pytest.approx(1.16, abs=0.03)
    assert pcm_duration_s(trim_silence(silence_pcm(500))) == 0.0


def test_longest_internal_silence_ignores_edges():
    pcm = silence_pcm(3000) + tone(1.0) + silence_pcm(1500) + tone(1.0) + silence_pcm(4000)
    assert longest_silence_s(pcm) == pytest.approx(1.5, abs=0.05)
    assert longest_silence_s(tone(1.0)) == 0.0


def test_levels_report_peak_rms_and_clipping():
    quiet = levels(tone(1.0))  # amplitude 0.08
    assert quiet.peak_dbfs == pytest.approx(-21.9, abs=0.3)
    assert quiet.rms_dbfs == pytest.approx(-24.9, abs=0.3)
    assert quiet.clipped_samples == 0
    loud = levels(struct.pack("<4h", 32767, -32768, 32767, 0))
    assert loud.clipped_samples == 3
    assert levels(silence_pcm(100)).peak_dbfs == float("-inf")


def test_wav_export_has_gemini_format_and_metadata(tmp_path: Path):
    pcm = tone(1.5)
    data = wav_bytes(pcm, title=TITLE, author=AUTHOR)
    info = read_wav_info(data)
    assert (info.sample_rate, info.channels, info.sample_width_bits) == (24000, 1, 16)
    assert info.duration_s == pytest.approx(1.5)
    assert b"LIST" in data and b"INFO" in data
    assert TITLE.encode("utf-8") in data and AUTHOR.encode("utf-8") in data
    riff_size = struct.unpack("<I", data[4:8])[0]
    assert riff_size == len(data) - 8


def test_mp3_is_decodable_with_same_duration_and_tags(tmp_path: Path):
    pcm = tone(1.0) + silence_pcm(700) + tone(2.3)
    path = tmp_path / "hoerbuch.mp3"
    path.write_bytes(encode_mp3(pcm, title=TITLE, author=AUTHOR))

    decoded = miniaudio.mp3_read_file_s16(str(path))  # full decode at the native rate
    assert (decoded.sample_rate, decoded.nchannels) == (EXPECTED_SAMPLE_RATE, 1)
    assert decoded.num_frames / decoded.sample_rate == pytest.approx(pcm_duration_s(pcm), abs=0.15)
    mp3 = MP3(path)
    assert mp3.info.length == pytest.approx(pcm_duration_s(pcm), abs=0.15)
    assert mp3.info.channels == 1
    tags = ID3(path)
    assert str(tags["TIT2"]) == TITLE
    assert str(tags["TPE1"]) == AUTHOR


def test_mp3_without_author_has_only_title(tmp_path: Path):
    path = tmp_path / "x.mp3"
    path.write_bytes(encode_mp3(tone(0.5), title="Nur Titel", author=None))
    tags = ID3(path)
    assert str(tags["TIT2"]) == "Nur Titel"
    assert "TPE1" not in tags


def test_export_audio_writes_requested_format(tmp_path: Path):
    pcm = tone(1.0)
    mp3 = export_audio(pcm, tmp_path / "a.mp3", "mp3", title=TITLE, author=AUTHOR)
    wav = export_audio(pcm, tmp_path / "sub" / "a.wav", "wav", title=TITLE, author=AUTHOR)
    assert mp3.read_bytes()[:3] == b"ID3"
    assert read_wav_info(wav.read_bytes()).duration_s == pytest.approx(1.0)
    with pytest.raises(ValueError):
        export_audio(pcm, tmp_path / "a.ogg", "ogg", title=TITLE, author=AUTHOR)


# --- streamed export (Task_14) ------------------------------------------------------------


def _part_files(tmp_path: Path, parts: list[tuple[bytes, int]]) -> list[tuple[Path, int]]:
    files = []
    for index, (pcm, pause) in enumerate(parts):
        path = tmp_path / f"c{index:03d}.pcm"
        path.write_bytes(pcm)
        files.append((path, pause))
    return files


def test_streamed_wav_export_equals_the_export_in_memory(tmp_path: Path):
    parts = [(tone(1.0), 350), (tone(0.5), 700), (tone(0.7), 0)]
    expected = tmp_path / "memory.wav"
    export_audio(
        concat_pcm(parts, lead_in_ms=300, tail_ms=800), expected, "wav", title=TITLE, author=AUTHOR
    )

    target = tmp_path / "streamed.wav"
    duration = export_parts(
        _part_files(tmp_path, parts),
        target,
        "wav",
        lead_in_ms=300,
        tail_ms=800,
        title=TITLE,
        author=AUTHOR,
    )

    assert target.read_bytes() == expected.read_bytes()
    assert duration == pytest.approx(read_wav_info(expected.read_bytes()).duration_s)


def test_streamed_mp3_export_equals_the_export_in_memory(tmp_path: Path):
    loud = wav_frames(generate_tone_wav(1.0, amplitude=0.99))
    parts = [(tone(1.0), 350), (loud, 700), (tone(0.7), 0)]
    expected = tmp_path / "memory.mp3"
    export_audio(
        concat_pcm(parts, lead_in_ms=300, tail_ms=800), expected, "mp3", title=TITLE, author=AUTHOR
    )

    target = tmp_path / "streamed.mp3"
    export_parts(
        _part_files(tmp_path, parts),
        target,
        "mp3",
        lead_in_ms=300,
        tail_ms=800,
        title=TITLE,
        author=AUTHOR,
    )

    assert target.read_bytes() == expected.read_bytes()
