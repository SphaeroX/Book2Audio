"""Uploaded books: checks (extension, signature, size), storage and a first inspection.

Every upload gets its own folder `<data>/uploads/<id>/` with a random 32-hex ID; the file is
stored under a sanitized name derived from the original (never used as a path). The book is
read once with `load_book` (the only way in, with the cost brake) to report title, author
and character counts before a job starts ("Verarbeitet werden 2.500 von N Zeichen").
"""

from __future__ import annotations

import gc
import logging
import re
import shutil
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import BinaryIO

from pydantic import BaseModel

from book2audio.config import MAX_SOURCE_CHARS, MAX_UPLOAD_BYTES
from book2audio.extract import ExtractionError, load_book
from book2audio.models import Book, FigureBlock, TableBlock

logger = logging.getLogger(__name__)

# Extension → format; the signature decides whether the content fits (`.azw` = Mobipocket).
ACCEPTED_EXTENSIONS: dict[str, str] = {
    ".pdf": "pdf",
    ".epub": "epub",
    ".mobi": "mobi",
    ".azw": "mobi",
}
FORMAT_LABELS = {"pdf": "PDF", "epub": "EPUB", "mobi": "MOBI"}
ID_PATTERN = re.compile(r"^[0-9a-f]{32}$")
MAX_STEM_CHARS = 80
_CHUNK = 1024 * 1024
_UNSAFE = re.compile(r"[^\w .-]+")


class UploadError(Exception):
    """A rejected upload; `str()` is the German message for the user."""

    status_code = 400
    code = "invalid_upload"


class UnsupportedUploadError(UploadError):
    status_code = 415
    code = "unsupported_type"


class UploadTooLargeError(UploadError):
    status_code = 413
    code = "too_large"


class UnreadableBookError(UploadError):
    status_code = 422
    code = "unreadable_book"


class BookSummary(BaseModel):
    """What the configuration screen shows about the chosen book (from `load_book`)."""

    title: str
    author: str | None
    language: str | None
    source_format: str
    total_chars: int
    body_chars: int
    max_source_chars: int
    truncated: bool
    main_text_start: str | None
    front_matter_skipped: bool
    front_matter_chars: int
    figures: int

    @classmethod
    def of(cls, book: Book) -> BookSummary:
        return cls(
            title=book.title,
            author=book.author,
            language=book.language,
            source_format=str(book.source_format),
            total_chars=book.total_chars,
            body_chars=book.body_chars,
            max_source_chars=MAX_SOURCE_CHARS,
            truncated=book.truncated,
            main_text_start=book.main_text_start,
            front_matter_skipped=book.front_matter_skipped,
            front_matter_chars=book.front_matter_chars,
            figures=sum(isinstance(b, FigureBlock | TableBlock) for b in book.blocks),
        )


@dataclass
class StoredUpload:
    id: str
    file_name: str  # sanitized original name, shown in the UI
    path: Path
    format: str
    bytes: int
    book: BookSummary
    created_at: str = field(
        default_factory=lambda: datetime.now().astimezone().isoformat(timespec="seconds")
    )

    def view(self) -> dict:
        return {
            "upload_id": self.id,
            "file_name": self.file_name,
            "format": self.format,
            "format_label": FORMAT_LABELS[self.format],
            "bytes": self.bytes,
            "created_at": self.created_at,
            "book": self.book.model_dump(mode="json"),
        }


def safe_stem(name: str) -> str:
    """File name without directories and suffix, reduced to harmless characters."""
    base = re.split(r"[\\/]", name)[-1]
    stem, dot, _ = base.rpartition(".")
    stem = stem if dot else base
    stem = _UNSAFE.sub("-", stem).strip(" .-")
    stem = re.sub(r"-{2,}", "-", stem)
    return stem[:MAX_STEM_CHARS].strip(" .-") or "buch"


def _extension(name: str | None) -> str:
    base = re.split(r"[\\/]", name or "")[-1]
    suffix = Path(base).suffix.lower() if base else ""
    if suffix not in ACCEPTED_EXTENSIONS:
        shown = f"„{suffix}“" if suffix else "ohne Endung"
        raise UnsupportedUploadError(
            f"Dieser Dateityp ({shown}) wird nicht unterstützt. Bitte eine Datei im Format "
            "PDF, EPUB oder MOBI wählen."
        )
    return suffix


