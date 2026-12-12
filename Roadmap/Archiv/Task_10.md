# Task_10: Web-API: Upload, Jobs und Fortschritt

> ## ⚠️ PFLICHT – BEVOR DU IRGENDETWAS ANDERES TUST
>
> 1. **Lies als Allererstes die Datei `AGENTS.md` im übergeordneten Ordner `Roadmap/`** (von hier: `../AGENTS.md`) und befolge sie strikt.
> 2. **Deine allererste Aktion** ist, diese Datei in `RUN_Task_10.md` umzubenennen, um den Task als laufend zu markieren. Das passiert **noch bevor irgendein Code geschrieben** wird.

## Ziel

Die gesamte Pipeline ist über eine lokale HTTP-API bedienbar: Datei hochladen, Optionen wählen, Fortschritt verfolgen, Audio und Skript abrufen. Das ist die Grundlage der Web-Oberfläche.

## Kontext & Abhängigkeiten

- **Voraussetzung:** Task_09 ist archiviert (Pipeline mit Hörbuch- und Podcast-Zweig).
- **Relevantes Vorwissen:** FastAPI-App aus Task_02, `convert` mit Fortschrittsmeldungen aus Task_07, Kataloge aus Task_07/08.
- **Hinweis aus Task_02:** `create_app()` in `src/book2audio/web/app.py` registriert API-Routen unter `/api` vor dem StaticFiles-Mount auf `/` (Reihenfolge beibehalten). Fake-Betrieb gibt es bereits für den LLM-Client: `BOOK2AUDIO_FAKE_LLM=1` → `build_llm_client` liefert `FakeLLMClient` (erzeugt Testton-WAV). `book2audio serve --port N` bindet fest an 127.0.0.1.
- **Hinweis aus Task_03:** Hochgeladene Dateien nur über `load_book` einlesen (einziger Weg mit Kostenbremse); nie ein hochgeladenes oder fremdes `book.json` als Eingabe akzeptieren. Für die Anzeige liefert `Book` `body_chars`, `total_chars`, `truncated`; Einlesefehler sind `ExtractionError`-Unterklassen mit deutscher Meldung (`UnsupportedFormatError`, `CorruptFileError`, `EncryptedFileError`, `NoTextError`, `SourceNotFoundError`).
- **Hinweis aus Task_04:** `load_book` liest PDF, EPUB und MOBI (Endungen `.pdf`, `.epub`, `.mobi`; maßgeblich ist die Signatur, eine `.azw`-Datei mit MOBI-Signatur wird also ebenfalls gelesen) und überspringt die Titelei selbst; zusätzliche Felder im `Book`: `main_text_start`, `front_matter_skipped`, `front_matter_chars`. MOBI-Entpacken nutzt ein System-Temp-Verzeichnis, das vor der Rückkehr gelöscht wird – nichts im Projekt- oder Upload-Ordner.
- **Hinweis aus Task_05:** Im Fake-Betrieb (`BOOK2AUDIO_FAKE_LLM=1`) hat `FakeLLMClient` **keine** Standardantworten für strukturierte Aufrufe: `analyze_book` bzw. `write_audiobook_script` werfen dort `LookupError`. Für den Fake-Betrieb der Web-API (und Task_11) Standardantworten für `BookProfile` und `rewrite.ScriptDraft` bereitstellen – das Skript muss jede Text-Block-ID des Buchs abdecken, mit einer `announcement` beginnen und innerhalb 75–130 % der Quelllänge liegen (z. B. Fake, der die Blöcke 1:1 als Segmente übernimmt). `GET /api/jobs/{id}/script` kann `script.json` (`Script`) ausliefern; `profile.json` enthält das Buchprofil.
- **Hinweis aus Task_06:** Der Job-Ablauf hat eine zusätzliche Stufe „Abbildungen“ (zwischen Analyse und Hörbuchfassung; ≈ 10–15 s pro Abbildung mit Hydrogen) und schreibt `figures.json` (`models.FigureReport`: `notes`, `images_sent`, `max_visuals`, `skipped_block_ids`) – als Ergebnis ausliefern. Für den Fake-Betrieb braucht der `FakeLLMClient` zusätzlich eine Standardantwort für `figures.FigureAnalysis` (nur bei Büchern mit Abbildungen nötig), und das Fake-Skript muss für jede relevante Abbildung/Tabelle ein Segment `figure`/`table` mit genau dieser Block-ID enthalten. Längenregel: Ziel 130 %, Toleranz bis 175 % mit Warnung.

