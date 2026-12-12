# Task_11: Web-Oberfläche: Konfiguration, Fortschritt und Ergebnis

> ## ⚠️ PFLICHT – BEVOR DU IRGENDETWAS ANDERES TUST
>
> 1. **Lies als Allererstes die Datei `AGENTS.md` im übergeordneten Ordner `Roadmap/`** (von hier: `../AGENTS.md`) und befolge sie strikt.
> 2. **Deine allererste Aktion** ist, diese Datei in `RUN_Task_11.md` umzubenennen, um den Task als laufend zu markieren. Das passiert **noch bevor irgendein Code geschrieben** wird.

## Ziel

Die drei Kern-Screens sind gemäß abgenommenem Design umgesetzt und mit der API verbunden: Buch hochladen, Modus, Auto-Mode, Stil und Stimmen einstellen, Verarbeitung verfolgen, Ergebnis anhören und herunterladen.

## Kontext & Abhängigkeiten

- **Voraussetzung:** Task_10 ist archiviert (API und Fake-Betrieb).
- **Relevantes Vorwissen:** Abgenommenes Design: `Roadmap/README.md`, Abschnitt „Design-Referenz“, `docs/design.md` und `docs/design/book2audio-design.html`. App-Shell und `tokens.css` aus Task_02. Umsetzung ohne Build-Schritt (HTML, CSS, JavaScript-Module).
- **Hinweis aus Task_02:** Der Test gegen fest eingetragene Gestaltungswerte existiert schon (`tests/test_web.py::test_no_design_values_hard_coded_outside_tokens_css`) und gilt für alle CSS-Dateien in `web/static/`; fehlende Werte als benannte Tokens in `tokens.css` + `docs/design.md` ergänzen (Abschnitt „Abgeleitete Komponenten-Maße“). Basis-, Segment- und App-Rahmen-CSS liegt in `app.css`; Farbschema-Logik in `theme-switch.js` (Speicher-Schlüssel `book2audio-theme`), `theme-init.js` verhindert Aufblitzen. Für Browser-Checks: `.claude/launch.json` (Eintrag `book2audio`, Port 8765).
- **Hinweis aus Task_03:** Die Zeile „Verarbeitet werden X von N Zeichen“ speist sich aus `Book.body_chars` und `Book.total_chars` (beide im `book.json`), der Hinweis auf die Kürzung aus `Book.truncated`.
- **Hinweis aus Task_04:** `total_chars` zählt die übersprungene Titelei mit. Für einen Hinweis „Beginnt bei: Vorwort (Titelei übersprungen)“ stehen `Book.main_text_start`, `Book.front_matter_skipped`, `Book.front_matter_chars` im `book.json` (Vorbild: Zeile „Beginn:“ in `book2audio inspect`).
- **Hinweis aus Task_05:** Skript-Ansicht speist sich aus `script.json`: `segments[].kind` (`announcement`, `transition`, `narration`, `figure`, `table`; deutsche Bezeichnungen in `models.SEGMENT_LABELS`: Ansage, Überleitung, Erzähltext, Abbildung, Tabelle), `text`, `source_block_ids` (Bezug auf `book.json`-Blöcke, z. B. für Abbildungen); `warnings` (Sprechbarkeitshinweise) optional anzeigen. Texte können sparsam `<short pause>`/`<long pause>` enthalten – in der Ansicht ausblenden oder dezent darstellen.
- **Hinweis aus Task_06:** Abbildungs-/Tabellen-Passagen sind Segmente `figure`/`table` mit genau einer Block-ID; Details (Kategorie mit deutscher Bezeichnung aus `models.FIGURE_CATEGORY_LABELS`, Kernaussage `key_message`, Bildpfad über `book.json`) stehen in `figures.json`. Dekorative Bilder haben kein Segment, können aber in einem Hinweis „N Abbildungen ausgewertet, davon M dekorativ“ erscheinen (Vorbild: Zeile „Abbildungen:“ in `book2audio script`). `Script.warnings` kann jetzt auch einen Längenhinweis enthalten („länger als der Zielwert … akzeptiert bis 175 %“).

