"""Auto mode: choose voice and style to fit content and tone of the book (Task_08).

`choose_voice_and_style(profile, catalog, mode, *, client, voice=None, style=None)` asks
Gemini (cheap model, one structured call plus at most one retry) to pick from the catalog and
to give a short German reason. The answer schema is narrowed at runtime: its `enum` values
are exactly the offered voice IDs and style preset IDs, so the model cannot name anything
outside the catalog. Locale-specific Voice Library voices are only offered for books in
their language. Manual parts (`voice`, `style`) always win; they appear in the schema as the
only allowed value and are kept even if the answer is discarded.

The run must never fail because of the choice: an invalid answer (after the one retry), an
API failure or any other error leads to `fallback_choice`, a deterministic rule per book kind
(`classify_book`, `FALLBACK_RULES`). In the podcast mode (Task_09) two contrasting voices
(different gender or pitch) and one style are chosen; `second_voice` fixes speaker B like
`voice` fixes speaker A (two manual voices are never checked for contrast).
"""

from __future__ import annotations

import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Annotated, Any

from pydantic import AfterValidator, BaseModel, Field, WithJsonSchema, create_model

from book2audio import config
from book2audio.llm import (
    GeminiInvalidResponseError,
    InvalidAnswerError,
    LLMClient,
    generate_validated,
)
from book2audio.models import BookProfile, ChoiceSource, ConversionMode, VoiceChoice
from book2audio.prompts import load_prompt, render_prompt
from book2audio.voices import (
    GENDER_LABELS,
    PITCH_LABELS,
    STYLE_PRESETS,
    VOICES,
    ResolvedStyle,
    StylePreset,
    Voice,
    get_style_preset,
    get_voice,
    resolve_style,
)

logger = logging.getLogger(__name__)

MAX_REASON_CHARS = 400
NO_STYLE = "ohne Stil"  # schema value of a manual "no style" choice


@dataclass(frozen=True)
class Catalog:
    """What the auto mode may choose from (default: the whole catalog of `voices.py`)."""

    voices: tuple[Voice, ...] = VOICES
    styles: tuple[StylePreset, ...] = STYLE_PRESETS


DEFAULT_CATALOG = Catalog()


class BookKind(StrEnum):
    """Rule categories of books (deterministic, from genre/audience/non-fiction flag)."""

    NONFICTION = "nonfiction"  # Sachbuch, Ratgeber, Essay
    TEXTBOOK = "textbook"  # Lehr- und Fachbuch
    BIOGRAPHY = "biography"  # Biografie, Memoiren
    FICTION = "fiction"  # Roman, Erzählung
    CRIME = "crime"  # Krimi, Thriller, Horror
    POETRY = "poetry"  # Lyrik
    CHILDREN = "children"  # Kinder- und Jugendbuch, Märchen
    HUMOR = "humor"  # Humor, Satire


# Checked in this order against the genre (children's books also against the audience).
_KIND_PATTERNS: tuple[tuple[BookKind, re.Pattern[str], bool], ...] = (
    (BookKind.TEXTBOOK, re.compile(r"lehrbuch|fachbuch|lehrwerk|schulbuch|textbook"), False),
    (
        BookKind.CHILDREN,
        re.compile(r"kinder|jugendbuch|märchen|bilderbuch|children|kids|young adult|fairy"),
        True,
    ),
    (
        BookKind.CRIME,
        re.compile(r"krimi|thriller|detektiv|horror|spannungsroman|mystery|crime|noir|suspense"),
        False,
    ),
    (BookKind.POETRY, re.compile(r"lyrik|gedicht|poesie|poetry|poem|ballade"), False),
    (BookKind.HUMOR, re.compile(r"humor|satire|satiri|komödie|komisch|parodie|comedy"), False),
    (
        BookKind.BIOGRAPHY,
        re.compile(r"biograf|biograph|memoir|erinnerungen|lebensgeschichte"),
        False,
    ),
)

