"""`interpret_figures(on_failure=…)`: a figure that fails twice is skipped (Task_07 decision)."""

from __future__ import annotations

from pathlib import Path

import pytest

from book2audio.figures import FigureError, build_figure_report, interpret_figures
from book2audio.llm import GeminiInvalidResponseError
from tests.test_figures import CHART, DECORATIVE, PROFILE, TABLE, fake_with, make_book

BROKEN = GeminiInvalidResponseError("kaputt")


def test_failed_figure_is_skipped_and_reported_when_a_handler_is_given(tmp_path: Path):
    book = make_book(tmp_path)
    fake = fake_with(BROKEN, BROKEN, TABLE, DECORATIVE)  # chart fails twice
    failures: list[tuple[str, FigureError]] = []

    notes = interpret_figures(
        book,
        PROFILE,
        client=fake,
        output_dir=tmp_path,
        on_failure=lambda block_id, error: failures.append((block_id, error)),
    )

    assert [n.block_id for n in notes] == ["b0006", "b0007"]
    assert [block_id for block_id, _ in failures] == ["b0003"]
    assert isinstance(failures[0][1], FigureError)
    assert "b0003" in str(failures[0][1])
    assert build_figure_report(book, notes).skipped_block_ids == ["b0003"]


def test_without_handler_the_error_still_aborts(tmp_path: Path):
    book = make_book(tmp_path)
    with pytest.raises(FigureError):
        interpret_figures(
            book, PROFILE, client=fake_with(BROKEN, BROKEN, CHART), output_dir=tmp_path
        )
