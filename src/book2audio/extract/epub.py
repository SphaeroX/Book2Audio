"""EPUB extraction: OPF metadata, spine order, XHTML to blocks, images from the container.

Only the standard library is used (`zipfile`, `xml.etree`, `html.parser` via
`extract.html`). Navigation (EPUB 3 nav document or EPUB 2 NCX) is turned into an
outline for the front-matter detection; the nav document itself, `linear="no"` documents
and pure cover pages are not part of the text. The `guide`/`landmarks` start position is
deliberately ignored: calibre-produced files often point "Textanfang" at the wrong file.
"""

from __future__ import annotations

import logging
import posixpath
import re
import xml.etree.ElementTree as ET
import zipfile
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import unquote

import pymupdf

from book2audio.extract.base import Extraction, ImageData, ImageLoader, OutlineEntry
from book2audio.extract.errors import CorruptFileError, EncryptedFileError, NoTextError
from book2audio.extract.html import HtmlDocument, HtmlItem, parse_html
from book2audio.models import (
    Block,
    Book,
    FigureBlock,
    HeadingBlock,
    ParagraphBlock,
    SourceFormat,
    SourceLocation,
    TableBlock,
)

logger = logging.getLogger(__name__)

OPS_NS = "http://www.idpf.org/2007/ops"
_HTML_TYPES = frozenset({"application/xhtml+xml", "text/html", "application/xml", "text/xml"})
_FONT_SUFFIXES = (".ttf", ".otf", ".woff", ".woff2", ".ttc", ".fon")
_DIRECT_IMAGES = {".jpg": "jpeg", ".jpeg": "jpeg", ".png": "png"}
_CONVERTIBLE_IMAGES = frozenset({".gif", ".bmp", ".webp", ".tif", ".tiff", ".jxr"})
_LANGUAGES = {"deu": "de", "ger": "de", "eng": "en", "fra": "fr", "fre": "fr", "ita": "it"}
_LANGUAGES |= {"spa": "es", "nld": "nl", "dut": "nl", "por": "pt", "pol": "pl"}


@dataclass(frozen=True)
class BookMeta:
    title: str | None = None
    author: str | None = None
    language: str | None = None


@dataclass(frozen=True)
class TocTarget:
    """A navigation entry before it is resolved to a block: file path + fragment."""

    title: str
    path: str
    fragment: str | None
    level: int


@dataclass
class HtmlSection:
    """One parsed document of the reading order, with its path inside the container."""

    path: str
    name: str  # shown in SourceLocation.section
    document: HtmlDocument
    skip: bool = False


@dataclass
class _Built:
    blocks: list[Block] = field(default_factory=list)
    assets: dict[str, ImageLoader] = field(default_factory=dict)
    starts: dict[str, int] = field(default_factory=dict)  # section path -> first block index
    anchors: dict[tuple[str, str], int] = field(default_factory=dict)


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def decode_markup(data: bytes) -> str:
    """Decode an (X)HTML file: BOM, XML declaration, meta charset, UTF-8, then cp1252."""
    if data.startswith(b"\xef\xbb\xbf"):
        return data[3:].decode("utf-8", errors="replace")
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", errors="replace")
    head = data[:1024].decode("ascii", errors="ignore")
    match = re.search(r"<\?xml[^>]*encoding=[\"']([\w.-]+)", head) or re.search(
        r"charset=[\"']?([\w.-]+)", head, re.IGNORECASE
    )
    candidates = [match.group(1)] if match else []
    for encoding in [*candidates, "utf-8"]:
        try:
            return data.decode(encoding)
        except (LookupError, UnicodeDecodeError):
            continue
    return data.decode("cp1252", errors="replace")


def normalize_language(value: str | None) -> str | None:
    if not value:
        return None
    value = value.strip()
    primary = value.split("-")[0].lower()
    if primary in _LANGUAGES:
        return _LANGUAGES[primary]
    if primary == "und" or not re.fullmatch(r"[a-z]{2,3}(-[A-Za-z0-9]{1,8})*", value.lower()):
        return None
    return value


def normalize_author(names: list[str]) -> str | None:
    """Join author names; "Rovelli, Carlo" (sort form) becomes "Carlo Rovelli"."""
    result = []
    for raw in names:
        name = re.sub(r"\s+", " ", raw).strip()
        if name.count(",") == 1:
            last, first = (part.strip() for part in name.split(","))
            if first and last and " " not in last.strip():
                name = f"{first} {last}"
        if name and name not in result:
            result.append(name)
    return ", ".join(result) or None