# Fallback rule per kind: (voice ID, style preset ID). Only multilingual classic voices, so
# the rule fits books in any language.
FALLBACK_RULES: dict[BookKind, tuple[str, str]] = {
    BookKind.NONFICTION: ("Rasalgethi", "sachlich-klar"),
    BookKind.TEXTBOOK: ("Sadaltager", "didaktisch"),
    BookKind.BIOGRAPHY: ("Sulafat", "warm-erzählend"),
    BookKind.FICTION: (config.DEFAULT_VOICE, config.DEFAULT_STYLE),
    BookKind.CRIME: ("Algenib", "dramatisch"),
    BookKind.POETRY: ("Achernar", "ruhig"),
    BookKind.CHILDREN: ("Leda", "lebendig"),
    BookKind.HUMOR: ("Puck", "lebendig"),
}

# Presets that fit a kind (guidance in the prompt; the live test checks the choice against it).
SUITABLE_STYLES: dict[BookKind, tuple[str, ...]] = {
    BookKind.NONFICTION: ("sachlich-klar", "didaktisch", "warm-erzählend"),
    BookKind.TEXTBOOK: ("didaktisch", "sachlich-klar"),
    BookKind.BIOGRAPHY: ("warm-erzählend", "ruhig", "sachlich-klar"),
    BookKind.FICTION: ("warm-erzählend", "lebendig", "dramatisch", "ruhig"),
    BookKind.CRIME: ("dramatisch", "warm-erzählend"),
    BookKind.POETRY: ("ruhig", "warm-erzählend"),
    BookKind.CHILDREN: ("lebendig", "warm-erzählend"),
    BookKind.HUMOR: ("lebendig", "warm-erzählend"),
}

# Podcast mode: host voices and partner preference (contrast in gender first).
PODCAST_FIRST_VOICE = "Kore"
PODCAST_PARTNERS: tuple[str, ...] = ("Charon", "Kore", "Puck", "Aoede", "Sadachbia", "Leda")
PODCAST_STYLES: dict[BookKind, str] = {BookKind.CRIME: "dramatisch", BookKind.POETRY: "ruhig"}
PODCAST_DEFAULT_STYLE = "lebendig"


# --- answer schemas ----------------------------------------------------------------------------


class VoiceChoiceAnswer(BaseModel):
    """Gemini's answer in the audiobook mode; narrowed to the catalog at runtime."""

    voice: str = Field(description="ID of the chosen voice, exactly as in the catalog.")
    style: str = Field(description="ID of the chosen style preset.")
    reason: str = Field(
        description="German, one or two sentences: why voice and style fit this book."
    )


class PodcastVoiceChoiceAnswer(BaseModel):
    """Gemini's answer in the podcast mode (two speakers, one style)."""

    voice: str = Field(description="ID of the first speaker's voice (host).")
    second_voice: str = Field(description="ID of the second speaker's voice, clearly different.")
    style: str = Field(description="ID of the chosen style preset for the conversation.")
    reason: str = Field(
        description="German, one or two sentences: why the voices and the style fit this book."
    )


def _one_of(values: Sequence[str], description: str) -> Any:
    """A string restricted to `values`: JSON schema `enum` plus local validation."""
    allowed = tuple(dict.fromkeys(values))

    def check(value: str) -> str:
        if value not in allowed:
            raise ValueError(f"„{value}“ ist nicht erlaubt; erlaubt: {', '.join(allowed)}")
        return value

    schema = {"type": "string", "enum": list(allowed), "description": description}
    return (Annotated[str, AfterValidator(check), WithJsonSchema(schema)], ...)


def _answer_schema(
    mode: ConversionMode,
    first_ids: Sequence[str],
    voice_ids: Sequence[str],
    style_ids: Sequence[str],
) -> type[BaseModel]:
    """Answer schema whose enums are the allowed values (a manual part: only that value)."""
    if mode is ConversionMode.PODCAST:
        return create_model(
            "PodcastVoiceChoice",
            __base__=PodcastVoiceChoiceAnswer,
            voice=_one_of(first_ids, "ID of the first speaker's voice (host)."),
            second_voice=_one_of(voice_ids, "ID of the second speaker's voice."),
            style=_one_of(style_ids, "ID of the style preset."),
        )
    return create_model(
        "VoiceChoice",
        __base__=VoiceChoiceAnswer,
        voice=_one_of(first_ids, "ID of the chosen voice."),
        style=_one_of(style_ids, "ID of the chosen style preset."),
    )


