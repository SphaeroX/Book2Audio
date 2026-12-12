# Task_07: Vertonung: Stimmen, Stile und Audio-Export (ein Sprecher)

> ## ⚠️ PFLICHT – BEVOR DU IRGENDETWAS ANDERES TUST
>
> 1. **Lies als Allererstes die Datei `AGENTS.md` im übergeordneten Ordner `Roadmap/`** (von hier: `../AGENTS.md`) und befolge sie strikt.
> 2. **Deine allererste Aktion** ist, diese Datei in `RUN_Task_07.md` umzubenennen, um den Task als laufend zu markieren. Das passiert **noch bevor irgendein Code geschrieben** wird.

## Ziel

Aus dem Hörbuchskript wird eine abspielbare Audiodatei. Stimme und Stil sind manuell einstellbar, und `book2audio convert <Datei>` läuft erstmals Ende zu Ende vom E-Book bis zur MP3.

## Kontext & Abhängigkeiten

- **Voraussetzung:** Task_06 ist archiviert (vollständiges Skript inklusive Abbildungs-Erklärungen).
- **Relevantes Vorwissen:** `docs/research/gemini-api.md`: TTS-Modelle, Aufrufform, 30 Stimmen mit Eigenschaften, Stil über `speech_metadata.style`, Input-Limit 8.192 Token, WAV-Antwort mit 44-Byte-Header, Fallstricke. Auf dem Rechner ist kein System-ffmpeg installiert.
- **Hinweis aus Task_02:** `synthesize_speech(text, voice=, style=)` gibt bereits ein geprüftes WAV zurück; leere/ungültige Audio-Antworten werden wiederholt, danach fällt der Wrapper automatisch auf `MODEL_TTS_FALLBACK` zurück (nur ohne explizites `model`). Noch nicht enthalten: Plausibilitätsprüfung der Dauer und Stimmenvalidierung. Die API bietet laut SDK-Typen `response_format={"type": "audio", "mime_type": "audio/mp3"}` – nicht live geprüft, mögliche MP3-Quelle ohne ffmpeg (beim Zusammenfügen aber WAV einfacher). `audio.py` hat `read_wav_info`, `save_wav`, `require_expected_format`, `generate_tone_wav`.
- **Hinweis aus Task_03:** Einlesen in der Pipeline über `load_book(path, output_dir)` + `book.save(output_dir / "book.json")`; Ausgabeordner-Konvention wie bei `inspect` (`cli._default_output_dir`: `output/<Dateiname, Nicht-Wortzeichen → "-">`, für `ebook.pdf` also `output/ebook/`) – bei Bedarf in ein gemeinsames Modul verschieben. Fehler des Einlesens sind `ExtractionError` (deutsche Meldungen).
- **Hinweis aus Task_05:** Eingang ist `Script` (`output/<buch>/script.json`, `book2audio.models.Script`): `segments` in Lesereihenfolge mit `id` (`s001` …), `kind` (`announcement` zuerst, dann `transition`/`narration`, ab Task_06 `figure`/`table`), `text` (reiner Sprechtext), `source_block_ids`; `full_text()` verbindet mit `"\n\n"`, `script_chars` ≤ `max_chars` (130 % der Quelle, beim Beispielbuch ≈ 2.500 von höchstens 3.143 Zeichen). **Pausen zwischen Segmenten setzt die Vertonung selbst** (kurze Stille, nach Ansage/Überleitung etwas länger): Segmente beginnen und enden nie mit einem Pausen-Tag (lokal entfernt), innerhalb eines Segments kommen höchstens sparsam `<short pause>`/`<long pause>` vor. Ein Segment entspricht meist einem Absatz (beim Beispiel ≤ ~750 Zeichen) und ist damit eine natürliche Chunk-Grenze. Pipeline-Bausteine: `analyze_book(book, client=)` → `profile.json`, `write_audiobook_script(book, profile, figure_notes, client=)` → `script.json`/`script.md` (Vorbild: `cli.script`, das alte Ergebnisdateien vorher löscht). Fehlerklassen `AnalysisError`, `ScriptError`/`ScriptTooLongError` (deutsche Meldungen).
- **Hinweis aus Task_06:** Pipeline-Reihenfolge wie in `cli.script`: `analyze_book` → `interpret_figures(book, profile, client=, output_dir=)` → `build_figure_report(book, notes).save(output_dir / "figures.json")` → `write_audiobook_script(book, profile, script_notes(notes), client=)`; Fehlerklasse der Abbildungsstufe `FigureError`. `figure`/`table`-Segmente sind normale Sprechtexte (meist 500–900 Zeichen) und eigene Chunks; vor und nach ihnen passt eine etwas längere Pause. **Längenregel neu:** `max_chars` (130 %) ist nur noch der Zielwert; Skripte bis `HARD_SCRIPT_RATIO` 175 % werden mit Warnung in `Script.warnings` akzeptiert – die Vertonung muss also mit bis zu 175 % der Quelle (Fließtext + Erklärungen) rechnen. Beim Demo-Dokument (`uv run python -m tests.make_demo_pdf` → `output/demo/sachbuch-demo.pdf`) hat das Skript ≈ 2.640 Zeichen.

