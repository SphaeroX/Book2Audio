"""The conversion pipeline: e-book in, audio file out (shared by CLI and web API).

`convert(path, options, on_progress)` runs six steps with stable IDs – Einlesen (`extract`),
Analyse (`analyze`, including the choice of voice and style in the auto mode), Abbildungen
(`figures`), Hörbuchfassung (`script`), Vertonung (`speech`), Export (`export`) – and writes
every intermediate result to the output folder: `book.json`, `images/`, `profile.json`,
`voice_choice.json`, `figures.json`, `script.json`, `script.md`, `parts/<chunk>.wav`,
`speech.json`, `audiobook.<mp3|wav>` and finally `result.json`.

Podcast mode (Task_09, `ConvertOptions(mode="podcast")`): the same six steps; the analysis
step chooses two voices (speaker A = host, speaker B = expert), "Hörbuchfassung" writes the
dialogue (`podcast_script.json`, `podcast_script.md`), "Vertonung" sends multi-speaker
requests (`parts/d001.wav …`) and the export writes `podcast.<mp3|wav>`.

Progress goes to `on_progress(ProgressEvent)` with an overall percentage that only grows
(0 → 100). A `threading.Event` passed as `cancel` is checked before every step and every
TTS request; a set event ends the run with `CancelledError` (finished results stay).
Expected stage failures are raised as `ConversionError` carrying the failed step.
"""

from __future__ import annotations

import logging
import re
import shutil
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from book2audio import config
from book2audio.analyze import AnalysisError, analyze_book
from book2audio.audio import AudioFormatError, export_parts
from book2audio.cancel import raise_if_cancelled
from book2audio.config import ConfigError, Settings
from book2audio.extract import ExtractionError, load_book
from book2audio.figures import FigureError, build_figure_report, interpret_figures, script_notes
from book2audio.llm import GeminiError, LLMClient, build_llm_client
from book2audio.models import (
    ROLE_LABELS,
    ChoiceSource,
    ConversionMode,
    ConversionResult,
    OutputFormat,
    PodcastScript,
    ResultFile,
    ResultSpeaker,
    Script,
    SpeakerRole,
    SpeechChunkReport,
    SpeechReport,
    VoiceChoice,
)
from book2audio.podcast import podcast_speakers, write_podcast_script
from book2audio.rewrite import ScriptError, write_audiobook_script
from book2audio.tts import (
    ChunkAudio,
    DialogueAudio,
    PodcastSpeech,
    SpeechResult,
    TTSError,
    synthesize_podcast,
    synthesize_script,
)
from book2audio.voice_choice import choose_voice_and_style, podcast_partner
from book2audio.voices import (
    ResolvedStyle,
    Voice,
    VoiceCatalogError,
    get_voice,
    resolve_style,
    resolve_voice,
)

logger = logging.getLogger(__name__)

BOOK_JSON = "book.json"
PROFILE_JSON = "profile.json"
VOICE_CHOICE_JSON = "voice_choice.json"
FIGURES_JSON = "figures.json"
SCRIPT_JSON = "script.json"
SCRIPT_MD = "script.md"
PODCAST_SCRIPT_JSON = "podcast_script.json"
PODCAST_SCRIPT_MD = "podcast_script.md"
SPEECH_JSON = "speech.json"
RESULT_JSON = "result.json"
PARTS_DIR = "parts"
PCM_SUFFIX = ".pcm"  # trimmed PCM of a part, only until the export has read it
AUDIO_STEM = "audiobook"
PODCAST_AUDIO_STEM = "podcast"

# Silence before the first and after the last chunk of the finished audio.
LEAD_IN_MS = 300
TAIL_MS = 800


class StepId(StrEnum):
    EXTRACT = "extract"
    ANALYZE = "analyze"
    FIGURES = "figures"
    SCRIPT = "script"
    SPEECH = "speech"
    EXPORT = "export"


@dataclass(frozen=True)
class Step:
    id: StepId
    label: str  # German, as in the design ("Schritte" card)
    weight: int  # share of the overall progress in percent