- **Hinweis aus Task_07:** Job-Ausführung = `pipeline.convert(upload_path, ConvertOptions(voice=…, style=…, output_format=…, output_dir=data/jobs/<id>/), on_progress, client=build_llm_client(settings), cancel=threading.Event())`. Fortschritt: `ProgressEvent` (`step` aus `StepId` = `extract|analyze|figures|script|speech|export`, `label`, `index`/`total` (6), `status` `running|done`, `percent` 0–100 monoton, `detail` deutsch, z. B. „Teil 3 von 7“) – direkt als SSE-Daten nutzbar (`event.model_dump_json()`). Abbrechen (`DELETE`): Event setzen; `convert` wirft `book2audio.cancel.CancelledError` vor dem nächsten Schritt bzw. TTS-Aufruf (laufende TTS-Aufrufe, höchstens 2, laufen noch zu Ende). Fehler: `ConversionError` mit `.step` und deutscher Meldung; ungültige Stimme/Stil → `voices.VoiceCatalogError` (vor jeder Arbeit, als 422 melden). Ergebnis: Rückgabewert bzw. `result.json` (`models.ConversionResult`: Titel, Autor, Modus, Stimme/Name, Stil-ID/Bezeichnung/Anweisung, Format, `audio_file`, `duration_s`, Zeichen, Dateien mit Größe, Warnungen). `GET /api/options` kann `voices.catalog()` (Stimmen, Presets, Standardwerte, `max_style_chars`) übernehmen, dazu `pipeline.STEPS` für die Schrittliste. Fake-Betrieb: der Testton des `FakeLLMClient` ist jetzt ohne Obergrenze ≈ 0,06 s je Zeichen lang und besteht die Plausibilitätsprüfung; es fehlen weiterhin nur die strukturierten Standardantworten.
- **Hinweis aus Task_08:** `ConvertOptions` hat jetzt `auto: bool = True`, `voice: str | None = None`, `style: str | None = None` – ohne Angaben wählt der Auto-Mode beide Teile im Schritt `analyze` (keine neue Schritt-ID; zusätzliches `running`-Ereignis mit Detail „Stimme und Stil werden gewählt“; `done`-Detail „<Gattung> · Stimme <Name>, Stil <Bezeichnung>“). Eine einzelne Angabe legt nur ihren Teil fest; `auto=False` nimmt für Fehlendes `config.DEFAULT_VOICE`/`DEFAULT_STYLE` (Kore/warm-erzählend, Vorauswahl des Designs); `style=""` = ausdrücklich kein Stil. Die Oberfläche sollte im Auto-Mode also **keine** Stimme/keinen Stil mitsenden (sonst gelten sie als manuell). Ergebnis „So wurde vertont“: `ConversionResult.auto`, `choice_source` (`gemini`/`rules`/`manual`), `choice_reason` (deutsch, 1–2 Sätze), `manual` (`["voice", "style"]`-Teilmenge) sowie `voice_choice.json` (`models.VoiceChoice`, schon nach der Analyse vorhanden – kann im Job-Status früh angezeigt werden). Die Auswahl scheitert nie (Rückfallregel, dann Warnung in `result.json`); im Fake-Betrieb fällt sie ohne Standardantwort für `voice_choice.VoiceChoiceAnswer` automatisch auf die Regel zurück. `voices.catalog()` ist unverändert (Standardwerte = Vorauswahl des manuellen Modus); dass Auto der Standard ist, muss `/api/options` selbst mitteilen. `ConversionMode.PODCAST` wird bis Task_09 von `ConvertOptions` abgelehnt.
- **Hinweis aus Task_09:** Podcast ist fertig und über dieselbe Funktion erreichbar: `ConvertOptions(mode="podcast", voice=<Stimme A | None>, second_voice=<Stimme B | None>, style=…, auto=…)`. Die API muss also Modus (`audiobook`/`podcast`) und eine zweite Stimme annehmen; `second_voice` ohne `mode="podcast"` lehnt `ConvertOptions` per `ValidationError` ab (→ 422 mit der deutschen Meldung „Eine zweite Stimme (Stimme B) gibt es nur im Podcast-Modus …“), zwei gleiche Stimmen wirft `convert` vor jeder Arbeit als `VoiceCatalogError` (→ 422). Ergebnis im Podcast: Audiodatei `podcast.mp3|wav` (Name steht in `result.audio_file`, nicht fest annehmen), Skript `podcast_script.json`/`.md` (`ResultFile.kind` `podcast_script`/`podcast_script_md` statt `script`/`script_md`), `result.json` additiv `second_voice`, `second_voice_name`, `speakers` (Liste `role` `host|expert`, `role_label` Gastgeber/Fachperson, `name`, `voice`, `voice_name`), `per_turn_fallback`; `segments` = Anzahl Sprecherrunden. Die sechs Schritt-IDs bleiben, Details lauten im Podcast „Stimmen A und B, Stil …“ bzw. „<n> Runden, <Zeichen> Zeichen“. `/api/options` kann für den Podcast den ganzen Katalog anbieten (Voice-Library-Stimmen funktionieren im Mehrsprecher-Modus, live bestätigt). Fake-Betrieb: für `podcast.PodcastDraft` gibt es wie für `ScriptDraft` noch **keine** Standardantwort – die Fake-Standardantworten für Task_10 müssen auch den Dialog abdecken (Dialog aus den Block-IDs des Buchs bauen, mindestens 6 Runden, Begrüßung mit Titel und Autor, Muster: `tests/test_pipeline_podcast.py::dialogue_for`). `FakeLLMClient.synthesize_dialogue` existiert und liefert einen Testton.

