"""Audio helpers: validate, inspect, join and export audio.

WAV handling uses the standard library; MP3 is encoded with `lameenc` (a Python wheel with
LAME built in, no system ffmpeg needed). All PCM in this module is 24 kHz, mono, 16 bit
little-endian – the format of Gemini TTS answers.
"""

from __future__ import annotations

import io
import logging
import math
import struct
import wave
from array import array
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

import lameenc
import numpy as np

logger = logging.getLogger(__name__)

# Format of Gemini TTS unary responses (RIFF/WAVE, PCM).
EXPECTED_SAMPLE_RATE = 24000
EXPECTED_CHANNELS = 1
EXPECTED_SAMPLE_WIDTH_BITS = 16


class AudioFormatError(Exception):
    """Audio data is not a usable WAV file (user-facing German message)."""


@dataclass(frozen=True)
class WavInfo:
    sample_rate: int
    channels: int
    sample_width_bits: int
    frames: int

    @property
    def duration_s(self) -> float:
        return self.frames / self.sample_rate if self.sample_rate else 0.0


def read_wav_info(data: bytes) -> WavInfo:
    """Parse WAV header data; raise AudioFormatError for anything that is not a valid WAV."""
    if len(data) < 12 or data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise AudioFormatError("Die Audiodaten sind keine gültige WAV-Datei.")
    try:
        with wave.open(io.BytesIO(data), "rb") as w:
            info = WavInfo(
                sample_rate=w.getframerate(),
                channels=w.getnchannels(),
                sample_width_bits=w.getsampwidth() * 8,
                frames=w.getnframes(),
            )
    except (wave.Error, EOFError, struct.error) as exc:
        logger.debug("WAV parsing failed: %s", exc)
        raise AudioFormatError("Die Audiodaten sind keine gültige WAV-Datei.") from exc
    if info.sample_rate <= 0 or info.channels <= 0:
        raise AudioFormatError("Die WAV-Datei hat ein ungültiges Format.")
    return info


def require_expected_format(info: WavInfo) -> None:
    """Ensure the WAV matches the Gemini TTS format (24 kHz, mono, 16 bit)."""
    if (info.sample_rate, info.channels, info.sample_width_bits) != (
        EXPECTED_SAMPLE_RATE,
        EXPECTED_CHANNELS,
        EXPECTED_SAMPLE_WIDTH_BITS,
    ):
        raise AudioFormatError(
            "Unerwartetes Audioformat: erwartet 24 kHz, mono, 16 bit; erhalten "
            f"{info.sample_rate / 1000:g} kHz, {info.channels} Kanal/Kanäle, "
            f"{info.sample_width_bits} bit."
        )


def save_wav(data: bytes, path: Path) -> WavInfo:
    """Validate WAV bytes and write them to `path` (parent folders are created)."""
    info = read_wav_info(data)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return info


