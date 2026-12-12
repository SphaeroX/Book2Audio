"""load_book skips front matter before applying the optional max_chars limit."""

from __future__ import annotations

import socket
import textwrap
from pathlib import Path

import pymupdf
import pytest

from book2audio import config
from book2audio.extract import load_book
from book2audio.extract.frontmatter import MAX_FRONT_MATTER_CHARS
from book2audio.extract.pdf import extract_pdf
from tests.epub_factory import Doc, build_epub, build_epub_with_front_matter, chapter_text
from tests.pdf_factory import BODY_SIZE, LEFT, PAGE_HEIGHT, PAGE_WIDTH, PITCH


def _page(doc: pymupdf.Document, heading: str | None, paragraphs: list[str]) -> None:
    page = doc.new_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
    y = 100.0
    if heading:
        page.insert_text((LEFT, y), heading, fontsize=20, fontname="hebo")
        y += 40
    for paragraph in paragraphs:
        for i, line in enumerate(textwrap.wrap(paragraph, width=80)):
            if y > PAGE_HEIGHT - 72:
                page = doc.new_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
                y = 72.0
            page.insert_text((LEFT + (18 if i == 0 else 0), y), line, fontsize=BODY_SIZE)
            y += PITCH
        y += 4


def build_pdf_with_front_matter(path: Path, *, outline: bool) -> Path:
    doc = pymupdf.open()
    _page(doc, "Testbuch der Wärmelehre", ["Erika Mustermann"])
    _page(doc, "Über dieses Buch", [chapter_text("das Buch", 8)])
    _page(doc, "Inhalt", ["Kapitel 1", "Kapitel 2"])
    _page(doc, "Impressum", ["(c) 2026 Verlag", "ISBN 978-3-00-000000-0"])
    _page(doc, "Kapitel 1", [chapter_text(f"Wärme {i}", 8) for i in range(6)])
    _page(doc, "Kapitel 2", [chapter_text("Licht", 8)])
    if outline:
        titles = ["[Titel]", "[Über dieses Buch]", "[Inhalt]", "[Impressum]"]
        toc = [[1, title, n + 1] for n, title in enumerate(titles)]
        doc.set_toc([*toc, [1, "Kapitel 1", 5], [1, "Kapitel 2", doc.page_count]])
    doc.set_metadata({"title": "Testbuch der Wärmelehre", "author": "Erika Mustermann"})
    doc.save(path)
    doc.close()
    return path


@pytest.mark.parametrize("outline", [True, False])
def test_pdf_front_matter_is_skipped_with_and_without_bookmarks(tmp_path: Path, outline: bool):
    path = build_pdf_with_front_matter(tmp_path / "f.pdf", outline=outline)

    book = load_book(path, tmp_path / "out")

    assert book.main_text_start == "Kapitel 1"
    assert book.body_text().startswith("Kapitel 1\n\nSatz 0 über Wärme 0")
    assert "Über dieses Buch" not in book.body_text()
    assert "ISBN" not in book.body_text()
    assert book.front_matter_chars > 500


def test_pdf_bookmarks_become_the_outline(tmp_path: Path):
    path = build_pdf_with_front_matter(tmp_path / "f.pdf", outline=True)

    with extract_pdf(path) as extraction:
        blocks = {b.id: b for b in extraction.book.blocks}
        outline = extraction.outline

    assert [e.title for e in outline][-2:] == ["Kapitel 1", "Kapitel 2"]
    assert [blocks[e.block_id].text for e in outline][-2:] == ["Kapitel 1", "Kapitel 2"]
    assert blocks[outline[1].block_id].text == "Über dieses Buch"


def test_limit_counts_from_the_main_text_start(tmp_path: Path):
    path = build_epub_with_front_matter(tmp_path / "f.epub", chapter_sentences=80)

    book = load_book(path, tmp_path / "out", max_chars=config.PREVIEW_CHARS)

    assert book.front_matter_skipped is True
    assert book.truncated is True
    assert config.PREVIEW_CHARS - 100 < book.body_chars <= config.PREVIEW_CHARS
    assert book.char_limit == config.PREVIEW_CHARS
    assert book.total_chars > book.front_matter_chars + book.body_chars


def test_book_without_front_matter_keeps_its_start(tmp_path: Path):
    path = build_epub(
        tmp_path / "plain.epub",
        [Doc("k1.xhtml", f"<h1>Kapitel 1</h1><p>{chapter_text('Wärme', 20)}</p>")],
    )

    book = load_book(path, tmp_path / "out")

    assert book.front_matter_skipped is False
    assert book.main_text_start is None
    assert book.body_text().startswith("Kapitel 1")


def test_extractors_look_for_details_beyond_the_front_matter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    from book2audio.extract import loader

    seen: dict[str, int | None] = {}
    original = loader.EXTRACTORS[loader.SourceFormat.PDF]

    def spy(path: Path, *, detail_chars: int | None = None):  # noqa: ANN202
        seen["detail_chars"] = detail_chars
        return original(path, detail_chars=detail_chars)

    monkeypatch.setitem(loader.EXTRACTORS, loader.SourceFormat.PDF, spy)
    pdf = build_pdf_with_front_matter(tmp_path / "f.pdf", outline=False)
    load_book(pdf, tmp_path / "o", max_chars=config.PREVIEW_CHARS)
    assert seen["detail_chars"] == config.PREVIEW_CHARS + MAX_FRONT_MATTER_CHARS

    load_book(pdf, tmp_path / "o2")  # whole book: details everywhere
    assert seen["detail_chars"] is None


def test_front_matter_detection_makes_no_network_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    calls: list[object] = []

    def record(self: socket.socket, address: object) -> None:
        calls.append(address)
        raise RuntimeError("kein Netz")

    monkeypatch.setattr(socket.socket, "connect", record)
    monkeypatch.setattr(socket, "create_connection", lambda *a, **k: calls.append(a))

    load_book(build_epub_with_front_matter(tmp_path / "f.epub"), tmp_path / "o1")
    load_book(build_pdf_with_front_matter(tmp_path / "f.pdf", outline=True), tmp_path / "o2")

    assert calls == []
