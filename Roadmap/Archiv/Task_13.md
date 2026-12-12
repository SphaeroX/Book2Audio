# Task_13: Mehrsprachige Oberfläche (Deutsch und Englisch)

> ## ⚠️ PFLICHT – BEVOR DU IRGENDETWAS ANDERES TUST
>
> 1. **Lies als Allererstes die Datei `AGENTS.md` im übergeordneten Ordner `Roadmap/`** (von hier: `../AGENTS.md`) und befolge sie strikt.
> 2. **Deine allererste Aktion** ist, diese Datei in `RUN_Task_13.md` umzubenennen, um den Task als laufend zu markieren. Das passiert **noch bevor irgendein Code geschrieben** wird.

## Ziel

Die Web-Oberfläche gibt es auf Deutsch und Englisch. Die Sprache folgt der Browsersprache (Deutsch bei `de*`, sonst Englisch) und lässt sich in der Kopfleiste fest einstellen (Auto, Deutsch, English); die Wahl wird gespeichert.

## Kontext & Abhängigkeiten

- **Voraussetzung:** Task_11 und Task_12 sind archiviert. Auftrag des Nutzers vom 12.12.2026 im Zuge der öffentlichen Veröffentlichung auf GitHub („Mach multilang und füge noch Englisch hinzu, systemabhängig aber einstellbar“).
- **Relevantes Vorwissen:** Oberfläche ohne Build-Schritt in `src/book2audio/web/static/`; Farbschema-Umschalter (`theme-switch.js`, Speicher-Schlüssel `book2audio-theme`) als Vorbild; Browser-Tests in `tests/test_browser_ui.py` mit Helfern aus `tests/browser_support.py`.

## Umfang

- **Drin:** alle festen Texte der drei Screens, Toasts, Player, Fehlermeldungen der Oberfläche; Beschriftungen, die der Server als stabile IDs liefert (Modi, Stil-Presets, Stimmenbeschreibungen, Schritte, Rollen, Abbildungsarten); bekannte API-Fehlercodes (`unsupported_type`, `too_large`, `unreadable_book`, `invalid_upload`, `not_found`, `offline`); Zahlen- und Zeitformat je Sprache; `<html lang>`.
- **Draußen (bewusst):** CLI, Server-Meldungen ohne Code-Zuordnung, Schritt-Details und Hinweise aus der Pipeline, Inhalte von Gemini (Skript, Begründung des Auto-Mode) – sie bleiben in ihrer Sprache. Keine Server-Änderung nötig.

## Umsetzungsschritte

1. Tests (rot): neue Browser-Tests `tests/test_browser_i18n.py`, statische Prüfungen in `tests/test_web_i18n.py`.
2. `i18n.js` (Sprachermittlung, `t()`, Anwenden auf `[data-i18n]`, Umschalter) und Wörterbücher Deutsch/Englisch.
3. `index.html` mit `data-i18n`-Schlüsseln und Sprachwahl in der Kopfleiste; unter 600 px nur das Logo-Icon der Wortmarke.
4. Screen-Module, `format.js`, `player.js`, `toast.js`, `api.js` auf `t()` umstellen.
5. Doku: `docs/design.md`, `docs/architecture.md`, `docs/testing.md`, `docs/api.md` (nur Hinweis), README.

## Tests

- Englische Browsersprache → englische Oberfläche, `lang="en"`; deutsche → deutsche.
- Umschalten auf English bzw. Deutsch wirkt sofort (Seite lädt neu, laufender Auftrag bleibt offen) und bleibt nach Neuladen; „Auto“ folgt wieder dem Browser.
- Kompletter Hörbuch-Lauf auf Englisch bis zum Ergebnis (Schritte, Status, Download-Beschriftung englisch).
- Falscher Dateityp auf Englisch zeigt eine englische Meldung.
- Beide Wörterbücher haben dieselben Schlüssel; jeder `data-i18n`-Schlüssel aus `index.html` existiert.
- Bestehende Browser-Tests laufen mit deutscher Browsersprache weiter (Kontext-Option `locale="de-DE"` in `Session`; Begründung: Die Sprache hängt jetzt vom Browser ab, die Prüfungen selbst bleiben unverändert).

## Akzeptanzkriterien

- Alle Tests grün (`uv run pytest`), `ruff check` sauber.
- 375 px ohne horizontales Scrollen in beiden Sprachen.

## Offene Fragen / Annahmen

- Sprachwechsel lädt die Seite neu (einfach und robust); eine gewählte, noch nicht gestartete Datei muss danach erneut gewählt werden.

## Notizen zu diesem Task

- Bestehende Browser-Tests: einzige Änderung ist die Kontext-Option `locale="de-DE"` als Vorgabe in `Session` (Begründung oben, vom Nutzerauftrag gedeckt); keine Prüfung abgeschwächt.
- Echter Lauf mit einem englischen Demo-Buch zeigte: Profil und Begründung kamen trotz „Sprache des Buchs“ deutsch zurück, weil die deutschen Beispiele im Prompt wörtlich übernommen wurden. Behoben in `analyze_system.md` (englische Beispiele, „auch wenn diese Anweisungen deutsch sind“) und `voice_choice_system.md` (Begründung in der Sprache des Buchs statt „auf Deutsch“). Gegenprobe mit dem deutschen Demo-Buch: weiterhin deutsch.
- Schritt-Details der Pipeline übersetzt die Oberfläche per festen Mustern (`translateDetail`), statt die Pipeline (auch von der CLI genutzt) zu ändern.

## Abschluss-Checkliste

- [x] Tests grün (709 passed, ruff sauber)
- [x] Doku aktualisiert (architecture, design, testing, api, README)
- [x] Erkenntnisse dokumentiert, README der Roadmap aktualisiert
- [x] Archiviert

## Erkenntnisse für Folge-Agenten

- Neue Texte der Oberfläche immer in **beiden** Wörterbüchern von `i18n.js` anlegen; der Browser-Test vergleicht die Schlüssel und prüft jeden `data-i18n`-Schlüssel.
- Neue Formate von Schritt-Details in `pipeline.py` in `DETAILS_EN` (`i18n.js`) ergänzen, neue API-Fehlercodes in `ERRORS_EN`.
- Browser-Tests gehören in `tests/test_browser_ui.py`: Fixtures in ein zweites Modul zu importieren startet Playwright doppelt („Sync API inside the asyncio loop“).
- Deutsche Prompts färben freie Felder deutsch, wenn sie deutsche Beispiele enthalten; für fremdsprachige Bücher Beispiele in der Zielsprache nennen.

