"""Figures, diagrams and tables: multimodal interpretation and spoken explanations.

Each figure/table of the (limited) book goes to the vision model in its own call – image
(downscaled), caption, cells and the surrounding text – and comes back as a `FigureNote`:
category, didactic relevance, core message and a spoken explanation that works without
seeing the picture. Decorative images (cover, logo, ornament) are recognised and get no
explanation. At most `max_visuals` blocks are interpreted per run (cost brake).

Relevant notes are handed to `write_audiobook_script` (`script_notes`), which places them at
the position of their block with a short transition.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

import pymupdf
from pydantic import BaseModel, Field

from book2audio import config
from book2audio.llm import (
    GeminiInvalidResponseError,
    ImageInput,
    InvalidAnswerError,
    LLMClient,
    generate_validated,
)
from book2audio.models import (
    Book,
    BookProfile,
    FigureBlock,
    FigureCategory,
    FigureNote,
    FigureRelevance,
    FigureReport,
    HeadingBlock,
    ParagraphBlock,
    TableBlock,
    VisualBlock,
)
from book2audio.prompts import load_prompt, render_prompt
from book2audio.rewrite import text_problems

logger = logging.getLogger(__name__)

# Characters of surrounding text given to the model before and after a figure.
CONTEXT_CHARS = 900

_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_JPEG_SIGNATURE = b"\xff\xd8\xff"

# Phrases that presuppose seeing the picture (the listener has no book in front of them).
_SEEING = re.compile(
    r"\b(?:wie (?:Sie|man|du) (?:hier |deutlich |gut |leicht |sofort )?(?:sehen|erkennen)"
    r"(?: kann| können| kannst)?|wie man sieht|sehen Sie|sieht man|siehst du|erkennen Sie"
    r"|(?:hier|oben|unten) (?:sehen|sieht|erkennt)|im Bild|auf dem Bild|auf der Abbildung"
    r"|in der Abbildung (?:sieht|erkennt|sehen)|as you can see|you can see)\b",
    re.IGNORECASE,
)


class FigureAnalysis(BaseModel):
    """Structured-output schema of one figure/table interpretation."""

    category: FigureCategory = Field(
        description="diagram | schematic | table | photo | formula | decorative"
    )
    relevance: FigureRelevance = Field(
        description="Didactic relevance for the text: high | medium | low | none"
    )
    key_message: str = Field(description="Core message in one sentence; empty if decorative.")
    explanation: str = Field(
        description="Spoken explanation for the audiobook; empty if decorative or irrelevant."
    )


class FigureError(Exception):
    """Interpreting a figure or table failed; German message for the user."""


@dataclass(frozen=True)
class PreparedImage:
    """An image ready to send, with its pixel size after downscaling."""

    image: ImageInput
    width: int
    height: int


def prepare_image(path: Path, *, max_edge: int = config.MAX_IMAGE_EDGE_PX) -> PreparedImage:
    """Read an image and shrink it to `max_edge` pixels on its longest side.

    PNG/JPEG files that are small enough, opaque and RGB/grey are sent unchanged. Everything
    else is redrawn on a white page (flattens transparency, converts CMYK) at the target size;
    JPEG stays JPEG, all other formats become PNG.
    """
    data = path.read_bytes()
    pix = pymupdf.Pixmap(data)
    width, height = pix.width, pix.height
    is_jpeg = data.startswith(_JPEG_SIGNATURE)
    plain = (data.startswith(_PNG_SIGNATURE) or is_jpeg) and not pix.alpha
    plain = plain and (pix.n - pix.alpha) in (1, 3)
    scale = min(1.0, max_edge / max(width, height))
    if plain and scale == 1.0:
        mime = "image/jpeg" if is_jpeg else "image/png"
        return PreparedImage(ImageInput(data=data, mime_type=mime), width, height)

    target_w = max(1, round(width * scale))
    target_h = max(1, round(height * scale))
    scratch = pymupdf.open()
    try:
        page = scratch.new_page(width=target_w, height=target_h)
        page.insert_image(page.rect, stream=data)
        rendered = page.get_pixmap(alpha=False)
        if is_jpeg:
            out, mime = rendered.tobytes("jpeg", jpg_quality=88), "image/jpeg"
        else:
            out, mime = rendered.tobytes("png"), "image/png"
        size = (rendered.width, rendered.height)
    finally:
        scratch.close()
    logger.info("Image %s: %dx%d px -> %dx%d px", path.name, width, height, *size)
    return PreparedImage(ImageInput(data=out, mime_type=mime), *size)


def interpret_figures(
    book: Book,
    profile: BookProfile,
    *,
    client: LLMClient,
    output_dir: Path,
    max_visuals: int | None = config.MAX_VISUALS,
    max_edge: int = config.MAX_IMAGE_EDGE_PX,
    on_failure: Callable[[str, FigureError], None] | None = None,
) -> list[FigureNote]:
    """Interpret the figures and tables of `book` (one vision call each, at most `max_visuals`;
    `None` = all of them, as for whole books since Task_14).

    Image paths are resolved relative to `output_dir` (where `load_book` wrote them). Blocks
    without a usable image are interpreted from their cells (tables) or skipped (figures).
    Raises `FigureError` if Gemini twice gives no valid answer for a block – unless
    `on_failure(block_id, error)` is given: then that block is reported and left out (it
    still counts towards `max_visuals`, a call was made for it).
    """
    notes: list[FigureNote] = []
    attempted = 0
    for block in book.visual_blocks():
        if max_visuals is not None and attempted >= max_visuals:
            logger.info(
                "Figure %s skipped: cap of %d visuals per run reached", block.id, max_visuals
            )
            continue
        prepared = _load_image(block, output_dir, max_edge)
        has_cells = isinstance(block, TableBlock) and any(
            any(c.strip() for c in row) for row in block.cells
        )
        if prepared is None and not has_cells:
            logger.warning("Figure %s skipped: no image and no cells", block.id)
            continue
        attempted += 1
        try:
            notes.append(_interpret_one(book, profile, block, prepared, client))
        except FigureError as exc:
            if on_failure is None:
                raise
            logger.warning("Figure %s left out: %s", block.id, exc)
            on_failure(block.id, exc)
    return notes


def build_figure_report(
    book: Book, notes: Iterable[FigureNote], *, max_visuals: int | None = config.MAX_VISUALS
) -> FigureReport:
    """Summary for `figures.json`: notes, number of images sent, skipped blocks."""
    notes = list(notes)
    done = {note.block_id for note in notes}
    return FigureReport(
        source_name=book.source_name,
        max_visuals=max_visuals,
        images_sent=sum(note.image_sent for note in notes),
        notes=notes,
        skipped_block_ids=[b.id for b in book.visual_blocks() if b.id not in done],
    )


def script_notes(notes: Iterable[FigureNote]) -> dict[str, FigureNote]:
    """Relevant notes by block ID, ready for `write_audiobook_script(figure_notes=…)`."""
    return {note.block_id: note for note in notes if note.is_relevant}


# --- helpers -----------------------------------------------------------------------------


def _load_image(block: VisualBlock, output_dir: Path, max_edge: int) -> PreparedImage | None:
    if not block.image_path:
        return None
    path = output_dir / block.image_path
    if not path.is_file():
        logger.warning("Image of %s not found: %s", block.id, path)
        return None
    try:
        return prepare_image(path, max_edge=max_edge)
    except (RuntimeError, ValueError) as exc:  # PyMuPDF raises these for unreadable images
        logger.warning("Image of %s unreadable (%s): %s", block.id, path, exc)
        return None


def _interpret_one(
    book: Book,
    profile: BookProfile,
    block: VisualBlock,
    prepared: PreparedImage | None,
    client: LLMClient,
) -> FigureNote:
    is_table = isinstance(block, TableBlock)
    label = "Tabelle" if is_table else "Abbildung"
    before, after, section = _context(book, block.id)
    prompt = render_prompt(
        "figures",
        title=book.title,
        author=book.author or "unbekannt",
        language=profile.language,
        genre=profile.genre,
        nonfiction="ja" if profile.is_nonfiction else "nein",
        subject=profile.subject or "–",
        audience=profile.audience,
        visual_kind=label,
        caption=block.caption or "keine",
        alt_text=(block.alt_text if isinstance(block, FigureBlock) else None) or "keiner",
        section=section or "–",
        before=before or "–",
        after=after or "–",
        cells=_render_cells(block.cells) if is_table else "–",
        image_note=(
            "Das Bild ist beigefügt."
            if prepared
            else "Es ist kein Bild verfügbar; arbeite nur mit den Zellen und dem Text."
        ),
        max_chars=config.MAX_FIGURE_EXPLANATION_CHARS,
    )
    try:
        analysis = generate_validated(
            client,
            prompt,
            FigureAnalysis,
            validate=_validate_analysis,
            images=[prepared.image] if prepared else [],
            system_instruction=load_prompt("figures_system"),
            model=config.MODEL_VISION,
        )
    except GeminiInvalidResponseError as exc:
        raise FigureError(
            f"Die Auswertung der {label} {block.id} ist fehlgeschlagen: Gemini hat zweimal "
            f"keine gültige Antwort geliefert ({exc})"
        ) from exc

    spoken = analysis.category is not FigureCategory.DECORATIVE and (
        analysis.relevance is not FigureRelevance.NONE
    )
    note = FigureNote(
        block_id=block.id,
        block_type="table" if is_table else "figure",
        category=analysis.category,
        relevance=analysis.relevance,
        key_message=analysis.key_message.strip(),
        explanation=analysis.explanation.strip() if spoken else "",
        image_sent=prepared is not None,
        image_size=(prepared.width, prepared.height) if prepared else None,
    )
    logger.info(
        "Figure %s: %s, relevance %s, %d characters",
        block.id,
        note.category.value,
        note.relevance.value,
        len(note.explanation),
    )
    return note


def _validate_analysis(analysis: FigureAnalysis) -> None:
    if analysis.category is FigureCategory.DECORATIVE or analysis.relevance is FigureRelevance.NONE:
        return
    explanation = analysis.explanation.strip()
    problems: list[str] = []
    if not explanation:
        problems.append(
            "Die gesprochene Erklärung (explanation) fehlt, obwohl die Abbildung nicht dekorativ "
            "und relevant ist."
        )
    if not analysis.key_message.strip():
        problems.append("Die Kernaussage (key_message) fehlt.")
    limit = config.MAX_FIGURE_EXPLANATION_CHARS
    if len(explanation) > limit:
        problems.append(
            f"Die Erklärung ist zu lang: {len(explanation)} Zeichen, höchstens {limit}. "
            "Auf das Wesentliche konzentrieren."
        )
    problems += text_problems("Die Erklärung", explanation)
    seeing = list(dict.fromkeys(m.group(0) for m in _SEEING.finditer(explanation)))
    if seeing:
        problems.append(
            f"Die Erklärung setzt Sehen voraus ({', '.join(seeing)}). Die Hörerin hat kein Bild "
            "vor sich: Formuliere so, dass alles allein durchs Zuhören verständlich ist."
        )
    if problems:
        raise InvalidAnswerError(" ".join(problems))


def _context(book: Book, block_id: str) -> tuple[str, str, str | None]:
    """Text before and after a block (nearest first, trimmed) and its section heading."""
    index = next(i for i, b in enumerate(book.blocks) if b.id == block_id)
    text_blocks = (HeadingBlock, ParagraphBlock)
    before_parts = [b.text for b in book.blocks[:index] if isinstance(b, text_blocks)]
    after_parts = [b.text for b in book.blocks[index + 1 :] if isinstance(b, text_blocks)]
    section = next(
        (b.text for b in reversed(book.blocks[:index]) if isinstance(b, HeadingBlock)), None
    )
    before = "\n\n".join(before_parts)
    after = "\n\n".join(after_parts)
    if len(before) > CONTEXT_CHARS:
        before = "… " + before[-CONTEXT_CHARS:].split(" ", 1)[-1]
    if len(after) > CONTEXT_CHARS:
        after = after[:CONTEXT_CHARS].rsplit(" ", 1)[0] + " …"
    return before, after, section


def _render_cells(cells: list[list[str]]) -> str:
    rows = [
        " | ".join(cell.strip() for cell in row) for row in cells if any(c.strip() for c in row)
    ]
    return "\n".join(f"Zeile {number}: {row}" for number, row in enumerate(rows, start=1))
