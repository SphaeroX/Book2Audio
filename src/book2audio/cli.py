"""Command line interface (`book2audio`). The only module that prints to the console."""

from __future__ import annotations

import logging
from collections import Counter
from pathlib import Path
from typing import Annotated

import typer
import uvicorn
from pydantic import ValidationError

from book2audio import config, pipeline, voices
from book2audio.analyze import AnalysisError, analyze_book
from book2audio.audio import AudioFormatError, save_wav
from book2audio.cancel import CancelledError
from book2audio.config import ConfigError, Settings
from book2audio.extract import ExtractionError, load_book
from book2audio.figures import FigureError, build_figure_report, interpret_figures, script_notes
from book2audio.llm import GeminiError, build_llm_client
from book2audio.models import (
    ChoiceSource,
    ConversionMode,
    ConversionResult,
    FigureCategory,
    OutputFormat,
)
from book2audio.pipeline import ConversionError, ConvertOptions, ProgressEvent
from book2audio.rewrite import ScriptError, write_audiobook_script
from book2audio.voices import VoiceCatalogError

app = typer.Typer(
    help="Book2Audio: E-Books mit Google Gemini in Hörbücher umwandeln.",
    no_args_is_help=True,
    add_completion=False,
    pretty_exceptions_enable=False,
)

HOST = "127.0.0.1"
BOOK_JSON = "book.json"
PROFILE_JSON = "profile.json"
FIGURES_JSON = "figures.json"
SCRIPT_JSON = "script.json"
SCRIPT_MD = "script.md"

# Task_14: whole books by default; `--max-chars` limits a run (e.g. 2500 for a short trial).
MaxCharsOption = Annotated[
    int | None,
    typer.Option(
        "--max-chars",
        min=1,
        help="Nur die ersten N Zeichen Fließtext verarbeiten (Probelauf, z. B. 2500). "
        "Standard: das ganze Buch.",
    ),
]


def _fail(message: str) -> None:
    typer.secho(f"Fehler: {message}", fg=typer.colors.RED, err=True)
    raise typer.Exit(code=1)


@app.callback()
def main(
    verbose: Annotated[
        bool, typer.Option("--verbose", "-v", help="Ausführliches Protokoll.")
    ] = False,
) -> None:
    logging.basicConfig(
        level=logging.INFO if verbose else logging.WARNING,
        format="%(levelname)s %(name)s: %(message)s",
    )


@app.command()
def speak(
    text: Annotated[str, typer.Argument(help="Text, der vorgelesen werden soll.")],
    out: Annotated[Path, typer.Option("--out", "-o", help="Ziel-Datei (WAV).")] = Path(
        "output/speech.wav"
    ),
    voice: Annotated[str, typer.Option(help="Gemini-Stimme, z. B. Kore oder Puck.")] = (
        config.DEFAULT_VOICE
    ),
    style: Annotated[str | None, typer.Option(help="Stil-Anweisung, z. B. „ruhig, warm“.")] = None,
) -> None:
    """Einen kurzen Text mit Gemini-TTS vertonen und als WAV-Datei speichern."""
    text = text.strip()
    if not text:
        _fail("Der Text ist leer.")
    if len(text) > config.SPEAK_MAX_CHARS:
        _fail(
            f"Der Text hat {len(text)} Zeichen; erlaubt sind höchstens "
            f"{config.SPEAK_MAX_CHARS} Zeichen (eine TTS-Anfrage)."
        )
    settings = Settings()
    client = build_llm_client(settings)
    try:
        wav = client.synthesize_speech(text, voice=voice, style=style)
        info = save_wav(wav, out)
    except (GeminiError, ConfigError, AudioFormatError) as exc:
        _fail(str(exc))
        return
    duration = f"{info.duration_s:.1f}".replace(".", ",")
    typer.echo(
        f"Gespeichert: {out} ({duration} s, {info.sample_rate / 1000:g} kHz, "
        f"{'mono' if info.channels == 1 else f'{info.channels} Kanäle'}, "
        f"{info.sample_width_bits} bit)"
    )


def _thousands(value: int) -> str:
    return f"{value:,}".replace(",", ".")


def _default_output_dir(source: Path) -> Path:
    return pipeline.default_output_dir(source)


def _where(block: object) -> str:
    location = getattr(block, "location", None)
    if location is not None and location.page:
        return f"Seite {location.page}"
    if location is not None and location.section:
        return location.section
    return "Seite ?"