- **Hinweis aus Task_07:** Schritte des Screens „Verarbeitung“ = `pipeline.STEPS` (IDs `extract`, `analyze`, `figures`, `script`, `speech`, `export`; Labels Einlesen, Analyse, Abbildungen, Hörbuchfassung, Vertonung, Export – identisch mit dem Design); „Schritt 5 von 6: Vertonung“ aus `index`/`total`/`label`, Detailzeile aus `detail`, Balken aus `percent`. Stimmen-Kacheln: `name` + `description` aus dem Katalog (klassische Stimmen haben `name == id`, Library-Stimmen z. B. „Erzähler 3“ mit `language` `de-DE`); Stil-Chips = `STYLE_PRESETS` (`id` = Beschriftung), freier Stil ≤ 200 Zeichen (Fehlermeldung wie im Design: „Höchstens 200 Zeichen. Kürze die Beschreibung um N Zeichen.“; der Server meldet sinngemäß dasselbe). Ergebnis: `duration_s` → „3:04 Minuten“, Dateigröße aus `files[kind=audio].bytes`, Stimme/Stil aus `voice_name`/`style_label`.
- **Hinweis aus Task_08:** Auto-Mode-Schalter an → im Request weder Stimme noch Stil senden (`auto=true`); einzelne manuelle Angaben gelten nur für ihren Teil. Ergebnis-Screen „So wurde vertont“: `result.choice_reason` (deutsch, ein bis zwei Sätze mit Bezug zum Buch), `result.auto`/`choice_source` (`gemini` = automatisch gewählt, `rules` = Rückfallregel, `manual` = vorgegeben) und `result.manual` (welche Teile vorgegeben waren); Vorbild ist die CLI-Zeile „Auswahl: Auto-Mode (Gemini) – Stimme automatisch, Stil automatisch“. Die Auswahl läuft im Schritt „Analyse“ (keine zusätzliche Schrittanzeige; Detailzeile „Stimme und Stil werden gewählt“). Live-Beispiel `ebook.pdf`: Sadaltager / warm-erzählend.
- **Hinweis aus Task_09:** Podcast-Modus: zwei Stimmenfelder heißen fachlich Stimme A = Gastgeber (`voice`) und Stimme B = Fachperson (`second_voice`); beide müssen verschieden sein (sonst 422). Auto-Mode im Podcast: keine der beiden Stimmen senden; einzelne Stimmen legen nur ihren Teil fest. Ergebnis-Screen: Sprecher aus `result.speakers` (Name, Rolle `role_label`, Stimme `voice_name`), Begründung wie im Hörbuch aus `choice_reason`, `manual` kann `second_voice` enthalten. Skript-Ansicht im Podcast aus `podcast_script.json`: `speakers` (Rolle → Name) und `turns[]` (`id`, `speaker` `host|expert`, `text`, optional `style`, `source_block_ids`) – als Gesprächsverlauf mit Sprechernamen darstellen (der Markdown nutzt „**Name:** Text“); `warnings` wie beim Hörbuch. Die Audiodatei heißt `podcast.mp3|wav` (aus `result.audio_file`). Schritt „Hörbuchfassung“ erzeugt im Podcast das Dialogskript (Label bleibt laut Design; ggf. im Detailtext „Runden“ statt „Segmente“).
- **Hinweis aus Task_10:** API-Referenz: `docs/api.md` (Endpunkte, Felder, Fehlercodes, SSE). Ablauf für die Oberfläche: (1) `GET /api/options` → Banner-Limit `max_source_chars`, `modes`, `formats`, `voices`, `styles`, `manual_defaults` (Vorauswahl beim Ausschalten des Auto-Modes: Kore/warm-erzählend), `auto.default` (true), `max_style_chars`, `steps`, `segment_labels`, `figure_category_labels`, `role_labels`, `accepted_extensions`, `max_upload_bytes`. (2) Datei gewählt → `POST /api/uploads` (multipart `file`) → `upload_id`, `file_name`, `format_label`, `book.title/author/body_chars/total_chars/truncated/main_text_start/front_matter_skipped/figures` für Dateikachel und „Verarbeitet werden 2.500 von N Zeichen“; Fehler 413/415/422 mit `detail` direkt als `.field-error` unter der Dropzone anzeigen. (3) Start → `POST /api/jobs` (FormData: `upload_id`, `mode`, `output_format`, im manuellen Modus `auto=false` + `voice`/`second_voice`/`style`; im Auto-Mode **nichts** davon senden) → 201 Job-Ansicht mit `id`, `events_url`; 422 `invalid_options` mit deutschem `detail`. (4) `new EventSource(events_url)`: `status` (sofort, vollständige Job-Ansicht mit `steps[]` je Schritt `status` waiting/running/done/error, `detail`, `seconds`), `progress` (`ProgressEvent`: `step`, `label`, `index`, `total`, `status`, `percent`, `detail`), `end` (Endzustand) → danach `source.close()`. Statuswerte `queued/running/done/failed/cancelled` mit `status_label`; Fehler in `error.message`/`error.step_label`. (5) Ergebnis: `result` (Felder wie `result.json`), `audio_url` (für `<audio>`, Range funktioniert), `download_url` (Attachment), `script_url` (`{mode, kind, script, figures}`). „Abbrechen“ = `DELETE /api/jobs/{id}` (202, Endzustand kommt per SSE als `cancelled`), „Erneut versuchen“ = neuer `POST /api/jobs` mit derselben `upload_id`. Fake-Betrieb für Browser-Tests: `BOOK2AUDIO_FAKE_LLM=1 uv run book2audio serve --port 8765` (am besten mit `BOOK2AUDIO_DATA_DIR` in einem Temp-Ordner); ein Lauf dauert wenige Sekunden, Stimme Kore / warm-erzählend mit Fake-Begründung, Audio ist ein Testton. Für den Fehlerfall im Browser eignet sich eine `.txt`-Datei (415) oder eine `.pdf` mit Textinhalt (415 „passt nicht zur Endung“). Um einen laufenden Zustand länger sichtbar zu machen, muss ggf. ein eigener langsamer Fake per `create_app(llm_factory=…)` in einem Test-Server gestartet werden.

