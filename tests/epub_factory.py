"""Builds small EPUB fixtures in the test (no binary files in the repository)."""

from __future__ import annotations

import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from xml.sax.saxutils import escape

from tests.pdf_factory import TABLE_ROWS, bar_chart_png

XHTML = """<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops">
<head><title>{title}</title><style>p {{ margin: 0 }}</style></head>
<body>
{body}
</body>
</html>
"""


@dataclass
class Doc:
    """One XHTML file of the spine (path relative to the OPF directory)."""

    name: str
    body: str
    title: str = ""
    linear: bool = True
    properties: str = ""


@dataclass
class TocEntry:
    title: str
    href: str
    children: list[TocEntry] = field(default_factory=list)


def _nav_xhtml(toc: list[TocEntry]) -> str:
    def items(entries: list[TocEntry]) -> str:
        parts = []
        for entry in entries:
            sub = f"<ol>{items(entry.children)}</ol>" if entry.children else ""
            parts.append(f'<li><a href="{entry.href}">{escape(entry.title)}</a>{sub}</li>')
        return "".join(parts)

    body = f'<nav epub:type="toc" id="toc"><h1>Inhalt</h1><ol>{items(toc)}</ol></nav>'
    return XHTML.format(title="Navigation", body=body)


def _ncx(toc: list[TocEntry], title: str) -> str:
    counter = iter(range(1, 10_000))

    def points(entries: list[TocEntry]) -> str:
        parts = []
        for entry in entries:
            n = next(counter)
            parts.append(
                f'<navPoint id="np{n}" playOrder="{n}"><navLabel><text>{escape(entry.title)}'
                f'</text></navLabel><content src="{entry.href}"/>{points(entry.children)}'
                "</navPoint>"
            )
        return "".join(parts)

    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">'
        f"<head/><docTitle><text>{escape(title)}</text></docTitle>"
        f"<navMap>{points(toc)}</navMap></ncx>"
    )


def build_epub(
    path: Path,
    docs: list[Doc],
    *,
    title: str = "Testbuch der Wärmelehre",
    author: str = "Erika Mustermann",
    language: str | None = "de",
    toc: list[TocEntry] | None = None,
    toc_kind: str = "nav",
    images: dict[str, bytes] | None = None,
    cover_image: str | None = None,
    with_spine: bool = True,
    encrypted: bool = False,
    opf_dir: str = "OEBPS",
) -> Path:
    """Write an EPUB with the given spine documents; `images` maps OPF-relative paths."""
    images = images or {}
    manifest = []
    for i, doc in enumerate(docs):
        props = f' properties="{doc.properties}"' if doc.properties else ""
        manifest.append(
            f'<item id="d{i}" href="{doc.name}" media-type="application/xhtml+xml"{props}/>'
        )
    for i, name in enumerate(images):
        media = "image/png" if name.endswith(".png") else "image/jpeg"
        item_id = "cover-img" if name == cover_image else f"img{i}"
        manifest.append(f'<item id="{item_id}" href="{name}" media-type="{media}"/>')
    spine_items = "".join(
        f'<itemref idref="d{i}"{"" if doc.linear else ' linear="no"'}/>'
        for i, doc in enumerate(docs)
    )
    files: dict[str, str | bytes] = {}
    if toc is not None and toc_kind == "nav":
        manifest.append(
            '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>'
        )
        files["nav.xhtml"] = _nav_xhtml(toc)
        spine_items = '<itemref idref="nav"/>' + spine_items
    spine_attr = ""
    if toc is not None and toc_kind == "ncx":
        manifest.append('<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>')
        files["toc.ncx"] = _ncx(toc, title)
        spine_attr = ' toc="ncx"'
    meta = '<meta name="cover" content="cover-img"/>' if cover_image else ""
    lang = f"<dc:language>{language}</dc:language>" if language else ""
    spine = f"<spine{spine_attr}>{spine_items}</spine>" if with_spine else ""
    opf = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="id">'
        '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/" '
        'xmlns:opf="http://www.idpf.org/2007/opf">'
        f"<dc:title>{escape(title)}</dc:title>"
        f'<dc:creator opf:role="aut">{escape(author)}</dc:creator>{lang}'
        f'<dc:identifier id="id">urn:uuid:12345</dc:identifier>{meta}</metadata>'
        f"<manifest>{''.join(manifest)}</manifest>{spine}</package>"
    )
    prefix = f"{opf_dir}/" if opf_dir else ""
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(
            zipfile.ZipInfo("mimetype"), "application/epub+zip", compress_type=zipfile.ZIP_STORED
        )
        archive.writestr(
            "META-INF/container.xml",
            '<?xml version="1.0"?><container version="1.0" '
            'xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles>'
            f'<rootfile full-path="{prefix}content.opf" '
            'media-type="application/oebps-package+xml"/></rootfiles></container>',
        )
        if encrypted:
            archive.writestr(
                "META-INF/encryption.xml",
                '<encryption xmlns="urn:oasis:names:tc:opendocument:xmlns:container" '
                'xmlns:enc="http://www.w3.org/2001/04/xmlenc#"><enc:EncryptedData>'
                '<enc:EncryptionMethod Algorithm="http://www.w3.org/2001/04/xmlenc#aes128-cbc"/>'
                f'<enc:CipherData><enc:CipherReference URI="{prefix}{docs[0].name}"/>'
                "</enc:CipherData></enc:EncryptedData></encryption>",
            )
        archive.writestr(f"{prefix}content.opf", opf)
        for doc in docs:
            archive.writestr(
                f"{prefix}{doc.name}", XHTML.format(title=escape(doc.title), body=doc.body)
            )
        for name, data in files.items():
            archive.writestr(f"{prefix}{name}", data)
        for name, data in images.items():
            archive.writestr(f"{prefix}{name}", data)
    return path