@app.command()
def inspect(
    source: Annotated[Path, typer.Argument(help="E-Book-Datei (PDF, EPUB, MOBI).")],
    out: Annotated[
        Path | None,
        typer.Option("--out", "-o", help="Ausgabeordner (Standard: output/<Dateiname>)."),
    ] = None,
    max_chars: MaxCharsOption = None,
) -> None:
    """E-Book einlesen, Überblick anzeigen und book.json samt Bildern speichern."""
    output_dir = out or _default_output_dir(source)
    try:
        book = load_book(source, output_dir, max_chars=max_chars)
        book.save(output_dir / BOOK_JSON)
    except ExtractionError as exc:
        _fail(str(exc))
        return

    counts = Counter(block.type for block in book.blocks)
    typer.echo(f"Titel:    {book.title}")
    typer.echo(f"Autor:    {book.author or 'unbekannt'}")
    typer.echo(f"Sprache:  {book.language or 'unbekannt'}")
    typer.echo(f"Format:   {book.source_format.name} ({book.source_name})")
    note = (
        f" – gekürzt auf höchstens {_thousands(book.char_limit or 0)} Zeichen"
        if book.truncated
        else ""
    )
    typer.echo(
        f"Zeichen:  verarbeitet werden {_thousands(book.body_chars)} von "
        f"{_thousands(book.total_chars)}{note}"
    )
    if book.front_matter_skipped:
        typer.echo(
            f"Beginn:   {book.main_text_start} (Titelei übersprungen: "
            f"{_thousands(book.front_matter_chars)} Zeichen in {book.front_matter_blocks} Blöcken)"
        )
    else:
        typer.echo("Beginn:   Dokumentanfang (keine Titelei erkannt)")
    typer.echo(
        f"Blöcke:   {len(book.blocks)} ({counts['heading']} Überschriften, "
        f"{counts['paragraph']} Absätze, {counts['figure']} Abbildungen, "
        f"{counts['table']} Tabellen)"
    )
    visuals = book.visual_blocks()
    if visuals:
        typer.echo("Abbildungen und Tabellen:")
        for block in visuals:
            caption = f" – {block.caption}" if block.caption else ""
            label = "Tabelle" if block.type == "table" else "Abbildung"
            image = block.image_path or "(kein Bild)"
            typer.echo(f"  {block.id}  {label}, {_where(block)}: {image}{caption}")
    if book.omitted_visuals:
        typer.echo(
            f"  ({book.omitted_visuals} weitere ausgelassen, höchstens {config.MAX_VISUALS})"
        )
    typer.echo(f"Gespeichert: {output_dir / BOOK_JSON}")


@app.command()
def script(
    source: Annotated[Path, typer.Argument(help="E-Book-Datei (PDF, EPUB, MOBI).")],
    out: Annotated[
        Path | None,
        typer.Option("--out", "-o", help="Ausgabeordner (Standard: output/<Dateiname>)."),
    ] = None,
    max_chars: MaxCharsOption = None,
) -> None:
    """E-Book analysieren, Abbildungen erklären und die sprechbare Hörbuchfassung erzeugen."""
    output_dir = out or _default_output_dir(source)
    results = (PROFILE_JSON, FIGURES_JSON, SCRIPT_JSON, SCRIPT_MD)
    for name in results:  # never leave results of an old run
        (output_dir / name).unlink(missing_ok=True)
    try:
        book = load_book(source, output_dir, max_chars=max_chars)
        book.save(output_dir / BOOK_JSON)
        client = build_llm_client(Settings())
        profile = analyze_book(book, client=client)
        profile.save(output_dir / PROFILE_JSON)
        cap = None if book.char_limit is None else config.MAX_VISUALS
        notes = interpret_figures(
            book, profile, client=client, output_dir=output_dir, max_visuals=cap
        )
        report = build_figure_report(book, notes, max_visuals=cap)
        report.save(output_dir / FIGURES_JSON)
        result = write_audiobook_script(book, profile, script_notes(notes), client=client)
    except (
        ExtractionError,
        GeminiError,
        ConfigError,
        AnalysisError,
        FigureError,
        ScriptError,
    ) as exc:
        _fail(str(exc))
        return
    result.save(output_dir / SCRIPT_JSON)
    (output_dir / SCRIPT_MD).write_text(result.to_markdown(), encoding="utf-8")

    typer.echo(f"Titel:    {book.title}")
    typer.echo(f"Autor:    {book.author or 'unbekannt'}")
    nonfiction = "Sachbuch" if profile.is_nonfiction else "Belletristik"
    subject = f", {profile.subject}" if profile.subject else ""
    typer.echo(f"Profil:   {profile.language}, {profile.genre} ({nonfiction}{subject})")
    typer.echo(f"Ton:      {profile.tone}")
    explained = sum(note.is_relevant for note in report.notes)
    decorative = sum(note.category is FigureCategory.DECORATIVE for note in report.notes)
    figures_line = (
        f"Abbildungen: {len(report.notes)} ausgewertet ({explained} erklärt, {decorative} "
        f"dekorativ), {report.images_sent} Bilder gesendet"
        + (f" (höchstens {report.max_visuals})" if report.max_visuals is not None else "")
    )
    if report.skipped_block_ids:
        figures_line += f", {len(report.skipped_block_ids)} übersprungen"
    typer.echo(figures_line)
    typer.echo(
        f"Skript:   {len(result.segments)} Segmente, {_thousands(result.script_chars)} Zeichen "
        f"(Quelle {_thousands(result.source_chars)}, höchstens {_thousands(result.max_chars)})"
    )
    for warning in result.warnings:
        typer.secho(f"Hinweis:  {warning}", fg=typer.colors.YELLOW)
    for name in results:
        typer.echo(f"Gespeichert: {output_dir / name}")


