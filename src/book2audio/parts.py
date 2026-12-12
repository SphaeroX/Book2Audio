"""Split a whole book into parts for the script stage (Task_14).

Gemini rewrites a book part by part: one structured call per part keeps every answer within
the output limits and lets the local checks (completeness, order, length) work as before.
A part holds at most `max_chars` characters of source – body text (headings and paragraphs,
joined by BODY_SEPARATOR) plus the spoken explanations of its figures/tables. Cuts are made
at block boundaries, preferably before a heading once a part is half full; a part never ends
with a heading, a single block larger than `max_chars` stays whole, and a tiny last part is
merged into the one before. Parts are copies of the book with a subset of its blocks, so the
book metadata (title, author, language) is kept.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed

from book2audio.models import BODY_SEPARATOR, Block, Book, HeadingBlock, ParagraphBlock

# Marks the prompt of every part after the first (no announcement/greeting there); the fake
# client's default answers look for it too.
CONTINUATION_MARKER = "(Fortsetzung, ohne Ansage)"

# Cut before a heading once a part has reached this share of `max_chars`.
HEADING_CUT_SHARE = 0.5
# A last part below this share of `max_chars` is merged into the previous part.
MIN_LAST_PART_SHARE = 0.25


def block_chars(block: Block, notes: Mapping[str, str]) -> int:
    """Source characters of one block: its text, or the spoken note of a figure/table."""
    if isinstance(block, HeadingBlock | ParagraphBlock):
        return len(block.text)
    return len(notes.get(block.id, ""))


def part_chars(book: Book, notes: Mapping[str, str]) -> int:
    """Source characters of a part as the script stage counts them (body text plus notes)."""
    return book.body_chars + sum(len(notes[b.id]) for b in book.visual_blocks() if b.id in notes)


def split_into_parts(book: Book, notes: Mapping[str, str], max_chars: int) -> list[Book]:
    """Split `book` into parts of at most `max_chars` source characters (see module doc)."""
    if max_chars <= 0:
        raise ValueError(f"max_chars muss größer als 0 sein, nicht {max_chars}.")
    groups: list[list[Block]] = []
    current: list[Block] = []
    size = 0
    for block in book.blocks:
        chars = block_chars(block, notes)
        extra = chars + (len(BODY_SEPARATOR) if size and chars else 0)
        heading_cut = isinstance(block, HeadingBlock) and size >= max_chars * HEADING_CUT_SHARE
        if current and size and (heading_cut or size + extra > max_chars):
            carried = _trailing_headings(current)
            groups.append(current[: len(current) - len(carried)])
            current = carried
            size = sum(block_chars(b, notes) for b in carried)
            size += len(BODY_SEPARATOR) * max(0, len(carried) - 1)
            extra = chars + (len(BODY_SEPARATOR) if size and chars else 0)
        current.append(block)
        size += extra
    if current:
        groups.append(current)
    groups = [group for group in groups if group]

    if len(groups) > 1:
        last = _group_chars(groups[-1], notes)
        if last < max_chars * MIN_LAST_PART_SHARE:
            tail = groups.pop()
            groups[-1] = groups[-1] + tail
    if len(groups) == 1:
        return [book]
    return [book.model_copy(update={"blocks": group}) for group in groups]


def _trailing_headings(blocks: list[Block]) -> list[Block]:
    """Headings at the end of `blocks` (they belong to the text that follows them)."""
    count = 0
    for block in reversed(blocks):
        if not isinstance(block, HeadingBlock):
            break
        count += 1
    if count == len(blocks):  # only headings: keep them where they are
        return []
    return blocks[len(blocks) - count :] if count else []


def _group_chars(blocks: list[Block], notes: Mapping[str, str]) -> int:
    sizes = [block_chars(b, notes) for b in blocks]
    texts = [s for s in sizes if s]
    return sum(texts) + len(BODY_SEPARATOR) * max(0, len(texts) - 1)


def run_parts[T, R](
    items: Sequence[T],
    work: Callable[[int, T], R],
    *,
    max_workers: int,
    on_done: Callable[[int, int], None] | None = None,
) -> list[R]:
    """Run `work(index, item)` for every item (at most `max_workers` at once), results in order.

    `on_done(done, total)` is called in the calling thread after each finished item. The
    first exception cancels the items that have not started yet and is raised.
    """
    if len(items) == 1:
        result = work(0, items[0])
        if on_done is not None:
            on_done(1, 1)
        return [result]
    results: dict[int, R] = {}
    with ThreadPoolExecutor(max_workers=max(1, max_workers)) as pool:
        futures = {pool.submit(work, index, item): index for index, item in enumerate(items)}
        try:
            for future in as_completed(futures):
                results[futures[future]] = future.result()
                if on_done is not None:
                    on_done(len(results), len(items))
        except BaseException:
            for future in futures:
                future.cancel()
            raise
    return [results[index] for index in range(len(items))]