## Umfang

**Gehört dazu:**

- `voices.py`: Katalog der Stimmen (Name, Geschlecht, Tonhöhe, Persona, Kurzbeschreibung) und Stil-Presets (z. B. sachlich-klar, warm-erzählend, lebendig, dramatisch, ruhig, didaktisch) mit je einer kurzen Stilanweisung; zusätzlich freier Stiltext.
- `tts.py`: Aufteilen des Skripts an Absatz- und Satzgrenzen (Zielgröße konfigurierbar, sicher unter dem Token-Limit); jeder Teil mit derselben Stimme und demselben kurzen Stil; Prüfung jeder Antwort (Audio vorhanden, Dauer plausibel zur Textlänge); Wiederholung und Ausweichen auf das Fallback-Modell; begrenzte Parallelität.
- `audio.py`: Teile zu einem WAV zusammenfügen (Header je Teil entfernen), kurze Stille zwischen Segmenten, Export als MP3 (Standard) und WAV, Titel/Autor als Metadaten.
- `pipeline.py`: `convert(path, options, on_progress)` mit den Schritten Einlesen, Analyse, Abbildungen, Hörbuchfassung, Vertonung, Export; Zwischenergebnisse im Ausgabeordner; Fortschrittsmeldungen.
- CLI: `book2audio convert <Datei> --voice <Name> --style <Preset|Text> --format mp3|wav --out <Ordner>` und `book2audio voices`.

**Gehört nicht dazu:**

- Automatische Wahl von Stimme und Stil (Task_08); bis dahin gelten feste Standardwerte.
- Podcast-Modus und Mehrsprecher-TTS (Task_09).
- Web-Anbindung (Task_10), Kapitelmarken, M4B.

## Umsetzungsschritte

1. Stimmen- und Stilkatalog testgetrieben anlegen.
2. Aufteilung des Skripts testgetrieben umsetzen.
3. TTS-Synthese mit Prüfung, Wiederholung und Fallback umsetzen.
4. Zusammenfügen und Export umsetzen; MP3-Encoder als Python-Paket wählen (kein System-ffmpeg voraussetzen).
5. Pipeline und CLI-Befehle `convert` und `voices` anbinden.
6. Mit einem Probeaufruf klären, ob IDs der Voice Library (z. B. `de-de-storyteller-3`) als Stimme funktionieren; falls ja, deutsche Erzählstimmen in den Katalog aufnehmen.
7. Live-Lauf mit `ebook.pdf`; Audio anhören bzw. technisch prüfen.

## Tests

Alle Tests dieses Tasks werden permanent in `tests/` im Hauptverzeichnis des Projekts abgelegt (siehe `AGENTS.md`).

- Aufteilung: kein Teil über der Zielgröße; Text vollständig und in Reihenfolge; Tags werden nicht zerschnitten.
- Audio: Gesamtdauer entspricht der Summe der Teile plus Pausen; Format 24 kHz, mono, 16 bit; die MP3-Datei ist dekodierbar und hat dieselbe Dauer (Toleranz).
- TTS mit Fake-Client: leere Antwort führt zu Wiederholung und danach zum Fallback-Modell; unplausibel kurze Antwort wird verworfen; unbekannte Stimme ergibt einen Fehler mit Vorschlägen.
- Pipeline mit Fake-Client: alle Artefakte entstehen; der Fortschritt steigt monoton bis 100 %.
- Live (`-m live`): `convert ebook.pdf --voice Rasalgethi --style sachlich-klar` ergibt eine MP3 mit einer Dauer zwischen 1 und 5 Minuten.

