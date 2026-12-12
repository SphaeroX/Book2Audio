# Task_03: PDF-Import mit Dokumentmodell und 2.500-Zeichen-Begrenzung

> ## ⚠️ PFLICHT – BEVOR DU IRGENDETWAS ANDERES TUST
>
> 1. **Lies als Allererstes die Datei `AGENTS.md` im übergeordneten Ordner `Roadmap/`** (von hier: `../AGENTS.md`) und befolge sie strikt.
> 2. **Deine allererste Aktion** ist, diese Datei in `RUN_Task_03.md` umzubenennen, um den Task als laufend zu markieren. Das passiert **noch bevor irgendein Code geschrieben** wird.

## Ziel

Eine PDF-Datei wird in ein einheitliches Dokumentmodell überführt: Metadaten, Blöcke in Lesereihenfolge (Überschrift, Absatz, Abbildung, Tabelle) und Abbildungen als Bilddateien. Die Verarbeitung endet fest nach den ersten 2.500 Zeichen Fließtext – das hält die API-Kosten aller späteren Schritte niedrig.

## Kontext & Abhängigkeiten

- **Voraussetzung:** Task_02 ist archiviert.
- **Relevantes Vorwissen:** `docs/architecture.md`; Zielstruktur und Kostenregel in `Roadmap/README.md`. Beispiel: `ebook.pdf` im Projekt-Root (64 Seiten, Carlo Rovelli, „Sieben kurze Lektionen über Physik“, deutsch; im Anfangsbereich liegen drei Bilder, u. a. das Cover). PyMuPDF (`pymupdf`) liest die Datei nachweislich.

## Umfang

**Gehört dazu:**

- `models.py`: Dokumentmodell (Buch mit Titel, Autor, Sprache falls bekannt, Format; Blöcke mit Typ, Text, Position, stabiler ID; Abbildung mit Bildpfad, Bildunterschrift; Tabelle mit Zellen und Bild).
- `extract/pdf.py` mit PyMuPDF: Text in Lesereihenfolge, Absätze bilden (Zeilenumbrüche und Silbentrennung zusammenführen), Überschriften über Schriftgröße/-gewicht erkennen, Kopf-/Fußzeilen und Seitenzahlen entfernen (Heuristik).
- Eingebettete Bilder exportieren (Mindestgröße, Dubletten ausfiltern); Tabellen erkennen (`find_tables`) und zusätzlich als Seitenausschnitt rendern; Seitenbereiche mit Vektorgrafik als Bild rendern (Heuristik, best effort); Bildunterschriften zuordnen (best effort).
- `limit_book(book, max_chars)`: schneidet an einer Satz- oder Absatzgrenze, sodass der Fließtext höchstens `MAX_SOURCE_CHARS` Zeichen hat; Abbildungen und Tabellen innerhalb des behaltenen Bereichs bleiben erhalten (Obergrenze konfigurierbar, Standard 4).
- `load_book(path)`: Auswahl des Extraktors nach Dateityp (Endung und Dateisignatur); wendet die Begrenzung immer an.
- CLI: `book2audio inspect <Datei>` zeigt Metadaten, Block- und Zeichenzahl, Abbildungen und schreibt `book.json` samt Bildern in den Ausgabeordner.

**Gehört nicht dazu:**

- EPUB und MOBI (Task_04).
- LLM-Aufrufe jeder Art.
- OCR für gescannte PDFs (Nicht-Ziel; es gibt eine klare Fehlermeldung, wenn kein Text enthalten ist).

## Umsetzungsschritte

1. Dokumentmodell entwerfen und mit Tests absichern (Serialisierung nach JSON und zurück).
2. Test-PDF als Fixture erzeugen (per PyMuPDF im Test: Überschrift, Absätze mit Silbentrennung, eingebettetes Diagrammbild, Tabelle, Kopf-/Fußzeile).
3. Textextraktion mit Absatzbildung und Überschriftenerkennung umsetzen.
4. Bild- und Tabellenextraktion umsetzen.
5. `limit_book` testgetrieben umsetzen (Randfälle siehe Tests).
6. `load_book` und den CLI-Befehl `inspect` anbinden; mit `ebook.pdf` prüfen.

## Tests

Alle Tests dieses Tasks werden permanent in `tests/` im Hauptverzeichnis des Projekts abgelegt (siehe `AGENTS.md`).

- `ebook.pdf`: Titel „Sieben kurze Lektionen über Physik“, Autor „Carlo Rovelli“; Fließtext <= 2.500 Zeichen; Ende an einer Satzgrenze; Umlaute korrekt; der Text enthält „Hundert schmale Seiten reichen“.
- Fixture-PDF: Blöcke in der richtigen Reihenfolge; Bild exportiert und lesbar; Tabelle mit den erwarteten Zellen; getrennte Wörter zusammengeführt; Kopf-/Fußzeilen entfernt.
- `limit_book`: Text kürzer als das Limit bleibt unverändert; ein einzelner Absatz über dem Limit wird an einer Satzgrenze gekürzt; nie ein abgeschnittenes Wort; Abbildungen hinter der Schnittstelle entfallen.
- Fehlerfälle: PDF ohne Text, defekte Datei und unbekannter Dateityp ergeben je einen eigenen, verständlichen Fehler.
- Tests mit den Beispielbüchern werden übersprungen, wenn die Datei fehlt (sie liegen nicht im Repository).

