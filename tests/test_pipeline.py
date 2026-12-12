"""Tests for `pipeline.convert` (fake client, no network)."""

from __future__ import annotations

import json
import threading
from pathlib import Path

import miniaudio
import pytest

from book2audio import config, pipeline
from book2audio.audio import read_wav_info
from book2audio.cancel import CancelledError
from book2audio.extract import load_book
from book2audio.figures import FigureAnalysis
from book2audio.llm import FakeLLMClient, GeminiInvalidResponseError
from book2audio.models import (
    Book,
    BookProfile,
    ConversionMode,
    ConversionResult,
    OutputFormat,
    Script,
    SpeechReport,
)
from book2audio.pipeline import (
    STEPS,
    ConversionError,
    ConvertOptions,
    ProgressEvent,
    StepId,
    convert,
    default_output_dir,
)
from book2audio.rewrite import ScriptDraft
from book2audio.voices import StyleError, UnknownVoiceError
from tests.pdf_factory import build_nonfiction_demo_pdf, build_text_pdf
from tests.test_cli_script import PARAGRAPHS, PROFILE, answers_for
from tests.test_figures import DECORATIVE

RESULT_FILES = (
    "book.json",
    "profile.json",
    "figures.json",
    "script.json",
    "script.md",
    "speech.json",
    "result.json",
)


@pytest.fixture
def pdf(clean_env: Path) -> Path:
    return build_text_pdf(clean_env / "waerme.pdf", PARAGRAPHS, title="Kleine Wärmelehre")


def fake_for(pdf: Path, tmp: Path, **kwargs) -> FakeLLMClient:
    book = load_book(pdf, tmp / "probe")
    return FakeLLMClient(
        structured_responses={BookProfile: PROFILE, ScriptDraft: answers_for(book)}, **kwargs
    )


def tts_calls(fake: FakeLLMClient) -> list:
    return [c for c in fake.calls if c.method == "synthesize_speech"]


def test_steps_have_stable_ids_labels_and_weights():
    assert [s.id for s in STEPS] == [
        StepId.EXTRACT,
        StepId.ANALYZE,
        StepId.FIGURES,
        StepId.SCRIPT,
        StepId.SPEECH,
        StepId.EXPORT,
    ]
    assert [s.id.value for s in STEPS] == [
        "extract",
        "analyze",
        "figures",
        "script",
        "speech",
        "export",
    ]
    assert [s.label for s in STEPS] == [
        "Einlesen",
        "Analyse",
        "Abbildungen",
        "Hörbuchfassung",
        "Vertonung",
        "Export",
    ]
    assert sum(s.weight for s in STEPS) == 100


def test_options_defaults_and_validation(tmp_path: Path):
    options = ConvertOptions()
    assert options.mode is ConversionMode.AUDIOBOOK
    # Task_08: without voice and style the auto mode chooses both (approved test change).
    assert options.voice is None
    assert options.style is None
    assert options.output_format is OutputFormat.MP3
    assert ConvertOptions(output_format="wav").output_format is OutputFormat.WAV
    with pytest.raises(ValueError):
        ConvertOptions(output_format="ogg")
    with pytest.raises(ValueError):
        ConvertOptions(unknown=1)


def test_convert_writes_all_artifacts_and_reports_monotonic_progress(pdf: Path, clean_env: Path):
    fake = fake_for(pdf, clean_env)
    events: list[ProgressEvent] = []
    out = clean_env / "ergebnis"

    result = convert(
        pdf,
        ConvertOptions(voice="Rasalgethi", style="sachlich-klar", output_dir=out),
        events.append,
        client=fake,
    )

    for name in RESULT_FILES:
        assert (out / name).is_file(), name
    audio = out / "audiobook.mp3"
    assert audio.is_file()
    parts = sorted((out / "parts").glob("c*.wav"))
    speech = SpeechReport.load(out / "speech.json")
    assert len(parts) == len(speech.chunks) == len(Script.load(out / "script.json").segments)

    decoded = miniaudio.mp3_read_file_s16(str(audio))
    assert decoded.num_frames / decoded.sample_rate == pytest.approx(result.duration_s, abs=0.15)

    percents = [e.percent for e in events]
    assert percents == sorted(percents)
    assert percents[0] == 0.0 and percents[-1] == 100.0
    assert events[-1].step is StepId.EXPORT and events[-1].status == "done"
    assert [e.step for e in events if e.status == "running" and e.detail is None] == [
        s.id for s in STEPS
    ]
    assert {e.total for e in events} == {6}
    speech_events = [e for e in events if e.step is StepId.SPEECH and e.status == "running"]
    assert len(speech_events) >= len(parts)  # one per finished chunk (plus the start)


