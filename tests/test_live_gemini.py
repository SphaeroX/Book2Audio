"""Live tests against the real Gemini API (`uv run pytest -m live`; costs a few cents at most).

Exactly one short TTS call and two short text calls per run.
"""

from __future__ import annotations

import struct
import zlib

import pytest
from pydantic import BaseModel

from book2audio import config
from book2audio.audio import read_wav_info, require_expected_format
from book2audio.config import MissingApiKeyError, Settings
from book2audio.llm import GeminiClient, ImageInput

pytestmark = pytest.mark.live


@pytest.fixture(scope="module")
def live_client() -> GeminiClient:
    settings = Settings()
    try:
        settings.require_api_key()
    except MissingApiKeyError:
        pytest.skip("Kein GOOGLE_API_KEY gesetzt – Live-Test übersprungen.")
    return GeminiClient(settings)


def solid_png(rgb: tuple[int, int, int], size: int = 16) -> bytes:
    raw = b"".join(b"\x00" + bytes(rgb) * size for _ in range(size))

    def chunk(kind: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(kind + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", crc)

    header = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


class Word(BaseModel):
    text: str
    is_noun: bool


class SentenceAnalysis(BaseModel):
    language: str
    words: list[Word]


def test_live_tts_returns_wav_longer_than_one_second(live_client: GeminiClient):
    wav = live_client.synthesize_speech(
        "Willkommen bei Book2Audio, Ihrem Hörbuch-Studio.",
        voice=config.DEFAULT_VOICE,
        style="ruhig und freundlich",
    )

    info = read_wav_info(wav)
    require_expected_format(info)
    assert info.duration_s > 1.0


def test_live_structured_text_with_nested_schema(live_client: GeminiClient):
    result = live_client.generate_structured(
        "Zerlege den Satz 'Der Hund schläft.' in seine Wörter ohne Satzzeichen. "
        "Gib die Sprache als ISO-639-1-Code an.",
        SentenceAnalysis,
        model=config.MODEL_FAST,
        system_instruction="Antworte ausschließlich im geforderten JSON-Format.",
    )

    assert result.language.lower().startswith("de")
    assert [w.text for w in result.words] == ["Der", "Hund", "schläft"]
    assert [w.is_noun for w in result.words] == [False, True, False]


def test_live_image_and_text(live_client: GeminiClient):
    answer = live_client.generate_text(
        "Welche Farbe hat dieses Bild? Antworte mit genau einem deutschen Wort.",
        images=[ImageInput(data=solid_png((200, 30, 30)), mime_type="image/png")],
        thinking_level="low",
    )

    assert "rot" in answer.lower()
