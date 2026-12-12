# Task_12: End-to-End-Abnahmelauf mit den Beispielbüchern

> ## ⚠️ PFLICHT – BEVOR DU IRGENDETWAS ANDERES TUST
>
> 1. **Lies als Allererstes die Datei `AGENTS.md` im übergeordneten Ordner `Roadmap/`** (von hier: `../AGENTS.md`) und befolge sie strikt.
> 2. **Deine allererste Aktion** ist, diese Datei in `RUN_Task_12.md` umzubenennen, um den Task als laufend zu markieren. Das passiert **noch bevor irgendein Code geschrieben** wird.

## Ziel

Nachweis, dass Book2Audio mit den echten Beispieldateien fehlerfrei von der Datei bis zur abspielbaren Audiodatei durchläuft – per CLI und über die Web-Oberfläche, mit der echten Gemini-API. Der Lauf mit `ebook.pdf` ist das Fertigstellungskriterium des Projekts.

## Kontext & Abhängigkeiten

- **Voraussetzung:** Task_11 ist archiviert (Oberfläche vollständig).
- **Relevantes Vorwissen:** Beispieldateien im Projekt-Root: `ebook.pdf`, `ebook.epub`, `book.mobi`. Kostenregel in `Roadmap/README.md` (höchstens 2.500 Zeichen Fließtext, rund drei Minuten Audio je Lauf). Befehle in `docs/testing.md`.
- **Hinweis aus Task_05:** „Skript in der Sprache des Buchs“ lässt sich über `Script.language` (aus dem Profil) und einen Wortstichproben-Test prüfen (Vorbild: `tests/test_live_script.py`); `Script.warnings` sollte bei den Beispielbüchern leer sein. Längen: `Script.script_chars` ≤ `Script.max_chars` (130 % von `source_chars`).
- **Hinweis aus Task_06:** Für den Live-Lauf mit Vertonung zusätzlich das Demo-Sachbuch nutzen: `uv run python -m tests.make_demo_pdf` schreibt `output/demo/sachbuch-demo.pdf` (Liniendiagramm Teeabkühlung 90/60/43/33/27/24/22 °C bei 20 °C Raum, Tabelle Wärmeleitfähigkeit Kupfer 400 … Luft 0,025, Schmuckvignette; ≈ 1.100 Zeichen Fließtext), dann `uv run book2audio script output/demo/sachbuch-demo.pdf` bzw. der volle Lauf. Erwartung: 3 Bilder gesendet, Diagramm und Tabelle als Segmente `figure`/`table` direkt nach dem jeweils ankündigenden Absatz, Vignette dekorativ und ohne Segment; Kriterien wie in `tests/test_live_figures.py`. Die Beispielbücher haben im Fenster keine Abbildung (kein Vision-Aufruf, `figures.json` leer). Längen: `script_chars` ≤ `max_chars` (Ziel 130 %) ist der Normalfall, bis 175 % mit Warnung zulässig.

