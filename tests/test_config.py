"""Tests for central configuration (settings, limits, model IDs)."""

from __future__ import annotations

import fnmatch
import re
from pathlib import Path

import pytest

from book2audio import config
from book2audio.config import MissingApiKeyError, Settings

from .conftest import PROJECT_ROOT

SECRET = "test-key-1234567890"


def test_api_key_is_read_from_environment(clean_env: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("GOOGLE_API_KEY", SECRET)

    assert Settings().require_api_key() == SECRET


def test_api_key_is_read_from_dotenv_file(clean_env: Path):
    (clean_env / ".env").write_text(f"GOOGLE_API_KEY={SECRET}\n", encoding="utf-8")

    assert Settings().require_api_key() == SECRET


def test_environment_takes_precedence_over_dotenv(clean_env: Path, monkeypatch):
    (clean_env / ".env").write_text("GOOGLE_API_KEY=from-file\n", encoding="utf-8")
    monkeypatch.setenv("GOOGLE_API_KEY", "from-env")

    assert Settings().require_api_key() == "from-env"


def test_missing_api_key_raises_clear_german_error(clean_env: Path):
    settings = Settings()

    with pytest.raises(MissingApiKeyError) as excinfo:
        settings.require_api_key()

    message = str(excinfo.value)
    assert "GOOGLE_API_KEY" in message
    assert ".env" in message


def test_empty_api_key_counts_as_missing(clean_env: Path, monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "   ")

    with pytest.raises(MissingApiKeyError):
        Settings().require_api_key()


def test_api_key_is_not_exposed_in_repr(clean_env: Path, monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", SECRET)
    settings = Settings()

    assert SECRET not in repr(settings)
    assert SECRET not in str(settings.model_dump())


def test_fake_llm_flag_is_read_from_environment(clean_env: Path, monkeypatch):
    assert Settings().fake_llm is False
    monkeypatch.setenv("BOOK2AUDIO_FAKE_LLM", "1")

    assert Settings().fake_llm is True


def test_default_directories(clean_env: Path):
    settings = Settings()

    assert settings.output_dir == Path("output")
    assert settings.data_dir == Path("data")


def test_there_is_no_fixed_cost_brake_any_more():
    # Task_14: whole books by default; PREVIEW_CHARS is the size of short trial runs.
    assert not hasattr(config, "MAX_SOURCE_CHARS")
    assert config.PREVIEW_CHARS == 2500


def test_recommended_model_ids():
    assert config.MODEL_TEXT == "gemini-4-hydrogen"
    assert config.MODEL_FAST == "gemini-3.5-flash-lite"
    assert config.MODEL_VISION == "gemini-4-hydrogen"
    assert config.MODEL_TTS == "gemini-3.8-flash-tts"
    assert config.MODEL_TTS_FALLBACK == "gemini-3.8-flash-lite-tts"


def test_gemini_api_version_is_v1beta():
    # The SDK defaults to "v1", where the TTS models answer 404 (verified in Task_02).
    assert config.GEMINI_API_VERSION == "v1beta"


# Model IDs such as gemini-4-hydrogen; "gemini-api" (a doc file name) is not a model ID.
_MODEL_ID = re.compile(r"gemini-(?!api\b)[0-9a-z][\w.\-]*")


def _source_files() -> list[Path]:
    return [
        p for p in (PROJECT_ROOT / "src").rglob("*") if p.is_file() and "__pycache__" not in p.parts
    ]


def test_model_ids_appear_only_in_config():
    offenders = []
    for path in _source_files():
        if path.name == "config.py" and path.parent.name == "book2audio":
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        if _MODEL_ID.search(text):
            offenders.append(str(path.relative_to(PROJECT_ROOT)))

    assert offenders == []


def _deprecated_model_patterns() -> list[str]:
    doc = (PROJECT_ROOT / "docs" / "research" / "gemini-api.md").read_text(encoding="utf-8")
    section = doc.split("## (E)", 1)[1].split("## (F)", 1)[0]
    patterns = []
    for line in section.splitlines():
        if not line.startswith("|"):
            continue
        first_cell = line.split("|")[1]
        patterns += re.findall(r"`(gemini-[^`]+)`", first_cell)
    return patterns


def test_no_deprecated_model_id_is_used_in_code():
    patterns = _deprecated_model_patterns()
    assert "gemini-2.5-flash-preview-tts" in patterns  # sanity check of the parser

    used = set()
    for path in _source_files():
        used |= set(_MODEL_ID.findall(path.read_text(encoding="utf-8", errors="ignore")))

    assert used, "config.py should define model IDs"
    for model_id in used:
        for pattern in patterns:
            assert not fnmatch.fnmatchcase(model_id, pattern), (model_id, pattern)