## Umfang

**Gehört dazu:**

- `GET /api/options`: Stimmenkatalog, Stil-Presets, Modi, Formate und `max_source_chars`.
- `POST /api/jobs` (multipart): Datei plus Optionen (Modus, Auto, Stimme, Stil, Stimme A/B, Format); liefert die Job-ID.
- `GET /api/jobs/{id}`: Status (wartet, läuft, fertig, Fehler, abgebrochen), aktueller Schritt, Fortschritt, Fehlermeldung, Ergebnis (Titel, Autor, Dauer, gewählte Stimme/Stil samt Begründung).
- `GET /api/jobs/{id}/events`: Fortschritt als Server-Sent Events.
- `GET /api/jobs/{id}/audio` (mit Range-Unterstützung) und `GET /api/jobs/{id}/script`.
- `DELETE /api/jobs/{id}`: abbrechen und aufräumen.
- Jobs laufen im selben Prozess im Hintergrund, höchstens einer gleichzeitig; Arbeitsordner `data/jobs/<id>/`.
- Prüfung des Uploads (Dateityp über Endung und Signatur, Größenlimit) mit verständlichen deutschen Fehlermeldungen.
- Umschaltbarer Fake-Betrieb (Umgebungsvariable), in dem die Pipeline ohne Gemini-Aufrufe ein kurzes Test-Audio liefert – für Oberflächentests ohne Kosten.

**Gehört nicht dazu:**

- Oberfläche (Task_11).
- Benutzerkonten, Mehrbenutzerbetrieb, dauerhafte Job-Historie, Betrieb außerhalb von localhost.

## Umsetzungsschritte

1. Job-Verwaltung testgetrieben umsetzen (Zustände, Fortschritt, Abbruch, Fehler).
2. Endpunkte `options` und `jobs` (anlegen, Status) umsetzen.
3. Ereignisstrom, Audio- und Skript-Abruf umsetzen.
4. Upload-Prüfung und Fehlermeldungen umsetzen.
5. Fake-Betrieb umsetzen und die API-Übersicht in `docs/architecture.md` ergänzen.

## Tests

Alle Tests dieses Tasks werden permanent in `tests/` im Hauptverzeichnis des Projekts abgelegt (siehe `AGENTS.md`).