- **Hinweis aus Task_07:** Ein vollständiger Lauf `ebook.pdf` dauert ≈ 35 s und ergibt ≈ 2:45 min MP3 (7 TTS-Aufrufe). Technische Prüfung wie in `tests/test_live_convert.py`: `miniaudio.mp3_read_file_s16` (dekodieren, Dauer), `audio.longest_silence_s` (< 3 s), `audio.levels` (Spitze < −0,1 dBFS), je Teil `tts.plausible_duration_range` über `speech.json`. Reihenfolge in `uv run pytest -m live`: `test_live_script.py` läuft nach `test_live_convert.py` und überschreibt `script.json`/`profile.json` in `output/ebook/` – E2E-Läufe besser in eigene Ordner (`--out`) schreiben. Abbildungen, deren Auswertung scheitert, erscheinen nur als Warnung in `result.json` (Lauf bricht nicht ab).
- **Hinweis aus Task_08:** Seit Task_08 schreiben alle Live-Tests in Temp-Verzeichnisse (`tmp_path_factory`), das Überschreiben in `output/ebook/` ist behoben; E2E-Läufe schreiben bewusst nach `output/` (eigene Unterordner per `--out`, damit sich die drei Läufe nicht überschreiben). Auto-Mode-Lauf `ebook.pdf` (`uv run book2audio convert ebook.pdf`): 1 Analyse + 1 Auswahl (Flash-Lite) + 1 Skript + 7 TTS, ≈ 2:43 min; zuletzt Sadaltager / warm-erzählend mit Begründung (Gemini, kein Rückfall). Prüfbar über `result.json`: `auto` true, `choice_source` `gemini` (bei `rules` steht eine Warnung in `warnings`), `choice_reason` nicht leer, Stil in `voice_choice.SUITABLE_STYLES[BookKind.NONFICTION]` (Vorbild: `tests/test_live_voice_choice.py`). Für den EPUB-Lauf mit manueller Stimme und manuellem Stil gilt `choice_source` `manual` (keine Auswahl-Anfrage). Der Podcast-Lauf liefert zwei Stimmen (`second_voice` in `voice_choice.json`).
- **Hinweis aus Task_09:** Podcast-Lauf `uv run book2audio convert ebook.pdf --mode podcast --out output/ebook-podcast` dauerte ≈ 50 s (Dialog-Aufruf mit Hydrogen ≈ 27 s, 2 Mehrsprecher-TTS-Anfragen ≈ 16 s) und ergab 2:52–3:02 min MP3 (≈ 1,4–1,5 MB, 24 kHz mono), 12–16 Runden, 2.685–2.974 Zeichen (Ziel ≤ 3.143), kein Rückfall. Prüfkriterien wie in `tests/test_live_podcast.py` (≥ 6 Runden, beide Sprecher, Titel und Autor in der Begrüßung, keine Ziffern, zwei verschiedene Stimmen, jeder Teil plausibel); `speech.json` zeigt je Teil `turn_ids` und `per_turn` (Runde-für-Runde-Ausweichpfad). Für `book.mobi` im Podcast-Modus gilt dasselbe (gleicher Fließtext). Der Auto-Mode wählte beide Male deutsche Podcaster-Stimmen der Voice Library (`de-de-podcaster-1`/`-2`) mit Stil didaktisch. Die gesamte Live-Suite enthält jetzt **zwei** vollständige Läufe (`test_live_convert.py`, `test_live_podcast.py`).
- **Hinweis aus Task_10:** Web-Durchlauf mit echter API: `uv run book2audio serve` (ohne `BOOK2AUDIO_FAKE_LLM`, Schlüssel aus `.env`); Uploads und Ergebnisse liegen unter `data/uploads/<id>/` bzw. `data/jobs/<id>/` (werden beim nächsten Serverstart gelöscht – für die Notizen vorher Pfad, Dauer, Größe aus `GET /api/jobs/<id>` → `result` festhalten oder die Datei per `download_url` sichern). Ohne Oberfläche prüfbar per curl (`docs/api.md`). Ein Job ohne gültigen Schlüssel endet als `failed` im Schritt `extract` bzw. `analyze` mit deutscher Meldung. Fehler, die nur über die Web-API auftreten, als Regressionstest in `tests/test_web_api.py`-Art mit Fake absichern.
- **Hinweis aus Task_11:** Die Oberfläche startet mit `uv run book2audio serve` (Standard-Port 8000, nur 127.0.0.1; `--port` wählbar) und ist dann unter `http://127.0.0.1:8000` erreichbar. Ablauf: Buch wählen (Klick oder Drag-and-drop), Auto-Mode ist standardmäßig an, „Hörbuch erstellen“, Fortschritt per SSE, Ergebnis mit Player (Wellenform aus dem echten Audio), Download und Skript. Ein echter Lauf dauert ≈ 35–60 s. Neuladen während des Laufs ist unkritisch (Job-ID steht in `?job=`). Der Browser-Durchlauf lässt sich mit Playwright automatisieren (Vorbild `tests/test_browser_ui.py`, Helfer `tests/browser_support.py`). Für einen Live-Lauf `LocalServer` mit `Settings()` aus `.env` statt Fake bauen, oder den Server per CLI starten und nur den Browser steuern. Beim echten Lauf auf die Begründung im Fortschritt und in „So wurde vertont“, auf Warnungen (Banner „Hinweise zur Erstellung“) und auf das Abspielen achten. Die Oberfläche lädt keine Webfonts (Systemschriften). Screenshots für die Notizen lassen sich mit `uv run python -m tests.ui_review` erzeugen (Fake-Betrieb), für den Live-Lauf eigene Screenshots nach `output/`.

