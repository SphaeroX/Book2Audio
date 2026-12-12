"""Speech synthesis of the audiobook script (one speaker) and the podcast (two speakers).

1. `split_script` turns the script into TTS chunks: one chunk per segment, longer segments
   are split at paragraph, then sentence, then word boundaries (pause tags stay intact).
   The pause after each chunk is decided here, because segments never carry pause tags at
   their edges (Task_05): the narration sets the pauses between segments itself.
2. `synthesize_chunks` sends every chunk through `LLMClient.synthesize_speech` with the same
   voice and the same short style, checks each answer (valid WAV in the expected format,
   duration plausible for the text, no long silent gap), retries once and then asks the
   fallback model explicitly. Network/overload retries and the automatic model fallback for
   empty answers stay in the wrapper; this module only adds checks the wrapper cannot do.
3. Podcast (Task_09): `split_dialogue` packs consecutive turns into requests of at most
   `TTS_DIALOGUE_CHUNK_CHARS` and cuts only between turns; `synthesize_dialogue_chunks`
   sends each request with both speakers (`LLMClient.synthesize_dialogue`), checks and
   retries exactly like the single-speaker path and, if the multi-speaker answers stay
   implausible or the request is rejected, falls back to synthesizing the turns of that
   request one by one with the single-speaker voices (`per_turn`).
"""

from __future__ import annotations

import logging
import re
import threading
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field

from book2audio import config
from book2audio.audio import (
    AudioFormatError,
    concat_pcm,
    longest_silence_s,
    pcm_duration_s,
    read_wav_info,
    require_expected_format,
    trim_silence,
    wav_bytes,
    wav_frames,
)
from book2audio.cancel import raise_if_cancelled
from book2audio.llm import GeminiRequestError, LLMClient, SpeechTurn
from book2audio.models import PodcastScript, Script, SegmentKind, SpeakerRole
from book2audio.voices import (
    ResolvedStyle,
    Voice,
    VoiceCatalogError,
    resolve_style,
    resolve_voice,
)

logger = logging.getLogger(__name__)

# Pauses (milliseconds of silence) inserted after a chunk.
PAUSE_WITHIN_SEGMENT_MS = 350  # a long segment split into several requests
PAUSE_PARAGRAPH_MS = 700  # between two body-text segments
PAUSE_FIGURE_MS = 1000  # before and after a figure/table explanation
PAUSE_HEADING_MS = 1100  # after the announcement, around headings/transitions
PAUSE_BETWEEN_TURNS_MS = 350  # podcast: between two requests / turns synthesized one by one

_HEADING_KINDS = {SegmentKind.ANNOUNCEMENT, SegmentKind.TRANSITION}
_FIGURE_KINDS = {SegmentKind.FIGURE, SegmentKind.TABLE}

_TAG = re.compile(r"<[^<>]*>")
_TOKEN = re.compile(r"<[^<>]*>|[^\s<]+")
_SENTENCE_END = re.compile(r"[.!?…]+[\"'»«“”’)]*(?=\s)")
_LEADING_TAGS = re.compile(r"^((?:<[^<>]*>\s*)+)")

MIN_CHUNK_CHARS = 50
# Per pause tag the answer may be this much longer than the speaking rate suggests.
_TAG_ALLOWANCE_S = {"<short pause>": 0.6, "<long pause>": 1.5}
_OTHER_TAG_ALLOWANCE_S = 1.0
# A multi-speaker answer contains natural gaps at speaker changes.
TURN_CHANGE_ALLOWANCE_S = 1.0


class TTSError(Exception):
    """Speech synthesis failed for good; German message for the user."""


@dataclass(frozen=True)
class SpeechChunk:
    """One TTS request: a segment or a part of a long segment."""

    id: str  # c001, c002 …
    segment_id: str
    segment_kind: SegmentKind
    part: int  # 1-based position within the segment
    parts: int
    text: str
    pause_after_ms: int


