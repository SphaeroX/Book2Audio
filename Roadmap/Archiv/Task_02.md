# Task_02: Durchstich: Projektgerüst, Design-Tokens und erster Gemini-TTS-Aufruf

> ## ⚠️ PFLICHT – BEVOR DU IRGENDETWAS ANDERES TUST
>
> 1. **Lies als Allererstes die Datei `AGENTS.md` im übergeordneten Ordner `Roadmap/`** (von hier: `../AGENTS.md`) und befolge sie strikt.
> 2. **Deine allererste Aktion** ist, diese Datei in `RUN_Task_02.md` umzubenennen, um den Task als laufend zu markieren. Das passiert **noch bevor irgendein Code geschrieben** wird.

## Ziel

Das kleinste lauffähige Stück, das alle Schichten einmal berührt: Python-Paket mit Konfiguration, Gemini-Client, Audio-Ausgabe, CLI und Web-Server mit App-Shell im abgenommenen Design. Danach lässt sich per CLI ein kurzer Text von Gemini vertonen (abspielbare WAV-Datei), und der Web-Server liefert die Startseite mit den zentralen Design-Tokens aus. Der Task klärt früh, ob Stack, SDK und Testing zusammenpassen.

## Kontext & Abhängigkeiten

- **Voraussetzung:** Task_01 ist archiviert (Design abgenommen).
- **Relevantes Vorwissen:** `docs/research/gemini-api.md` (SDK `google-genai` >= 3.9, Interactions API, Modell-IDs, WAV-Format der TTS-Antwort); `docs/architecture.md`; `docs/design.md` und `docs/design/book2audio-design.html` (abgenommenes Design, siehe `Roadmap/README.md`, Abschnitt „Design-Referenz“); Zielstruktur in `Roadmap/README.md`. Achtung: Die Python-Schreibweise der Interactions API im Recherchebericht ist nur aus der Doku abgeleitet und muss hier real bestätigt werden.

## Umfang

**Gehört dazu:**

- Abhängigkeiten per `uv add` ergänzen; Paket `src/book2audio/` mit Einstiegspunkt `book2audio`.
- `config.py`: Einstellungen aus Umgebung/`.env` (`GOOGLE_API_KEY`), zentrale Modell-IDs (Text, schnell, Vision, TTS, TTS-Fallback), `MAX_SOURCE_CHARS = 2500`, Ausgabe- und Arbeitsordner.
- `llm/client.py`: dünner Wrapper um `google-genai` mit Methoden für Text, strukturierte JSON-Ausgabe (Pydantic-Schema), Bild+Text und TTS (ein Sprecher); `store=False`; Wiederholung mit exponentiellem Backoff bei 429/5xx; sprechende Fehler. Dazu ein Fake-Client für Tests (gleiche Schnittstelle).
- `audio.py`: WAV-Bytes speichern, Format und Dauer auslesen.
- CLI: `book2audio speak "<Text>" --voice <Name> --out <Datei.wav>`.
- FastAPI-App: `GET /api/health`; Auslieferung von `web/static/` mit `index.html`, `tokens.css` (alle abgenommenen Tokens als CSS-Variablen, Hell/Dunkel) und der App-Shell (Kopfzeile, Farbschema-Umschalter, leerer Hauptbereich) gemäß Entwurf. Start über `book2audio serve` (bindet an 127.0.0.1).

**Gehört nicht dazu:**

- E-Book-Import, Umschreiben, Chunking, Mehrsprecher-TTS, MP3-Export.
- Upload, Jobs und die Inhalte der drei Screens (Task_10 und Task_11).

## Umsetzungsschritte

1. Abhängigkeiten hinzufügen und Paketgerüst anlegen (siehe `docs/architecture.md`).
2. `config.py` testgetrieben umsetzen (Key vorhanden/fehlt, Limit, Modell-IDs).
3. Mit je einem minimalen echten Aufruf die tatsächliche Python-Schreibweise der Interactions API klären (Text, JSON-Schema, TTS). Weicht sie vom Bericht ab, `docs/research/gemini-api.md` korrigieren.
4. Client-Wrapper und Fake-Client testgetrieben umsetzen (Retry, leere Audio-Antwort, Fehlerabbildung).
5. `audio.py` umsetzen; CLI-Befehl `speak` anbinden.
6. FastAPI-App mit `/api/health`, statischer Auslieferung, `tokens.css` und App-Shell umsetzen.
7. Live-Tests (Marker `live`) für einen Text- und einen TTS-Aufruf ergänzen und ausführen.
8. App-Shell im Browser (Hell/Dunkel) gegen den Entwurf prüfen.

## Tests

Alle Tests dieses Tasks werden permanent in `tests/` im Hauptverzeichnis des Projekts abgelegt (siehe `AGENTS.md`).

