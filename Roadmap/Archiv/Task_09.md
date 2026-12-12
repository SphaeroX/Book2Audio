# Task_09: Podcast-Modus mit zwei Sprechern

> ## ⚠️ PFLICHT – BEVOR DU IRGENDETWAS ANDERES TUST
>
> 1. **Lies als Allererstes die Datei `AGENTS.md` im übergeordneten Ordner `Roadmap/`** (von hier: `../AGENTS.md`) und befolge sie strikt.
> 2. **Deine allererste Aktion** ist, diese Datei in `RUN_Task_09.md` umzubenennen, um den Task als laufend zu markieren. Das passiert **noch bevor irgendein Code geschrieben** wird.

## Ziel

Optional wird der Buchinhalt als Dialog zwischen zwei Sprechern aufbereitet und mit zwei Stimmen vertont. Der Modus ist per CLI wählbar und liefert wie das Hörbuch eine abspielbare Audiodatei.

## Kontext & Abhängigkeiten

- **Voraussetzung:** Task_08 ist archiviert (Stimmenauswahl für zwei Sprecher).
- **Relevantes Vorwissen:** `docs/research/gemini-api.md`: Mehrsprecher-TTS über `speech_config.speakers` (höchstens zwei Stimmen je Anfrage), je Sprecherrunde ein eigenes Text-Element mit Sprecher-Annotation, Einwürfe. Skript- und TTS-Bausteine aus Task_05 bis Task_07.
- **Hinweis aus Task_02:** Der Wrapper ist vorbereitet: `GeminiClient._synthesize(model, turns, speech_config)` nimmt `SpeechTurn(text, style, speaker)` und als `speech_config` `{"speakers": [{"speaker": …, "voice": …}]}`. Neue öffentliche Methode (z. B. `synthesize_dialogue`) im `LLMClient`-Protokoll **und** im `FakeLLMClient` ergänzen.
- **Hinweis aus Task_05:** Muster zum Übernehmen: `rewrite.py` (Prompt-Dateien `rewrite_system.md`/`rewrite.md`, Antwortschema `ScriptDraft`, lokale Prüfung `_validate_draft` – Ansage zuerst, jeder Block abgedeckt, Reihenfolge, nur bekannte IDs, reiner Sprechtext ohne Markdown/Klammern/fremde Tags, Länge zwischen `MIN_SCRIPT_RATIO` 0,75 und `MAX_SCRIPT_RATIO` 1,3 –, Wiederholung über `generate_validated`). Für den Dialog ist die Untergrenze vermutlich unpassend (Dialog darf verdichten), die Obergrenze aber wichtig. Sprechbarkeitsregeln (Zahlen, Abkürzungen, Einheiten ausschreiben; Pausen-Tags nur `<short pause>`/`<long pause>`) aus `rewrite_system.md` übernehmen; Weiche Prüfungen: `rewrite.speakability_warnings`.
- **Hinweis aus Task_06:** `figure_notes` kommen aus `figures.interpret_figures` als `FigureNote` (Felder `category`, `relevance`, `key_message`, `explanation`, `is_relevant`); `figures.script_notes(notes)` liefert nur die relevanten (dekorative fehlen). Im Dialog die `explanation` als Faktenbasis nutzen (Werte, Vergleiche, Bedeutung) und auf die Rollen verteilen, statt sie vorzulesen; `key_message` eignet sich für die Frage des Gastgebers. Dieselben Regeln wie im Skript: keine Formulierungen, die Sehen voraussetzen, Tabellen nicht zellenweise. Längenregel aus Task_06 übernehmen: Ziel 130 % mit einer Wiederholung, Toleranz bis 175 % mit Warnung, darüber Fehler. Testdokument mit Diagramm/Tabelle/Schmuckbild: `tests/pdf_factory.build_nonfiction_demo_pdf`.

