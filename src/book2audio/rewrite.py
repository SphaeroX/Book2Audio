"""Audiobook script: rewrite the book text into speakable segments (one Gemini call per part).

The model gets the book text block by block (with block IDs), the book profile and the
length budget, and returns segments (`ScriptDraft`). The answer is checked locally – one
announcement first, every block rendered, order kept, only known IDs, pure spoken text,
length between `MIN_SCRIPT_RATIO` and `max_ratio` (target) of the source – and the call is
retried exactly once if a check fails. A script that stays above the target after the retry
is accepted with a warning up to `hard_ratio` (`HARD_SCRIPT_RATIO`); only above that the run
fails. Softer speakability problems (digits, abbreviations, special characters) do not fail
the run; they are recorded as `Script.warnings`.
"""

from __future__ import annotations

import logging
import re
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from pydantic import BaseModel, Field

from book2audio import config
from book2audio.cancel import raise_if_cancelled
from book2audio.llm import (
    GeminiInvalidResponseError,
    InvalidAnswerError,
    LLMClient,
    generate_validated,
)
from book2audio.models import (
    FIGURE_CATEGORY_LABELS,
    SCRIPT_SEPARATOR,
    Book,
    BookProfile,
    FigureBlock,
    FigureCategory,
    FigureNote,
    HeadingBlock,
    ParagraphBlock,
    Script,
    ScriptSegment,
    SegmentKind,
)
from book2audio.parts import CONTINUATION_MARKER, run_parts, split_into_parts
from book2audio.prompts import load_prompt, render_prompt

logger = logging.getLogger(__name__)

ALLOWED_TAGS = frozenset({"<short pause>", "<long pause>"})

_TAG = re.compile(r"<[^<>]*>")
_EDGE_PAUSES = re.compile(r"^(?:\s*<(?:short|long) pause>)+\s*|\s*(?:<(?:short|long) pause>\s*)+$")
_MARKDOWN = re.compile(r"[#*_`|~]|^\s*[-•]\s", re.MULTILINE)
_BRACKETS = re.compile(r"[()\[\]{}]")
_URL_OR_ISBN = re.compile(r"https?://|www\.|\bISBN\b", re.IGNORECASE)
_DIGITS = re.compile(r"\d+(?:[.,]\d+)*")
_ABBREVIATIONS = re.compile(
    r"(?<!\w)(?:z\.\s?B|d\.\s?h|u\.\s?a|o\.\s?ä|e\.\s?g|i\.\s?e|usw|bzw|vgl|ca|etc|ggf|evtl"
    r"|Nr|Abb|Kap|Jh|Dr|Prof|S)\."
)
_SPECIAL_CHARS = re.compile(r"[°%‰§€$£&/=+@«»„“”‚‘\"]")


class DraftSegment(BaseModel):
    """One segment as returned by the model (IDs are assigned locally)."""

    kind: SegmentKind = Field(description="announcement | transition | narration | figure | table")
    text: str = Field(description="Pure spoken text of this segment.")
    source_block_ids: list[str] = Field(
        description="IDs of the source blocks rendered by this segment; empty for the announcement."
    )


class ScriptDraft(BaseModel):
    """Structured-output schema for the rewrite call."""

    segments: list[DraftSegment]


class ScriptError(Exception):
    """Writing the audiobook script failed; German message for the user."""


class ScriptTooLongError(ScriptError):
    """The script stayed above the length cap after the retry."""


class _TooLongAnswer(InvalidAnswerError):
    """Internal: the only problem of an answer is that it exceeds the target length."""

    def __init__(self, message: str, draft: ScriptDraft, length: int) -> None:
        super().__init__(message)
        self.draft = draft
        self.length = length


@dataclass
class _Part:
    """The checked answer for one part of the book."""

    segments: list[DraftSegment]
    source_chars: int
    max_chars: int
    warnings: list[str]