- Mit Fake-Pipeline: Upload einer PDF führt bis „fertig“; Audio hat den richtigen Content-Type; ein Range-Abruf liefert 206.
- Fehlerfälle: falscher Dateityp (415), zu große Datei (413), unbekannte Stimme (422), unbekannter Job (404), Fehler in der Pipeline ergibt Status „Fehler“ mit Meldung.
- Ereignisstrom liefert die Schritte in der richtigen Reihenfolge und endet mit dem Abschlussereignis.
- Abbruch eines laufenden Jobs setzt den Status und räumt den Arbeitsordner auf.
- `/api/options` enthält `max_source_chars == 2500`.

## Akzeptanzkriterien

Der Task gilt erst als fertig, wenn alle Punkte erfüllt und durch Tests oder einen konkreten Befehl belegt sind:

- `uv run pytest` läuft grün.
- Bei laufendem Server im Fake-Betrieb lässt sich per `curl` eine Datei hochladen, der Status abfragen und das Audio herunterladen (Befehle in den Notizen).
- Der Server bindet standardmäßig nur an 127.0.0.1.

## Offene Fragen / Annahmen

Keine.

## Notizen zu diesem Task

Taskspezifische Informationen während der Arbeit hier festhalten. Taskübergreifendes gehört in `Roadmap/README.md`.

- **curl-Rauchtest im Fake-Betrieb (12.12.2026, selbst ausgeführt):** Server `BOOK2AUDIO_FAKE_LLM=1 BOOK2AUDIO_DATA_DIR=<Scratch-Ordner>/data uv run book2audio serve --port 8766`, Test-PDF aus `tests.pdf_factory.build_text_pdf`. Befehle und Ergebnis:
  - `curl -s http://127.0.0.1:8766/api/options` → `max_source_chars` 2500, Modi, Formate, Katalog.
  - `curl -s -F "file=@waerme.pdf" -F "mode=audiobook" http://127.0.0.1:8766/api/jobs` → 201, `status` `queued`.
  - `curl -s http://127.0.0.1:8766/api/jobs/<id>` (nach ≈ 3 s) → `done`, `percent` 100, `duration_s` 42,58, Stimme Kore.
  - `curl -N http://127.0.0.1:8766/api/jobs/<id>/events` → `event: status` + `event: end` (später Client).
  - `curl -o audio.mp3 "http://127.0.0.1:8766/api/jobs/<id>/audio?download=1"` → 200, `audio/mpeg`, `accept-ranges: bytes`, `attachment; filename="waerme.mp3"`, 341.223 Bytes; mit `-H "Range: bytes=0-99"` → 206.
  - `curl -X DELETE http://127.0.0.1:8766/api/jobs/<id>` → 204.
  - `Get-NetTCPConnection -LocalPort 8766 -State Listen` → `LocalAddress 127.0.0.1` (nur Loopback). Server danach beendet.
- Keine Live-Aufrufe gegen Gemini in diesem Task.

## Abschluss-Checkliste

Reihenfolge und Details stehen in `AGENTS.md`, Abschnitt "Abschluss- und Archivierungs-Workflow".

- [x] Falls vorhanden: "Research vorab" abgeschlossen und verlinkt (kein Research-Abschnitt)
- [x] Alle Akzeptanzkriterien erfüllt, Tests liegen permanent in `tests/` und laufen grün
- [x] Abschnitt "Erkenntnisse für Folge-Agenten" unten ausgefüllt
- [x] Folge-Tasks und `Roadmap/README.md` geprüft und bei Bedarf angepasst
- [x] Datei ohne `RUN_` nach `Roadmap/Archiv/` verschoben

## Erkenntnisse für Folge-Agenten

