"""Unified document model shared by all import formats and pipeline stages.

A `Book` holds metadata and a flat list of blocks in reading order. Blocks are a tagged
union (`type`): headings and paragraphs carry the body text ("Fließtext"), figures and
tables carry an image file (path relative to the output directory) plus optional caption
or cells. Only headings and paragraphs count towards the optional limit (`max_chars`).

Front matter (title page, blurb, table of contents ...) is dropped before the limit is
applied; `main_text_start`, `front_matter_blocks` and `front_matter_chars` record what was
skipped. These fields are additive with defaults, so `SCHEMA_VERSION` stays 1.
"""

from __future__ import annotations

import re
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator, model_validator

SCHEMA_VERSION = 1

# Body text is the text of all headings and paragraphs joined with this separator.
BODY_SEPARATOR = "\n\n"


class SourceFormat(StrEnum):
    PDF = "pdf"
    EPUB = "epub"
    MOBI = "mobi"


class SourceLocation(BaseModel):
    """Where a block came from in the source file (for debugging and UI hints)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    page: int | None = Field(default=None, ge=1, description="1-based page (PDF).")
    bbox: tuple[float, float, float, float] | None = Field(
        default=None, description="x0, y0, x1, y1 in PDF points on `page`."
    )
    section: str | None = Field(default=None, description="Document part, e.g. XHTML file.")


class _BlockBase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, description="Stable ID, unique within the book (b0001 …).")
    location: SourceLocation | None = None


class HeadingBlock(_BlockBase):
    type: Literal["heading"] = "heading"
    text: str
    level: int = Field(default=1, ge=1, le=6)


class ParagraphBlock(_BlockBase):
    type: Literal["paragraph"] = "paragraph"
    text: str


class FigureBlock(_BlockBase):
    type: Literal["figure"] = "figure"
    image_path: str | None = Field(
        default=None, description="POSIX path relative to the output directory."
    )
    caption: str | None = None
    kind: Literal["image", "drawing"] = Field(
        default="image", description="Embedded raster image or rendered vector drawing."
    )
    alt_text: str | None = None


class TableBlock(_BlockBase):
    type: Literal["table"] = "table"
    cells: list[list[str]] = Field(default_factory=list, description="Rows of cell texts.")
    image_path: str | None = Field(
        default=None, description="Rendered table, POSIX path relative to the output directory."
    )
    caption: str | None = None


Block = Annotated[
    HeadingBlock | ParagraphBlock | FigureBlock | TableBlock, Field(discriminator="type")
]
TextBlock = HeadingBlock | ParagraphBlock
VisualBlock = FigureBlock | TableBlock


class Book(BaseModel):
    """A (usually limited) book in reading order."""

    model_config = ConfigDict(extra="ignore")

    schema_version: int = SCHEMA_VERSION
    title: str
    author: str | None = None
    language: str | None = Field(default=None, description="BCP 47 code if known, e.g. 'de'.")
    source_format: SourceFormat
    source_name: str = Field(description="File name of the source (without directory).")
    total_chars: int = Field(ge=0, description="Body characters of the unabridged book.")
    truncated: bool = Field(default=False, description="True if body text was cut.")
    char_limit: int | None = Field(default=None, description="Limit applied by limit_book.")
    omitted_visuals: int = Field(
        default=0, ge=0, description="Figures/tables in the kept range dropped by the cap."
    )
    main_text_start: str | None = Field(
        default=None,
        description="Title of the section where the main text begins (front matter skipped).",
    )
    front_matter_blocks: int = Field(
        default=0, ge=0, description="Blocks before the main text that were skipped."
    )
    front_matter_chars: int = Field(
        default=0, ge=0, description="Body characters of the skipped front matter."
    )
    blocks: list[Block] = Field(default_factory=list)

    @model_validator(mode="after")
    def _unique_ids(self) -> Book:
        ids = [block.id for block in self.blocks]
        if len(ids) != len(set(ids)):
            raise ValueError("Block-IDs müssen eindeutig sein.")
        return self

    def text_blocks(self) -> list[TextBlock]:
        return [b for b in self.blocks if isinstance(b, HeadingBlock | ParagraphBlock)]

    def visual_blocks(self) -> list[VisualBlock]:
        return [b for b in self.blocks if isinstance(b, FigureBlock | TableBlock)]

    def get_block(self, block_id: str) -> Block:
        for block in self.blocks:
            if block.id == block_id:
                return block
        raise KeyError(block_id)

    def body_text(self) -> str:
        """Headings and paragraphs joined by BODY_SEPARATOR; the text the limit applies to."""
        return BODY_SEPARATOR.join(b.text for b in self.text_blocks())

    @computed_field  # type: ignore[prop-decorator]
    @property
    def body_chars(self) -> int:
        return len(self.body_text())

    @computed_field  # type: ignore[prop-decorator]
    @property
    def front_matter_skipped(self) -> bool:
        return self.front_matter_blocks > 0

    def to_json(self) -> str:
        return self.model_dump_json(indent=2)

    @classmethod
    def from_json(cls, data: str | bytes) -> Book:
        return cls.model_validate_json(data)

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.to_json(), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> Book:
        return cls.from_json(path.read_text(encoding="utf-8"))


# --- analysis and audiobook script (Task_05) -------------------------------------------

_LANGUAGE_RE = re.compile(r"^[a-z]{2,3}(-[a-z0-9]{2,8})*$")


class _JsonFile(BaseModel):
    """Shared JSON file helpers (UTF-8, unescaped, indented)."""

    def to_json(self) -> str:
        return self.model_dump_json(indent=2)

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.to_json(), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> Self:
        return cls.model_validate_json(path.read_text(encoding="utf-8"))


class BookProfile(_JsonFile):
    """Result of the book analysis; also the structured-output schema sent to Gemini."""

    model_config = ConfigDict(extra="forbid")

    language: str = Field(
        description="Language of the book text as ISO 639-1 code (BCP 47), e.g. 'de' or 'en'."
    )
    genre: str = Field(description="Genre, e.g. 'Populärwissenschaftliches Sachbuch', 'Roman'.")
    is_nonfiction: bool = Field(description="True for non-fiction and technical books.")
    subject: str | None = Field(
        default=None, description="Subject area for non-fiction, e.g. 'Physik'; null otherwise."
    )
    tone: str = Field(description="Tone and mood of the text in a few words.")
    audience: str = Field(description="Target audience in a few words.")
    summary: str = Field(description="Characterisation of the book in one or two sentences.")
    # Task_08 (additive, optional): features that help to choose voice and style.
    narration: str | None = Field(
        default=None,
        description="Narrative stance in a few words, e.g. 'first-person narrator, looking "
        "back' or 'explaining, addresses the reader'.",
    )
    pace: str | None = Field(
        default=None, description="Pace of the text in a few words, e.g. 'calm', 'fast-paced'."
    )

    @field_validator("language")
    @classmethod
    def _normalize_language(cls, value: str) -> str:
        code = value.strip().lower().replace("_", "-")
        if not _LANGUAGE_RE.match(code):
            raise ValueError(f"Kein Sprachcode nach BCP 47: {value!r}")
        primary, *rest = code.split("-")
        return "-".join([primary, *(part.upper() if len(part) == 2 else part for part in rest)])


class FigureCategory(StrEnum):
    DIAGRAM = "diagram"  # chart with axes/values (bar, line, pie …)
    SCHEMATIC = "schematic"  # schema, process, map, technical drawing, infographic
    TABLE = "table"
    PHOTO = "photo"  # photo or illustration with content
    FORMULA = "formula"
    DECORATIVE = "decorative"  # cover, logo, ornament, vignette – never described


FIGURE_CATEGORY_LABELS: dict[FigureCategory, str] = {
    FigureCategory.DIAGRAM: "Diagramm",
    FigureCategory.SCHEMATIC: "Schema/Grafik",
    FigureCategory.TABLE: "Tabelle",
    FigureCategory.PHOTO: "Foto/Illustration",
    FigureCategory.FORMULA: "Formel",
    FigureCategory.DECORATIVE: "dekorativ",
}


class FigureRelevance(StrEnum):
    HIGH = "high"  # carries content the text relies on
    MEDIUM = "medium"
    LOW = "low"
    NONE = "none"  # nothing to learn from it – left out of the script


class FigureNote(BaseModel):
    """Interpretation of one figure or table (Task_06), written to `figures.json`."""

    model_config = ConfigDict(extra="forbid")

    block_id: str = Field(min_length=1)
    block_type: Literal["figure", "table"]
    category: FigureCategory
    relevance: FigureRelevance
    key_message: str = Field(default="", description="Core message in one sentence.")
    explanation: str = Field(
        default="", description="Spoken, didactic explanation; empty if not relevant."
    )
    image_sent: bool = Field(default=False, description="An image went to the vision model.")
    image_size: tuple[int, int] | None = Field(
        default=None, description="Pixel size of the image as sent (after downscaling)."
    )

    @property
    def is_relevant(self) -> bool:
        """Relevant notes become figure/table segments; the others are left out."""
        return (
            self.category is not FigureCategory.DECORATIVE
            and self.relevance is not FigureRelevance.NONE
            and bool(self.explanation.strip())
        )


class FigureReport(_JsonFile):
    """Result of the figure stage (`figures.json`)."""

    model_config = ConfigDict(extra="ignore")

    schema_version: int = SCHEMA_VERSION
    source_name: str
    max_visuals: int | None = Field(
        default=None, ge=0, description="Cap of visuals interpreted per run; None = all."
    )
    images_sent: int = Field(ge=0, description="Images sent to the vision model in this run.")
    notes: list[FigureNote] = Field(default_factory=list)
    skipped_block_ids: list[str] = Field(
        default_factory=list,
        description="Visual blocks not interpreted (over the cap, or no image and no cells).",
    )


class SegmentKind(StrEnum):
    ANNOUNCEMENT = "announcement"  # Ansage (title and author)
    TRANSITION = "transition"  # spoken heading / transition
    NARRATION = "narration"  # body text
    FIGURE = "figure"  # explanation of a figure (Task_06)
    TABLE = "table"  # explanation of a table (Task_06)


SEGMENT_LABELS: dict[SegmentKind, str] = {
    SegmentKind.ANNOUNCEMENT: "Ansage",
    SegmentKind.TRANSITION: "Überleitung",
    SegmentKind.NARRATION: "Erzähltext",
    SegmentKind.FIGURE: "Abbildung",
    SegmentKind.TABLE: "Tabelle",
}

# Segments of a script are joined with this separator (also for the length check).
SCRIPT_SEPARATOR = "\n\n"


class ScriptSegment(BaseModel):
    """One speakable piece of the audiobook script."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, description="Stable segment ID (s001, s002 …).")
    kind: SegmentKind
    text: str = Field(description="Pure spoken text; may contain sparse pause tags.")
    source_block_ids: list[str] = Field(
        default_factory=list, description="IDs of the source blocks this segment renders."
    )

    @field_validator("text")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Der Segmenttext ist leer.")
        return value


