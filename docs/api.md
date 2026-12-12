# Web-API (Referenz)

Lokale HTTP-API unter `/api`, seit Task_10. Start: `uv run book2audio serve [--port 8000]` (bindet fest an `127.0.0.1`). Interaktive Übersicht: `/api/docs`. Code: `src/book2audio/web/` (`app.py`, `api.py`, `jobs.py`, `uploads.py`).

## Allgemeines

- **Fehlerformat:** immer JSON `{"detail": "<deutsche Meldung>", "code": "<id>"}`. Die Oberfläche übersetzt auf Englisch anhand von `code` (seit Task_13); der `code` ist deshalb stabil zu halten. Nie ein Stacktrace, nie der API-Schlüssel (wird in gespeicherten Meldungen und im Protokoll durch `***` ersetzt).
- **IDs:** Upload- und Job-IDs sind 32 Hex-Zeichen (`uuid4().hex`). Alles andere ergibt 404.
- **Umfang:** Standardmäßig wird das ganze Buch verarbeitet (seit Task_14). Das optionale Formularfeld `max_chars` (ganze Zahl ≥ 1, leer = ganzes Buch) begrenzt einen Lauf auf die ersten N Zeichen Fließtext; ohne Feld gilt `BOOK2AUDIO_MAX_CHARS` des Servers, falls gesetzt. Ungültige Werte → 422 („Ungültige Zeichengrenze …“). Unbekannte Formularfelder werden ignoriert.
- **Daten:** Uploads unter `<BOOK2AUDIO_DATA_DIR>/uploads/<id>/`, Jobs unter `<BOOK2AUDIO_DATA_DIR>/jobs/<id>/` (Standard `data/`, von Git ignoriert). Nur im Speicher verwaltet; beim Serverstart werden Ordner früherer Läufe (nur ID-förmige Namen) gelöscht.
- **Fake-Betrieb:** `BOOK2AUDIO_FAKE_LLM=1` → keine Gemini-Aufrufe, plausible Standardantworten und Testton, kompletter Lauf in beiden Modi in wenigen Sekunden.

| Code | HTTP | Bedeutung |
|---|---|---|
| `missing_file` | 400 | Kein Feld `file` (bzw. weder `file` noch `upload_id`). |
| `invalid_upload` | 400 | Datei leer. |
| `not_found` | 404 | Upload, Job, Audio oder Skript unbekannt. |
| `in_use` | 409 | Upload wird von einem laufenden/wartenden Job gelesen (beim Löschen). |
| `not_ready` | 409 | Audio/Skript abgerufen, bevor der Job `done` ist. |
| `too_large` | 413 | Datei größer als 50 MB (`MAX_UPLOAD_BYTES`); auch schon per `Content-Length` vor dem Einlesen. |
| `unsupported_type` | 415 | Endung nicht `.pdf/.epub/.mobi/.azw` oder Inhalt passt nicht zur Endung (Signatur). |
| `unreadable_book` | 422 | `load_book` scheitert (beschädigt, DRM, kein Text) – Meldung der `ExtractionError`. |
| `invalid_options` | 422 | Ungültiger Modus/Format/Auto-Wert, unbekannte Stimme, Stil > 200 Zeichen, `second_voice` ohne Podcast, zwei gleiche Stimmen. |
| `invalid_format` | 422 | `script?format=` weder `json` noch `md`. |

## Endpunkte

| Methode | Pfad | Zweck |
|---|---|---|
| GET | `/api/health` | `{"status": "ok"}` |
| GET | `/api/options` | Kataloge, Limits, Standardwerte |
| POST | `/api/uploads` | Buch hochladen und prüfen (multipart `file`) → 201 |
| GET | `/api/uploads/{upload_id}` | Upload-Daten erneut abrufen |
| DELETE | `/api/uploads/{upload_id}` | Upload löschen → 204 |
| POST | `/api/jobs` | Job starten (multipart: `file` **oder** `upload_id` + Optionen) → 201 |
| GET | `/api/jobs/{job_id}` | Jobstatus (Job-Ansicht, siehe unten) |
| GET | `/api/jobs/{job_id}/events` | Fortschritt als Server-Sent Events |
| GET | `/api/jobs/{job_id}/audio` | Audiodatei (`inline`, HTTP-Range → 206); `?download=1` → `attachment` |
| GET | `/api/jobs/{job_id}/script` | Skript als JSON; `?format=md` → Markdown |
| DELETE | `/api/jobs/{job_id}` | Laufend: abbrechen (202, wartend: 200 sofort `cancelled`), fertig: Job und Ordner löschen (204) |

