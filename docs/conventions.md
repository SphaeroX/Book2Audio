# Namenskonventionen und Best Practices

> Wann lesen: bei Benennung, Dateiorganisation, Commits und beim Anlegen neuer Komponenten.

## Namenskonventionen

- Module und Dateien: `snake_case.py`; Klassen `PascalCase`; Funktionen und Variablen `snake_case`; Konstanten `UPPER_SNAKE_CASE`.
- Tests: siehe [testing.md](testing.md).
- Prompt-Dateien: `src/book2audio/prompts/<zweck>.md`.
- Statische Dateien der Oberfläche: `kebab-case`.

## Struktur und Organisation

- Anwendungscode liegt unter `src/book2audio/` (src-Layout); eine Pipeline-Stufe pro Modul (siehe [architecture.md](architecture.md)).
- Neue Dateiformate bekommen ein eigenes Modul in `extract/` (`extract_<format>(path, *, detail_chars=None) -> Extraction`, möglichst mit `outline` für die Titelei-Erkennung), werden in `extract/loader.py::EXTRACTORS` registriert und nur über `load_book` angesprochen. HTML-basierte Formate nutzen `extract/html.py` und `epub.build_html_book`.
- Temporäre Dateien (z. B. beim Entpacken von MOBI) nur im System-Temp über `tempfile.TemporaryDirectory(prefix="book2audio-…")` und vor der Rückkehr wieder löschen; im Projektordner bleibt nichts liegen.
- Ausgabeordner je Buch: `output/<Dateiname ohne Endung, Nicht-Wortzeichen → "-">/` mit `book.json` und `images/<block-id>.<ext>`.
- Code, der Gemini aufruft, nutzt den Wrapper in `llm/client.py`. Strukturierte Aufrufe der Pipeline-Stufen laufen über `llm.generate_validated` (eigene Prüfung + genau eine Wiederholung mit Begründung im Prompt); Prompts liegen in `src/book2audio/prompts/` als `<zweck>_system.md` (Regeln, `system_instruction`) und `<zweck>.md` (Auftrag mit `{{platzhaltern}}`, gefüllt über `render_prompt`).
- Ergebnisse jeder Stufe liegen im Ausgabeordner des Buchs: `book.json`, `profile.json`, `voice_choice.json` (seit Task_08), `figures.json` (seit Task_06), `script.json`, `script.md` (seit Task_05), `parts/c001.wav …` (Roh-Antworten der TTS), `speech.json`, `audiobook.mp3|wav` und `result.json` (seit Task_07); im Podcast-Modus (seit Task_09) statt `script.*`/`audiobook.*` die Dateien `podcast_script.json`, `podcast_script.md`, `parts/d001.wav …` und `podcast.mp3|wav`. `pipeline.convert` löscht zu Beginn die Ergebnisse eines früheren Laufs (beider Modi).
- Stimmen, Stil-Presets und ihre Standardwerte kommen nur aus `voices.py` bzw. `config.DEFAULT_VOICE`/`DEFAULT_STYLE`; die Rückfallregeln des Auto-Modes stehen gebündelt in `voice_choice.py` (`FALLBACK_RULES`, `PODCAST_*`); sonst nie Stimmnamen an anderer Stelle fest eintragen. Stil-Preset-IDs sind stabil (Chip-Beschriftungen des Designs).
- Strukturierte Antworten, deren erlaubte Werte erst zur Laufzeit feststehen (Katalog), bekommen eine stabile Basisklasse plus eine per `create_model` eingeschränkte Unterklasse (`enum` über `WithJsonSchema`, gleiche Prüfung lokal); Fake-Antworten werden für die Basisklasse registriert.
- Podcast-Rollen heißen im Code `host` (Sprecher A, Stimme `voice`) und `expert` (Sprecher B, Stimme `second_voice`); deutsche Bezeichnungen nur aus `models.ROLE_LABELS`, Sprechernamen nur aus `podcast.SPEAKER_NAMES`. Neue TTS-Methoden kommen immer in `LLMClient`, `GeminiClient` **und** `FakeLLMClient`.
- Fortschritt, Abbruch und Fehler der Umwandlung laufen über `pipeline` (`ProgressEvent`, `cancel`-Event, `ConversionError.step`); CLI und Web-API rufen dieselbe Funktion `convert` auf.
- Bilder gehen nur verkleinert (`figures.prepare_image`, längste Kante `MAX_IMAGE_EDGE_PX`) und höchstens `MAX_VISUALS` pro Lauf an Gemini.

## Best Practices (projektspezifisch)

- **Kosten:** Ohne `max_chars` wird das ganze Buch verarbeitet. Tests, Live-Tests und Hilfsskripte mit echter API setzen immer `max_chars = PREVIEW_CHARS` (2.500); Fake-Tests mit langen Büchern verkleinern stattdessen `SCRIPT_PART_CHARS` per `monkeypatch`.
- **CLI-Hilfetexte:** nur Zeichen, die Windows-Codepage 1252 kennt (Umlaute, „“, – und … gehen; ≤, ≥, → nicht), sonst stürzt die Hilfe in einer Windows-Konsole mit `UnicodeEncodeError` ab. Geprüft von `tests/test_cli.py::test_help_texts_survive_a_windows_console_codepage`.
- **Secrets:** `GOOGLE_API_KEY` nur aus der Umgebung bzw. `.env` lesen; nie ausgeben, protokollieren, in Fehlermeldungen aufnehmen oder einchecken.
- **Modelle:** Nur IDs aus `config.py`. Vor dem Einsatz einer neuen ID in [research/gemini-api.md](research/gemini-api.md) prüfen, dass sie nicht abgekündigt ist.
- **Fehler:** Eigene Ausnahmeklassen je Stufe mit deutscher, für den Nutzer verständlicher Meldung; technische Details ins Protokoll.
- **API-Aufrufe:** Wiederholung mit Wartezeit bei 429/5xx, begrenzte Parallelität, `store=False`.
- **Buchinhalte** bleiben lokal: nichts außer den Gemini-Aufrufen verlässt den Rechner.

## Git

- Commit-Nachrichten nach Conventional Commits (`feat:`, `fix:`, `test:`, `docs:`, `chore:`), auf Englisch, ein Commit je abgeschlossenem Task oder sinnvoller Einheit.
- Arbeit direkt auf `main`; kein Push ohne Auftrag des Nutzers.

---
Pflege: Bei neuen Konventionen oder Komponenten diese Datei sofort aktualisieren.
