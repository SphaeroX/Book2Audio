# Book2Audio

Lokale App, die E-Books (PDF, EPUB, MOBI) mit Google Gemini in Hörbücher umwandelt: Einlesen, Umschreiben in eine sprechbare Fassung, multimodale Erklärung von Abbildungen, Vertonung mit wählbarer oder automatisch gewählter Stimme, optional als Podcast-Dialog. Python 3.13, FastAPI, Typer, `google-genai`, statische Web-Oberfläche.

## Oberste Regeln

1. **Test-Driven Development ist Pflicht.** Immer zuerst einen fehlschlagenden Test mit `pytest` schreiben, dann den minimalen Code, dann refaktorieren (Red, Green, Refactor). Kein Produktivcode ohne vorher fehlschlagenden Test. Bugfixes beginnen mit einem Test, der den Fehler reproduziert.
   - Bestehende Tests nie ändern, löschen oder abschwächen, um Grün zu erreichen. Schlägt ein Test fehl, wird die Implementierung korrigiert. Ist der Test selbst falsch, begründen und Freigabe einholen.
   - Reparaturbudget: höchstens 3 Versuche pro fehlschlagendem Test, danach anhalten und berichten (welche Tests, was versucht, Vermutung zur Ursache).
   - Führe zuerst die Tests aus, die zur Änderung gehören (Befehle in `docs/testing.md`); die komplette Suite nur bei Änderungen an gemeinsam genutztem Code und vor dem Abschluss eines Tasks.
2. **Dokumentation aktuell halten.** Ändert sich Tech-Stack, Architektur, Konventionen, Code-Style oder Testing, aktualisiere sofort im selben Arbeitsschritt die passende Datei in `docs/`. Eine Aufgabe ist erst erledigt, wenn `docs/` stimmt.
3. **Immer die projektlokale Umgebung nutzen.** Alle Ausführungen und Installationen laufen ausschließlich über `uv` in der `.venv` (`uv run …`, `uv add …`). Nie global installieren, nie das System-Python verwenden.
4. **Komplexe Aufgaben laufen über die Roadmap.** Prüfe vor jeder neuen Aufgabe, wie groß sie ist.
   - **Komplex** (neues Feature, Änderung über mehrere Module oder viele Dateien, Architektur- oder Schnittstellenänderung, mehrere Arbeitsschritte, unklare Anforderungen): Nicht direkt umsetzen. Zuerst einen Task in `Roadmap/Tasks/` anlegen, nach den Regeln in `Roadmap/AGENTS.md`, und erst dann abarbeiten.
   - **Einfach** (Bugfix an einer Stelle, kleine Anpassung in wenigen Dateien, Tippfehler, Konfigurationsdetail, Doku-Korrektur): Direkt umsetzen, ohne Task. TDD und Doku-Pflege gelten trotzdem.
   - Im Zweifel kurz beim Nutzer nachfragen, ob ein Task angelegt werden soll.

## Roadmap

Die Arbeit an Roadmap-Tasks richtet sich nach [Roadmap/AGENTS.md](Roadmap/AGENTS.md). Die aktuellen Task-Dateien liegen in `Roadmap/Tasks/`; der nächste Task ist der mit der kleinsten Nummer.

## Befehle

```bash
uv sync                                         # Umgebung herstellen
uv run pytest                                   # alle Tests ohne API-Kosten
uv run pytest tests/test_x.py::test_name        # einzelner Test
uv run pytest -m live                           # Tests gegen die echte Gemini-API (kostet Geld)
uv run ruff check                               # Lint
uv run ruff format                              # Format
```

## Dokumentation (bei Bedarf laden)

Lies nur die Dateien, die für deine aktuelle Aufgabe relevant sind:

- [docs/architecture.md](docs/architecture.md) – Lies das vor Strukturänderungen, neuen Komponenten oder Abhängigkeiten. Tech-Stack und Architektur.
- [docs/testing.md](docs/testing.md) – Lies das, bevor du Tests schreibst oder die Test-Konfiguration änderst. Testing-Strategie und `pytest`.
- [docs/code-style.md](docs/code-style.md) – Lies das vor dem Schreiben oder Formatieren von Code. Styling und Formatierung.
- [docs/conventions.md](docs/conventions.md) – Lies das bei Benennung, Dateiorganisation oder Commits. Namenskonventionen und Best Practices.
- [docs/api.md](docs/api.md) – Lies das, bevor du die Web-API nutzt oder änderst (Oberfläche, Browser-Tests). Endpunkte, Felder, Fehlercodes, SSE-Ereignisse, Fake-Betrieb.
- [docs/project-brief.md](docs/project-brief.md) – Lies das, wenn Ziel, Umfang oder Nicht-Ziele des Projekts unklar sind.
- [docs/research/gemini-api.md](docs/research/gemini-api.md) – Lies das, bevor du Code schreibst, der Gemini aufruft (Text, Bild, TTS). Aktuelle Modell-IDs, Aufrufformen, Limits, abgekündigte Modelle.
- `docs/design.md` – Lies das, bevor du an der Oberfläche arbeitest (entsteht mit der Design-Abnahme in Task_01).
- [Roadmap/AGENTS.md](Roadmap/AGENTS.md) – Lies das, bevor du einen Task anlegst oder abarbeitest. Task-System und Workflow.

## Grenzen

- **Kosten:** Standardmäßig wird das ganze Buch verarbeitet (seit Task_14); `max_chars` (CLI `--max-chars`, API-Feld `max_chars`, Umgebung `BOOK2AUDIO_MAX_CHARS`) begrenzt einen Lauf. Live-Tests, E2E-Abnahmen und Probeläufe mit echter API laufen **immer** mit `max_chars = PREVIEW_CHARS` (2.500); nie ein ganzes Buch gegen die echte API ohne ausdrücklichen Auftrag des Nutzers.
- **Secrets:** `.env` nie einchecken; `GOOGLE_API_KEY` nie ausgeben, protokollieren oder an einen anderen Host als die Gemini-API senden.
- **Modelle:** Nur die in `docs/research/gemini-api.md` empfohlenen, nicht abgekündigten Gemini-Modelle verwenden; IDs nur in `config.py`.
- **Beispielbücher** (`ebook.pdf`, `ebook.epub`, `book.mobi`) nie einchecken und nicht verändern.
- Kein `git push` ohne Auftrag des Nutzers.
