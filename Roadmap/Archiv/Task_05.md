# Task_05: Buchanalyse und sprechbare Hörbuchfassung

> ## ⚠️ PFLICHT – BEVOR DU IRGENDETWAS ANDERES TUST
>
> 1. **Lies als Allererstes die Datei `AGENTS.md` im übergeordneten Ordner `Roadmap/`** (von hier: `../AGENTS.md`) und befolge sie strikt.
> 2. **Deine allererste Aktion** ist, diese Datei in `RUN_Task_05.md` umzubenennen, um den Task als laufend zu markieren. Das passiert **noch bevor irgendein Code geschrieben** wird.

## Ziel

Aus dem Dokumentmodell entstehen per Gemini eine Buchanalyse (Sprache, Gattung, Sach-/Fachbuch, Ton) und ein Hörbuchskript: ein inhaltstreuer, gut sprechbarer Text in Segmenten. Das Skript ist die Grundlage der Vertonung; ohne diesen Schritt würde die Stimme Fußnoten, Abkürzungen und Layoutreste vorlesen.

## Kontext & Abhängigkeiten

- **Voraussetzung:** Task_04 ist archiviert (alle Formate liefern das Dokumentmodell).
- **Relevantes Vorwissen:** `docs/research/gemini-api.md` (Modellwahl, strukturierte Ausgabe, Stil-Tags der TTS); Client-Wrapper und Fake-Client aus Task_02; Dokumentmodell aus Task_03.
- **Hinweis aus Task_02:** `LLMClient.generate_structured(prompt, Schema, …)` liefert ein validiertes Pydantic-Objekt (verschachtelte Schemas live bestätigt). Bei ungültigem JSON wirft der Wrapper sofort `GeminiInvalidResponseError` **ohne** Wiederholung – die geforderte „genau eine Wiederholung“ setzt dieser Task selbst um. Prompts als Dateien unter `src/book2audio/prompts/` (Verzeichnis existiert noch nicht).
- **Hinweis aus Task_03:** `load_book(path, output_dir)` liefert das gekürzte `Book` (Modell und Felder: `docs/architecture.md`, Abschnitt „Dokumentmodell“); `book.body_text()` ist der Fließtext (≤ 2.500 Zeichen), Block-IDs (`b0001` …) eignen sich als Quellbezug der Segmente. Längenvergleich gegen `book.body_chars`.
- **Hinweis aus Task_04 (ersetzt die frühere Titelei-Annahme):** `load_book` überspringt die Titelei bereits lokal (Titelseite, Klappentext, Autorenvita, Inhaltsübersicht, Impressum vorne). Bei allen drei Beispielbüchern beginnt der Fließtext mit „Vorwort“ (zwei Absätze), dann die Überschrift der ersten Lektion und deren erste zwei Absätze; Ende an einer Satzgrenze (≈ 2.420 Zeichen). Das Skript muss also **keine** Titelei-, Inhaltsverzeichnis- oder Impressumsreste mehr entfernen; die Ansage mit Titel und Autor nimmt beides aus `book.title`/`book.author` (der Text enthält sie nicht mehr). `book.main_text_start` nennt den Startabschnitt. Unterschied der Formate: PDF und EPUB liefern die Überschrift „Erste Lektion Die schönste der Theorien“ als **eine** Überschrift, MOBI als **zwei** („Erste Lektion“, „Die schönste der Theorien“). Block-IDs beginnen nicht bei `b0001` (z. B. `b0026`), weil die Titelei mitgezählt wird. Anführungszeichen im Text sind « ».

## Umfang

**Gehört dazu:**

- `analyze.py`: `analyze_book(book) -> BookProfile` mit strukturierter Ausgabe (Sprache, Gattung, Sach-/Fachbuch ja/nein, Fachgebiet, Ton/Stimmung, Zielgruppe, Kurzcharakteristik).
- `rewrite.py`: `write_audiobook_script(book, profile, figure_notes=None) -> Script` mit Segmenten (Art: Ansage, Überleitung/Überschrift, Erzähltext, Abbildung, Tabelle; Text; Bezug auf Quellblöcke).
- Regeln der Hörbuchfassung: Sprache des Buchs beibehalten; inhaltstreu (nichts erfinden, nichts Wesentliches streichen); Abkürzungen, Zahlen, Einheiten, Formeln und Sonderzeichen ausschreiben; Fußnotenzeichen, Querverweise, URLs, ISBN, Impressum und Seitenzahlen weglassen oder sprechbar umformulieren; Klammern und Aufzählungen in Sätze auflösen; Überschriften als gesprochene Übergänge; kurze Ansage mit Titel und Autor; Pausen-Tags sparsam und nur in der dokumentierten Form.
- Längenbegrenzung: Das Skript darf die Quelllänge nicht wesentlich überschreiten (Obergrenze konfigurierbar, Standard 130 %), damit die Vertonung bei rund drei Minuten bleibt.
- Prompts als eigene Dateien unter `src/book2audio/prompts/`.
- Ausgabe `profile.json`, `script.json` und `script.md`; CLI: `book2audio script <Datei>`.