# --- rules -------------------------------------------------------------------------------------


def classify_book(profile: BookProfile) -> BookKind:
    """Deterministic rule category of a book (no Gemini call)."""
    genre = profile.genre.lower()
    audience = profile.audience.lower()
    for kind, pattern, check_audience in _KIND_PATTERNS:
        if pattern.search(genre) or (check_audience and pattern.search(audience)):
            return kind
    return BookKind.NONFICTION if profile.is_nonfiction else BookKind.FICTION


def offered_voices(voices: Sequence[Voice], language: str) -> tuple[Voice, ...]:
    """Multilingual voices always; locale voices only for books in their language."""
    primary = language.split("-")[0].lower()
    return tuple(
        v for v in voices if v.language is None or v.language.split("-")[0].lower() == primary
    )


def _pick_voice(preferred: Sequence[str], voices: Sequence[Voice]) -> Voice:
    by_id = {v.id: v for v in voices}
    for voice_id in preferred:
        if voice_id in by_id:
            return by_id[voice_id]
    if not voices:
        raise ValueError("Der Katalog enthält keine Stimme.")
    return voices[0]


def podcast_partner(first: Voice, voices: Sequence[Voice] = VOICES) -> Voice:
    """A second podcast voice that contrasts with `first` (gender, else pitch, else any)."""
    ordered = sorted(
        (v for v in voices if v.id != first.id),
        key=lambda v: PODCAST_PARTNERS.index(v.id) if v.id in PODCAST_PARTNERS else 99,
    )
    for different in (
        lambda v: v.gender != first.gender,
        lambda v: v.pitch != first.pitch,
        lambda v: True,
    ):
        for voice in ordered:
            if different(voice):
                return voice
    return first


def _style_for(preset_id: str, styles: Sequence[StylePreset]) -> ResolvedStyle:
    preset = next((p for p in styles if p.id == preset_id), None) or (styles or STYLE_PRESETS)[0]
    return ResolvedStyle(preset_id=preset.id, label=preset.label, instruction=preset.instruction)


def _manual(
    voice: Voice | None, style: ResolvedStyle | None, second_voice: Voice | None = None
) -> list[str]:
    parts = (("voice", voice), ("second_voice", second_voice), ("style", style))
    return [name for name, value in parts if value is not None]


def _book_ref(profile: BookProfile) -> str:
    subject = f", {profile.subject}" if profile.subject else ""
    return f"„{profile.genre}“{subject}"


def fallback_choice(
    profile: BookProfile,
    catalog: Catalog = DEFAULT_CATALOG,
    mode: ConversionMode = ConversionMode.AUDIOBOOK,
    *,
    voice: Voice | None = None,
    style: ResolvedStyle | None = None,
    note: str | None = None,
    second_voice: Voice | None = None,
) -> VoiceChoice:
    """Deterministic choice by book kind; manual parts are kept unchanged."""
    kind = classify_book(profile)
    voices = offered_voices(catalog.voices, profile.language)
    rule_voice, rule_style = FALLBACK_RULES[kind]
    second: Voice | None = None
    if mode is ConversionMode.PODCAST:
        if voice is not None:
            first = voice
        elif second_voice is not None:
            first = podcast_partner(second_voice, voices)
        else:
            first = _pick_voice((PODCAST_FIRST_VOICE, rule_voice), voices)
        second = second_voice or podcast_partner(first, voices)
        rule_style = PODCAST_STYLES.get(kind, PODCAST_DEFAULT_STYLE)
    else:
        first = voice or _pick_voice((rule_voice,), voices)
    chosen_style = style or _style_for(rule_style, catalog.styles)

    parts = []
    if mode is ConversionMode.PODCAST:
        names = f"{first.name} und {second.name}" if second else first.name
        parts.append(f"die Stimmen {names} als kontrastierendes Sprecherpaar")
    elif voice is None:
        parts.append(f"die Stimme {first.name} ({first.description})")
    if style is None:
        preset = get_style_preset(chosen_style.preset_id or "")
        detail = f" ({preset.description})" if preset else ""
        parts.append(f"der Stil „{chosen_style.label}“{detail}")
    reason = f"Rückfallregel für {_book_ref(profile)}: " + " und ".join(parts) + "."
    return _choice(
        mode,
        first,
        second,
        chosen_style,
        reason=reason,
        source=ChoiceSource.RULES,
        manual=_manual(voice, style, second_voice),
        kind=kind,
        note=note,
    )


