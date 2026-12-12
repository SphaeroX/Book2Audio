"""Tests for `book2audio script` (fake client, no network)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from book2audio import cli, config
from book2audio.extract import load_book
from book2audio.figures import FigureAnalysis
from book2audio.llm import FakeLLMClient, GeminiInvalidResponseError
from book2audio.models import Book, BookProfile, FigureReport, Script, SegmentKind
from book2audio.rewrite import ScriptDraft
from tests.conftest import PROJECT_ROOT
from tests.pdf_factory import build_nonfiction_demo_pdf, build_text_pdf

runner = CliRunner()

PARAGRAPHS = [
    "Wärme fließt immer vom warmen zum kalten Körper. Das gilt überall in der Natur.",
    "Ein heißer Tee kühlt deshalb in einer kalten Küche nach und nach ab.",
]

PROFILE = {
    "language": "de",
    "genre": "Sachbuch",
    "is_nonfiction": True,
    "subject": "Physik",
    "tone": "sachlich",
    "audience": "Laien",
    "summary": "Wärmelehre in Kürze.",
}


def answers_for(book: Book) -> dict:
    segments = [{"kind": "announcement", "text": "Ein kurzes Hörbuch.", "source_block_ids": []}]
    for block in book.text_blocks():
        kind = "transition" if block.type == "heading" else "narration"
        segments.append({"kind": kind, "text": block.text, "source_block_ids": [block.id]})
    return {"segments": segments}


@pytest.fixture
def pdf(clean_env: Path) -> Path:
    return build_text_pdf(clean_env / "waerme.pdf", PARAGRAPHS, title="Kleine Wärmelehre")


def install_fake(monkeypatch: pytest.MonkeyPatch, fake: FakeLLMClient) -> None:
    monkeypatch.setattr(cli, "build_llm_client", lambda settings: fake)


def test_script_writes_profile_script_json_and_markdown(
    pdf: Path, clean_env: Path, monkeypatch: pytest.MonkeyPatch
):
    book = load_book(pdf, clean_env / "probe")
    fake = FakeLLMClient(
        structured_responses={BookProfile: PROFILE, ScriptDraft: answers_for(book)}
    )
    install_fake(monkeypatch, fake)
    out = clean_env / "ergebnis"

    result = runner.invoke(cli.app, ["script", str(pdf), "--out", str(out)])

    assert result.exit_code == 0, result.output
    for name in ("book.json", "profile.json", "script.json", "script.md"):
        assert (out / name).is_file(), name
    profile = BookProfile.load(out / "profile.json")
    assert profile.genre == "Sachbuch"
    script = Script.load(out / "script.json")
    assert script.segments[0].text == "Ein kurzes Hörbuch."
    assert json.loads((out / "script.json").read_text(encoding="utf-8"))["language"] == "de"
    assert "Ein kurzes Hörbuch." in (out / "script.md").read_text(encoding="utf-8")
    assert [c.kwargs["schema"] for c in fake.calls] == [BookProfile, ScriptDraft]
    assert "Sachbuch" in result.output
    assert "Segmente" in result.output
    assert "script.md" in result.output


def test_script_default_output_dir_uses_file_stem(
    pdf: Path, clean_env: Path, monkeypatch: pytest.MonkeyPatch
):
    book = load_book(pdf, clean_env / "probe")
    install_fake(
        monkeypatch,
        FakeLLMClient(structured_responses={BookProfile: PROFILE, ScriptDraft: answers_for(book)}),
    )

    result = runner.invoke(cli.app, ["script", str(pdf)])

    assert result.exit_code == 0, result.output
    assert (clean_env / "output" / "waerme" / "script.json").is_file()


def test_script_reports_invalid_answers_in_german(
    pdf: Path, clean_env: Path, monkeypatch: pytest.MonkeyPatch
):
    fake = FakeLLMClient(
        structured_responses={
            BookProfile: PROFILE,
            ScriptDraft: [GeminiInvalidResponseError("kaputt")],
        }
    )
    install_fake(monkeypatch, fake)

    result = runner.invoke(cli.app, ["script", str(pdf), "--out", str(clean_env / "o")])

    assert result.exit_code == 1
    assert "Fehler" in result.output
    assert "Hörbuchfassung" in result.output
    assert len(fake.calls) == 3  # analysis + script with exactly one retry
    assert not (clean_env / "o" / "script.json").exists()


def test_script_reports_extraction_errors(clean_env: Path):
    path = clean_env / "notizen.txt"
    path.write_text("Hallo", encoding="utf-8")

    result = runner.invoke(cli.app, ["script", str(path)])

    assert result.exit_code == 1
    assert "Fehler" in result.output


# --- Task_06: figures in the script command ------------------------------------------------

CHART_ANSWER = {
    "category": "diagram",
    "relevance": "high",
    "key_message": "Der Tee kühlt erst schnell, dann langsam ab.",
    "explanation": "Ein Liniendiagramm verfolgt, wie der Tee von neunzig Grad abkühlt.",
}
TABLE_ANSWER = {
    "category": "table",
    "relevance": "high",
    "key_message": "Kupfer leitet am besten, Luft am schlechtesten.",
    "explanation": "Eine Tabelle vergleicht Stoffe; Kupfer führt mit vierhundert.",
}
DECORATIVE_ANSWER = {
    "category": "decorative",
    "relevance": "none",
    "key_message": "",
    "explanation": "",
}


def answers_with_visuals(book: Book, explanations: dict[str, str]) -> dict:
    segments = [{"kind": "announcement", "text": "Ein kurzes Hörbuch.", "source_block_ids": []}]
    for block in book.blocks:
        if block.type in ("heading", "paragraph"):
            kind = "transition" if block.type == "heading" else "narration"
            segments.append({"kind": kind, "text": block.text, "source_block_ids": [block.id]})
        elif block.id in explanations:
            segments.append(
                {"kind": block.type, "text": explanations[block.id], "source_block_ids": [block.id]}
            )
    return {"segments": segments}


def test_script_interprets_figures_writes_figures_json_and_places_explanations(
    clean_env: Path, monkeypatch: pytest.MonkeyPatch
):
    pdf = build_nonfiction_demo_pdf(clean_env / "sachbuch-demo.pdf")
    book = load_book(pdf, clean_env / "probe")
    chart, table, vignette = (b.id for b in book.visual_blocks())
    explanations = {chart: CHART_ANSWER["explanation"], table: TABLE_ANSWER["explanation"]}
    fake = FakeLLMClient(
        structured_responses={
            BookProfile: PROFILE,
            FigureAnalysis: [CHART_ANSWER, TABLE_ANSWER, DECORATIVE_ANSWER],
            ScriptDraft: answers_with_visuals(book, explanations),
        }
    )
    install_fake(monkeypatch, fake)
    out = clean_env / "demo"
    (out).mkdir()
    (out / "figures.json").write_text("alt", encoding="utf-8")

    result = runner.invoke(cli.app, ["script", str(pdf), "--out", str(out)])

    assert result.exit_code == 0, result.output
    schemas = [c.kwargs["schema"] for c in fake.calls]
    assert schemas == [BookProfile, FigureAnalysis, FigureAnalysis, FigureAnalysis, ScriptDraft]
    assert sum(len(c.kwargs["images"]) for c in fake.calls) == 3
    report = FigureReport.load(out / "figures.json")
    assert [n.block_id for n in report.notes] == [chart, table, vignette]
    assert report.images_sent == 3
    assert vignette not in fake.calls[-1].prompt
    script = Script.load(out / "script.json")
    kinds = {s.source_block_ids[0]: s.kind for s in script.segments if s.source_block_ids}
    assert kinds[chart] is SegmentKind.FIGURE and kinds[table] is SegmentKind.TABLE
    assert vignette not in kinds
    assert "figures.json" in result.output
    assert "Abbildungen" in result.output and "dekorativ" in result.output


def test_script_without_visuals_writes_an_empty_figures_json(
    pdf: Path, clean_env: Path, monkeypatch: pytest.MonkeyPatch
):
    book = load_book(pdf, clean_env / "probe")
    fake = FakeLLMClient(
        structured_responses={BookProfile: PROFILE, ScriptDraft: answers_for(book)}
    )
    install_fake(monkeypatch, fake)
    out = clean_env / "ergebnis"

    result = runner.invoke(cli.app, ["script", str(pdf), "--out", str(out)])

    assert result.exit_code == 0, result.output
    report = FigureReport.load(out / "figures.json")
    assert report.notes == [] and report.images_sent == 0
    assert all(not c.kwargs["images"] for c in fake.calls)


def test_script_reports_figure_errors_in_german(clean_env: Path, monkeypatch: pytest.MonkeyPatch):
    pdf = build_nonfiction_demo_pdf(clean_env / "sachbuch-demo.pdf")
    fake = FakeLLMClient(
        structured_responses={
            BookProfile: PROFILE,
            FigureAnalysis: [GeminiInvalidResponseError("kaputt")],
        }
    )
    install_fake(monkeypatch, fake)

    result = runner.invoke(cli.app, ["script", str(pdf), "--out", str(clean_env / "o")])

    assert result.exit_code == 1
    assert "Fehler" in result.output and "Abbildung" in result.output
    assert not (clean_env / "o" / "script.json").exists()


def test_script_on_sample_pdf_sends_no_image_and_writes_empty_figures_json(
    clean_env: Path, monkeypatch: pytest.MonkeyPatch
):
    sample = PROJECT_ROOT / "ebook.pdf"
    if not sample.is_file():
        pytest.skip("ebook.pdf fehlt.")
    # The opening window of the sample book has no figure (whole book: see Task_14).
    book = load_book(sample, clean_env / "probe", max_chars=config.PREVIEW_CHARS)
    fake = FakeLLMClient(
        structured_responses={BookProfile: PROFILE, ScriptDraft: answers_for(book)}
    )
    install_fake(monkeypatch, fake)
    out = clean_env / "ebook"

    result = runner.invoke(
        cli.app, ["script", str(sample), "--out", str(out), "--max-chars", "2500"]
    )

    assert result.exit_code == 0, result.output
    assert [c.kwargs["schema"] for c in fake.calls] == [BookProfile, ScriptDraft]
    assert all(not c.kwargs["images"] for c in fake.calls)
    report = FigureReport.load(out / "figures.json")
    assert report.notes == [] and report.images_sent == 0 and report.skipped_block_ids == []