**Gehört nicht dazu:**

- Auswertung von Abbildungen und Tabellen (Task_06); bis dahin werden Abbildungs- und Tabellenblöcke im Skript ausgelassen.
- Podcast-Dialog (Task_09), Vertonung (Task_07), Stil-/Stimmenwahl (Task_08).

## Umsetzungsschritte

1. Datenmodelle für Profil und Skript testgetrieben anlegen.
2. Analyse umsetzen (Prompt, Schema, Validierung, eine Wiederholung bei ungültiger Antwort).
3. Umschreiben umsetzen (Prompt mit Regeln, Schema, Längenprüfung, Wiederholung).
4. Dateiausgabe und CLI-Befehl `script` anbinden.
5. Live-Lauf mit `ebook.pdf`; Skript lesen und die Regeln prüfen; Prompt nachschärfen.

## Tests

Alle Tests dieses Tasks werden permanent in `tests/` im Hauptverzeichnis des Projekts abgelegt (siehe `AGENTS.md`).

- Mit Fake-Client: Der Prompt enthält Buchtext und Profil; gültige Antwort wird übernommen; ungültige Antwort führt zu genau einer Wiederholung, danach zu einem Fehler; Segmentreihenfolge bleibt erhalten; die Längenobergrenze greift.
- Live (`-m live`) mit `ebook.pdf`: Profil erkennt Deutsch und Sachbuch; das Skript ist deutsch, enthält keine ISBN, keine URL, kein „Copyright“-Impressum, liegt innerhalb der Längenobergrenze und nennt Titel und Autor in der Ansage.

## Akzeptanzkriterien

Der Task gilt erst als fertig, wenn alle Punkte erfüllt und durch Tests oder einen konkreten Befehl belegt sind:

- `uv run pytest` läuft grün; `uv run pytest -m live` für diesen Task läuft grün.
- `uv run book2audio script ebook.pdf` schreibt `profile.json`, `script.json` und `script.md`.
- Stichprobe im Live-Skript (in den Notizen dokumentiert): keine Abkürzungen wie „z. B.“ oder „S. 12“, keine Ziffern-Einheiten-Kürzel, keine Layoutreste.

## Offene Fragen / Annahmen

- Annahme: Für die Analyse genügt das günstige Modell, für das Umschreiben wird das Qualitätsmodell genutzt (IDs in `config.py`, Begründung in `docs/research/gemini-api.md`). Bei schwacher Qualität das Modell wechseln und begründen.

## Notizen zu diesem Task

Taskspezifische Informationen während der Arbeit hier festhalten. Taskübergreifendes gehört in `Roadmap/README.md`.

- **Live-Läufe (12.12.2026):** insgesamt 12 Gemini-Textaufrufe für diesen Task (3 × `script ebook.pdf` beim Nachschärfen = 6, 1 fehlgeschlagener Versuch mit dem formeldichten Absatz = 2, 1 Testlauf des realistischen Absatzes = 1, abschließend `pytest -m live` = 3 aus diesem Task) plus die 3 vorhandenen Live-Aufrufe aus Task_02. Jeder Lauf verarbeitete höchstens die 2.418 Zeichen des Fensters.
- **Nachschärfen des Prompts (3 Iterationen mit `ebook.pdf`):**
  1. Erster Lauf inhaltlich einwandfrei und vollständig, aber Pausen-Tags am Segmentrand („Sieben kurze Lektionen über Physik, von Carlo Rovelli. <short pause>“, „<long pause> Erste Lektion. …“). → Regel „Pausen zwischen Segmenten setzt die Vertonung; nie am Segmentanfang/-ende“ plus lokale Entfernung (`strip_edge_pauses`).
  2. Zweiter Lauf: aus «schönsten der Theorien» wurde „der **sogenannten** schönsten der Theorien“ – eine distanzierende Wertung, die der Autor nicht meint; ausgelöst durch mein Beispiel „sogenannt“ in der Anführungszeichen-Regel. → Regel geändert: Anführungszeichen einfach weglassen, nie wertende/distanzierende Wörter einfügen.
  3. Dritter Lauf: „Die erste Lektion ist der schönsten der Theorien gewidmet, der Allgemeinen Relativitätstheorie von Albert Einstein.“ – inhaltstreu.