- **Hinweis aus Task_07:** Bausteine wiederverwenden statt neu bauen: `tts.split_text` (Absatz-/Satz-/Wortgrenzen, Tags unteilbar), `tts.check_speech(wav, text)` + `plausible_duration_range` (Erzähltempo 7–28 Zeichen/s; im Dialog mit Einwürfen ggf. großzügiger), der Wiederholungsplan aus `tts._synthesize_one` (Standard, Standard, dann ausdrücklich `MODEL_TTS_FALLBACK`; Transportfehler wiederholt nur der Wrapper), `audio.concat_pcm`/`export_audio`, `pipeline._save_speech`/`SpeechReport` (`speech.json`, `parts/`). Pausen werden als Stille eingefügt (`tts.pause_between`), Gemini-Antworten haben kaum Randstille. `models.ConversionMode` hat bisher nur `AUDIOBOOK` → `PODCAST` ergänzen; `pipeline.convert` verzweigt dann nach `options.mode` (Schritt-IDs bleiben, „Hörbuchfassung“ erzeugt das Dialogskript). `ConversionResult.voice` ist eine Stimme – für Stimme B additiv Felder ergänzen. Im Katalog stehen deutsche Podcast-Stimmen `de-de-podcaster-1..4` (als Einzelstimme live bestätigt; **nicht** geprüft, ob Voice-Library-IDs in `speech_config.speakers` erlaubt sind – mit einem kurzen Probeaufruf klären, sonst nur klassische Stimmen für den Dialog anbieten). `FakeLLMClient` braucht für `synthesize_dialogue` dieselben Optionen wie `synthesize_speech` (`audio_responses`, Testton ≈ 0,06 s/Zeichen).
- **Hinweis aus Task_08:** Die Stimmenwahl für zwei Sprecher ist fertig und getestet, aber noch nicht in der Pipeline genutzt: `voice_choice.choose_voice_and_style(profile, catalog, ConversionMode.PODCAST, *, client, voice=None, style=None) -> VoiceChoice` liefert `voice` (Sprecher A), `second_voice`/`second_voice_name` (Sprecher B, kontrastierend: anderes Geschlecht oder andere Tonhöhe, lokal geprüft) und einen Stil; Antwortschema `PodcastVoiceChoiceAnswer` (Fake-Antworten für diese Basisklasse registrieren); Rückfallregel: Kore (bzw. die manuelle Stimme A) + Partner aus `PODCAST_PARTNERS` mit anderem Geschlecht, Stil `lebendig` (Krimi `dramatisch`, Lyrik `ruhig`). `voice=` legt bisher nur Sprecher A fest – für `--voice-b` einen Parameter `second_voice` ergänzen (Schema-`enum` dann auf diesen Wert einschränken, wie es `_answer_schema` für A tut). `ConversionMode.PODCAST` existiert bereits; `ConvertOptions` lehnt ihn per Validator (`_podcast_not_yet`) mit „Der Podcast-Modus ist noch nicht verfügbar.“ ab – Validator und den Test `tests/test_pipeline_auto.py::test_podcast_mode_is_not_available_yet` entfernen bzw. ins Gegenteil drehen (vorgesehen, Freigabe beim Projektleiter bestätigen). Ob Voice-Library-Stimmen in `speech_config.speakers` erlaubt sind, ist offen; falls nicht, `Catalog(voices=voices.CLASSIC_VOICES)` an die Auswahl übergeben. `ConvertOptions` hat `auto` (Standard `True`) und `voice`/`style` = `None` für den Auto-Mode; `ConversionResult` hat `auto`, `choice_source`, `choice_reason`, `manual` – für Stimme B additiv Felder ergänzen. Live-Tests schreiben seit Task_08 nur in `tmp_path_factory`-Verzeichnisse.

## Umfang

**Gehört dazu:**

- `podcast.py`: `write_podcast_script(book, profile, figure_notes) -> PodcastScript` mit Sprecherrunden (Sprecher, Text, Stil). Rollen: Gastgeber (führt, fragt nach, fasst zusammen) und Fachperson (erklärt); Namen passend zur Buchsprache.
- Inhalt: Begrüßung mit Titel und Autor, inhaltstreue Aufbereitung des verarbeiteten Abschnitts, Abbildungen und Tabellen werden im Gespräch erklärt, kurzer Abschluss; nichts erfinden.
- Längenbegrenzung wie beim Hörbuch (Ziel rund drei Minuten).
- Vertonung mit zwei Stimmen: Aufteilung nur an Rundengrenzen, in jedem Teil dieselbe Sprecherzuordnung; Prüfung, Wiederholung und Fallback wie in Task_07.
- Stimmen manuell (`--voice-a`, `--voice-b`) oder automatisch; CLI: `--mode podcast`; eigener Zweig in der Pipeline; Ausgabe `podcast_script.json` und `.md`.

**Gehört nicht dazu:**

- Mehr als zwei Sprecher, Musik, Jingles, Geräusche.
- Web-Anbindung (Task_10/Task_11).

## Umsetzungsschritte