### `GET /api/options`

`max_upload_bytes`, `accepted_extensions`, `modes` (`[{id: audiobook, label: Hörbuch}, {id: podcast, label: Podcast}]`), `default_mode`, `formats` (mp3/wav), `default_format`, `auto` (`{default: true, description}` – **Auto-Mode ist der Standard**), `voices` (Katalog: `id`, `name`, `gender`, `pitch`, `persona`, `description`, `language`, `source`, `recommended` – Liste der Modi `audiobook`/`podcast`, in denen die Oberfläche die Stimme vor „Alle Stimmen anzeigen“ zeigt, sonst leer; seit Task_12), `styles` (`id`, `label`, `description`, `instruction`), `manual_defaults` (`{voice: Kore, style: warm-erzählend}` = Vorauswahl, wenn der Nutzer den Auto-Mode ausschaltet), `max_style_chars` (200), `steps` (`id`, `label`, `weight`), `segment_labels`, `figure_category_labels`, `role_labels` (host → Gastgeber, expert → Fachperson), `fake_mode`.

### `POST /api/uploads`

Multipart-Feld `file`. Antwort (201):

```json
{"upload_id": "…", "file_name": "Mein-Buch.pdf", "format": "pdf", "format_label": "PDF",
 "bytes": 123456, "created_at": "…",
 "book": {"title": "…", "author": "…", "language": "de", "source_format": "pdf",
          "total_chars": 99815, "body_chars": 97120, "truncated": false,
          "main_text_start": "Vorwort", "front_matter_skipped": true, "front_matter_chars": 2532,
          "figures": 0}}
```

`book.body_chars` ist der Fließtext ohne Titelei (das, was ohne `max_chars` verarbeitet wird), `book.total_chars` der ganze Text. Der Dateiname wird bereinigt (nur Name ohne Verzeichnis, harmlose Zeichen, ≤ 80 Zeichen) und nie als Pfad verwendet.

### `POST /api/jobs`

Multipart- oder URL-codiertes Formular:

| Feld | Werte | Fehlt / leer |
|---|---|---|
| `file` oder `upload_id` | Datei bzw. ID aus `/api/uploads` („Erneut versuchen“ ohne neuen Upload) | 400 |
| `mode` | `audiobook` \| `podcast` | `audiobook` |
| `auto` | `true`/`false` (auch `1/0`, `on/off`, `ja/nein`) | `true` |
| `voice` | Stimmen-ID (Podcast: Stimme A = Gastgeber) | `None` → Auto-Mode |
| `second_voice` | nur Podcast: Stimme B = Fachperson | `None` → Auto-Mode |
| `style` | Preset-ID oder freier Text ≤ 200 Zeichen | `None` → Auto-Mode |
| `output_format` (Alias `format`) | `mp3` \| `wav` | `mp3` |

Die API setzt **keine eigenen Standardwerte**: Fehlendes wird als `None` an `ConvertOptions` gereicht (Auto-Mode wählt; mit `auto=false` gelten die Design-Vorauswahlen). Optionen werden vor dem Einreihen geprüft (`pipeline.check_options`) → 422. Antwort 201 = Job-Ansicht.

### Job-Ansicht (`GET /api/jobs/{id}`, SSE-Daten von `status`/`end`)

