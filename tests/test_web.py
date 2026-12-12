"""Tests for the FastAPI app: health endpoint, static shell and design tokens."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from book2audio.web.app import STATIC_DIR, create_app

from .conftest import PROJECT_ROOT

DESIGN_MD = PROJECT_ROOT / "docs" / "design.md"


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app())


def test_health_returns_ok(client: TestClient):
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_index_serves_html_app_shell(client: TestClient):
    response = client.get("/")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    html = response.text
    assert '<html lang="de"' in html
    assert 'href="tokens.css"' in html
    assert 'class="app"' in html
    assert 'class="app-bar"' in html
    assert "Book2Audio" in html
    assert 'class="app-main"' in html
    assert 'type="module"' in html
    # colour scheme switch with the three options from the approved design
    for value, label in (("system", "System"), ("light", "Hell"), ("dark", "Dunkel")):
        assert f'value="{value}"' in html
        assert label in html


@pytest.mark.parametrize(
    ("path", "content_type"),
    [
        ("/tokens.css", "text/css"),
        ("/app.css", "text/css"),
        ("/app.js", "javascript"),
        ("/theme-init.js", "javascript"),
    ],
)
def test_static_assets_are_served(client: TestClient, path: str, content_type: str):
    response = client.get(path)

    assert response.status_code == 200
    assert content_type in response.headers["content-type"]


def test_unknown_api_route_is_404(client: TestClient):
    assert client.get("/api/does-not-exist").status_code == 404


# --- design tokens ------------------------------------------------------------------------


def _norm(value: str) -> str:
    value = re.sub(r"\s+", "", value.strip().rstrip(";")).lower()
    return re.sub(r"(?<![\d.])0\.(\d)", r".\1", value)


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _values(cell: str, count: int) -> list[str]:
    quoted = re.findall(r"`([^`]+)`", cell)
    if quoted:
        return quoted
    numbers = re.match(r"^([\d,\s]+)\s*([a-z%]+)$", cell)
    if numbers:
        unit = numbers.group(2)
        return [f"{n.strip()}{unit}" for n in numbers.group(1).split(",") if n.strip()]
    return [part.strip() for part in cell.split("/")]


def _names(cell: str) -> list[str]:
    names = re.findall(r"`(--[\w-]+)`", cell)
    if "…" in cell and len(names) == 2:
        prefix, start = re.match(r"(--[\w-]+?)(\d+)$", names[0]).groups()
        end = int(re.match(r"--[\w-]+?(\d+)$", names[1]).group(1))
        names = [f"{prefix}{i}" for i in range(int(start), end + 1)]
    return names


def design_tokens() -> tuple[dict[str, tuple[str, str]], dict[str, str]]:
    """Parse docs/design.md: (themed tokens -> (light, dark), plain tokens -> value)."""
    themed: dict[str, tuple[str, str]] = {}
    plain: dict[str, str] = {}
    section = DESIGN_MD.read_text(encoding="utf-8").split("## Tokens", 1)[1]
    section = section.split("## Typografie-Hierarchie", 1)[0]
    header: list[str] = []
    for line in section.splitlines():
        if not line.startswith("|"):
            header = []
            continue
        cells = _cells(line)
        if not header:
            header = cells
            continue
        if set(line) <= set("|-: "):
            continue
        names = _names(cells[0])
        if not names:
            continue
        if "Hell" in header and "Dunkel" in header:
            light = _values(cells[header.index("Hell")], 1)
            dark = _values(cells[header.index("Dunkel")], 1)
            assert len(names) == 1 and len(light) == 1 and len(dark) == 1, line
            themed[names[0]] = (light[0], dark[0])
        else:
            values = _values(cells[1], len(names))
            assert len(values) == len(names), line
            plain.update(zip(names, values, strict=True))
    return themed, plain


def css_blocks(css: str) -> dict[str, dict[str, str]]:
    """Return declarations per block: 'root', 'light', 'dark', 'media-dark'."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)

    def declarations(body: str) -> dict[str, str]:
        return {
            m.group(1): m.group(2).strip() for m in re.finditer(r"(--[\w-]+)\s*:\s*([^;]+);", body)
        }

    blocks: dict[str, dict[str, str]] = {}
    media = re.search(
        r"@media\s*\(prefers-color-scheme:\s*dark\)\s*\{\s*:root:not\(\[data-theme=\"light\"\]\)"
        r"\s*\{(.*?)\}\s*\}",
        css,
        flags=re.S,
    )
    assert media, "prefers-color-scheme block missing"
    blocks["media-dark"] = declarations(media.group(1))
    rest = css[: media.start()] + css[media.end() :]
    for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", rest):
        selector = re.sub(r"\s+", " ", selector.strip())
        key = {
            ":root": "root",
            ':root, [data-theme="light"]': "light",
            '[data-theme="dark"]': "dark",
        }.get(selector)
        if key:
            blocks.setdefault(key, {}).update(declarations(body))
    return blocks


