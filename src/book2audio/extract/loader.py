"""Single entry point for reading e-books: format detection, extraction, limit, images."""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from pathlib import Path

from book2audio.extract.base import Extraction
from book2audio.extract.epub import extract_epub
from book2audio.extract.errors import (
    CorruptFileError,
    SourceNotFoundError,
    UnsupportedFormatError,
)
from book2audio.extract.frontmatter import (
    MAX_FRONT_MATTER_CHARS,
    find_main_text_start,
    skip_front_matter,
)
from book2audio.extract.limit import limit_book
from book2audio.extract.mobi import extract_mobi
from book2audio.extract.pdf import extract_pdf
from book2audio.models import Book, FigureBlock, SourceFormat, TableBlock

logger = logging.getLogger(__name__)

IMAGES_DIRNAME = "images"
_IMAGE_FILE = re.compile(r"^b\d+\.(png|jpe?g)$")

Extractor = Callable[..., Extraction]

EXTRACTORS: dict[SourceFormat, Extractor] = {
    SourceFormat.PDF: extract_pdf,
    SourceFormat.EPUB: extract_epub,
    SourceFormat.MOBI: extract_mobi,
}

_EXTENSIONS = {".pdf": SourceFormat.PDF, ".epub": SourceFormat.EPUB, ".mobi": SourceFormat.MOBI}


def _sniff(head: bytes) -> SourceFormat | None:
    if b"%PDF-" in head[:1024]:
        return SourceFormat.PDF
    if head.startswith(b"PK\x03\x04") and b"application/epub+zip" in head[:100]:
        return SourceFormat.EPUB
    if head[60:68] in (b"BOOKMOBI", b"TEXtREAd"):
        return SourceFormat.MOBI
    return None


def detect_format(path: Path) -> SourceFormat:
    """Determine the format from the file signature, falling back to the extension.

    A file whose extension promises a format but whose signature does not match raises
    CorruptFileError; anything else unknown raises UnsupportedFormatError.
    """
    path = Path(path)
    if not path.is_file():
        raise SourceNotFoundError(path.name)
    with path.open("rb") as handle:
        head = handle.read(1024)
    sniffed = _sniff(head)
    if sniffed is not None:
        return sniffed
    by_extension = _EXTENSIONS.get(path.suffix.lower())
    if by_extension is not None:
        raise CorruptFileError(path.name, by_extension.name)
    raise UnsupportedFormatError(path.name)


def load_book(path: Path, output_dir: Path, *, max_chars: int | None = None) -> Book:
    """Read an e-book, skip its front matter, optionally limit it, write images.

    The main text start is detected locally (`find_main_text_start`); the blocks before it
    (title page, blurb, about the author, contents, imprint …) are dropped. Without
    `max_chars` the whole remaining book is kept (Task_14); with it, `limit_book` keeps the
    first `max_chars` characters of body text and at most `MAX_VISUALS` figures/tables.
    Images of kept figures/tables go to `output_dir/images/<block id>.<ext>`; their
    `image_path` is relative to `output_dir`. Writing book.json is up to the caller.
    """
    path = Path(path)
    source_format = detect_format(path)
    extractor = EXTRACTORS.get(source_format)
    if extractor is None:
        raise UnsupportedFormatError(
            path.name, f"Das Format {source_format.name} wird noch nicht unterstützt."
        )
    # Details (tables, drawings) are needed up to the end of the limited window, which can
    # lie behind at most MAX_FRONT_MATTER_CHARS of skipped front matter; whole books need
    # them everywhere.
    detail_chars = None if max_chars is None else max_chars + MAX_FRONT_MATTER_CHARS
    with extractor(path, detail_chars=detail_chars) as extraction:
        start = find_main_text_start(extraction.book, extraction.outline)
        book = skip_front_matter(extraction.book, start)
        if max_chars is not None:
            book = limit_book(book, max_chars)
        book = _write_images(book, extraction, Path(output_dir))
    logger.info(
        "%s: %d von %d Zeichen, %d Blöcke, Beginn: %s",
        path.name,
        book.body_chars,
        book.total_chars,
        len(book.blocks),
        book.main_text_start or "Dokumentanfang",
    )
    return book


def _write_images(book: Book, extraction: Extraction, output_dir: Path) -> Book:
    image_dir = output_dir / IMAGES_DIRNAME
    if image_dir.is_dir():
        for stale in image_dir.iterdir():
            if stale.is_file() and _IMAGE_FILE.match(stale.name):
                stale.unlink()

    blocks = []
    for block in book.blocks:
        loader = extraction.assets.get(block.id)
        if isinstance(block, FigureBlock | TableBlock) and loader is not None:
            image = loader()
            image_dir.mkdir(parents=True, exist_ok=True)
            name = f"{block.id}.{image.extension}"
            (image_dir / name).write_bytes(image.data)
            block = block.model_copy(update={"image_path": f"{IMAGES_DIRNAME}/{name}"})
        blocks.append(block)
    return book.model_copy(update={"blocks": blocks})
