# Task_08: Auto-Mode für Stil und Stimme

> ## ⚠️ PFLICHT – BEVOR DU IRGENDETWAS ANDERES TUST
>
> 1. **Lies als Allererstes die Datei `AGENTS.md` im übergeordneten Ordner `Roadmap/`** (von hier: `../AGENTS.md`) und befolge sie strikt.
> 2. **Deine allererste Aktion** ist, diese Datei in `RUN_Task_08.md` umzubenennen, um den Task als laufend zu markieren. Das passiert **noch bevor irgendein Code geschrieben** wird.

## Ziel

Im Auto-Mode wählt die App Stil und Stimme selbst passend zu Inhalt und Ton des Buchs, begründet die Wahl und verwendet sie. Manuelle Angaben haben weiterhin Vorrang.

## Kontext & Abhängigkeiten

- **Voraussetzung:** Task_07 ist archiviert (Katalog, Pipeline, `convert`).
- **Relevantes Vorwissen:** Buchanalyse aus Task_05, Stimmen- und Stilkatalog aus Task_07.
- **Hinweis aus Task_05:** `BookProfile` (`output/<buch>/profile.json`, `book2audio.models.BookProfile`) hat `language` (BCP 47, normalisiert, z. B. `de`), `genre`, `is_nonfiction`, `subject` (oder `None`), `tone`, `audience`, `summary` – Freitexte in der Sprache des Buchs. Beim Beispielbuch: `de`, „Populärwissenschaftliches Sachbuch“, Sachbuch, Physik, Ton etwa „erzählend, verständlich, fasziniert“. Für die strukturierte Auswahl `book2audio.llm.generate_validated(client, prompt, Schema, validate=…)` nutzen (genau eine Wiederholung bei ungültiger Antwort; eigene Prüfung, z. B. „Stimme im Katalog“, wirft `InvalidAnswerError`). Prompts als Dateien (`prompts/<zweck>.md`, `render_prompt(name, **werte)` mit Platzhaltern in doppelten geschweiften Klammern).

- **Hinweis aus Task_07:** Katalog in `book2audio.voices`: `VOICES` (`Voice`: `id`, `name`, `gender`, `pitch`, `persona`, `description` deutsch, `language` (`None` = mehrsprachig, `de-DE` bei Library-Stimmen), `source` `classic|library`), `STYLE_PRESETS` (`StylePreset`: `id`, `label`, `description`, `instruction`), `resolve_voice` (wirft `UnknownVoiceError` mit `suggestions` – geeignet für die Prüfung „Stimme im Katalog“), `resolve_style`, `catalog()` (JSON, auch für den Prompt). Der Parameter `catalog` von `choose_voice_and_style` kann einfach `voices.VOICES`/`STYLE_PRESETS` sein. Die Wahl sollte möglichst ein Preset sein (kurze, erprobte Anweisung; Stil steht identisch in jedem TTS-Aufruf). **CLI:** `convert` hat derzeit `--voice`/`--style` mit festen Standardwerten (`config.DEFAULT_VOICE` Kore, `DEFAULT_STYLE` warm-erzählend); für „Auto-Mode, wenn weder `--voice` noch `--style` gesetzt ist“ die Optionen auf `None` umstellen und bestehende Tests beachten (`tests/test_cli_convert.py` setzt beide ausdrücklich oder prüft nur Erfolg). **Pipeline:** `pipeline.ConvertOptions` hat `extra="forbid"` und Felder `mode`, `voice`, `style`, `output_format`, `output_dir` – additiv z. B. `auto: bool` ergänzen; die Auswahl gehört zwischen Analyse und Vertonung (Stimme/Stil werden heute vor dem Einlesen aufgelöst; im Auto-Mode erst nach der Analyse). `models.ConversionResult` hat `voice`, `voice_name`, `style` (Preset-ID oder `None`), `style_label`, `style_instruction` – Begründung und Auswahlart additiv ergänzen (z. B. `choice_reason`, `auto`). Die Schrittliste `STEPS` bleibt unverändert (Design: sechs Schritte); die Auswahl läuft im Schritt „Analyse“ mit.

## Umfang

**Gehört dazu:**