## Umfang

**Gehört dazu:**

- `tests/e2e/` mit Live-Tests (Marker `live`): `ebook.pdf` als Hörbuch im Auto-Mode (Pflicht), `ebook.epub` als Hörbuch mit manueller Stimme und manuellem Stil, `book.mobi` im Podcast-Modus.
- Prüfungen je Lauf: Audiodatei existiert und ist dekodierbar; Dauer zwischen 1 und 5,5 Minuten; verarbeiteter Quelltext <= 2.500 Zeichen; Skript nicht leer und in der Sprache des Buchs; `result.json` vollständig; kein Fehler im Protokoll.
- Ein Durchlauf über die Web-Oberfläche mit der echten API und `ebook.pdf` (Upload bis abspielbares Audio im Player).
- Fehler, die dabei auftreten, werden behoben und mit einem Regressionstest abgesichert.
- Root-`README.md`: Installation, Start von CLI und Web-Oberfläche, Beispiele für alle Modi, Hinweis auf Kosten und auf die 2.500-Zeichen-Begrenzung.

**Gehört nicht dazu:**

- Neue Funktionen.
- Aufheben der 2.500-Zeichen-Begrenzung, Verarbeitung ganzer Bücher.

## Umsetzungsschritte

1. Hilfsfunktion zur Audioprüfung (dekodierbar, Dauer) für die Tests bereitstellen.
2. Live-Tests für die drei Läufe schreiben.
3. `uv run pytest -m live tests/e2e` ausführen; Fehler beheben und absichern.
4. Web-Durchlauf mit echter API und `ebook.pdf` durchführen und dokumentieren.
5. Root-`README.md` schreiben; gesamte Suite und Linter laufen lassen.
6. Status in `Roadmap/README.md` auf abgeschlossen setzen.

## Tests

Alle Tests dieses Tasks werden permanent in `tests/` im Hauptverzeichnis des Projekts abgelegt (siehe `AGENTS.md`).

- Die drei Live-Läufe mit den oben genannten Prüfungen.
- Regressionstests für jeden beim Abnahmelauf gefundenen Fehler (ohne Netzwerk, mit Fake-Client).

## Akzeptanzkriterien

Der Task gilt erst als fertig, wenn alle Punkte erfüllt und durch Tests oder einen konkreten Befehl belegt sind:

- `uv run pytest -m live tests/e2e` läuft grün; der Lauf mit `ebook.pdf` hat eine abspielbare Audiodatei unter `output/` erzeugt (Pfad, Dauer und Größe in den Notizen).
- `uv run pytest` (gesamte Suite ohne Live-Tests) läuft grün; `uv run ruff check` meldet keine Fehler.
- Der Web-Durchlauf mit echter API endet mit abspielbarem Audio im Player (Befund in den Notizen).
- Die Root-`README.md` beschreibt Installation, Start und alle Modi; die genannten Befehle funktionieren.

## Offene Fragen / Annahmen

Keine.

## Notizen zu diesem Task

Taskspezifische Informationen während der Arbeit hier festhalten. Taskübergreifendes gehört in `Roadmap/README.md`.

