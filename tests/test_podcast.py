"""Tests for the podcast dialogue script (`podcast.write_podcast_script`, fake client)."""

from __future__ import annotations

import pytest

from book2audio import config
from book2audio.llm import FakeLLMClient, GeminiInvalidResponseError
from book2audio.models import (
    Book,
    BookProfile,
    FigureBlock,
    FigureCategory,
    FigureNote,
    FigureRelevance,
    HeadingBlock,
    ParagraphBlock,
    PodcastScript,
    SourceFormat,
    SpeakerRole,
)
from book2audio.podcast import (
    MIN_PODCAST_TURNS,
    PodcastDraft,
    PodcastError,
    PodcastTooLongError,
    podcast_speakers,
    write_podcast_script,
)
from book2audio.voices import resolve_voice

P1 = (
    "Wärme fließt immer vom warmen zum kalten Körper. Das gilt überall in der Natur, vom "
    "Teekessel bis zu den Sternen, und niemand hat je eine Ausnahme beobachtet. Physiker "
    "nennen diese Erfahrung den zweiten Hauptsatz der Wärmelehre. Er erklärt, warum ein "
    "Eiswürfel im Glas schmilzt und warum ein Ofen ein kaltes Zimmer erwärmt, aber nie "
    "umgekehrt. Hinter dem Gesetz steckt die Bewegung unzähliger kleiner Teilchen, die "
    "sich ständig anstoßen und dabei Energie weitergeben, bis überall dieselbe "
    "Temperatur herrscht."
)
P2 = (
    "Ein heißer Tee kühlt deshalb in einer kalten Küche nach und nach ab, bis er so warm ist "
    "wie die Luft um ihn herum. Dann fließt keine Wärme mehr. Am Anfang geht das schnell, "
    "denn der Unterschied zwischen Tee und Luft ist groß. Je kleiner der Unterschied wird, "
    "desto langsamer kühlt der Tee ab. Wer seinen Tee länger warm halten will, nimmt deshalb "
    "eine dicke Tasse oder legt einen Deckel darauf, damit weniger Wärme entweicht."
)
EXPLANATION = (
    "Das Diagramm zeigt, wie ein Tee von neunzig Grad in zwanzig Minuten auf vierzig Grad "
    "abkühlt; anfangs schnell, dann immer langsamer."
)

PROFILE = BookProfile(
    language="de",
    genre="Sachbuch",
    is_nonfiction=True,
    subject="Physik",
    tone="sachlich",
    audience="Laien",
    summary="Wärmelehre in Kürze.",
)


def make_book(*, figure: bool = False, author: str | None = "Erika Muster") -> Book:
    blocks = [
        HeadingBlock(id="b0001", text="Erstes Kapitel"),
        ParagraphBlock(id="b0002", text=P1),
    ]
    if figure:
        blocks.append(FigureBlock(id="b0003", image_path="images/b0003.png", caption="Abb. 1"))
    blocks.append(ParagraphBlock(id="b0004", text=P2))
    return Book(
        title="Kleine Wärmelehre",
        author=author,
        language="de",
        source_format=SourceFormat.PDF,
        source_name="waerme.pdf",
        total_chars=5000,
        blocks=blocks,
    )


NOTE = FigureNote(
    block_id="b0003",
    block_type="figure",
    category=FigureCategory.DIAGRAM,
    relevance=FigureRelevance.HIGH,
    key_message="Tee kühlt erst schnell, dann langsam ab.",
    explanation=EXPLANATION,
)


def t(speaker: str, text: str, ids: list[str] | None = None, style: str = "") -> dict:
    return {"speaker": speaker, "text": text, "style": style, "source_block_ids": ids or []}


