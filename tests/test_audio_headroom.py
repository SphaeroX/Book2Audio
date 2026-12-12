"""MP3 export keeps headroom so that the lossy codec cannot clip (Task_12 acceptance finding).

The live EPUB run produced parts with peaks of about -1.2 dBFS; after MP3 encoding (64 kbit/s)
the decoded file reached 0 dBFS with clipped samples. Loud input is therefore attenuated before
encoding; quiet input stays untouched.
"""

from __future__ import annotations

import struct
from pathlib import Path

import miniaudio
import pytest

from book2audio.audio import MP3_MAX_PEAK_DBFS, encode_mp3, export_audio, levels


def loud_speechlike_pcm(seconds: float = 3.0, peak: float = 0.9) -> bytes:
    """150 Hz square wave: its steep edges make the MP3 codec overshoot (Gibbs), like the
    transients of real speech did in the live run; peak 0.9 ≈ -0.9 dBFS."""
    rate = 24000
    count = int(seconds * rate)
    level = int(peak * 32767)
    samples = (level if (n * 150 * 2 // rate) % 2 == 0 else -level for n in range(count))
    return struct.pack(f"<{count}h", *samples)


def decode(data: bytes, tmp_path: Path) -> bytes:
    path = tmp_path / "probe.mp3"
    path.write_bytes(data)
    return miniaudio.mp3_read_file_s16(str(path)).samples.tobytes()


def test_loud_input_does_not_clip_after_mp3_encoding(tmp_path: Path):
    pcm = loud_speechlike_pcm()
    assert levels(pcm).peak_dbfs > -1.0

    decoded = levels(decode(encode_mp3(pcm), tmp_path))

    assert decoded.clipped_samples == 0
    assert decoded.peak_dbfs < -0.1
    assert decoded.peak_dbfs <= MP3_MAX_PEAK_DBFS + 2.0  # attenuated close to the target


def test_quiet_input_keeps_its_level(tmp_path: Path):
    pcm = loud_speechlike_pcm(peak=0.25)  # about -12 dBFS
    before = levels(pcm)

    after = levels(decode(encode_mp3(pcm), tmp_path))

    assert after.rms_dbfs == pytest.approx(before.rms_dbfs, abs=0.5)


def test_export_audio_mp3_uses_the_headroom(tmp_path: Path):
    path = export_audio(loud_speechlike_pcm(), tmp_path / "book.mp3", "mp3", title="T")
    decoded = levels(miniaudio.mp3_read_file_s16(str(path)).samples.tobytes())
    assert decoded.clipped_samples == 0 and decoded.peak_dbfs < -0.1