def image_loader(read: Callable[[], bytes], suffix: str) -> ImageLoader | None:
    """Loader for a stored image: JPEG/PNG as is, other raster formats as PNG."""
    suffix = suffix.lower()
    if suffix in _DIRECT_IMAGES:
        extension = _DIRECT_IMAGES[suffix]
        return lambda: ImageData(read(), extension)
    if suffix in _CONVERTIBLE_IMAGES:

        def convert() -> ImageData:
            pix = pymupdf.Pixmap(read())
            if pix.n - pix.alpha >= 4:
                pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
            return ImageData(pix.tobytes("png"), "png")

        return convert
    return None  # SVG and unknown formats are skipped


def build_html_book(
    sections: list[HtmlSection],
    *,
    meta: BookMeta,
    source_format: SourceFormat,
    source_name: str,
    resolve_image: Callable[[HtmlSection, str], ImageLoader | None],
    toc: list[TocTarget],
) -> Extraction:
    """Shared by EPUB and MOBI: parsed documents -> unabridged Book, assets and outline."""
    built = _Built()
    for section in sections:
        built.starts.setdefault(section.path, len(built.blocks))
        if section.skip:
            continue
        positions: list[int] = []
        for item in section.document.items:
            positions.append(len(built.blocks))
            block = _block_for(item, f"b{len(built.blocks) + 1:04d}", section, resolve_image, built)
            if block is not None:
                built.blocks.append(block)
        positions.append(len(built.blocks))
        for anchor, index in section.document.anchors.items():
            built.anchors[(section.path, anchor)] = positions[min(index, len(positions) - 1)]

    if not any(isinstance(b, HeadingBlock | ParagraphBlock) for b in built.blocks):
        raise NoTextError(source_name)
    book = Book(
        title=meta.title or Path(source_name).stem,
        author=meta.author,
        language=meta.language,
        source_format=source_format,
        source_name=source_name,
        total_chars=0,
        blocks=built.blocks,
    )
    book = book.model_copy(update={"total_chars": book.body_chars})
    return Extraction(book=book, assets=built.assets, outline=_outline(toc, built))


def _block_for(
    item: HtmlItem,
    block_id: str,
    section: HtmlSection,
    resolve_image: Callable[[HtmlSection, str], ImageLoader | None],
    built: _Built,
) -> Block | None:
    location = SourceLocation(section=section.name)
    if item.kind == "heading":
        level = min(max(item.level, 1), 6)
        return HeadingBlock(id=block_id, text=item.text, level=level, location=location)
    if item.kind == "paragraph":
        return ParagraphBlock(id=block_id, text=item.text, location=location)
    if item.kind == "table":
        return TableBlock(id=block_id, cells=item.rows, caption=item.caption, location=location)
    loader = resolve_image(section, item.src or "")
    if loader is None:
        return None
    built.assets[block_id] = loader
    return FigureBlock(
        id=block_id, caption=item.caption, alt_text=item.alt or None, location=location
    )


def _outline(toc: list[TocTarget], built: _Built) -> list[OutlineEntry]:
    outline = []
    for target in toc:
        if target.fragment and (target.path, target.fragment) in built.anchors:
            index = built.anchors[(target.path, target.fragment)]
        elif target.path in built.starts:
            index = built.starts[target.path]
        else:
            continue
        if index < len(built.blocks) and target.title:
            outline.append(OutlineEntry(target.title, built.blocks[index].id, target.level))
    return outline


def read_opf_metadata(metadata: ET.Element | None, fallback: BookMeta = BookMeta()) -> BookMeta:
    """Title, authors (role "aut" or none) and language from an OPF <metadata> element."""
    titles, authors, others, languages = [], [], [], []
    for element in metadata if metadata is not None else []:
        name = _local(element.tag)
        text = re.sub(r"\s+", " ", "".join(element.itertext())).strip()
        if not text:
            continue
        if name == "title":
            titles.append(text)
        elif name == "creator":
            role = next((v for k, v in element.attrib.items() if _local(k) == "role"), None)
            (authors if role in (None, "aut") else others).append(text)
        elif name == "language":
            languages.append(text)
    return BookMeta(
        title=titles[0] if titles else fallback.title,
        author=normalize_author(authors or others) or fallback.author,
        language=normalize_language(languages[0] if languages else None) or fallback.language,
    )


def toc_target(base: str, href: str, title: str, level: int) -> TocTarget:
    """Resolve a navigation href relative to the file `base` it appears in."""
    path_part, _, fragment = href.partition("#")
    path = posixpath.normpath(posixpath.join(posixpath.dirname(base), unquote(path_part)))
    if not path_part:
        path = base
    return TocTarget(re.sub(r"\s+", " ", title).strip(), path, fragment or None, level)


