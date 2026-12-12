"""Voice and style catalog: the voices a book can be read with and the style presets.

The catalog is the single source for the CLI (`book2audio voices`), the pipeline (manual
choice, validation), the auto mode (Task_08) and the web API (`/api/options`, Task_10).

- 30 classic Gemini voices (multilingual; gender, pitch and persona from `GET /v1beta/voices`,
  see docs/research/gemini-api.md, section C) with a short German description.
- A curated selection of German Voice Library voices (`de-de-storyteller-*`,
  `de-de-podcaster-*`); a live probe in Task_07 confirmed that their IDs work as `voice`.
- Six style presets with stable IDs (labels of the approved design) and a short instruction
  that goes to `speech_metadata.style`; alternatively a free style text (≤ 200 characters).
"""

from __future__ import annotations

import difflib
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict

from book2audio import config

MAX_STYLE_CHARS = 200
FREE_STYLE_LABEL = "eigener Stil"


class Gender(StrEnum):
    FEMALE = "female"
    MALE = "male"
    NEUTRAL = "neutral"


class Pitch(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class VoiceSource(StrEnum):
    CLASSIC = "classic"  # the 30 multilingual prebuilt voices
    LIBRARY = "library"  # locale-specific Voice Library voices


GENDER_LABELS = {Gender.FEMALE: "weiblich", Gender.MALE: "männlich", Gender.NEUTRAL: "neutral"}
PITCH_LABELS = {Pitch.HIGH: "hoch", Pitch.MEDIUM: "mittel", Pitch.LOW: "tief"}


class Voice(BaseModel):
    """One voice of the catalog; `id` is the value sent to the API as `voice`."""

    model_config = ConfigDict(frozen=True)

    id: str
    name: str
    gender: Gender
    pitch: Pitch
    persona: str
    description: str  # German, short (shown in the voice tiles)
    language: str | None = None  # None = multilingual
    source: VoiceSource = VoiceSource.CLASSIC
    # Modes ("audiobook", "podcast") for which the UI shows this voice before "Alle Stimmen
    # anzeigen" (Task_12); empty = only in the full list.
    recommended: tuple[str, ...] = ()


class StylePreset(BaseModel):
    """A style preset: stable ID (= label of the design chip) and a short TTS instruction."""

    model_config = ConfigDict(frozen=True)

    id: str
    label: str
    description: str  # German, what it is good for
    instruction: str  # short; identical in every TTS request of a run


class ResolvedStyle(BaseModel):
    """A style choice after validation: preset, free text or none."""

    model_config = ConfigDict(frozen=True)

    preset_id: str | None = None
    label: str | None = None
    instruction: str | None = None


class VoiceCatalogError(ValueError):
    """Invalid voice or style choice; German message for the user."""


class UnknownVoiceError(VoiceCatalogError):
    def __init__(self, name: str, suggestions: list[str]) -> None:
        self.name = name
        self.suggestions = suggestions
        super().__init__(
            f"Die Stimme „{name}“ gibt es nicht. Meintest du: {', '.join(suggestions)}? "
            "Alle Stimmen zeigt `book2audio voices`."
        )


class StyleError(VoiceCatalogError):
    pass


def _classic(name: str, gender: Gender, pitch: Pitch, persona: str, description: str) -> Voice:
    return Voice(
        id=name, name=name, gender=gender, pitch=pitch, persona=persona, description=description
    )


F, M, N = Gender.FEMALE, Gender.MALE, Gender.NEUTRAL
HI, MID, LO = Pitch.HIGH, Pitch.MEDIUM, Pitch.LOW

CLASSIC_VOICES: tuple[Voice, ...] = (
    _classic("Achernar", F, HI, "Storyteller & Narrator", "sanft, ruhig, für leises Erzählen"),
    _classic("Achird", M, LO, "Companion & Peer", "freundlich, warm"),
    _classic("Algenib", M, LO, "Storyteller & Narrator", "rau, geerdet, für Dramatisches"),
    _classic("Algieba", M, LO, "High-Trust Advisor", "glatt, entspannt, poliert"),
    _classic("Alnilam", M, LO, "High-Trust Advisor", "fest, direkt, bestimmend"),
    _classic("Aoede", F, MID, "Video Voiceover & Host", "luftig, leicht, entspannt"),
    _classic("Autonoe", F, MID, "Advertising", "hell, positiv, enthusiastisch"),
    _classic("Callirrhoe", F, MID, "Companion & Peer", "locker, entspannt"),
    _classic("Charon", M, LO, "News & Podcast Host", "informativ, ruhig"),
    _classic("Despina", F, MID, "Educational Tutor", "glatt, sanft, für Lerninhalte"),
    _classic("Enceladus", M, LO, "Storyteller & Narrator", "hauchig, intim, für Erzählungen"),
    _classic("Erinome", F, MID, "Educational Tutor", "klar, präzise"),
    _classic("Fenrir", M, LO, "Video Voiceover & Host", "aufgeregt, energiegeladen"),
    _classic("Gacrux", F, MID, "High-Trust Advisor", "reif, autoritativ"),
    _classic("Iapetus", M, LO, "Tech Support", "klar, deutlich"),
    _classic("Kore", F, MID, "News & Podcast Host", "fest, direkt, gut für Sachtexte"),
    _classic("Laomedeia", F, HI, "Advertising", "munter, energisch"),
    _classic("Leda", F, HI, "Video Voiceover & Host", "jugendlich, lebhaft"),
    _classic("Orus", M, LO, "High-Trust Advisor", "fest, ernst"),
    _classic("Puck", M, LO, "Podcaster", "munter, fröhlich"),
    _classic("Pulcherrima", N, MID, "Customer Support", "forsch, selbstbewusst"),
    _classic(
        "Rasalgethi", M, MID, "Educational Tutor", "informativ, gemessen, für Hörbücher empfohlen"
    ),
    _classic("Sadachbia", M, LO, "News & Podcast Host", "lebendig, engagiert"),
    _classic("Sadaltager", M, MID, "Educational Tutor", "kundig, ruhig, für Wissenschaft"),
    _classic("Schedar", M, LO, "Tech Support", "ausgeglichen, ruhig"),
    _classic("Sulafat", F, MID, "Customer Support", "warm, einladend"),
    _classic("Umbriel", M, LO, "Companion & Peer", "locker, entspannt"),
    _classic("Vindemiatrix", F, MID, "Coach", "sanft, beruhigend"),
    _classic("Zephyr", F, HI, "Advertising", "hell, positiv"),
    _classic("Zubenelgenubi", M, LO, "Companion & Peer", "lässig, gesprächig"),
)


def _library(
    voice_id: str, name: str, gender: Gender, pitch: Pitch, persona: str, description: str
) -> Voice:
    return Voice(
        id=voice_id,
        name=name,
        gender=gender,
        pitch=pitch,
        persona=persona,
        description=description,
        language="de-DE",
        source=VoiceSource.LIBRARY,
    )


# Curated from `GET /v1beta/voices?language_code=de-DE` (Task_02 raw data); storytellers for
# audiobooks, podcasters for the podcast mode (Task_09).
LIBRARY_VOICES: tuple[Voice, ...] = (
    _library(
        "de-de-storyteller-1", "Erzählerin 1", F, MID, "Storyteller & Narrator",
        "deutsch, neugierig, auf Augenhöhe",
    ),
    _library(
        "de-de-storyteller-3", "Erzähler 3", M, LO, "Storyteller & Narrator",
        "deutsch, professionell und nahbar",
    ),
    _library(
        "de-de-storyteller-4", "Erzählerin 4", F, MID, "Storyteller & Narrator",
        "deutsch, reif, sicher und klar",
    ),
    _library(
        "de-de-storyteller-5", "Erzähler 5", M, LO, "Nature Documentary Narrator",
        "deutsch, sachlich, Naturdoku-Erzähler",
    ),
    _library(
        "de-de-storyteller-6", "Erzählerin 6", F, LO, "Storyteller & Narrator",
        "deutsch, resonant, beruhigend",
    ),
    _library(
        "de-de-storyteller-7", "Erzähler 7", M, MID, "Philosopher",
        "deutsch, nachdenklich, ruhig",
    ),
    _library(
        "de-de-podcaster-1", "Podcaster 1", M, LO, "News & Podcast Host",
        "deutsch, gelassen, selbstsicher",
    ),
    _library(
        "de-de-podcaster-2", "Podcasterin 2", F, MID, "News & Podcast Host",
        "deutsch, professionell und nahbar",
    ),
    _library(
        "de-de-podcaster-3", "Podcaster 3", M, MID, "News & Podcast Host",
        "deutsch, energiegeladen, schnell",
    ),
    _library(
        "de-de-podcaster-4", "Podcasterin 4", F, HI, "News & Podcast Host",
        "deutsch, gelassen, selbstsicher",
    ),
)  # fmt: skip

# Short preselection of the UI (Task_12): the six voices of the approved design plus three
# German storytellers; the podcast additionally offers the German podcast voices.
RECOMMENDED_AUDIOBOOK: frozenset[str] = frozenset(
    {"Kore", "Rasalgethi", "Charon", "Puck", "Sulafat", "Gacrux"}
    | {"de-de-storyteller-1", "de-de-storyteller-3", "de-de-storyteller-4"}
)
RECOMMENDED_PODCAST: frozenset[str] = RECOMMENDED_AUDIOBOOK | {
    f"de-de-podcaster-{n}" for n in range(1, 5)
}
_RECOMMENDED = {"audiobook": RECOMMENDED_AUDIOBOOK, "podcast": RECOMMENDED_PODCAST}


def _with_recommendation(voice: Voice) -> Voice:
    modes = tuple(mode for mode, ids in _RECOMMENDED.items() if voice.id in ids)
    return voice.model_copy(update={"recommended": modes})


VOICES: tuple[Voice, ...] = tuple(
    _with_recommendation(voice) for voice in CLASSIC_VOICES + LIBRARY_VOICES
)

STYLE_PRESETS: tuple[StylePreset, ...] = (
    StylePreset(
        id="sachlich-klar",
        label="sachlich-klar",
        description="nüchtern und deutlich, für Sach- und Fachbücher",
        instruction="sachlich und klar, ruhiges gleichmäßiges Tempo, deutliche Aussprache",
    ),
    StylePreset(
        id="warm-erzählend",
        label="warm-erzählend",
        description="warm und zugewandt, für Erzählungen und Biografien",
        instruction="warm und erzählend, gemäßigtes Tempo, natürliche Pausen",
    ),
    StylePreset(
        id="lebendig",
        label="lebendig",
        description="engagiert und abwechslungsreich, für Unterhaltsames",
        instruction="lebendig und engagiert, abwechslungsreiche Betonung, zügiges Tempo",
    ),
    StylePreset(
        id="dramatisch",
        label="dramatisch",
        description="spannungsvoll, für Krimis und Abenteuer",
        instruction="dramatisch und spannungsvoll, ausdrucksstarke Betonung, bewusste Pausen",
    ),
    StylePreset(
        id="ruhig",
        label="ruhig",
        description="sanft und langsam, für Lyrik und Besinnliches",
        instruction="ruhig und sanft, langsames Tempo, entspannte Stimme",
    ),
    StylePreset(
        id="didaktisch",
        label="didaktisch",
        description="erklärend und geduldig, für Lehrbücher",
        instruction="erklärend und geduldig, Schlüsselbegriffe betont, gemäßigtes Tempo",
    ),
)

_VOICES_BY_KEY = {voice.id.lower(): voice for voice in VOICES}


def _style_key(value: str) -> str:
    """Case- and umlaut-insensitive key: "Warm-Erzaehlend" and "warm-erzahlend" match."""
    key = value.strip().lower()
    for umlaut, plain in (("ä", "a"), ("ö", "o"), ("ü", "u"), ("ß", "ss")):
        key = key.replace(umlaut, plain)
    for spelled in ("ae", "oe", "ue"):
        key = key.replace(spelled, spelled[0])
    return key


_STYLES_BY_KEY = {_style_key(preset.id): preset for preset in STYLE_PRESETS}


def recommended_voices(mode: str) -> tuple[Voice, ...]:
    """Recommended voices of a mode ("audiobook" or "podcast") in catalog order."""
    return tuple(voice for voice in VOICES if mode in voice.recommended)


def get_voice(voice_id: str) -> Voice | None:
    return _VOICES_BY_KEY.get(voice_id.strip().lower())


def resolve_voice(name: str) -> Voice:
    """Find a voice by ID (case-insensitive); unknown names raise `UnknownVoiceError`."""
    voice = get_voice(name)
    if voice is not None:
        return voice
    lowered = {v.id.lower(): v.id for v in VOICES}
    close = difflib.get_close_matches(name.strip().lower(), list(lowered), n=3, cutoff=0.6)
    suggestions = [lowered[c] for c in close] or [config.DEFAULT_VOICE, "Rasalgethi", "Charon"]
    raise UnknownVoiceError(name.strip(), suggestions)


def get_style_preset(preset_id: str) -> StylePreset | None:
    return _STYLES_BY_KEY.get(_style_key(preset_id))


def resolve_style(value: str | None) -> ResolvedStyle:
    """Preset ID (case/umlaut-insensitive) → preset; other text → free style (≤ 200 chars)."""
    text = (value or "").strip()
    if not text:
        return ResolvedStyle()
    preset = get_style_preset(text)
    if preset is not None:
        return ResolvedStyle(
            preset_id=preset.id, label=preset.label, instruction=preset.instruction
        )
    if len(text) > MAX_STYLE_CHARS:
        raise StyleError(
            f"Der eigene Stil hat {len(text)} Zeichen; erlaubt sind höchstens "
            f"{MAX_STYLE_CHARS}. Bitte um {len(text) - MAX_STYLE_CHARS} Zeichen kürzen."
        )
    return ResolvedStyle(label=FREE_STYLE_LABEL, instruction=text)


def catalog() -> dict[str, Any]:
    """JSON-ready catalog for the web API (`/api/options`, Task_10) and the auto mode."""
    return {
        "voices": [voice.model_dump(mode="json") for voice in VOICES],
        "styles": [preset.model_dump(mode="json") for preset in STYLE_PRESETS],
        "default_voice": config.DEFAULT_VOICE,
        "default_style": config.DEFAULT_STYLE,
        "max_style_chars": MAX_STYLE_CHARS,
    }