def chapter_text(topic: str, sentences: int = 10) -> str:
    return " ".join(
        f"Satz {i} über {topic} erklärt Wärme, Größe und Maß ganz in Ruhe."
        for i in range(sentences)
    )


def build_sample_epub(path: Path, *, toc_kind: str = "nav") -> Path:
    """Two chapters, a figure with figcaption, a table, a cover page and a navigation."""
    table = "".join(
        "<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in TABLE_ROWS
    )
    docs = [
        Doc("Text/cover.xhtml", '<div><img src="../Images/cover.png" alt="Cover"/></div>'),
        Doc(
            "Text/kapitel1.xhtml",
            '<h1 id="k1">Kapitel 1: Wärme und Licht</h1>'
            f"<p>{chapter_text('Wärme', 3)}</p>"
            "<p>Ein zweiter Absatz mit &#8222;Anführungszeichen&#8220; und &amp;.</p>"
            '<figure><img src="../Images/chart.png" alt="Balkendiagramm"/>'
            "<figcaption>Abbildung 1: Jahresmittel der Temperatur</figcaption></figure>"
            '<h2 id="k1-1">1.1 Messwerte</h2>'
            f"<p>{chapter_text('Messwerte', 2)}</p>",
        ),
        Doc(
            "Text/kapitel2.xhtml",
            "<h1>Kapitel 2: Arbeit</h1><table><caption>Tabelle 1: Messwerte</caption>"
            f"{table}</table><p>Zum Schluss ein letzter Absatz mit Größe, Maß und Übermut.</p>",
        ),
    ]
    toc = [
        TocEntry(
            "Kapitel 1: Wärme und Licht",
            "Text/kapitel1.xhtml",
            [TocEntry("1.1 Messwerte", "Text/kapitel1.xhtml#k1-1")],
        ),
        TocEntry("Kapitel 2: Arbeit", "Text/kapitel2.xhtml"),
    ]
    images = {"Images/cover.png": bar_chart_png(300, 400), "Images/chart.png": bar_chart_png()}
    return build_epub(
        path, docs, toc=toc, toc_kind=toc_kind, images=images, cover_image="Images/cover.png"
    )


def build_epub_with_front_matter(path: Path, *, chapter_sentences: int = 40) -> Path:
    """Title page, blurb, about the author, contents and imprint before the first chapter."""
    docs = [
        Doc("titel.xhtml", "<p>Erika Mustermann</p><p>Testbuch der Wärmelehre</p>", "[Titel]"),
        Doc(
            "klappe.xhtml",
            f"<h1>Über dieses Buch</h1><p>{chapter_text('das Buch', 6)}</p>",
            "[Über dieses Buch]",
        ),
        Doc(
            "autorin.xhtml",
            f"<h1>Über Erika Mustermann</h1><p>{chapter_text('die Autorin', 4)}</p>",
        ),
        Doc(
            "inhalt.xhtml",
            '<h2>Inhalt</h2><ul><li><a href="k1.xhtml">Kapitel 1</a></li>'
            '<li><a href="k2.xhtml">Kapitel 2</a></li>'
            '<li><a href="k3.xhtml">Kapitel 3</a></li></ul>',
        ),
        Doc("impressum.xhtml", "<p>© 2026 Verlag</p><p>ISBN 978-3-00-000000-0</p>"),
        Doc("k1.xhtml", f"<h1>Kapitel 1</h1><p>{chapter_text('Wärme', chapter_sentences)}</p>"),
        Doc("k2.xhtml", f"<h1>Kapitel 2</h1><p>{chapter_text('Licht', chapter_sentences)}</p>"),
    ]
    toc = [
        TocEntry("[Titel]", "titel.xhtml"),
        TocEntry("[Über dieses Buch]", "klappe.xhtml"),
        TocEntry("Über Erika Mustermann", "autorin.xhtml"),
        TocEntry("Inhalt", "inhalt.xhtml"),
        TocEntry("Impressum", "impressum.xhtml"),
        TocEntry("Kapitel 1", "k1.xhtml"),
        TocEntry("Kapitel 2", "k2.xhtml"),
    ]
    return build_epub(path, docs, toc=toc, toc_kind="ncx", opf_dir="")