STEPS: tuple[Step, ...] = (
    Step(StepId.EXTRACT, "Einlesen", 5),
    Step(StepId.ANALYZE, "Analyse", 5),
    Step(StepId.FIGURES, "Abbildungen", 10),
    Step(StepId.SCRIPT, "Hörbuchfassung", 20),
    Step(StepId.SPEECH, "Vertonung", 55),
    Step(StepId.EXPORT, "Export", 5),
)
_STEP_INDEX = {step.id: index for index, step in enumerate(STEPS)}


class ConvertOptions(BaseModel):
    """User choices of a conversion.

    Auto mode (Task_08): a part that is not given (`voice`/`style` is `None`) is chosen to fit
    the book after the analysis. A given part always wins. `auto=False` (CLI `--manual`)
    takes the design defaults (`config.DEFAULT_VOICE`/`DEFAULT_STYLE`) for missing parts
    instead. `style=""` means explicitly no style.

    Podcast mode (Task_09): `voice` is speaker A (host), `second_voice` speaker B (expert);
    both must differ. `second_voice` is only allowed in the podcast mode. With `auto=False`
    a missing voice becomes a contrasting partner of the other (or Kore).
    """

    model_config = ConfigDict(extra="forbid")

    mode: ConversionMode = ConversionMode.AUDIOBOOK
    auto: bool = Field(default=True, description="Choose missing voice/style automatically.")
    voice: str | None = Field(
        default=None, description="Voice ID (podcast: speaker A); None = auto mode."
    )
    second_voice: str | None = Field(
        default=None, description="Podcast only: voice ID of speaker B; None = auto mode."
    )
    style: str | None = Field(
        default=None,
        description="Style preset ID or free text (≤ 200); None = auto mode, '' = no style.",
    )
    output_format: OutputFormat = OutputFormat.MP3
    max_chars: int | None = Field(
        default=None,
        ge=1,
        description="Only the first N characters of body text (trial run); None = whole book.",
    )
    output_dir: Path | None = Field(
        default=None, description="Default: <BOOK2AUDIO_OUTPUT_DIR>/<file name>."
    )

    @model_validator(mode="after")
    def _second_voice_only_in_podcast(self) -> ConvertOptions:
        if self.second_voice is not None and self.mode is not ConversionMode.PODCAST:
            raise ValueError(
                "Eine zweite Stimme (Stimme B) gibt es nur im Podcast-Modus (--mode podcast)."
            )
        return self


class ProgressEvent(BaseModel):
    """One progress message; `percent` is the overall progress and never decreases."""

    model_config = ConfigDict(frozen=True)

    step: StepId
    label: str
    index: int  # 1-based position of the step
    total: int  # number of steps
    status: Literal["running", "done"]
    percent: float
    detail: str | None = None


class ConversionError(Exception):
    """A pipeline step failed; `str()` is the German message of the stage."""

    def __init__(self, step: StepId, message: str) -> None:
        super().__init__(message)
        self.step = step


_STAGE_ERRORS = (
    ExtractionError,
    GeminiError,
    ConfigError,
    AnalysisError,
    FigureError,
    ScriptError,
    TTSError,
    AudioFormatError,
)


def default_output_dir(source: Path, settings: Settings | None = None) -> Path:
    """`<output dir>/<file name without suffix, non-word characters → "-">`."""
    slug = re.sub(r"[^\w-]+", "-", Path(source).stem).strip("-") or "buch"
    return (settings or Settings()).output_dir / slug


class _Progress:
    def __init__(self, on_progress: Callable[[ProgressEvent], None] | None) -> None:
        self._callback = on_progress
        self._percent = 0.0

    def emit(self, step: StepId, status: str, fraction: float, detail: str | None) -> None:
        index = _STEP_INDEX[step]
        start = sum(s.weight for s in STEPS[:index])
        percent = round(min(100.0, start + STEPS[index].weight * fraction), 2)
        self._percent = max(self._percent, percent)
        if self._callback is not None:
            self._callback(
                ProgressEvent(
                    step=step,
                    label=STEPS[index].label,
                    index=index + 1,
                    total=len(STEPS),
                    status=status,  # type: ignore[arg-type]
                    percent=self._percent,
                    detail=detail,
                )
            )