@dataclass
class ChunkAudio:
    """The checked audio of one chunk (PCM without header, edges trimmed)."""

    chunk: SpeechChunk
    wav: bytes  # raw answer as received (kept as intermediate result)
    pcm: bytes  # trimmed PCM, 24 kHz mono 16 bit
    raw_duration_s: float
    duration_s: float
    attempts: int
    model: str | None  # None = wrapper default (primary model, automatic fallback)
    rejected: list[str] = field(default_factory=list)  # reasons of discarded answers


# --- splitting ---------------------------------------------------------------------------


def pause_between(before: SegmentKind, after: SegmentKind) -> int:
    """Silence between two segments: longer around headings and figures."""
    if before in _HEADING_KINDS or after is SegmentKind.TRANSITION:
        return PAUSE_HEADING_MS
    if before in _FIGURE_KINDS or after in _FIGURE_KINDS:
        return PAUSE_FIGURE_MS
    return PAUSE_PARAGRAPH_MS


def split_script(script: Script, *, max_chars: int = config.TTS_CHUNK_CHARS) -> list[SpeechChunk]:
    """Chunks in reading order: one per segment, long segments split (≤ `max_chars` each)."""
    if max_chars < MIN_CHUNK_CHARS:
        raise ValueError(f"max_chars must be at least {MIN_CHUNK_CHARS}")
    chunks: list[SpeechChunk] = []
    segments = script.segments
    for index, segment in enumerate(segments):
        parts = split_text(segment.text, max_chars)
        following = segments[index + 1] if index + 1 < len(segments) else None
        for number, text in enumerate(parts, start=1):
            if number < len(parts):
                pause = PAUSE_WITHIN_SEGMENT_MS
            elif following is not None:
                pause = pause_between(segment.kind, following.kind)
            else:
                pause = 0
            chunks.append(
                SpeechChunk(
                    id=f"c{len(chunks) + 1:03d}",
                    segment_id=segment.id,
                    segment_kind=segment.kind,
                    part=number,
                    parts=len(parts),
                    text=text,
                    pause_after_ms=pause,
                )
            )
    return chunks


def split_text(text: str, max_chars: int) -> list[str]:
    """Split at paragraph, then sentence, then word boundaries; tags are never cut."""
    text = text.strip()
    if len(text) <= max_chars:
        return [text] if text else []
    pieces: list[str] = []
    for paragraph in (p.strip() for p in text.split("\n")):
        if not paragraph:
            continue
        if len(paragraph) <= max_chars:
            pieces.append(paragraph)
            continue
        sentence_parts: list[str] = []
        for sentence in _sentences(paragraph):
            if len(sentence) <= max_chars:
                sentence_parts.append(sentence)
            else:
                sentence_parts += _pack(_TOKEN.findall(sentence), max_chars, " ")
        pieces += _pack(sentence_parts, max_chars, " ")
    return _pack(pieces, max_chars, "\n")


def _sentences(paragraph: str) -> list[str]:
    sentences: list[str] = []
    start = 0
    for match in _SENTENCE_END.finditer(paragraph):
        sentences.append(paragraph[start : match.end()].strip())
        start = match.end()
    sentences.append(paragraph[start:].strip())
    merged: list[str] = []
    for sentence in filter(None, sentences):
        tags = _LEADING_TAGS.match(sentence)
        if tags and merged:  # a pause tag belongs to the sentence before it
            merged[-1] = f"{merged[-1]} {tags.group(1).strip()}"
            sentence = sentence[tags.end() :].strip()
            if not sentence:
                continue
        merged.append(sentence)
    return merged


def _pack(items: Sequence[str], max_chars: int, joiner: str) -> list[str]:
    """Greedily join items while the result stays within `max_chars`."""
    out: list[str] = []
    current = ""
    for item in items:
        while len(item) > max_chars:  # a single word longer than a chunk (pathological)
            if current:
                out.append(current)
                current = ""
            out.append(item[:max_chars])
            item = item[max_chars:]
        candidate = f"{current}{joiner}{item}" if current else item
        if len(candidate) <= max_chars:
            current = candidate
        else:
            out.append(current)
            current = item
    if current:
        out.append(current)
    return out