## Akzeptanzkriterien

Der Task gilt erst als fertig, wenn alle Punkte erfüllt und durch Tests oder einen konkreten Befehl belegt sind:

- `uv run pytest` läuft grün; `uv run pytest -m live` für diesen Task läuft grün.
- `uv run book2audio convert ebook.pdf --voice Rasalgethi --style sachlich-klar` erzeugt `output/<buch>/audiobook.mp3` (abspielbar, 1 bis 5 Minuten) sowie Skript und Zwischenergebnisse.
- `uv run book2audio voices` listet den Katalog mit Eigenschaften.
- Zwei Läufe mit unterschiedlicher Stimme bzw. unterschiedlichem Stil erzeugen Anfragen mit genau diesen Werten (Test mit Fake-Client belegt das).

## Offene Fragen / Annahmen

- Offen: ob IDs der Voice Library als `voice` akzeptiert werden (Schritt 6).
- Annahme: `lameenc` ist für die gewählte Python-Version verfügbar; sonst `imageio-ffmpeg` als Encoder.

## Notizen zu diesem Task

Taskspezifische Informationen während der Arbeit hier festhalten. Taskübergreifendes gehört in `Roadmap/README.md`.

- **Offene Frage Voice Library (Schritt 6) geklärt:** Ein Probeaufruf über den Wrapper (`voice="de-de-storyteller-3"`, `gemini-3.8-flash-tts`, ein Satz) lieferte ein gültiges WAV mit 2,55 s. Zehn deutsche Library-Stimmen kuratiert (Storyteller 1, 3, 4, 5, 6, 7; Podcaster 1–4) aus `voices_all.json`. Ob die ID wirklich eine andere Stimme ergibt als ein Standardaufruf, wurde nicht angehört (kein Zugriff auf Wiedergabe) – die API hätte bei unbekannter Stimme 400 geliefert.
- **Annahme `lameenc` bestätigt:** `lameenc` 1.9.0 hat ein Wheel für CPython 3.13/Windows x64; Kodieren von 3 Minuten dauert < 1 s. Vergleich der drei Wege: (a) `lameenc` – kleines Wheel, kein Subprozess, LGPL → **gewählt**; (b) `imageio-ffmpeg` – ≈ 30 MB ffmpeg-Binärdatei plus Subprozess, für reines Kodieren überdimensioniert; (c) MP3 direkt von der API – Teil-MP3s hätten je eigene Encoder-Verzögerung/Köpfe, Pausen und Prüfung bräuchten ohnehin PCM → verworfen. Zum Prüfen in Tests: `miniaudio` (dekodiert MP3 vollständig, kleines Wheel, eigener C-Decoder dr_mp3) und `mutagen` (reines Python, ID3 und Dauer) als Dev-Abhängigkeiten. ID3v2.4 schreibt ein eigener Minimal-Schreiber (keine Laufzeit-Abhängigkeit dafür).
- **Live-Läufe (2 vollständige, Budget 3) und Messwerte:**
  - Lauf 1 (`uv run book2audio convert ebook.pdf --voice Rasalgethi --style sachlich-klar`): 36 s Gesamtzeit; Skript 7 Segmente, 2.488 Zeichen; `output/ebook/audiobook.mp3` 1.338.512 Byte, 2:47 min (167,3 s dekodiert), 24 kHz mono, 64 kbit/s, ID3 „Sieben kurze Lektionen über Physik“ / „Carlo Rovelli“. Teile (Zeichen → Sekunden, Zeichen/s): c001 Ansage 54 → 4,38 (12,3); c002 „Vorwort.“ 8 → 0,70; c003 500 → 30,34 (16,5); c004 739 → 46,98 (15,7); c005 Überleitung 41 → 3,36 (12,2); c006 701 → 46,58 (15,0); c007 433 → 28,01 (15,5). Randstille der Antworten 0–0,1 s; längste Stille in einem Teil 1,31 s, im fertigen MP3 1,31 s (eingefügte Pausen ≤ 1,1 s); Spitze −1,38 dBFS, RMS −20,7 dBFS, 0 übersteuerte Samples; alle Teile beim ersten Versuch plausibel, kein Rückfall.
  - Lauf 2 (im Live-Test `tests/test_live_convert.py`, Teil von `uv run pytest -m live`): 162,98 s (2:43), 1.303.952 Byte; Teile 4,16 / 0,79 / 28,62 / 46,75 / 3,33 / 44,24 / 28,14 s (Erzähltext 15,4–17,5 Zeichen/s); Randstille 0–0,6 s; längste Stille 1,23 s; Spitze −1,67 dBFS, RMS −20,6 dBFS, 0 übersteuert; 7 Anfragen, kein Rückfall.
  - Bewertung: keine abgeschnittenen Teile (gleichmäßiges Tempo je Teil, Dauer passt zur Zeichenzahl), keine Stille-Löcher, nicht übersteuert; Dauer liegt im erwarteten Bereich 2,5–4 min.