## Umfang

**Gehört dazu:**

- Screen „Start/Konfiguration“: Dropzone und Dateiauswahl (PDF, EPUB, MOBI), Modus Hörbuch/Podcast, Auto-Mode-Schalter (blendet die manuelle Wahl aus bzw. deaktiviert sie), Stil-Presets und freier Stil, Stimmenwahl mit Kurzbeschreibung (im Podcast-Modus zwei Stimmen), Format, Hinweis-Banner mit dem Limit aus `/api/options`, Start.
- Screen „Verarbeitung“: Schritte mit Status und Gesamtfortschritt über den Ereignisstrom, Fehlerzustand, Abbrechen.
- Screen „Ergebnis“: Audio-Player, Download, Titel/Autor, Stimme(n) und Stil mit Begründung, Skript-Ansicht mit markierten Abbildungs-/Tabellen-Passagen bzw. Dialogdarstellung, „Neues Buch“.
- Zustände und Fehlermeldungen (Upload abgelehnt, Server nicht erreichbar, Job-Fehler).
- Tastaturbedienung, sichtbarer Fokus, sinnvolle ARIA-Angaben, Hell/Dunkel, nutzbar bis 375 px.

**Gehört nicht dazu:**

- Neue Komponenten oder Muster außerhalb des abgenommenen Designs (erst Design ergänzen und abnehmen lassen).
- Bibliothek/Verlauf, Einstellungen, Stimmen-Hörproben.

## Umsetzungsschritte

1. Komponenten-Styles gemäß Design auf Basis von `tokens.css` umsetzen.
2. Screen „Start/Konfiguration“ mit `/api/options` und der Abhängigkeitslogik (Modus, Auto-Mode) umsetzen.
3. Screen „Verarbeitung“ mit Ereignisstrom, Fehler und Abbruch umsetzen.
4. Screen „Ergebnis“ mit Player, Download und Skript-Ansicht umsetzen.
5. Browser-Tests (Playwright für Python) gegen den Server im Fake-Betrieb schreiben.
6. Alle Screens in Hell und Dunkel, Desktop und 375 px, gegen den Entwurf abgleichen und Abweichungen beheben.