# --- checking an answer ------------------------------------------------------------------


class SpeechCheckError(Exception):
    """A TTS answer failed a local check (message = German reason)."""


def _spoken_chars_and_allowance(text: str) -> tuple[int, float]:
    allowance = sum(
        _TAG_ALLOWANCE_S.get(tag.lower(), _OTHER_TAG_ALLOWANCE_S) for tag in _TAG.findall(text)
    )
    spoken = re.sub(r"\s+", " ", _TAG.sub(" ", text)).strip()
    return len(spoken), allowance


def _turn_allowance(turns: int) -> float:
    return max(0, turns - 1) * TURN_CHANGE_ALLOWANCE_S


def plausible_duration_range(text: str, *, turns: int = 1) -> tuple[float, float]:
    """Shortest and longest plausible speech duration (seconds) for `text`.

    `turns` > 1 (a multi-speaker request) adds `TURN_CHANGE_ALLOWANCE_S` per speaker change
    to the upper bound.
    """
    chars, allowance = _spoken_chars_and_allowance(text)
    low = chars / config.TTS_MAX_CHARS_PER_S
    high = (
        chars / config.TTS_MIN_CHARS_PER_S
        + config.TTS_DURATION_SLACK_S
        + allowance
        + _turn_allowance(turns)
    )
    return low, high


def check_speech(wav: bytes, text: str, *, turns: int = 1) -> tuple[bytes, float, float]:
    """Validate one answer; returns (trimmed PCM, raw duration, trimmed duration).

    Raises `SpeechCheckError` if it is no WAV in the Gemini format, contains no audible
    sound, is too short (cut off) or too long for the text, or has a long silent gap.
    `turns` is the number of speaker turns in a multi-speaker answer.
    """
    try:
        info = read_wav_info(wav)
        require_expected_format(info)
        pcm = wav_frames(wav)
    except AudioFormatError as exc:
        raise SpeechCheckError(f"keine gültige WAV-Antwort ({exc})") from exc
    raw = pcm_duration_s(pcm)
    trimmed_pcm = trim_silence(pcm)
    duration = pcm_duration_s(trimmed_pcm)
    if duration == 0:
        raise SpeechCheckError(f"kein hörbarer Ton ({raw:.1f} s Stille)")
    low, high = plausible_duration_range(text, turns=turns)
    chars, allowance = _spoken_chars_and_allowance(text)
    allowance += _turn_allowance(turns)
    if duration < low:
        raise SpeechCheckError(
            f"Audio zu kurz: {duration:.1f} s für {chars} Zeichen (mindestens {low:.1f} s)"
        )
    if duration > high:
        raise SpeechCheckError(
            f"Audio zu lang: {duration:.1f} s für {chars} Zeichen (höchstens {high:.1f} s)"
        )
    gap = longest_silence_s(trimmed_pcm)
    if gap > config.TTS_MAX_SILENCE_S + allowance:
        raise SpeechCheckError(f"Stille von {gap:.1f} s mitten im Audio")
    return trimmed_pcm, raw, duration


# --- synthesis ---------------------------------------------------------------------------


class _Stopped(Exception):
    """Internal: another chunk failed, remaining chunks are skipped."""