def write_audiobook_script(
    book: Book,
    profile: BookProfile,
    figure_notes: Mapping[str, str | FigureNote] | None = None,
    *,
    client: LLMClient,
    max_ratio: float = config.MAX_SCRIPT_RATIO,
    min_ratio: float = config.MIN_SCRIPT_RATIO,
    hard_ratio: float | None = None,
    part_chars: int = config.SCRIPT_PART_CHARS,
    max_workers: int = config.SCRIPT_MAX_WORKERS,
    on_part_done: Callable[[int, int], None] | None = None,
    cancel: threading.Event | None = None,
) -> Script:
    """Rewrite the book text into a speakable script.

    `figure_notes` maps IDs of figure/table blocks to spoken explanations – plain strings or
    `FigureNote`s from `figures.interpret_figures` (irrelevant/decorative notes are ignored);
    visual blocks without a note are left out. The length limits apply to the body text plus
    all explanations: `max_ratio` is the target (exceeding it triggers the one retry),
    `hard_ratio` the hard cap (default `HARD_SCRIPT_RATIO`, scaled if `max_ratio` is changed).

    Whole books (Task_14) are split into parts of about `part_chars` source characters
    (`parts.split_into_parts`); every part is one Gemini call with the same checks, at most
    `max_workers` at once. Only the first part has the announcement. `on_part_done(done,
    total)` reports progress; `cancel` is checked before every part.
    """
    if hard_ratio is None:
        hard_ratio = round(max_ratio * config.HARD_SCRIPT_RATIO / config.MAX_SCRIPT_RATIO, 6)
    hard_ratio = max(hard_ratio, max_ratio)
    notes, details = check_notes(book, figure_notes or {})
    if not book.text_blocks() and not notes:
        raise ScriptError("Hörbuchfassung nicht möglich: Das Buch enthält keinen Fließtext.")
    parts = split_into_parts(book, notes, part_chars)
    total = len(parts)

    def write(index: int, part: Book) -> _Part:
        raise_if_cancelled(cancel)
        ids = {block.id for block in part.blocks}
        return _write_part(
            part,
            profile,
            {k: v for k, v in notes.items() if k in ids},
            {k: v for k, v in details.items() if k in ids},
            client=client,
            number=index + 1,
            total=total,
            max_ratio=max_ratio,
            min_ratio=min_ratio,
            hard_ratio=hard_ratio,
        )

    results = run_parts(parts, write, max_workers=max_workers, on_done=on_part_done)
    drafts = [segment for result in results for segment in result.segments]
    segments = [
        ScriptSegment(
            id=f"s{index:03d}",
            kind=segment.kind,
            text=strip_edge_pauses(segment.text),
            source_block_ids=list(segment.source_block_ids),
        )
        for index, segment in enumerate(drafts, start=1)
    ]
    script = Script(
        title=book.title,
        author=book.author,
        language=profile.language,
        source_name=book.source_name,
        source_chars=book.body_chars + sum(len(note) for note in notes.values()),
        max_chars=sum(result.max_chars for result in results),
        segments=segments,
    )
    length_warnings = [warning for result in results for warning in result.warnings]
    script.warnings = length_warnings + speakability_warnings(script)
    for warning in script.warnings:
        logger.warning("Script hint: %s", warning)
    return script


def part_note(number: int, total: int) -> str:
    """Prompt addition for whole books (empty for a book that fits into one call)."""
    if total == 1:
        return ""
    if number == 1:
        return (
            f"\n\nTeil 1 von {total}: Das Buch wird in {total} Teilen umgeschrieben. Beginne "
            "mit der Ansage; das Skript endet nach dem letzten Block dieses Teils ohne Abschluss."
        )
    return (
        f"\n\nTeil {number} von {total} {CONTINUATION_MARKER}: Dieser Teil setzt das Hörbuch "
        "fort. Kein Segment der Art announcement; beginne direkt mit dem ersten Block und ende "
        "nach dem letzten Block dieses Teils ohne Abschluss."
    )


def _write_part(
    book: Book,
    profile: BookProfile,
    notes: Mapping[str, str],
    details: Mapping[str, FigureNote],
    *,
    client: LLMClient,
    number: int,
    total: int,
    max_ratio: float,
    min_ratio: float,
    hard_ratio: float,
) -> _Part:
    where = f"Teil {number} von {total}: " if total > 1 else ""
    source_chars = book.body_chars + sum(len(note) for note in notes.values())
    max_chars = int(source_chars * max_ratio)
    hard_chars = int(source_chars * hard_ratio)
    min_chars = int(source_chars * min_ratio)
    order = _block_order(book, notes)
    announcement = number == 1

    prompt = render_prompt(
        "rewrite",
        title=book.title,
        author=book.author or "unbekannt",
        language=profile.language,
        genre=profile.genre,
        nonfiction="ja" if profile.is_nonfiction else "nein",
        subject=profile.subject or "–",
        tone=profile.tone,
        audience=profile.audience,
        summary=profile.summary,
        source_chars=source_chars,
        max_chars=max_chars,
        min_chars=min_chars,
        part_note=part_note(number, total),
        blocks=render_blocks(book, notes, details),
    )

    def validate(draft: ScriptDraft) -> None:
        _validate_draft(
            draft, order, notes, max_chars, min_chars, max_ratio, source_chars, announcement
        )

    warnings: list[str] = []
    try:
        draft = generate_validated(
            client,
            prompt,
            ScriptDraft,
            validate=validate,
            system_instruction=load_prompt("rewrite_system"),
            model=config.MODEL_TEXT,
        )
    except _TooLongAnswer as exc:
        percent = round(exc.length / source_chars * 100)
        if exc.length > hard_chars:
            raise ScriptTooLongError(
                f"{where}Die Hörbuchfassung ist zu lang geblieben: {exc.length} Zeichen sind "
                f"{percent} % der Quelle mit {source_chars} Zeichen (Zielwert "
                f"{round(max_ratio * 100)} %, harte Grenze {round(hard_ratio * 100)} % = "
                f"{hard_chars} Zeichen)."
            ) from exc
        draft = exc.draft
        warnings.append(
            f"{where}Das Skript ist mit {exc.length} Zeichen länger als der Zielwert ({percent} % "
            f"der Quelle statt höchstens {round(max_ratio * 100)} %); akzeptiert bis "
            f"{round(hard_ratio * 100)} %."
        )
        logger.warning("Script above target length accepted: %d of %d", exc.length, max_chars)
    except GeminiInvalidResponseError as exc:
        raise ScriptError(
            f"{where}Die Hörbuchfassung ist fehlgeschlagen: Gemini hat zweimal keine gültige "
            f"Antwort geliefert ({exc})"
        ) from exc
    return _Part(list(draft.segments), source_chars, max_chars, warnings)