def test_result_json_describes_the_run(pdf: Path, clean_env: Path):
    out = clean_env / "ergebnis"
    convert(
        pdf,
        ConvertOptions(voice="Rasalgethi", style="sachlich-klar", output_dir=out),
        client=fake_for(pdf, clean_env),
    )
    result = ConversionResult.load(out / "result.json")
    book = Book.load(out / "book.json")
    script = Script.load(out / "script.json")
    assert result.title == "Kleine Wärmelehre"
    assert result.mode is ConversionMode.AUDIOBOOK
    assert (result.voice, result.style) == ("Rasalgethi", "sachlich-klar")
    assert result.style_instruction.startswith("sachlich und klar")
    assert result.output_format is OutputFormat.MP3
    assert result.audio_file == "audiobook.mp3"
    assert (result.processed_chars, result.total_chars) == (book.body_chars, book.total_chars)
    assert result.script_chars == script.script_chars
    assert result.chunks == len(script.segments) == result.tts_requests
    assert result.fallback_used is False
    assert 1 < result.duration_s < 60
    names = {f.name for f in result.files}
    assert {"audiobook.mp3", "script.json", "script.md", "book.json"} <= names
    assert all(f.bytes > 0 for f in result.files)
    assert set(result.step_seconds) == {s.id.value for s in STEPS}
    raw = json.loads((out / "result.json").read_text(encoding="utf-8"))
    assert raw["voice"] == "Rasalgethi" and raw["mode"] == "audiobook"


def test_two_runs_send_exactly_the_chosen_voice_and_style(pdf: Path, clean_env: Path):
    first = fake_for(pdf, clean_env)
    second = fake_for(pdf, clean_env)
    convert(pdf, ConvertOptions(voice="Rasalgethi", style="sachlich-klar"), client=first)
    convert(
        pdf,
        ConvertOptions(voice="Sulafat", style="ruhig, mit kleinen Pausen nach jedem Gedanken"),
        client=second,
    )

    sachlich = "sachlich und klar, ruhiges gleichmäßiges Tempo, deutliche Aussprache"
    assert {(c.kwargs["voice"], c.kwargs["style"]) for c in tts_calls(first)} == {
        ("Rasalgethi", sachlich)
    }
    assert {(c.kwargs["voice"], c.kwargs["style"]) for c in tts_calls(second)} == {
        ("Sulafat", "ruhig, mit kleinen Pausen nach jedem Gedanken")
    }
    result = ConversionResult.load(default_output_dir(pdf) / "result.json")
    assert result.style is None and result.style_label == "eigener Stil"


def test_wav_output(pdf: Path, clean_env: Path):
    result = convert(pdf, ConvertOptions(output_format="wav"), client=fake_for(pdf, clean_env))
    out = default_output_dir(pdf)
    assert result.audio_file == "audiobook.wav"
    info = read_wav_info((out / "audiobook.wav").read_bytes())
    assert info.duration_s == pytest.approx(result.duration_s, abs=0.01)
    assert not (out / "audiobook.mp3").exists()


def test_total_duration_is_sum_of_parts_plus_pauses(pdf: Path, clean_env: Path):
    result = convert(pdf, ConvertOptions(), client=fake_for(pdf, clean_env))
    speech = SpeechReport.load(default_output_dir(pdf) / "speech.json")
    expected = (
        sum(c.duration_s for c in speech.chunks)
        + sum(c.pause_after_ms for c in speech.chunks) / 1000
        + (pipeline.LEAD_IN_MS + pipeline.TAIL_MS) / 1000
    )
    assert result.duration_s == pytest.approx(expected, abs=0.05)