- `choose_voice_and_style(profile, catalog, mode) -> VoiceChoice`: Auswahl per Gemini mit strukturierter Ausgabe, ausschließlich aus dem Katalog, mit kurzer Begründung; im Podcast-Modus zwei kontrastierende Stimmen.
- Regelbasierte Rückfallebene, wenn die Antwort ungültig ist (z. B. Sachbuch: sachlich-klare Erzählstimme).
- Buchanalyse bei Bedarf um die dafür nötigen Merkmale ergänzen (Stimmung, Tempo, Erzählhaltung).
- CLI: Auto-Mode ist Standard, wenn weder `--voice` noch `--style` gesetzt ist; `--auto` erzwingt ihn; einzelne manuelle Angaben überschreiben nur ihren Teil.
- Wahl und Begründung stehen in `result.json` und in der CLI-Ausgabe.

**Gehört nicht dazu:**

- Neue Stimmen oder Stile (Katalog aus Task_07).
- Podcast-Skript und Mehrsprecher-Vertonung (Task_09); hier entsteht nur die Stimmenauswahl dafür.

## Umsetzungsschritte

1. Datenmodell `VoiceChoice` und die Rückfallregeln testgetrieben umsetzen.
2. Auswahl per Gemini umsetzen (Prompt mit Profil und Katalog, Schema mit festen Auswahlwerten).
3. In Pipeline und CLI einbinden; Vorrang manueller Angaben umsetzen.
4. Live-Lauf mit `ebook.pdf`; Wahl und Begründung prüfen.

## Tests

Alle Tests dieses Tasks werden permanent in `tests/` im Hauptverzeichnis des Projekts abgelegt (siehe `AGENTS.md`).

- Mit Fake-Client: gültige Auswahl wird übernommen; unbekannter Stimmenname führt zur Rückfallregel; manuelle Stimme mit automatischem Stil und umgekehrt; im Podcast-Modus zwei verschiedene Stimmen.
- Rückfallregeln: je Gattung ein erwartetes Ergebnis.
- Live (`-m live`) mit `ebook.pdf`: Stimme stammt aus dem Katalog, der Stil gehört zu den für Sachbücher vorgesehenen Presets, die Begründung ist nicht leer und nennt einen Bezug zum Buch.

## Akzeptanzkriterien

Der Task gilt erst als fertig, wenn alle Punkte erfüllt und durch Tests oder einen konkreten Befehl belegt sind:

- `uv run pytest` läuft grün; `uv run pytest -m live` für diesen Task läuft grün.
- `uv run book2audio convert ebook.pdf` (ohne Stimme und Stil) erzeugt eine MP3 und nennt gewählte Stimme, Stil und Begründung; dieselben Angaben stehen in `result.json`.
- `--voice Kore` ohne `--style` nutzt Kore und wählt nur den Stil automatisch (Test belegt das).

## Offene Fragen / Annahmen

Keine.

## Notizen zu diesem Task

Taskspezifische Informationen während der Arbeit hier festhalten. Taskübergreifendes gehört in `Roadmap/README.md`.

