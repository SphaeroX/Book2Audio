"""PDF extraction with PyMuPDF: text in reading order, headings, figures and tables.

Heuristics are intentionally simple and err on the side of keeping text:

* Lines are grouped into paragraphs by role (heading size, bold, body, small print),
  vertical gaps, blank lines and first-line indentation; paragraphs that end without
  terminal punctuation continue on the next page.
* Hyphenation at line ends is joined ("Ther-" + "modynamik"); real hyphens before a
  capital letter ("Gell-" + "Mann") and elliptic hyphens ("Ein- und") are kept.
* Running headers/footers are lines in the top/bottom page margin that repeat on many
  pages (digits ignored) or look like page numbers.
* Embedded images above a minimum size become figures (duplicates removed); ruled tables
  (`find_tables`) become tables with cells and a rendered image; clusters of vector
  drawings are rendered as figures (best effort). Captions are matched by position.

Table and drawing detection (`find_tables` takes ~0.3 s per page with vector graphics)
only runs on the pages that can end up in the limited book (`detail_chars`); on later
pages their text counts as body text, which only affects the informational
`total_chars`. Images are rendered lazily, so only kept figures cost anything.
"""

from __future__ import annotations

import logging
import math
import re
import statistics
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf

from book2audio.extract.base import Extraction, ImageData, ImageLoader, OutlineEntry
from book2audio.extract.errors import CorruptFileError, EncryptedFileError, NoTextError
from book2audio.extract.frontmatter import normalize_title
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

TEXT_FLAGS = pymupdf.TEXT_MEDIABOX_CLIP  # without TEXT_PRESERVE_LIGATURES: "ﬁ" -> "fi"
MARGIN_ZONE = 0.07  # top/bottom share of the page height searched for headers/footers
HEADING_RATIO = 1.18  # font size relative to body size from which a line is a heading
SMALL_RATIO = 0.9  # below this relative size a line is small print (captions, notes)
GAP_RATIO = 1.3  # vertical distance (in line pitches) that starts a new paragraph
MAX_BOLD_HEADING_CHARS = 150
MIN_IMAGE_POINTS = 36  # minimum displayed width/height of an image
MIN_IMAGE_PIXELS = 48  # minimum pixel width/height of an image
RENDER_DPI = 150
CAPTION_DISTANCE = 36  # points between a visual and its caption
DETAIL_SAFETY = 1.25  # extra share of detail_chars with table/drawing detection

_TERMINAL = (".", "!", "?", "…", '"', "»", "«", "“", "”", "'", ")", ":")
_PAGE_NUMBER = re.compile(
    r"^(?:seite|page|s\.)?\s*[-–—]?\s*(?:\d{1,4}|[ivxlcdm]{1,7})\s*[-–—]?"
    r"(?:\s*(?:/|von|of)\s*\d{1,4})?$",
    re.IGNORECASE,
)
_FIGURE_CAPTION = re.compile(
    r"^(?:abb\.|abbildung|bild|fig\.|figure|grafik|diagramm|foto)\s*\d*", re.IGNORECASE
)
_TABLE_CAPTION = re.compile(r"^(?:tab\.|tabelle|table)\s*\d*", re.IGNORECASE)
_KEEP_HYPHEN_WORDS = frozenset({"und", "oder", "bis", "sowie", "als", "wie", "noch", "and", "or"})
_LIGATURES = str.maketrans(
    {"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl", "ﬅ": "st", "ﬆ": "st"}
)


@dataclass
class _Line:
    page: int  # 0-based
    rect: pymupdf.Rect
    text: str
    size: float
    bold: bool
    break_before: bool = False
    role: str = "body"


@dataclass
class _Group:
    page: int
    role: str
    lines: list[_Line] = field(default_factory=list)

    @property
    def rect(self) -> pymupdf.Rect:
        rect = pymupdf.Rect(self.lines[0].rect)
        for line in self.lines[1:]:
            if line.page == self.page:
                rect |= line.rect
        return rect

    @property
    def text(self) -> str:
        return _join_lines([line.text for line in self.lines])