def synthesize_chunks(
    chunks: Sequence[SpeechChunk],
    *,
    client: LLMClient,
    voice: str,
    style: str | None,
    max_workers: int = config.TTS_MAX_WORKERS,
    cancel: threading.Event | None = None,
    on_chunk_done: Callable[[int, int], None] | None = None,
    on_audio: Callable[[ChunkAudio], None] | None = None,
) -> list[ChunkAudio]:
    """Synthesize all chunks (at most `max_workers` at once); result in chunk order.

    Every request uses the same `voice` and `style`. `on_audio(audio)` and then
    `on_chunk_done(done, total)` are called in the calling thread after each finished chunk
    (`on_audio` may store the audio and empty `wav`/`pcm` to free memory, Task_14). Errors
    of the wrapper (`GeminiError`) propagate unchanged; `TTSError` if an answer stays
    implausible; `CancelledError` if `cancel` is set (checked before every request).
    """
    raise_if_cancelled(cancel)
    stop = threading.Event()
    results: dict[str, ChunkAudio] = {}

    def work(chunk: SpeechChunk) -> ChunkAudio:
        return _synthesize_one(chunk, client, voice, style, cancel, stop)

    with ThreadPoolExecutor(max_workers=max(1, max_workers)) as pool:
        futures = [pool.submit(work, chunk) for chunk in chunks]
        try:
            for future in as_completed(futures):
                audio = future.result()
                results[audio.chunk.id] = audio
                if on_audio is not None:
                    on_audio(audio)
                if on_chunk_done is not None:
                    on_chunk_done(len(results), len(chunks))
        except BaseException:
            stop.set()
            for future in futures:
                future.cancel()
            raise
    return [results[chunk.id] for chunk in chunks]


@dataclass
class _Checked:
    wav: bytes
    pcm: bytes
    raw: float
    duration: float
    attempts: int
    model: str | None


class _AllRejected(Exception):
    """Internal: every attempt of the plan was rejected by the local checks."""

    def __init__(self, rejected: list[str]) -> None:
        super().__init__("; ".join(rejected))
        self.rejected = rejected


def _checked_attempts(
    label: str,
    text: str,
    call: Callable[[str | None], bytes],
    cancel: threading.Event | None,
    stop: threading.Event,
    rejected: list[str],
    *,
    turns: int = 1,
) -> _Checked:
    """Run the retry plan for one request; rejected reasons are appended to `rejected`.

    Wrapper default twice (it retries transport errors and falls back on empty answers by
    itself), then the fallback model explicitly – only for answers our checks reject.
    """
    plan: tuple[str | None, ...] = (None, None, config.MODEL_TTS_FALLBACK)
    first_reason = len(rejected)
    for attempt, model in enumerate(plan, start=1):
        if stop.is_set():
            raise _Stopped()
        raise_if_cancelled(cancel)
        wav = call(model)
        try:
            pcm, raw, duration = check_speech(wav, text, turns=turns)
        except SpeechCheckError as problem:
            rejected.append(f"Versuch {attempt}: {problem}")
            logger.warning("TTS answer for %s rejected (attempt %d): %s", label, attempt, problem)
            continue
        logger.info(
            "TTS %s: %d characters, %.1f s (raw %.1f s), attempt %d%s",
            label,
            len(text),
            duration,
            raw,
            attempt,
            f", model {model}" if model else "",
        )
        return _Checked(wav, pcm, raw, duration, attempt, model)
    raise _AllRejected(rejected[first_reason:])


def _synthesize_one(
    chunk: SpeechChunk,
    client: LLMClient,
    voice: str,
    style: str | None,
    cancel: threading.Event | None,
    stop: threading.Event,
) -> ChunkAudio:
    def call(model: str | None) -> bytes:
        kwargs = {"voice": voice, "style": style}
        if model is not None:
            kwargs["model"] = model
        return client.synthesize_speech(chunk.text, **kwargs)

    rejected: list[str] = []
    try:
        checked = _checked_attempts(chunk.id, chunk.text, call, cancel, stop, rejected)
    except _AllRejected:
        raise TTSError(
            f"Teil {chunk.id} (Segment {chunk.segment_id}) konnte nicht vertont werden: "
            + "; ".join(rejected)
        ) from None
    return ChunkAudio(
        chunk=chunk,
        wav=checked.wav,
        pcm=checked.pcm,
        raw_duration_s=checked.raw,
        duration_s=checked.duration,
        attempts=checked.attempts,
        model=checked.model,
        rejected=rejected,
    )