- **Umgesetzt (und Abweichungen vom Plan):** `web/uploads.py` (`UploadStore`: Endung + Signatur + 50 MB, bereinigter Name, `uuid4().hex`-Ordner, Vorab-Prüfung mit `load_book` → `BookSummary`), `web/jobs.py` (`JobManager`: ein Worker-Thread, Zustände `queued/running/done/failed/cancelled` mit deutschen Labels, `steps` je Schritt, Abbruch, Schlüssel-Maskierung, SSE-Nachrichtenliste), `web/api.py` (alle Endpunkte, `parse_options`, Fehlerformat `{"detail", "code"}`), `web/app.py` (`create_app(settings=None, *, llm_factory, max_upload_bytes)`, Lifespan, Content-Length-Bremse), `pipeline.check_options`, `config.MAX_UPLOAD_BYTES`, `llm/fake_defaults.py` + `FakeLLMClient(default_answers=True)`, Abhängigkeit `python-multipart`. Referenz: `docs/api.md`. **Abweichungen/Ergänzungen:** zusätzlich `POST/GET/DELETE /api/uploads` (der Konfigurations-Screen zeigt Titel und „Verarbeitet werden 2.500 von N Zeichen“ schon vor dem Start; „Erneut versuchen“ startet per `upload_id` ohne neuen Upload); `POST /api/jobs` nimmt `file` **oder** `upload_id`. `.azw` wird zusätzlich angenommen (Signaturprüfung). `DELETE` auf einen fertigen Job löscht ihn (204), auf einen laufenden bricht ab (202). Job-Ansicht enthält schon `book` und (nach der Analyse) `voice_choice`.
- **Learnings & Stolpersteine:** (1) Unter Windows hält eine PyMuPDF-Ausnahme über ihren Traceback die Datei offen – `rmtree` scheitert still. Lösung in `uploads._inspect`: Fehlermeldung zurückgeben statt Ausnahme verketten, dann löschen (`remove_tree` mit `gc.collect()`-Zweitversuch). (2) Beim Abbruch den Ordner **vor** dem Melden des Endzustands löschen, sonst sieht ein wartender Client `cancelled` mit noch vorhandenem Ordner. (3) Starlette 1.10 `FileResponse` kann Range (206) und `content_disposition_type` von Haus aus. (4) Die Fake-Standardantworten müssen den Quelltext bereinigen (Klammern, URLs, Markdown-Zeichen), sonst lehnt die Skriptprüfung ab; Podcast-Überschriften werden an die nächste Gastgeber-Frage gehängt, damit nie drei Runden desselben Sprechers folgen. (5) Unkonfigurierter Fake muss weiter `LookupError` werfen (bestehende Tests der Rückfallregel) – deshalb Standardantworten nur per Schalter.
- **Wichtige Entscheidungen und ihre Gründe:** Formularfelder werden selbst gelesen (`request.form()`), damit jede Fehlermeldung deutsch ist und nur bekannte Felder ankommen (kein Feld für Zeichengrenze oder Ausgabeordner). Leere Felder = `None` (Auto-Mode); die API erfindet keine Standardwerte. Optionen werden vor dem Einreihen geprüft (422 statt späterem `failed`). SSE als asynchroner Poll-Generator (0,1 s) statt Thread je Verbindung; jede Status-Nachricht trägt die vollständige Job-Ansicht, damit späte Clients sofort alles haben. Jobs nur im Speicher; Altordner (nur ID-förmige Namen) werden beim Start gelöscht – sicher auch bei falsch gesetztem `BOOK2AUDIO_DATA_DIR`. Unerwartete Fehler: allgemeine Meldung, Protokoll ohne Traceback (Vorgabe), API-Schlüssel überall maskiert.
- **Auswirkungen auf Folge-Tasks:** Task_11 (genaue Endpunkte, Felder, SSE-Format, Fake-Start, Ablauf Upload → Job → SSE → Ergebnis) und Task_12 (Web-Durchlauf mit echter API, Datenordner, Prüfpunkte) ergänzt; `Roadmap/README.md` aktualisiert.
- **Hinweise zu Tests und Befehlen:** `uv run pytest tests/test_web_api.py tests/test_web_jobs.py tests/test_web_uploads.py tests/test_fake_defaults.py` (≈ 15 s). Fake-Server: `BOOK2AUDIO_FAKE_LLM=1 uv run book2audio serve --port 8765`; curl-Beispiele in `docs/api.md` und oben in den Notizen. Blockierende Tests: `tests.test_web_jobs.BlockingFake` (`started`/`release`). App in Tests immer mit eigener `data_dir` und im `with TestClient(...)`-Block.
