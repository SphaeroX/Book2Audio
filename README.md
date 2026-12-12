<div align="center">

# Book2Audio

**Turn your own e-books into audiobooks and podcasts with Google Gemini – charts and tables included.**

[Website](https://sphaerox.github.io/Book2Audio/) · [Listen to a sample](https://sphaerox.github.io/Book2Audio/#listen) · [Get started](#getting-started)

![License: AGPL-3.0](https://img.shields.io/badge/license-AGPL--3.0-1B6A4E) ![Python 3.13](https://img.shields.io/badge/python-3.13-1B6A4E) ![Interface: English | Deutsch](https://img.shields.io/badge/interface-English%20%7C%20Deutsch-1B6A4E)

<a href="https://sphaerox.github.io/Book2Audio/"><img src="site/assets/book2audio-demo.gif" alt="Demo: an e-book is uploaded, converted step by step and played back as an audiobook" width="800"></a>

<sub>A real run, sped up. Full-quality video and sample audio on the <a href="https://sphaerox.github.io/Book2Audio/">website</a>.</sub>

</div>

Book2Audio is a local app that turns your own e-books (PDF, EPUB, MOBI) into audiobooks with Google Gemini. You use it from the command line or from a web interface in your browser.

What happens to a book:

1. **Read:** text, headings, figures and tables are extracted from the file. Front matter (title page, blurb, table of contents, imprint) is skipped.
2. **Analyse:** Gemini determines language, genre and tone of the book.
3. **Figures:** charts and tables are analysed multimodally and explained so you can follow them without seeing them. Purely decorative images are recognised and left out.
4. **Audiobook script:** the text is rewritten so it sounds natural when spoken (numbers and abbreviations written out, no special characters) – in podcast mode as a conversation between two speakers.
5. **Voicing and export:** Gemini TTS speaks the script; the result is saved as MP3 or WAV.

## Screenshots

| Configure | Follow the progress |
|---|---|
| ![Configuration screen with an uploaded book and auto mode](site/assets/screenshot-config.png) | ![Progress screen with six steps and the auto-mode reasoning](site/assets/screenshot-progress.png) |

| Result with explained figures | Dark mode | Phone |
|---|---|---|
| ![Result screen with player, script and explained figures](site/assets/screenshot-result.png) | ![Result screen in dark mode](site/assets/screenshot-result-dark.png) | ![Result screen on a phone](site/assets/screenshot-result-mobile.png) |

## Important: whole books cost time and money

By default the **whole book** is converted, starting where the main text begins. A novel gives several hours of audio, many API calls and a correspondingly larger bill. For a cheap trial run, limit it to the first characters of the main text: `--max-chars 2500` in the CLI (about three minutes of audio), or set `BOOK2AUDIO_MAX_CHARS=2500` in `.env` for the web interface. The live tests always run with this limit.

## Requirements

- Windows, macOS or Linux
- [uv](https://docs.astral.sh/uv/) (installs Python 3.13 and all dependencies into the project's own `.venv`)
- A Gemini API key from Google AI Studio
- No ffmpeg needed

## Getting started

```bash
git clone https://github.com/SphaeroX/Book2Audio.git
cd Book2Audio
uv sync
```

Then copy `.env.example` to `.env` and add your key:

```
GOOGLE_API_KEY=your-key
```

`.env` stays on your machine and is never committed.

## Command line

```bash
# Audiobook in auto mode: voice and style are chosen to fit the book, with a reason
uv run book2audio convert my-book.pdf

# Audiobook with your own voice and style
uv run book2audio convert my-book.epub --voice Sulafat --style ruhig

# Free-form style instead of a preset (at most 200 characters)
uv run book2audio convert my-book.pdf --voice Kore --style "like an evening lecture at the planetarium"

# Podcast: two speakers (host and expert) talk about the book
uv run book2audio convert my-book.mobi --mode podcast
uv run book2audio convert my-book.mobi --mode podcast --voice-a Puck --voice-b Kore

# WAV instead of MP3, custom output folder
uv run book2audio convert my-book.pdf --format wav --out output/my-book

# Trial run: only the first 2,500 characters of the main text
uv run book2audio convert my-book.pdf --max-chars 2500

# List all voices and style presets
uv run book2audio voices

# Only read the book, or only write the audiobook script (no voicing)
uv run book2audio inspect my-book.pdf
uv run book2audio script my-book.pdf
```

**Auto mode:** without `--voice` and `--style`, Gemini picks both. If you set only one of them, only the other is chosen. `--manual` skips the choice and uses the default Kore / warm-erzählend.

**Style presets** (IDs as used by the CLI, English names in the web interface): `sachlich-klar` (clear and factual), `warm-erzählend` (warm storytelling), `lebendig` (lively), `dramatisch` (dramatic), `ruhig` (calm), `didaktisch` (instructive).

**Voices:** 30 multilingual Gemini voices and 10 native German voices from the Voice Library (narrator and podcast voices), e.g. Kore, Rasalgethi, Charon, Puck, Sulafat, Gacrux, `de-de-storyteller-1`, `de-de-podcaster-1`.

The audiobook keeps the language of the book. Results go to `output/<file name>/`: the audio file (`audiobook.mp3` or `podcast.mp3`), the script (`script.md` or `podcast_script.md`), `result.json` with all details, plus intermediate results. The command line itself speaks German.

## Web interface

```bash
uv run book2audio serve            # http://127.0.0.1:8000
uv run book2audio serve --port 8080
```

The interface is only reachable from your own computer (127.0.0.1). Pick a book by clicking or drag and drop, choose audiobook or podcast, keep auto mode on or choose style and voice yourself (recommended voices first, "Show all voices" reveals the rest) and press "Create audiobook". Progress appears live; afterwards you get a player, the download and the script. Uploads and results live under `data/` and are deleted on the next server start – download the file before that.

The interface is available in **English and German**. It follows your browser language and can be switched in the top bar (Auto, Deutsch, English).

Try it without a key and without costs: `BOOK2AUDIO_FAKE_LLM=1 uv run book2audio serve` (test answers and a test tone instead of Gemini).

## Costs

The app uses the paid Gemini API with your key. A trial run (`--max-chars 2500`, about 3 minutes of audio) makes about 10 calls and costs a few cents. A whole book scales with its length: about one script call per 8,000 characters, one TTS call per roughly 1,000 characters (audiobook) and one image call per figure, so a novel costs several euros and takes a while. **According to Google, the prices of the TTS models used (`gemini-3.8-flash-tts` and `-lite-tts`) double from 1 January 2027.** Current models, prices and deadlines: `docs/research/gemini-api.md`.

## Tests

```bash
uv run pytest                       # all tests without network and without costs (incl. browser tests)
uv run playwright install chromium  # once, for the browser tests
uv run pytest -m live               # tests against the real Gemini API (costs money)
uv run pytest -m live tests/e2e     # only the end-to-end runs with the sample books
uv run ruff check                   # lint
```

The end-to-end runs need the sample books `ebook.pdf`, `ebook.epub` and `book.mobi` in the project folder (copyrighted, not in the repository); without them those tests are skipped.

## Known limitations

- A run that is cut off with `--max-chars` ends mid-book (at the end of a paragraph), without an outro. An interrupted whole-book run cannot be resumed and there is no cost estimate up front.
- No OCR for scanned PDFs, no copy-protected (DRM) files.
- Explanations of charts and tables summarise and name the key values, not every single number.
- The intro is short ("Title, by Author"); there are no chapter marks, M4B, music or sound effects.
- Length varies with voice and style (calm styles speak more slowly; a 2,500-character trial run gives roughly 2:45 to 3:15 minutes).
- Results of the web interface are deleted when the server starts; there are no user accounts and no multi-user mode.
- In the English interface, a few messages generated by the pipeline (warnings, some error details) are still shown in German.

## License

Book2Audio is licensed under the [GNU Affero General Public License v3.0](LICENSE).

Notes on dependencies: `mobi` (MOBI import) is **GPL-3.0**, `PyMuPDF` (PDF import) is **AGPL-3.0**. `lameenc` (MP3) contains LAME (LGPL). The other dependencies (FastAPI, Uvicorn, Typer, Pydantic, google-genai and others) use permissive licenses (MIT, BSD, Apache-2.0).

Book2Audio is not affiliated with Google. Only convert books you are allowed to use.

## Developer documentation

The project was built test-first with AI coding agents; the developer documentation is in German:

- `docs/architecture.md` – structure and flows
- `docs/api.md` – web API
- `docs/testing.md` – test strategy
- `docs/design.md` – interface design
- `Roadmap/README.md` – project status and acceptance results
