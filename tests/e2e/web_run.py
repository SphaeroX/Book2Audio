"""Acceptance run through the web interface with the real API (Task_12; not a pytest test).

Start the server yourself first (real Gemini key from `.env`, only 127.0.0.1) and keep the
run short – since Task_14 the web interface converts whole books unless a limit is set:

    $env:BOOK2AUDIO_MAX_CHARS = "2500"   # PowerShell; bash: export BOOK2AUDIO_MAX_CHARS=2500
    uv run book2audio serve --port 8000
    uv run python -m tests.e2e.web_run --url http://127.0.0.1:8000 [--mode podcast]

The script drives Chromium (Playwright): upload `ebook.pdf`, start in auto mode, follow the
progress until the result, check that the player loads (HTTP 206) and plays, that reason and
script are shown and that no JavaScript error occurred. Screenshots, the job view and the
audio file (via the download endpoint, before the server deletes old jobs on its next start)
go to `output/abnahme/web/`. One run costs about as much as one CLI conversion.
"""

from __future__ import annotations

import argparse
import json
import sys
import time

from playwright.sync_api import expect, sync_playwright

from tests.conftest import PROJECT_ROOT

OUT = PROJECT_ROOT / "output" / "abnahme" / "web"
RUN_TIMEOUT_MS = 6 * 60 * 1000


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--mode", choices=["audiobook", "podcast"], default="podcast")
    parser.add_argument("--book", default=str(PROJECT_ROOT / "ebook.pdf"))
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)

    errors: list[str] = []
    external: list[str] = []
    ranged: list[int] = []
    checks: dict[str, object] = {}
    started = time.monotonic()

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 900})

        def route(request_route) -> None:
            if request_route.request.url.startswith(args.url):
                request_route.continue_()
            else:
                external.append(request_route.request.url)
                request_route.abort()

        context.route("**/*", route)
        page = context.new_page()
        page.on("pageerror", lambda exc: errors.append(f"pageerror: {exc}"))
        page.on(
            "console", lambda msg: msg.type == "error" and errors.append(f"console: {msg.text}")
        )
        page.on("response", lambda r: "/audio" in r.url and ranged.append(r.status))

        page.goto(args.url)
        expect(page.locator("#auto-toggle")).to_have_attribute("aria-checked", "true")
        page.set_input_files("#book-file", args.book)
        expect(page.locator("#file-chosen")).to_be_visible(timeout=60_000)
        checks["summary_note"] = page.locator("#summary-note").inner_text()
        if args.mode == "podcast":
            page.locator('input[name="mode"][value="podcast"]').check()
        page.screenshot(path=OUT / "01-konfiguration.png", full_page=True)

        label = "Podcast erstellen" if args.mode == "podcast" else "Hörbuch erstellen"
        page.get_by_role("button", name=label).click()
        # Progress: wait until the auto-mode choice is shown and the script is written (≥ 40 %)
        # – or, if the run is faster than that (fake mode), until the result screen appears.
        page.wait_for_function(
            "(() => { const result = !document.querySelector('[data-screen=result]').hidden;"
            " const choice = !document.querySelector('#progress-choice').hidden;"
            " const value = Number(document.querySelector('[role=progressbar]')"
            ".getAttribute('aria-valuenow'));"
            " return result || (choice && value >= 40); })()",
            timeout=RUN_TIMEOUT_MS,
        )
        if page.locator('[data-screen="progress"]').is_visible():
            checks["progress_choice"] = page.locator("#progress-choice-text").inner_text()
            checks["progress_step"] = page.locator("#progress-step").inner_text()
            page.screenshot(path=OUT / "02-fortschritt.png", full_page=True)

        expect(page.locator('[data-screen="result"]')).to_be_visible(timeout=RUN_TIMEOUT_MS)
        checks["run_seconds"] = round(time.monotonic() - started, 1)
        job_id = page.url.split("job=")[1].split("&")[0]
        checks["result_status"] = page.locator("#result-status").inner_text()
        page.wait_for_function(
            "(() => { const a = document.querySelector('#result-audio'); "
            "return a.readyState >= 1 && a.duration > 0; })()"
        )
        page.wait_for_function("document.querySelector('.waveform').dataset.source === 'audio'")
        checks["audio_duration_player"] = page.evaluate(
            "document.querySelector('#result-audio').duration"
        )
        page.locator(".player__play").click()
        page.wait_for_function(
            "(() => { const a = document.querySelector('#result-audio'); "
            "return !a.paused && a.currentTime > 1.0; })()",
            timeout=20_000,
        )
        checks["current_time_after_play"] = page.evaluate(
            "document.querySelector('#result-audio').currentTime"
        )
        page.screenshot(path=OUT / "03-ergebnis.png", full_page=True)
        page.locator(".player__play").click()
        checks["range_206"] = 206 in ranged
        checks["reason_visible"] = page.locator("#fact-reason").is_visible()
        checks["reason"] = page.locator("#fact-reason-text").inner_text()
        checks["facts"] = page.locator("#facts").inner_text()
        checks["script_meta"] = page.locator("#script-meta").inner_text()
        checks["script_chars_shown"] = len(page.locator("#script").inner_text())
        checks["warnings_banner_visible"] = page.locator("#result-warnings").is_visible()

        job = page.request.get(f"{args.url}/api/jobs/{job_id}").json()
        (OUT / "job.json").write_text(json.dumps(job, indent=2, ensure_ascii=False), "utf-8")
        audio_name = job["result"]["audio_file"]
        download = page.request.get(f"{args.url}/api/jobs/{job_id}/audio?download=1")
        checks["download_status"] = download.status
        (OUT / audio_name).write_bytes(download.body())
        checks["audio_file"] = str(OUT / audio_name)
        browser.close()

    checks["js_errors"] = errors
    checks["external_requests"] = external
    (OUT / "checks.json").write_text(json.dumps(checks, indent=2, ensure_ascii=False), "utf-8")
    print(json.dumps(checks, indent=2, ensure_ascii=False))
    ok = (
        not errors
        and not external
        and checks["range_206"]
        and checks["reason_visible"]
        and checks["download_status"] == 200
        and checks["script_chars_shown"] > 500
    )
    print("OK" if ok else "FEHLER")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