## Tests

Alle Tests dieses Tasks werden permanent in `tests/` im Hauptverzeichnis des Projekts abgelegt (siehe `AGENTS.md`).

- Statische Auslieferung: Startseite enthält die Kernelemente (Dateiauswahl, Modus, Auto-Mode, Start).
- Kein fest eingetragener Farb-, Schrift- oder Abstandswert in CSS-Dateien außer `tokens.css` (Test durchsucht die Dateien).
- Browser-Test im Fake-Betrieb: Datei wählen, starten, Fortschritt erscheint, Ergebnis-Screen zeigt Player und Skript, die Audioquelle lädt; Auto-Mode aus zeigt die manuelle Wahl; Podcast-Modus zeigt zwei Stimmenfelder.
- Browser-Test Fehlerfall: nicht unterstützte Datei zeigt die Fehlermeldung.
- Tastatur: Der Ablauf bis zum Start ist ohne Maus bedienbar (Browser-Test).

## Akzeptanzkriterien

Der Task gilt erst als fertig, wenn alle Punkte erfüllt und durch Tests oder einen konkreten Befehl belegt sind:

- `uv run pytest` läuft grün, einschließlich der Browser-Tests im Fake-Betrieb.
- Abgleich mit dem abgenommenen Entwurf für alle drei Screens in Hell und Dunkel, Desktop und 375 px; Ergebnis (Screenshots bzw. Befund) in den Notizen.
- Kontraste und Fokus-Darstellung entsprechen `docs/design.md`.
- Ein Durchlauf im Browser mit Fake-Betrieb endet mit abspielbarem Audio im Player.

## Offene Fragen / Annahmen

- Annahme: Playwright samt Chromium lässt sich lokal installieren. Falls nicht, die Browser-Prüfung über die Browser-Vorschau des Projektleiters durchführen und das in `docs/testing.md` festhalten.

## Notizen zu diesem Task

Taskspezifische Informationen während der Arbeit hier festhalten. Taskübergreifendes gehört in `Roadmap/README.md`.

- **Design-Abgleich (12.12.2026):** `uv run python -m tests.ui_review` erzeugt `output/ui-review/app-<hell|dunkel>-<desktop|mobile>-<n>-<screen>.png` (leere Konfiguration, manuell, Auto-Mode, Fortschritt laufend, Ergebnis, Fortschritt Fehler) und `design-NN-*.png` (alle 18 Rahmen des Entwurfs). Verglichen: Konfiguration hell Desktop, Verarbeitung dunkel Desktop, Ergebnis hell Desktop, Ergebnis dunkel 375 px. Die übrigen Kombinationen wurden erzeugt und nur durchgesehen, die 375-px-Fälle sind zusätzlich per Test auf horizontales Scrollen geprüft. Befund: Aufbau, Raster, Abstände, Farben, Komponenten und Typo-Hierarchie entsprechen dem Entwurf. Verbliebene Abweichungen sind begründet und in `docs/design.md`, Abschnitt „Präzisierungen bei der Umsetzung (Task_11)“, einzeln aufgeführt: Systemschriften statt Webfonts, alle 40 Stimmen, Labels „ersetzt das Preset“ und „Stimme A, Gastgeber / Stimme B, Fachperson“, keine Schrittdauern, keine Dauerprognose in der Zusammenfassung, Begründung schon im Fortschritt, eigener Abbruchzustand, Warnungs-Banner im Ergebnis. Die Wellenform im Fake-Betrieb zeigt den Testton (gleichmäßige Blöcke), das ist kein Darstellungsfehler. Hinweis: In den Entwurfs-Screenshots verdeckt die klebende Navigationsleiste der Doku teils den oberen Rand, das ist ein Artefakt der Elementaufnahme.
- **Kontraste:** Farb-Tokens sind unverändert die geprüften Werte aus `docs/design.md` (Test `test_web.py` vergleicht jeden Token). Neue Farbpaare kamen nicht hinzu, ein eigenes Messen entfiel.
- **Bestehende Tests:** Keine geändert. Die alte Durchstich-Seite hatte keine eigenen Browser-Tests, `tests/test_web.py` läuft unverändert grün.