def generate_tone_wav(
    seconds: float,
    *,
    frequency_hz: float = 220.0,
    amplitude: float = 0.08,
    sample_rate: int = EXPECTED_SAMPLE_RATE,
) -> bytes:
    """Create a quiet sine tone as WAV in the Gemini TTS format (used by the fake client)."""
    frames = int(round(seconds * sample_rate))
    peak = int(amplitude * 32767)
    # With an integer frequency one second holds whole periods, so it can be repeated.
    period = sample_rate if float(frequency_hz).is_integer() else frames
    one = struct.pack(
        f"<{min(period, frames)}h",
        *(
            int(peak * math.sin(2 * math.pi * frequency_hz * i / sample_rate))
            for i in range(min(period, frames))
        ),
    )
    repeats, rest = divmod(frames, max(period, 1))
    pcm = one * repeats + one[: rest * 2] if period < frames else one
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as w:
        w.setnchannels(EXPECTED_CHANNELS)
        w.setsampwidth(EXPECTED_SAMPLE_WIDTH_BITS // 8)
        w.setframerate(sample_rate)
        w.writeframes(pcm)
    return buffer.getvalue()


# --- PCM handling (Task_07) -------------------------------------------------------------

_BYTES_PER_FRAME = EXPECTED_CHANNELS * EXPECTED_SAMPLE_WIDTH_BITS // 8
_FULL_SCALE = 32768.0

# A 10 ms window counts as silent below this RMS level (TTS silence is near digital zero).
SILENCE_THRESHOLD_DBFS = -45.0
_WINDOW_MS = 10


@dataclass(frozen=True)
class AudioLevels:
    peak_dbfs: float
    rms_dbfs: float
    clipped_samples: int  # samples at full scale (±32767/-32768)


def wav_frames(data: bytes) -> bytes:
    """PCM frames of a WAV in the Gemini TTS format (header removed, format checked)."""
    info = read_wav_info(data)
    require_expected_format(info)
    with wave.open(io.BytesIO(data), "rb") as w:
        return w.readframes(w.getnframes())


def pcm_duration_s(pcm: bytes, sample_rate: int = EXPECTED_SAMPLE_RATE) -> float:
    return len(pcm) / _BYTES_PER_FRAME / sample_rate


def silence_pcm(ms: int, sample_rate: int = EXPECTED_SAMPLE_RATE) -> bytes:
    return bytes(round(sample_rate * ms / 1000) * _BYTES_PER_FRAME)


def _samples(pcm: bytes) -> array:
    samples = array("h")
    samples.frombytes(pcm[: len(pcm) - len(pcm) % 2])
    return samples


def _to_dbfs(value: float) -> float:
    return 20 * math.log10(value / _FULL_SCALE) if value > 0 else float("-inf")


def _silent_windows(pcm: bytes, threshold_dbfs: float) -> list[bool]:
    samples = _samples(pcm)
    size = EXPECTED_SAMPLE_RATE * _WINDOW_MS // 1000
    limit = (_FULL_SCALE * 10 ** (threshold_dbfs / 20)) ** 2 * size
    flags = []
    for start in range(0, len(samples), size):
        window = samples[start : start + size]
        flags.append(sum(x * x for x in window) < limit * len(window) / size)
    return flags


def trim_silence(
    pcm: bytes, *, keep_ms: int = 80, threshold_dbfs: float = SILENCE_THRESHOLD_DBFS
) -> bytes:
    """Remove leading/trailing silence, keeping `keep_ms` of it at each edge."""
    flags = _silent_windows(pcm, threshold_dbfs)
    voiced = [i for i, silent in enumerate(flags) if not silent]
    if not voiced:
        return b""
    window_bytes = EXPECTED_SAMPLE_RATE * _WINDOW_MS // 1000 * _BYTES_PER_FRAME
    keep = keep_ms // _WINDOW_MS
    start = max(0, voiced[0] - keep) * window_bytes
    end = min(len(flags), voiced[-1] + 1 + keep) * window_bytes
    return pcm[start:end]


def longest_silence_s(pcm: bytes, *, threshold_dbfs: float = SILENCE_THRESHOLD_DBFS) -> float:
    """Longest silent gap between voiced parts (silence at the edges is ignored)."""
    flags = _silent_windows(pcm, threshold_dbfs)
    voiced = [i for i, silent in enumerate(flags) if not silent]
    if not voiced:
        return 0.0
    longest = run = 0
    for silent in flags[voiced[0] : voiced[-1] + 1]:
        run = run + 1 if silent else 0
        longest = max(longest, run)
    return longest * _WINDOW_MS / 1000


def levels(pcm: bytes) -> AudioLevels:
    samples = _samples(pcm)
    if not samples:
        return AudioLevels(float("-inf"), float("-inf"), 0)
    peak = max(abs(min(samples)), max(samples))
    rms = math.sqrt(sum(x * x for x in samples) / len(samples))
    clipped = sum(1 for x in samples if x >= 32767 or x <= -32768)
    return AudioLevels(_to_dbfs(peak), _to_dbfs(rms), clipped)


def concat_pcm(parts: list[tuple[bytes, int]], *, lead_in_ms: int = 0, tail_ms: int = 0) -> bytes:
    """Join PCM parts; each part is followed by its pause (ms of silence)."""
    pieces = [silence_pcm(lead_in_ms)]
    for pcm, pause_ms in parts:
        pieces += [pcm, silence_pcm(pause_ms)]
    pieces.append(silence_pcm(tail_ms))
    return b"".join(pieces)


# --- export ---------------------------------------------------------------------------------


def _info_chunk(title: str | None, author: str | None) -> bytes:
    body = b"INFO"
    for key, value in ((b"INAM", title), (b"IART", author)):
        if value:
            data = value.encode("utf-8") + b"\0"
            body += key + struct.pack("<I", len(data)) + data + (b"\0" if len(data) % 2 else b"")
    return b"LIST" + struct.pack("<I", len(body)) + body if len(body) > 4 else b""


def wav_bytes(pcm: bytes, *, title: str | None = None, author: str | None = None) -> bytes:
    """WAV file (24 kHz, mono, 16 bit) with title/author in a LIST/INFO chunk."""
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as w:
        w.setnchannels(EXPECTED_CHANNELS)
        w.setsampwidth(EXPECTED_SAMPLE_WIDTH_BITS // 8)
        w.setframerate(EXPECTED_SAMPLE_RATE)
        w.writeframes(pcm)
    data = buffer.getvalue() + _info_chunk(title, author)
    return data[:4] + struct.pack("<I", len(data) - 8) + data[8:]


def _syncsafe(value: int) -> bytes:
    return bytes(((value >> shift) & 0x7F) for shift in (21, 14, 7, 0))


def id3v2_tag(title: str | None, author: str | None) -> bytes:
    """Minimal ID3v2.4 tag with UTF-8 text frames TIT2 (title) and TPE1 (author)."""
    frames = b""
    for frame_id, value in ((b"TIT2", title), (b"TPE1", author)):
        if value:
            payload = b"\x03" + value.encode("utf-8")
            frames += frame_id + _syncsafe(len(payload)) + b"\0\0" + payload
    return b"ID3\x04\x00\x00" + _syncsafe(len(frames)) + frames if frames else b""


# Highest peak handed to the MP3 encoder. Lossy coding overshoots steep edges by 1–2 dB; parts
# from Gemini TTS peak at about -1 dBFS, which clipped after encoding (Task_12 acceptance run).
MP3_MAX_PEAK_DBFS = -3.0


def pcm_peak(pcm: bytes) -> int:
    """Largest absolute sample value of 16-bit PCM (0 for silence or no data)."""
    samples = _samples(pcm)
    return max(abs(min(samples)), max(samples)) if samples else 0


def headroom_gain(peak: int, max_peak_dbfs: float = MP3_MAX_PEAK_DBFS) -> float:
    """Gain that brings `peak` down to `max_peak_dbfs`; 1.0 if it is already quiet enough."""
    limit = 32768.0 * 10 ** (max_peak_dbfs / 20)
    return 1.0 if peak <= limit else limit / peak


def apply_gain(pcm: bytes, gain: float) -> bytes:
    """Scale 16-bit PCM by `gain` (rounded half to even, like Python's round)."""
    if gain == 1.0 or not pcm:
        return pcm
    samples = np.frombuffer(pcm, dtype="<i2").astype(np.float64)
    return np.rint(samples * gain).astype("<i2").tobytes()


def with_headroom(pcm: bytes, max_peak_dbfs: float = MP3_MAX_PEAK_DBFS) -> bytes:
    """Attenuate PCM so its peak is at most `max_peak_dbfs`; quieter PCM is returned unchanged."""
    return apply_gain(pcm, headroom_gain(pcm_peak(pcm), max_peak_dbfs))


def encode_mp3(
    pcm: bytes,
    *,
    title: str | None = None,
    author: str | None = None,
    bitrate_kbps: int = 64,
) -> bytes:
    """Encode PCM as constant-bit-rate MP3 (lameenc) with an ID3v2 tag in front."""
    encoder = lameenc.Encoder()
    encoder.set_bit_rate(bitrate_kbps)
    encoder.set_in_sample_rate(EXPECTED_SAMPLE_RATE)
    encoder.set_channels(EXPECTED_CHANNELS)
    encoder.set_quality(2)  # 2 = high quality, 7 = fast
    pcm = with_headroom(pcm)
    mp3 = bytes(encoder.encode(pcm)) + bytes(encoder.flush())
    return id3v2_tag(title, author) + mp3


def export_audio(
    pcm: bytes,
    path: Path,
    fmt: str,
    *,
    title: str | None = None,
    author: str | None = None,
    bitrate_kbps: int = 64,
) -> Path:
    """Write PCM as `mp3` or `wav` with title/author metadata; returns `path`."""
    if fmt == "mp3":
        data = encode_mp3(pcm, title=title, author=author, bitrate_kbps=bitrate_kbps)
    elif fmt == "wav":
        data = wav_bytes(pcm, title=title, author=author)
    else:
        raise ValueError(f"Unbekanntes Ausgabeformat: {fmt}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


# --- streamed export (Task_14) ----------------------------------------------------------------


def export_parts(
    parts: Sequence[tuple[Path, int]],
    path: Path,
    fmt: str,
    *,
    lead_in_ms: int = 0,
    tail_ms: int = 0,
    title: str | None = None,
    author: str | None = None,
    bitrate_kbps: int = 64,
) -> float:
    """Write the audio of PCM part files without holding the whole book in memory.

    `parts` are (file with 16-bit PCM, pause after it in ms), in order. The result is the
    same as `export_audio(concat_pcm(...))`: for MP3 the headroom gain is found over all
    parts first and the encoder is fed part by part; WAV is written part by part and gets
    its LIST/INFO chunk at the end. Returns the duration in seconds.
    """
    if fmt not in ("mp3", "wav"):
        raise ValueError(f"Unbekanntes Ausgabeformat: {fmt}")
    path.parent.mkdir(parents=True, exist_ok=True)

    def pieces() -> Iterator[bytes]:
        yield silence_pcm(lead_in_ms)
        for part, pause_ms in parts:
            yield part.read_bytes()
            yield silence_pcm(pause_ms)
        yield silence_pcm(tail_ms)

    total = 0
    if fmt == "wav":
        with wave.open(str(path), "wb") as w:
            w.setnchannels(EXPECTED_CHANNELS)
            w.setsampwidth(EXPECTED_SAMPLE_WIDTH_BITS // 8)
            w.setframerate(EXPECTED_SAMPLE_RATE)
            for piece in pieces():
                w.writeframesraw(piece)
                total += len(piece)
        info = _info_chunk(title, author)
        with path.open("r+b") as handle:
            handle.seek(0, 2)
            handle.write(info)
            size = handle.tell()
            handle.seek(4)
            handle.write(struct.pack("<I", size - 8))
    else:
        gain = headroom_gain(max((pcm_peak(part.read_bytes()) for part, _ in parts), default=0))
        encoder = lameenc.Encoder()
        encoder.set_bit_rate(bitrate_kbps)
        encoder.set_in_sample_rate(EXPECTED_SAMPLE_RATE)
        encoder.set_channels(EXPECTED_CHANNELS)
        encoder.set_quality(2)
        with path.open("wb") as handle:
            handle.write(id3v2_tag(title, author))
            for piece in pieces():
                total += len(piece)
                handle.write(bytes(encoder.encode(apply_gain(piece, gain))))
            handle.write(bytes(encoder.flush()))
    return total / (EXPECTED_SAMPLE_RATE * _BYTES_PER_FRAME)