def _inspect(path: Path, output_dir: Path) -> Book | str:
    """The book, or the German message of the extraction error.

    Returned instead of raised so the error's traceback (which can hold the open file of a
    PDF library) is released before the folder is removed.
    """
    try:
        return load_book(path, output_dir)
    except ExtractionError as exc:
        return str(exc)


def _signature_matches(fmt: str, head: bytes) -> bool:
    if fmt == "pdf":
        return b"%PDF-" in head[:1024]
    if fmt == "epub":
        return head.startswith(b"PK\x03\x04")
    return head[60:68] in (b"BOOKMOBI", b"TEXtREAd")


class UploadStore:
    """Uploads of this server process (in memory) with their folders under `root`."""

    def __init__(self, root: Path, *, max_bytes: int = MAX_UPLOAD_BYTES) -> None:
        self.root = Path(root)
        self.max_bytes = max_bytes
        self._uploads: dict[str, StoredUpload] = {}
        self._lock = threading.Lock()

    def save(self, fileobj: BinaryIO, filename: str | None) -> StoredUpload:
        """Check, store and inspect an upload; on any rejection nothing stays on disk."""
        suffix = _extension(filename)
        fmt = ACCEPTED_EXTENSIONS[suffix]
        upload_id = uuid.uuid4().hex
        folder = self.root / upload_id
        stored_name = f"{safe_stem(filename or '')}{suffix}"
        path = folder / stored_name
        try:
            folder.mkdir(parents=True)
            size = self._copy(fileobj, path)
            with path.open("rb") as handle:
                head = handle.read(1024)
            if not head:
                raise UploadError("Die Datei ist leer.")
            if not _signature_matches(fmt, head):
                raise UnsupportedUploadError(
                    f"Der Inhalt der Datei passt nicht zur Endung „{suffix}“: Es ist keine "
                    f"{FORMAT_LABELS[fmt]}-Datei. Bitte eine Datei im Format PDF, EPUB oder MOBI "
                    "wählen."
                )
            book = _inspect(path, folder / "preview")
            if isinstance(book, str):
                raise UnreadableBookError(book)
            upload = StoredUpload(
                id=upload_id,
                file_name=stored_name,
                path=path,
                format=fmt,
                bytes=size,
                book=BookSummary.of(book),
            )
        except BaseException:
            remove_tree(folder)
            raise
        with self._lock:
            self._uploads[upload_id] = upload
        logger.info("Upload %s stored (%s, %d bytes)", upload_id, fmt, size)
        return upload

    def _copy(self, fileobj: BinaryIO, path: Path) -> int:
        size = 0
        with path.open("wb") as target:
            while chunk := fileobj.read(_CHUNK):
                size += len(chunk)
                if size > self.max_bytes:
                    raise UploadTooLargeError(
                        f"Die Datei ist zu groß: Erlaubt sind höchstens "
                        f"{self.max_bytes / (1024 * 1024):.0f} MB."
                    )
                target.write(chunk)
        return size

    def get(self, upload_id: str) -> StoredUpload:
        if not ID_PATTERN.match(upload_id or ""):
            raise KeyError(upload_id)
        with self._lock:
            return self._uploads[upload_id]

    def delete(self, upload_id: str) -> None:
        upload = self.get(upload_id)
        with self._lock:
            self._uploads.pop(upload.id, None)
        remove_tree(self.root / upload.id)

    def purge_leftovers(self) -> None:
        """Remove upload folders of earlier server runs (only ID-shaped folder names)."""
        purge_id_folders(self.root)


def purge_id_folders(root: Path) -> None:
    if not root.is_dir():
        return
    for child in root.iterdir():
        if child.is_dir() and ID_PATTERN.match(child.name):
            remove_tree(child)


def remove_tree(path: Path) -> None:
    """Delete a folder; on Windows a file handle released only by the garbage collector
    (e.g. a PyMuPDF document after an error) can block the first attempt."""
    shutil.rmtree(path, ignore_errors=True)
    if path.exists():
        gc.collect()
        shutil.rmtree(path, ignore_errors=True)