def _choice_text(result: ConversionResult) -> str:
    """'Auto-Mode (Gemini) – Stimme manuell, Stil automatisch' and similar."""
    podcast = result.mode is ConversionMode.PODCAST
    if not result.auto:
        return (
            "manuell (beide Stimmen und Stil vorgegeben)"
            if podcast
            else "manuell (Stimme und Stil vorgegeben)"
        )
    how = "Rückfallregel" if result.choice_source is ChoiceSource.RULES else "Gemini"
    keys = (
        (("voice", "Stimme A"), ("second_voice", "Stimme B"), ("style", "Stil"))
        if podcast
        else (("voice", "Stimme"), ("style", "Stil"))
    )
    parts = [
        f"{label} {'manuell' if key in result.manual else 'automatisch'}" for key, label in keys
    ]
    return f"Auto-Mode ({how}) – {', '.join(parts)}"


def _voice_text(voice_id: str, voice_name: str) -> str:
    return voice_id if voice_name == voice_id else f"{voice_name} ({voice_id})"


def _options_error(exc: ValidationError) -> str:
    messages = [str(error.get("msg", "")).removeprefix("Value error, ") for error in exc.errors()]
    return " ".join(messages) or str(exc)


def _duration(seconds: float) -> str:
    total = round(seconds)
    return f"{total // 60}:{total % 60:02d}"


@app.command()
def convert(
    source: Annotated[Path, typer.Argument(help="E-Book-Datei (PDF, EPUB, MOBI).")],
    voice: Annotated[
        str | None,
        typer.Option(
            "--voice",
            "--voice-a",
            help="Stimme, z. B. Rasalgethi (alle: book2audio voices); im Podcast-Modus "
            "Sprecher A (Gastgeber). Ohne Angabe wählt der Auto-Mode.",
        ),
    ] = None,
    second_voice: Annotated[
        str | None,
        typer.Option(
            "--voice-b",
            help="Nur Podcast-Modus: Stimme von Sprecher B (Fachperson), verschieden von "
            "Stimme A. Ohne Angabe wählt der Auto-Mode.",
        ),
    ] = None,
    mode: Annotated[
        ConversionMode,
        typer.Option(
            "--mode",
            "-m",
            help="audiobook: Hörbuch mit einer Stimme; podcast: Gespräch zweier Sprecher.",
        ),
    ] = ConversionMode.AUDIOBOOK,
    style: Annotated[
        str | None,
        typer.Option(
            help="Stil-Preset (z. B. sachlich-klar) oder eigener Text (höchstens 200 Zeichen); "
            "ohne Angabe wählt der Auto-Mode."
        ),
    ] = None,
    auto: Annotated[
        bool,
        typer.Option(
            "--auto/--manual",
            help="Auto-Mode (Standard): fehlende Angaben passend zum Buch wählen. --manual "
            f"nimmt stattdessen {config.DEFAULT_VOICE} / {config.DEFAULT_STYLE}.",
        ),
    ] = True,
    output_format: Annotated[
        OutputFormat, typer.Option("--format", "-f", help="Ausgabeformat.")
    ] = OutputFormat.MP3,
    out: Annotated[
        Path | None,
        typer.Option("--out", "-o", help="Ausgabeordner (Standard: output/<Dateiname>)."),
    ] = None,
    max_chars: MaxCharsOption = None,
) -> None:
    """E-Book vollständig in ein Hörbuch oder einen Podcast umwandeln (bis zur Audiodatei)."""
    try:
        options = ConvertOptions(
            mode=mode,
            auto=auto,
            voice=voice,
            second_voice=second_voice,
            style=style,
            output_format=output_format,
            max_chars=max_chars,
            output_dir=out,
        )
    except ValidationError as exc:
        _fail(_options_error(exc))
        return

    def show(event: ProgressEvent) -> None:
        prefix = f"[{event.index}/{event.total}] {event.label}"
        if event.status == "done":
            typer.echo(f"{prefix}: {event.detail or 'fertig'} ({event.percent:.0f} %)")
        elif event.detail is None:
            typer.echo(f"{prefix} …")
        else:
            typer.echo(f"      {event.detail} ({event.percent:.0f} %)")

    try:
        client = build_llm_client(Settings())
        result = pipeline.convert(source, options, show, client=client)
    except VoiceCatalogError as exc:
        _fail(str(exc))
        return
    except ConversionError as exc:
        label = next(s.label for s in pipeline.STEPS if s.id is exc.step)
        _fail(f"Schritt „{label}“ fehlgeschlagen: {exc}")
        return
    except CancelledError as exc:
        _fail(str(exc))
        return
    output_dir = out or _default_output_dir(source)
    typer.echo(f"Titel:    {result.title}")
    typer.echo(f"Autor:    {result.author or 'unbekannt'}")
    style_text = result.style or f"{result.style_label}: {result.style_instruction}"
    podcast = result.mode is ConversionMode.PODCAST
    if podcast:
        cast = " · ".join(
            f"{s.name} ({s.role_label}): {_voice_text(s.voice, s.voice_name)}"
            for s in result.speakers
        )
        typer.echo(f"Sprecher: {cast}")
        typer.echo(f"Stil:     {style_text}")
    else:
        voice_text = _voice_text(result.voice, result.voice_name)
        typer.echo(f"Stimme:   {voice_text} · Stil: {style_text}")
    typer.echo(f"Auswahl:  {_choice_text(result)}")
    typer.echo(f"Begründung: {result.choice_reason}")
    rounds = f"{result.segments} Runden und " if podcast else ""
    typer.echo(
        f"Zeichen:  {_thousands(result.processed_chars)} von {_thousands(result.total_chars)} "
        f"verarbeitet, Skript {_thousands(result.script_chars)} Zeichen in {rounds}"
        f"{result.chunks} Teilen"
    )
    for warning in result.warnings:
        typer.secho(f"Hinweis:  {warning}", fg=typer.colors.YELLOW)
    audio = output_dir / result.audio_file
    size = audio.stat().st_size / 1_000_000
    label = "Podcast: " if podcast else "Hörbuch: "
    typer.echo(
        f"{label} {audio} ({_duration(result.duration_s)} Minuten, "
        f"{f'{size:.1f}'.replace('.', ',')} MB)"
    )
    typer.echo(f"Gespeichert: {output_dir / pipeline.RESULT_JSON}")


