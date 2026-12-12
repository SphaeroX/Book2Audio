"""Static checks of the web interface (Task_11): markup of the three screens, offline assets,
module wiring and icons. Runs with the FastAPI test client, without a browser."""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from book2audio.web.app import STATIC_DIR, create_app


@pytest.fixture(scope="module")
def index_html() -> str:
    response = TestClient(create_app()).get("/")
    assert response.status_code == 200
    return response.text


def _static_texts() -> dict[str, str]:
    files = [*STATIC_DIR.rglob("*.html"), *STATIC_DIR.rglob("*.css"), *STATIC_DIR.rglob("*.js")]
    return {p.name: p.read_text(encoding="utf-8") for p in files}


def test_start_page_contains_the_core_elements(index_html: str):
    # file selection (drop zone with a real file input for PDF, EPUB, MOBI)
    assert re.search(r'<label class="dropzone"[^>]*>', index_html)
    file_input = re.search(r'<input[^>]*type="file"[^>]*>', index_html)
    assert file_input and ".pdf" in file_input.group(0) and ".epub" in file_input.group(0)
    assert ".mobi" in file_input.group(0)
    # mode audiobook / podcast
    assert 'name="mode" value="audiobook"' in index_html
    assert 'name="mode" value="podcast"' in index_html
    # auto mode switch
    assert re.search(r'<button[^>]*class="toggle"[^>]*role="switch"', index_html)
    # output format and start
    assert 'name="format" value="mp3"' in index_html
    assert 'name="format" value="wav"' in index_html
    assert 'id="start-button"' in index_html
    assert "Hörbuch erstellen" in index_html and "Podcast erstellen" in index_html


def test_start_page_contains_progress_and_result_screens(index_html: str):
    for screen in ("config", "progress", "result"):
        assert f'data-screen="{screen}"' in index_html
    assert 'class="steps"' in index_html
    assert 'role="progressbar"' in index_html
    assert 'aria-live="polite"' in index_html
    assert re.search(r'class="player[" ]', index_html)
    assert 'class="player__scrub"' in index_html
    assert "<audio" in index_html


def test_texts_are_german(index_html: str):
    for text in ("Neues Hörbuch", "Zusammenfassung", "Schritte", "Fortschritt", "Abbrechen"):
        assert text in index_html
    assert "So wurde vertont" in index_html
    assert "Neues Buch" in index_html


def test_no_external_hosts_are_loaded_at_runtime():
    """The app runs locally and must work offline: no CDN, no web fonts from other hosts."""
    for name, text in _static_texts().items():
        assert not re.search(r"(?:src|href)\s*=\s*[\"']?(?:https?:)?//", text), name
        assert "fonts.googleapis" not in text and "fonts.gstatic" not in text, name
        assert not re.search(r"@import\s+url\(\s*[\"']?https?:", text), name


def test_all_imported_modules_exist_and_are_served():
    client = TestClient(create_app())
    texts = _static_texts()
    imports = set()
    for name, text in texts.items():
        if name.endswith(".js"):
            imports.update(re.findall(r'from\s+"\./([\w-]+\.js)"', text))
    assert imports, "app.js should import its modules"
    for module in imports:
        assert (STATIC_DIR / module).is_file(), module
        response = client.get(f"/{module}")
        assert response.status_code == 200
        assert "javascript" in response.headers["content-type"]


def test_static_file_names_are_kebab_case():
    for path in STATIC_DIR.iterdir():
        assert re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*\.(?:html|css|js)", path.name), path.name


def test_every_used_icon_is_defined_in_the_sprite(index_html: str):
    defined = set(re.findall(r'<symbol id="(i-[\w-]+)"', index_html))
    used = set()
    for text in _static_texts().values():
        used.update(re.findall(r"#(i-[a-z][\w-]*)", text))
        used.update(f"i-{n}" for n in re.findall(r'icon\(\s*"([\w-]+)"', text))
    assert used, "no icons referenced"
    assert used <= defined, sorted(used - defined)


def test_server_data_is_never_written_as_html():
    """Book titles, script text and messages come from files and the API: no innerHTML."""
    for name, text in _static_texts().items():
        if name.endswith(".js"):
            assert "innerHTML" not in text, name
            assert "insertAdjacentHTML" not in text, name
            assert "document.write" not in text, name
