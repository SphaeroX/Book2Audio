"""Design review screenshots (Task_11): app vs. approved design, side by side.

Run: `uv run python -m tests.ui_review` (needs Chromium: `uv run playwright install chromium`).
Starts the app in fake mode on 127.0.0.1 (own temporary data folder, no network, no API costs),
captures every screen light/dark at 1200 px and 375 px and the matching frames of
`docs/design/book2audio-design.html`. Output: `output/ui-review/` (git-ignored).
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from tests.browser_support import Gate, LocalServer, demo_pdf

ROOT = Path(__file__).resolve().parents[1]
DESIGN = ROOT / "docs" / "design" / "book2audio-design.html"
OUT = ROOT / "output" / "ui-review"
TIMEOUT_MS = 30_000
VIEWPORTS = {"desktop": {"width": 1200, "height": 900}, "mobile": {"width": 375, "height": 812}}


def _block_foreign(context, allowed: str) -> None:
    context.route(
        "**/*",
        lambda route: route.continue_() if route.request.url.startswith(allowed) else route.abort(),
    )


def capture_design(browser) -> None:
    context = browser.new_context(viewport={"width": 1400, "height": 900})
    _block_foreign(context, "file:")
    page = context.new_page()
    page.goto(DESIGN.as_uri())
    for index, frame in enumerate(page.locator(".doc-frame").all()):
        attrs = frame.evaluate(
            "el => [el.dataset.template, el.dataset.theme, el.dataset.mode, el.dataset.auto,"
            " el.dataset.state, el.classList.contains('doc-frame--mobile') ? 'mobile' : 'desktop']"
        )
        name = "-".join(str(a).removeprefix("tpl-") for a in attrs if a)
        frame.screenshot(path=OUT / f"design-{index:02d}-{name}.png")
    context.close()


def capture_app(browser, server: LocalServer, gate: Gate, book: Path) -> None:
    for theme in ("light", "dark"):
        for size, viewport in VIEWPORTS.items():
            context = browser.new_context(viewport=viewport, color_scheme=theme)
            _block_foreign(context, server.url)
            page = context.new_page()
            prefix = OUT / f"app-{theme}-{size}"
            page.goto(server.url)
            page.screenshot(path=f"{prefix}-1-config-empty.png", full_page=True)
            page.set_input_files("#book-file", str(book))
            expect(page.locator("#file-chosen")).to_be_visible(timeout=TIMEOUT_MS)
            page.locator("#auto-toggle").click()
            page.screenshot(path=f"{prefix}-2-config-manual.png", full_page=True)
            page.locator("#auto-toggle").click()
            page.screenshot(path=f"{prefix}-3-config-auto.png", full_page=True)

            gate.close()
            page.locator("#start-button").click()
            expect(page.locator('[data-screen="progress"]')).to_be_visible()
            gate.entered.wait(TIMEOUT_MS / 1000)
            page.wait_for_timeout(300)
            page.screenshot(path=f"{prefix}-4-progress.png", full_page=True)
            gate.release()
            expect(page.locator('[data-screen="result"]')).to_be_visible(timeout=TIMEOUT_MS)
            expect(page.locator(".waveform")).to_have_attribute(
                "data-source", "audio", timeout=TIMEOUT_MS
            )
            page.screenshot(path=f"{prefix}-5-result.png", full_page=True)

            gate.fail_next = True
            page.get_by_role("button", name="Neues Buch").first.click()
            page.set_input_files("#book-file", str(book))
            expect(page.locator("#file-chosen")).to_be_visible(timeout=TIMEOUT_MS)
            page.locator("#start-button").click()
            expect(page.locator("#progress-banner")).to_be_visible(timeout=TIMEOUT_MS)
            page.screenshot(path=f"{prefix}-6-progress-error.png", full_page=True)
            context.close()


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        gate = Gate()
        server = LocalServer(Path(tmp) / "data", gate).start()
        book = demo_pdf(Path(tmp) / "books")
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch()
                capture_design(browser)
                capture_app(browser, server, gate, book)
                browser.close()
        finally:
            gate.release()
            server.stop()
    print(f"Screenshots: {OUT}")


if __name__ == "__main__":
    main()