def test_design_md_parser_finds_all_token_groups():
    themed, plain = design_tokens()

    assert len(themed) == 30  # 28 colours + 2 shadows
    assert themed["--color-accent"] == ("#1B6A4E", "#5DBA97")
    assert plain["--space-6"] == "24px"
    assert plain["--space-16"] == "64px"
    assert plain["--text-3xl"] == "3rem"
    assert plain["--weight-semibold"] == "600"
    assert plain["--duration-slow"] == "320ms"
    assert plain["--focus-ring-offset"] == "2px"


def test_tokens_css_contains_every_design_token_with_the_same_value():
    blocks = css_blocks((STATIC_DIR / "tokens.css").read_text(encoding="utf-8"))
    themed, plain = design_tokens()

    for name, (light, dark) in themed.items():
        assert _norm(blocks["light"].get(name, "")) == _norm(light), name
        assert _norm(blocks["dark"].get(name, "")) == _norm(dark), name
        assert _norm(blocks["media-dark"].get(name, "")) == _norm(dark), name
    for name, value in plain.items():
        assert _norm(blocks["root"].get(name, "")) == _norm(value), name


def test_both_dark_blocks_are_identical():
    blocks = css_blocks((STATIC_DIR / "tokens.css").read_text(encoding="utf-8"))

    assert blocks["dark"] == blocks["media-dark"]


# --- no hard-coded design values outside tokens.css -----------------------------------------

_FORBIDDEN = [
    (re.compile(r"#[0-9a-fA-F]{3,8}\b"), "hex colour"),
    (re.compile(r"\b(?:rgba?|hsla?|oklch|lab|lch)\("), "colour function"),
    (re.compile(r"\bfont-family\s*:(?!\s*var\()"), "font family"),
    (re.compile(r"\b(?:font-size|line-height|font-weight)\s*:(?!\s*var\()"), "type value"),
    (re.compile(r"(?<![\w-])(?!1px\b)\d*\.?\d+(?:px|rem|em|ch|ms|s)\b"), "length/duration"),
]


def _stylesheets_without_tokens() -> list[Path]:
    return [p for p in STATIC_DIR.rglob("*.css") if p.name != "tokens.css"]


def test_there_are_stylesheets_to_check():
    assert _stylesheets_without_tokens()


def test_no_design_values_hard_coded_outside_tokens_css():
    problems = []
    for path in _stylesheets_without_tokens():
        css = re.sub(r"/\*.*?\*/", "", path.read_text(encoding="utf-8"), flags=re.S)
        for number, line in enumerate(css.splitlines(), start=1):
            if line.lstrip().startswith(("@container", "@media")):
                continue  # breakpoints cannot use custom properties
            for pattern, kind in _FORBIDDEN:
                if pattern.search(line):
                    problems.append(f"{path.name}:{number}: {kind}: {line.strip()}")
    assert problems == []


def test_html_and_js_contain_no_inline_styles():
    for path in list(STATIC_DIR.rglob("*.html")) + list(STATIC_DIR.rglob("*.js")):
        text = path.read_text(encoding="utf-8")
        assert "style=" not in text, path.name
        assert "<style" not in text, path.name