@app.command(name="voices")
def list_voices() -> None:
    """Stimmen und Stil-Presets mit ihren Eigenschaften auflisten."""
    groups = (
        ("Klassische Stimmen (mehrsprachig)", voices.VoiceSource.CLASSIC),
        ("Deutsche Stimmen der Voice Library", voices.VoiceSource.LIBRARY),
    )
    for title, source in groups:
        typer.secho(title, bold=True)
        for voice in (v for v in voices.VOICES if v.source is source):
            default = "  [Vorauswahl --manual]" if voice.id == config.DEFAULT_VOICE else ""
            name = voice.id if voice.name == voice.id else f"{voice.id} ({voice.name})"
            typer.echo(
                f"  {name:<34} {voices.GENDER_LABELS[voice.gender]:<9} "
                f"{voices.PITCH_LABELS[voice.pitch]:<7} {voice.persona:<28} "
                f"{voice.description}{default}"
            )
        typer.echo("")
    typer.secho("Stil-Presets (--style)", bold=True)
    for preset in voices.STYLE_PRESETS:
        default = "  [Vorauswahl --manual]" if preset.id == config.DEFAULT_STYLE else ""
        typer.echo(f"  {preset.id:<16} {preset.description}{default}")
    typer.echo(
        f"  Eigener Stil: beliebiger Text, höchstens {voices.MAX_STYLE_CHARS} Zeichen, "
        'z. B. --style "ruhig, mit kleinen Pausen"'
    )
    typer.echo("")
    typer.echo(
        "Standard ohne --voice/--style: Auto-Mode – Stimme und Stil werden passend zu Inhalt "
        "und Ton des Buchs gewählt und begründet; eine einzelne Angabe legt nur ihren Teil fest."
    )


@app.command()
def serve(
    port: Annotated[int, typer.Option(help="Port auf 127.0.0.1.")] = 8000,
) -> None:
    """Die Web-Oberfläche lokal starten (nur erreichbar unter 127.0.0.1)."""
    from book2audio.web.app import create_app

    typer.echo(f"Book2Audio läuft unter http://{HOST}:{port} (Beenden mit Strg+C)")
    uvicorn.run(create_app(), host=HOST, port=port, log_level="info")