- **Live-Aufrufe insgesamt:** 1 TTS-Probeaufruf (Voice Library); Lauf 1: 1 Analyse + 1 Skript + 7 TTS; gesamte Live-Suite: 17 Tests (bestehende 1 TTS + 2 Text, 3 Text, 5 Vision/Text, dazu Lauf 2 mit 1 + 1 + 7). Zusammen 16 TTS-Aufrufe ≈ 6 min Audio.
- **Nebenbefund:** `tests/test_live_script.py` läuft in der Live-Suite nach `test_live_convert.py` und überschreibt `script.json`/`script.md`/`profile.json` in `output/ebook/` – das Audio dort stammt dann aus einem anderen Skriptlauf. Für die Abnahme zählt Lauf 1; harmlos, aber in `docs/testing.md` vermerkt.

## Abschluss-Checkliste

Reihenfolge und Details stehen in `AGENTS.md`, Abschnitt "Abschluss- und Archivierungs-Workflow".

- [x] Falls vorhanden: "Research vorab" abgeschlossen und verlinkt (kein Abschnitt vorhanden)
- [x] Alle Akzeptanzkriterien erfüllt, Tests liegen permanent in `tests/` und laufen grün
- [x] Abschnitt "Erkenntnisse für Folge-Agenten" unten ausgefüllt
- [x] Folge-Tasks und `Roadmap/README.md` geprüft und bei Bedarf angepasst
- [x] Datei ohne `RUN_` nach `Roadmap/Archiv/` verschoben

## Erkenntnisse für Folge-Agenten

