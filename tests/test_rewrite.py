"""Tests for the audiobook script (fake client, no network)."""

from __future__ import annotations

import pytest

from book2audio import config
from book2audio.llm import FakeLLMClient, GeminiInvalidResponseError
from book2audio.models import (
    Book,
    BookProfile,
    FigureBlock,
    HeadingBlock,
    ParagraphBlock,
    SegmentKind,
    SourceFormat,
    TableBlock,
)
from book2audio.rewrite import (
    ScriptDraft,
    ScriptError,
    ScriptTooLongError,
    write_audiobook_script,
)

PROFILE = BookProfile(
    language="de",
    genre="Populärwissenschaftliches Sachbuch",
    is_nonfiction=True,
    subject="Thermodynamik",
    tone="sachlich, freundlich",
    audience="interessierte Laien",
    summary="Einführung in die Wärmelehre.",
)

HEADING = "Erstes Kapitel"
PARA_1 = (
    "Wärme fließt immer vom warmen zum kalten Körper, nie umgekehrt (vgl. S. 12). "
    "Wer einen heißen Topf auf den kalten Tisch stellt, kann das jeden Tag beobachten."
)
PARA_2 = (
    "Bei 20 °C z. B. kühlt ein Tee in etwa 30 min ab; das beschreibt der zweite Hauptsatz. "
    "Er gehört zu den sichersten Aussagen der ganzen Physik."
)


def make_book(*, with_visuals: bool = False) -> Book:
    blocks: list = [
        HeadingBlock(id="b0005", text=HEADING, level=1),
        ParagraphBlock(id="b0006", text=PARA_1),
    ]
    if with_visuals:
        blocks.append(FigureBlock(id="b0007", image_path="images/b0007.png", caption="Abb. 1"))
    blocks.append(ParagraphBlock(id="b0008", text=PARA_2))
    if with_visuals:
        blocks.append(TableBlock(id="b0009", cells=[["a", "b"], ["1", "2"]]))
    return Book(
        title="Kleine Wärmelehre",
        author="Erika Mustermann",
        source_format=SourceFormat.PDF,
        source_name="waerme.pdf",
        total_chars=1000,
        blocks=blocks,
    )


ANNOUNCEMENT = {
    "kind": "announcement",
    "text": "Kleine Wärmelehre, von Erika Mustermann.",
    "source_block_ids": [],
}
TRANSITION = {"kind": "transition", "text": "Erstes Kapitel.", "source_block_ids": ["b0005"]}
NARRATION_1 = {
    "kind": "narration",
    "text": "Wärme fließt immer vom warmen zum kalten Körper, niemals umgekehrt. "
    "Wer einen heißen Topf auf den kalten Tisch stellt, kann das jeden Tag beobachten.",
    "source_block_ids": ["b0006"],
}
NARRATION_2 = {
    "kind": "narration",
    "text": "Bei zwanzig Grad Celsius zum Beispiel kühlt ein Tee in etwa dreißig Minuten ab."
    " <short pause> Das beschreibt der zweite Hauptsatz."
    " Er gehört zu den sichersten Aussagen der ganzen Physik.",
    "source_block_ids": ["b0008"],
}


def draft(*segments: dict) -> dict:
    return {"segments": list(segments)}


GOOD = draft(ANNOUNCEMENT, TRANSITION, NARRATION_1, NARRATION_2)


def with_last(**changes: object) -> dict:
    """GOOD, but with the last narration segment changed."""
    return draft(ANNOUNCEMENT, TRANSITION, NARRATION_1, {**NARRATION_2, **changes})


def run(responses, book: Book | None = None, **kwargs):
    fake = FakeLLMClient(structured_responses={ScriptDraft: responses})
    script = write_audiobook_script(book or make_book(), PROFILE, client=fake, **kwargs)
    return script, fake