**Teil A – empfohlene Stimmen (Auftrag des Projektleiters vor den Abnahmeläufen):** `voices.Voice.recommended` (Modi `audiobook`/`podcast`), `RECOMMENDED_AUDIOBOOK` (Kore, Rasalgethi, Charon, Puck, Sulafat, Gacrux, `de-de-storyteller-1/3/4`), `RECOMMENDED_PODCAST` (zusätzlich `de-de-podcaster-1..4`), `recommended_voices(mode)`; `/api/options` liefert das Feld über `catalog()` mit. Oberfläche: zunächst 9 Kacheln bzw. 13 Optionen je Podcast-Auswahlfeld, darunter „Alle Stimmen anzeigen“ (`#voice-list-more`, `#voices-more`; `aria-expanded`, `aria-controls`, aufgeklappt „Nur empfohlene Stimmen anzeigen“), eine gewählte nicht empfohlene Stimme bleibt sichtbar; die Partnerstimme B wird bevorzugt aus den empfohlenen Podcast-Stimmen vorbelegt (Kore → Charon statt Achird). Kein bestehender Test musste angepasst werden (keiner erwartete 40 sichtbare Stimmen).

**Abnahmeläufe (12.12.2026, echte Gemini-API, alle Ergebnisse unter `output/abnahme/`, Messung mit `tests/e2e/audio_check.py`):**

| Lauf | Befehl | Modus / Stimme(n) / Stil | Auto | Dauer | Größe | Spitze / RMS / längste Stille | Datei |
|---|---|---|---|---|---|---|---|
| E2E-Test PDF | `uv run pytest -m live` (darin `test_ebook_pdf_auto_audiobook_end_to_end`, 41 s) | Hörbuch, Sadaltager, warm-erzählend | ja (Gemini) | 2:46 (165,5 s) | 1,32 MB | −0,9 / −20,3 dBFS / 1,19 s | `e2e-ebook-pdf-hoerbuch/audiobook.mp3` |
| Abnahme-Hörbuch | `uv run book2audio convert ebook.pdf --out output/abnahme/ebook-pdf-hoerbuch` (38 s) | Hörbuch, Sadaltager, warm-erzählend | ja (Gemini) | 2:51 (171,3 s) | 1,37 MB | −3,2 / −22,5 dBFS / 1,26 s | `ebook-pdf-hoerbuch/audiobook.mp3` |
| EPUB | E2E-Test `test_ebook_epub_manual_voice_and_style_end_to_end` (`--voice Sulafat --style ruhig`; 1. Lauf rot wegen Übersteuerung, nach Fix wiederholt, 39 s) | Hörbuch, Sulafat, ruhig | nein (manuell) | 3:10 (190,3 s) | 1,52 MB | −2,7 / −22,1 dBFS / 1,21 s | `ebook-epub-hoerbuch/audiobook.mp3` |
| MOBI | E2E-Test `test_book_mobi_podcast_end_to_end` (`--mode podcast`, 47 s) | Podcast, `de-de-podcaster-1`/`-2` (Jonas/Lena), didaktisch, 16 Runden, 2 TTS-Anfragen | ja (Gemini) | 3:09 (189,5 s) | 1,52 MB | −1,7 / −23,8 dBFS / 0,97 s | `book-mobi-podcast/podcast.mp3` |
| Demo-Sachbuch | `uv run book2audio convert output/demo/sachbuch-demo.pdf --out output/abnahme/demo-sachbuch-hoerbuch` (83 s, davon Abbildungen 28 s) | Hörbuch, Sadaltager, sachlich-klar, 10 Segmente | ja (Gemini) | 3:10 (189,9 s) | 1,52 MB | −3,3 / −22,7 dBFS / 1,26 s | `demo-sachbuch-hoerbuch/audiobook.mp3` |
| Web (Lauf 2) | `uv run book2audio serve` + `uv run python -m tests.e2e.web_run --mode podcast` (53 s) | Podcast, `de-de-podcaster-1`/`-2`, warm-erzählend, 16 Runden | ja (Gemini) | 3:05 (185,3 s) | 1,48 MB | −3,5 / −24,5 dBFS / 0,96 s | `web/podcast.mp3` |

