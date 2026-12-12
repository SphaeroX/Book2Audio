"""The hard cost brake: keep only the first MAX_SOURCE_CHARS characters of body text."""

from __future__ import annotations

import re

from book2audio import config
from book2audio.models import (
    BODY_SEPARATOR,
    Block,
    Book,
    FigureBlock,
    HeadingBlock,
    ParagraphBlock,
    TableBlock,
)

# Sentence end: terminal punctuation, optional closing quotes/brackets, then space or end.
_SENTENCE_END = re.compile(r"[.!?…][\"'»«“”’)\]]*(?=\s|$)")
# Words before a period that do not end a sentence ("z. B.", "Dr.", "Abb."); see also digits.
_ABBREVIATION_WORDS = (
    "z b d h u a o ä bzw ca vgl usw etc dr prof nr st s abb tab kap evtl ggf inkl sog jh "
    "mio mrd bspw zb hl min max mr mrs"
)
_ABBREVIATIONS = frozenset(_ABBREVIATION_WORDS.split())


def _is_abbreviation(text: str, dot_index: int) -> bool:
    if text[dot_index] != ".":
        return False
    match = re.search(r"(\w+)$", text[:dot_index])
    if not match:
        return False
    word = match.group(1)
    return word.isdigit() or word.lower() in _ABBREVIATIONS


def _sentence_cut(text: str, budget: int) -> str:
    """Longest prefix of `text` within `budget` that ends at a sentence boundary, or ''."""
    best = ""
    for match in _SENTENCE_END.finditer(text):
        end = match.end()
        if end > budget:
            break
        if not _is_abbreviation(text, match.start()):
            best = text[:end]
    return best


def _word_cut(text: str, budget: int) -> str:
    """Longest prefix within `budget` that ends at a word boundary (fallback only)."""
    if len(text) <= budget:
        return text
    head = text[: budget + 1]
    space = head.rfind(" ")
    if space <= 0:
        return ""
    return head[:space].rstrip(" ,;:–-")


def limit_book(
    book: Book,
    max_chars: int = config.MAX_SOURCE_CHARS,
    *,
    max_visuals: int = config.MAX_VISUALS,
) -> Book:
    """Return a copy of `book` whose body text has at most `max_chars` characters.

    Blocks are kept in reading order while the body text (headings and paragraphs joined
    by BODY_SEPARATOR) fits. The first block that does not fit is cut at the last sentence
    boundary (paragraphs only; never inside a word) or dropped; everything after it is
    dropped, including figures and tables. Within the kept range at most `max_visuals`
    figures/tables survive. `max_chars` can only tighten MAX_SOURCE_CHARS, never raise it.
    """
    if not 0 < max_chars <= config.MAX_SOURCE_CHARS:
        raise ValueError(
            f"max_chars muss zwischen 1 und {config.MAX_SOURCE_CHARS} liegen, nicht {max_chars}."
        )

    kept: list[Block] = []
    used = 0
    has_text = False
    visuals = 0
    omitted = 0
    truncated = False

    for block in book.blocks:
        if isinstance(block, FigureBlock | TableBlock):
            if visuals < max_visuals:
                kept.append(block)
                visuals += 1
            else:
                omitted += 1
            continue

        assert isinstance(block, HeadingBlock | ParagraphBlock)
        separator = len(BODY_SEPARATOR) if has_text else 0
        if used + separator + len(block.text) <= max_chars:
            kept.append(block)
            used += separator + len(block.text)
            has_text = True
            continue

        truncated = True
        if isinstance(block, ParagraphBlock):
            budget = max_chars - used - separator
            cut = _sentence_cut(block.text, budget)
            if not cut and not has_text:
                cut = _word_cut(block.text, budget)
            if cut:
                kept.append(block.model_copy(update={"text": cut}))
        break

    return book.model_copy(
        update={
            "blocks": kept,
            "truncated": truncated,
            "char_limit": max_chars,
            "omitted_visuals": omitted,
        }
    )