def strip_edge_pauses(text: str) -> str:
    """Drop pause tags at the start/end of a segment; TTS adds pauses between segments."""
    return _EDGE_PAUSES.sub("", text.strip())


def speakability_warnings(script: Script) -> list[str]:
    """Soft checks on the finished script: digits, abbreviations, special characters."""
    warnings = text_warnings(script.full_text())
    announcement = next((s for s in script.segments if s.kind is SegmentKind.ANNOUNCEMENT), None)
    if announcement and script.author:
        surname = script.author.split()[-1]
        if surname.lower() not in announcement.text.lower():
            warnings.append(f"Die Ansage nennt den Autor nicht: {script.author}")
    return warnings


def text_warnings(text: str) -> list[str]:
    """Soft speakability checks on spoken text: digits, abbreviations, special characters."""
    warnings: list[str] = []
    for label, pattern in (
        ("Ziffern", _DIGITS),
        ("Abkürzungen", _ABBREVIATIONS),
        ("Sonderzeichen", _SPECIAL_CHARS),
    ):
        found = list(dict.fromkeys(match.group(0) for match in pattern.finditer(text)))
        if found:
            warnings.append(f"{label} im Skript: {', '.join(found)}")
    return warnings


# --- helpers -----------------------------------------------------------------------------


def check_notes(
    book: Book, figure_notes: Mapping[str, str | FigureNote]
) -> tuple[dict[str, str], dict[str, FigureNote]]:
    """Spoken explanations by block ID, plus the full notes where available."""
    visual_ids = {block.id for block in book.visual_blocks()}
    notes: dict[str, str] = {}
    details: dict[str, FigureNote] = {}
    for block_id, note in figure_notes.items():
        if block_id not in visual_ids:
            raise ValueError(f"Erklärung für unbekannte Abbildung/Tabelle: {block_id}")
        if isinstance(note, FigureNote):
            if not note.is_relevant:
                continue
            details[block_id] = note
            note = note.explanation
        if not note.strip():
            raise ValueError(f"Leere Erklärung für {block_id}")
        notes[block_id] = note.strip()
    return notes, details


def _block_order(book: Book, notes: Mapping[str, str]) -> dict[str, int]:
    """Reading position of every block the script has to render."""
    order: dict[str, int] = {}
    for index, block in enumerate(book.blocks):
        if isinstance(block, HeadingBlock | ParagraphBlock) or block.id in notes:
            order[block.id] = index
    return order


def render_blocks(book: Book, notes: Mapping[str, str], details: Mapping[str, FigureNote]) -> str:
    lines: list[str] = []
    for block in book.blocks:
        if isinstance(block, HeadingBlock):
            lines.append(f"[{block.id}] Überschrift (Ebene {block.level}): {block.text}")
        elif isinstance(block, ParagraphBlock):
            lines.append(f"[{block.id}] Absatz: {block.text}")
        elif block.id in notes:
            label = "Abbildung" if isinstance(block, FigureBlock) else "Tabelle"
            caption = f" (Bildunterschrift im Buch: {block.caption})" if block.caption else ""
            explanation = notes[block.id]
            note = details.get(block.id)
            if note is not None and note.category is not FigureCategory.DECORATIVE:
                label += f" ({FIGURE_CATEGORY_LABELS[note.category]})"
            core = f" – Kernaussage: {note.key_message}" if note and note.key_message else ""
            lines.append(
                f"[{block.id}] {label}{core} – gesprochene Erklärung: {explanation}{caption}"
            )
    return "\n\n".join(lines)


