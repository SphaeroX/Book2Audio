"""The non-fiction demo document (Task_06) is read as intended: text, chart, table, vignette."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from book2audio.extract import load_book
from book2audio.models import FigureBlock, TableBlock
from tests.conftest import PROJECT_ROOT
from tests.pdf_factory import (
    DEMO_CHART_CAPTION,
    DEMO_HEADINGS,
    DEMO_PARAGRAPHS,
    DEMO_TABLE_CAPTION,
    DEMO_TABLE_ROWS,
    build_nonfiction_demo_pdf,
)


def test_demo_document_has_text_chart_table_and_vignette_in_reading_order(tmp_path: Path):
    pdf = build_nonfiction_demo_pdf(tmp_path / "sachbuch-demo.pdf")

    book = load_book(pdf, tmp_path / "out")

    kinds = [block.type for block in book.blocks]
    assert kinds == [
        "heading",
        "paragraph",
        "paragraph",
        "figure",
        "paragraph",
        "heading",
        "paragraph",
        "table",
        "paragraph",
        "figure",
    ]
    assert [b.text for b in book.blocks if b.type == "heading"] == DEMO_HEADINGS
    assert [b.text for b in book.blocks if b.type == "paragraph"] == DEMO_PARAGRAPHS
    chart, vignette = [b for b in book.blocks if isinstance(b, FigureBlock)]
    assert chart.caption == DEMO_CHART_CAPTION
    assert vignette.caption is None
    (table,) = [b for b in book.blocks if isinstance(b, TableBlock)]
    assert table.cells == DEMO_TABLE_ROWS
    assert table.caption == DEMO_TABLE_CAPTION
    for block in (chart, table, vignette):
        assert block.image_path and (tmp_path / "out" / block.image_path).is_file()
    assert book.body_chars < 2000
    assert not book.truncated
    assert not book.front_matter_skipped


def test_demo_script_writes_the_document_to_the_given_path(tmp_path: Path):
    target = tmp_path / "demo" / "sachbuch-demo.pdf"

    run = subprocess.run(
        [sys.executable, "-m", "tests.make_demo_pdf", str(target)],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )

    assert run.returncode == 0, run.stderr
    assert target.is_file()
    assert target.read_bytes().startswith(b"%PDF-")
    assert str(target) in run.stdout