def ncx_targets(data: bytes, ncx_path: str) -> list[TocTarget]:
    """Entries of an NCX navMap (nested navPoints give the level)."""
    try:
        root = ET.fromstring(data)
    except ET.ParseError:
        return []
    targets: list[TocTarget] = []

    def walk(element: ET.Element, level: int) -> None:
        for point in element:
            if _local(point.tag) != "navPoint":
                continue
            label = next((e for e in point.iter() if _local(e.tag) == "text"), None)
            content = next((e for e in point if _local(e.tag) == "content"), None)
            if label is not None and content is not None and content.get("src"):
                title = "".join(label.itertext())
                targets.append(toc_target(ncx_path, content.get("src"), title, level))
            walk(point, level + 1)

    nav_map = next((e for e in root.iter() if _local(e.tag) == "navMap"), None)
    if nav_map is not None:
        walk(nav_map, 1)
    return targets


# --- EPUB container ------------------------------------------------------------------------


def extract_epub(path: Path, *, detail_chars: int | None = None) -> Extraction:
    """Read an EPUB into an unabridged Book (internal; use `load_book`)."""
    path = Path(path)
    try:
        archive = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError, ValueError) as exc:
        raise CorruptFileError(path.name, "EPUB") from exc
    try:
        extraction = read_epub_archive(archive, source_name=path.name)
    except Exception:
        archive.close()
        raise
    extraction.on_close = archive.close
    return extraction


def read_epub_archive(
    archive: zipfile.ZipFile,
    *,
    source_name: str,
    source_format: SourceFormat = SourceFormat.EPUB,
    fallback_meta: BookMeta | None = None,
) -> Extraction:
    """Read an opened EPUB container (also used for KF8 books unpacked from MOBI)."""
    reader = _EpubReader(archive, source_name)
    try:
        return reader.read(source_format, fallback_meta or BookMeta())
    except (CorruptFileError, EncryptedFileError, NoTextError):
        raise
    except Exception as exc:
        logger.exception("EPUB konnte nicht gelesen werden: %s", source_name)
        raise CorruptFileError(source_name, "EPUB") from exc