def _choice(
    mode: ConversionMode,
    voice: Voice,
    second: Voice | None,
    style: ResolvedStyle,
    *,
    reason: str,
    source: ChoiceSource,
    manual: list[str],
    kind: BookKind | None,
    note: str | None = None,
) -> VoiceChoice:
    return VoiceChoice(
        mode=mode,
        auto=source is not ChoiceSource.MANUAL,
        source=source,
        manual=manual,  # type: ignore[arg-type]
        voice=voice.id,
        voice_name=voice.name,
        second_voice=second.id if second else None,
        second_voice_name=second.name if second else None,
        style=style.preset_id,
        style_label=style.label,
        style_instruction=style.instruction,
        reason=reason,
        book_kind=kind.value if kind else None,
        fallback_note=note,
    )


# --- choice with Gemini ------------------------------------------------------------------------


def _voice_line(voice: Voice) -> str:
    language = "mehrsprachig" if voice.language is None else f"nur {voice.language}"
    return (
        f"- {voice.id} | {voice.name} | {GENDER_LABELS[voice.gender]} | Tonhöhe "
        f"{PITCH_LABELS[voice.pitch]} | {voice.persona} | {voice.description} | {language}"
    )


def _fixed_style_value(style: ResolvedStyle) -> str:
    return style.preset_id or style.instruction or NO_STYLE


def _requirements(
    mode: ConversionMode,
    voice: Voice | None,
    style: ResolvedStyle | None,
    second_voice: Voice | None = None,
) -> str:
    lines = []
    if voice is not None:
        role = "Die Stimme des ersten Sprechers" if mode is ConversionMode.PODCAST else "Die Stimme"
        lines.append(
            f"- {role} ist vorgegeben: {voice.id} ({voice.description}). "
            "Gib sie unverändert zurück."
        )
    if second_voice is not None:
        lines.append(
            f"- Die Stimme des zweiten Sprechers ist vorgegeben: {second_voice.id} "
            f"({second_voice.description}). Gib sie unverändert zurück."
        )
    if style is not None:
        value = _fixed_style_value(style)
        lines.append(f"- Der Stil ist vorgegeben: „{value}“. Gib ihn unverändert zurück.")
    if not lines:
        return "Keine – wähle alles selbst."
    lines.append("- Wähle den übrigen Teil passend zum Buch und zu dieser Vorgabe.")
    return "\n".join(lines)


def _validator(mode: ConversionMode, *, check_contrast: bool = True):
    def validate(answer: Any) -> None:
        reason = answer.reason.strip()
        if not reason:
            raise InvalidAnswerError("Die Begründung ist leer.")
        if len(reason) > MAX_REASON_CHARS:
            raise InvalidAnswerError(
                f"Die Begründung ist mit {len(reason)} Zeichen zu lang (höchstens "
                f"{MAX_REASON_CHARS}, ein bis zwei Sätze)."
            )
        if mode is ConversionMode.PODCAST:
            first, second = get_voice(answer.voice), get_voice(answer.second_voice)
            if first is None or second is None or first.id == second.id:
                raise InvalidAnswerError("Die beiden Sprecher brauchen zwei verschiedene Stimmen.")
            if check_contrast and (first.gender, first.pitch) == (second.gender, second.pitch):
                raise InvalidAnswerError(
                    f"{first.id} und {second.id} klingen zu ähnlich (gleiches Geschlecht und "
                    "gleiche Tonhöhe); wähle zwei deutlich unterscheidbare Stimmen."
                )

    return validate