def test_default_output_dir_and_old_results_are_removed(pdf: Path, clean_env: Path):
    out = default_output_dir(pdf)
    assert out == Path("output") / "waerme"
    out.mkdir(parents=True)
    (out / "audiobook.wav").write_bytes(b"alt")
    (out / "parts").mkdir()
    (out / "parts" / "c099.wav").write_bytes(b"alt")
    convert(pdf, ConvertOptions(), client=fake_for(pdf, clean_env))
    assert not (out / "audiobook.wav").exists()
    assert not (out / "parts" / "c099.wav").exists()
    assert (out / "audiobook.mp3").is_file()


def test_unknown_voice_or_too_long_style_fail_before_any_work(pdf: Path, clean_env: Path):
    fake = fake_for(pdf, clean_env)
    with pytest.raises(UnknownVoiceError):
        convert(pdf, ConvertOptions(voice="Rasalgeti"), client=fake)
    with pytest.raises(StyleError):
        convert(pdf, ConvertOptions(style="x" * 201), client=fake)
    assert fake.calls == []
    assert not default_output_dir(pdf).exists()


def test_stage_errors_become_conversion_errors_with_step(pdf: Path, clean_env: Path):
    book = load_book(pdf, clean_env / "probe")
    broken = answers_for(book)
    broken["segments"] = broken["segments"][:1]  # only the announcement: incomplete
    fake = FakeLLMClient(structured_responses={BookProfile: PROFILE, ScriptDraft: broken})
    with pytest.raises(ConversionError) as info:
        convert(pdf, ConvertOptions(), client=fake)
    assert info.value.step is StepId.SCRIPT
    assert str(info.value)  # German message of the stage
    with pytest.raises(ConversionError) as missing:
        convert(clean_env / "fehlt.pdf", ConvertOptions(), client=fake)
    assert missing.value.step is StepId.EXTRACT


def test_tts_failure_is_a_speech_step_error(pdf: Path, clean_env: Path):
    fake = fake_for(pdf, clean_env, audio_responses=[b""])
    with pytest.raises(ConversionError) as info:
        convert(pdf, ConvertOptions(), client=fake)
    assert info.value.step is StepId.SPEECH
    assert not (default_output_dir(pdf) / "audiobook.mp3").exists()


def test_cancel_between_steps(pdf: Path, clean_env: Path):
    cancel = threading.Event()
    fake = fake_for(pdf, clean_env)

    def on_progress(event: ProgressEvent) -> None:
        if event.step is StepId.SCRIPT and event.status == "done":
            cancel.set()

    with pytest.raises(CancelledError):
        convert(pdf, ConvertOptions(), on_progress, client=fake, cancel=cancel)
    assert tts_calls(fake) == []
    out = default_output_dir(pdf)
    assert (out / "script.json").is_file()  # finished steps are kept
    assert not (out / "result.json").exists()


def test_cancel_during_speech_stops_further_requests(clean_env: Path):
    paragraphs = [f"Absatz {n}: " + " ".join([PARAGRAPHS[n % 2]] * 3) for n in range(1, 6)]
    pdf = build_text_pdf(clean_env / "lang.pdf", paragraphs, title="Fünf Absätze")
    cancel = threading.Event()
    fake = fake_for(pdf, clean_env)
    original = fake.synthesize_speech

    def speak_and_cancel(text: str, **kwargs) -> bytes:
        cancel.set()  # the user cancels while the first request is running
        return original(text, **kwargs)

    fake.synthesize_speech = speak_and_cancel  # type: ignore[method-assign]
    with pytest.raises(CancelledError):
        convert(pdf, ConvertOptions(), client=fake, cancel=cancel)
    total = len(Script.load(default_output_dir(pdf) / "script.json").segments)
    assert total >= 3
    assert len(tts_calls(fake)) <= config.TTS_MAX_WORKERS < total
    assert not (default_output_dir(pdf) / "audiobook.mp3").exists()


