"""Tests for the multimodal figure/table stage (fake client, no network)."""

from __future__ import annotations

import json
from pathlib import Path

import pymupdf
import pytest

from book2audio import config
from book2audio.figures import (
    FigureAnalysis,
    FigureError,
    build_figure_report,
    interpret_figures,
    prepare_image,
    script_notes,
)
from book2audio.llm import FakeLLMClient, GeminiInvalidResponseError
from book2audio.models import (
    Book,
    BookProfile,
    FigureBlock,
    FigureCategory,
    FigureNote,
    FigureRelevance,
    FigureReport,
    HeadingBlock,
    ParagraphBlock,
    SegmentKind,
    SourceFormat,
    TableBlock,
)
from book2audio.prompts import load_prompt
from book2audio.rewrite import ScriptDraft, write_audiobook_script
from tests.pdf_factory import bar_chart_png, demo_vignette_png

PROFILE = BookProfile(
    language="de",
    genre="Sachbuch",
    is_nonfiction=True,
    subject="Physik",
    tone="sachlich",
    audience="Laien",
    summary="Wärmelehre für Einsteiger.",
)

BEFORE = "Ein heißer Tee kühlt in der Küche ab. Abbildung 1 zeigt den Verlauf der Temperatur."
AFTER = "Das nennt man das newtonsche Abkühlungsgesetz, es gilt für jeden warmen Körper."
TABLE_CELLS = [["Stoff", "Leitfähigkeit"], ["Kupfer", "400"], ["Luft", "0,025"]]

CHART = {
    "category": "diagram",
    "relevance": "high",
    "key_message": "Der Tee kühlt erst schnell und dann immer langsamer ab.",
    "explanation": (
        "Das Liniendiagramm zeigt, wie ein Tee in einer Stunde abkühlt: anfangs schnell, dann "
        "immer langsamer. Er startet bei neunzig Grad und nähert sich den zwanzig Grad des "
        "Zimmers."
    ),
}
TABLE = {
    "category": "table",
    "relevance": "high",
    "key_message": "Kupfer leitet Wärme am besten, Luft am schlechtesten.",
    "explanation": (
        "Die Tabelle vergleicht, wie gut Stoffe Wärme leiten. Spitzenreiter ist Kupfer mit "
        "vierhundert, Schlusslicht die Luft mit nur null Komma null zwei fünf."
    ),
}
DECORATIVE = {
    "category": "decorative",
    "relevance": "none",
    "key_message": "",
    "explanation": "",
}


def write_png(path: Path, data: bytes) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path.name


def solid_png(width: int, height: int) -> bytes:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, width, height), False)
    pix.clear_with(200)
    return pix.tobytes("png")


def make_book(out: Path, *, table_image: bool = True) -> Book:
    images = out / "images"
    write_png(images / "b0003.png", bar_chart_png())
    write_png(images / "b0006.png", solid_png(300, 120))
    write_png(images / "b0007.png", demo_vignette_png())
    return Book(
        title="Kleine Wärmelehre",
        author="Erika Mustermann",
        source_format=SourceFormat.PDF,
        source_name="waerme.pdf",
        total_chars=500,
        blocks=[
            HeadingBlock(id="b0001", text="Wie Wärme wandert", level=1),
            ParagraphBlock(id="b0002", text=BEFORE),
            FigureBlock(
                id="b0003",
                image_path="images/b0003.png",
                caption="Abbildung 1: Abkühlung einer Tasse Tee",
            ),
            ParagraphBlock(id="b0004", text=AFTER),
            ParagraphBlock(id="b0005", text="Wie gut ein Stoff Wärme leitet, zeigt Tabelle 1."),
            TableBlock(
                id="b0006",
                cells=TABLE_CELLS,
                image_path="images/b0006.png" if table_image else None,
                caption="Tabelle 1: Wärmeleitfähigkeit",
            ),
            FigureBlock(id="b0007", image_path="images/b0007.png"),
        ],
    )


def fake_with(*answers) -> FakeLLMClient:
    return FakeLLMClient(structured_responses={FigureAnalysis: list(answers)})


# --- interpret_figures --------------------------------------------------------------------