def choose_voice_and_style(
    profile: BookProfile,
    catalog: Catalog = DEFAULT_CATALOG,
    mode: ConversionMode = ConversionMode.AUDIOBOOK,
    *,
    client: LLMClient,
    voice: Voice | None = None,
    style: ResolvedStyle | None = None,
    second_voice: Voice | None = None,
) -> VoiceChoice:
    """Choose voice and style for the book; never raises because of Gemini.

    `voice`/`style` (and in the podcast mode `second_voice`) are manual parts (already
    resolved); they win. Without anything left to choose no call is made.
    """
    podcast = mode is ConversionMode.PODCAST
    if not podcast:
        second_voice = None
    manual = _manual(voice, style, second_voice)
    if podcast and voice is not None and second_voice is not None and style is not None:
        return _choice(
            mode,
            voice,
            second_voice,
            style,
            reason="Beide Stimmen und der Stil wurden manuell vorgegeben.",
            source=ChoiceSource.MANUAL,
            manual=manual,
            kind=None,
        )
    if not podcast and voice is not None and style is not None:
        return _choice(
            mode,
            voice,
            None,
            style,
            reason="Stimme und Stil wurden manuell vorgegeben.",
            source=ChoiceSource.MANUAL,
            manual=manual,
            kind=None,
        )

    voices = offered_voices(catalog.voices, profile.language)
    voice_ids = [v.id for v in voices]
    style_ids = [p.id for p in catalog.styles]
    first_ids = [voice.id] if voice else voice_ids
    if voice is None and second_voice is not None:
        first_ids = [v for v in voice_ids if v != second_voice.id]
    schema = _answer_schema(
        mode,
        first_ids,
        [second_voice.id] if second_voice else voice_ids,
        [_fixed_style_value(style)] if style else style_ids,
    )

    prompt = render_prompt(
        "voice_choice",
        mode="Podcast mit zwei Sprechern" if mode is ConversionMode.PODCAST else "Hörbuch",
        task=(
            "Wähle zwei deutlich unterscheidbare Stimmen und einen gemeinsamen Stil."
            if mode is ConversionMode.PODCAST
            else "Wähle eine Erzählstimme und einen Stil."
        ),
        language=profile.language,
        genre=profile.genre,
        nonfiction="ja" if profile.is_nonfiction else "nein",
        subject=profile.subject or "–",
        tone=profile.tone,
        audience=profile.audience,
        narration=profile.narration or "–",
        pace=profile.pace or "–",
        summary=profile.summary,
        voices="\n".join(_voice_line(v) for v in voices),
        styles="\n".join(f"- {p.id}: {p.description}" for p in catalog.styles),
        requirements=_requirements(mode, voice, style, second_voice),
    )
    try:
        answer = generate_validated(
            client,
            prompt,
            schema,
            validate=_validator(mode, check_contrast=voice is None or second_voice is None),
            system_instruction=load_prompt("voice_choice_system"),
            model=config.MODEL_FAST,
        )
    except Exception as exc:  # the run must never fail because of the voice choice
        if isinstance(exc, GeminiInvalidResponseError):
            note = f"Gemini hat zweimal keine gültige Auswahl geliefert ({exc})"
        else:
            note = f"Die Auswahl per Gemini ist fehlgeschlagen ({exc})"
        logger.warning("Voice choice falls back to the rules: %s", note)
        return fallback_choice(
            profile, catalog, mode, voice=voice, style=style, note=note, second_voice=second_voice
        )

    first = voice or get_voice(answer.voice)
    second = (second_voice or get_voice(answer.second_voice)) if podcast else None
    chosen_style = style or resolve_style(answer.style)
    assert first is not None  # guaranteed by the schema
    logger.info("Voice choice: %s / %s – %s", first.id, chosen_style.label, answer.reason)
    return _choice(
        mode,
        first,
        second,
        chosen_style,
        reason=answer.reason.strip(),
        source=ChoiceSource.GEMINI,
        manual=manual,
        kind=classify_book(profile),
    )
