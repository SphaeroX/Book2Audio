"""Browser tests of the web interface (Task_11) with Playwright/Chromium.

The real app runs in fake mode (no network, no API costs) on 127.0.0.1; the browser may only
talk to that server. Without Chromium (`uv run playwright install chromium`) these tests are
skipped with a clear message.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.browser_support import BOOK_TITLE, FAIL_MESSAGE, Gate, LocalServer, book_pdf, demo_pdf

sync_api = pytest.importorskip("playwright.sync_api", reason="Playwright ist nicht installiert.")
expect = sync_api.expect

pytestmark = pytest.mark.browser

RUN_TIMEOUT_MS = 30_000
DESKTOP = {"width": 1280, "height": 900}
MOBILE = {"width": 375, "height": 812}
DARK_BG = "rgb(18, 24, 22)"  # --color-bg dark (#121816)
LIGHT_BG = "rgb(241, 242, 238)"  # --color-bg light (#F1F2EE)


# --- fixtures ------------------------------------------------------------------------------


@pytest.fixture(scope="session")
def browser():
    playwright = sync_api.sync_playwright().start()
    try:
        chromium = playwright.chromium.launch()
    except Exception as exc:  # browser binary missing or not startable
        playwright.stop()
        pytest.skip(
            "Chromium für Playwright fehlt – Browser-Tests übersprungen. Installieren mit: "
            f"uv run playwright install chromium ({type(exc).__name__})"
        )
    yield chromium
    chromium.close()
    playwright.stop()


@pytest.fixture(scope="session")
def gate() -> Gate:
    return Gate()


@pytest.fixture(scope="session")
def server(tmp_path_factory, gate: Gate):
    local = LocalServer(tmp_path_factory.mktemp("ui-data"), gate).start()
    yield local
    gate.release()
    local.stop()


@pytest.fixture(scope="session")
def books(tmp_path_factory):
    folder = tmp_path_factory.mktemp("ui-books")
    text_file = folder / "notizen.txt"
    text_file.write_text("Nur ein paar Notizen.", encoding="utf-8")
    fake_pdf = folder / "falsch.pdf"
    fake_pdf.write_text("Das ist gar kein PDF.", encoding="utf-8")
    return {
        "text": book_pdf(folder),
        "demo": demo_pdf(folder),
        "txt": text_file,
        "fake_pdf": fake_pdf,
    }


class Session:
    def __init__(self, browser, server: LocalServer, **context_options) -> None:
        self.server = server
        # German browser language by default: the interface follows it since Task_13.
        defaults = {"viewport": DESKTOP, "locale": "de-DE"}
        self.context = browser.new_context(**{**defaults, **context_options})
        self.external: list[str] = []
        self.errors: list[str] = []
        self.context.route("**/*", self._route)
        self.page = self.context.new_page()
        self.page.on("pageerror", lambda exc: self.errors.append(str(exc)))

    def _route(self, route) -> None:
        if route.request.url.startswith(self.server.url):
            route.continue_()
        else:
            self.external.append(route.request.url)
            route.abort()

    def close(self) -> None:
        self.context.close()


@pytest.fixture
def open_session(browser, server, gate):
    sessions: list[Session] = []

    def factory(**context_options) -> Session:
        session = Session(browser, server, **context_options)
        sessions.append(session)
        return session

    yield factory
    gate.release()
    gate.fail_next = False
    for session in sessions:
        assert session.external == [], "the interface must not load anything from other hosts"
        assert session.errors == [], "JavaScript errors in the page"
        session.close()


@pytest.fixture
def page(open_session):
    return open_session().page


# --- helpers -------------------------------------------------------------------------------


def upload(page, path: Path) -> None:
    page.set_input_files("#book-file", str(path))
    expect(page.locator("#file-chosen")).to_be_visible(timeout=RUN_TIMEOUT_MS)


def start(page, label: str = "Hörbuch erstellen"):
    with page.expect_request(lambda r: r.url.endswith("/api/jobs") and r.method == "POST") as req:
        page.get_by_role("button", name=label).click()
    return req.value


def form_fields(request) -> dict[str, str]:
    body = request.post_data or ""
    return dict(re.findall(r'name="([^"]+)"\r\n\r\n([^\r]*)\r\n', body))


def wait_for_result(page) -> None:
    expect(page.locator('[data-screen="result"]')).to_be_visible(timeout=RUN_TIMEOUT_MS)


def no_horizontal_overflow(page) -> bool:
    return page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


def audio_value(page, expression: str):
    return page.evaluate(
        f"(() => {{ const a = document.querySelector('#result-audio'); return {expression}; }})()"
    )


# --- complete runs -------------------------------------------------------------------------


def test_audiobook_in_auto_mode_runs_to_playable_audio(page, server, books):
    ranged: list[int] = []
    page.on("response", lambda r: "/audio" in r.url and ranged.append(r.status))
    page.goto(server.url)

    # auto mode is the default: no style, no voice
    expect(page.locator("#auto-toggle")).to_have_attribute("aria-checked", "true")
    expect(page.locator('[data-section="style"]')).to_be_hidden()
    expect(page.locator('[data-section="voice"]')).to_be_hidden()
    expect(page.locator("#start-button")).to_be_disabled()
    expect(page.locator(".banner--info")).to_contain_text("2.500 Zeichen")

    upload(page, books["demo"])
    expect(page.locator("#summary-note")).to_contain_text(
        re.compile(r"Verarbeitet werden [\d.]+ von [\d.]+ Zeichen")
    )
    expect(page.locator("#start-button")).to_be_enabled()

    fields = form_fields(start(page))
    assert fields.get("upload_id") and fields.get("mode") == "audiobook"
    assert fields.get("output_format") == "mp3"
    assert not {"voice", "second_voice", "style", "auto"} & fields.keys()

    wait_for_result(page)
    assert "job=" in page.url
    expect(page.locator("#result-status")).to_contain_text(
        re.compile(r"Hörbuch fertig, \d+:\d\d Minuten")
    )
    expect(page.locator("#result-title")).not_to_be_empty()

    # the audio source loads (HTTP range) and plays
    page.wait_for_function(
        "(() => { const a = document.querySelector('#result-audio'); "
        "return a.readyState >= 1 && a.duration > 0; })()"
    )
    page.wait_for_function("document.querySelector('.waveform').dataset.source === 'audio'")
    assert page.locator(".waveform__bar").count() > 20
    page.locator(".player__play").click()
    page.wait_for_function(
        "(() => { const a = document.querySelector('#result-audio'); "
        "return !a.paused && a.currentTime > 0; })()"
    )
    expect(page.locator(".player__play")).to_have_attribute("aria-label", "Pausieren")
    page.locator(".player__play").click()
    expect(page.locator(".player__play")).to_have_attribute("aria-label", "Abspielen")
    assert 206 in ranged

    # jump with the keyboard: arrow keys move by 5 seconds
    audio_value(page, "(a.currentTime = 0, 0)")
    page.locator(".player__scrub").focus()
    page.keyboard.press("ArrowRight")
    page.keyboard.press("ArrowRight")
    assert abs(audio_value(page, "a.currentTime") - 10) < 0.6
    expect(page.locator(".player__scrub")).to_have_attribute(
        "aria-valuetext", re.compile(r"^0:10 von ")
    )
    page.keyboard.press("ArrowLeft")
    assert abs(audio_value(page, "a.currentTime") - 5) < 0.6

    # script with explained figures, without pause tags
    expect(page.locator("#script .passage").first).to_be_visible()
    expect(page.locator("#script .passage").first).to_contain_text("erklärt")
    expect(page.locator("#script")).not_to_contain_text("pause>")
    expect(page.locator("#script-meta")).to_contain_text("Wörter")

    # how it was voiced, download, new book
    expect(page.locator("#facts")).to_contain_text("Auto-Mode")
    expect(page.locator("#fact-reason")).to_be_visible()
    expect(page.locator("#download-link")).to_contain_text("MP3 herunterladen")
    assert "download=1" in page.locator("#download-link").get_attribute("href")
    page.get_by_role("button", name="Neues Buch").click()
    expect(page.locator('[data-screen="config"]')).to_be_visible()
    expect(page.locator(".dropzone")).to_be_visible()
    assert "job=" not in page.url


def test_podcast_with_manual_voices(page, server, books):
    page.goto(server.url)
    upload(page, books["text"])
    expect(page.locator(".file-chosen__title")).to_have_text(BOOK_TITLE)

    page.locator('input[name="mode"][value="podcast"]').check()
    expect(page.get_by_role("button", name="Podcast erstellen")).to_be_visible()
    page.locator("#auto-toggle").click()
    expect(page.locator("#auto-toggle")).to_have_attribute("aria-checked", "false")
    expect(page.locator('[data-section="style"]')).to_be_visible()
    expect(page.locator('[data-section="voices"]')).to_be_visible()
    expect(page.locator('[data-section="voice"]')).to_be_hidden()
    expect(page.locator("#voice-a")).to_be_visible()
    expect(page.locator("#voice-b")).to_be_visible()

    # two equal voices are rejected on the spot
    page.select_option("#voice-a", "Kore")
    page.select_option("#voice-b", "Kore")
    expect(page.locator("#voice-b-error")).to_contain_text("Wähle zwei verschiedene Stimmen.")
    expect(page.locator("#voice-b")).to_have_attribute("aria-invalid", "true")
    expect(page.locator("#start-button")).to_be_disabled()

    page.select_option("#voice-a", "Puck")
    expect(page.locator("#voice-b-error")).to_be_hidden()
    expect(page.locator("#summary-voice")).to_contain_text("Puck und Kore")
    assert_controls_have_names(page)

    fields = form_fields(start(page, "Podcast erstellen"))
    assert fields["mode"] == "podcast" and fields["auto"] == "false"
    assert fields["voice"] == "Puck" and fields["second_voice"] == "Kore"
    assert fields["style"]  # a preset is preselected in manual mode

    wait_for_result(page)
    expect(page.locator("#result-status")).to_contain_text("Podcast fertig")
    assert page.locator("#script .turn").count() >= 6
    assert page.locator("#script .turn--b").count() >= 1
    expect(page.locator("#script .turn").first.locator(".turn__speaker small")).to_have_text(
        "Gastgeber"
    )
    facts = page.locator("#facts")
    expect(facts).to_contain_text("Puck")
    expect(facts).to_contain_text("Kore")
    expect(facts).to_contain_text("Fachperson")
    expect(facts).to_contain_text("manuell")
    expect(page.locator("#fact-reason")).to_be_hidden()
    assert_controls_have_names(page)


def assert_controls_have_names(page) -> None:
    missing = page.evaluate(
        """() => [...document.querySelectorAll('button, input, select, a[href]')]
            .filter(el => el.offsetParent !== null || el.type === 'radio' || el.type === 'file')
            .filter(el => {
              const name = (el.getAttribute('aria-label') || '').trim()
                || (el.labels && [...el.labels].some(l => l.textContent.trim()))
                || (el.getAttribute('aria-labelledby') || '').split(' ').some(
                     id => id && document.getElementById(id)?.textContent.trim())
                || (el.tagName !== 'INPUT' && el.textContent.trim());
              return !name;
            })
            .map(el => el.outerHTML.slice(0, 120))"""
    )
    assert missing == []


# --- errors --------------------------------------------------------------------------------


def test_unsupported_file_shows_the_error_at_the_drop_zone(page, server, books):
    page.goto(server.url)

    page.set_input_files("#book-file", str(books["txt"]))
    error = page.locator("#upload-error")
    expect(error).to_contain_text("wird nicht unterstützt")
    expect(page.locator(".dropzone")).to_have_class(re.compile(r"\bis-error\b"))
    expect(page.locator("#start-button")).to_be_disabled()

    page.set_input_files("#book-file", str(books["fake_pdf"]))
    expect(error).to_contain_text("passt nicht zur Endung")

    upload(page, books["text"])
    expect(error).to_be_hidden()
    expect(page.locator("#start-button")).to_be_enabled()


def test_too_long_free_style_is_reported(page, server, books):
    page.goto(server.url)
    upload(page, books["text"])
    page.locator("#auto-toggle").click()

    page.locator("#style-free").fill("ruhig " * 38 + "und klar")  # 236 characters
    expect(page.locator("#style-error")).to_contain_text(
        "Höchstens 200 Zeichen. Kürze die Beschreibung um 36 Zeichen."
    )
    expect(page.locator("#style-free")).to_have_attribute("aria-invalid", "true")
    expect(page.locator("#start-button")).to_be_disabled()

    page.locator("#style-free").fill("wie ein Abendvortrag im Planetarium")
    expect(page.locator("#style-error")).to_be_hidden()
    expect(page.locator("#summary-style")).to_contain_text("eigener Stil")
    expect(page.locator("#start-button")).to_be_enabled()


def test_failed_job_shows_message_and_can_be_retried(page, server, books, gate):
    page.goto(server.url)
    upload(page, books["text"])
    gate.fail_next = True
    start(page)

    alert = page.get_by_role("alert")
    expect(alert).to_contain_text(FAIL_MESSAGE, timeout=RUN_TIMEOUT_MS)
    expect(page.locator("#progress-status")).to_contain_text("Angehalten")
    expect(page.locator('.step[data-step="analyze"]')).to_have_attribute("data-status", "error")
    expect(page.locator('.step[data-step="analyze"]')).to_contain_text("(Fehler)")
    expect(page.locator("#progress .progress")).to_have_class(re.compile(r"\bis-error\b"))
    expect(page.locator("#cancel-button")).to_be_hidden()

    page.get_by_role("button", name="Erneut versuchen").click()
    wait_for_result(page)
    expect(page.locator("#result-title")).to_have_text(BOOK_TITLE)


# --- running state: cancel, reload, reduced motion -------------------------------------------


def test_cancel_a_running_job_and_retry(page, server, books, gate):
    page.goto(server.url)
    upload(page, books["text"])
    gate.close()
    start(page)

    expect(page.locator('[data-screen="progress"]')).to_be_visible()
    assert gate.entered.wait(20)
    expect(page.locator("#progress-title")).to_have_text(BOOK_TITLE)
    expect(page.locator("#progress-status")).to_contain_text("Wird erstellt")
    expect(page.locator('.step[data-step="extract"]')).to_have_attribute("data-status", "done")
    expect(page.locator('.step[data-step="analyze"]')).to_have_attribute("data-status", "running")
    expect(page.locator("#progress-now")).to_contain_text("Schritt 2 von 6: Analyse")
    expect(page.locator(".progress__track")).to_have_attribute(
        "aria-valuenow", re.compile(r"^\d+$")
    )

    page.get_by_role("button", name="Abbrechen").click()
    gate.release()
    expect(page.locator("#progress-banner")).to_contain_text("abgebrochen", timeout=RUN_TIMEOUT_MS)
    expect(page.locator("#progress-status")).to_contain_text("Abgebrochen")
    expect(page.locator("#cancel-button")).to_be_hidden()

    page.get_by_role("button", name="Erneut versuchen").click()
    wait_for_result(page)


def test_reload_during_a_run_resumes_the_job(page, server, books, gate):
    page.goto(server.url)
    upload(page, books["text"])
    gate.close()
    start(page)
    assert gate.entered.wait(20)
    expect(page.locator('[data-screen="progress"]')).to_be_visible()
    assert "job=" in page.url

    page.reload()
    expect(page.locator('[data-screen="progress"]')).to_be_visible()
    expect(page.locator("#progress-title")).to_have_text(BOOK_TITLE)
    expect(page.locator('.step[data-step="analyze"]')).to_have_attribute("data-status", "running")

    page.goto(server.url)  # without the job in the URL: taken from the session storage
    expect(page.locator('[data-screen="progress"]')).to_be_visible()
    expect(page.locator("#progress-title")).to_have_text(BOOK_TITLE)

    gate.release()
    wait_for_result(page)


def test_reduced_motion_stops_animations(open_session, server, books, gate):
    page = open_session(reduced_motion="reduce").page
    page.goto(server.url)
    upload(page, books["text"])
    gate.close()
    start(page)
    assert gate.entered.wait(20)

    spinner = page.locator('.step[data-step="analyze"] .spinner')
    expect(spinner).to_be_visible()
    assert spinner.evaluate("el => getComputedStyle(el).animationName") == "none"
    fill = page.locator(".progress__fill").first
    assert fill.evaluate("el => getComputedStyle(el).transitionDuration") == "0s"

    page.get_by_role("button", name="Abbrechen").click()
    gate.release()
    expect(page.locator("#progress-banner")).to_contain_text("abgebrochen", timeout=RUN_TIMEOUT_MS)


# --- appearance ------------------------------------------------------------------------------


def test_dark_mode_switch_and_system_setting(open_session, server):
    page = open_session().page
    page.goto(server.url)
    assert page.evaluate("getComputedStyle(document.body).backgroundColor") == LIGHT_BG

    page.locator('.theme-switch input[value="dark"]').check()
    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
    assert page.evaluate("getComputedStyle(document.body).backgroundColor") == DARK_BG
    page.reload()
    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
    expect(page.locator('.theme-switch input[value="dark"]')).to_be_checked()

    page.locator('.theme-switch input[value="system"]').check()
    assert page.evaluate("document.documentElement.hasAttribute('data-theme')") is False

    system_dark = open_session(color_scheme="dark").page
    system_dark.goto(server.url)
    assert system_dark.evaluate("getComputedStyle(document.body).backgroundColor") == DARK_BG


def test_all_screens_fit_375_pixels(open_session, server, books, gate):
    page = open_session(viewport=MOBILE).page
    page.goto(server.url)
    assert no_horizontal_overflow(page)
    # theme switch shows icons only, the labels stay for screen readers
    assert (
        page.locator(".theme-switch .segmented__text").first.evaluate("el => el.offsetWidth") <= 1
    )

    upload(page, books["text"])
    page.locator("#auto-toggle").click()
    assert no_horizontal_overflow(page)
    form_box = page.locator(".config-form").bounding_box()
    summary_box = page.locator(".summary").bounding_box()
    assert summary_box["y"] >= form_box["y"] + form_box["height"]  # summary below, one column

    gate.close()
    start(page)
    assert gate.entered.wait(20)
    expect(page.locator('[data-screen="progress"]')).to_be_visible()
    assert no_horizontal_overflow(page)

    gate.release()
    wait_for_result(page)
    page.wait_for_function("document.querySelectorAll('.waveform__bar').length > 0")
    assert no_horizontal_overflow(page)
    actions = page.locator(".result-actions .btn")
    widths = [actions.nth(i).bounding_box()["width"] for i in range(actions.count())]
    main_width = page.locator(".result-actions").bounding_box()["width"]
    assert all(abs(w - main_width) < 2 for w in widths)  # actions take the full width


# --- keyboard --------------------------------------------------------------------------------


def tab_to(page, predicate: str, limit: int = 80) -> None:
    for _ in range(limit):
        page.keyboard.press("Tab")
        if page.evaluate(f"(() => {{ const el = document.activeElement; return {predicate}; }})()"):
            return
    raise AssertionError(f"focus never reached: {predicate}")


def focus_ring(page) -> str:
    return page.evaluate(
        "(() => { const el = document.activeElement; const target = "
        "el.matches('input') ? (el.nextElementSibling || el.parentElement) : el; "
        "return getComputedStyle(target).boxShadow; })()"
    )


def test_keyboard_alone_reaches_the_start(page, server, books):
    page.goto(server.url)

    tab_to(page, "el.id === 'book-file'")
    assert page.locator(".dropzone").evaluate("el => getComputedStyle(el).boxShadow") != "none"
    with page.expect_file_chooser() as chooser:
        page.keyboard.press("Space")
    chooser.value.set_files(str(books["text"]))
    expect(page.locator("#file-chosen")).to_be_visible()

    tab_to(page, "el.name === 'mode'")
    assert focus_ring(page) != "none"
    page.keyboard.press("ArrowRight")
    expect(page.locator('input[name="mode"][value="podcast"]')).to_be_checked()

    tab_to(page, "el.id === 'auto-toggle'")
    assert focus_ring(page) != "none"
    page.keyboard.press("Space")
    expect(page.locator("#auto-toggle")).to_have_attribute("aria-checked", "false")

    tab_to(page, "el.name === 'style'")
    page.keyboard.press("ArrowRight")
    tab_to(page, "el.id === 'voice-a'")
    tab_to(page, "el.name === 'format'")
    page.keyboard.press("ArrowRight")
    expect(page.locator('input[name="format"][value="wav"]')).to_be_checked()

    tab_to(page, "el.id === 'start-button'")
    assert focus_ring(page) != "none"
    with page.expect_request(lambda r: r.url.endswith("/api/jobs") and r.method == "POST") as req:
        page.keyboard.press("Enter")
    fields = form_fields(req.value)
    assert fields["mode"] == "podcast" and fields["output_format"] == "wav"
    assert fields["voice"] != fields["second_voice"]
    wait_for_result(page)
    expect(page.locator("#download-link")).to_contain_text("WAV herunterladen")


# --- recommended voices (Task_12) ----------------------------------------------------------


def test_voice_fields_show_recommended_voices_first_and_all_on_request(page, server):
    page.goto(server.url)
    page.locator("#auto-toggle").click()
    expect(page.locator("#auto-toggle")).to_have_attribute("aria-checked", "false")

    # audiobook: nine recommended tiles, the rest behind "Alle Stimmen anzeigen"
    tiles = page.locator("#voice-list .voice-option:visible")
    more = page.locator("#voice-list-more")
    expect(tiles).to_have_count(9)
    expect(page.locator('input[name="voice"][value="Kore"]')).to_be_checked()
    expect(more).to_have_text("Alle Stimmen anzeigen")
    expect(more).to_have_attribute("aria-expanded", "false")
    assert more.get_attribute("aria-controls") == "voice-list"

    more.focus()
    page.keyboard.press("Enter")
    expect(more).to_have_attribute("aria-expanded", "true")
    expect(tiles).to_have_count(40)
    page.locator("#voice-list .voice-option", has_text="Achird").click()
    expect(page.locator('input[name="voice"][value="Achird"]')).to_be_checked()

    more.focus()
    page.keyboard.press("Space")
    expect(more).to_have_attribute("aria-expanded", "false")
    expect(tiles).to_have_count(10)  # the chosen, non-recommended voice stays visible
    expect(page.locator("#voice-list .voice-option:visible", has_text="Achird")).to_be_visible()
    expect(page.locator("#summary-voice")).to_contain_text("Achird")

    # podcast: both selects offer the recommended voices incl. the German podcasters
    page.locator('input[name="mode"][value="podcast"]').check()
    more_b = page.locator("#voices-more")
    expect(more_b).to_have_attribute("aria-expanded", "false")
    for select in ("#voice-a", "#voice-b"):
        expect(page.locator(f"{select} option")).to_have_count(13)
        expect(page.locator(f'{select} option[value="de-de-podcaster-1"]')).to_have_count(1)
    more_b.focus()
    page.keyboard.press("Enter")
    expect(more_b).to_have_attribute("aria-expanded", "true")
    for select in ("#voice-a", "#voice-b"):
        expect(page.locator(f"{select} option")).to_have_count(40)
    page.select_option("#voice-a", "Achird")
    more_b.click()
    expect(more_b).to_have_attribute("aria-expanded", "false")
    expect(page.locator("#voice-a option")).to_have_count(14)
    expect(page.locator("#voice-a")).to_have_value("Achird")
    expect(page.locator("#summary-voice")).to_contain_text("Achird")


def test_progress_of_a_podcast_speaks_of_the_podcast_not_the_audiobook(page, server, books, gate):
    page.goto(server.url)
    upload(page, books["text"])
    page.locator('input[name="mode"][value="podcast"]').check()
    gate.close()
    start(page, "Podcast erstellen")
    assert gate.entered.wait(20)
    expect(page.locator('[data-screen="progress"]')).to_be_visible()

    expect(page.locator('.step[data-step="script"] .step__title')).to_contain_text("Dialogfassung")
    expect(page.locator("#steps")).not_to_contain_text("Hörbuchfassung")
    expect(page.locator("#progress-note")).to_have_text(
        "Lass das Fenster offen. Der Podcast erscheint hier, sobald er fertig ist."
    )

    gate.release()
    wait_for_result(page)

    page.get_by_role("button", name="Neues Buch").click()
    upload(page, books["text"])
    page.locator('input[name="mode"][value="audiobook"]').check()
    gate.close()
    start(page)
    assert gate.entered.wait(20)
    expect(page.locator('.step[data-step="script"] .step__title')).to_contain_text("Hörbuchfassung")
    expect(page.locator("#progress-note")).to_have_text(
        "Lass das Fenster offen. Das Hörbuch erscheint hier, sobald es fertig ist."
    )
    gate.release()
    wait_for_result(page)


# --- languages (Task_13): German and English, from the browser or chosen ------------------

LANG_KEY = "book2audio-lang"


def choose_language(page, value: str) -> None:
    with page.expect_navigation():
        page.locator("#lang-select").select_option(value)


def test_english_browser_gets_the_english_interface(open_session, server):
    page = open_session(locale="en-US").page
    page.goto(server.url)

    expect(page.locator("html")).to_have_attribute("lang", "en")
    expect(page.locator("#config-title")).to_have_text("New audiobook")
    expect(page.locator(".banner--info")).to_contain_text("2,500 characters")
    expect(page.locator("#dropzone-hint")).to_contain_text("PDF, EPUB or MOBI")
    expect(page.locator("#start-button")).to_contain_text("Create audiobook")
    expect(page.locator("#summary-book")).to_have_text("not chosen yet")
    expect(page.locator("#lang-select")).to_have_value("system")
    page.locator('input[name="mode"][value="podcast"]').check()
    expect(page.get_by_role("button", name="Create podcast")).to_be_visible()


def test_german_browser_gets_the_german_interface(open_session, server):
    page = open_session(locale="de-AT").page
    page.goto(server.url)

    expect(page.locator("html")).to_have_attribute("lang", "de")
    expect(page.locator("#config-title")).to_have_text("Neues Hörbuch")
    expect(page.locator(".banner--info")).to_contain_text("2.500 Zeichen")


def test_language_can_be_chosen_and_is_remembered(open_session, server):
    page = open_session(locale="de-DE").page
    page.goto(server.url)
    expect(page.locator("#config-title")).to_have_text("Neues Hörbuch")

    choose_language(page, "en")
    expect(page.locator("#config-title")).to_have_text("New audiobook")
    assert page.evaluate(f"localStorage.getItem('{LANG_KEY}')") == "en"
    page.reload()
    expect(page.locator("#config-title")).to_have_text("New audiobook")
    expect(page.locator("#lang-select")).to_have_value("en")

    choose_language(page, "system")
    expect(page.locator("#config-title")).to_have_text("Neues Hörbuch")
    assert page.evaluate(f"localStorage.getItem('{LANG_KEY}')") is None

    choose_language(page, "de")
    expect(page.locator("html")).to_have_attribute("lang", "de")


def test_audiobook_run_in_english(open_session, server, books):
    page = open_session(locale="en-GB").page
    page.goto(server.url)
    upload(page, books["demo"])
    expect(page.locator("#summary-note")).to_contain_text(
        re.compile(r"[\d,]+ of [\d,]+ characters will be processed")
    )
    page.get_by_role("button", name="Create audiobook").click()

    expect(page.locator('[data-step="extract"] .step__label')).to_have_text("Reading")
    wait_for_result(page)
    expect(page.locator("#result-status")).to_contain_text(
        re.compile(r"Audiobook ready, \d+:\d\d minutes")
    )
    expect(page.locator("#download-link")).to_contain_text("Download MP3")
    expect(page.locator("#facts-t")).to_have_text("How it was voiced")
    expect(page.locator(".player__play")).to_have_attribute("aria-label", "Play")
    expect(page.locator("#script .passage").first).to_contain_text("explained")
    expect(page.locator("#script-meta")).to_contain_text("words")

    # a finished job stays open when the language changes
    choose_language(page, "de")
    wait_for_result(page)
    expect(page.locator("#result-status")).to_contain_text("Hörbuch fertig")
    expect(page.locator("#download-link")).to_contain_text("MP3 herunterladen")


def test_upload_errors_are_shown_in_english(open_session, server, books):
    page = open_session(locale="en-US").page
    page.goto(server.url)

    page.set_input_files("#book-file", str(books["txt"]))
    expect(page.locator("#upload-error")).to_contain_text("not supported")


def test_both_languages_have_the_same_keys_and_cover_the_page(open_session, server):
    page = open_session(locale="en-US").page
    page.goto(server.url)
    report = page.evaluate(
        """async () => {
          const { MESSAGES } = await import('/i18n.js');
          const de = Object.keys(MESSAGES.de).sort();
          const en = Object.keys(MESSAGES.en).sort();
          const nodes = [...document.querySelectorAll('[data-i18n],[data-i18n-attr]')];
          const attrKeys = (el) =>
            (el.dataset.i18nAttr ?? '').split(';').filter(Boolean).map((p) => p.split(':')[1]);
          const used = nodes.flatMap((el) => [
            ...(el.dataset.i18n ? [el.dataset.i18n] : []),
            ...attrKeys(el),
          ]);
          return {
            onlyDe: de.filter((key) => !en.includes(key)),
            onlyEn: en.filter((key) => !de.includes(key)),
            missing: used.filter((key) => !de.includes(key)),
            count: used.length,
          };
        }"""
    )
    assert report["onlyDe"] == [] and report["onlyEn"] == []
    assert report["missing"] == []
    assert report["count"] > 40


@pytest.mark.parametrize("locale", ["en-US", "de-DE"])
def test_app_bar_fits_375_pixels_in_both_languages(open_session, server, locale):
    page = open_session(locale=locale, viewport=MOBILE).page
    page.goto(server.url)
    expect(page.locator("#lang-select")).to_be_visible()
    assert no_horizontal_overflow(page)
    bar = page.locator(".app-bar").bounding_box()
    assert bar and bar["width"] <= MOBILE["width"]


def test_step_details_of_the_pipeline_are_shown_in_english(open_session, server):
    page = open_session(locale="en-US").page
    page.goto(server.url)
    cases = {
        "1.069 von 2.500 Zeichen": "1,069 of 2,500 characters",
        "Stimme und Stil werden gewählt": "Choosing voice and style",
        "Stimmen und Stil werden gewählt": "Choosing voices and style",
        "Sachbuch · Stimme Kore, Stil warm-erzählend": (
            "Sachbuch · voice Kore, style warm storytelling"
        ),
        "Roman · Stimmen Puck und Kore, Stil ohne Stil": "Roman · voices Puck and Kore, no style",
        "3 ausgewertet, 2 erklärt": "3 analysed, 2 explained",
        "keine Abbildungen": "no figures",
        "10 Segmente, 2.649 Zeichen": "10 segments, 2,649 characters",
        "16 Runden, 2.400 Zeichen": "16 turns, 2,400 characters",
        "Teil 2 von 10": "part 2 of 10",
        "10 Teile": "10 parts",
        "audiobook.mp3, 3:25 Minuten": "audiobook.mp3, 3:25 minutes",
        "etwas Unbekanntes": "etwas Unbekanntes",
    }
    translated = page.evaluate(
        """async (texts) => {
          const { translateDetail } = await import('/i18n.js');
          return texts.map((text) => translateDetail(text));
        }""",
        list(cases),
    )
    assert dict(zip(cases, translated, strict=True)) == cases