def test_each_visual_is_interpreted_with_image_caption_context_and_vision_model(tmp_path: Path):
    book = make_book(tmp_path)
    fake = fake_with(CHART, TABLE, DECORATIVE)

    notes = interpret_figures(book, PROFILE, client=fake, output_dir=tmp_path)

    assert [n.block_id for n in notes] == ["b0003", "b0006", "b0007"]
    assert [n.block_type for n in notes] == ["figure", "table", "figure"]
    assert len(fake.calls) == 3
    chart_call = fake.calls[0]
    assert chart_call.kwargs["model"] == config.MODEL_VISION
    assert chart_call.kwargs["schema"] is FigureAnalysis
    assert len(chart_call.kwargs["images"]) == 1
    assert chart_call.kwargs["images"][0].mime_type == "image/png"
    assert "Abbildung 1: Abkühlung einer Tasse Tee" in chart_call.prompt
    assert BEFORE in chart_call.prompt and AFTER in chart_call.prompt
    assert "Wie Wärme wandert" in chart_call.prompt  # section heading
    assert PROFILE.genre in chart_call.prompt and "de" in chart_call.prompt
    assert "{{" not in chart_call.prompt
    assert chart_call.kwargs["system_instruction"] == load_prompt("figures_system")


def test_table_prompt_carries_cells_and_rendered_image(tmp_path: Path):
    book = make_book(tmp_path)
    fake = fake_with(CHART, TABLE, DECORATIVE)

    notes = interpret_figures(book, PROFILE, client=fake, output_dir=tmp_path)

    table_call = fake.calls[1]
    for cell in ("Kupfer", "400", "Luft", "0,025", "Leitfähigkeit"):
        assert cell in table_call.prompt
    assert len(table_call.kwargs["images"]) == 1
    assert notes[1].image_sent is True


def test_table_without_image_is_explained_from_its_cells_without_sending_an_image(
    tmp_path: Path,
):
    book = make_book(tmp_path, table_image=False)
    fake = fake_with(CHART, TABLE, DECORATIVE)

    notes = interpret_figures(book, PROFILE, client=fake, output_dir=tmp_path)

    table_call = fake.calls[1]
    assert table_call.kwargs["images"] == []
    assert "Kupfer" in table_call.prompt
    assert notes[1].image_sent is False
    assert notes[1].image_size is None
    assert notes[1].explanation == TABLE["explanation"]


def test_figure_without_image_and_table_without_cells_are_skipped(tmp_path: Path):
    book = Book(
        title="T",
        source_format=SourceFormat.EPUB,
        source_name="t.epub",
        total_chars=10,
        blocks=[
            ParagraphBlock(id="b0001", text="Text."),
            FigureBlock(id="b0002", image_path=None),
            TableBlock(id="b0003", cells=[]),
            FigureBlock(id="b0004", image_path="images/fehlt.png"),
        ],
    )
    fake = fake_with(CHART)

    notes = interpret_figures(book, PROFILE, client=fake, output_dir=tmp_path)

    assert notes == []
    assert fake.calls == []


def test_book_without_visuals_makes_no_call(tmp_path: Path):
    book = Book(
        title="T",
        source_format=SourceFormat.PDF,
        source_name="t.pdf",
        total_chars=10,
        blocks=[ParagraphBlock(id="b0001", text="Nur Text.")],
    )
    fake = FakeLLMClient()

    assert interpret_figures(book, PROFILE, client=fake, output_dir=tmp_path) == []
    assert fake.calls == []


def test_decorative_images_are_recognised_and_left_out_of_script_notes(tmp_path: Path):
    book = make_book(tmp_path)
    notes = interpret_figures(
        book, PROFILE, client=fake_with(CHART, TABLE, DECORATIVE), output_dir=tmp_path
    )

    vignette = notes[2]
    assert vignette.category is FigureCategory.DECORATIVE
    assert vignette.is_relevant is False
    assert vignette.explanation == ""
    assert set(script_notes(notes)) == {"b0003", "b0006"}


def test_irrelevant_but_not_decorative_figures_are_left_out_too():
    note = FigureNote(
        block_id="b0001",
        block_type="figure",
        category=FigureCategory.PHOTO,
        relevance=FigureRelevance.NONE,
        key_message="Ein Porträt.",
        explanation="Ein Foto.",
    )

    assert note.is_relevant is False
    assert script_notes([note]) == {}