@dataclass
class SpeechResult:
    """Outcome of `synthesize_script`: the chunks with audio and the resolved choices."""

    voice: Voice
    style: ResolvedStyle
    audio: list[ChunkAudio]

    @property
    def requests(self) -> int:
        return sum(a.attempts for a in self.audio)

    @property
    def fallback_used(self) -> bool:
        return any(a.model is not None for a in self.audio)


def synthesize_script(
    script: Script,
    *,
    client: LLMClient,
    voice: str,
    style: str | None,
    max_chars: int = config.TTS_CHUNK_CHARS,
    max_workers: int = config.TTS_MAX_WORKERS,
    cancel: threading.Event | None = None,
    on_chunk_done: Callable[[int, int], None] | None = None,
    on_audio: Callable[[ChunkAudio], None] | None = None,
) -> SpeechResult:
    """Resolve voice and style (preset ID or free text), split and synthesize the script."""
    resolved_voice = resolve_voice(voice)
    resolved_style = resolve_style(style)
    chunks = split_script(script, max_chars=max_chars)
    audio = synthesize_chunks(
        chunks,
        client=client,
        voice=resolved_voice.id,
        style=resolved_style.instruction,
        max_workers=max_workers,
        cancel=cancel,
        on_chunk_done=on_chunk_done,
        on_audio=on_audio,
    )
    return SpeechResult(voice=resolved_voice, style=resolved_style, audio=audio)


# --- podcast: two speakers ---------------------------------------------------------------


@dataclass(frozen=True)
class DialogueLine:
    """One turn (or, for a turn longer than a request, one part of it) in a request."""

    turn_id: str
    speaker: str  # speaker label = name of the speaker in the script
    text: str
    style: str | None


@dataclass(frozen=True)
class DialogueChunk:
    """One multi-speaker TTS request: consecutive turns, cut only between turns."""

    id: str  # d001, d002 …
    lines: tuple[DialogueLine, ...]
    pause_after_ms: int

    @property
    def text(self) -> str:
        return "\n".join(line.text for line in self.lines)

    @property
    def turn_ids(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(line.turn_id for line in self.lines))


@dataclass
class DialogueAudio:
    """The checked audio of one dialogue request (PCM without header, edges trimmed)."""

    chunk: DialogueChunk
    wav: bytes
    pcm: bytes
    raw_duration_s: float
    duration_s: float
    attempts: int
    model: str | None
    rejected: list[str] = field(default_factory=list)
    per_turn: bool = False  # synthesized turn by turn with single voices (fallback)


def _combined_style(style: str | None, turn_style: str | None) -> str | None:
    parts = [part.strip() for part in (style, turn_style) if part and part.strip()]
    return "; ".join(parts) or None


def split_dialogue(
    script: PodcastScript,
    *,
    max_chars: int = config.TTS_DIALOGUE_CHUNK_CHARS,
    style: str | None = None,
) -> list[DialogueChunk]:
    """Requests in reading order; consecutive turns are packed up to `max_chars`.

    A request is only ever cut between two turns. A single turn longer than `max_chars`
    (pathological) gets requests of its own, split like a long segment (`split_text`).
    `style` (the run's style instruction) is combined with each turn's own style hint.
    """
    if max_chars < MIN_CHUNK_CHARS:
        raise ValueError(f"max_chars must be at least {MIN_CHUNK_CHARS}")
    names = {speaker.role: speaker.name for speaker in script.speakers}
    groups: list[list[DialogueLine]] = []
    current: list[DialogueLine] = []
    size = 0
    for turn in script.turns:
        line_style = _combined_style(style, turn.style)
        speaker = names[turn.speaker]
        if len(turn.text) > max_chars:
            if current:
                groups.append(current)
                current, size = [], 0
            for part in split_text(turn.text, max_chars):
                groups.append([DialogueLine(turn.id, speaker, part, line_style)])
            continue
        added = len(turn.text) + (1 if current else 0)
        if current and size + added > max_chars:
            groups.append(current)
            current, size, added = [], 0, len(turn.text)
        current.append(DialogueLine(turn.id, speaker, turn.text, line_style))
        size += added
    if current:
        groups.append(current)
    return [
        DialogueChunk(
            id=f"d{index:03d}",
            lines=tuple(group),
            pause_after_ms=PAUSE_BETWEEN_TURNS_MS if index < len(groups) else 0,
        )
        for index, group in enumerate(groups, start=1)
    ]


