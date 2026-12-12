"""Import errors with user-facing German messages."""

from __future__ import annotations


class ExtractionError(Exception):
    """Base class for all problems while reading an e-book."""


class SourceNotFoundError(ExtractionError):
    def __init__(self, name: str) -> None:
        super().__init__(f"Die Datei „{name}“ wurde nicht gefunden.")


class UnsupportedFormatError(ExtractionError):
    def __init__(self, name: str, detail: str | None = None) -> None:
        message = detail or "Unterstützt werden PDF, EPUB und MOBI."
        super().__init__(f"Das Dateiformat von „{name}“ wird nicht unterstützt. {message}")


class CorruptFileError(ExtractionError):
    def __init__(self, name: str, kind: str = "PDF") -> None:
        super().__init__(
            f"Die Datei „{name}“ ist beschädigt oder keine gültige {kind}-Datei und kann "
            "nicht gelesen werden."
        )


class EncryptedFileError(ExtractionError):
    def __init__(self, name: str) -> None:
        super().__init__(
            f"Die Datei „{name}“ ist mit einem Passwort oder Kopierschutz versehen und kann "
            "nicht gelesen werden."
        )


class NoTextError(ExtractionError):
    def __init__(self, name: str) -> None:
        super().__init__(
            f"Die Datei „{name}“ enthält keinen auslesbaren Text – vermutlich ein gescanntes "
            "Dokument. Texterkennung (OCR) wird nicht unterstützt."
        )