def good_turns(*, figure: bool = False) -> list[dict]:
    turns = [
        t(
            "host",
            "Willkommen! Heute geht es um Kleine Wärmelehre von Erika Muster.",
            [],
            "fröhlich",
        ),
        t("expert", "Hallo Lena, schön, dabei zu sein.", []),
        t("host", "Fangen wir an: In welche Richtung fließt Wärme eigentlich?", ["b0001"]),
        t("expert", P1, ["b0002"]),
    ]
    if figure:
        turns += [
            t("host", "Im Buch gibt es dazu ein Diagramm. Was zeigt es?", ["b0003"]),
            t("expert", EXPLANATION, ["b0003"]),
        ]
    turns += [
        t("host", "Und was heißt das für meinen Tee?", ["b0004"]),
        t("expert", P2, ["b0004"]),
        t("host", "Danke, Jonas! Das war unser Ausflug in die Wärmelehre.", []),
    ]
    return turns


def fake_with(*answers) -> FakeLLMClient:
    return FakeLLMClient(structured_responses={PodcastDraft: list(answers)})


def podcast_calls(fake: FakeLLMClient) -> list:
    return [c for c in fake.calls if c.method == "generate_structured"]


def test_valid_dialogue_becomes_a_podcast_script_with_two_speakers():
    fake = fake_with({"turns": good_turns()})
    script = write_podcast_script(make_book(), PROFILE, client=fake)

    assert isinstance(script, PodcastScript)
    assert [s.role for s in script.speakers] == [SpeakerRole.HOST, SpeakerRole.EXPERT]
    assert {turn.speaker for turn in script.turns} == {SpeakerRole.HOST, SpeakerRole.EXPERT}
    assert [turn.id for turn in script.turns][:3] == ["t001", "t002", "t003"]
    assert script.turns[0].style == "fröhlich"
    assert script.turns[1].style is None
    assert script.turns[3].source_block_ids == ["b0002"]
    assert script.title == "Kleine Wärmelehre" and script.author == "Erika Muster"
    assert script.source_chars == make_book().body_chars
    assert script.max_chars == int(script.source_chars * config.MAX_SCRIPT_RATIO)
    assert script.warnings == []
    call = podcast_calls(fake)[0]
    assert call.kwargs["model"] == config.MODEL_TEXT
    assert "Podcast" in call.kwargs["system_instruction"]


def test_prompt_contains_book_profile_speakers_budget_and_blocks():
    fake = fake_with({"turns": good_turns(figure=True)})
    speakers = podcast_speakers("de", resolve_voice("Puck"), resolve_voice("Kore"))
    write_podcast_script(
        make_book(figure=True), PROFILE, {"b0003": NOTE}, client=fake, speakers=speakers
    )

    prompt = podcast_calls(fake)[0].prompt
    for expected in ("Kleine Wärmelehre", "Erika Muster", "Physik", "[b0002]", P1, EXPLANATION):
        assert expected in prompt
    assert NOTE.key_message in prompt
    host, expert = speakers
    assert f"{host.name}" in prompt and f"{expert.name}" in prompt
    source = make_book(figure=True).body_chars + len(EXPLANATION)
    assert str(int(source * config.MAX_SCRIPT_RATIO)) in prompt
    assert str(MIN_PODCAST_TURNS) in prompt


def test_speaker_names_follow_language_and_voice_gender():
    host, expert = podcast_speakers("de", resolve_voice("Puck"), resolve_voice("Kore"))
    assert (host.role, expert.role) == (SpeakerRole.HOST, SpeakerRole.EXPERT)
    assert host.name != expert.name
    same_a, same_b = podcast_speakers("de", resolve_voice("Kore"), resolve_voice("Leda"))
    assert same_a.name != same_b.name  # same gender, still two names
    en_host, _ = podcast_speakers("en-GB", resolve_voice("Kore"), resolve_voice("Charon"))
    de_host, _ = podcast_speakers("de", resolve_voice("Kore"), resolve_voice("Charon"))
    assert en_host.name != de_host.name
    default = podcast_speakers("fr")  # unknown language, no voices: still two names
    assert len({s.name for s in default}) == 2