class _EpubReader:
    def __init__(self, archive: zipfile.ZipFile, source_name: str) -> None:
        self.archive = archive
        self.name = source_name
        self.files = set(archive.namelist())

    def _corrupt(self) -> CorruptFileError:
        return CorruptFileError(self.name, "EPUB")

    def _xml(self, member: str) -> ET.Element:
        try:
            return ET.fromstring(self.archive.read(member))
        except (KeyError, ET.ParseError, zipfile.BadZipFile) as exc:
            raise self._corrupt() from exc

    def read(self, source_format: SourceFormat, fallback: BookMeta) -> Extraction:
        self._check_drm()
        opf_path = self._opf_path()
        opf_dir = posixpath.dirname(opf_path)
        package = self._xml(opf_path)
        children = {_local(child.tag): child for child in package}

        manifest: dict[str, tuple[str, str, str]] = {}
        for item in children.get("manifest", ET.Element("manifest")):
            href = item.get("href")
            if _local(item.tag) == "item" and item.get("id") and href:
                full = posixpath.normpath(posixpath.join(opf_dir, unquote(href)))
                manifest[item.get("id")] = (
                    full,
                    item.get("media-type", ""),
                    item.get("properties", ""),
                )

        spine = children.get("spine")
        itemrefs = (
            [ref for ref in spine if _local(ref.tag) == "itemref"] if spine is not None else []
        )
        if not itemrefs:
            raise self._corrupt()

        meta = read_opf_metadata(children.get("metadata"), fallback)
        cover_image = self._cover_image(children.get("metadata"), manifest)
        cover_docs = self._cover_docs(children.get("guide"), opf_dir)
        nav_paths = {path for path, _, props in manifest.values() if "nav" in props.split()}

        sections: list[HtmlSection] = []
        for position, ref in enumerate(itemrefs):
            entry = manifest.get(ref.get("idref", ""))
            if entry is None:
                continue
            path, media_type, _ = entry
            if path in nav_paths or ref.get("linear", "yes") == "no":
                continue
            if media_type not in _HTML_TYPES or path not in self.files:
                continue
            document = parse_html(decode_markup(self.archive.read(path)))
            section = HtmlSection(path, posixpath.relpath(path, opf_dir or "."), document)
            section.skip = self._is_cover_page(section, position, cover_image, cover_docs)
            sections.append(section)

        toc = self._toc(manifest, spine, nav_paths)
        return build_html_book(
            sections,
            meta=meta,
            source_format=source_format,
            source_name=self.name,
            resolve_image=self._resolve_image,
            toc=toc,
        )

    # --- container parts --------------------------------------------------------------------

    def _check_drm(self) -> None:
        if "META-INF/encryption.xml" not in self.files:
            return
        try:
            root = ET.fromstring(self.archive.read("META-INF/encryption.xml"))
        except ET.ParseError:
            raise EncryptedFileError(self.name) from None
        for element in root.iter():
            if _local(element.tag) == "CipherReference":
                uri = unquote(element.get("URI", "")).lower()
                if not uri.endswith(_FONT_SUFFIXES):
                    raise EncryptedFileError(self.name)

    def _opf_path(self) -> str:
        container = self._xml("META-INF/container.xml")
        for element in container.iter():
            if _local(element.tag) == "rootfile" and element.get("full-path"):
                path = element.get("full-path")
                if path in self.files:
                    return path
        raise self._corrupt()

    def _cover_image(
        self, metadata: ET.Element | None, manifest: dict[str, tuple[str, str, str]]
    ) -> str | None:
        for path, _, props in manifest.values():
            if "cover-image" in props.split():
                return path
        for element in metadata if metadata is not None else []:
            if _local(element.tag) == "meta" and element.get("name") == "cover":
                entry = manifest.get(element.get("content", ""))
                if entry:
                    return entry[0]
        return None

    def _cover_docs(self, guide: ET.Element | None, opf_dir: str) -> set[str]:
        docs = set()
        for ref in guide if guide is not None else []:
            if ref.get("type", "").lower() == "cover" and ref.get("href"):
                href = unquote(ref.get("href").split("#")[0])
                docs.add(posixpath.normpath(posixpath.join(opf_dir, href)))
        return docs

    def _is_cover_page(
        self, section: HtmlSection, position: int, cover_image: str | None, cover_docs: set[str]
    ) -> bool:
        items = section.document.items
        if any(item.kind != "image" for item in items) or len(items) > 1:
            return False
        if section.path in cover_docs or position == 0:
            return True
        images = [self._image_path(section, item.src or "") for item in items]
        return bool(images) and images[0] == cover_image

    # --- images -------------------------------------------------------------------------------

    def _image_path(self, section: HtmlSection, src: str) -> str | None:
        if not src or re.match(r"^[a-z][a-z0-9+.-]*:", src, re.IGNORECASE):
            return None  # remote or data URL
        href = unquote(src.split("#")[0])
        return posixpath.normpath(posixpath.join(posixpath.dirname(section.path), href))

    def _resolve_image(self, section: HtmlSection, src: str) -> ImageLoader | None:
        path = self._image_path(section, src)
        if path is None or path not in self.files:
            return None
        archive = self.archive
        return image_loader(lambda: archive.read(path), posixpath.splitext(path)[1])

    # --- navigation -----------------------------------------------------------------------------

    def _toc(
        self,
        manifest: dict[str, tuple[str, str, str]],
        spine: ET.Element,
        nav_paths: set[str],
    ) -> list[TocTarget]:
        for nav_path in sorted(nav_paths):
            targets = self._nav_targets(nav_path)
            if targets:
                return targets
        ncx_id = spine.get("toc")
        ncx = manifest.get(ncx_id or "")
        if ncx is None:
            ncx = next((e for e in manifest.values() if e[1] == "application/x-dtbncx+xml"), None)
        if ncx is not None and ncx[0] in self.files:
            return ncx_targets(self.archive.read(ncx[0]), ncx[0])
        return []

    def _nav_targets(self, nav_path: str) -> list[TocTarget]:
        try:
            root = ET.fromstring(self.archive.read(nav_path))
        except (KeyError, ET.ParseError):
            return []
        navs = [e for e in root.iter() if _local(e.tag) == "nav"]
        toc_navs = [n for n in navs if "toc" in n.get(f"{{{OPS_NS}}}type", "").split()]
        nav = (toc_navs or navs or [None])[0]
        if nav is None:
            return []
        targets: list[TocTarget] = []

        def walk(element: ET.Element, level: int) -> None:
            for child in element:
                name = _local(child.tag)
                if name == "li":
                    link = next((e for e in child if _local(e.tag) in ("a", "span")), None)
                    if link is not None and link.get("href"):
                        title = "".join(link.itertext())
                        targets.append(toc_target(nav_path, link.get("href"), title, level))
                    for sub in child:
                        if _local(sub.tag) == "ol":
                            walk(sub, level + 1)
                elif name == "ol":
                    walk(child, level)

        for child in nav:
            if _local(child.tag) == "ol":
                walk(child, 1)
        return targets