| Feld | Inhalt |
|---|---|
| `id`, `upload_id`, `file_name` | |
| `status`, `status_label` | `queued` wartet · `running` läuft · `done` fertig · `failed` Fehler · `cancelled` abgebrochen |
| `options` | `mode`, `auto`, `voice`, `second_voice`, `style`, `output_format` |
| `created_at`, `started_at`, `finished_at`, `elapsed_s` | |
| `cancel_requested` | Abbruch angefordert (laufende TTS-Anfragen, höchstens 2, laufen zu Ende) |
| `step`, `percent`, `progress` | aktueller Schritt, Gesamtfortschritt 0–100, letztes `ProgressEvent` |
| `steps` | je Schritt `id`, `label`, `index`, `status` (`waiting`/`running`/`done`/`error`), `detail`, `seconds` |
| `book` | wie beim Upload |
| `voice_choice` | `voice_choice.json` (`models.VoiceChoice`), sobald die Analyse fertig ist |
| `error` | `{step, step_label, message}` bei `failed` |
| `result` | `result.json` (`models.ConversionResult`: `title`, `author`, `mode`, `voice`/`voice_name`, `second_voice`/`second_voice_name`, `speakers`, `style`/`style_label`/`style_instruction`, `auto`, `choice_source`, `choice_reason`, `manual`, `output_format`, `audio_file`, `duration_s`, `processed_chars`, `total_chars`, `script_chars`, `segments`, `files` mit `bytes`, `warnings`, `step_seconds`, …) bei `done` |
| `status_url`, `events_url` | immer |
| `audio_url`, `download_url`, `script_url` | nur bei `done` |

Jobs laufen in einem Hintergrund-Thread nacheinander (höchstens einer gleichzeitig). Fehler im Lauf → `failed` mit der deutschen Meldung der Stufe (`ConversionError`); unerwartete Fehler → allgemeine Meldung „Unerwarteter Fehler bei der Umwandlung …“. Ein abgebrochener Job verliert seinen Ordner; ein fehlgeschlagener behält ihn (fertige Schritte bleiben).

### `GET /api/jobs/{id}/events` (Server-Sent Events)

`text/event-stream`, jede Nachricht `event: <name>`, `id: <laufende Nummer>`, `data: <JSON in einer Zeile>`:

1. `status` – **sofort beim Verbinden** die vollständige Job-Ansicht (Wiederaufnahme für spät verbundene Clients; enthält `steps`).
2. `progress` – je Fortschrittsereignis das `ProgressEvent`: `{"step": "speech", "label": "Vertonung", "index": 5, "total": 6, "status": "running", "percent": 63.4, "detail": "Teil 3 von 7"}`; zwischendurch weitere `status`-Nachrichten bei Zustandswechseln (wartet → läuft, Abbruch angefordert, Ende) und seit Task_12 direkt nach dem Ende des Schritts `analyze` (dann enthält die Ansicht `voice_choice` samt Begründung, sodass die Fortschrittskarte sie noch während des Laufs zeigt).
3. `end` – abschließende Job-Ansicht (`done`/`failed`/`cancelled`), danach schließt der Server den Strom. Der Client sollte dann `EventSource.close()` aufrufen (sonst verbindet der Browser neu und bekommt sofort `status` + `end`).

Ohne Ereignisse sendet der Server alle 15 s einen Kommentar `: ping`.

### `GET /api/jobs/{id}/audio`

`audio/mpeg` bzw. `audio/wav`, `Accept-Ranges: bytes`, `Range: bytes=0-99` → 206 mit `Content-Range`. Dateiname im `Content-Disposition`: `<Upload-Name>.mp3` bzw. `<Upload-Name>-podcast.mp3`.

### `GET /api/jobs/{id}/script`

`{"mode": "audiobook"|"podcast", "kind": "script"|"podcast_script", "script": <script.json bzw. podcast_script.json>, "figures": <figures.json oder null>}`. Hörbuch: `script.segments[]` (`kind`, `text`, `source_block_ids`); Podcast: `script.speakers`, `script.turns[]` (`speaker`, `text`, `style`, `source_block_ids`). `?format=md` liefert `script.md` bzw. `podcast_script.md` als `text/markdown`.

## Beispiel mit curl (Fake-Betrieb)

```bash
BOOK2AUDIO_FAKE_LLM=1 uv run book2audio serve --port 8766      # zweites Terminal
curl -s http://127.0.0.1:8766/api/options
curl -s -F "file=@buch.pdf" -F "mode=audiobook" http://127.0.0.1:8766/api/jobs   # → {"id": …}
curl -s http://127.0.0.1:8766/api/jobs/<id>                    # status, percent, result
curl -N http://127.0.0.1:8766/api/jobs/<id>/events             # SSE
curl -o hoerbuch.mp3 "http://127.0.0.1:8766/api/jobs/<id>/audio?download=1"
curl -X DELETE http://127.0.0.1:8766/api/jobs/<id>
```

---
Pflege: Bei Änderungen an Endpunkten, Feldern, Fehlercodes oder SSE-Ereignissen diese Datei sofort aktualisieren.