def convert(
    path: Path,
    options: ConvertOptions | None = None,
    on_progress: Callable[[ProgressEvent], None] | None = None,
    *,
    client: LLMClient | None = None,
    settings: Settings | None = None,
    cancel: threading.Event | None = None,
) -> ConversionResult:
    """Convert an e-book into an audio file; see the module docstring for the steps.

    Invalid manual voice/style choices (also two identical podcast voices) raise
    `VoiceCatalogError` before anything is read or sent; missing parts are chosen in the
    analysis step (auto mode).
    """
    options = options or ConvertOptions()
    settings = settings or Settings()
    podcast = options.mode is ConversionMode.PODCAST
    manual = _manual_parts(options)
    out = options.output_dir or default_output_dir(path, settings)
    progress = _Progress(on_progress)
    timings: dict[str, float] = {}
    warnings: list[str] = []

    @contextmanager
    def step(step_id: StepId) -> Iterator[None]:
        raise_if_cancelled(cancel)
        progress.emit(step_id, "running", 0.0, None)
        started = time.monotonic()
        try:
            yield
        except _STAGE_ERRORS as exc:
            logger.error("Step %s failed: %s", step_id.value, exc)
            raise ConversionError(step_id, str(exc)) from exc
        except OSError as exc:
            logger.error("Step %s failed: %s", step_id.value, exc)
            raise ConversionError(
                step_id, f"Eine Datei konnte nicht gelesen oder geschrieben werden: {exc}"
            ) from exc
        finally:
            timings[step_id.value] = round(time.monotonic() - started, 2)

    with step(StepId.EXTRACT):
        _remove_old_results(out)
        max_chars = options.max_chars if options.max_chars is not None else settings.max_chars
        book = load_book(path, out, max_chars=max_chars)
        book.save(out / BOOK_JSON)
        llm = client or build_llm_client(settings)
        progress.emit(
            StepId.EXTRACT,
            "done",
            1.0,
            f"{_thousands(book.body_chars)} von {_thousands(book.total_chars)} Zeichen",
        )

    with step(StepId.ANALYZE):
        profile = analyze_book(book, client=llm)
        profile.save(out / PROFILE_JSON)
        if not manual.complete(podcast):
            what = "Stimmen und Stil" if podcast else "Stimme und Stil"
            progress.emit(StepId.ANALYZE, "running", 0.5, f"{what} werden gewählt")
        choice = choose_voice_and_style(
            profile,
            mode=options.mode,
            client=llm,
            voice=manual.voice,
            style=manual.style,
            second_voice=manual.second_voice,
        )
        choice.save(out / VOICE_CHOICE_JSON)
        if choice.source is ChoiceSource.RULES:
            what = "Stimmen und Stil" if podcast else "Stimme und Stil"
            warnings.append(
                f"{what} wurden per Regel statt per Gemini gewählt: {choice.fallback_note}"
            )
        style_label = choice.style_label or "ohne Stil"
        voices_text = (
            f"Stimmen {choice.voice_name} und {choice.second_voice_name}"
            if podcast
            else f"Stimme {choice.voice_name}"
        )
        progress.emit(
            StepId.ANALYZE, "done", 1.0, f"{profile.genre} · {voices_text}, Stil {style_label}"
        )

    with step(StepId.FIGURES):

        def figure_failed(block_id: str, error: FigureError) -> None:
            warnings.append(f"Abbildung {block_id} wurde ausgelassen: {error}")

        # Whole books: every figure; runs limited by max_chars: at most MAX_VISUALS.
        cap = None if book.char_limit is None else config.MAX_VISUALS
        notes = interpret_figures(
            book, profile, client=llm, output_dir=out, on_failure=figure_failed, max_visuals=cap
        )
        report = build_figure_report(book, notes, max_visuals=cap)
        report.save(out / FIGURES_JSON)
        explained = sum(note.is_relevant for note in notes)
        detail = f"{len(notes)} ausgewertet, {explained} erklärt" if notes else "keine Abbildungen"
        progress.emit(StepId.FIGURES, "done", 1.0, detail)

    with step(StepId.SCRIPT):

        def part_done(done: int, total: int) -> None:
            if total > 1:
                progress.emit(StepId.SCRIPT, "running", done / total, f"Teil {done} von {total}")

        parts_options = {
            "part_chars": config.SCRIPT_PART_CHARS,
            "max_workers": config.SCRIPT_MAX_WORKERS,
            "on_part_done": part_done,
            "cancel": cancel,
        }
        script: Script | PodcastScript
        if podcast:
            speakers = podcast_speakers(
                profile.language,
                get_voice(choice.voice),
                get_voice(choice.second_voice or ""),
            )
            script = write_podcast_script(
                book, profile, script_notes(notes), client=llm, speakers=speakers, **parts_options
            )
            script.save(out / PODCAST_SCRIPT_JSON)
            (out / PODCAST_SCRIPT_MD).write_text(script.to_markdown(), encoding="utf-8")
            parts_count, unit = len(script.turns), "Runden"
        else:
            script = write_audiobook_script(
                book, profile, script_notes(notes), client=llm, **parts_options
            )
            script.save(out / SCRIPT_JSON)
            (out / SCRIPT_MD).write_text(script.to_markdown(), encoding="utf-8")
            parts_count, unit = len(script.segments), "Segmente"
        warnings += script.warnings
        progress.emit(
            StepId.SCRIPT,
            "done",
            1.0,
            f"{parts_count} {unit}, {_thousands(script.script_chars)} Zeichen",
        )

    with step(StepId.SPEECH):

        def chunk_done(done: int, total: int) -> None:
            progress.emit(StepId.SPEECH, "running", done / total, f"Teil {done} von {total}")

        style = choice.style or choice.style_instruction or ""
        (out / PARTS_DIR).mkdir(parents=True, exist_ok=True)

        def store(audio: ChunkAudio | DialogueAudio) -> None:
            # Task_14: every part goes to disk at once (raw answer + trimmed PCM for the
            # export), so memory does not grow with the length of the book.
            (out / PARTS_DIR / f"{audio.chunk.id}.wav").write_bytes(audio.wav)
            (out / PARTS_DIR / f"{audio.chunk.id}{PCM_SUFFIX}").write_bytes(audio.pcm)
            audio.wav = audio.pcm = b""

        speech: SpeechResult | PodcastSpeech
        if isinstance(script, PodcastScript):
            speech = synthesize_podcast(
                script,
                client=llm,
                voices={SpeakerRole.HOST: choice.voice, SpeakerRole.EXPERT: choice.second_voice},
                style=style,
                cancel=cancel,
                on_chunk_done=chunk_done,
                on_audio=store,
            )
            _save_podcast_speech(speech, out)
            warnings += [
                f"Teil {a.chunk.id} wurde Runde für Runde mit Einzelstimmen vertont, weil die "
                "Mehrsprecher-Vertonung nicht gelang."
                for a in speech.audio
                if a.per_turn
            ]
        else:
            speech = synthesize_script(
                script,
                client=llm,
                voice=choice.voice,
                style=style,
                cancel=cancel,
                on_chunk_done=chunk_done,
                on_audio=store,
            )
            _save_speech(speech, out)
        warnings += [
            f"Teil {a.chunk.id} wurde mit dem Ausweichmodell {a.model} vertont."
            for a in speech.audio
            if a.model is not None
        ]
        progress.emit(StepId.SPEECH, "done", 1.0, f"{len(speech.audio)} Teile")

    with step(StepId.EXPORT):
        fmt = options.output_format
        audio_name = f"{PODCAST_AUDIO_STEM if podcast else AUDIO_STEM}.{fmt.value}"
        pcm_files = [
            (out / PARTS_DIR / f"{a.chunk.id}{PCM_SUFFIX}", a.chunk.pause_after_ms)
            for a in speech.audio
        ]
        duration = export_parts(
            pcm_files,
            out / audio_name,
            fmt.value,
            lead_in_ms=LEAD_IN_MS,
            tail_ms=TAIL_MS,
            title=book.title,
            author=book.author,
            bitrate_kbps=config.MP3_BITRATE_KBPS,
        )
        for pcm_file, _ in pcm_files:
            pcm_file.unlink(missing_ok=True)
        result = ConversionResult(
            title=book.title,
            author=book.author,
            source_name=book.source_name,
            mode=options.mode,
            voice=choice.voice,
            voice_name=choice.voice_name,
            style=choice.style,
            style_label=choice.style_label,
            style_instruction=choice.style_instruction,
            auto=choice.auto,
            choice_source=choice.source,
            choice_reason=choice.reason,
            manual=choice.manual,
            second_voice=choice.second_voice if podcast else None,
            second_voice_name=choice.second_voice_name if podcast else None,
            speakers=_result_speakers(script, choice) if podcast else [],
            per_turn_fallback=isinstance(speech, PodcastSpeech) and speech.per_turn_used,
            output_format=fmt,
            audio_file=audio_name,
            duration_s=round(duration, 3),
            processed_chars=book.body_chars,
            total_chars=book.total_chars,
            script_chars=script.script_chars,
            segments=parts_count,
            chunks=len(speech.audio),
            tts_requests=speech.requests,
            fallback_used=speech.fallback_used,
            files=_files(out, audio_name),
            warnings=warnings,
            step_seconds=timings,
            created_at=datetime.now().astimezone().isoformat(timespec="seconds"),
        )
    result.step_seconds = dict(timings)  # now including the export step
    result.save(out / RESULT_JSON)
    progress.emit(StepId.EXPORT, "done", 1.0, f"{audio_name}, {_minutes(duration)} Minuten")
    return result


