"""E-book import. Outside this package, books are read via `load_book` only."""

from book2audio.extract.errors import (
    CorruptFileError,
    EncryptedFileError,
    ExtractionError,
    NoTextError,
    SourceNotFoundError,
    UnsupportedFormatError,
)
from book2audio.extract.limit import limit_book
from book2audio.extract.loader import detect_format, load_book

__all__ = [
    "CorruptFileError",
    "EncryptedFileError",
    "ExtractionError",
    "NoTextError",
    "SourceNotFoundError",
    "UnsupportedFormatError",
    "detect_format",
    "limit_book",
    "load_book",
]