- **Semantik der Optionen (Entscheidung im Task):** `voice`/`style` = `None` → automatisch; eine einzelne Angabe legt nur ihren Teil fest. `--auto` ist der Standard (ausdrücklich angebbar); als Gegenstück gibt es `--manual` (`ConvertOptions.auto=False`), das für fehlende Teile die Design-Vorauswahl Kore / warm-erzählend nimmt – sonst wäre `--auto` wirkungslos gewesen. `style=""` bleibt „ausdrücklich kein Stil“ (manuell).
- **Freigegebene Änderung bestehender Tests:** nur `tests/test_pipeline.py::test_options_defaults_and_validation` (prüfte die festen Standardwerte → jetzt `None`). Live-Tests `test_live_convert.py`, `test_live_script.py`, `test_live_figures.py`: nur Ausgabepfade auf `tmp_path_factory` + `--out` umgestellt (Zusatzauftrag), Prüfungen unverändert. Alle anderen bestehenden Pipeline-/CLI-Tests ohne Stimme/Stil laufen jetzt im Auto-Mode über die Rückfallregel (der Fake hat keine Antwort für `VoiceChoiceAnswer` → `LookupError` → Regel) und bestehen unverändert.
- **Live-Aufrufe (alle Textaufrufe Flash-Lite bzw. wie in den bestehenden Tests):** (1) `uv run pytest -m live tests/test_live_voice_choice.py -s` einzeln: 1 Analyse + 2 Auswahlen; (2) Abnahmelauf `uv run book2audio convert ebook.pdf`: 1 Analyse + 1 Auswahl + 1 Skript + 7 TTS; (3) gesamte Live-Suite einmal (20 Tests grün, 107 s): `test_live_gemini` 1 TTS + 2 Text, `test_live_figures` 1 + 3 Vision + 1, `test_live_script` 3, `test_live_convert` 1 + 1 + 7 TTS (beide Teile manuell, keine Auswahl), `test_live_voice_choice` 3. Zusammen ≈ 36 Aufrufe, davon 15 TTS; **2 vollständige Läufe** (Abnahmelauf + `test_live_convert`).
- **Abnahmelauf** (`uv run book2audio convert ebook.pdf`, ohne Stimme/Stil): Analyse-Detail „Populärwissenschaftliches Sachbuch · Stimme Sadaltager, Stil warm-erzählend“; Ausgabe „Auswahl: Auto-Mode (Gemini) – Stimme automatisch, Stil automatisch“ und „Begründung: Für dieses populärwissenschaftliche Sachbuch über die Physik passt der Stil warm-erzählend perfekt, um den faszinierenden und zugänglichen Ton zu tragen. Die Stimme von Sadaltager bringt als kundiger Educational Tutor die nötige Kompetenz und Ruhe mit, um physikalische Revolutionen verständlich zu vermitteln.“; `output/ebook/audiobook.mp3` 1.303.760 Byte, 162,9 s (2:43), 7 TTS-Anfragen, kein Rückfall, keine Warnungen; `result.json`: `auto` true, `choice_source` `gemini`, `choice_reason` wie oben, `manual` []; `voice_choice.json` geschrieben. Danach Gegenregel gegen englische Persona-Begriffe im Prompt ergänzt.
- **Live-Auswahl im Test (einzeln):** `ebook.pdf` → Sadaltager / warm-erzählend, „Für dieses populärwissenschaftliche Sachbuch über Physik passt die kundige und ruhige Stimme von Sadaltager perfekt. Der warme und erzählende Stil transportiert den faszinierten und zugänglichen Ton ideal zu naturwissenschaftlich Interessierten ohne Vorkenntnisse.“ Krimi-Profil (handgebaut) → Algenib / dramatisch, „Die raue und geerdete Stimme passt perfekt zum düsteren und spannungsgeladenen Kriminalroman über den müden Kommissar im Hafen. Der dramatische Stil unterstützt die beklemmende Atmosphäre und das temporeiche Finale ideal.“

## Abschluss-Checkliste

Reihenfolge und Details stehen in `AGENTS.md`, Abschnitt "Abschluss- und Archivierungs-Workflow".

- [x] Falls vorhanden: "Research vorab" abgeschlossen und verlinkt (kein Abschnitt vorhanden)
- [x] Alle Akzeptanzkriterien erfüllt, Tests liegen permanent in `tests/` und laufen grün
- [x] Abschnitt "Erkenntnisse für Folge-Agenten" unten ausgefüllt
- [x] Folge-Tasks und `Roadmap/README.md` geprüft und bei Bedarf angepasst
- [x] Datei ohne `RUN_` nach `Roadmap/Archiv/` verschoben

## Erkenntnisse für Folge-Agenten

