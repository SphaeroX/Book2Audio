"""Default answers of the fake client for the fake mode (`BOOK2AUDIO_FAKE_LLM=1`, Task_10).

Every structured call of the pipeline gets a plausible answer derived from its prompt, so a
whole conversion (audiobook and podcast) runs without network and without costs:

- `BookProfile`: a neutral non-fiction profile in the language from the metadata.
- `ScriptDraft`: announcement plus the source blocks 1:1 (headings as transitions,
  paragraphs as narration, explained figures/tables as figure/table segments), cleaned of
  characters that are not allowed in spoken text.
- `PodcastDraft`: greeting with title and author, per paragraph/figure a short question of
  the host and the block text as the expert's answer, closing.
- `FigureAnalysis`: a short, relevant explanation (no "seeing" phrases).
- Voice choice (`VoiceChoiceAnswer`/`PodcastVoiceChoiceAnswer`, narrowed at runtime): the
  values allowed by the schema, the design defaults first, two contrasting podcast voices.

Schemas are recognised by class name (also of base classes), so this module does not import
the pipeline stages (no import cycle). Unknown schemas return `None` (the caller raises).
"""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel

from book2audio import config
from book2audio.parts import CONTINUATION_MARKER
from book2audio.voices import get_voice

FAKE_REASON = (
    "Fake-Betrieb: Stimme und Stil wurden ohne Gemini als feste Testauswahl gesetzt, "
    "damit die Oberfläche ohne Kosten geprüft werden kann."
)
FAKE_FIGURE_EXPLANATION = (
    "An dieser Stelle steht im Buch eine Abbildung. Im Fake-Betrieb wird sie nicht "
    "ausgewertet; diese kurze Erklärung ersetzt die Beschreibung durch Gemini."
)

_BLOCKS = re.compile(r"<<<BLÖCKE\n(.*?)\nBLÖCKE>>>", re.DOTALL)
_BLOCK_START = re.compile(r"\n\n(?=\[[^\]\s]+\] )")
_BLOCK = re.compile(r"^\[([^\]\s]+)\] (.*)$", re.DOTALL)
_NOT_SPOKEN = re.compile(r"[<>#*_`|~()\[\]{}]")
_URL = re.compile(r"(?:https?://|www\.)\S+|\bISBN\b[\s:\d-]*", re.IGNORECASE)
_BULLET = re.compile(r"^\s*[-•]\s+", re.MULTILINE)
_LANGUAGE = re.compile(r"^[a-z]{2,3}(?:-[a-z0-9]{2,8})*$", re.IGNORECASE)


def default_answer(schema: type[BaseModel], prompt: str) -> dict[str, Any] | None:
    """A plausible answer for `schema` (by class name) or `None` if there is none."""
    names = {cls.__name__ for cls in schema.__mro__}
    if "BookProfile" in names:
        return _profile(prompt)
    if "ScriptDraft" in names:
        return _script(prompt)
    if "PodcastDraft" in names:
        return _dialogue(prompt)
    if "FigureAnalysis" in names:
        return _figure(prompt)
    if "PodcastVoiceChoiceAnswer" in names:
        return _voice_choice(schema, podcast=True)
    if "VoiceChoiceAnswer" in names:
        return _voice_choice(schema, podcast=False)
    return None


def spoken(text: str) -> str:
    """Remove characters and parts the script checks reject (brackets, markup, URLs)."""
    text = _URL.sub(" ", text)
    text = _BULLET.sub("", text)
    text = _NOT_SPOKEN.sub(" ", text)
    return re.sub(r"\s+", " ", text).strip()


# --- prompt parsing ------------------------------------------------------------------------


def _field(prompt: str, label: str) -> str | None:
    match = re.search(rf"^(?:- )?{label}: (.+)$", prompt, re.MULTILINE)
    return match.group(1).strip() if match else None


def _title_author(prompt: str) -> tuple[str, str | None]:
    title = spoken(_field(prompt, "Titel") or "") or "dieses Buch"
    author = _field(prompt, "Autor")
    author = spoken(author) if author and author != "unbekannt" else None
    return title, author or None


def _blocks(prompt: str) -> list[tuple[str, str, str]]:
    """(block ID, kind heading|paragraph|figure|table, text) from the rendered block list."""
    match = _BLOCKS.search(prompt)
    if not match:
        return []
    blocks = []
    for part in _BLOCK_START.split(match.group(1).strip()):
        parsed = _BLOCK.match(part.strip())
        if not parsed:
            continue
        block_id, rest = parsed.groups()
        if rest.startswith("Überschrift"):
            kind, text = "heading", rest.split(": ", 1)[-1]
        elif rest.startswith("Absatz"):
            kind, text = "paragraph", rest.split(": ", 1)[-1]
        elif rest.startswith(("Abbildung", "Tabelle")):
            kind = "figure" if rest.startswith("Abbildung") else "table"
            text = rest.split("gesprochene Erklärung: ", 1)[-1]
            text = text.split(" (Bildunterschrift im Buch:", 1)[0]
        else:
            continue
        blocks.append((block_id, kind, spoken(text) or "Ohne Text."))
    return blocks