def test_valid_answer_becomes_script_with_ids_kinds_sources_in_order():
    script, fake = run(GOOD)

    assert [s.id for s in script.segments] == ["s001", "s002", "s003", "s004"]
    assert [s.kind for s in script.segments] == [
        SegmentKind.ANNOUNCEMENT,
        SegmentKind.TRANSITION,
        SegmentKind.NARRATION,
        SegmentKind.NARRATION,
    ]
    assert script.segments[2].text == NARRATION_1["text"]
    assert script.segments[3].source_block_ids == ["b0008"]
    assert script.language == "de"
    assert script.title == "Kleine Wärmelehre"
    assert script.author == "Erika Mustermann"
    assert script.source_name == "waerme.pdf"
    assert script.source_chars == make_book().body_chars
    assert script.max_chars == int(make_book().body_chars * config.MAX_SCRIPT_RATIO)
    assert len(fake.calls) == 1
    call = fake.calls[0]
    assert call.kwargs["model"] == config.MODEL_TEXT
    assert call.kwargs["schema"] is ScriptDraft
    assert call.kwargs["system_instruction"]


def test_prompt_contains_book_text_block_ids_profile_and_metadata():
    _, fake = run(GOOD)

    prompt = fake.calls[0].prompt
    for text in (HEADING, PARA_1, PARA_2):
        assert text in prompt
    for block_id in ("b0005", "b0006", "b0008"):
        assert block_id in prompt
    for value in (
        PROFILE.genre,
        PROFILE.tone,
        PROFILE.audience,
        PROFILE.subject,
        "Kleine Wärmelehre",
        "Erika Mustermann",
    ):
        assert value in prompt
    assert str(int(make_book().body_chars * config.MAX_SCRIPT_RATIO)) in prompt
    assert "{{" not in prompt


def test_system_instruction_states_the_core_rules():
    _, fake = run(GOOD)

    rules = fake.calls[0].kwargs["system_instruction"]
    for phrase in ("<short pause>", "Sprache", "erfinde", "Abkürzungen", "Zahlen", "Markdown"):
        assert phrase in rules


def test_segment_order_is_preserved():
    split = [
        {**NARRATION_1, "text": "Wärme fließt vom warmen zum kalten Körper."},
        {**NARRATION_1, "text": "Niemals ist es umgekehrt, egal wie lange man wartet."},
    ]
    script, _ = run(draft(ANNOUNCEMENT, TRANSITION, *split, NARRATION_2))

    assert [s.text for s in script.segments[2:4]] == [s["text"] for s in split]


def test_invalid_json_is_retried_exactly_once():
    script, fake = run([GeminiInvalidResponseError("kaputt"), GOOD])

    assert len(script.segments) == 4
    assert len(fake.calls) == 2


def test_two_invalid_answers_raise_script_error_after_two_calls():
    with pytest.raises(ScriptError, match="Hörbuchfassung"):
        run([GeminiInvalidResponseError("kaputt")])


def test_two_invalid_answers_make_exactly_two_calls():
    fake = FakeLLMClient(structured_responses={ScriptDraft: [GeminiInvalidResponseError("x")]})

    with pytest.raises(ScriptError):
        write_audiobook_script(make_book(), PROFILE, client=fake)
    assert len(fake.calls) == 2


@pytest.mark.parametrize(
    ("bad", "reason"),
    [
        (draft(TRANSITION, NARRATION_1, NARRATION_2), "Ansage"),
        (draft(ANNOUNCEMENT, TRANSITION, NARRATION_2), "b0006"),  # paragraph left out
        (draft(ANNOUNCEMENT, TRANSITION, NARRATION_2, NARRATION_1), "Reihenfolge"),
        (
            with_last(source_block_ids=[]),
            "Quellblock",
        ),
        (
            with_last(source_block_ids=["b9999"]),
            "b9999",
        ),
        (
            with_last(text="## Titel"),
            "Markdown",
        ),
        (
            with_last(text="Er lacht (leise)."),
            "Klammer",
        ),
        (
            with_last(text="Ha. <laugh> Ja."),
            "<laugh>",
        ),
        (with_last(kind="figure"), "figure"),
    ],
)
def test_structurally_invalid_scripts_are_retried_once_with_reason(bad: dict, reason: str):
    script, fake = run([bad, GOOD])

    assert len(script.segments) == 4
    assert len(fake.calls) == 2
    assert reason in fake.calls[1].prompt


def test_structural_problem_twice_raises_script_error():
    bad = draft(TRANSITION, NARRATION_1, NARRATION_2)

    with pytest.raises(ScriptError):
        run([bad])