@dataclass
class _Visual:
    page: int
    rect: pymupdf.Rect
    kind: str  # "image" | "drawing" | "table"
    loader: ImageLoader
    cells: list[list[str]] = field(default_factory=list)
    caption: str | None = None


def _clean(text: str) -> str:
    text = unicodedata.normalize("NFC", text).translate(_LIGATURES)
    text = text.replace(" ", " ").replace("\t", " ")
    return re.sub(r" {2,}", " ", text)


def _join_lines(lines: list[str]) -> str:
    text = lines[0]
    for nxt in lines[1:]:
        if text.endswith("\xad"):
            text = text[:-1] + nxt
        elif re.search(r"[^\W\d_]-$", text):
            first = re.match(r"\w*", nxt).group(0)
            if nxt[:1].islower() and first not in _KEEP_HYPHEN_WORDS:
                text = text[:-1] + nxt  # syllable hyphenation
            elif nxt[:1].islower():
                text = f"{text} {nxt}"  # "Ein- und Ausgang"
            else:
                text = text + nxt  # "Gell-Mann"
        else:
            text = f"{text} {nxt}"
    text = text.replace("\xad", "")
    return re.sub(r"\s{2,}", " ", text).strip()


def extract_pdf(path: Path, *, detail_chars: int | None = None) -> Extraction:
    """Read a PDF into an unabridged Book (internal; use `load_book`)."""
    path = Path(path)
    pymupdf.TOOLS.mupdf_display_errors(False)
    try:
        doc = pymupdf.open(path, filetype="pdf")
    except Exception as exc:  # PyMuPDF raises FileDataError, RuntimeError, ValueError …
        raise CorruptFileError(path.name) from exc
    try:
        if doc.needs_pass:
            raise EncryptedFileError(path.name)
        if doc.page_count == 0:
            raise CorruptFileError(path.name)
        book, assets = _PdfReader(doc, path, detail_chars).read()
        outline = _outline(doc, book)
    except (EncryptedFileError, CorruptFileError, NoTextError):
        doc.close()
        raise
    except Exception as exc:
        doc.close()
        logger.exception("PDF konnte nicht gelesen werden: %s", path.name)
        raise CorruptFileError(path.name) from exc
    return Extraction(book=book, assets=assets, on_close=doc.close, outline=outline)


def _outline(doc: pymupdf.Document, book: Book) -> list[OutlineEntry]:
    """Bookmarks -> blocks: the matching heading on the target page, else its first block."""
    try:
        toc = doc.get_toc(simple=True)
    except Exception:  # broken outline: detection falls back to headings
        logger.warning("Lesezeichen nicht lesbar")
        return []
    outline = []
    for level, title, page in toc:
        if not title or page < 1:
            continue
        candidates = [b for b in book.blocks if b.location and (b.location.page or 0) >= page]
        on_page = [b for b in candidates if b.location.page == page]
        wanted = normalize_title(title)
        match = next(
            (
                b
                for b in on_page
                if isinstance(b, HeadingBlock) and _same_title(normalize_title(b.text), wanted)
            ),
            None,
        )
        target = match or (candidates[0] if candidates else None)
        if target is not None:
            outline.append(OutlineEntry(title.strip(), target.id, max(1, level)))
    return outline


def _same_title(heading: str, bookmark: str) -> bool:
    """Equal, or one is the other plus more words ("Erste Lektion" / "… Die Quanten")."""
    if not heading or not bookmark:
        return False
    short, long = sorted((heading, bookmark), key=len)
    return long == short or long.startswith(short + " ")