def check_options(options: ConvertOptions) -> None:
    """Raise `VoiceCatalogError` for invalid manual choices, as `convert` would before work.

    The web API calls this before a job is queued, so mistakes are reported at once (422).
    """
    _manual_parts(options)


# --- helpers -----------------------------------------------------------------------------


@dataclass(frozen=True)
class _ManualParts:
    voice: Voice | None
    style: ResolvedStyle | None
    second_voice: Voice | None = None

    def complete(self, podcast: bool) -> bool:
        voices = self.voice is not None and (not podcast or self.second_voice is not None)
        return voices and self.style is not None


def _manual_parts(options: ConvertOptions) -> _ManualParts:
    """Resolve the given parts (raises `VoiceCatalogError`); `None` = choose automatically."""
    voice = resolve_voice(options.voice) if options.voice is not None else None
    style = resolve_style(options.style) if options.style is not None else None
    second = resolve_voice(options.second_voice) if options.second_voice is not None else None
    podcast = options.mode is ConversionMode.PODCAST
    if voice is not None and second is not None and voice.id == second.id:
        raise VoiceCatalogError(
            f"Die beiden Sprecher brauchen zwei verschiedene Stimmen (beide: {voice.id})."
        )
    if not options.auto:  # manual mode: design defaults for missing parts
        if podcast and voice is None and second is not None:
            voice = podcast_partner(second)
        voice = voice or resolve_voice(config.DEFAULT_VOICE)
        if podcast and second is None:
            second = podcast_partner(voice)
        style = style if style is not None else resolve_style(config.DEFAULT_STYLE)
    return _ManualParts(voice=voice, style=style, second_voice=second)


