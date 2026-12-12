"""Builds minimal MOBI (Mobipocket 6, uncompressed) files in the test.

Layout: Palm database header, record list, record 0 (PalmDOC header + MOBI header + EXTH
with author/title + full name), uncompressed text records, image records, EOF record.
Readable by the `mobi` package (KindleUnpack) and by PyMuPDF.
"""

from __future__ import annotations

import struct
from pathlib import Path

import pymupdf

RECORD_SIZE = 4096
MOBI_HEADER_LENGTH = 0xE8


def small_png(width: int = 120, height: int = 90) -> bytes:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, width, height), False)
    pix.clear_with(180)
    return pix.tobytes("png")


def _exth(records: list[tuple[int, bytes]]) -> bytes:
    body = b"".join(struct.pack(">II", kind, len(value) + 8) + value for kind, value in records)
    length = 12 + len(body)
    return b"EXTH" + struct.pack(">II", length, len(records)) + body + b"\0" * (-length % 4)


def build_mobi_bytes(
    html: str,
    *,
    title: str = "Testbuch der Wärmelehre",
    author: str = "Erika Mustermann",
    images: list[bytes] | None = None,
    encryption: int = 0,
) -> bytes:
    images = images or []
    text = html.encode("utf-8")
    chunks = [text[i : i + RECORD_SIZE] for i in range(0, len(text), RECORD_SIZE)] or [b""]
    first_nonbook = len(chunks) + 1
    exth = _exth([(100, author.encode()), (503, title.encode()), (524, b"de")])
    name = title.encode()
    name_offset = 16 + MOBI_HEADER_LENGTH + len(exth)
    rec0 = bytearray(name_offset + len(name) + 2)
    struct.pack_into(">HHIHHHH", rec0, 0, 1, 0, len(text), len(chunks), RECORD_SIZE, encryption, 0)
    rec0[0x10:0x14] = b"MOBI"
    struct.pack_into(">IIIII", rec0, 0x14, MOBI_HEADER_LENGTH, 2, 65001, 4711, 6)
    for offset in range(0x28, 0x50, 4):
        struct.pack_into(">I", rec0, offset, 0xFFFFFFFF)
    struct.pack_into(">IIIIIII", rec0, 0x50, first_nonbook, name_offset, len(name), 7, 0, 0, 6)
    struct.pack_into(">I", rec0, 0x6C, first_nonbook if images else 0xFFFFFFFF)
    struct.pack_into(">I", rec0, 0x80, 0x40)  # has EXTH
    struct.pack_into(">IIIII", rec0, 0xA4, 0xFFFFFFFF, 0xFFFFFFFF, 0, 0, 0)
    struct.pack_into(">HHI", rec0, 0xC0, 1, len(chunks), 1)
    struct.pack_into(">IIII", rec0, 0xC8, 0xFFFFFFFF, 0, 0xFFFFFFFF, 0)
    struct.pack_into(">IIII", rec0, 0xE0, 0xFFFFFFFF, 0, 0xFFFFFFFF, 0xFFFFFFFF)
    struct.pack_into(">HHI", rec0, 0xF0, 0, 0, 0xFFFFFFFF)  # no extra bytes, no NCX index
    rec0[0xF8 : 0xF8 + len(exth)] = exth
    rec0[name_offset : name_offset + len(name)] = name
    records = [bytes(rec0), *chunks, *images, b"\xe9\x8e\x0d\x0a"]

    header = bytearray(78)
    header[:31] = title.encode("latin-1", "replace")[:31].ljust(31, b"\0")
    header[60:68] = b"BOOKMOBI"
    struct.pack_into(">H", header, 76, len(records))
    offset = 78 + 8 * len(records) + 2
    table = bytearray()
    for i, record in enumerate(records):
        table += struct.pack(">II", offset, 2 * i)
        offset += len(record)
    return bytes(header) + bytes(table) + b"\0\0" + b"".join(records)


SAMPLE_HTML = (
    "<html><head><guide></guide></head><body>"
    '<a id="filepos1" /><p><font size="5"><b>Kapitel 1</b></font></p>'
    "<p>Grüße aus Köln: Wärme, Größe und Maß. Ein Absatz mit Umlauten äöü und ß.</p>"
    "<p>Die Elementarteil"
    '<font size="2"><font color="#666">\xa0</font></font>chen sind klein.</p>'
    '<p><img recindex="00001" /></p>'
    '<p align="center"><font size="2">Abbildung 1: Ein graues Feld</font></p>'
    "<mbp:pagebreak/>"
    '<p><font size="5"><b>Kapitel 2</b></font></p><p>Zweiter Absatz.</p>'
    "</body></html>"
)


def build_sample_mobi(path: Path, **kwargs: object) -> Path:
    path.write_bytes(build_mobi_bytes(SAMPLE_HTML, images=[small_png()], **kwargs))
    return path
