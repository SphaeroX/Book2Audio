"""Common result type of all format extractors."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from types import TracebackType

from book2audio.models import Book


@dataclass(frozen=True)
class ImageData:
    """Encoded image bytes with their file extension (without dot), e.g. "png"."""

    data: bytes
    extension: str


ImageLoader = Callable[[], ImageData]


@dataclass(frozen=True)
class OutlineEntry:
    """A navigation entry of the source (PDF bookmark, EPUB nav/NCX, MOBI NCX).

    `block_id` is the first block of the section the entry points at; `level` is the
    nesting depth (1 = top level). Used to find where the main text begins.
    """

    title: str
    block_id: str
    level: int = 1


@dataclass
class Extraction:
    """An unabridged book plus lazy loaders for the images of its visual blocks.

    Images are only rendered on demand, so `load_book` can write just the images that
    survive the limit. Use as a context manager; the source file stays open until close.
    `outline` lists the source's own navigation (may be empty).
    Extractors are internal: callers outside `extract/` use `load_book` only.
    """

    book: Book
    assets: dict[str, ImageLoader] = field(default_factory=dict)
    on_close: Callable[[], None] | None = None
    outline: list[OutlineEntry] = field(default_factory=list)

    def close(self) -> None:
        if self.on_close is not None:
            self.on_close()
            self.on_close = None

    def __enter__(self) -> Extraction:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()