- **Befund des finalen Live-Skripts `ebook.pdf` (Satz für Satz gegen `book.json` gelesen):** 7 Segmente (Ansage; „Vorwort.“; b0027; b0028; „Erste Lektion. Die schönste der Theorien.“; b0030; b0031), 2.488 Zeichen bei 2.418 Quelle (Grenze 3.143), keine Warnungen. Alle Sätze vorhanden, in Originalreihenfolge, nichts hinzugefügt, nichts zusammengefasst; Wortlaut fast unverändert, weil Rovellis Text bereits gut hörbar ist. Änderungen: « » entfallen („die Annalen der Physik“), „1905“ → „neunzehnhundertfünf“, die zweiteilige Überschrift wird zu „Erste Lektion. Die schönste der Theorien.“ Auszug: „Nur wenige Jahre später, neunzehnhundertfünf, schickt er drei Artikel an die damals renommierteste wissenschaftliche Zeitschrift, die Annalen der Physik.“ Keine ISBN, keine URL, kein Impressum, keine Ziffern, keine Abkürzungen, keine Layoutreste.
- **Stichprobe mit Abkürzungen/Zahlen/Einheiten (synthetischer Absatz im Live-Test, weil das Fenster von `ebook.pdf` fast keine enthält):** „vgl. S. 12“ entfällt; „(1796–1832)“ → „der von siebzehnhundertsechsundneunzig bis achtzehnhundertzweiunddreißig lebte“; „z. B. zwischen 120 °C und 20 °C … ca. 25 %“ → „zum Beispiel zwischen hundertzwanzig Grad Celsius und zwanzig Grad Celsius … circa fünfundzwanzig Prozent“; „d. h.“ → „das heißt“. Keine Abkürzungen, keine Ziffern-Einheiten-Kürzel, keine Klammern.
- **Abweichung beim synthetischen Live-Test:** Die erste Fassung (Formel η = 1 − T₂/T₁, sechs Zahlen, km/h in 333 Zeichen) scheiterte an der 130-%-Grenze: ausgeschrieben ≈ 538 Zeichen (162 %), der zweite Versuch 433 statt höchstens 432 → `ScriptTooLongError`. Das ist kein Modellfehler, sondern ein echter Zielkonflikt zwischen „nichts weglassen“ und der Längengrenze bei formeldichtem Text. Der (neue, noch nie grüne) Test wurde deshalb auf buchähnliche Prosa mit eingestreuten Abkürzungen/Zahlen umgestellt; die Grenze blieb unverändert (Vorgabe), das Risiko steht in README und `docs/research/gemini-api.md`. Zusätzlich nennt die Wiederholungsmeldung jetzt den genauen Überschuss („… also N Zeichen zu viel“).

## Abschluss-Checkliste

Reihenfolge und Details stehen in `AGENTS.md`, Abschnitt "Abschluss- und Archivierungs-Workflow".

- [x] Falls vorhanden: "Research vorab" abgeschlossen und verlinkt (kein solcher Abschnitt)
- [x] Alle Akzeptanzkriterien erfüllt, Tests liegen permanent in `tests/` und laufen grün
- [x] Abschnitt "Erkenntnisse für Folge-Agenten" unten ausgefüllt
- [x] Folge-Tasks und `Roadmap/README.md` geprüft und bei Bedarf angepasst
- [x] Datei ohne `RUN_` nach `Roadmap/Archiv/` verschoben

## Erkenntnisse für Folge-Agenten