def _validate_draft(
    draft: ScriptDraft,
    order: Mapping[str, int],
    notes: Mapping[str, str],
    max_chars: int,
    min_chars: int,
    max_ratio: float,
    source_chars: int,
    announcement: bool = True,
) -> None:
    problems: list[str] = []
    segments = draft.segments
    if not segments:
        raise InvalidAnswerError("Das Skript enthält keine Segmente.")

    announcements = sum(s.kind is SegmentKind.ANNOUNCEMENT for s in segments)
    if not announcement:
        if announcements:
            problems.append(
                "Dieser Teil ist eine Fortsetzung: keine Ansage (kein Segment der Art "
                "announcement), direkt mit dem ersten Block beginnen."
            )
    else:
        if segments[0].kind is not SegmentKind.ANNOUNCEMENT:
            problems.append("Das erste Segment muss die Ansage (announcement) sein.")
        if announcements > 1:
            problems.append("Es darf nur eine Ansage (announcement) geben.")

    covered: set[str] = set()
    last_position = -1
    order_broken = False
    for number, segment in enumerate(segments, start=1):
        where = f"Segment {number} ({segment.kind.value})"
        text = strip_edge_pauses(segment.text)
        if not text:
            problems.append(f"{where} ist leer.")
        ids = segment.source_block_ids
        if segment.kind is not SegmentKind.ANNOUNCEMENT and not ids:
            problems.append(f"{where} hat keinen Quellblock (source_block_ids ist leer).")
        unknown = [block_id for block_id in ids if block_id not in order]
        if unknown:
            problems.append(f"{where} verweist auf unbekannte Block-IDs: {', '.join(unknown)}.")
        if segment.kind in (SegmentKind.FIGURE, SegmentKind.TABLE):
            if not ids or any(block_id not in notes for block_id in ids):
                problems.append(
                    f"{where}: Segmente der Art {segment.kind.value} sind nur für Abbildungen "
                    "oder Tabellen mit gesprochener Erklärung erlaubt."
                )
        elif any(block_id in notes for block_id in ids):
            problems.append(
                f"{where}: Abbildungen und Tabellen brauchen die Art figure bzw. table."
            )
        known = [order[block_id] for block_id in ids if block_id in order]
        if known:
            if min(known) < last_position:
                order_broken = True
            last_position = max(last_position, min(known))
        covered.update(block_id for block_id in ids if block_id in order)
        problems += text_problems(where, text)

    if order_broken:
        problems.append("Die Segmente halten die Reihenfolge der Blöcke im Buch nicht ein.")
    missing = [block_id for block_id in order if block_id not in covered]
    if missing:
        problems.append(
            f"Diese Blöcke fehlen im Skript (nicht wiedergegeben): {', '.join(missing)}."
        )

    length = len(SCRIPT_SEPARATOR.join(strip_edge_pauses(s.text) for s in segments))
    if length < min_chars:
        problems.append(
            f"Das Skript ist zu kurz: {length} Zeichen bei {source_chars} Zeichen Quelle "
            f"(mindestens etwa {min_chars}). Nicht zusammenfassen, nichts weglassen."
        )
    if problems:
        raise InvalidAnswerError(" ".join(problems))
    if length > max_chars:
        raise _TooLongAnswer(
            f"Das Skript ist zu lang: {length} Zeichen, erlaubt sind höchstens {max_chars} "
            f"({round(max_ratio * 100)} % der Quelle mit {source_chars} Zeichen), also "
            f"{length - max_chars} Zeichen zu viel. Nichts hinzufügen, nur so viel "
            "umformulieren wie fürs Hören nötig, und mit etwas Abstand unter der Grenze bleiben.",
            draft,
            length,
        )


def text_problems(where: str, text: str) -> list[str]:
    """Hard checks for pure spoken text (tags, markup, brackets, URL/ISBN); German reasons."""
    problems: list[str] = []
    bad_tags = [tag for tag in dict.fromkeys(_TAG.findall(text)) if tag not in ALLOWED_TAGS]
    if bad_tags:
        problems.append(
            f"{where} enthält nicht erlaubte Tags: {', '.join(bad_tags)} "
            "(erlaubt sind nur <short pause> und <long pause>)."
        )
    without_tags = _TAG.sub(" ", text)
    if "<" in without_tags or ">" in without_tags:
        problems.append(f"{where} enthält spitze Klammern außerhalb der Pausen-Tags.")
    if _MARKDOWN.search(without_tags):
        problems.append(f"{where} enthält Markdown oder Auszeichnungszeichen (#, *, _, `, |, ~).")
    if _BRACKETS.search(without_tags):
        problems.append(f"{where} enthält Klammern; Einschübe in den Satz auflösen.")
    if _URL_OR_ISBN.search(without_tags):
        problems.append(f"{where} enthält eine URL oder ISBN; solche Angaben weglassen.")
    return problems
