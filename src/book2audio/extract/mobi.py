"""MOBI extraction: unpack with the `mobi` package (KindleUnpack), reuse the HTML path.

* The Palm database and MOBI header are read here first (small, dependency-free): that
  gives title, author and language and detects DRM (`EncryptedFileError`) and truncated
  files (`CorruptFileError`) before anything is unpacked.
* `mobi.kindleunpack.unpackBook` unpacks into a private temporary directory, which is
  removed again before this function returns (everything needed is read into memory).
  KF8 books (`mobi8/*.epub`) go through the EPUB reader, Mobipocket 6 books
  (`mobi7/book.html` + `toc.ncx`) through the shared HTML path of the EPUB extractor.
* If unpacking fails, PyMuPDF's MOBI reader is the fallback (text only, no images,
  no outline; metadata from the header).
"""

from __future__ import annotations

import contextlib
import io
import logging
import posixpath
import struct
import tempfile
import warnings
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf
from loguru import logger as _loguru

from book2audio.extract.base import Extraction, ImageLoader
from book2audio.extract.epub import (
    BookMeta,
    HtmlSection,
    build_html_book,
    decode_markup,
    image_loader,
    ncx_targets,
    normalize_language,
    read_epub_archive,
    read_opf_metadata,
)
from book2audio.extract.errors import CorruptFileError, EncryptedFileError, NoTextError
from book2audio.extract.html import clean_text, parse_html
from book2audio.models import Book, ParagraphBlock, SourceFormat, SourceLocation

logger = logging.getLogger(__name__)
_loguru.disable("mobi")  # KindleUnpack logs via loguru; keep the console quiet

TEMP_PREFIX = "book2audio-mobi-"
_PDB_HEADER = 78
_EXTH_AUTHOR, _EXTH_TITLE, _EXTH_LANGUAGE = 100, 503, 524
_CODECS = {1252: "cp1252", 65001: "utf-8"}


@dataclass
class _Unpacked:
    epub: bytes | None = None
    files: dict[str, bytes] = field(default_factory=dict)  # mobi7/… relative paths


def read_mobi_header(data: bytes, name: str) -> BookMeta:
    """Metadata from the Palm/MOBI/EXTH headers; raises on DRM or a truncated file."""
    try:
        return _read_header(data, name)
    except (CorruptFileError, EncryptedFileError):
        raise
    except (struct.error, IndexError, ValueError) as exc:
        raise CorruptFileError(name, "MOBI") from exc


def _read_header(data: bytes, name: str) -> BookMeta:
    corrupt = CorruptFileError(name, "MOBI")
    if len(data) < _PDB_HEADER + 8:
        raise corrupt
    (count,) = struct.unpack_from(">H", data, 76)
    if count < 2 or _PDB_HEADER + 8 * count > len(data):
        raise corrupt
    offsets = [struct.unpack_from(">I", data, _PDB_HEADER + 8 * i)[0] for i in range(count)]
    if any(b <= a for a, b in zip(offsets, offsets[1:], strict=False)) or offsets[-1] >= len(data):
        raise corrupt  # records missing: the file was cut off
    record0 = data[offsets[0] : offsets[1]]
    if len(record0) < 16:
        raise corrupt
    text_records, encryption = struct.unpack_from(">H", record0, 8)[0], record0[12:14]
    if text_records + 1 > count:
        raise corrupt
    palm_name = data[:32].split(b"\0", 1)[0].decode("latin-1").strip()
    if data[60:68] == b"TEXtREAd":
        if encryption != b"\0\0":
            raise EncryptedFileError(name)
        return BookMeta(title=palm_name or None)
    if record0[16:20] != b"MOBI":
        raise corrupt
    if encryption != b"\0\0":
        raise EncryptedFileError(name)

    header_length, _, codepage = struct.unpack_from(">III", record0, 20)
    codec = _CODECS.get(codepage, "cp1252")
    name_offset, name_length = struct.unpack_from(">II", record0, 0x54)
    title = record0[name_offset : name_offset + name_length].decode(codec, errors="replace")
    authors: list[str] = []
    updated_title = language = None
    (exth_flags,) = struct.unpack_from(">I", record0, 0x80)
    start = 16 + header_length
    if exth_flags & 0x40 and record0[start : start + 4] == b"EXTH":
        (records,) = struct.unpack_from(">I", record0, start + 8)
        position = start + 12
        for _ in range(records):
            kind, size = struct.unpack_from(">II", record0, position)
            value = record0[position + 8 : position + size].decode(codec, errors="replace")
            if kind == _EXTH_AUTHOR and value.strip():
                authors.append(value.strip())
            elif kind == _EXTH_TITLE and value.strip():
                updated_title = value.strip()
            elif kind == _EXTH_LANGUAGE and value.strip():
                language = value.strip()
            position += max(size, 8)
    return BookMeta(
        title=updated_title or title.strip() or palm_name or None,
        author=", ".join(dict.fromkeys(authors)) or None,
        language=normalize_language(language),
    )