def _result_speakers(script: Script | PodcastScript, choice: VoiceChoice) -> list[ResultSpeaker]:
    assert isinstance(script, PodcastScript)
    voices = {
        SpeakerRole.HOST: (choice.voice, choice.voice_name),
        SpeakerRole.EXPERT: (choice.second_voice or "", choice.second_voice_name or ""),
    }
    return [
        ResultSpeaker(
            role=speaker.role,
            role_label=ROLE_LABELS[speaker.role],
            name=speaker.name,
            voice=voices[speaker.role][0],
            voice_name=voices[speaker.role][1],
        )
        for speaker in script.speakers
    ]


def _remove_old_results(out: Path) -> None:
    """Never leave results of an earlier run (either mode) next to new ones."""
    names = (
        PROFILE_JSON,
        VOICE_CHOICE_JSON,
        FIGURES_JSON,
        SCRIPT_JSON,
        SCRIPT_MD,
        PODCAST_SCRIPT_JSON,
        PODCAST_SCRIPT_MD,
        SPEECH_JSON,
        RESULT_JSON,
    )
    audio = tuple(
        f"{stem}.{fmt.value}" for stem in (AUDIO_STEM, PODCAST_AUDIO_STEM) for fmt in OutputFormat
    )
    for name in names + audio:
        (out / name).unlink(missing_ok=True)
    shutil.rmtree(out / PARTS_DIR, ignore_errors=True)