Alle Dateien: 24 kHz mono, vollständig mit miniaudio dekodierbar, Abtastrate laut Dateikopf (mutagen) 24.000 Hz, keine übersteuerten Samples (nach dem Fix), keine Warnungen in `result.json`, kein Rückfall (`fallback_used`/`per_turn_fallback` false), verarbeitet 2.418 bzw. 2.419 Zeichen (Demo 1.113). Live-Suite `uv run pytest -m live`: 26 Tests, 25 grün und 1 rot (EPUB, siehe unten) in 283 s; Wiederholung des EPUB-Tests grün.

**Gefundene Fehler und Behebung (TDD):**
1. *MP3 übersteuert:* Die EPUB-Teile hatten Spitzen um −1,2 dBFS, nach dem MP3-Kodieren (64 kbit/s) lag die Datei bei 0 dBFS mit 3 übersteuerten Samples. Reproduziert mit einem Rechtecksignal bei −0,9 dBFS (`tests/test_audio_headroom.py`). Behoben in `audio.encode_mp3` über `with_headroom` (Absenken auf höchstens `MP3_MAX_PEAK_DBFS` = −3 dBFS, leiseres PCM unverändert).
2. *Begründung erschien im Fortschritt nicht:* Im ersten Web-Lauf blieb die Auswahl-Karte während des Laufs leer, weil `status`-Nachrichten (mit `voice_choice`) nur bei Zustandswechseln kamen. Reproduziert in `tests/test_web_jobs_choice.py` (laufender SSE-Leser), behoben in `web/jobs.py` (`status`-Nachricht nach `analyze` done). Web-Lauf 2 zeigt die Begründung im Fortschritt (Screenshot `web/02-fortschritt.png`). Lauf 1 liegt unter `output/abnahme/web-lauf1/` (3:15 min, ohne Fortschritts-Screenshot).

**Abbildungen (Demo-Sachbuch):** Diagramm als Segment `figure` direkt nach dem ankündigenden Absatz: Startwert neunzig Grad, zwanzig Grad Raum, sechzig nach zehn Minuten, dreiunddreißig nach einer halben Stunde, zweiundzwanzig nach sechzig Minuten, „fünfzehnmal so stark“ (30 °C gegen 2 °C) – alles richtig; 43, 27 und 24 °C werden nicht genannt. Tabelle als Segment `table`: Kupfer vierhundert, Holz null Komma eins fünf, Luft null Komma null zwei fünf, Kupfer „mehr als zweieinhalbtausendmal“ besser als Holz und „sechzehntausendmal“ besser als Luft – richtig; Aluminium (235) und Glas (1,0) fehlen. Vignette `decorative`/`none`, kein Segment. Keine Ziffern, keine Sonderzeichen.

**Skripte quergelesen:** keine Ziffern, keine vorgelesenen Sonderzeichen (« » entfernt, „1905“ → „neunzehnhundertfünf“), keine Titelei, keine abgeschnittenen Sätze. Das Hörbuch endet mit dem letzten Satz des 2.500-Zeichen-Fensters ohne Abspann; der Podcast hat eine Verabschiedung. Kleinigkeiten in der Oberfläche (Podcast-Modus): Schritt heißt weiter „Hörbuchfassung“ und der Hinweis „Das Hörbuch erscheint hier …“ – nicht geändert.

## Abschluss-Checkliste

Reihenfolge und Details stehen in `AGENTS.md`, Abschnitt "Abschluss- und Archivierungs-Workflow".

