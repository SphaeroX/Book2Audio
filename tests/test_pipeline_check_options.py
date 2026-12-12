"""`pipeline.check_options`: validate manual choices before a job is queued (Task_10)."""

from __future__ import annotations

import pytest

from book2audio.models import ConversionMode
from book2audio.pipeline import ConvertOptions, check_options
from book2audio.voices import VoiceCatalogError


def test_auto_mode_options_are_valid():
    check_options(ConvertOptions())
    check_options(ConvertOptions(mode=ConversionMode.PODCAST))


def test_unknown_voice_is_rejected():
    with pytest.raises(VoiceCatalogError):
        check_options(ConvertOptions(voice="Gibtsnicht"))


def test_too_long_free_style_is_rejected():
    with pytest.raises(VoiceCatalogError):
        check_options(ConvertOptions(style="x" * 201))


def test_two_identical_podcast_voices_are_rejected():
    options = ConvertOptions(mode=ConversionMode.PODCAST, voice="Kore", second_voice="kore")
    with pytest.raises(VoiceCatalogError, match="verschiedene"):
        check_options(options)