def _speech_turns(chunk: DialogueChunk) -> list[SpeechTurn]:
    return [SpeechTurn(text=x.text, style=x.style, speaker=x.speaker) for x in chunk.lines]


def _synthesize_dialogue_one(
    chunk: DialogueChunk,
    client: LLMClient,
    speakers: Mapping[str, str],
    cancel: threading.Event | None,
    stop: threading.Event,
) -> DialogueAudio:
    calls = 0

    def call(model: str | None) -> bytes:
        nonlocal calls
        calls += 1
        kwargs: dict = {"speakers": dict(speakers)}
        if model is not None:
            kwargs["model"] = model
        return client.synthesize_dialogue(_speech_turns(chunk), **kwargs)

    rejected: list[str] = []
    turns = len(chunk.lines)
    try:
        checked = _checked_attempts(chunk.id, chunk.text, call, cancel, stop, rejected, turns=turns)
    except _AllRejected:
        logger.warning("Dialogue %s: falling back to turn-by-turn synthesis", chunk.id)
    except GeminiRequestError as exc:
        rejected.append(f"Mehrsprecher-Anfrage abgelehnt: {exc}")
        logger.warning("Dialogue %s rejected by the API (%s); turn by turn", chunk.id, exc)
    else:
        return DialogueAudio(
            chunk=chunk,
            wav=checked.wav,
            pcm=checked.pcm,
            raw_duration_s=checked.raw,
            duration_s=checked.duration,
            attempts=checked.attempts,
            model=checked.model,
            rejected=rejected,
        )
    return _per_turn(chunk, client, speakers, cancel, stop, rejected, calls)


def _per_turn(
    chunk: DialogueChunk,
    client: LLMClient,
    speakers: Mapping[str, str],
    cancel: threading.Event | None,
    stop: threading.Event,
    rejected: list[str],
    attempts: int,
) -> DialogueAudio:
    """Fallback: every turn of the request with its speaker's voice, joined by pauses."""
    parts: list[tuple[bytes, int]] = []
    raw_total = 0.0
    models: list[str | None] = []
    for number, line in enumerate(chunk.lines, start=1):

        def call(model: str | None, line: DialogueLine = line) -> bytes:
            kwargs = {"voice": speakers[line.speaker], "style": line.style}
            if model is not None:
                kwargs["model"] = model
            return client.synthesize_speech(line.text, **kwargs)

        own: list[str] = []
        try:
            checked = _checked_attempts(
                f"{chunk.id}/{line.turn_id}", line.text, call, cancel, stop, own
            )
        except _AllRejected:
            rejected += [f"{line.turn_id} einzeln, {reason}" for reason in own]
            raise TTSError(
                f"Teil {chunk.id} (Runden {', '.join(chunk.turn_ids)}) konnte nicht vertont "
                "werden, weder mit zwei Stimmen noch Runde für Runde: " + "; ".join(rejected)
            ) from None
        rejected += [f"{line.turn_id} einzeln, {reason}" for reason in own]
        attempts += checked.attempts
        raw_total += checked.raw
        models.append(checked.model)
        pause = PAUSE_BETWEEN_TURNS_MS if number < len(chunk.lines) else 0
        parts.append((checked.pcm, pause))
    pcm = concat_pcm(parts)
    return DialogueAudio(
        chunk=chunk,
        wav=wav_bytes(pcm),
        pcm=pcm,
        raw_duration_s=raw_total,
        duration_s=pcm_duration_s(pcm),
        attempts=attempts,
        model=next((m for m in models if m is not None), None),
        rejected=rejected,
        per_turn=True,
    )


