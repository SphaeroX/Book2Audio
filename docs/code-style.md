# Code-Styling und Formatierung

> Wann lesen: vor dem Schreiben, Ändern oder Formatieren von Code.

## Werkzeuge

- Formatter: `ruff format` – Befehl: `uv run ruff format`
- Linter: `ruff` – Befehl: `uv run ruff check` (automatische Korrekturen: `uv run ruff check --fix`)
- Die Konfiguration liegt in `pyproject.toml`; die Regeln dort sind maßgeblich und werden hier nicht wiederholt.

## Verbindlich

- Typannotationen an allen öffentlichen Funktionen und Methoden; Datenstrukturen als Pydantic-Modelle oder Dataclasses, keine losen Dictionaries über Modulgrenzen.
- Bezeichner, Kommentare und Docstrings auf Englisch. Texte, die der Nutzer sieht (Oberfläche, CLI-Ausgaben, Fehlermeldungen), auf Deutsch.
- Pfade mit `pathlib.Path`; Dateien immer mit `encoding="utf-8"` öffnen (Windows-Standard ist sonst cp1252).
- Kein `print` in Bibliothekscode: Protokollierung über `logging`, Ausgaben nur in `cli.py`.
- CSS: Gestaltungswerte (Farben, Schriften, Abstände, Radien, Schatten, Dauern) ausschließlich als Variablen aus `tokens.css`; wird automatisch von `tests/test_web.py` geprüft. Fehlt ein Wert, kommt er als benannter Token nach `tokens.css` (Abschnitt „Abgeleitete Komponenten-Maße“) und in `docs/design.md`. Keine `style=`-Attribute in HTML/JS.
- Ruff schließt `docs/` aus (`extend-exclude`), weil `ruff format` sonst die Codebeispiele in Markdown umformatiert.
- JavaScript: ES-Module ohne Build-Schritt, kein Framework, keine externen Pakete.

## Empfehlung

- Kleine, reine Funktionen; Ein-/Ausgabe (Dateien, Netzwerk) an den Rändern halten.
- Kommentare nur dort, wo der Grund einer Entscheidung nicht aus dem Code hervorgeht.

---
Pflege: Bei Änderungen an Stil- oder Tool-Regeln diese Datei sofort aktualisieren.