def test_number_of_images_sent_never_exceeds_the_cap(tmp_path: Path):
    blocks: list = [ParagraphBlock(id="b0001", text="Einleitung mit vielen Bildern.")]
    for index in range(2, 8):
        name = write_png(tmp_path / "images" / f"b{index:04d}.png", solid_png(100, 80))
        blocks.append(FigureBlock(id=f"b{index:04d}", image_path=f"images/{name}"))
    book = Book(
        title="Viele Bilder",
        source_format=SourceFormat.PDF,
        source_name="bilder.pdf",
        total_chars=40,
        blocks=blocks,
    )
    fake = fake_with(CHART)

    notes = interpret_figures(book, PROFILE, client=fake, output_dir=tmp_path)

    sent = sum(len(call.kwargs["images"]) for call in fake.calls)
    assert sent == config.MAX_VISUALS == 4
    assert [n.block_id for n in notes] == ["b0002", "b0003", "b0004", "b0005"]
    report = build_figure_report(book, notes)
    assert report.images_sent == 4
    assert report.skipped_block_ids == ["b0006", "b0007"]

    fake_two = fake_with(CHART)
    interpret_figures(book, PROFILE, client=fake_two, output_dir=tmp_path, max_visuals=2)
    assert sum(len(call.kwargs["images"]) for call in fake_two.calls) == 2


def test_large_images_are_downscaled_before_sending(tmp_path: Path):
    write_png(tmp_path / "images" / "b0002.png", solid_png(2000, 1200))
    book = Book(
        title="Großes Bild",
        source_format=SourceFormat.PDF,
        source_name="gross.pdf",
        total_chars=10,
        blocks=[
            ParagraphBlock(id="b0001", text="Text."),
            FigureBlock(id="b0002", image_path="images/b0002.png"),
        ],
    )
    fake = fake_with(CHART)

    (note,) = interpret_figures(book, PROFILE, client=fake, output_dir=tmp_path)

    sent = pymupdf.Pixmap(fake.calls[0].kwargs["images"][0].data)
    assert max(sent.width, sent.height) == config.MAX_IMAGE_EDGE_PX
    assert sent.width / sent.height == pytest.approx(2000 / 1200, rel=0.01)
    assert note.image_size == (sent.width, sent.height)


def test_small_images_keep_their_size_and_jpeg_stays_jpeg(tmp_path: Path):
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 300, 200), False)
    pix.clear_with(90)
    jpeg = tmp_path / "foto.jpeg"
    jpeg.write_bytes(pix.tobytes("jpeg"))
    png = tmp_path / "klein.png"
    png.write_bytes(solid_png(300, 200))

    prepared_png = prepare_image(png)
    prepared_jpeg = prepare_image(jpeg)

    assert (prepared_png.width, prepared_png.height) == (300, 200)
    assert prepared_png.image.mime_type == "image/png"
    assert prepared_png.image.data == png.read_bytes()
    assert prepared_jpeg.image.mime_type == "image/jpeg"


def test_images_with_alpha_or_cmyk_are_converted_to_rgb(tmp_path: Path):
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 1600, 400), True)
    pix.clear_with(120)
    path = tmp_path / "transparent.png"
    path.write_bytes(pix.tobytes("png"))

    prepared = prepare_image(path)

    sent = pymupdf.Pixmap(prepared.image.data)
    assert (sent.width, sent.height) == (config.MAX_IMAGE_EDGE_PX, 192)
    assert sent.alpha == 0


def test_explanation_that_presupposes_seeing_is_retried_once_with_reason(tmp_path: Path):
    seeing = {**CHART, "explanation": "Wie Sie sehen, fällt die Kurve steil ab."}
    book = make_book(tmp_path)
    fake = fake_with(seeing, CHART, TABLE, DECORATIVE)

    notes = interpret_figures(book, PROFILE, client=fake, output_dir=tmp_path)

    assert notes[0].explanation == CHART["explanation"]
    assert len(fake.calls) == 4
    assert "sehen" in fake.calls[1].prompt
    assert fake.calls[1].kwargs["images"] == fake.calls[0].kwargs["images"]


@pytest.mark.parametrize(
    ("bad", "reason"),
    [
        ({**CHART, "explanation": ""}, "Erklärung"),
        ({**CHART, "explanation": "Die Kurve **fällt** steil ab."}, "Markdown"),
        ({**CHART, "explanation": "Die Kurve fällt (steil) ab."}, "Klammer"),
        ({**CHART, "explanation": "Im Bild sieht man eine fallende Kurve."}, "Bild"),
        ({**CHART, "explanation": "Lang. " * 400}, "lang"),
    ],
)
def test_invalid_explanations_are_retried_with_reason(tmp_path: Path, bad: dict, reason: str):
    book = make_book(tmp_path)
    fake = fake_with(bad, CHART, TABLE, DECORATIVE)

    interpret_figures(book, PROFILE, client=fake, output_dir=tmp_path)

    assert reason in fake.calls[1].prompt