1. Datenmodell `PodcastScript` testgetrieben anlegen.
2. Dialogskript umsetzen (Prompt, Schema, Längenprüfung, Wiederholung).
3. Mehrsprecher-Aufruf im Client-Wrapper ergänzen und mit einem minimalen echten Aufruf bestätigen.
4. Aufteilung an Rundengrenzen und Vertonung umsetzen.
5. Pipeline-Zweig und CLI-Optionen anbinden; Live-Lauf mit `ebook.pdf`.

## Tests

Alle Tests dieses Tasks werden permanent in `tests/` im Hauptverzeichnis des Projekts abgelegt (siehe `AGENTS.md`).

- Mit Fake-Client: genau zwei Sprecher; Runden wechseln sich überwiegend ab; kein Teil schneidet eine Runde; jede Anfrage enthält beide Sprecher mit den gewählten Stimmen; gleiche Stimme für beide ergibt einen Fehler.
- Längenobergrenze greift; ungültige Antwort führt zu einer Wiederholung.
- Live (`-m live`): `convert ebook.pdf --mode podcast` ergibt eine MP3 von 1 bis 5 Minuten und ein Skript mit mindestens sechs Runden, in dem beide Sprecher vorkommen und Titel und Autor genannt werden.

## Akzeptanzkriterien

Der Task gilt erst als fertig, wenn alle Punkte erfüllt und durch Tests oder einen konkreten Befehl belegt sind:

- `uv run pytest` läuft grün; `uv run pytest -m live` für diesen Task läuft grün.
- `uv run book2audio convert ebook.pdf --mode podcast` erzeugt `output/<buch>/podcast.mp3` (abspielbar) und das Dialogskript.
- `--voice-a Puck --voice-b Kore` führt zu Anfragen mit genau diesen Stimmen (Test belegt das).

## Offene Fragen / Annahmen

- Annahme: Die Mehrsprecher-Form der Anfrage entspricht dem Bericht; Schritt 3 bestätigt sie real.

## Notizen zu diesem Task

Taskspezifische Informationen während der Arbeit hier festhalten. Taskübergreifendes gehört in `Roadmap/README.md`.

- **Probeaufruf (Schritt 3, vor dem Code):** zwei kurze Sätze („Hallo Ben, worum geht es heute?“ / „Um die Relativitätstheorie, Anna.“) mit `GeminiClient._synthesize(MODEL_TTS, [SpeechTurn(..., speaker="Anna"), SpeechTurn(..., speaker="Ben")], {"speakers": [{"speaker": "Anna", "voice": …}, {"speaker": "Ben", "voice": …}]})`. (1) Kore/Charon → HTTP 200, WAV 24 kHz mono, 4,9 s; Grundfrequenz erster Satz ≈ 224 Hz, zweiter ≈ 112 Hz (Sprecherwechsel bestätigt). (2) `de-de-podcaster-1`/`de-de-storyteller-3` → HTTP 200, WAV 3,9 s (≈ 148/122 Hz, beide männlich). Ergebnis: Aufrufform B5 bestätigt, Voice-Library-Stimmen im Mehrsprecher-Modus erlaubt → kein eingeschränkter Katalog nötig. Nachgetragen in `docs/research/gemini-api.md` (Nachtrag Task_09, Punkte 25–27).
- **Freigegebene Änderung bestehender Tests (Projektleiter):** `tests/test_pipeline_auto.py::test_podcast_mode_is_not_available_yet` durch `test_podcast_mode_is_available_now` ersetzt. Sonst wurde **kein** bestehender Test geändert (auch keine Signatur/Fixture); alle übrigen bestehenden Tests liefen unverändert grün.
- **Live-Aufrufe:** 2 Probeaufrufe (TTS, je ≈ 4 s Audio); `uv run pytest -m live tests/test_live_podcast.py -s` (1 vollständiger Lauf: 1 Analyse, 1 Auswahl, 1 Dialog, 2 TTS; 3 Tests grün, 49 s); `uv run pytest -m live tests/test_live_gemini.py tests/test_live_voice_choice.py` (6 Tests grün, 9 s; wegen geänderter gemeinsamer Bausteine, ohne Vertonung eines Buchs); Abnahmelauf (2. vollständiger Lauf). Danach `uv run pytest -m live` ohne die beiden Dateien mit vollständigen Läufen (`test_live_script.py`, `test_live_figures.py`: 11 Tests grün, 67 s). Insgesamt 20 von 23 Live-Tests grün; nur `test_live_convert.py` (3 Tests, vollständige Hörbuch-Umwandlung) wurde bewusst **nicht** ausgeführt (Kostenrahmen höchstens 2 vollständige Läufe; der Hörbuchpfad ist durch Standardtests abgedeckt und unverändert bis auf den gemeinsam genutzten Wiederholungsplan).
- **Live-Test-Lauf (Temp):** Auto-Mode → `de-de-podcaster-2` (Lena, Gastgeber) / `de-de-podcaster-1` (Jonas, Fachperson), Stil didaktisch; 16 Runden, 2.974 Zeichen (Ziel ≤ 3.143), 2 TTS-Anfragen (1.477/1.481 Zeichen, 90,7/90,0 s, je 1 Versuch), 3:02 min, 1,5 MB, keine Warnungen. Grundfrequenz Begrüßung ≈ 189 Hz, Erklärungen ≈ 107–123 Hz.
- **Abnahmelauf:** `uv run book2audio convert ebook.pdf --mode podcast --out output/ebook-podcast` (eigener Ordner, `output/ebook/audiobook.mp3` bleibt erhalten). Auto-Mode (Gemini): Jonas (Gastgeber) `de-de-podcaster-1`, Lena (Fachperson) `de-de-podcaster-2`, Stil didaktisch, Begründung „Für diesen Podcast über physikalische Revolutionen passen die beiden professionellen Podcast-Stimmen perfekt zusammen, da sie sich in Tonhöhe und Charakter optimal ergänzen. …“. 12 Runden, 2.685 Zeichen, 2 TTS-Anfragen (1.288/1.385 Zeichen, 79,3/91,4 s, je 1 Versuch), kein Ausweichmodell, kein Runde-für-Runde-Rückfall, keine Warnungen. `podcast.mp3`: 1.378.064 Byte, `miniaudio`: 172,25 s (2:52), 24.000 Hz, 1 Kanal; Spitze −2,3 dBFS, RMS −23,9 dBFS, längste Stille 1,06 s. Begrüßung nennt „Sieben kurze Lektionen über Physik von Carlo Rovelli“.

