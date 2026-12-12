"""Central configuration: settings from environment/.env, limits and Gemini model IDs.

Model IDs live exclusively in this module (see docs/research/gemini-api.md).
"""

from __future__ import annotations

from pathlib import Path

from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

# Task_14: whole books are processed by default (no fixed cost brake any more). A run can be
# limited to the first `max_chars` characters of body text; PREVIEW_CHARS (about three minutes
# of audio) is the size of short trial runs and of every test against the real API.
PREVIEW_CHARS = 2500

# `book2audio speak` sends its text in one TTS request; longer texts are refused.
SPEAK_MAX_CHARS = 2500

# The cheap book analysis (language, genre, tone) reads only the opening of long books.
ANALYSIS_SAMPLE_CHARS = 8000

# Whole books are rewritten part by part (Task_14): each Gemini call gets at most about this
# many characters of source (body text plus figure notes; a single larger block stays whole),
# cut preferably before headings. At most SCRIPT_MAX_WORKERS parts are written at once.
SCRIPT_PART_CHARS = 8000
SCRIPT_MAX_WORKERS = 4

# Web API (Task_10): largest accepted upload (limits disk use and parsing time).
MAX_UPLOAD_BYTES = 50 * 1024 * 1024

# In a run limited by `max_chars`, at most this many figures/tables are kept (image analysis
# costs money too). Whole books keep all of them.
MAX_VISUALS = 4

# Audiobook script length relative to its source (body text plus figure notes). The target
# keeps the narration at about three minutes and triggers one retry when exceeded; scripts
# between target and hard cap are accepted with a warning (numbers and formulas written out
# legitimately grow the text), only above the hard cap the run fails. The floor catches
# summaries.
MAX_SCRIPT_RATIO = 1.3
HARD_SCRIPT_RATIO = 1.75
MIN_SCRIPT_RATIO = 0.75

# Figures: images are downscaled to this longest edge before they are sent (one 768 px tile;
# chart labels stay readable), and a spoken explanation may have at most this many characters.
MAX_IMAGE_EDGE_PX = 768
MAX_FIGURE_EXPLANATION_CHARS = 1000

# Gemini models (as of 12.12.2026, verified against the API).
MODEL_TEXT = "gemini-4-hydrogen"  # rewriting, analysis
MODEL_FAST = "gemini-3.5-flash-lite"  # cheap pre-processing, classification
MODEL_VISION = "gemini-4-hydrogen"  # figures, diagrams, tables
MODEL_TTS = "gemini-3.8-flash-tts"  # speech synthesis
MODEL_TTS_FALLBACK = "gemini-3.8-flash-lite-tts"  # used when MODEL_TTS is unavailable

# The SDK defaults to "v1"; the Interactions endpoint for the TTS models only exists in v1beta.
GEMINI_API_VERSION = "v1beta"

# Manual defaults until the auto mode (Task_08) chooses them; match the approved design.
DEFAULT_VOICE = "Kore"
DEFAULT_STYLE = "warm-erzählend"

# Speech synthesis (Task_07). A script segment is one TTS request unless it is longer than
# TTS_CHUNK_CHARS (≈ 90 s of speech, far below the 8,192-token input limit); then it is split
# at paragraph/sentence boundaries. At most TTS_MAX_WORKERS requests run at the same time.
TTS_CHUNK_CHARS = 1500
TTS_MAX_WORKERS = 2
# Podcast (Task_09): consecutive turns are packed into one multi-speaker request up to this
# many characters; requests are only cut between turns.
TTS_DIALOGUE_CHUNK_CHARS = 1500
# Plausible speaking rate of one TTS answer in characters per second (pause tags excluded):
# faster than TTS_MAX_CHARS_PER_S means cut off, slower than TTS_MIN_CHARS_PER_S (plus slack)
# means runaway/garbled audio. German narration is about 13-17 characters per second.
TTS_MAX_CHARS_PER_S = 28.0
TTS_MIN_CHARS_PER_S = 7.0
TTS_DURATION_SLACK_S = 2.0
# An answer with a silent gap longer than this (inside the speech) is rejected.
TTS_MAX_SILENCE_S = 4.0

# MP3 export (lameenc): constant bit rate for 24 kHz mono speech.
MP3_BITRATE_KBPS = 64


class ConfigError(Exception):
    """Configuration problem with a user-facing German message."""


class MissingApiKeyError(ConfigError):
    """Raised when no Gemini API key is configured."""

    def __init__(self) -> None:
        super().__init__(
            "Kein Gemini-API-Schlüssel gefunden. Bitte GOOGLE_API_KEY in der Datei .env "
            "im Projektordner oder als Umgebungsvariable setzen (Vorlage: .env.example)."
        )


class Settings(BaseSettings):
    """Runtime settings, read from environment variables and a `.env` file in the cwd."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    google_api_key: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("GOOGLE_API_KEY", "GEMINI_API_KEY"),
    )
    fake_llm: bool = Field(default=False, validation_alias="BOOK2AUDIO_FAKE_LLM")
    output_dir: Path = Field(default=Path("output"), validation_alias="BOOK2AUDIO_OUTPUT_DIR")
    data_dir: Path = Field(default=Path("data"), validation_alias="BOOK2AUDIO_DATA_DIR")
    # Task_14: default limit for runs that set none (e.g. short acceptance runs via the web
    # interface); unset = whole books.
    max_chars: int | None = Field(default=None, ge=1, validation_alias="BOOK2AUDIO_MAX_CHARS")
    request_timeout_s: float = 180.0
    max_attempts: int = 5
    retry_base_delay_s: float = 2.0
    retry_max_delay_s: float = 60.0

    def require_api_key(self) -> str:
        """Return the API key or raise MissingApiKeyError. Never log the result."""
        key = self.google_api_key.get_secret_value().strip() if self.google_api_key else ""
        if not key:
            raise MissingApiKeyError()
        return key
