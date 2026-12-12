"""Independent audio inspection for the end-to-end runs (Task_12).

Decodes the whole file with `miniaudio` (not the encoder used by the app), reads the sample
rate from the file header with `mutagen` and measures level and silences with the helpers of
`book2audio.audio`. Used by `tests/e2e/` and the acceptance notes.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

import miniaudio
import mutagen

from book2audio.audio import levels, longest_silence_s

# Below this RMS level a file counts as silent (speech lies around -20 dBFS).
SILENT_RMS_DBFS = -45.0


@dataclass(frozen=True)
class AudioReport:
    path: str
    size_bytes: int
    duration_s: float
    sample_rate: int  # of the decoded stream
    file_sample_rate: int  # from the file header (mutagen)
    channels: int
    peak_dbfs: float
    rms_dbfs: float
    clipped_samples: int
    longest_silence_s: float

    @property
    def silent(self) -> bool:
        return self.rms_dbfs < SILENT_RMS_DBFS

    def as_dict(self) -> dict[str, object]:
        return {**asdict(self), "silent": self.silent}

    def summary(self) -> str:
        minutes, seconds = divmod(round(self.duration_s), 60)
        return (
            f"{Path(self.path).name}: {minutes}:{seconds:02d} min ({self.duration_s:.1f} s), "
            f"{self.size_bytes / 1_000_000:.2f} MB, {self.file_sample_rate} Hz, "
            f"{self.channels} Kanal/Kanäle, Spitze {self.peak_dbfs:.1f} dBFS, "
            f"RMS {self.rms_dbfs:.1f} dBFS, längste Stille {self.longest_silence_s:.2f} s"
        )


def inspect_audio(path: Path) -> AudioReport:
    """Decode `path` (MP3 or WAV) completely and measure it; decoder errors propagate."""
    path = Path(path)
    if path.suffix.lower() == ".wav":
        decoded = miniaudio.wav_read_file_s16(str(path))
    else:
        decoded = miniaudio.mp3_read_file_s16(str(path))
    if decoded.num_frames <= 0:
        raise ValueError(f"{path.name}: keine Audiodaten dekodiert")
    tagged = mutagen.File(path)
    if tagged is None:
        raise ValueError(f"{path.name}: Dateiformat nicht erkannt")
    pcm = decoded.samples.tobytes()
    if decoded.nchannels != 1:
        raise ValueError(f"{path.name}: erwartet mono, gefunden {decoded.nchannels} Kanäle")
    level = levels(pcm)
    return AudioReport(
        path=str(path),
        size_bytes=path.stat().st_size,
        duration_s=decoded.num_frames / decoded.sample_rate,
        sample_rate=decoded.sample_rate,
        file_sample_rate=int(tagged.info.sample_rate),
        channels=decoded.nchannels,
        peak_dbfs=level.peak_dbfs,
        rms_dbfs=level.rms_dbfs,
        clipped_samples=level.clipped_samples,
        longest_silence_s=longest_silence_s(pcm),
    )