- **Umgesetzt (und Abweichungen vom Plan):** `analyze.py` (`analyze_book(book, *, client) -> BookProfile`, `MODEL_FAST`), `rewrite.py` (`write_audiobook_script(book, profile, figure_notes=None, *, client, max_ratio, min_ratio) -> Script`, `MODEL_TEXT`), Modelle `BookProfile`, `Script`, `ScriptSegment`, `SegmentKind`, `SEGMENT_LABELS` in `models.py`, `llm/structured.py` (`generate_validated` mit genau einer Wiederholung, `InvalidAnswerError`), Prompt-Paket `prompts/` (`analyze_system.md`, `analyze.md`, `rewrite_system.md`, `rewrite.md`, `load_prompt`/`render_prompt`), `config.MAX_SCRIPT_RATIO = 1.3`/`MIN_SCRIPT_RATIO = 0.75`, CLI `book2audio script <Datei> [--out]` → `book.json`, `profile.json`, `script.json`, `script.md`. Über den Plan hinaus: `client` als Keyword-Parameter (Signatur aus dem Task plus `client=`), Untergrenze 75 % gegen Zusammenfassen, harte Prüfungen auf Vollständigkeit/Reihenfolge/IDs/Sprechtext, weiche Sprechbarkeitswarnungen (`Script.warnings`), Entfernen von Pausen-Tags am Segmentrand, Antwortfolgen im `FakeLLMClient`, zweiter Live-Test mit synthetischem Absatz (Abkürzungen, Zahlen, Einheiten). Datenmodelle liegen in `models.py` statt in den Stufenmodulen, weil Task_07/10/11 sie lesen.
- **Learnings & Stolpersteine:** (1) Rovellis Text ist schon gut hörbar; ein guter Prompt muss vor allem verhindern, dass das Modell „verbessert“ – Beispiele im Prompt werden wörtlich übernommen (das Beispiel „sogenannt“ erzeugte sofort eine Wertung). (2) Hydrogen setzt ohne Regel Pausen-Tags an Segmentränder. (3) Formeldichte Absätze brauchen ausgeschrieben ≈ 160 % – mit der 130-%-Grenze unvereinbar (siehe Notizen). (4) Hydrogen braucht mit Standard-Thinking 8–10 s, bei dichten Texten bis ≈ 50 s (zwei Versuche). (5) Strukturierte Antworten kamen in allen Läufen beim ersten Versuch als gültiges JSON; die Wiederholung griff nur bei der eigenen Längenprüfung. (6) Die Ansage nimmt Titel/Autor aus den Metadaten, das Modell formuliert „<Titel>, von <Autor>.“
- **Wichtige Entscheidungen und ihre Gründe:** Harte Prüfungen nur dort, wo ein Fehler die Vertonung verdirbt oder Inhalt verloren geht (Struktur, Vollständigkeit, Reihenfolge, Markup/Klammern/fremde Tags/URL/ISBN, Länge); Ziffern/Abkürzungen/Sonderzeichen nur als Warnung, damit ein einzelnes übersehenes Kürzel nicht den ganzen Lauf scheitern lässt. Längenzählung über den kompletten Skripttext inklusive Ansage (einfach, prüfbar: `script_chars <= max_chars`). Quelle für die Grenze = Fließtext + Abbildungs-Erklärungen. Segment-IDs lokal vergeben (stabil, nicht vom Modell abhängig). Analyse mit dem günstigen Modell genügt (Profil in allen Läufen korrekt); Umschreiben mit Hydrogen ohne gesenktes Thinking, weil Qualität der Kern ist und die Kosten pro Lauf im Cent-Bereich liegen.
- **Auswirkungen auf Folge-Tasks:** Hinweise in Task_06 (Form von `figure_notes`, Prüfung, Länge, Prompt-Ergänzung für Überleitungen), Task_07 (Skriptformat, Pausen zwischen Segmenten setzt die Vertonung, Segment = Chunk-Grenze, Pipeline-Bausteine), Task_08 (Profilfelder, `generate_validated`), Task_09 (Muster `rewrite.py`, Untergrenze für Dialog überdenken), Task_10 (Fake-Betrieb braucht Standardantworten für `BookProfile`/`ScriptDraft`), Task_11 (Segmentarten/Bezeichnungen, Pausen-Tags in der Ansicht), Task_12 (Sprach-/Längenprüfung) ergänzt.
- **Hinweise zu Tests und Befehlen:** Fake-Tests: `FakeLLMClient(structured_responses={ScriptDraft: [GeminiInvalidResponseError("x"), gute_antwort]})`; für CLI-Tests die Block-IDs vorher mit `load_book` ermitteln (`tests/test_cli_script.py::answers_for`). Live: `uv run pytest -m live tests/test_live_script.py -s` (3 Textaufrufe, Ergebnis in `output/ebook/`, synthetisches Skript sichtbar mit `-s`). Manuell: `uv run book2audio -v script ebook.pdf` und `output/ebook/script.md` lesen. Unter Git Bash `PYTHONIOENCODING=utf-8` setzen.