class Script(_JsonFile):
    """Audiobook script: the speakable version of the (limited) book text."""

    model_config = ConfigDict(extra="ignore")

    schema_version: int = SCHEMA_VERSION
    title: str
    author: str | None = None
    language: str
    source_name: str
    source_chars: int = Field(ge=0, description="Characters of the source the script renders.")
    max_chars: int = Field(ge=0, description="Length cap that was enforced for the script.")
    segments: list[ScriptSegment] = Field(default_factory=list)
    warnings: list[str] = Field(
        default_factory=list, description="Speakability hints that did not fail the run."
    )

    def full_text(self) -> str:
        return SCRIPT_SEPARATOR.join(segment.text for segment in self.segments)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def script_chars(self) -> int:
        return len(self.full_text())

    def to_markdown(self) -> str:
        byline = self.author or "unbekannter Autor"
        lines = [
            f"# {self.title}",
            "",
            f"{byline} · Hörbuchskript · Sprache: {self.language} · Quelle: {self.source_name} "
            f"({self.source_chars} Zeichen) · Skript: {self.script_chars} Zeichen "
            f"(höchstens {self.max_chars})",
        ]
        for segment in self.segments:
            sources = ", ".join(segment.source_block_ids)
            suffix = f" ({sources})" if sources else ""
            lines += ["", f"## {segment.id} · {SEGMENT_LABELS[segment.kind]}{suffix}", ""]
            lines.append(segment.text)
        if self.warnings:
            lines += ["", "## Hinweise", ""]
            lines += [f"- {warning}" for warning in self.warnings]
        return "\n".join(lines) + "\n"