- [x] Falls vorhanden: "Research vorab" abgeschlossen und verlinkt
- [x] Alle Akzeptanzkriterien erfüllt, Tests liegen permanent in `tests/` und laufen grün
- [x] Abschnitt "Erkenntnisse für Folge-Agenten" unten ausgefüllt
- [x] Folge-Tasks und `Roadmap/README.md` geprüft und bei Bedarf angepasst
- [x] Datei ohne `RUN_` nach `Roadmap/Archiv/` verschoben

## Erkenntnisse für Folge-Agenten

- **Umgesetzt (und Abweichungen vom Plan):** `tests/e2e/` mit `audio_check.py` (`inspect_audio`), `test_e2e_books.py` (drei Live-Läufe über die CLI nach `output/abnahme/<name>/`) und `web_run.py` (Skript für den Web-Lauf mit echter API, kein pytest-Test); Root-`README.md`; empfohlene Stimmen in Katalog, API und Oberfläche (Auftrag des Projektleiters, Teil A); zwei Fehlerbehebungen (MP3-Übersteuerung, Begründung im Fortschritt). Abweichungen: Dauerprüfung 90–300 s (Vorgabe des Projektleiters) statt 1–5,5 min; der EPUB- und der MOBI-Lauf zählen über die Live-Suite (ein Durchlauf statt getrennter CLI-Läufe); der Web-Lauf lief im Podcast-Modus (Hörbuch ist per CLI zweifach belegt) und wurde nach der Fehlerbehebung einmal wiederholt.
- **Learnings & Stolpersteine:** (1) Gemini-TTS liefert Spitzen bis etwa −0,7 dBFS; verlustbehaftetes MP3 überschwingt an steilen Flanken um 1–2 dB – ohne Headroom übersteuert die Datei gelegentlich. Synthetische Sprache reproduziert das nicht zuverlässig, ein Rechtecksignal schon. (2) SSE-`status`-Nachrichten werden erst beim Lesen zur Ansicht gerendert; ein Test für „live sichtbar“ muss einen Leser mit Cursor simulieren, der den Start schon gelesen hat. (3) Der Stil „ruhig“ verlängert das Hörbuch auf ≈ 3:10 min (Sadaltager/warm-erzählend ≈ 2:46–2:51). (4) Fake-Läufe sind so schnell, dass Warte-Bedingungen auf Zwischenzustände auch den Endzustand akzeptieren müssen (`web_run.py`). (5) Unter Git Bash `PYTHONIOENCODING=utf-8` setzen, sonst sind Umlaute in Ausgaben kaputt.
- **Wichtige Entscheidungen und ihre Gründe:** E2E-Tests schreiben bewusst nach `output/abnahme/` (Abnahme-Artefakte), alle anderen Live-Tests weiter in Temp-Ordner. Headroom −3 dBFS nur für MP3 (WAV ist verlustfrei und bleibt unverändert), nur absenken, nie anheben. Eine zusätzliche `status`-Nachricht nach der Analyse statt eines neuen SSE-Ereignistyps, damit Client und `docs/api.md` kompatibel bleiben. Empfohlene Stimmen als Feld am Katalog (einzige Quelle) statt als Liste im JavaScript.
- **Auswirkungen auf Folge-Tasks:** keine – Task_12 ist der letzte Task; die Roadmap ist abgeschlossen. Für künftige Arbeit: Ergebnis und Messwerte stehen in `Roadmap/README.md`.
- **Hinweise zu Tests und Befehlen:** `uv run pytest -m live tests/e2e -s` (drei vollständige Läufe, ≈ 2 min, Messwerte in der Ausgabe und in `output/abnahme/*/abnahme.json`); `uv run pytest -m live` (26 Tests, ≈ 5 min, fünf vollständige Läufe); Web-Lauf: `uv run book2audio serve` und `uv run python -m tests.e2e.web_run --url http://127.0.0.1:8000 [--mode audiobook|podcast]` (Probe ohne Kosten mit `BOOK2AUDIO_FAKE_LLM=1` auf einem anderen Port). Standardlauf `uv run pytest`: 696 Tests inkl. 12 Browser-Tests, ≈ 60 s.