## Abschluss-Checkliste

Reihenfolge und Details stehen in `AGENTS.md`, Abschnitt "Abschluss- und Archivierungs-Workflow".

- [x] Falls vorhanden: "Research vorab" abgeschlossen und verlinkt (kein Abschnitt vorhanden; Probeaufruf in `docs/research/gemini-api.md` nachgetragen)
- [x] Alle Akzeptanzkriterien erfüllt, Tests liegen permanent in `tests/` und laufen grün
- [x] Abschnitt "Erkenntnisse für Folge-Agenten" unten ausgefüllt
- [x] Folge-Tasks und `Roadmap/README.md` geprüft und bei Bedarf angepasst
- [x] Datei ohne `RUN_` nach `Roadmap/Archiv/` verschoben

## Erkenntnisse für Folge-Agenten

- **Umgesetzt (und Abweichungen vom Plan):** `podcast.py` (`write_podcast_script(book, profile, figure_notes=None, *, client, speakers=None, max_ratio, hard_ratio, min_ratio) -> PodcastScript`, `podcast_speakers`, Schema `PodcastDraft`, `PodcastError`/`PodcastTooLongError`), Prompts `podcast_system.md`/`podcast.md`, Modelle `SpeakerRole` (`host`/`expert`), `ROLE_LABELS`, `PodcastSpeaker`, `PodcastTurn`, `PodcastScript`, `ResultSpeaker`; `LLMClient.synthesize_dialogue(turns, *, speakers, model=None)` in Protokoll, `GeminiClient` (mit Modell-Rückfall, lokale Prüfung `check_dialogue`) und `FakeLLMClient`; `tts.py` um `split_dialogue`, `synthesize_dialogue_chunks`, `synthesize_podcast`, `resolve_podcast_voices`, `PodcastSpeech`, `DialogueChunk/Line/Audio` erweitert (der Wiederholungsplan steckt jetzt in `_checked_attempts`, von Einzel- und Mehrsprecher-Pfad geteilt; `check_speech`/`plausible_duration_range` haben `turns=`); `voice_choice.choose_voice_and_style(..., second_voice=None)`, `fallback_choice(..., second_voice=None)`, öffentliches `podcast_partner`; Pipeline-Zweig (`ConvertOptions.second_voice`, Validator `_podcast_not_yet` entfernt, `podcast.mp3`, `podcast_script.json/.md`, `speech.json`/`result.json` additiv); CLI `--mode`, `--voice-a` (Alias von `--voice`), `--voice-b`. `rewrite.py`: `_check_notes`/`_render_blocks` öffentlich gemacht (`check_notes`, `render_blocks`), `text_warnings` herausgelöst – ohne Verhaltensänderung. **Abweichungen:** Abnahmelauf nach `output/ebook-podcast/` statt `output/ebook/` (Vorgabe des Projektleiters, damit das Hörbuch erhalten bleibt). Zusätzlich zum Plan ein Runde-für-Runde-Ausweichpfad mit Einzelstimmen (Vorgabe des Projektleiters). Die Längen-Untergrenze ist 50 % (`PODCAST_MIN_RATIO`) statt 75 %. Kein eingeschränkter Katalog für den Podcast nötig (Library-Stimmen live bestätigt).
- **Learnings & Stolpersteine:** (1) Mehrsprecher-TTS funktioniert genau in der Form aus B5, auch mit Voice-Library-IDs; Sprecherwechsel per Grundfrequenz messbar (einfaches Autokorrelations-Skript auf Zeitfenstern). (2) Eine Mehrsprecher-Anfrage mit ≈ 1.300–1.500 Zeichen und 5–9 Runden liefert ≈ 80–90 s Audio beim ersten Versuch; Gemini setzt die Pausen zwischen den Runden selbst. (3) Hydrogen hält die Dialogregeln (Begrüßung mit Titel/Autor, Quell-IDs für jeden Absatz, Abwechslung, keine Ziffern) in beiden Live-Läufen beim ersten Versuch ein; Länge 111–123 % der Quelle. (4) Test-PDFs aus einzeiligen Absätzen ergeben nur einen Absatz-Block – Fake-Dialoge aus den echten Block-IDs bauen. (5) Mit realistischem Gesprächsanteil (Begrüßung, Fragen, Abschluss) passt ein sehr kurzer Quelltext (unter ≈ 500 Zeichen) kaum unter 130 % – Fake-Testdaten entsprechend lang wählen.
- **Wichtige Entscheidungen und ihre Gründe:** Sprecher A = Gastgeber (`voice`), B = Fachperson (`second_voice`), Rollen im Code `host`/`expert`, damit die Stimmenzuordnung unabhängig vom Namen ist; Namen werden **nach** der Stimmenwahl aus Sprache und Stimmgeschlecht bestimmt (Lena/Jonas usw.) und im Prompt vorgegeben, damit Name und Stimme zusammenpassen; der Name ist zugleich die TTS-Sprecherbezeichnung. Abdeckungsprüfung über `source_block_ids` (jeder Absatz und jede erklärte Abbildung) statt Reihenfolgeprüfung – der Dialog darf verdichten, aber nichts auslassen. Titel/Autor in der Begrüßung als harte Prüfung (Akzeptanzkriterium). Dialog-Chunks bis 1.500 Zeichen (wenige große Anfragen; Wechsel klingen natürlicher als an Anfragegrenzen). Ausweichpfad nur bei verworfenen Antworten oder `GeminiRequestError`; Transport-/Überlastfehler bleiben beim Wrapper. Zwei manuelle Stimmen werden nicht auf Kontrast geprüft (manuelle Wahl hat Vorrang), nur auf Verschiedenheit.
- **Auswirkungen auf Folge-Tasks:** Task_10 (API: Modus, zwei Stimmen, 422-Fälle, Ergebnisfelder `speakers`/`second_voice`, Dateinamen aus `result.audio_file`/`files`, Fake-Standardantwort für `PodcastDraft`), Task_11 (zwei Stimmenfelder, Sprecher im Ergebnis-Screen, Skript-Ansicht aus `podcast_script.json`), Task_12 (Laufzeiten, Prüfkriterien, Live-Suite mit zwei vollständigen Läufen) ergänzt; `Roadmap/README.md` aktualisiert.
- **Hinweise zu Tests und Befehlen:** `uv run book2audio convert ebook.pdf --mode podcast [--voice-a Puck --voice-b Kore] [--style lebendig] [--out output/ebook-podcast]` (≈ 50 s, ≈ 3 min Audio). Live gezielt: `uv run pytest -m live tests/test_live_podcast.py -s` (zeigt Ausgabe und Dialogskript). Fake: `FakeLLMClient(structured_responses={PodcastDraft: {"turns": [...]}, PodcastVoiceChoiceAnswer: {...}})`; Aufrufe der Mehrsprecher-TTS stehen als `method == "synthesize_dialogue"` mit `kwargs["speakers"]` (Name → Stimme) und `kwargs["turns"]` in `fake.calls`. Unter Git Bash `PYTHONIOENCODING=utf-8` setzen.