# --- podcast script (Task_09) ----------------------------------------------------------------


class SpeakerRole(StrEnum):
    HOST = "host"  # leads, asks, sums up (speaker A)
    EXPERT = "expert"  # explains the content (speaker B)


ROLE_LABELS: dict[SpeakerRole, str] = {
    SpeakerRole.HOST: "Gastgeber",
    SpeakerRole.EXPERT: "Fachperson",
}


class PodcastSpeaker(BaseModel):
    """One of the two speakers; `name` is also the speaker label sent to the TTS."""

    model_config = ConfigDict(extra="forbid")

    role: SpeakerRole
    name: str = Field(min_length=1, description="First name in the language of the book.")


class PodcastTurn(BaseModel):
    """One turn of the conversation (never split across TTS requests)."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, description="Stable turn ID (t001, t002 …).")
    speaker: SpeakerRole
    text: str = Field(description="Pure spoken text; may contain sparse pause tags.")
    style: str | None = Field(default=None, description="Optional short delivery hint.")
    source_block_ids: list[str] = Field(
        default_factory=list, description="IDs of the source blocks this turn conveys."
    )

    @field_validator("text")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Der Text der Sprecherrunde ist leer.")
        return value


class PodcastScript(_JsonFile):
    """Podcast script: the (limited) book content as a conversation of two speakers."""

    model_config = ConfigDict(extra="ignore")

    schema_version: int = SCHEMA_VERSION
    title: str
    author: str | None = None
    language: str
    source_name: str
    source_chars: int = Field(ge=0, description="Characters of the source the dialogue conveys.")
    max_chars: int = Field(ge=0, description="Target length of the dialogue.")
    speakers: list[PodcastSpeaker]
    turns: list[PodcastTurn] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list, description="Hints that did not fail.")

    @model_validator(mode="after")
    def _two_speakers(self) -> PodcastScript:
        roles = {speaker.role for speaker in self.speakers}
        names = {speaker.name.strip().lower() for speaker in self.speakers}
        if len(self.speakers) != 2 or len(roles) != 2 or len(names) != 2:
            raise ValueError("Ein Podcast hat genau zwei Sprecher mit verschiedenen Rollen/Namen.")
        return self

    def speaker(self, role: SpeakerRole) -> PodcastSpeaker:
        return next(s for s in self.speakers if s.role is role)

    def full_text(self) -> str:
        return SCRIPT_SEPARATOR.join(turn.text for turn in self.turns)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def script_chars(self) -> int:
        return len(self.full_text())

    def to_markdown(self) -> str:
        byline = self.author or "unbekannter Autor"
        cast = " und ".join(f"{s.name} ({ROLE_LABELS[s.role]})" for s in self.speakers)
        lines = [
            f"# {self.title}",
            "",
            f"{byline} · Podcast-Skript · Sprache: {self.language} · Quelle: {self.source_name} "
            f"({self.source_chars} Zeichen) · Skript: {self.script_chars} Zeichen "
            f"(Zielwert höchstens {self.max_chars})",
            "",
            f"Sprecher: {cast}",
            "",
        ]
        for turn in self.turns:
            lines.append(f"**{self.speaker(turn.speaker).name}:** {turn.text}")
            lines.append("")
        if self.warnings:
            lines += ["## Hinweise", ""]
            lines += [f"- {warning}" for warning in self.warnings]
        return "\n".join(lines).rstrip("\n") + "\n"


# --- conversion results (Task_07) ----------------------------------------------------------


class ConversionMode(StrEnum):
    AUDIOBOOK = "audiobook"  # one narrator (Task_07)
    PODCAST = "podcast"  # two speakers; voice choice prepared in Task_08, pipeline in Task_09


class OutputFormat(StrEnum):
    MP3 = "mp3"
    WAV = "wav"


class ChoiceSource(StrEnum):
    """Who decided voice and style of a run (Task_08)."""

    GEMINI = "gemini"  # auto mode: chosen by Gemini from the catalog
    RULES = "rules"  # auto mode: deterministic fallback rules (Gemini failed or was invalid)
    MANUAL = "manual"  # everything was given by the user, nothing was chosen


ManualSetting = Literal["voice", "second_voice", "style"]


class VoiceChoice(_JsonFile):
    """Voice and style of a run with the reason (`voice_choice.json`, Task_08).

    `manual` lists the parts the user gave; `auto` is true when at least one part was chosen
    automatically. In the podcast mode (Task_09) `voice` is speaker A (host) and
    `second_voice` speaker B (expert).
    """

    model_config = ConfigDict(extra="ignore")

    schema_version: int = SCHEMA_VERSION
    mode: ConversionMode = ConversionMode.AUDIOBOOK
    auto: bool
    source: ChoiceSource
    manual: list[ManualSetting] = Field(default_factory=list)
    voice: str = Field(description="Voice ID as sent to the API.")
    voice_name: str
    second_voice: str | None = Field(default=None, description="Podcast mode: second speaker.")
    second_voice_name: str | None = None
    style: str | None = Field(default=None, description="Style preset ID; None = free/none.")
    style_label: str | None = None
    style_instruction: str | None = Field(default=None, description="Style text as sent.")
    reason: str = Field(description="German, one or two sentences, refers to the book.")
    book_kind: str | None = Field(default=None, description="Rule category of the book.")
    fallback_note: str | None = Field(
        default=None, description="Why the fallback rules were used (German)."
    )


class SpeechChunkReport(BaseModel):
    """One TTS request of a run (`speech.json`).

    Audiobook: one script segment (or a part of it). Podcast (Task_09, additive fields):
    consecutive turns (`turn_ids`, `speakers`); `per_turn` marks the turn-by-turn fallback.
    """

    model_config = ConfigDict(extra="ignore")

    id: str
    segment_id: str | None = None
    segment_kind: SegmentKind | None = None
    part: int = 1
    parts: int = 1
    turn_ids: list[str] = Field(default_factory=list)
    speakers: list[str] = Field(default_factory=list, description="Speaker names, in order.")
    per_turn: bool = False
    chars: int
    text: str
    file: str = Field(description="Raw answer as WAV, relative to the output directory.")
    raw_duration_s: float = Field(description="Duration of the answer as received.")
    duration_s: float = Field(description="Duration after trimming edge silence (used).")
    pause_after_ms: int
    attempts: int
    model: str | None = Field(default=None, description="None = primary model of the wrapper.")
    rejected: list[str] = Field(default_factory=list, description="Reasons of discarded answers.")


class SpeechReport(_JsonFile):
    """Result of the speech step (`speech.json`)."""

    model_config = ConfigDict(extra="ignore")

    schema_version: int = SCHEMA_VERSION
    mode: ConversionMode = ConversionMode.AUDIOBOOK
    voice: str = Field(description="Voice ID (podcast: speaker A, the host).")
    second_voice: str | None = Field(default=None, description="Podcast: speaker B.")
    speakers: dict[str, str] = Field(
        default_factory=dict, description="Podcast: speaker name → voice ID as sent."
    )
    style_instruction: str | None = None
    chunks: list[SpeechChunkReport] = Field(default_factory=list)


class ResultFile(BaseModel):
    model_config = ConfigDict(extra="ignore")

    # audio, script, script_md, podcast_script, podcast_script_md, book, profile,
    # voice_choice, figures, speech
    kind: str
    name: str  # relative to the output directory
    bytes: int = Field(ge=0)


class ResultSpeaker(BaseModel):
    """A podcast speaker in `result.json`: role, name and voice (Task_09)."""

    model_config = ConfigDict(extra="ignore")

    role: SpeakerRole
    role_label: str  # German, e.g. "Gastgeber"
    name: str
    voice: str
    voice_name: str


class ConversionResult(_JsonFile):
    """Summary of a finished conversion (`result.json`); read by the web API and UI."""

    model_config = ConfigDict(extra="ignore")

    schema_version: int = SCHEMA_VERSION
    title: str
    author: str | None = None
    source_name: str
    mode: ConversionMode = ConversionMode.AUDIOBOOK
    voice: str = Field(description="Voice ID as sent to the API.")
    voice_name: str
    style: str | None = Field(default=None, description="Style preset ID; None = free/none.")
    style_label: str | None = None
    style_instruction: str | None = Field(default=None, description="Style text as sent.")
    # Task_08 (additive): how voice and style came about ("So wurde vertont").
    auto: bool = Field(default=False, description="At least one part was chosen automatically.")
    choice_source: ChoiceSource = ChoiceSource.MANUAL
    choice_reason: str | None = Field(default=None, description="German reason of the choice.")
    manual: list[ManualSetting] = Field(default_factory=list, description="Parts given by hand.")
    # Task_09 (additive): podcast mode – speaker B and both speakers with roles.
    second_voice: str | None = Field(default=None, description="Podcast: voice of speaker B.")
    second_voice_name: str | None = None
    speakers: list[ResultSpeaker] = Field(
        default_factory=list, description="Podcast: host (A) and expert (B); empty otherwise."
    )
    per_turn_fallback: bool = Field(
        default=False, description="Podcast: some turns were synthesized one by one."
    )
    output_format: OutputFormat
    audio_file: str
    duration_s: float
    processed_chars: int = Field(
        description="Body characters processed (the whole book unless max_chars was set)."
    )
    total_chars: int = Field(description="Body characters of the whole book.")
    script_chars: int
    segments: int = Field(description="Script segments (podcast: speaker turns).")
    chunks: int
    tts_requests: int
    fallback_used: bool = False
    files: list[ResultFile] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    step_seconds: dict[str, float] = Field(default_factory=dict)
    created_at: str = Field(description="ISO 8601 timestamp (local time with offset).")