def test_length_cap_triggers_one_retry_then_accepts_shorter_script():
    long_text = NARRATION_2["text"] + " Und noch mehr Text, der so nicht im Buch steht." * 20
    too_long = with_last(text=long_text)

    script, fake = run([too_long, GOOD])

    assert script.script_chars <= script.max_chars
    assert len(fake.calls) == 2
    assert "zu lang" in fake.calls[1].prompt


def test_length_cap_raises_after_two_too_long_scripts():
    long_text = NARRATION_2["text"] + " Und noch mehr Text, der so nicht im Buch steht." * 20
    too_long = with_last(text=long_text)

    with pytest.raises(ScriptTooLongError, match="130"):
        run([too_long])


def test_length_cap_is_configurable():
    with pytest.raises(ScriptTooLongError):
        run([GOOD], max_ratio=0.5)


def test_much_shorter_script_counts_as_summary_and_is_retried():
    summary = draft(
        ANNOUNCEMENT,
        {**TRANSITION, "text": "Kapitel."},
        {"kind": "narration", "text": "Wärme fließt.", "source_block_ids": ["b0006", "b0008"]},
    )

    script, fake = run([summary, GOOD])

    assert len(script.segments) == 4
    assert "zu kurz" in fake.calls[1].prompt


def test_figures_and_tables_without_notes_are_left_out():
    script, fake = run(GOOD, book=make_book(with_visuals=True))

    prompt = fake.calls[0].prompt
    assert "b0007" not in prompt
    assert "b0009" not in prompt
    assert all(s.kind not in (SegmentKind.FIGURE, SegmentKind.TABLE) for s in script.segments)


def test_figure_notes_are_offered_and_must_become_figure_and_table_segments():
    notes = {
        "b0007": "Die Abbildung zeigt einen Becher Tee, dessen Temperaturkurve flach abfällt.",
        "b0009": "Die Tabelle stellt zwei Messwerte gegenüber: a ist eins, b ist zwei.",
    }
    figure = {"kind": "figure", "text": notes["b0007"], "source_block_ids": ["b0007"]}
    table = {"kind": "table", "text": notes["b0009"], "source_block_ids": ["b0009"]}
    complete = draft(ANNOUNCEMENT, TRANSITION, NARRATION_1, figure, NARRATION_2, table)

    script, fake = run([GOOD, complete], book=make_book(with_visuals=True), figure_notes=notes)

    first_prompt = fake.calls[0].prompt
    assert notes["b0007"] in first_prompt and notes["b0009"] in first_prompt
    assert "b0007" in fake.calls[1].prompt  # the first answer forgot the figure
    assert [s.kind for s in script.segments][3:] == [
        SegmentKind.FIGURE,
        SegmentKind.NARRATION,
        SegmentKind.TABLE,
    ]
    notes_chars = sum(len(n) for n in notes.values())
    assert script.max_chars == int(
        (make_book(with_visuals=True).body_chars + notes_chars) * config.MAX_SCRIPT_RATIO
    )


def test_figure_notes_for_unknown_blocks_are_rejected():
    fake = FakeLLMClient(structured_responses={ScriptDraft: GOOD})

    with pytest.raises(ValueError):
        write_audiobook_script(make_book(), PROFILE, {"b0006": "kein Bild"}, client=fake)
    assert fake.calls == []


def test_speakability_warnings_are_recorded_but_do_not_fail():
    sloppy_text = (
        NARRATION_2["text"]
        .replace("zum Beispiel", "z. B.")
        .replace("zwanzig Grad Celsius", "20 °C")
    )
    sloppy = {**NARRATION_2, "text": sloppy_text}

    script, fake = run(draft(ANNOUNCEMENT, TRANSITION, NARRATION_1, sloppy))

    assert len(fake.calls) == 1
    joined = " ".join(script.warnings)
    assert "z. B." in joined
    assert "20" in joined


def test_clean_script_has_no_warnings():
    script, _ = run(GOOD)

    assert script.warnings == []


def test_pause_tags_at_segment_edges_are_removed_because_tts_adds_segment_pauses():
    edged = draft(
        {**ANNOUNCEMENT, "text": ANNOUNCEMENT["text"] + " <short pause>"},
        {**TRANSITION, "text": "<long pause> Erstes Kapitel. <short pause>"},
        NARRATION_1,
        NARRATION_2,
    )

    script, _ = run(edged)

    assert script.segments[0].text == ANNOUNCEMENT["text"]
    assert script.segments[1].text == "Erstes Kapitel."
    assert "<short pause>" in script.segments[3].text  # tags inside a segment stay