def _save_speech(speech: SpeechResult, out: Path) -> None:
    parts = out / PARTS_DIR
    parts.mkdir(parents=True, exist_ok=True)
    reports = []
    for audio in speech.audio:
        name = f"{PARTS_DIR}/{audio.chunk.id}.wav"  # written by `store` during synthesis
        reports.append(
            SpeechChunkReport(
                id=audio.chunk.id,
                segment_id=audio.chunk.segment_id,
                segment_kind=audio.chunk.segment_kind,
                part=audio.chunk.part,
                parts=audio.chunk.parts,
                chars=len(audio.chunk.text),
                text=audio.chunk.text,
                file=name,
                raw_duration_s=round(audio.raw_duration_s, 3),
                duration_s=round(audio.duration_s, 3),
                pause_after_ms=audio.chunk.pause_after_ms,
                attempts=audio.attempts,
                model=audio.model,
                rejected=audio.rejected,
            )
        )
    SpeechReport(
        voice=speech.voice.id, style_instruction=speech.style.instruction, chunks=reports
    ).save(out / SPEECH_JSON)


def _save_podcast_speech(speech: PodcastSpeech, out: Path) -> None:
    parts = out / PARTS_DIR
    parts.mkdir(parents=True, exist_ok=True)
    reports = []
    for audio in speech.audio:
        name = f"{PARTS_DIR}/{audio.chunk.id}.wav"  # written by `store` during synthesis
        reports.append(
            SpeechChunkReport(
                id=audio.chunk.id,
                turn_ids=list(audio.chunk.turn_ids),
                speakers=[line.speaker for line in audio.chunk.lines],
                per_turn=audio.per_turn,
                chars=len(audio.chunk.text),
                text=audio.chunk.text,
                file=name,
                raw_duration_s=round(audio.raw_duration_s, 3),
                duration_s=round(audio.duration_s, 3),
                pause_after_ms=audio.chunk.pause_after_ms,
                attempts=audio.attempts,
                model=audio.model,
                rejected=audio.rejected,
            )
        )
    SpeechReport(
        mode=ConversionMode.PODCAST,
        voice=speech.voice_objects[SpeakerRole.HOST].id,
        second_voice=speech.voice_objects[SpeakerRole.EXPERT].id,
        speakers=speech.voices,
        style_instruction=speech.style.instruction,
        chunks=reports,
    ).save(out / SPEECH_JSON)


def _files(out: Path, audio_name: str) -> list[ResultFile]:
    kinds = (
        ("audio", audio_name),
        ("script", SCRIPT_JSON),
        ("script_md", SCRIPT_MD),
        ("podcast_script", PODCAST_SCRIPT_JSON),
        ("podcast_script_md", PODCAST_SCRIPT_MD),
        ("book", BOOK_JSON),
        ("profile", PROFILE_JSON),
        ("voice_choice", VOICE_CHOICE_JSON),
        ("figures", FIGURES_JSON),
        ("speech", SPEECH_JSON),
    )
    return [
        ResultFile(kind=kind, name=name, bytes=(out / name).stat().st_size)
        for kind, name in kinds
        if (out / name).is_file()
    ]


def _thousands(value: int) -> str:
    return f"{value:,}".replace(",", ".")


def _minutes(seconds: float) -> str:
    total = round(seconds)
    return f"{total // 60}:{total % 60:02d}"
