"""Live test: analysis and audiobook script for `ebook.pdf` (`uv run pytest -m live`).

Runs `book2audio script ebook.pdf` once against the real API (two Gemini calls, at most
one more per stage on an invalid answer; at most 2,418 characters of book text) and checks
the written files. Results go to a temporary directory (`output/` is reserved for
deliberate CLI runs); `-s` prints the synthetic script for the manual review.
"""

from __future__ import annotations

import re

import pytest
from typer.testing import CliRunner

from book2audio import cli, config
from book2audio.config import MissingApiKeyError, Settings
from book2audio.llm import GeminiClient
from book2audio.models import (
    Book,
    BookProfile,
    HeadingBlock,
    ParagraphBlock,
    Script,
    SegmentKind,
    SourceFormat,
)
from book2audio.rewrite import write_audiobook_script
from tests.conftest import PROJECT_ROOT

pytestmark = pytest.mark.live

SAMPLE = PROJECT_ROOT / "ebook.pdf"


@pytest.fixture(scope="module")
def result(
    monkeypatch_module: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory
) -> tuple[Book, BookProfile, Script, str]:
    if not SAMPLE.is_file():
        pytest.skip("ebook.pdf fehlt – Live-Test übersprungen.")
    monkeypatch_module.chdir(PROJECT_ROOT)
    try:
        Settings().require_api_key()
    except MissingApiKeyError:
        pytest.skip("Kein GOOGLE_API_KEY gesetzt – Live-Test übersprungen.")

    out = tmp_path_factory.mktemp("ebook")
    run = CliRunner().invoke(
        cli.app, ["script", str(SAMPLE), "--out", str(out), "--max-chars", "2500"]
    )

    assert run.exit_code == 0, run.output
    book = Book.load(out / "book.json")
    profile = BookProfile.load(out / "profile.json")
    script = Script.load(out / "script.json")
    markdown = (out / "script.md").read_text(encoding="utf-8")
    return book, profile, script, markdown


@pytest.fixture(scope="module")
def monkeypatch_module():
    with pytest.MonkeyPatch.context() as patch:
        yield patch


def test_live_profile_detects_german_nonfiction(result):
    _, profile, _, _ = result

    assert profile.language.startswith("de")
    assert profile.is_nonfiction is True
    assert profile.subject and "physik" in profile.subject.lower()


def test_live_script_is_german_and_announces_title_and_author(result):
    book, _, script, markdown = result

    assert script.language.startswith("de")
    words = re.findall(r"\w+", script.full_text().lower())
    assert {"und", "der", "die", "nicht"} <= set(words)
    announcement = script.segments[0]
    assert announcement.kind is SegmentKind.ANNOUNCEMENT
    assert book.title.lower() in announcement.text.lower()
    assert "rovelli" in announcement.text.lower()
    assert announcement.text in markdown


def test_live_script_has_no_imprint_isbn_url_or_layout_remains(result):
    _, _, script, _ = result
    text = script.full_text()

    assert "isbn" not in text.lower()
    assert "copyright" not in text.lower() and "©" not in text
    assert not re.search(r"https?://|www\.", text)
    assert not re.search(r"\d", text), "Ziffern statt ausgeschriebener Zahlen"
    assert not re.search(r"(?<!\w)(?:z\.\s?B|d\.\s?h|u\.\s?a|usw|bzw|vgl|ca|S)\.", text)
    assert not re.search(r"[«»„“#*\[\]()]", text)


def test_live_script_stays_within_length_cap_and_covers_every_block(result):
    book, _, script, _ = result

    assert script.source_chars == book.body_chars
    assert script.max_chars == int(book.body_chars * config.MAX_SCRIPT_RATIO)
    assert script.script_chars <= script.max_chars
    covered = {block_id for s in script.segments for block_id in s.source_block_ids}
    assert {block.id for block in book.text_blocks()} <= covered


# Book-like prose with scattered abbreviations, numbers, units and a parenthesis. (A
# formula-dense paragraph needs about 160 % when written out and cannot meet the 130 % cap.)
HARD_PARAGRAPH = (
    "Im Jahr 1824 veröffentlichte der französische Ingenieur Sadi Carnot (1796–1832) eine "
    "schmale Schrift über die bewegende Kraft des Feuers, vgl. S. 12. Darin stellte er eine "
    "Frage, die damals kaum jemand für wichtig hielt: Wie viel Arbeit lässt sich aus Wärme "
    "überhaupt gewinnen? Seine Antwort war ernüchternd. Eine Dampfmaschine, die z. B. zwischen "
    "120 °C und 20 °C arbeitet, kann höchstens ca. 25 % der zugeführten Wärme in Arbeit "
    "verwandeln, d. h. der größte Teil geht unweigerlich als Abwärme verloren. Das gilt für jede "
    "denkbare Maschine, ganz gleich, wie geschickt ihre Erbauer sind und wie sorgfältig sie "
    "gepflegt wird. Carnot selbst erlebte nicht mehr, wie berühmt seine Überlegung werden sollte. "
    "Er starb jung, und seine Schrift geriet für viele Jahre fast vollständig in Vergessenheit, "
    "bis andere Forscher sie wiederentdeckten und darauf eine ganze Wissenschaft errichteten."
)


def test_live_rules_on_a_dense_paragraph(monkeypatch: pytest.MonkeyPatch):
    """One extra call on a synthetic paragraph with abbreviations, numbers and units."""
    monkeypatch.chdir(PROJECT_ROOT)
    settings = Settings()
    try:
        settings.require_api_key()
    except MissingApiKeyError:
        pytest.skip("Kein GOOGLE_API_KEY gesetzt – Live-Test übersprungen.")
    book = Book(
        title="Kleine Wärmelehre",
        author="Erika Mustermann",
        source_format=SourceFormat.PDF,
        source_name="waerme.pdf",
        total_chars=len(HARD_PARAGRAPH),
        blocks=[
            HeadingBlock(id="b0001", text="1. Kapitel: Wärme und Arbeit", level=1),
            ParagraphBlock(id="b0002", text=HARD_PARAGRAPH),
        ],
    )
    profile = BookProfile(
        language="de",
        genre="Sachbuch",
        is_nonfiction=True,
        subject="Physik",
        tone="sachlich",
        audience="Laien",
        summary="Einführung in die Wärmelehre.",
    )

    script = write_audiobook_script(book, profile, client=GeminiClient(settings))

    text = script.full_text()
    print(text)  # visible with `-s`, for the manual review
    assert not re.search(r"\d", text), "Ziffern statt ausgeschriebener Zahlen"
    assert not re.search(r"(?<!\w)(?:z\.\s?B|d\.\s?h|vgl|ca|S)\.", text)
    assert not re.search(r"[%°()]", text)
    lowered = text.lower()
    for spoken in ("achtzehnhundertvierundzwanzig", "carnot", "grad celsius", "prozent"):
        assert spoken in lowered
    assert script.script_chars <= script.max_chars