def test_too_long_retry_states_how_many_characters_must_go():
    long_text = NARRATION_2["text"] + " Und noch mehr Text, der so nicht im Buch steht." * 20
    too_long = with_last(text=long_text)

    _, fake = run([too_long, GOOD])

    first_length = len("\n\n".join(s["text"] for s in too_long["segments"]))
    limit = int(make_book().body_chars * config.MAX_SCRIPT_RATIO)
    assert f"{first_length - limit} Zeichen zu viel" in fake.calls[1].prompt


# --- Task_06: tolerance band above the target length, richer figure notes ---------------


def padded_to(ratio: float) -> dict:
    """GOOD with the last narration padded so the script has about `ratio` × source."""
    source = make_book().body_chars
    base = len("\n\n".join(s["text"] for s in GOOD["segments"]))
    filler = " Ausgeschrieben wird der Satz länger."
    pad = int(source * ratio) - base
    text = NARRATION_2["text"] + (filler * (pad // len(filler) + 1))[:pad]
    return with_last(text=text)


def test_hard_ratio_constant_sits_above_the_target_ratio():
    assert config.MAX_SCRIPT_RATIO == 1.3
    assert config.HARD_SCRIPT_RATIO == 1.75


def test_script_between_target_and_hard_cap_is_accepted_after_the_retry_with_a_warning():
    script, fake = run([padded_to(1.5), padded_to(1.45)])

    assert len(fake.calls) == 2
    assert "zu lang" in fake.calls[1].prompt
    ratio = script.script_chars / script.source_chars
    assert 1.3 < ratio < 1.75
    assert any("länger als der Zielwert" in w for w in script.warnings)
    assert script.max_chars == int(script.source_chars * config.MAX_SCRIPT_RATIO)


def test_script_above_the_hard_cap_after_the_retry_raises():
    with pytest.raises(ScriptTooLongError, match="175"):
        run([padded_to(1.5), padded_to(1.9)])


def test_shorter_retry_within_target_has_no_length_warning():
    script, fake = run([padded_to(1.5), GOOD])

    assert len(fake.calls) == 2
    assert script.warnings == []


def test_hard_ratio_is_configurable():
    with pytest.raises(ScriptTooLongError):
        run([padded_to(1.5)], hard_ratio=1.4)
    script, _ = run([padded_to(1.5)], hard_ratio=1.6)
    assert script.warnings


def test_figure_note_objects_are_accepted_and_irrelevant_ones_ignored():
    from book2audio.models import FigureCategory, FigureNote, FigureRelevance

    chart = FigureNote(
        block_id="b0007",
        block_type="figure",
        category=FigureCategory.DIAGRAM,
        relevance=FigureRelevance.HIGH,
        key_message="Der Tee kühlt erst schnell, dann langsam ab.",
        explanation="Das Diagramm zeigt, wie ein Tee abkühlt: erst schnell, dann langsam.",
    )
    decorative = FigureNote(
        block_id="b0009",
        block_type="table",
        category=FigureCategory.DECORATIVE,
        relevance=FigureRelevance.NONE,
    )
    figure = {"kind": "figure", "text": chart.explanation, "source_block_ids": ["b0007"]}
    answer = draft(ANNOUNCEMENT, TRANSITION, NARRATION_1, figure, NARRATION_2)

    script, fake = run(
        answer,
        book=make_book(with_visuals=True),
        figure_notes={"b0007": chart, "b0009": decorative},
    )

    prompt = fake.calls[0].prompt
    assert chart.key_message in prompt
    assert "Diagramm" in prompt
    assert "b0009" not in prompt
    assert script.source_chars == make_book(with_visuals=True).body_chars + len(chart.explanation)
    assert [s.kind for s in script.segments][3] is SegmentKind.FIGURE


# --- whole books: part by part (Task_14) --------------------------------------------------


def long_book(chapters: int = 6, paragraphs: int = 4) -> Book:
    blocks: list = []
    number = 1
    for chapter in range(1, chapters + 1):
        blocks.append(HeadingBlock(id=f"b{number:04d}", text=f"Kapitel {chapter}", level=1))
        number += 1
        for paragraph in range(paragraphs):
            text = f"Kapitel {chapter}, Absatz {paragraph}: " + "Wärme fließt weiter. " * 50
            blocks.append(ParagraphBlock(id=f"b{number:04d}", text=text))
            number += 1
    return Book(
        title="Kleine Wärmelehre",
        author="Erika Mustermann",
        source_format=SourceFormat.PDF,
        source_name="waerme.pdf",
        total_chars=1,
        blocks=blocks,
    )


def script_calls(fake: FakeLLMClient) -> list:
    return [c for c in fake.calls if c.kwargs.get("schema") is ScriptDraft]


def test_long_book_is_rewritten_part_by_part():
    book = long_book()
    fake = FakeLLMClient(default_answers=True)
    done: list[tuple[int, int]] = []

    script = write_audiobook_script(
        book,
        PROFILE,
        client=fake,
        part_chars=2500,
        on_part_done=lambda d, t: done.append((d, t)),
    )

    calls = script_calls(fake)
    assert len(calls) > 3
    assert [s.kind for s in script.segments].count(SegmentKind.ANNOUNCEMENT) == 1
    assert script.segments[0].kind is SegmentKind.ANNOUNCEMENT
    assert [s.id for s in script.segments] == [
        f"s{i:03d}" for i in range(1, len(script.segments) + 1)
    ]
    covered = [i for s in script.segments for i in s.source_block_ids]
    assert covered == [b.id for b in book.blocks]
    assert script.source_chars == book.body_chars
    assert sorted(done) == [(i, len(calls)) for i in range(1, len(calls) + 1)]
    first, *rest = sorted(calls, key=lambda c: "Teil 1 von" not in c.prompt)
    assert "Teil 1 von" in first.prompt
    assert all("Fortsetzung" in c.prompt for c in rest)


def test_continuation_part_must_not_repeat_the_announcement():
    book = long_book(chapters=2, paragraphs=4)
    fake = FakeLLMClient(default_answers=True)
    write_audiobook_script(book, PROFILE, client=fake, part_chars=2500, max_workers=1)
    answers = [fake_answer for fake_answer in _answers(fake)]
    second = answers[1]
    with_announcement = {
        "segments": [{"kind": "announcement", "text": "Noch einmal.", "source_block_ids": []}]
        + second["segments"]
    }
    replay = FakeLLMClient(
        structured_responses={ScriptDraft: [answers[0], with_announcement, second, *answers[2:]]}
    )

    script = write_audiobook_script(book, PROFILE, client=replay, part_chars=2500, max_workers=1)

    assert len(script_calls(replay)) == len(answers) + 1  # one retry for the second part
    assert "Ansage" in script_calls(replay)[2].prompt
    assert [s.kind for s in script.segments].count(SegmentKind.ANNOUNCEMENT) == 1


def _answers(fake: FakeLLMClient) -> list[dict]:
    from book2audio.llm.fake_defaults import default_answer

    return [default_answer(ScriptDraft, c.prompt) for c in script_calls(fake)]


def test_short_book_prompt_has_no_part_note():
    fake = FakeLLMClient(default_answers=True)

    write_audiobook_script(make_book(), PROFILE, client=fake)

    (call,) = script_calls(fake)
    assert "Teil 1 von" not in call.prompt
    assert "Fortsetzung" not in call.prompt


def test_too_long_part_names_the_part():
    book = long_book(chapters=2, paragraphs=4)
    fake = FakeLLMClient(default_answers=True)
    write_audiobook_script(book, PROFILE, client=fake, part_chars=2500, max_workers=1)
    answers = _answers(fake)
    bloated = {
        "segments": [
            {**s, "text": s["text"] * 3} if s["kind"] == "narration" else s
            for s in answers[1]["segments"]
        ]
    }
    replay = FakeLLMClient(structured_responses={ScriptDraft: [answers[0], bloated]})

    with pytest.raises(ScriptTooLongError, match=r"Teil 2 von"):
        write_audiobook_script(book, PROFILE, client=replay, part_chars=2500, max_workers=1)