def synthesize_dialogue_chunks(
    chunks: Sequence[DialogueChunk],
    *,
    client: LLMClient,
    speakers: Mapping[str, str],
    max_workers: int = config.TTS_MAX_WORKERS,
    cancel: threading.Event | None = None,
    on_chunk_done: Callable[[int, int], None] | None = None,
    on_audio: Callable[[DialogueAudio], None] | None = None,
) -> list[DialogueAudio]:
    """Synthesize all dialogue requests (at most `max_workers` at once), in chunk order.

    Every request carries both speakers with the same voices (`speakers`: name → voice ID).
    Same contract as `synthesize_chunks`: wrapper errors propagate, `TTSError` when even the
    turn-by-turn fallback stays implausible, `CancelledError` when `cancel` is set.
    """
    raise_if_cancelled(cancel)
    stop = threading.Event()
    results: dict[str, DialogueAudio] = {}

    def work(chunk: DialogueChunk) -> DialogueAudio:
        return _synthesize_dialogue_one(chunk, client, speakers, cancel, stop)

    with ThreadPoolExecutor(max_workers=max(1, max_workers)) as pool:
        futures = [pool.submit(work, chunk) for chunk in chunks]
        try:
            for future in as_completed(futures):
                audio = future.result()
                results[audio.chunk.id] = audio
                if on_audio is not None:
                    on_audio(audio)
                if on_chunk_done is not None:
                    on_chunk_done(len(results), len(chunks))
        except BaseException:
            stop.set()
            for future in futures:
                future.cancel()
            raise
    return [results[chunk.id] for chunk in chunks]


@dataclass
class PodcastSpeech:
    """Outcome of `synthesize_podcast`: requests with audio and the resolved choices."""

    voices: dict[str, str]  # speaker name → voice ID
    voice_objects: dict[SpeakerRole, Voice]
    style: ResolvedStyle
    audio: list[DialogueAudio]

    @property
    def requests(self) -> int:
        return sum(a.attempts for a in self.audio)

    @property
    def fallback_used(self) -> bool:
        return any(a.model is not None for a in self.audio)

    @property
    def per_turn_used(self) -> bool:
        return any(a.per_turn for a in self.audio)


def resolve_podcast_voices(voices: Mapping[SpeakerRole, str]) -> dict[SpeakerRole, Voice]:
    """Resolve both voices; unknown or identical voices raise `VoiceCatalogError`."""
    resolved = {role: resolve_voice(voices[role]) for role in SpeakerRole}
    if resolved[SpeakerRole.HOST].id == resolved[SpeakerRole.EXPERT].id:
        raise VoiceCatalogError(
            "Die beiden Sprecher brauchen zwei verschiedene Stimmen "
            f"(beide: {resolved[SpeakerRole.HOST].id})."
        )
    return resolved


def synthesize_podcast(
    script: PodcastScript,
    *,
    client: LLMClient,
    voices: Mapping[SpeakerRole, str],
    style: str | None,
    max_chars: int = config.TTS_DIALOGUE_CHUNK_CHARS,
    max_workers: int = config.TTS_MAX_WORKERS,
    cancel: threading.Event | None = None,
    on_chunk_done: Callable[[int, int], None] | None = None,
    on_audio: Callable[[DialogueAudio], None] | None = None,
) -> PodcastSpeech:
    """Resolve both voices and the style, split the dialogue and synthesize it."""
    resolved = resolve_podcast_voices(voices)
    resolved_style = resolve_style(style)
    speakers = {script.speaker(role).name: resolved[role].id for role in SpeakerRole}
    chunks = split_dialogue(script, max_chars=max_chars, style=resolved_style.instruction)
    audio = synthesize_dialogue_chunks(
        chunks,
        client=client,
        speakers=speakers,
        max_workers=max_workers,
        cancel=cancel,
        on_chunk_done=on_chunk_done,
        on_audio=on_audio,
    )
    return PodcastSpeech(voices=speakers, voice_objects=resolved, style=resolved_style, audio=audio)