def test_failed_figure_is_left_out_with_warning(clean_env: Path):
    pdf = build_nonfiction_demo_pdf(clean_env / "sachbuch-demo.pdf")
    book = load_book(pdf, clean_env / "probe")
    broken = GeminiInvalidResponseError("kaputt")
    fake = FakeLLMClient(
        structured_responses={
            BookProfile: PROFILE,
            FigureAnalysis: [broken, broken, DECORATIVE, DECORATIVE],
            ScriptDraft: answers_for(book),
        }
    )
    result = convert(pdf, ConvertOptions(), client=fake)
    chart_id = book.visual_blocks()[0].id
    assert any(chart_id in w and "ausgelassen" in w for w in result.warnings)
    assert (default_output_dir(pdf) / "audiobook.mp3").is_file()


# --- whole books (Task_14) -----------------------------------------------------------------


@pytest.mark.parametrize("mode", [ConversionMode.AUDIOBOOK, ConversionMode.PODCAST])
def test_long_book_is_converted_part_by_part_with_parts_on_disk(
    clean_env: Path, monkeypatch: pytest.MonkeyPatch, mode: ConversionMode
):
    monkeypatch.setattr(config, "SCRIPT_PART_CHARS", 1500)
    paragraphs = [
        f"Absatz {i}. " + "Wärme fließt vom warmen zum kalten Körper. " * 8 for i in range(20)
    ]
    long_pdf = build_text_pdf(clean_env / "lang.pdf", paragraphs, title="Kleine Wärmelehre")
    out = clean_env / "out"
    events: list[ProgressEvent] = []
    fake = FakeLLMClient(default_answers=True)

    result = convert(
        long_pdf,
        ConvertOptions(mode=mode, output_dir=out),
        events.append,
        client=fake,
    )

    script_details = [e.detail or "" for e in events if e.step is StepId.SCRIPT]
    assert any("Teil 1 von" in d for d in script_details)
    assert result.processed_chars == load_book(long_pdf, clean_env / "probe").body_chars > 3000
    parts = sorted((out / "parts").iterdir())
    assert parts and all(p.suffix == ".wav" for p in parts)
    assert len(parts) == result.chunks
    audio = out / result.audio_file
    decoded = miniaudio.mp3_read_file_s16(str(audio))
    assert decoded.duration == pytest.approx(result.duration_s, abs=0.2)


def test_environment_limit_applies_when_the_run_sets_none(
    clean_env: Path, monkeypatch: pytest.MonkeyPatch
):
    # BOOK2AUDIO_MAX_CHARS: a default limit, e.g. for acceptance runs through the web UI.
    monkeypatch.setenv("BOOK2AUDIO_MAX_CHARS", "600")
    paragraphs = [
        f"Absatz {i}. " + "Wärme fließt vom warmen zum kalten Körper. " * 8 for i in range(8)
    ]
    long_pdf = build_text_pdf(clean_env / "lang.pdf", paragraphs, title="Kleine Wärmelehre")
    fake = FakeLLMClient(default_answers=True)

    limited = convert(long_pdf, ConvertOptions(output_dir=clean_env / "a"), client=fake)
    explicit = convert(
        long_pdf, ConvertOptions(output_dir=clean_env / "b", max_chars=1200), client=fake
    )

    assert limited.processed_chars <= 600
    assert 600 < explicit.processed_chars <= 1200


def test_whole_books_interpret_every_figure(clean_env: Path, monkeypatch: pytest.MonkeyPatch):
    # The MAX_VISUALS cap only applies to runs limited by max_chars (Task_14).
    monkeypatch.setattr(config, "MAX_VISUALS", 1)
    demo = build_nonfiction_demo_pdf(clean_env / "demo.pdf")
    fake = FakeLLMClient(default_answers=True)

    whole = convert(demo, ConvertOptions(output_dir=clean_env / "a"), client=fake)
    whole_calls = sum(c.kwargs.get("schema") is FigureAnalysis for c in fake.calls)
    fake.calls.clear()
    convert(demo, ConvertOptions(output_dir=clean_env / "b", max_chars=5000), client=fake)
    limited_calls = sum(c.kwargs.get("schema") is FigureAnalysis for c in fake.calls)

    assert whole.processed_chars > 0
    assert whole_calls == 3
    assert limited_calls == 1
