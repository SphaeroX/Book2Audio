"""Live test: figures, diagrams and tables in the audiobook script (`uv run pytest -m live`).

Builds the non-fiction demo document (line chart with known values, small table, decorative
vignette; about 1,100 characters of body text) and runs `book2audio script` on it once:
one analysis call, three vision calls (one per visual) and one script call, plus at most one
retry per stage. Document and results go to a temporary directory (`output/` is reserved for
deliberate CLI runs); `-s` prints the explanations and the script.
"""

from __future__ import annotations

import re

import pytest
from typer.testing import CliRunner

from book2audio import cli, config
from book2audio.config import MissingApiKeyError, Settings
from book2audio.models import (
    Book,
    FigureCategory,
    FigureRelevance,
    FigureReport,
    Script,
    SegmentKind,
)
from tests.conftest import PROJECT_ROOT
from tests.pdf_factory import build_nonfiction_demo_pdf

pytestmark = pytest.mark.live

# Known chart values (°C) as spoken German words; see DEMO_CHART_POINTS.
CHART_WORDS = {
    90: "neunzig",
    60: "sechzig",
    43: "dreiundvierzig",
    33: "dreiunddreißig",
    27: "siebenundzwanzig",
    24: "vierundzwanzig",
    22: "zweiundzwanzig",
}
TREND = re.compile(r"abk[üu]hl|sinkt|f[äa]llt|nähert|langsamer|flach", re.IGNORECASE)
SEEING = re.compile(
    r"wie (?:Sie|man) (?:\w+ )?(?:sehen|erkennen)|wie man sieht|sehen Sie|sieht man|im Bild"
    r"|auf dem Bild|oben links|unten rechts|blaue Linie|rote[nr]? Balken",
    re.IGNORECASE,
)


@pytest.fixture(scope="module")
def monkeypatch_module():
    with pytest.MonkeyPatch.context() as patch:
        yield patch


@pytest.fixture(scope="module")
def result(
    monkeypatch_module: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory
) -> tuple[Book, FigureReport, Script]:
    monkeypatch_module.chdir(PROJECT_ROOT)
    try:
        Settings().require_api_key()
    except MissingApiKeyError:
        pytest.skip("Kein GOOGLE_API_KEY gesetzt – Live-Test übersprungen.")
    work = tmp_path_factory.mktemp("sachbuch-demo")
    demo = work / "sachbuch-demo.pdf"
    out = work / "sachbuch-demo"
    build_nonfiction_demo_pdf(demo)

    run = CliRunner().invoke(
        cli.app, ["script", str(demo), "--out", str(out), "--max-chars", "2500"]
    )

    assert run.exit_code == 0, run.output
    book = Book.load(out / "book.json")
    report = FigureReport.load(out / "figures.json")
    script = Script.load(out / "script.json")
    for note in report.notes:
        kind = f"{note.category.value}/{note.relevance.value}"
        print(f"\n[{note.block_id}] {kind}: {note.explanation}")
    print("\n" + script.to_markdown())  # visible with `-s`, for the manual review
    return book, report, script


def notes_by_kind(book: Book, report: FigureReport):
    chart, table, vignette = (block.id for block in book.visual_blocks())
    by_id = {note.block_id: note for note in report.notes}
    return by_id[chart], by_id[table], by_id[vignette]


def test_live_chart_explanation_names_trend_and_known_values(result):
    book, report, _ = result
    chart, _, _ = notes_by_kind(book, report)

    assert chart.category is FigureCategory.DIAGRAM
    assert chart.relevance in (FigureRelevance.HIGH, FigureRelevance.MEDIUM)
    text = chart.explanation
    named = [v for v, word in CHART_WORDS.items() if re.search(rf"\b{word}\b", text, re.I)]
    assert len(named) >= 2, named
    assert 90 in named, "Startwert (größter Wert) fehlt"
    assert TREND.search(text), "Trend (Abkühlen, Annähern) fehlt"
    assert re.search(r"\bzwanzig\b|Raumtemperatur|Zimmertemperatur", text)
    assert not SEEING.search(text), SEEING.search(text)
    assert not re.search(r"\d", text)


def test_live_table_explanation_names_the_extreme_value(result):
    book, report, _ = result
    _, table, _ = notes_by_kind(book, report)

    assert table.category is FigureCategory.TABLE
    text = table.explanation
    assert "Kupfer" in text
    assert re.search(r"\bvierhundert\b", text, re.I)
    assert "Luft" in text
    assert not SEEING.search(text), SEEING.search(text)
    assert not re.search(r"\d", text)


def test_live_vignette_is_decorative_and_not_described(result):
    book, report, script = result
    _, _, vignette = notes_by_kind(book, report)

    assert vignette.category is FigureCategory.DECORATIVE
    assert vignette.is_relevant is False
    assert all(vignette.block_id not in s.source_block_ids for s in script.segments)
    assert not re.search(r"Vignette|Ornament|Zierleiste|Schmuck", script.full_text(), re.I)


def test_live_images_sent_stay_within_the_cap(result):
    _, report, _ = result

    assert report.images_sent == 3 <= config.MAX_VISUALS
    assert all(max(note.image_size) <= config.MAX_IMAGE_EDGE_PX for note in report.notes)


def test_live_explanations_sit_at_the_position_of_their_blocks(result):
    book, report, script = result
    chart, table, _ = notes_by_kind(book, report)
    paragraphs = [b.id for b in book.blocks if b.type == "paragraph"]
    order = [ids[0] for s in script.segments if (ids := s.source_block_ids)]
    kinds = {s.source_block_ids[0]: s.kind for s in script.segments if s.source_block_ids}

    assert kinds[chart.block_id] is SegmentKind.FIGURE
    assert kinds[table.block_id] is SegmentKind.TABLE
    # chart between "Abbildung 1 zeigt …" and the Newton paragraph, table after its intro
    assert order.index(paragraphs[1]) < order.index(chart.block_id) < order.index(paragraphs[2])
    assert order.index(paragraphs[3]) < order.index(table.block_id) < order.index(paragraphs[4])


def test_live_script_is_speakable_and_within_the_hard_cap(result):
    _, _, script = result
    text = script.full_text()

    assert not re.search(r"\d", text), "Ziffern statt ausgeschriebener Zahlen"
    assert not SEEING.search(text), SEEING.search(text)
    assert not re.search(r"Abbildung (?:eins|1)\b|Tabelle (?:eins|1)\b", text)
    assert "Kupfer" in text and re.search(r"\bneunzig\b", text)
    assert script.script_chars <= int(script.source_chars * config.HARD_SCRIPT_RATIO)