## Abschluss-Checkliste

Reihenfolge und Details stehen in `AGENTS.md`, Abschnitt "Abschluss- und Archivierungs-Workflow".

- [x] Falls vorhanden: "Research vorab" abgeschlossen und verlinkt (kein Research-Abschnitt)
- [x] Alle Akzeptanzkriterien erfüllt, Tests liegen permanent in `tests/` und laufen grün
- [x] Abschnitt "Erkenntnisse für Folge-Agenten" unten ausgefüllt
- [x] Folge-Tasks und `Roadmap/README.md` geprüft und bei Bedarf angepasst
- [x] Datei ohne `RUN_` nach `Roadmap/Archiv/` verschoben

## Erkenntnisse für Folge-Agenten

Vor der Archivierung vom Agenten auszufüllen. Schreibe so, dass ein Agent, der diesen Task nie gesehen hat, davon bei späteren Tasks profitiert:

- **Umgesetzt (und Abweichungen vom Plan):** Drei Screens in `web/static/index.html` mit den ES-Modulen `app.js`, `config-screen.js`, `progress-screen.js`, `result-screen.js`, `player.js`, `api.js`, `toast.js`, `format.js` und `dom.js`. `app.css` wurde komplett neu geschrieben, `tokens.css` um abgeleitete Komponenten-Maße erweitert (in `docs/design.md` dokumentiert). Dazu kommen Wiederaufnahme nach Neuladen (`?job=` und `sessionStorage`), „Erneut versuchen“ per `upload_id` und eine Toast-Region. Die Google-Fonts-Links der alten Seite sind entfernt, es gelten Systemschriften. Abweichungen vom Entwurf: siehe `docs/design.md`, „Präzisierungen bei der Umsetzung (Task_11)“.
- **Learnings & Stolpersteine:** `container-type` an `.app` macht `.app` zum Containing Block für `position: fixed`, deshalb liegt die Toast-Region als Geschwister im `body`. Ein `data-screen` an `.app` kollidierte mit den Section-Selektoren (Playwright strict mode), der Screen steht darum in `data-view`. Der Upload der Demo-PDF mit Abbildungen dauert im Fake-Betrieb rund 7 s, die Standardwartezeit von Playwright (5 s) reicht nicht. `[hidden]` braucht `display: none !important`, weil Komponentenklassen `display` setzen. Inline-Styles sind verboten (Test), dynamische Werte laufen über `el.style.setProperty("--value", …)`.
- **Wichtige Entscheidungen und ihre Gründe:** Kein Framework und kein Build (Vorgabe). Elemente entstehen über `dom.js` (`h()`), nie per `innerHTML`, weil Buchtitel und Skripttexte aus Dateien stammen. Die Wellenform wird aus dem echten Audio dekodiert (`OfflineAudioContext`), sonst Rückfall auf ein gleichmäßiges Muster. Gesteuert wird über ein unsichtbares Range-Feld (Tastatur und Screenreader). Playwright ohne `pytest-playwright`, damit der Browser session-weit startet und ohne Chromium sauber übersprungen wird. Der Server läuft in-process (uvicorn-Thread), damit ein Gate-Fake Laufzustände deterministisch festhalten kann.
- **Auswirkungen auf Folge-Tasks:** Task_12 startet die Oberfläche mit `uv run book2audio serve` (echter Lauf mit `.env`) und prüft sie im Browser auf `http://127.0.0.1:8000` bzw. dem gewählten Port. Echte Läufe dauern Minuten, die Seite übersteht Neuladen. Die Live-Wellenform zeigt echte Sprache. Wer die Originalschriften will, legt sie lokal ab (siehe `docs/design.md`).
- **Hinweise zu Tests und Befehlen:** `uv run pytest -m browser` (11 Tests, ≈ 40 s), Chromium einmalig über `uv run playwright install chromium`. Design-Abgleich mit `uv run python -m tests.ui_review` (≈ 1–2 min, Ausgabe `output/ui-review/`). Helfer in `tests/browser_support.py` (`LocalServer`, `Gate`, `book_pdf`, `demo_pdf`).