class _PdfReader:
    def __init__(self, doc: pymupdf.Document, path: Path, detail_chars: int | None) -> None:
        self.doc = doc
        self.path = path
        self.detail_chars = detail_chars
        self.seen_images: set[object] = set()

    # --- driver -------------------------------------------------------------------------

    def read(self) -> tuple[Book, dict[str, ImageLoader]]:
        pages = [self._page_lines(page) for page in self.doc]
        all_lines = [line for lines in pages for line in lines]
        if not all_lines:
            raise NoTextError(self.path.name)
        self._measure(all_lines)
        self._remove_headers_and_footers(pages)

        items: list[_Group | _Visual] = []
        last_text: _Group | None = None
        chars_so_far = 0
        for pno, lines in enumerate(pages):
            detail = self.detail_chars is None or chars_so_far <= self.detail_chars * DETAIL_SAFETY
            visuals = self._page_visuals(pno, lines, vector=detail)
            lines = [line for line in lines if not _inside_any(line.rect, visuals)]
            groups = self._group(lines)
            self._assign_captions(groups, visuals)
            groups = [g for g in groups if g.lines]
            # Body text only (captions and table/drawing text are already removed), so the
            # cut of limit_book never lies behind the pages with full visual detection.
            chars_so_far += sum(len(g.text) + 2 for g in groups)
            if groups and last_text is not None and self._continues(last_text, groups[0]):
                last_text.lines.extend(groups.pop(0).lines)
            for group in groups:
                while visuals and visuals[0].rect.y0 < group.rect.y0:
                    items.append(visuals.pop(0))
                items.append(group)
                last_text = group
            items.extend(visuals)

        if not any(isinstance(item, _Group) for item in items):
            raise NoTextError(self.path.name)
        return self._build_book(items)

    # --- text lines ---------------------------------------------------------------------

    def _page_lines(self, page: pymupdf.Page) -> list[_Line]:
        lines: list[_Line] = []
        pending_break = False
        data = page.get_text("dict", flags=TEXT_FLAGS)
        for block in data["blocks"]:
            if block.get("type") != 0:
                continue
            for raw in block["lines"]:
                if abs(raw["dir"][1]) > 0.1:  # skip rotated text (margins, stamps)
                    continue
                text = _clean("".join(span["text"] for span in raw["spans"]))
                if not text.strip():
                    pending_break = True
                    continue
                sizes: Counter[float] = Counter()
                bold = total = 0
                for span in raw["spans"]:
                    n = len(span["text"].strip())
                    if not n:
                        continue
                    sizes[round(span["size"] * 2) / 2] += n
                    font = span["font"].lower()
                    if span["flags"] & 16 or "bold" in font or "black" in font:
                        bold += n
                    total += n
                lines.append(
                    _Line(
                        page=page.number,
                        rect=pymupdf.Rect(raw["bbox"]),
                        text=text.strip(),
                        size=sizes.most_common(1)[0][0],
                        bold=bold >= 0.6 * total,
                        break_before=pending_break,
                    )
                )
                pending_break = False
        return lines

    def _measure(self, lines: list[_Line]) -> None:
        sizes: Counter[float] = Counter()
        for line in lines:
            sizes[line.size] += len(line.text)
        self.body_size = sizes.most_common(1)[0][0]
        body = [line for line in lines if abs(line.size - self.body_size) < 0.6]
        self.left_margin = Counter(round(line.rect.x0) for line in body).most_common(1)[0][0]
        deltas = [
            b.rect.y0 - a.rect.y0
            for a, b in zip(body, body[1:], strict=False)
            if a.page == b.page and 0 < b.rect.y0 - a.rect.y0 < 3 * self.body_size
        ]
        self.pitch = statistics.median(deltas) if deltas else self.body_size * 1.2
        heading_sizes = sorted(
            {line.size for line in lines if line.size >= self.body_size * HEADING_RATIO},
            reverse=True,
        )
        self.heading_levels = {size: min(i + 1, 5) for i, size in enumerate(heading_sizes)}
        self.bold_heading_level = min(len(heading_sizes) + 1, 6)
        for line in lines:
            line.role = self._role(line)

    def _role(self, line: _Line) -> str:
        if line.size >= self.body_size * HEADING_RATIO:
            return f"heading:{line.size}"
        if line.size < self.body_size * SMALL_RATIO:
            return "small"
        return "bold" if line.bold else "body"

    def _remove_headers_and_footers(self, pages: list[list[_Line]]) -> None:
        def in_zone(line: _Line) -> bool:
            height = self.doc[line.page].rect.height
            return line.rect.y1 <= height * MARGIN_ZONE or line.rect.y0 >= height * (
                1 - MARGIN_ZONE
            )

        def norm(text: str) -> str:
            return re.sub(r"\s+", " ", re.sub(r"\d+", "#", text.lower())).strip()

        counts: Counter[str] = Counter()
        for lines in pages:
            counts.update({norm(line.text) for line in lines if in_zone(line)})
        threshold = max(2, math.ceil(0.25 * len(pages))) if len(pages) >= 2 else math.inf
        for i, lines in enumerate(pages):
            pages[i] = [
                line
                for line in lines
                if not (
                    in_zone(line)
                    and (counts[norm(line.text)] >= threshold or _PAGE_NUMBER.match(line.text))
                )
            ]

    # --- paragraphs ---------------------------------------------------------------------

    def _is_indented(self, line: _Line) -> bool:
        return line.rect.x0 > self.left_margin + 0.4 * self.body_size

    def _group(self, lines: list[_Line]) -> list[_Group]:
        groups: list[_Group] = []
        current: _Group | None = None
        for line in lines:
            if current is not None and self._same_group(current.lines[-1], line):
                current.lines.append(line)
                continue
            current = _Group(page=line.page, role=line.role, lines=[line])
            groups.append(current)
        return groups

    def _same_group(self, prev: _Line, line: _Line) -> bool:
        if line.break_before or line.role != prev.role:
            return False
        delta = line.rect.y0 - prev.rect.y0
        expected = self.pitch * prev.size / self.body_size
        if delta < -2 or delta > expected * GAP_RATIO:
            return False
        if line.rect.x0 > prev.rect.x1:  # side by side, e.g. a second column
            return False
        new_indent = line.rect.x0 - prev.rect.x0 > 0.4 * self.body_size
        return not (line.role == "body" and self._is_indented(line) and new_indent)

    def _continues(self, previous: _Group, first: _Group) -> bool:
        """A body paragraph without terminal punctuation continues on the next page."""
        line = first.lines[0]
        return (
            previous.role == "body"
            and first.role == "body"
            and first.page > previous.lines[-1].page
            and not line.break_before
            and not self._is_indented(line)
            and not previous.text.endswith(_TERMINAL)
        )

    # --- visuals ------------------------------------------------------------------------

    def _page_visuals(self, pno: int, lines: list[_Line], *, vector: bool) -> list[_Visual]:
        page = self.doc[pno]
        visuals = self._images(page)
        drawings = page.get_drawings() if vector else []
        if drawings:
            tables = self._tables(page)
            visuals += tables
            visuals += self._drawing_clusters(page, drawings, tables, visuals, lines)
        visuals.sort(key=lambda v: (v.rect.y0, v.rect.x0))
        return visuals

    def _images(self, page: pymupdf.Page) -> list[_Visual]:
        found = []
        for info in page.get_image_info(hashes=True, xrefs=True):
            rect = pymupdf.Rect(info["bbox"]) & page.rect
            if rect.is_empty or rect.width < MIN_IMAGE_POINTS or rect.height < MIN_IMAGE_POINTS:
                continue
            if info["width"] < MIN_IMAGE_PIXELS or info["height"] < MIN_IMAGE_PIXELS:
                continue
            key = info.get("digest") or ("xref", info["xref"])
            if key in self.seen_images:
                continue
            self.seen_images.add(key)
            xref = info["xref"]
            loader = (
                self._xref_loader(xref, page.number, rect)
                if xref
                else self._render_loader(page.number, rect)
            )
            found.append(_Visual(page.number, rect, "image", loader))
        return found

    def _tables(self, page: pymupdf.Page) -> list[_Visual]:
        try:
            finder = page.find_tables()
        except Exception:  # best effort: a broken table must not stop the import
            logger.warning("Tabellenerkennung fehlgeschlagen auf Seite %d", page.number + 1)
            return []
        found = []
        for table in finder.tables:
            rows = [
                [re.sub(r"\s+", " ", _clean(cell or "")).strip() for cell in row]
                for row in table.extract()
            ]
            rows = [row for row in rows if any(row)]
            if len(rows) < 2 or max(len(row) for row in rows) < 2:
                continue
            rect = pymupdf.Rect(table.bbox)
            found.append(
                _Visual(page.number, rect, "table", self._render_loader(page.number, rect), rows)
            )
        return found

    def _drawing_clusters(
        self,
        page: pymupdf.Page,
        drawings: list[dict],
        tables: list[_Visual],
        visuals: list[_Visual],
        lines: list[_Line],
    ) -> list[_Visual]:
        page_area = page.rect.width * page.rect.height
        rects = []
        for path in drawings:
            # Grow by 1 pt: straight lines have empty rects, which never "intersect".
            rect = pymupdf.Rect(path["rect"]) + (-1, -1, 1, 1)
            if rect.width * rect.height > 0.8 * page_area:
                continue  # page background
            if any(rect.intersects(t.rect + (-2, -2, 2, 2)) for t in tables):
                continue
            rects.append(rect)

        clusters: list[tuple[pymupdf.Rect, int]] = []
        for rect in rects:
            grown, count = pymupdf.Rect(rect), 1
            merged = True
            while merged:
                merged = False
                for other in clusters:
                    if (grown + (-8, -8, 8, 8)).intersects(other[0]):
                        grown |= other[0]
                        count += other[1]
                        clusters.remove(other)
                        merged = True
                        break
            clusters.append((grown, count))

        found = []
        for rect, count in clusters:
            if count < 3 or rect.width < 50 or rect.height < 30:
                continue
            if any(_overlap(rect, v.rect) > 0.5 for v in visuals):
                continue
            # Short labels right next to the drawing belong to it (axis labels, legends).
            pad = 1.5 * self.body_size
            reach = rect + (-pad, -pad, pad, pad)
            for line in lines:
                if (
                    line.size <= self.body_size
                    and len(line.text) <= 40
                    and line.rect.intersects(reach)
                ):
                    rect |= line.rect
            rect = (rect + (-4, -4, 4, 4)) & page.rect
            found.append(
                _Visual(page.number, rect, "drawing", self._render_loader(page.number, rect))
            )
        return found

    def _assign_captions(self, groups: list[_Group], visuals: list[_Visual]) -> None:
        for visual in visuals:
            pattern = _TABLE_CAPTION if visual.kind == "table" else _FIGURE_CAPTION
            best: _Group | None = None
            for group in groups:
                if not group.lines or group.page != visual.page:
                    continue
                rect = group.rect
                if min(rect.x1, visual.rect.x1) <= max(rect.x0, visual.rect.x0):
                    continue  # no horizontal overlap
                below = -4 <= rect.y0 - visual.rect.y1 <= CAPTION_DISTANCE
                above = -4 <= visual.rect.y0 - rect.y1 <= CAPTION_DISTANCE
                text = group.text
                if (below or above) and pattern.match(text):
                    best = group
                    break
                if below and group.role == "small" and visual.kind != "table" and best is None:
                    best = group
            if best is not None:
                visual.caption = best.text
                best.lines = []

    # --- image loaders ------------------------------------------------------------------

    def _render_loader(self, pno: int, rect: pymupdf.Rect) -> ImageLoader:
        doc = self.doc

        def load() -> ImageData:
            pix = doc[pno].get_pixmap(clip=rect, dpi=RENDER_DPI)
            return ImageData(pix.tobytes("png"), "png")

        return load

    def _xref_loader(self, xref: int, pno: int, rect: pymupdf.Rect) -> ImageLoader:
        doc = self.doc
        fallback = self._render_loader(pno, rect)

        def load() -> ImageData:
            try:
                info = doc.extract_image(xref) or {}
                ext = info.get("ext")
                if (
                    ext in ("png", "jpeg", "jpg")
                    and not info.get("smask")
                    and info.get("colorspace") in (1, 3)
                ):
                    return ImageData(info["image"], "png" if ext == "png" else "jpeg")
                pix = pymupdf.Pixmap(doc, xref)
                if pix.n - pix.alpha >= 4:
                    pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
                if info.get("smask") and not pix.alpha:
                    pix = pymupdf.Pixmap(pix, pymupdf.Pixmap(doc, info["smask"]))
                return ImageData(pix.tobytes("png"), "png")
            except Exception:
                logger.warning("Bild %d nicht direkt lesbar, wird gerendert", xref)
                return fallback()

        return load

    # --- book ---------------------------------------------------------------------------

    def _build_book(self, items: list[_Group | _Visual]) -> tuple[Book, dict[str, ImageLoader]]:
        blocks: list[Block] = []
        assets: dict[str, ImageLoader] = {}
        for item in items:
            block_id = f"b{len(blocks) + 1:04d}"
            if isinstance(item, _Visual):
                location = SourceLocation(page=item.page + 1, bbox=_bbox(item.rect))
                if item.kind == "table":
                    blocks.append(
                        TableBlock(
                            id=block_id, cells=item.cells, caption=item.caption, location=location
                        )
                    )
                else:
                    blocks.append(
                        FigureBlock(
                            id=block_id,
                            kind="drawing" if item.kind == "drawing" else "image",
                            caption=item.caption,
                            location=location,
                        )
                    )
                assets[block_id] = item.loader
                continue
            text = item.text
            if not text:
                continue
            location = SourceLocation(page=item.page + 1, bbox=_bbox(item.rect))
            if item.role.startswith("heading:"):
                level = self.heading_levels[float(item.role.split(":", 1)[1])]
                blocks.append(HeadingBlock(id=block_id, text=text, level=level, location=location))
            elif (
                item.role == "bold"
                and len(text) <= MAX_BOLD_HEADING_CHARS
                and not text.endswith((".", ",", ";"))
            ):
                blocks.append(
                    HeadingBlock(
                        id=block_id, text=text, level=self.bold_heading_level, location=location
                    )
                )
            else:
                blocks.append(ParagraphBlock(id=block_id, text=text, location=location))

        book = Book(
            title=self._title(),
            author=(self.doc.metadata or {}).get("author", "").strip() or None,
            language=self._language(),
            source_format=SourceFormat.PDF,
            source_name=self.path.name,
            total_chars=0,
            blocks=blocks,
        )
        return book.model_copy(update={"total_chars": book.body_chars}), assets

    def _title(self) -> str:
        title = re.sub(r"\s+", " ", (self.doc.metadata or {}).get("title", "")).strip()
        if not title or re.search(r"\.(docx?|pdf|indd|odt|tex|rtf)$", title, re.IGNORECASE):
            return self.path.stem
        return title

    def _language(self) -> str | None:
        try:
            kind, value = self.doc.xref_get_key(self.doc.pdf_catalog(), "Lang")
        except Exception:
            return None
        if kind in ("null", "") or not value:
            return None
        value = value.strip("()/ ")
        return value or None


def _bbox(rect: pymupdf.Rect) -> tuple[float, float, float, float]:
    return (round(rect.x0, 1), round(rect.y0, 1), round(rect.x1, 1), round(rect.y1, 1))


def _overlap(a: pymupdf.Rect, b: pymupdf.Rect) -> float:
    inter = a & b
    if inter.is_empty:
        return 0.0
    smaller = min(a.width * a.height, b.width * b.height) or 1.0
    return inter.width * inter.height / smaller


def _inside_any(rect: pymupdf.Rect, visuals: list[_Visual]) -> bool:
    """Text inside a table or vector drawing belongs to that visual, not to the body."""
    center = pymupdf.Point((rect.x0 + rect.x1) / 2, (rect.y0 + rect.y1) / 2)
    return any(v.kind != "image" and center in v.rect for v in visuals)