## Akzeptanzkriterien

Der Task gilt erst als fertig, wenn alle Punkte erfüllt und durch Tests oder einen konkreten Befehl belegt sind:

- `uv run pytest` läuft grün.
- `uv run book2audio inspect ebook.pdf` gibt Titel, Autor und eine Zeichenzahl <= 2.500 aus und schreibt `book.json` sowie die Bilder des Anfangsbereichs.
- `load_book` liefert für kein Eingabedokument mehr als `MAX_SOURCE_CHARS` Zeichen Fließtext (Test belegt das).
- Es gibt keinen Codepfad, der die Begrenzung umgeht.

## Offene Fragen / Annahmen

- Annahme: „Fließtext“ sind Überschriften und Absätze in Lesereihenfolge ab Dokumentanfang, einschließlich Titelei. Nicht sprechbare Teile (Impressum, ISBN, Verlagsangaben) entfernt das Umschreiben in Task_05.

## Notizen zu diesem Task

Taskspezifische Informationen während der Arbeit hier festhalten. Taskübergreifendes gehört in `Roadmap/README.md`.

**Analyse `ebook.pdf` (PyMuPDF 2.2):** 64 Seiten 612 × 792 pt, calibre 1.30; Metadaten Titel/Autor korrekt, kein `/Lang`. Jede Zeile ist ein eigener Textblock; Fließtext 15 pt (DejaVuSerif), Kapitelüberschriften 21 pt fett, Titel 24,7 pt; Absätze beginnen mit Einzug (x = 20 statt 5), Leerzeilen als Zeilen mit nur einem Leerzeichen; Initiale „A“ in 21 pt am Kapitelanfang. Keine Kopf-/Fußzeilen, keine Vektorgrafik, keine Tabellen (`find_tables` findet nichts, braucht aber 20 s für 64 Seiten – deshalb nur auf Seiten mit Vektorgrafik und nur im Detailbereich). Bilder: Cover (S. 1, JPEG), Verlagslogo (S. 2, JPEG mit SMask → als PNG mit Transparenz exportiert), Autorenfoto (S. 4) mit Bildunterschrift in 11,2 pt. Zeilenend-Bindestriche im ganzen Buch: 5, alle korrekt behandelt („drei- oder“, „Gell-Mann“, „Raum-Zeit-Krümmung“, „Planck-Stern“, „Bickford-Smith“).

**Belege der Akzeptanzkriterien (12.12.2026):**
- `uv run pytest` → 146 passed, 3 deselected (live); `uv run ruff check` → All checks passed; `uv run ruff format --check` → 48 files already formatted.
- `uv run book2audio inspect ebook.pdf` → Titel „Sieben kurze Lektionen über Physik“, Autor „Carlo Rovelli“, „verarbeitet werden 2.417 von 99.815 – gekürzt auf höchstens 2.500 Zeichen“, 22 Blöcke (12 Überschriften, 7 Absätze, 3 Abbildungen), schreibt `output/ebook/book.json` und `images/b0001.jpeg`, `b0005.png`, `b0015.jpeg` (angesehen: Cover, Rowohlt-Logo, Autorenfoto; Bildunterschrift „Autorenfoto © Basso Cannarsa“ zugeordnet). Text geprüft: Umlaute korrekt, Absätze sauber, keine Trennstrich-Reste.
- `load_book` ≤ `MAX_SOURCE_CHARS`: `tests/test_load_book.py::test_no_input_yields_more_than_max_source_chars` (Beispiel-PDF, 80 lange Absätze, ein Absatz ohne Satzende, `ebook.pdf`), `test_load_book_always_applies_the_limit`, `tests/test_limit.py::test_default_limit_is_max_source_chars`.
- Kein Umgehungspfad: `load_book` hat nur `path`, `output_dir` (`test_load_book_has_no_parameter_to_change_the_limit`), `limit_book` lehnt `max_chars > MAX_SOURCE_CHARS` ab (`test_limit_cannot_exceed_max_source_chars`), `inspect` hat keine Limit-Option (`test_inspect_has_no_option_to_raise_the_limit`).
- Test „Ende an einer Satzgrenze“ für `ebook.pdf` ist als „Satz- **oder Block**grenze“ umgesetzt (wie im Umfang: „Satz- oder Absatzgrenze“): Der Schnitt fällt in die Inhaltsübersicht, deren Einträge Überschriften ohne Satzzeichen sind; die Überschrift wird nie gekürzt, der Text endet also an einer Blockgrenze.