def test_figure_explanation_is_required_in_the_dialogue():
    without_figure = good_turns()  # never mentions b0003
    fake = fake_with({"turns": without_figure}, {"turns": good_turns(figure=True)})
    script = write_podcast_script(make_book(figure=True), PROFILE, {"b0003": NOTE}, client=fake)

    assert len(podcast_calls(fake)) == 2
    assert "b0003" in podcast_calls(fake)[1].prompt
    assert any("b0003" in turn.source_block_ids for turn in script.turns)


@pytest.mark.parametrize(
    ("turns", "reason"),
    [
        ([d for d in good_turns() if d["speaker"] == "host"], "beide Sprecher"),
        (good_turns()[:4], "mindestens"),
        ([good_turns()[1], *good_turns()], "Gastgeber"),
        (
            [
                *good_turns()[:3],
                t("host", "Noch etwas.", []),
                t("host", "Und das.", []),
                *good_turns()[3:],
            ],
            "hintereinander",
        ),
        ([*good_turns()[:-1], t("host", "Danke **Jonas**!", [])], "Markdown"),
        ([*good_turns()[:-1], t("host", "Danke <laugh> Jonas!", [])], "Tags"),
        ([*good_turns()[:-1], t("host", "Danke.", ["b9999"])], "unbekannte"),
        ([d for d in good_turns() if d["source_block_ids"] != ["b0004"]], "b0004"),
        (
            [t("host", "Willkommen bei unserem Podcast!", []), *good_turns()[1:]],
            "Titel",
        ),
    ],
)
def test_invalid_dialogue_is_retried_once_with_the_reason(turns, reason):
    fake = fake_with({"turns": turns}, {"turns": good_turns()})
    script = write_podcast_script(make_book(), PROFILE, client=fake)

    calls = podcast_calls(fake)
    assert len(calls) == 2
    assert reason in calls[1].prompt
    assert len(script.turns) == len(good_turns())


def test_two_invalid_answers_raise_podcast_error():
    bad = {"turns": good_turns()[:3]}
    fake = fake_with(bad, bad)
    with pytest.raises(PodcastError, match="Podcast"):
        write_podcast_script(make_book(), PROFILE, client=fake)


def test_schema_mismatch_twice_raises_podcast_error():
    fake = fake_with(GeminiInvalidResponseError("kaputt"), GeminiInvalidResponseError("kaputt"))
    with pytest.raises(PodcastError):
        write_podcast_script(make_book(), PROFILE, client=fake)


def padded(extra: int) -> list[dict]:
    turns = good_turns()
    turns[-2] = t("expert", P2 + " " + "Ja, wirklich. " * extra, ["b0004"])
    return turns


def test_length_above_target_is_retried_then_accepted_with_warning():
    source = make_book().body_chars
    target = int(source * config.MAX_SCRIPT_RATIO)
    too_long = padded(30)
    length = len("\n\n".join(d["text"].strip() for d in too_long))
    assert target < length <= int(source * config.HARD_SCRIPT_RATIO)

    fake = fake_with({"turns": too_long}, {"turns": too_long})
    script = write_podcast_script(make_book(), PROFILE, client=fake)

    assert len(podcast_calls(fake)) == 2
    assert "zu lang" in podcast_calls(fake)[1].prompt
    assert script.script_chars == length
    assert any("Zielwert" in warning for warning in script.warnings)


def test_length_above_hard_cap_fails():
    way_too_long = padded(200)
    fake = fake_with({"turns": way_too_long}, {"turns": way_too_long})
    with pytest.raises(PodcastTooLongError, match="zu lang"):
        write_podcast_script(make_book(), PROFILE, client=fake)


def test_too_long_first_answer_and_good_second_answer_has_no_warning():
    fake = fake_with({"turns": padded(30)}, {"turns": good_turns()})
    script = write_podcast_script(make_book(), PROFILE, client=fake)
    assert script.warnings == []