- Konfiguration: Key aus Umgebung und aus `.env`; fehlender Key ergibt eine klare Fehlermeldung; `MAX_SOURCE_CHARS == 2500`.
- Client-Wrapper (gemockt): Wiederholung bei 429, Abbruch nach maximaler Anzahl, leere Audio-Antwort führt zu einem sprechenden Fehler.
- Audio: gültiges WAV (24 kHz, mono, 16 bit) wird erkannt, Dauer stimmt; kaputte Bytes ergeben einen Fehler.
- Web: `/api/health` liefert 200; `/` liefert HTML; `tokens.css` enthält jeden Token-Namen aus `docs/design.md` mit demselben Wert.
- CLI `speak` mit Fake-Client erzeugt die Zieldatei.
- Live (`-m live`): ein echter TTS-Aufruf eines Satzes ergibt ein WAV mit mehr als 1 s Dauer; ein echter Text-Aufruf mit JSON-Schema liefert ein gültiges Objekt.

## Akzeptanzkriterien

Der Task gilt erst als fertig, wenn alle Punkte erfüllt und durch Tests oder einen konkreten Befehl belegt sind:

- `uv run pytest` läuft ohne Netzwerkzugriff grün.
- `uv run pytest -m live` läuft grün (höchstens ein kurzer TTS- und zwei kurze Text-Aufrufe).
- `uv run book2audio speak "Willkommen bei Book2Audio." --out output/hello.wav` erzeugt eine abspielbare WAV-Datei (24 kHz, mono, 16 bit, Dauer > 1 s).
- `uv run book2audio serve` startet; `GET /api/health` liefert `{"status": "ok"}`.
- Die Startseite entspricht in Hell und Dunkel der App-Shell des abgenommenen Entwurfs (Abgleich im Browser, Ergebnis in den Notizen festgehalten).
- Außerhalb von `tokens.css` steht kein Gestaltungswert (Farbe, Schrift, Abstand) fest im CSS.
- Modell-IDs stehen ausschließlich in `config.py`; keine der in `docs/research/gemini-api.md` als abgekündigt geführten IDs kommt im Code vor.

## Offene Fragen / Annahmen

- Annahme: Die Interactions API (`client.interactions.create`) funktioniert im SDK wie im Bericht beschrieben. Falls nicht, auf `client.models.generate_content` ausweichen und die Entscheidung in `Roadmap/README.md` festhalten.

## Notizen zu diesem Task

Taskspezifische Informationen während der Arbeit hier festhalten. Taskübergreifendes gehört in `Roadmap/README.md`.

**Klärung der Interactions API (12.12.2026, google-genai 3.9.0):** Signaturen im installierten Paket gelesen (`google/genai/_gaos/interactions.py`, Typen unter `_gaos/types/interactions/`). Live-Probeaufrufe: 1 × TTS mit SDK-Standard-API-Version `v1` → HTTP 404 (kostenlos), danach mit `v1beta` je 1 × TTS (`gemini-3.8-flash-tts`, 57 Token), 1 × JSON-Schema (`gemini-3.5-flash-lite`, 61 Token), 1 × Bild (`gemini-4-hydrogen`, 16 × 16-PNG, 1.175 Token). Ergebnisse in `docs/research/gemini-api.md` (Nachtrag 7–12).

**Abgleich der App-Shell im Browser (Browser-Pane, Server `uv run book2audio serve --port 8765`):**
- Dunkel (System folgt `prefers-color-scheme: dark`): App-Leiste `#19211E`, Seite `#121816`, Wortmarke in Literata mit grünem Zeichen, Umschalter mit „System“ gewählt (Akzentrahmen). Entspricht der App-Leiste der Dunkel-Frames im Entwurf.
- Hell (Klick auf „Hell“): `data-theme="light"`, App-Leiste `#FBFBF9`, Seite `#F1F2EE`, „Hell“ gewählt; Wahl in `localStorage` (`book2audio-theme`) gespeichert und nach Neuladen wiederhergestellt.
- Dunkel explizit: `data-theme="dark"`; Tastaturfokus zeigt den Fokus-Ring (`--focus-ring`, Akzent `#6CC3A1`). „System“ entfernt `data-theme` und den gespeicherten Wert.
- 375 px: Umschalter nur mit Icons (Text bleibt per visually-hidden für Screenreader), kein horizontaler Überlauf (scrollWidth 375). Höhe der App-Leiste 64 px.
- Abweichung zum Entwurf: Im Entwurf wird der Text unter 600 px mit `display: none` ausgeblendet; in der App visually-hidden, weil `docs/design.md` verlangt, dass er für Screenreader erhalten bleibt. Zusätzlich Fokus-Ring an der Wortmarke (Pflicht „sichtbarer Fokus überall“).