def _unpack_book(source: str, target: str) -> None:
    with warnings.catch_warnings():  # `mobi` imports imghdr (backport on Python 3.13)
        warnings.simplefilter("ignore", DeprecationWarning)
        from mobi.kindleunpack import unpackBook

    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        unpackBook(source, target, epubver="A")


def _unpack(path: Path) -> _Unpacked:
    """Unpack into a private temp dir and read the result into memory; nothing remains."""
    with tempfile.TemporaryDirectory(prefix=TEMP_PREFIX, ignore_cleanup_errors=True) as tmp:
        root = Path(tmp)
        _unpack_book(str(path), str(root / "out"))
        epub = next((root / "out" / "mobi8").glob("*.epub"), None)
        if epub is not None:
            return _Unpacked(epub=epub.read_bytes())
        mobi7 = root / "out" / "mobi7"
        if not (mobi7 / "book.html").is_file():
            raise ValueError("Kein HTML nach dem Entpacken gefunden")
        files = {
            p.relative_to(mobi7).as_posix(): p.read_bytes() for p in mobi7.rglob("*") if p.is_file()
        }
        return _Unpacked(files=files)


def extract_mobi(path: Path, *, detail_chars: int | None = None) -> Extraction:
    """Read a MOBI file into an unabridged Book (internal; use `load_book`)."""
    path = Path(path)
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise CorruptFileError(path.name, "MOBI") from exc
    meta = read_mobi_header(data, path.name)
    try:
        unpacked = _unpack(path)
    except Exception:
        logger.warning("MOBI konnte nicht entpackt werden, nutze PyMuPDF: %s", path.name)
        return _fallback(path, meta)

    if unpacked.epub is not None:
        archive = zipfile.ZipFile(io.BytesIO(unpacked.epub))
        try:
            extraction = read_epub_archive(
                archive, source_name=path.name, source_format=SourceFormat.MOBI, fallback_meta=meta
            )
        except Exception:
            archive.close()
            raise
        extraction.on_close = archive.close
        return extraction
    return _from_mobi7(unpacked.files, meta, path.name)


def _from_mobi7(files: dict[str, bytes], header: BookMeta, source_name: str) -> Extraction:
    opf_meta = BookMeta()
    if "content.opf" in files:
        try:
            package = ET.fromstring(files["content.opf"])
            metadata = next((e for e in package if e.tag.endswith("metadata")), None)
            opf_meta = read_opf_metadata(metadata)
        except ET.ParseError:
            logger.warning("content.opf nach dem Entpacken nicht lesbar")
    meta = BookMeta(
        title=header.title or opf_meta.title,
        author=header.author or opf_meta.author,
        language=header.language or opf_meta.language,
    )
    document = parse_html(decode_markup(files["book.html"]))
    section = HtmlSection("book.html", "book.html", document)
    toc = ncx_targets(files["toc.ncx"], "toc.ncx") if "toc.ncx" in files else []

    def resolve_image(_: HtmlSection, src: str) -> ImageLoader | None:
        target = posixpath.normpath(src.split("#")[0])
        if target not in files:
            return None
        return image_loader(lambda: files[target], posixpath.splitext(target)[1])

    return build_html_book(
        [section],
        meta=meta,
        source_format=SourceFormat.MOBI,
        source_name=source_name,
        resolve_image=resolve_image,
        toc=toc,
    )


def _fallback(path: Path, meta: BookMeta) -> Extraction:
    """Text only via PyMuPDF (no images, no headings, no outline)."""
    pymupdf.TOOLS.mupdf_display_errors(False)
    try:
        doc = pymupdf.open(path, filetype="mobi")
    except Exception as exc:
        raise CorruptFileError(path.name, "MOBI") from exc
    blocks = []
    try:
        for page in doc:
            for block in page.get_text("blocks"):
                text = clean_text(block[4]) if block[6] == 0 else ""
                if text:
                    blocks.append(
                        ParagraphBlock(
                            id=f"b{len(blocks) + 1:04d}",
                            text=text.replace("\n", " "),
                            location=SourceLocation(page=page.number + 1),
                        )
                    )
    finally:
        doc.close()
    if not blocks:
        raise NoTextError(path.name)
    book = Book(
        title=meta.title or path.stem,
        author=meta.author,
        language=meta.language,
        source_format=SourceFormat.MOBI,
        source_name=path.name,
        total_chars=0,
        blocks=blocks,
    )
    return Extraction(book=book.model_copy(update={"total_chars": book.body_chars}))