## Abschluss-Checkliste

Reihenfolge und Details stehen in `AGENTS.md`, Abschnitt "Abschluss- und Archivierungs-Workflow".

- [x] Falls vorhanden: "Research vorab" abgeschlossen und verlinkt (kein Abschnitt vorhanden)
- [x] Alle Akzeptanzkriterien erfüllt, Tests liegen permanent in `tests/` und laufen grün
- [x] Abschnitt "Erkenntnisse für Folge-Agenten" unten ausgefüllt
- [x] Folge-Tasks und `Roadmap/README.md` geprüft und bei Bedarf angepasst
- [x] Datei ohne `RUN_` nach `Roadmap/Archiv/` verschoben

## Erkenntnisse für Folge-Agenten

- **Umgesetzt (und Abweichungen vom Plan):** `models.py` (Book + getaggte Blöcke Heading/Paragraph/Figure/Table, `SourceLocation`, JSON hin/zurück, `body_text`/`body_chars`), Paket `extract/` (`loader.py` mit `load_book`/`detect_format`/`EXTRACTORS`, `limit.py`, `pdf.py`, `base.py` mit `Extraction`, `errors.py`), CLI `inspect`, `config.MAX_VISUALS = 4`. Abweichungen: `load_book(path, output_dir)` statt `load_book(path)`, weil die Bilder relativ zum Ausgabeordner geschrieben werden müssen; `limit_book` heißt im Parameter `max_visuals` (Abbildungen **und** Tabellen zusammen); zusätzlich `EncryptedFileError`, `SourceNotFoundError`, Feld `omitted_visuals`; Extraktoren liefern Bilder als Lazy-Lader, damit nur Bilder des behaltenen Bereichs gerendert/geschrieben werden.
- **Learnings & Stolpersteine:** (1) `find_tables` ist teuer (~0,3 s/Seite) → nur auf Seiten mit Vektorgrafik und nur bis ~125 % des Limits (`detail_chars`); dahinter zählt Tabellen-/Diagrammtext in `total_chars` mit (nur informativ). (2) Gerade Linien aus `get_drawings` haben leere Rects und „schneiden“ nichts → vor dem Clustern um 1 pt vergrößern. (3) Basis-14-Schriften in Test-PDFs kennen nur Latin-1 („“ und Ligaturen werden zu „·“). (4) PyMuPDF öffnet halbe PDFs oft „erfolgreich“ mit leerem Text → das landet als `NoTextError`, nicht `CorruptFileError`. (5) `uv add` rollte wegen eines schreibgeschützten `dist-info`-Ordners zweimal zurück (Lösung in README). (6) `Path.write_text` schreibt unter Windows CRLF – für Repo-Dateien Edit-Werkzeug nutzen oder `newline="\n"` setzen.
- **Wichtige Entscheidungen und ihre Gründe:** Fließtext-Zählung inklusive Trennern (`len(body_text())`), damit „≤ 2.500“ für genau den Text gilt, der weitergegeben wird. Überschriften werden nie gekürzt, Absätze nur an Satzgrenzen (Abkürzungen/Ordinalzahlen ausgenommen); Wortgrenze nur, wenn sonst gar kein Text bliebe. Block-IDs werden vor dem Kürzen vergeben, damit sie zwischen Läufen und Stufen stabil bleiben. Bildunterschriften werden aus dem Fließtext entfernt (gehören zur Abbildung). Text in Tabellen und Vektorgrafiken (Achsenbeschriftungen) zählt nicht als Fließtext, Text über Rasterbildern bleibt. Signatur schlägt Endung; `.pdf` ohne PDF-Signatur ist „beschädigt“, Unbekanntes „nicht unterstützt“.
- **Auswirkungen auf Folge-Tasks:** Hinweise in Task_04 (Extraktor-Schnittstelle, Registry, Normalisierung für den 300-Zeichen-Vergleich), Task_05 (Inhalt des `ebook.pdf`-Bereichs inkl. Inhaltsübersicht als Überschriften), Task_06 (`MAX_VISUALS`, Bilder im Anfangsbereich, Fixture-Bausteine), Task_07 (Ausgabeordner-Konvention), Task_10 (nur `load_book`, kein fremdes `book.json`), Task_11 (Zeichenanzeige aus `body_chars`/`total_chars`/`truncated`) ergänzt.
- **Hinweise zu Tests und Befehlen:** `tests/pdf_factory.py` baut alle Test-PDFs (`build_sample_pdf`, `build_text_pdf`, `build_image_only_pdf`, `bar_chart_png`, `TABLE_ROWS`); Tests mit `ebook.pdf` skippen ohne Datei. `uv run book2audio inspect <Datei> [--out <Ordner>]` (Standard `output/<Dateiname>/`). Unter PowerShell funktioniert die Ausgabe mit Umlauten/„–“ direkt; in Git Bash ggf. `PYTHONIOENCODING=utf-8`. Komplette Suite ≈ 18 s.
