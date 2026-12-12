"""Podcast script: the limited book content as a conversation of two speakers (Task_09).

`write_podcast_script(book, profile, figure_notes, *, client, speakers)` asks Gemini
(`MODEL_TEXT`, one structured call plus at most one retry) for a dialogue between a host
(leads, asks, sums up) and an expert (explains). Figure/table explanations from
`figures.interpret_figures` are the factual basis for the parts of the conversation about
them. The answer is checked locally – host greets first and names title and author, both
speakers speak, they mostly alternate, at least `MIN_PODCAST_TURNS` turns, every paragraph
and every explained figure is conveyed, only known block IDs, pure spoken text, length –
and retried once if a check fails. Length rule as in the audiobook script: target
`max_ratio` (`MAX_SCRIPT_RATIO`), accepted with a warning up to `hard_ratio`
(`HARD_SCRIPT_RATIO`), above that `PodcastTooLongError`. A floor (`PODCAST_MIN_RATIO`)
catches dialogues that skip most of the content; the dialogue may condense, so the floor is
lower than the audiobook's.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Mapping, Sequence

from pydantic import BaseModel, Field

from book2audio import config
from book2audio.llm import (
    GeminiInvalidResponseError,
    InvalidAnswerError,
    LLMClient,
    generate_validated,
)
from book2audio.models import (
    ROLE_LABELS,
    SCRIPT_SEPARATOR,
    Book,
    BookProfile,
    FigureNote,
    HeadingBlock,
    ParagraphBlock,
    PodcastScript,
    PodcastSpeaker,
    PodcastTurn,
    SpeakerRole,
)
from book2audio.prompts import load_prompt, render_prompt
from book2audio.rewrite import (
    ScriptError,
    check_notes,
    render_blocks,
    strip_edge_pauses,
    text_problems,
    text_warnings,
)
from book2audio.voices import Gender, Voice

logger = logging.getLogger(__name__)

MIN_PODCAST_TURNS = 6
MAX_SAME_SPEAKER_RUN = 2  # "mostly alternating": never three turns in a row by one speaker
MAX_TURN_STYLE_CHARS = 80
PODCAST_MIN_RATIO = 0.5
# The greeting (first turns) must name the book; title words of at least this length count.
_GREETING_TURNS = 2
_TITLE_WORD_MIN_LEN = 4
_TITLE_WORD_SHARE = 0.6

# First names per language and gender: host takes the first, expert the second, so two
# voices of the same gender still get two names. Unknown languages use the English names.
SPEAKER_NAMES: dict[str, dict[Gender, tuple[str, str]]] = {
    "de": {
        Gender.FEMALE: ("Lena", "Clara"),
        Gender.MALE: ("Jonas", "Felix"),
        Gender.NEUTRAL: ("Kim", "Alex"),
    },
    "en": {
        Gender.FEMALE: ("Emma", "Grace"),
        Gender.MALE: ("James", "Daniel"),
        Gender.NEUTRAL: ("Sam", "Alex"),
    },
}
_DEFAULT_NAME_LANGUAGE = "en"


class DraftTurn(BaseModel):
    """One turn as returned by the model (IDs are assigned locally)."""

    speaker: SpeakerRole = Field(description="host | expert")
    text: str = Field(description="Pure spoken text of this turn.")
    style: str = Field(
        default="", description="Optional short delivery hint (a few words), else empty."
    )
    source_block_ids: list[str] = Field(
        description="IDs of the source blocks whose content this turn conveys; may be empty."
    )


class PodcastDraft(BaseModel):
    """Structured-output schema for the dialogue call."""

    turns: list[DraftTurn]


class PodcastError(ScriptError):
    """Writing the podcast script failed; German message for the user."""


class PodcastTooLongError(PodcastError):
    """The dialogue stayed above the hard length cap after the retry."""


class _TooLongAnswer(InvalidAnswerError):
    def __init__(self, message: str, draft: PodcastDraft, length: int) -> None:
        super().__init__(message)
        self.draft = draft
        self.length = length


def podcast_speakers(
    language: str, host_voice: Voice | None = None, expert_voice: Voice | None = None
) -> list[PodcastSpeaker]:
    """Host and expert with first names that fit the book language and the voice genders."""
    primary = language.split("-")[0].lower()
    names = SPEAKER_NAMES.get(primary) or SPEAKER_NAMES[_DEFAULT_NAME_LANGUAGE]
    host_gender = host_voice.gender if host_voice else Gender.FEMALE
    expert_gender = expert_voice.gender if expert_voice else Gender.MALE
    host = names[host_gender][0]
    expert = names[expert_gender][1] if expert_gender == host_gender else names[expert_gender][0]
    return [
        PodcastSpeaker(role=SpeakerRole.HOST, name=host),
        PodcastSpeaker(role=SpeakerRole.EXPERT, name=expert),
    ]


def write_podcast_script(
    book: Book,
    profile: BookProfile,
    figure_notes: Mapping[str, str | FigureNote] | None = None,
    *,
    client: LLMClient,
    speakers: Sequence[PodcastSpeaker] | None = None,
    max_ratio: float = config.MAX_SCRIPT_RATIO,
    hard_ratio: float | None = None,
    min_ratio: float = PODCAST_MIN_RATIO,
) -> PodcastScript:
    """Turn the book text (plus figure explanations) into a two-speaker dialogue.

    `speakers` are host and expert (default: `podcast_speakers(profile.language)`); their
    names appear in the prompt and in the script. Length limits refer to the body text plus
    all explanations, as in `rewrite.write_audiobook_script`.
    """
    if hard_ratio is None:
        hard_ratio = round(max_ratio * config.HARD_SCRIPT_RATIO / config.MAX_SCRIPT_RATIO, 6)
    hard_ratio = max(hard_ratio, max_ratio)
    cast = list(speakers or podcast_speakers(profile.language))
    by_role = {speaker.role: speaker for speaker in cast}
    notes, details = check_notes(book, figure_notes or {})
    if not book.text_blocks() and not notes:
        raise PodcastError("Podcast nicht möglich: Das Buch enthält keinen Fließtext.")
    source_chars = book.body_chars + sum(len(note) for note in notes.values())
    max_chars = int(source_chars * max_ratio)
    hard_chars = int(source_chars * hard_ratio)
    min_chars = int(source_chars * min_ratio)
    known = _known_ids(book, notes)
    required = _required_ids(book, notes)

    prompt = render_prompt(
        "podcast",
        title=book.title,
        author=book.author or "unbekannt",
        language=profile.language,
        genre=profile.genre,
        nonfiction="ja" if profile.is_nonfiction else "nein",
        subject=profile.subject or "–",
        tone=profile.tone,
        audience=profile.audience,
        summary=profile.summary,
        host=by_role[SpeakerRole.HOST].name,
        expert=by_role[SpeakerRole.EXPERT].name,
        source_chars=source_chars,
        max_chars=max_chars,
        min_chars=min_chars,
        min_turns=MIN_PODCAST_TURNS,
        blocks=render_blocks(book, notes, details),
    )

    def validate(draft: PodcastDraft) -> None:
        _validate_draft(draft, book, known, required, max_chars, min_chars, max_ratio)

    length_warnings: list[str] = []
    try:
        draft = generate_validated(
            client,
            prompt,
            PodcastDraft,
            validate=validate,
            system_instruction=load_prompt("podcast_system"),
            model=config.MODEL_TEXT,
        )
    except _TooLongAnswer as exc:
        percent = round(exc.length / source_chars * 100)
        if exc.length > hard_chars:
            raise PodcastTooLongError(
                f"Das Podcast-Skript ist zu lang geblieben: {exc.length} Zeichen sind {percent} % "
                f"der Quelle mit {source_chars} Zeichen (Zielwert {round(max_ratio * 100)} %, "
                f"harte Grenze {round(hard_ratio * 100)} % = {hard_chars} Zeichen)."
            ) from exc
        draft = exc.draft
        length_warnings.append(
            f"Das Podcast-Skript ist mit {exc.length} Zeichen länger als der Zielwert "
            f"({percent} % der Quelle statt höchstens {round(max_ratio * 100)} %); akzeptiert "
            f"bis {round(hard_ratio * 100)} %."
        )
        logger.warning("Podcast above target length accepted: %d of %d", exc.length, max_chars)
    except GeminiInvalidResponseError as exc:
        raise PodcastError(
            f"Das Podcast-Skript ist fehlgeschlagen: Gemini hat zweimal keine gültige Antwort "
            f"geliefert ({exc})"
        ) from exc

    turns = [
        PodcastTurn(
            id=f"t{index:03d}",
            speaker=turn.speaker,
            text=strip_edge_pauses(turn.text),
            style=turn.style.strip() or None,
            source_block_ids=list(turn.source_block_ids),
        )
        for index, turn in enumerate(draft.turns, start=1)
    ]
    script = PodcastScript(
        title=book.title,
        author=book.author,
        language=profile.language,
        source_name=book.source_name,
        source_chars=source_chars,
        max_chars=max_chars,
        speakers=cast,
        turns=turns,
    )
    script.warnings = length_warnings + text_warnings(script.full_text())
    for warning in script.warnings:
        logger.warning("Podcast hint: %s", warning)
    return script


# --- helpers -----------------------------------------------------------------------------


def _known_ids(book: Book, notes: Mapping[str, str]) -> set[str]:
    return {
        block.id
        for block in book.blocks
        if isinstance(block, HeadingBlock | ParagraphBlock) or block.id in notes
    }


def _required_ids(book: Book, notes: Mapping[str, str]) -> list[str]:
    """Paragraphs and explained figures must be conveyed; headings may be left implicit."""
    return [
        block.id for block in book.blocks if isinstance(block, ParagraphBlock) or block.id in notes
    ]


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


def _names_book(greeting: str, book: Book) -> list[str]:
    problems = []
    words = set(_words(greeting))
    title_words = [w for w in _words(book.title) if len(w) >= _TITLE_WORD_MIN_LEN]
    if title_words:
        share = sum(w in words for w in title_words) / len(title_words)
        if share < _TITLE_WORD_SHARE:
            problems.append(f"Die Begrüßung nennt den Titel „{book.title}“ nicht.")
    if book.author:
        surname = _words(book.author)[-1] if _words(book.author) else ""
        if surname and surname not in words:
            problems.append(f"Die Begrüßung nennt den Autor „{book.author}“ nicht.")
    return problems


def _validate_draft(
    draft: PodcastDraft,
    book: Book,
    known: set[str],
    required: Sequence[str],
    max_chars: int,
    min_chars: int,
    max_ratio: float,
) -> None:
    turns = draft.turns
    host, expert = ROLE_LABELS[SpeakerRole.HOST], ROLE_LABELS[SpeakerRole.EXPERT]
    problems: list[str] = []
    if len(turns) < MIN_PODCAST_TURNS:
        problems.append(
            f"Der Dialog hat {len(turns)} Sprecherrunden, nötig sind mindestens "
            f"{MIN_PODCAST_TURNS}."
        )
    if turns and turns[0].speaker is not SpeakerRole.HOST:
        problems.append(f"Die erste Runde muss der {host} (host) sprechen: die Begrüßung.")
    if {turn.speaker for turn in turns} != {SpeakerRole.HOST, SpeakerRole.EXPERT}:
        problems.append(f"Im Dialog müssen beide Sprecher vorkommen ({host} und {expert}).")
    run = 1
    for before, after in zip(turns, turns[1:], strict=False):
        run = run + 1 if after.speaker is before.speaker else 1
        if run > MAX_SAME_SPEAKER_RUN:
            problems.append(
                f"Ein Sprecher spricht mehr als {MAX_SAME_SPEAKER_RUN} Runden hintereinander; "
                "die Sprecher sollen sich abwechseln."
            )
            break

    covered: set[str] = set()
    for number, turn in enumerate(turns, start=1):
        where = f"Runde {number} ({turn.speaker.value})"
        text = strip_edge_pauses(turn.text)
        if not text:
            problems.append(f"{where} ist leer.")
        problems += text_problems(where, text)
        style = turn.style.strip()
        if len(style) > MAX_TURN_STYLE_CHARS:
            problems.append(
                f"{where}: Die Stilangabe ist zu lang (höchstens {MAX_TURN_STYLE_CHARS} Zeichen)."
            )
        if "<" in style or ">" in style:
            problems.append(f"{where}: Die Stilangabe darf keine Tags enthalten.")
        unknown = [block_id for block_id in turn.source_block_ids if block_id not in known]
        if unknown:
            problems.append(f"{where} verweist auf unbekannte Block-IDs: {', '.join(unknown)}.")
        covered.update(turn.source_block_ids)

    missing = [block_id for block_id in required if block_id not in covered]
    if missing:
        problems.append(
            "Diese Blöcke kommen im Dialog nicht vor (kein source_block_ids-Verweis): "
            f"{', '.join(missing)}. Jeder Absatz und jede erklärte Abbildung gehört ins Gespräch."
        )
    greeting = " ".join(turn.text for turn in turns[:_GREETING_TURNS])
    problems += _names_book(greeting, book)

    length = len(SCRIPT_SEPARATOR.join(strip_edge_pauses(turn.text) for turn in turns))
    if length < min_chars:
        problems.append(
            f"Der Dialog ist zu kurz: {length} Zeichen (mindestens etwa {min_chars}). Den "
            "Inhalt vollständig vermitteln, nichts Wesentliches weglassen."
        )
    if problems:
        raise InvalidAnswerError(" ".join(problems))
    if length > max_chars:
        raise _TooLongAnswer(
            f"Der Dialog ist zu lang: {length} Zeichen, erlaubt sind höchstens {max_chars} "
            f"({round(max_ratio * 100)} % der Quelle), also {length - max_chars} Zeichen zu "
            "viel. Kürzere Fragen und Überleitungen, nichts hinzuerfinden, mit etwas Abstand "
            "unter der Grenze bleiben.",
            draft,
            length,
        )