def test_far_too_short_dialogue_is_rejected():
    short = [
        t("host", "Willkommen zu Kleine Wärmelehre von Erika Muster.", []),
        t("expert", "Wärme fließt.", ["b0002"]),
        t("host", "Und dann?", ["b0001"]),
        t("expert", "Tee kühlt ab.", ["b0004"]),
        t("host", "Danke!", []),
        t("expert", "Gern.", []),
    ]
    fake = fake_with({"turns": short}, {"turns": good_turns()})
    write_podcast_script(make_book(), PROFILE, client=fake)
    assert "zu kurz" in podcast_calls(fake)[1].prompt


def test_edge_pause_tags_are_removed_and_digits_give_a_warning():
    turns = good_turns()
    turns[2] = t(
        "host", "<short pause> Fangen wir an: Was passiert bei 90 Grad? <long pause>", ["b0001"]
    )
    fake = fake_with({"turns": turns})
    script = write_podcast_script(make_book(), PROFILE, client=fake)

    assert script.turns[2].text == "Fangen wir an: Was passiert bei 90 Grad?"
    assert any("Ziffern" in warning and "90" in warning for warning in script.warnings)


def test_book_without_author_needs_only_the_title():
    turns = good_turns()
    turns[0] = t("host", "Willkommen! Heute geht es um Kleine Wärmelehre.", [])
    fake = fake_with({"turns": turns})
    script = write_podcast_script(make_book(author=None), PROFILE, client=fake)
    assert script.author is None


def test_book_without_text_raises_podcast_error():
    book = make_book().model_copy(update={"blocks": []})
    with pytest.raises(PodcastError):
        write_podcast_script(book, PROFILE, client=fake_with({"turns": good_turns()}))


# --- whole books: part by part (Task_14) --------------------------------------------------


def long_book() -> Book:
    blocks: list = []
    number = 1
    for chapter in range(1, 5):
        blocks.append(HeadingBlock(id=f"b{number:04d}", text=f"Kapitel {chapter}", level=1))
        number += 1
        for _ in range(3):
            blocks.append(ParagraphBlock(id=f"b{number:04d}", text=P1))
            number += 1
    return make_book().model_copy(update={"blocks": blocks})


def test_long_book_becomes_one_dialogue_written_part_by_part():
    book = long_book()
    fake = FakeLLMClient(default_answers=True)
    done: list[tuple[int, int]] = []

    script = write_podcast_script(
        book,
        PROFILE,
        client=fake,
        part_chars=1500,
        on_part_done=lambda d, t: done.append((d, t)),
    )

    calls = podcast_calls(fake)
    assert len(calls) >= 3
    assert len(done) == len(calls)
    assert [turn.id for turn in script.turns] == [
        f"t{i:03d}" for i in range(1, len(script.turns) + 1)
    ]
    covered = {i for turn in script.turns for i in turn.source_block_ids}
    assert {b.id for b in book.blocks if isinstance(b, ParagraphBlock)} <= covered
    assert script.source_chars == book.body_chars
    continuation = [c for c in calls if "Fortsetzung" in c.prompt]
    assert len(continuation) == len(calls) - 1


def test_continuation_parts_need_no_greeting():
    book = long_book()
    fake = FakeLLMClient(default_answers=True)
    write_podcast_script(book, PROFILE, client=fake, part_chars=1500, max_workers=1)
    from book2audio.llm.fake_defaults import default_answer

    answers = [default_answer(PodcastDraft, c.prompt) for c in podcast_calls(fake)]
    no_greeting = [
        {**answers[1], "turns": [t("expert", "Weiter geht es."), *answers[1]["turns"][2:]]},
    ]
    replay = fake_with(answers[0], *no_greeting, *answers[2:])

    write_podcast_script(book, PROFILE, client=replay, part_chars=1500, max_workers=1)

    assert len(podcast_calls(replay)) == len(answers)  # accepted without a retry