def _byline(title: str, author: str | None) -> str:
    return f"{title} von {author}" if author else title


# --- answers -------------------------------------------------------------------------------


def _profile(prompt: str) -> dict[str, Any]:
    title, _ = _title_author(prompt)
    language = (_field(prompt, "Sprache laut Metadaten") or "").strip().lower()
    return {
        "language": language if _LANGUAGE.match(language) else "de",
        "genre": "Sachbuch",
        "is_nonfiction": True,
        "subject": None,
        "tone": "sachlich, ruhig",
        "audience": "interessierte Laien",
        "summary": f"Testprofil des Fake-Betriebs für {title}.",
        "narration": "erklärend",
        "pace": "ruhig",
    }


def _script(prompt: str) -> dict[str, Any]:
    title, author = _title_author(prompt)
    segments: list[dict[str, Any]] = []
    if CONTINUATION_MARKER not in prompt:  # parts after the first have no announcement
        segments.append(
            {"kind": "announcement", "text": f"{_byline(title, author)}.", "source_block_ids": []}
        )
    for block_id, kind, text in _blocks(prompt):
        segment_kind = {"heading": "transition", "paragraph": "narration"}.get(kind, kind)
        segments.append({"kind": segment_kind, "text": text, "source_block_ids": [block_id]})
    return {"segments": segments}


def _dialogue(prompt: str) -> dict[str, Any]:
    title, author = _title_author(prompt)

    def turn(speaker: str, text: str, ids: list[str] | None = None) -> dict[str, Any]:
        return {"speaker": speaker, "text": text, "style": "", "source_block_ids": ids or []}

    turns = (
        [turn("host", "Weiter im Gespräch."), turn("expert", "Gern, es geht so weiter.")]
        if CONTINUATION_MARKER in prompt  # parts after the first: no greeting
        else [
            turn("host", f"Willkommen! Heute sprechen wir über {_byline(title, author)}."),
            turn("expert", "Danke für die Einladung, ich erzähle gern davon."),
        ]
    )
    headings: list[tuple[str, str]] = []
    for block_id, kind, text in _blocks(prompt):
        if kind == "heading":
            headings.append((block_id, text.rstrip(".")))
            continue
        lead = f"Weiter mit {', '.join(h for _, h in headings)}. " if headings else ""
        question = "Was zeigt die Abbildung?" if kind == "figure" else "Worum geht es hier?"
        if kind == "table":
            question = "Was steht in der Tabelle?"
        turns.append(turn("host", lead + question, [h_id for h_id, _ in headings] + [block_id]))
        turns.append(turn("expert", text, [block_id]))
        headings = []
    if headings:
        turns.append(turn("host", f"Zum Schluss noch {', '.join(h for _, h in headings)}."))
        turns.append(turn("expert", "Das schauen wir uns beim nächsten Mal an."))
    while len(turns) < 4:
        turns += [turn("host", "Was nehmen wir mit?"), turn("expert", "Dass es sich lohnt.")]
    turns += [turn("host", "Vielen Dank für das Gespräch."), turn("expert", "Sehr gern.")]
    return {"turns": turns}


def _figure(prompt: str) -> dict[str, Any]:
    is_table = "Tabelle aus einem Buch" in prompt
    return {
        "category": "table" if is_table else "diagram",
        "relevance": "medium",
        "key_message": "Die Darstellung fasst den Inhalt des Abschnitts zusammen.",
        "explanation": FAKE_FIGURE_EXPLANATION.replace("eine Abbildung", "eine Tabelle")
        if is_table
        else FAKE_FIGURE_EXPLANATION,
    }


def _allowed(schema: type[BaseModel], field: str) -> list[str]:
    prop = schema.model_json_schema().get("properties", {}).get(field, {})
    return [str(value) for value in prop.get("enum", [])]


def _prefer(values: list[str], preferred: str) -> str:
    return preferred if preferred in values or not values else values[0]


def _voice_choice(schema: type[BaseModel], *, podcast: bool) -> dict[str, Any]:
    voices = _allowed(schema, "voice")
    voice = _prefer(voices, config.DEFAULT_VOICE)
    answer: dict[str, Any] = {
        "voice": voice,
        "style": _prefer(_allowed(schema, "style"), config.DEFAULT_STYLE),
        "reason": FAKE_REASON,
    }
    if podcast:
        answer["second_voice"] = _partner(voice, _allowed(schema, "second_voice"))
    return answer


def _partner(first: str, candidates: list[str]) -> str:
    """A different voice, preferably of the other gender (the choice checks the contrast)."""
    others = [c for c in candidates if c.lower() != first.lower()] or ["Charon"]
    first_voice = get_voice(first)
    for candidate in others:
        voice = get_voice(candidate)
        if first_voice is None or (voice is not None and voice.gender != first_voice.gender):
            return candidate
    return others[0]