- **Umgesetzt (und Abweichungen vom Plan):** `voice_choice.py` (`choose_voice_and_style(profile, catalog, mode, *, client, voice=None, style=None)`, `fallback_choice`, `classify_book`/`BookKind`, `FALLBACK_RULES`, `SUITABLE_STYLES`, `offered_voices`, `Catalog`, Schemas `VoiceChoiceAnswer`/`PodcastVoiceChoiceAnswer`), Prompts `voice_choice_system.md`/`voice_choice.md`, Modelle `VoiceChoice`, `ChoiceSource`, `ConversionMode.PODCAST` (bis Task_09 von `ConvertOptions` abgelehnt), `ConversionResult` additiv `auto`/`choice_source`/`choice_reason`/`manual`, `BookProfile` additiv optional `narration`/`pace` (Analyse-Prompt ergänzt), Pipeline (Auswahl im Schritt `analyze`, `voice_choice.json`, Warnung bei Rückfallregel), CLI (`--voice`/`--style` ohne Standard, `--auto/--manual`, Zeilen „Auswahl:“ und „Begründung:“, `voices` nennt den Auto-Mode), Fake-Lookup über Basisklassen, Live-Tests auf Temp-Verzeichnisse umgestellt (Zusatzauftrag). Abweichungen: eigenes Modul `voice_choice.py` statt Erweiterung von `voices.py` (Katalog bleibt schlank); `--manual` als Gegenstück zu `--auto` ergänzt; die Auswahl fängt **jede** Ausnahme (nicht nur `GeminiError`), weil der Lauf laut Vorgabe nie an ihr scheitern darf.
- **Learnings & Stolpersteine:** (1) Pydantic erzeugt für `Literal["Kore"]` (ein Wert) `const` statt `enum` – deshalb `Annotated[str, AfterValidator, WithJsonSchema({"enum": …})]`. (2) Ein zur Laufzeit gebautes Schema ist in jedem Aufruf eine neue Klasse; der Fake findet Antworten daher jetzt über `schema.__mro__`. (3) Flash-Lite hält das `enum` zuverlässig ein (4 von 4 Aufrufen gültig beim ersten Versuch), Begründungen ≈ 250–300 Zeichen, übernimmt aber englische Persona-Begriffe, wenn man es nicht verbietet. (4) Für Rovelli wählt Gemini `warm-erzählend` statt `sachlich-klar` – passend zu „erzählend, fasziniert“; deshalb zählt `warm-erzählend` in `SUITABLE_STYLES` zu den Sachbuch-Stilen. (5) Python unter Windows schreibt Textdateien mit CRLF – Skript-Ersetzungen in Dateien binär bzw. mit LF schreiben.
- **Wichtige Entscheidungen und ihre Gründe:** Auswahl mit `MODEL_FAST` (kleiner Klassifikationsaufruf, Qualität live ausreichend). Feste Auswahlwerte im Schema statt nur lokaler Prüfung (das Modell kann nichts außerhalb des Katalogs nennen; ungültige Werte führen trotzdem zur einen Wiederholung). Manuelle Teile stehen als einziger Wert im Schema und werden unabhängig von der Antwort übernommen. Rückfallregeln nur mit mehrsprachigen klassischen Stimmen (passen zu jeder Buchsprache). Podcast-Kontrast = anderes Geschlecht **oder** andere Tonhöhe (lokal geprüft). `SUITABLE_STYLES` nur als Leitlinie, nicht als harte Prüfung, damit die Gattungserkennung per Stichwort Gemini nicht überstimmt. Keine neue Schritt-ID (Design: sechs Schritte); Auswahl als Teil von „Analyse“ mit eigenem Fortschrittsereignis.
- **Auswirkungen auf Folge-Tasks:** Hinweise in Task_09 (Podcast-Auswahl, `second_voice`-Parameter ergänzen, Validator `_podcast_not_yet` und zugehörigen Test entfernen, Katalog ggf. auf klassische Stimmen beschränken), Task_10 (Optionen-Semantik, im Auto-Mode keine Stimme/keinen Stil senden, Ergebnisfelder, `voice_choice.json`, Fake fällt auf Regel zurück), Task_11 („So wurde vertont“ aus `choice_reason`/`choice_source`/`manual`), Task_12 (Live-Tests in Temp, Prüfkriterien Auto-Mode) ergänzt.
- **Hinweise zu Tests und Befehlen:** Fake: `FakeLLMClient(structured_responses={VoiceChoiceAnswer: {"voice": …, "style": …, "reason": …}})` (bzw. `PodcastVoiceChoiceAnswer` mit `second_voice`); das eingeschränkte Schema eines Aufrufs steht in `call.kwargs["schema"]`, `model_json_schema()["properties"]["voice"]["enum"]` zeigt die angebotenen IDs. Live ohne Vertonung: `uv run pytest -m live tests/test_live_voice_choice.py -s` (3 kleine Aufrufe, ≈ 5 s). Abnahme: `uv run book2audio convert ebook.pdf` (Auto-Mode), `--voice Kore` (nur Stil automatisch), `--manual`. Unter Git Bash `PYTHONIOENCODING=utf-8` setzen.
