"""Live test: auto mode – voice and style for `ebook.pdf` (`uv run pytest -m live`).

No speech synthesis: reads `ebook.pdf` into a temporary directory, analyses it (one call with
the cheap model) and lets the auto mode choose (one cheap call). A second, hand-built profile
of a dark crime novel (one more cheap call) shows that the choice follows the book. `-s`
prints both choices for the manual review.
"""

from __future__ import annotations

import re

import pytest

from book2audio.analyze import analyze_book
from book2audio.config import MissingApiKeyError, Settings
from book2audio.extract import load_book
from book2audio.llm import GeminiClient
from book2audio.models import BookProfile, ChoiceSource, VoiceChoice
from book2audio.voice_choice import SUITABLE_STYLES, BookKind, choose_voice_and_style
from book2audio.voices import get_style_preset, get_voice
from tests.conftest import PROJECT_ROOT

pytestmark = pytest.mark.live

SAMPLE = PROJECT_ROOT / "ebook.pdf"
GERMAN = re.compile(r"\b(?:und|der|die|das|passt|für|mit)\b", re.IGNORECASE)

CRIME = BookProfile(
    language="de",
    genre="Kriminalroman",
    is_nonfiction=False,
    subject=None,
    tone="düster, beklemmend, spannungsgeladen",
    audience="Erwachsene, Krimileserinnen und -leser",
    summary="In einer verregneten Hafenstadt jagt ein müder Kommissar einen Mörder, der "
    "seine Opfer im Nebel am Kai zurücklässt.",
    narration="personaler Erzähler, nah am Kommissar",
    pace="langsam aufbauend, dann temporeich",
)


@pytest.fixture(scope="module")
def monkeypatch_module():
    with pytest.MonkeyPatch.context() as patch:
        yield patch


@pytest.fixture(scope="module")
def client(monkeypatch_module: pytest.MonkeyPatch) -> GeminiClient:
    monkeypatch_module.chdir(PROJECT_ROOT)
    settings = Settings()
    try:
        settings.require_api_key()
    except MissingApiKeyError:
        pytest.skip("Kein GOOGLE_API_KEY gesetzt – Live-Test übersprungen.")
    return GeminiClient(settings)


@pytest.fixture(scope="module")
def ebook_choice(
    client: GeminiClient, tmp_path_factory: pytest.TempPathFactory
) -> tuple[BookProfile, VoiceChoice]:
    if not SAMPLE.is_file():
        pytest.skip("ebook.pdf fehlt – Live-Test übersprungen.")
    book = load_book(SAMPLE, tmp_path_factory.mktemp("ebook"), max_chars=2500)
    profile = analyze_book(book, client=client)
    choice = choose_voice_and_style(profile, client=client)
    print(f"\nProfil: {profile.model_dump()}\nAuswahl: {choice.model_dump()}")
    return profile, choice


def test_live_ebook_choice_comes_from_the_catalog_and_fits_nonfiction(ebook_choice):
    profile, choice = ebook_choice

    assert choice.source is ChoiceSource.GEMINI, choice.fallback_note
    assert choice.auto is True and choice.manual == []
    assert get_voice(choice.voice) is not None
    assert get_style_preset(choice.style) is not None
    assert profile.is_nonfiction is True
    assert choice.style in SUITABLE_STYLES[BookKind.NONFICTION]


def test_live_ebook_reason_is_german_and_refers_to_the_book(ebook_choice):
    profile, choice = ebook_choice
    reason = choice.reason

    assert 20 <= len(reason) <= 400
    assert GERMAN.search(reason)
    words = {"physik", "sachbuch", "wissenschaft", "theorie", "lektion", "rovelli"}
    words |= {w.lower() for w in re.findall(r"\w{5,}", f"{profile.genre} {profile.subject}")}
    assert any(word in reason.lower() for word in words), reason


def test_live_dark_crime_novel_gets_a_different_fitting_choice(client: GeminiClient):
    choice = choose_voice_and_style(CRIME, client=client)
    print(f"\nKrimi: {choice.model_dump()}")

    assert choice.source is ChoiceSource.GEMINI, choice.fallback_note
    assert choice.style in SUITABLE_STYLES[BookKind.CRIME]
    assert choice.style != "sachlich-klar"
    assert re.search(r"krimi|spannung|düster|mörder|kommissar|beklemm", choice.reason, re.I)
