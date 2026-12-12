"""Turn (X)HTML from EPUB and MOBI files into a flat list of items in reading order.

The parser is built on `html.parser.HTMLParser` (standard library), which tolerates the
non-XML markup of MOBI files. It knows only what the document model needs:

* Block elements (`p`, `div`, `li`, …) delimit paragraphs; `h1`–`h6` are headings. A short
  paragraph whose text is entirely bold (MOBI style `<font size=5><b>…</b></font>`) and
  does not end like a sentence is a heading too (level from the `font size`).
* `img` and SVG `image` become images (split the paragraph); `figcaption`, elements
  with a caption-like class (`caption`, `legende`, `bildunterschrift`) and a paragraph
  right after an image in small print (`font size <= 2`) or starting with "Abb. 1" etc.
  become captions.
* Tables become rows of cells; their text is not body text.
* `br` becomes a line break, `script`/`style`/`head` are ignored, entities decoded, soft
  hyphens and zero-width characters removed. Inline elements that only contain white
  space (MOBI page markers such as `<font>&nbsp;</font>`) vanish inside words.
* Every `id` (and `a name`) is recorded as an anchor pointing at the next item, so
  navigation targets (`chapter.html#id`, `book.html#filepos123`) can be resolved.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Literal

MAX_BOLD_HEADING_CHARS = 150
MIN_IMAGE_PIXELS = 48  # images whose declared width and height are both smaller are decor
MAX_CAPTION_CHARS = 300

_BLOCK_WORDS = (
    "p div li ul ol dl dt dd blockquote pre section article header footer aside nav main "
    "figure figcaption table tr td th caption thead tbody tfoot body html hr address "
    "center h1 h2 h3 h4 h5 h6"
)
_BLOCK_TAGS = frozenset(_BLOCK_WORDS.split())
_HEADING_TAGS = {f"h{n}": n for n in range(1, 7)}
_INLINE_WORDS = (
    "a abbr b big cite code del dfn em font i ins kbd mark q s samp small span strike "
    "strong sub sup tt u var"
)
_INLINE_TAGS = frozenset(_INLINE_WORDS.split())
_BOLD_TAGS = frozenset({"b", "strong"})
_SKIP_TAGS = frozenset({"script", "style", "head", "noscript", "template"})
_VOID_TAGS = frozenset({"br", "img", "hr", "meta", "link", "input", "wbr", "image", "col"})
_CAPTION_CLASS = re.compile(r"caption|legende|legend|bildunterschrift|unterschrift", re.I)
_TERMINAL_HEADING = (".", ",", ";", ":")
_FIGURE_LABEL = re.compile(
    r"^(?:abb\.|abbildung|bild|fig\.|figure|grafik|diagramm|foto|tab\.|tabelle|table)\s*\d",
    re.IGNORECASE,
)

_MARKER = "\x00"  # content of a whitespace-only inline element
_BREAK = "\x01"  # <br>
_WHITESPACE = re.compile(r"[\s\xa0 -   　]+")
_INVISIBLE = str.maketrans({"\xad": None, "​": None, "‌": None, "﻿": None})


@dataclass
class HtmlItem:
    """One block of an HTML document."""

    kind: Literal["heading", "paragraph", "image", "table"]
    text: str = ""
    level: int = 1
    src: str | None = None
    alt: str | None = None
    caption: str | None = None
    rows: list[list[str]] = field(default_factory=list)


@dataclass
class HtmlDocument:
    title: str | None
    items: list[HtmlItem]
    anchors: dict[str, int]  # element id -> index of the item it points at


@dataclass
class _Piece:
    text: str
    bold: bool
    size: int | None


@dataclass
class _Capture:
    """Text collected for a heading, caption, table cell or the document title."""

    kind: Literal["heading", "caption", "figcaption", "cell", "tablecaption", "title"]
    tag: str
    level: int = 1
    pieces: list[_Piece] = field(default_factory=list)


@dataclass
class _Figure:
    images: list[int] = field(default_factory=list)
    caption: str | None = None


@dataclass
class _Table:
    rows: list[list[str]] = field(default_factory=list)
    caption: str | None = None
    nested: int = 0  # tables inside a cell are flattened into that cell


def clean_text(raw: str) -> str:
    """Normalise collected text: markers, invisible characters, white space, line breaks."""
    text = re.sub(rf"(?<=\w){_MARKER}+(?=\w)", "", raw).replace(_MARKER, " ")
    text = unicodedata.normalize("NFC", text.translate(_INVISIBLE))
    text = _WHITESPACE.sub(" ", text)
    text = re.sub(rf" ?{_BREAK}[ {_BREAK}]*", "\n", text)
    return text.strip(" \n")


def _join(pieces: list[_Piece]) -> str:
    return clean_text("".join(p.text for p in pieces))


def _font_size(value: str | None) -> int | None:
    if value and value.strip().isdigit():
        return int(value.strip())
    return None


def _level_for_size(size: int | None) -> int:
    if size is None:
        return 4
    if size >= 6:
        return 1
    return {5: 2, 4: 3}.get(size, 4)


def _too_small(attrs: dict[str, str | None]) -> bool:
    sizes = []
    for name in ("width", "height"):
        value = (attrs.get(name) or "").strip().removesuffix("px")
        if not value.isdigit():
            return False
        sizes.append(int(value))
    return all(size < MIN_IMAGE_PIXELS for size in sizes)


class _Parser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.items: list[HtmlItem] = []
        self.anchors: dict[str, int] = {}
        self.pending_ids: list[str] = []
        self.title: str | None = None
        self.flow: list[_Piece] = []
        self.captures: list[_Capture] = []
        self.figures: list[_Figure] = []
        self.tables: list[_Table] = []
        self.inline: list[tuple[str, list[_Piece], int]] = []
        self.skip: list[str] = []
        self.bold = 0
        self.sizes: list[int | None] = []  # one entry per open <font>

    # --- helpers --------------------------------------------------------------------------

    @property
    def pieces(self) -> list[_Piece]:
        return self.captures[-1].pieces if self.captures else self.flow

    def _in_table_outside_cell(self) -> bool:
        return bool(self.tables) and not any(c.kind == "cell" for c in self.captures)

    def _append(self, item: HtmlItem) -> None:
        for anchor in self.pending_ids:
            self.anchors.setdefault(anchor, len(self.items))
        self.pending_ids.clear()
        self.items.append(item)

    def _flush(self) -> None:
        pieces, self.flow = self.flow, []
        self.inline = [entry for entry in self.inline if entry[1] is not pieces]
        text = _join(pieces)
        if not text:
            return
        letters = [p for p in pieces if p.text.strip(f" \n\t\r\xa0{_MARKER}{_BREAK}")]
        previous = self.items[-1] if self.items else None
        small = bool(letters) and all(p.size is not None and p.size <= 2 for p in letters)
        if (
            previous is not None
            and previous.kind == "image"
            and previous.caption is None
            and len(text) <= MAX_CAPTION_CHARS
            and (small or _FIGURE_LABEL.match(text))
        ):
            previous.caption = text  # small print or "Abb. …" right below an image
            return
        bold = bool(letters) and all(p.bold for p in letters)
        if (
            bold
            and len(text) <= MAX_BOLD_HEADING_CHARS
            and "\n" not in text
            and not text.endswith(_TERMINAL_HEADING)
        ):
            sizes = [p.size for p in letters if p.size is not None]
            level = _level_for_size(max(sizes) if sizes else None)
            self._append(HtmlItem("heading", text, level=level))
        else:
            self._append(HtmlItem("paragraph", text))

    def _separate(self) -> None:
        """A block boundary: new paragraph in the flow, a space inside a capture."""
        if self.captures:
            self.pieces.append(_Piece(" ", False, None))
        elif not self.tables:
            self._flush()

    # --- start tags -----------------------------------------------------------------------

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        attributes = {name.lower(): value for name, value in attrs}
        if self.skip:
            if tag in _SKIP_TAGS and tag not in _VOID_TAGS:
                self.skip.append(tag)
            elif tag == "title" and self.skip == ["head"]:
                self.captures.append(_Capture("title", tag))
            return
        if tag in _SKIP_TAGS:
            self.skip.append(tag)
            return

        anchor = attributes.get("id") or (attributes.get("name") if tag == "a" else None)
        if anchor:
            self.pending_ids.append(anchor)

        if tag == "br":
            self.pieces.append(_Piece(_BREAK, False, None))
        elif tag in ("img", "image"):
            self._image(attributes)
        elif tag == "table":
            self._start_table()
        elif self.tables and tag in ("tr", "td", "th", "caption"):
            self._table_part(tag)
        elif tag in _HEADING_TAGS and not self.captures:
            if not self.tables:
                self._flush()
            self.captures.append(_Capture("heading", tag, level=_HEADING_TAGS[tag]))
        elif tag == "figcaption" and not self.captures:
            self._separate()
            self.captures.append(_Capture("figcaption", tag))
        elif (
            not self.captures
            and _CAPTION_CLASS.search(attributes.get("class") or "")
            and tag not in _INLINE_TAGS
        ):
            self._separate()
            self.captures.append(_Capture("caption", tag))
        elif tag in _BLOCK_TAGS or "pagebreak" in tag:
            self._separate()
            if tag == "figure":
                self.figures.append(_Figure())
        if tag in _INLINE_TAGS:
            self.inline.append((tag, self.pieces, len(self.pieces)))
            if tag in _BOLD_TAGS:
                self.bold += 1
            if tag == "font":
                self.sizes.append(_font_size(attributes.get("size")))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag.lower() not in _VOID_TAGS:
            self.handle_endtag(tag)

    def _image(self, attributes: dict[str, str | None]) -> None:
        src = attributes.get("src") or attributes.get("xlink:href") or attributes.get("href")
        if not src or _too_small(attributes):
            return
        if self.captures or self.tables:
            return  # images in headings, captions or tables are decoration
        self._flush()
        if self.figures:
            self.figures[-1].images.append(len(self.items))
        self._append(HtmlItem("image", src=src.strip(), alt=(attributes.get("alt") or None)))

    def _start_table(self) -> None:
        if self.tables and any(c.kind == "cell" for c in self.captures):
            self.tables[-1].nested += 1
            self.pieces.append(_Piece(" ", False, None))
            return
        self._flush()
        self.tables.append(_Table())

    def _table_part(self, tag: str) -> None:
        table = self.tables[-1]
        if table.nested:
            self.pieces.append(_Piece(" ", False, None))
            return
        if tag == "tr":
            self._close_cell()
            table.rows.append([])
        elif tag in ("td", "th"):
            self._close_cell()
            if not table.rows:
                table.rows.append([])
            self.captures.append(_Capture("cell", tag))
        else:
            self.captures.append(_Capture("tablecaption", tag))

    # --- end tags -------------------------------------------------------------------------

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if self.skip:
            if self.captures and self.captures[-1].kind == "title" and tag == "title":
                capture = self.captures.pop()
                self.title = _join(capture.pieces) or None
            elif tag == self.skip[-1]:
                self.skip.pop()
            return

        if tag in _INLINE_TAGS:
            self._end_inline(tag)
            return
        if self.tables and tag in ("td", "th", "tr", "caption", "table"):
            self._end_table_part(tag)
            return
        if self.captures and self.captures[-1].tag == tag:
            self._end_capture()
            return
        if tag in _BLOCK_TAGS or "pagebreak" in tag:
            self._separate()
            if tag == "figure" and self.figures and not self.captures:
                self._end_figure()

    def _end_inline(self, tag: str) -> None:
        if tag in _BOLD_TAGS:
            self.bold = max(0, self.bold - 1)
        if tag == "font" and self.sizes:
            self.sizes.pop()
        for index in range(len(self.inline) - 1, -1, -1):
            if self.inline[index][0] == tag:
                _, pieces, start = self.inline[index]
                del self.inline[index:]
                break
        else:
            return
        content = "".join(p.text for p in pieces[start:])
        if content and not content.strip(f" \n\t\r\xa0{_MARKER}"):
            del pieces[start:]
            pieces.append(_Piece(_MARKER, False, None))

    def _end_capture(self) -> None:
        capture = self.captures.pop()
        text = _join(capture.pieces)
        if capture.kind == "heading":
            if text:
                self._append(HtmlItem("heading", text, level=capture.level))
        elif capture.kind == "figcaption":
            if self.figures:
                self.figures[-1].caption = text or None
            elif text:
                self._attach_caption(text)
        elif capture.kind == "caption" and text:
            self._attach_caption(text)

    def _attach_caption(self, text: str) -> None:
        if self.items and self.items[-1].kind == "image" and self.items[-1].caption is None:
            self.items[-1].caption = text
        else:
            self._append(HtmlItem("paragraph", text))

    def _end_figure(self) -> None:
        figure = self.figures.pop()
        if figure.caption and figure.images:
            self.items[figure.images[-1]].caption = figure.caption
        elif figure.caption:
            self._append(HtmlItem("paragraph", figure.caption))

    def _close_cell(self) -> None:
        if self.captures and self.captures[-1].kind == "cell":
            capture = self.captures.pop()
            self.tables[-1].rows[-1].append(_join(capture.pieces))

    def _end_table_part(self, tag: str) -> None:
        table = self.tables[-1]
        if table.nested:
            if tag == "table":
                table.nested -= 1
            self.pieces.append(_Piece(" ", False, None))
            return
        if tag in ("td", "th"):
            self._close_cell()
        elif tag == "caption":
            if self.captures and self.captures[-1].kind == "tablecaption":
                table.caption = _join(self.captures.pop().pieces) or None
        elif tag == "tr":
            self._close_cell()
        else:  # table
            self._close_cell()
            while self.captures and self.captures[-1].kind in ("cell", "tablecaption"):
                self.captures.pop()
            self.tables.pop()
            rows = [row for row in table.rows if any(row)]
            if rows:
                self._append(HtmlItem("table", rows=rows, caption=table.caption))

    # --- text -----------------------------------------------------------------------------

    def handle_data(self, data: str) -> None:
        if self.skip:
            if self.captures and self.captures[-1].kind == "title":
                self.captures[-1].pieces.append(_Piece(data, False, None))
            return
        if self._in_table_outside_cell() and not self.captures:
            return
        size = next((s for s in reversed(self.sizes) if s is not None), None)
        self.pieces.append(_Piece(data, self.bold > 0, size))

    def close(self) -> None:
        super().close()
        while self.captures:
            capture = self.captures[-1]
            if capture.kind == "cell":
                self._close_cell()
            elif capture.kind == "tablecaption":
                self.captures.pop()
            else:
                self._end_capture()
        while self.tables:
            self._end_table_part("table")
        while self.figures:
            self._end_figure()
        self._flush()
        for anchor in self.pending_ids:
            self.anchors.setdefault(anchor, len(self.items))
        self.pending_ids.clear()


def parse_html(markup: str) -> HtmlDocument:
    """Parse an HTML/XHTML document into items in reading order."""
    parser = _Parser()
    parser.feed(markup)
    parser.close()
    return HtmlDocument(title=parser.title, items=parser.items, anchors=parser.anchors)