- **Umgesetzt (und Abweichungen vom Plan):** `voices.py` (30 klassische Stimmen + 10 deutsche Voice-Library-Stimmen, 6 Stil-Presets mit stabilen IDs = Design-Chips, freier Stil ≤ 200 Zeichen, `resolve_voice`/`resolve_style`/`catalog()`), `tts.py` (`split_script`/`split_text`, `pause_between`, `check_speech`, `synthesize_chunks`, `synthesize_script`), `audio.py` erweitert (PCM-Werkzeuge, `concat_pcm`, `wav_bytes` mit LIST/INFO, `encode_mp3` mit `lameenc` + ID3v2.4, `export_audio`, `levels`, `longest_silence_s`, `trim_silence`), `pipeline.py` (`convert`, `ConvertOptions`, `StepId`/`STEPS`, `ProgressEvent`, `ConversionError`, `default_output_dir`), `cancel.py`, Modelle `ConversionMode`, `OutputFormat`, `SpeechReport`, `SpeechChunkReport`, `ResultFile`, `ConversionResult`, CLI `convert` und `voices`. Über den Plan hinaus: `speech.json` und `parts/*.wav` als Zwischenergebnisse, `result.json`, Abbruch per `threading.Event`, `interpret_figures(on_failure=…)` (ausgelassene Abbildung + Warnung statt Abbruch, Entscheidung des Projektleiters), `FakeLLMClient(audio_responses=…)` und Testton ohne 10-s-Obergrenze (plus schnellere Testton-Erzeugung), Abhängigkeiten `lameenc` (Laufzeit), `miniaudio`/`mutagen` (Dev). `cli._default_output_dir` delegiert an `pipeline.default_output_dir`.
- **Learnings & Stolpersteine:** (1) Voice-Library-IDs (`de-de-storyteller-3`) funktionieren als `voice`. (2) Gemini-TTS-Antworten haben fast keine Randstille – ohne eingefügte Pausen würden Segmente aneinanderkleben. (3) Sprechtempo Erzähltext ≈ 15–17,5 Zeichen/s, kurze Überschriften ≈ 10–13 Zeichen/s; daraus die Plausibilitätsgrenzen 7–28 Zeichen/s (+2 s, + Zuschlag je Pausen-Tag). (4) `lameenc` liefert `bytearray` – vor `miniaudio.decode` in `bytes` umwandeln. (5) `miniaudio.decode_file` rechnet standardmäßig auf 44,1 kHz um; zum Prüfen `mp3_read_file_s16` nehmen. (6) MP3 ist ≈ 66 ms länger als das PCM (Encoder-Verzögerung). (7) Antwortfolgen des Fakes sind bei paralleler Synthese nicht deterministisch zugeordnet → in solchen Tests `max_workers=1`. (8) Einzeilige Absätze in Test-PDFs verschmelzen beim Import zu einem Block. (9) Ein Abbruchtest über den Fortschritts-Callback war wegen der schnellen Fake-Threads wackelig; stabil, wenn der Fake selbst beim ersten Aufruf abbricht.
- **Wichtige Entscheidungen und ihre Gründe:** Ein TTS-Aufruf je Segment (Segment = Absatz ≤ ~900 Zeichen, Teilung erst über 1.500 Zeichen): exakte Pausen je Segmentart, Prüfung je Absatz, gute Zuordnung für Podcast/Oberfläche; 7 Aufrufe pro Lauf sind unkritisch. Pausen als echte Stille statt Pausen-Tags (steuerbar, unabhängig vom Modell). Wiederholungsplan in `tts.py` nur für Antworten, die die eigene Prüfung verwirft: Standard, Standard, dann ausdrücklich `MODEL_TTS_FALLBACK` – Transportfehler/leere Antworten bleiben beim Wrapper, `GeminiError` wird nicht erneut wiederholt. Stimme/Stil werden vor jeder Arbeit geprüft (kein Geld für Läufe mit Tippfehler). WAV von der API, einmal lokal zu MP3 (`lameenc`, 64 kbit/s CBR mono reicht für Sprache: ≈ 0,5 MB/min). Standardwerte Kore/warm-erzählend wie im Design vorausgewählt. Stil-IDs mit Umlaut (Design), Eingabe auch ohne Umlaut. Fehler der Stufen werden zu `ConversionError(step, …)`, damit Web-API/Oberfläche den Schritt anzeigen können.
- **Auswirkungen auf Folge-Tasks:** Hinweise in Task_08 (Katalog-API, CLI-Standardwerte müssen für den Auto-Mode „nicht gesetzt“ erkennen, `ConvertOptions`/`ConversionResult` additiv erweitern), Task_09 (TTS-Bausteine wiederverwenden, `ConversionMode.PODCAST`, Podcaster-Stimmen, `synthesize_dialogue` mit Prüfung/Wiederholungsplan, `speech.json`), Task_10 (`convert`-Signatur, `ProgressEvent`, `cancel`, `ConversionError.step`, `VoiceCatalogError` → 422, `voices.catalog()`, Fake-Testton), Task_11 (Schritt-Labels/IDs, Prozent, Ergebnisfelder, Stimmen-Kacheln aus dem Katalog), Task_12 (Messverfahren, Laufzeiten, Reihenfolge der Live-Tests) ergänzt.
- **Hinweise zu Tests und Befehlen:** `uv run book2audio voices`; `uv run book2audio convert ebook.pdf --voice Rasalgethi --style sachlich-klar [--format wav] [--out <Ordner>]` (≈ 35 s, ≈ 2:45 min Audio). Live gezielt: `uv run pytest -m live tests/test_live_convert.py -s` (ein vollständiger Lauf, einige Cent). Technische Prüfung eines Ergebnisordners: `speech.json` (Dauer je Teil, Versuche, verworfene Antworten) und `audio.levels`/`audio.longest_silence_s` auf `miniaudio.mp3_read_file_s16(...).samples.tobytes()`. Fake-Tests: `FakeLLMClient(audio_responses=[b"", b"", 30.0])` simuliert leer → leer → Fallback.
