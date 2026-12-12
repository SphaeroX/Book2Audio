"""Upload checks and storage of the web API (`book2audio.web.uploads`, Task_10)."""

from __future__ import annotations

import io
from pathlib import Path

import pytest

from book2audio.config import MAX_SOURCE_CHARS, MAX_UPLOAD_BYTES
from book2audio.web.uploads import (
    UnreadableBookError,
    UnsupportedUploadError,
    UploadStore,
    UploadTooLargeError,
    safe_stem,
)
from tests.epub_factory import build_sample_epub
from tests.mobi_factory import build_sample_mobi
from tests.pdf_factory import build_sample_pdf, build_text_pdf
from tests.test_fake_defaults import LONG_PARAGRAPHS


@pytest.fixture
def store(tmp_path: Path) -> UploadStore:
    return UploadStore(tmp_path / "uploads")


def test_upload_limit_is_50_mb():
    assert MAX_UPLOAD_BYTES == 50 * 1024 * 1024


@pytest.mark.parametrize(
    ("name", "stem"),
    [
        ("Mein Buch.pdf", "Mein Buch"),
        ("../../etc/passwd.pdf", "passwd"),
        ("..\\..\\Windows\\evil.epub", "evil"),
        ("C:\\temp\\a:b*c?.mobi", "a-b-c"),
        (".pdf", "buch"),
        ("....pdf", "buch"),
        ("x" * 300 + ".pdf", "x" * 80),
    ],
)
def test_safe_stem_never_yields_a_path(name: str, stem: str):
    assert safe_stem(name) == stem


def test_pdf_upload_is_stored_and_inspected(store: UploadStore, tmp_path: Path):
    pdf = build_text_pdf(tmp_path / "w.pdf", LONG_PARAGRAPHS, title="Kleine Wärmelehre")

    upload = store.save(io.BytesIO(pdf.read_bytes()), "../Kleine Wärmelehre.pdf")

    assert len(upload.id) == 32
    assert upload.path.parent == store.root / upload.id
    assert upload.path.name == "Kleine Wärmelehre.pdf"
    assert upload.file_name == "Kleine Wärmelehre.pdf"
    assert upload.format == "pdf"
    assert upload.bytes == pdf.stat().st_size
    assert upload.book.title == "Kleine Wärmelehre"
    assert upload.book.max_source_chars == MAX_SOURCE_CHARS
    assert 0 < upload.book.body_chars <= MAX_SOURCE_CHARS
    assert upload.book.total_chars >= upload.book.body_chars
    assert store.get(upload.id) is upload


def test_long_book_reports_truncation(store: UploadStore, tmp_path: Path):
    pdf = build_text_pdf(tmp_path / "lang.pdf", LONG_PARAGRAPHS * 12)

    upload = store.save(io.BytesIO(pdf.read_bytes()), "lang.pdf")

    assert upload.book.truncated is True
    assert upload.book.body_chars <= MAX_SOURCE_CHARS < upload.book.total_chars


def test_figures_are_counted(store: UploadStore, tmp_path: Path):
    pdf = build_sample_pdf(tmp_path / "sample.pdf")

    upload = store.save(io.BytesIO(pdf.read_bytes()), "sample.pdf")

    assert upload.book.figures >= 1


@pytest.mark.parametrize("builder", [build_sample_epub, build_sample_mobi])
def test_epub_and_mobi_are_accepted(store: UploadStore, tmp_path: Path, builder):
    path = builder(tmp_path / ("book.epub" if builder is build_sample_epub else "book.mobi"))

    upload = store.save(io.BytesIO(path.read_bytes()), path.name)

    assert upload.format == path.suffix[1:]
    assert upload.book.body_chars > 0


@pytest.mark.parametrize("name", ["notes.docx", "book.txt", "README", None, ""])
def test_unsupported_extension_is_rejected_with_415(store: UploadStore, name: str | None):
    with pytest.raises(UnsupportedUploadError) as info:
        store.save(io.BytesIO(b"%PDF-1.7 whatever"), name)

    assert info.value.status_code == 415
    assert "PDF, EPUB oder MOBI" in str(info.value)
    assert list(store.root.glob("*")) == []


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("fake.pdf", b"Das ist nur Text, keine PDF-Datei."),
        ("fake.epub", b"%PDF-1.7 eigentlich ein PDF"),
        ("fake.mobi", b"PK\x03\x04" + b"\0" * 100),
    ],
)
def test_content_must_match_the_extension(store: UploadStore, name: str, content: bytes):
    with pytest.raises(UnsupportedUploadError, match="passt nicht"):
        store.save(io.BytesIO(content), name)

    assert list(store.root.glob("*")) == []


def test_too_large_upload_is_rejected_with_413(tmp_path: Path):
    store = UploadStore(tmp_path / "uploads", max_bytes=1000)

    with pytest.raises(UploadTooLargeError) as info:
        store.save(io.BytesIO(b"%PDF-1.7\n" + b"0" * 2000), "gross.pdf")

    assert info.value.status_code == 413
    assert "MB" in str(info.value)
    assert list(store.root.glob("*")) == []


def test_unreadable_book_is_rejected_with_422(store: UploadStore):
    with pytest.raises(UnreadableBookError) as info:
        store.save(io.BytesIO(b"%PDF-1.7\nkaputt"), "kaputt.pdf")

    assert info.value.status_code == 422
    assert str(info.value)  # German message of the extraction error
    assert list(store.root.glob("*")) == []


def test_unknown_or_malformed_ids_are_not_found(store: UploadStore):
    for upload_id in ("0" * 32, "../../etc", "abc"):
        with pytest.raises(KeyError):
            store.get(upload_id)


def test_delete_removes_the_folder(store: UploadStore, tmp_path: Path):
    pdf = build_text_pdf(tmp_path / "w.pdf", LONG_PARAGRAPHS)
    upload = store.save(io.BytesIO(pdf.read_bytes()), "w.pdf")

    store.delete(upload.id)

    assert not (store.root / upload.id).exists()
    with pytest.raises(KeyError):
        store.get(upload.id)


def test_purge_removes_only_id_shaped_leftovers(tmp_path: Path):
    root = tmp_path / "uploads"
    (root / ("a" * 32)).mkdir(parents=True)
    (root / "eigene-dateien").mkdir()

    UploadStore(root).purge_leftovers()

    assert not (root / ("a" * 32)).exists()
    assert (root / "eigene-dateien").exists()