def test_two_invalid_answers_raise_figure_error(tmp_path: Path):
    book = make_book(tmp_path)
    fake = fake_with(GeminiInvalidResponseError("kaputt"))

    with pytest.raises(FigureError, match="Abbildung"):
        interpret_figures(book, PROFILE, client=fake, output_dir=tmp_path)
    assert len(fake.calls) == 2


def test_system_prompt_states_the_didactic_rules():
    rules = load_prompt("figures_system")

    for phrase in (
        "Kernaussage",
        "Aufbau",
        "Vergleich",
        "zellenweise",
        "wie Sie sehen",
        "dekorativ",
        "erfinde",
    ):
        assert phrase in rules


# --- report and integration into the script -----------------------------------------------


def test_report_lists_notes_images_sent_and_round_trips_as_json(tmp_path: Path):
    book = make_book(tmp_path)
    notes = interpret_figures(
        book, PROFILE, client=fake_with(CHART, TABLE, DECORATIVE), output_dir=tmp_path
    )

    report = build_figure_report(book, notes)
    report.save(tmp_path / "figures.json")
    loaded = FigureReport.load(tmp_path / "figures.json")

    assert loaded == report
    assert loaded.images_sent == 3
    assert loaded.max_visuals == config.MAX_VISUALS
    assert loaded.skipped_block_ids == []
    data = json.loads((tmp_path / "figures.json").read_text(encoding="utf-8"))
    assert data["notes"][0]["category"] == "diagram"
    assert "Kupfer" in (tmp_path / "figures.json").read_text(encoding="utf-8")


def answer_with_visuals(book: Book, notes: dict[str, FigureNote]) -> dict:
    segments = [{"kind": "announcement", "text": "Kleine Wärmelehre.", "source_block_ids": []}]
    for block in book.blocks:
        if block.type == "heading":
            segments.append(
                {"kind": "transition", "text": block.text, "source_block_ids": [block.id]}
            )
        elif block.type == "paragraph":
            segments.append(
                {"kind": "narration", "text": block.text, "source_block_ids": [block.id]}
            )
        elif block.id in notes:
            text = "Im Buch folgt hier eine Darstellung. " + notes[block.id].explanation
            segments.append({"kind": block.type, "text": text, "source_block_ids": [block.id]})
    return {"segments": segments}


def test_relevant_explanations_land_at_the_position_of_their_block_decorative_ones_nowhere(
    tmp_path: Path,
):
    book = make_book(tmp_path)
    notes = interpret_figures(
        book, PROFILE, client=fake_with(CHART, TABLE, DECORATIVE), output_dir=tmp_path
    )
    relevant = script_notes(notes)
    fake = FakeLLMClient(structured_responses={ScriptDraft: answer_with_visuals(book, relevant)})

    script = write_audiobook_script(book, PROFILE, relevant, client=fake)

    prompt = fake.calls[0].prompt
    assert prompt.index("[b0002]") < prompt.index("[b0003]") < prompt.index("[b0004]")
    assert prompt.index("[b0005]") < prompt.index("[b0006]")
    assert "[b0007]" not in prompt
    assert CHART["key_message"] in prompt
    kinds = [(s.kind, s.source_block_ids) for s in script.segments]
    assert kinds[2:4] == [(SegmentKind.NARRATION, ["b0002"]), (SegmentKind.FIGURE, ["b0003"])]
    assert kinds[4] == (SegmentKind.NARRATION, ["b0004"])
    assert kinds[6] == (SegmentKind.TABLE, ["b0006"])
    assert all("b0007" not in s.source_block_ids for s in script.segments)
    assert len(script.segments) == 7


def test_rewrite_rules_explain_how_to_lead_into_a_figure():
    rules = load_prompt("rewrite_system")

    assert "Überleitung" in rules
    assert "figure" in rules and "table" in rules


# --- sample book: no figures in the window ------------------------------------------------


def test_sample_pdf_window_sends_no_image_and_yields_an_empty_report(tmp_path: Path):
    from book2audio.extract import load_book
    from tests.conftest import PROJECT_ROOT

    sample = PROJECT_ROOT / "ebook.pdf"
    if not sample.is_file():
        pytest.skip("ebook.pdf fehlt.")
    book = load_book(sample, tmp_path, max_chars=config.PREVIEW_CHARS)  # the opening window
    fake = FakeLLMClient()

    notes = interpret_figures(book, PROFILE, client=fake, output_dir=tmp_path)

    assert notes == []
    assert fake.calls == []
    report = build_figure_report(book, notes)
    assert report.notes == [] and report.images_sent == 0