**Akzeptanz-Belege:** `uv run pytest` 78 passed (Netzwerk in Standardtests per conftest gesperrt); `uv run pytest -m live` 3 passed (1 TTS, 2 Text); `uv run book2audio speak "Willkommen bei Book2Audio." --out output/hello.wav` → „Gespeichert: output\hello.wav (2,0 s, 24 kHz, mono, 16 bit)“ (1,96 s); `serve` + `GET /api/health` → `{"status": "ok"}` (im Browser per fetch); `ruff check`/`ruff format --check` sauber.

## Abschluss-Checkliste

Reihenfolge und Details stehen in `AGENTS.md`, Abschnitt "Abschluss- und Archivierungs-Workflow".

- [x] Falls vorhanden: "Research vorab" abgeschlossen und verlinkt (kein Abschnitt vorhanden)
- [x] Alle Akzeptanzkriterien erfüllt, Tests liegen permanent in `tests/` und laufen grün
- [x] Abschnitt "Erkenntnisse für Folge-Agenten" unten ausgefüllt
- [x] Folge-Tasks und `Roadmap/README.md` geprüft und bei Bedarf angepasst
- [x] Datei ohne `RUN_` nach `Roadmap/Archiv/` verschoben

## Erkenntnisse für Folge-Agenten

- **Umgesetzt (und Abweichungen vom Plan):** Paket `src/book2audio/` (hatchling, src-Layout, Skript `book2audio`) mit `config.py`, `audio.py`, `cli.py` (`speak`, `serve`), `llm/` (`client.py`, `fake.py`, `errors.py`) und `web/` (`app.py`, `static/`). Interactions API wie geplant, kein Ausweichen auf `generate_content`. Zusätzlich zum Plan: Bild-Eingabe als `images=`-Parameter von `generate_text`/`generate_structured` (statt eigener Methode), automatischer TTS-Rückfall auf das Lite-Modell, Fake-Betrieb per `BOOK2AUDIO_FAKE_LLM`, `speak` lehnt Texte über `MAX_SOURCE_CHARS` ab, Netzwerksperre in Standardtests, `.claude/launch.json` für den Browser-Check.
- **Learnings & Stolpersteine:** (1) Das SDK nutzt standardmäßig API-Version `v1` → 404 für TTS; `v1beta` ist Pflicht. (2) Das SDK wiederholt Interactions-Aufrufe selbst (4×); abgeschaltet, damit Backoff und Zählung beim Wrapper liegen. (3) `output_audio.data` ist ein Base64-String, die Antwort ein komplettes WAV (24 kHz, mono, 16 bit). (4) Pydantic-Schemas mit `$defs` funktionieren. (5) Ein winziges Bild kostet bei Hydrogen ~1.100 Token. (6) ruff 0.17 formatiert Markdown-Codeblöcke → `docs/` ausgeschlossen. (7) Unter Windows kann `uv run` nach `pyproject.toml`-Änderungen an einer gesperrten dist-info scheitern; `uv sync` erneut ausführen.
- **Wichtige Entscheidungen und ihre Gründe:** Fehler werden über `status_code`/`code` und Klassennamen (`APIConnectionError` …) erkannt statt über SDK-Importe außerhalb von `client.py` – robust gegen die zwei Fehlerhierarchien des SDK. Leere oder ungültige Antworten zählen als wiederholbar. Strukturierte Ausgaben, die nicht zum Schema passen, werden nicht wiederholt (`GeminiInvalidResponseError`), damit der Aufrufer über die Wiederholung entscheidet. Fehlende Gestaltungswerte wurden als benannte Tokens nach `tokens.css` übernommen (dokumentiert in `docs/design.md`), statt Zahlen im CSS zu lassen. `--focus-ring` steht ausgeschrieben wie in `docs/design.md`.
- **Auswirkungen auf Folge-Tasks:** Hinweise in Task_05, 07, 09, 10, 11 ergänzt (Wiederholung bei ungültigem JSON selbst bauen; TTS-Rückfall existiert; MP3 evtl. direkt von Gemini; Mehrsprecher über `_synthesize` + `SpeechTurn`; Fake-Betrieb und Test gegen feste CSS-Werte existieren bereits).
- **Hinweise zu Tests und Befehlen:** Stub-SDK-Muster in `tests/test_llm_client.py` (`ScriptedSdk`, `sleep=`/`jitter=`-Injektion). `clean_env`-Fixture für alles, was `Settings()` liest. Live: `uv run pytest -m live` (≈7 s, 1 TTS + 2 Text). Server lokal: `uv run book2audio serve --port 8765`; im Browser-Pane über `.claude/launch.json` (`preview_start` mit `book2audio`).
