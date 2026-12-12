# Task_04: EPUB- und MOBI-Import

> ## ⚠️ PFLICHT – BEVOR DU IRGENDETWAS ANDERES TUST
>
> 1. **Lies als Allererstes die Datei `AGENTS.md` im übergeordneten Ordner `Roadmap/`** (von hier: `../AGENTS.md`) und befolge sie strikt.
> 2. **Deine allererste Aktion** ist, diese Datei in `RUN_Task_04.md` umzubenennen, um den Task als laufend zu markieren. Das passiert **noch bevor irgendein Code geschrieben** wird.

## Ziel

EPUB- und MOBI-Dateien liefern dasselbe Dokumentmodell wie PDF, mit derselben 2.500-Zeichen-Begrenzung. Damit sind alle drei geforderten Formate einlesbar. Zusätzlich beginnt das 2.500-Zeichen-Fenster bei allen drei Formaten künftig beim eigentlichen Fließtext des Buchs (Vorwort bzw. erstes Kapitel) statt bei der Titelei.

**Ergänzung des Projektleiters vom 12.12.2026 (nach Task_03):** Bei `ebook.pdf` besteht das heutige Fenster vollständig aus Titelei: Titelseite, Klappentext „Über dieses Buch“, Autorenvita, Inhaltsübersicht. Die Vorgabe des Nutzers lautet „die ersten 2.500 Zeichen des Fließtexts“; Titelei, Verlagstexte, Inhaltsverzeichnis und Impressum sind kein Fließtext. Diese Ergänzung ersetzt die Annahme aus Task_03 („einschließlich Titelei“).

## Kontext & Abhängigkeiten

- **Voraussetzung:** Task_03 ist archiviert (Dokumentmodell, `limit_book`, `load_book`).
- **Relevantes Vorwissen:** Erkenntnisse aus Task_03. Beispiele: `ebook.epub` und `book.mobi` im Projekt-Root (dasselbe Buch wie `ebook.pdf`). PyMuPDF öffnet beide Formate nachweislich und liefert Text, aber keine Bilder und bei MOBI keine Metadaten – es taugt als Rückfallebene, nicht als Hauptweg.
- **Hinweis aus Task_03:** Extraktor-Schnittstelle: `extract_epub(path, *, detail_chars=None) -> Extraction` (`extract/base.py`: ungekürztes `Book` + `assets: dict[block_id, Callable[[], ImageData]]`, Kontextmanager) und in `extract/loader.py::EXTRACTORS` registrieren; `detect_format` erkennt EPUB (ZIP mit `mimetype application/epub+zip`) und MOBI (`BOOKMOBI` bei Offset 60) bereits, heute melden beide `UnsupportedFormatError`. Block-IDs `b0001` … fortlaufend über alle Blöcke in Lesereihenfolge, `total_chars = body_chars` des ungekürzten Buchs, `SourceLocation(section=<XHTML-Datei>)`, `FigureBlock.alt_text` für `alt`. `load_book` kürzt und schreibt Bilder selbst – der Extraktor schreibt nichts. Für den 300-Zeichen-Vergleich: Der PDF-Fließtext beginnt mit „Carlo Rovelli\n\nSieben kurze Lektionen über Physik\n\nAus dem Italienischen von Sigrid Vagt\n\nÜber dieses Buch\n\nHundert schmale Seiten …“ (Titelei), die Anführungszeichen sind im PDF « » – normalisieren. Fixture-Bausteine (Balkendiagramm-PNG, `TABLE_ROWS`) in `tests/pdf_factory.py` wiederverwenden.

## Umfang

**Gehört dazu:**

- `extract/epub.py`: Lesereihenfolge aus dem Spine, XHTML in Blöcke überführen (Überschriften, Absätze, `img`, `figure`/`figcaption`, `table`), Bilder aus dem Container exportieren, Metadaten aus der OPF-Datei; Navigations- und reine Titelbildseiten überspringen.
- `extract/mobi.py`: Datei entpacken (z. B. Paket `mobi`) und den HTML-Weg des EPUB-Extraktors wiederverwenden; Metadaten (Titel, Autor) aus dem MOBI-Header; Rückfall auf PyMuPDF-Text, wenn das Entpacken scheitert.
- DRM-geschützte oder defekte Dateien ergeben eine klare Fehlermeldung.
- `load_book` um beide Formate erweitern; `inspect` funktioniert für alle drei.
- **Titelei überspringen (alle drei Formate, auch PDF):** Vor dem Kürzen bestimmt `load_book` den Beginn des Haupttexts und verwirft die Blöcke davor. Rein lokal, ohne API-Aufruf:
  - Quellen für die Gliederung: Lesezeichen/Outline des PDFs, Navigation und Spine des EPUBs, sonst die erkannten Überschriften.
  - Als Titelei gelten Abschnitte, deren Titel einem bekannten Muster entspricht (deutsch und englisch, z. B. Cover, Titel, Über dieses Buch, Über den Autor/die Autorin, Über <Autorname>, Impressum, Copyright, Inhalt, Inhaltsverzeichnis, Inhaltsübersicht, Widmung, Motto; Title Page, Contents, About the Author, Dedication), außerdem Inhaltsverzeichnisse (Folge kurzer Einträge ohne Absätze dazwischen) und Seiten ohne nennenswerten Text.
  - Der Haupttext beginnt beim ersten Abschnitt, der nicht als Titelei gilt und zusammenhängenden Text enthält; Vorwort, Prolog und Einleitung gehören zum Haupttext.
  - Findet die Heuristik keinen sicheren Beginn, bleibt es beim Dokumentanfang (lieber Titelei vorlesen als Inhalt verlieren).
  - Titel und Autor bleiben als Metadaten erhalten; das Modell hält fest, ob und wie viele Zeichen Titelei übersprungen wurden. `total_chars` bleibt die Zeichenzahl des gesamten Buchs.
  - Die Begrenzung auf `MAX_SOURCE_CHARS` gilt unverändert für das, was ab dem Beginn des Haupttexts folgt.
  - `inspect` zeigt den erkannten Beginn (Abschnittstitel) an.

**Gehört nicht dazu:**

- Erkennung von Anhängen, Glossar oder Register am Buchende (liegt hinter dem Fenster).
- LLM-gestützte Erkennung des Haupttexts (würde Text außerhalb des Fensters an die API senden).

- Weitere Formate (AZW3/KF8 nur, soweit das Entpacken sie ohne Mehraufwand mitliefert; FB2, DOCX, TXT nicht).
- DRM-Entfernung.

## Umsetzungsschritte

1. Gemeinsamen HTML-zu-Blöcke-Parser testgetrieben umsetzen (Entities, verschachtelte Elemente, Tabellen).
2. EPUB-Fixture im Test erzeugen (zwei Kapitel, Bild mit `figcaption`, Tabelle) und den EPUB-Extraktor umsetzen.
3. MOBI-Extraktor mit Entpacken, Metadaten und Rückfallebene umsetzen.
4. `load_book` erweitern und mit `ebook.epub` und `book.mobi` prüfen.
5. Erkennung des Haupttext-Beginns testgetrieben umsetzen und in `load_book` vor dem Kürzen einhängen; mit allen drei Beispielbüchern prüfen und das Ergebnis lesen.

## Tests

Alle Tests dieses Tasks werden permanent in `tests/` im Hauptverzeichnis des Projekts abgelegt (siehe `AGENTS.md`).

- `ebook.epub` und `book.mobi`: Titel „Sieben kurze Lektionen über Physik“, Autor Rovelli; Fließtext <= 2.500 Zeichen; Umlaute korrekt.
- Haupttext-Beginn bei allen drei Beispielbüchern: Der Fließtext beginnt mit dem Vorwort; er enthält weder „Über dieses Buch“ noch „Hundert schmale Seiten reichen“, weder die Autorenvita noch die Inhaltsübersicht.
- Haupttext-Beginn mit Fixtures: Buch mit Titelei (Titelseite, Klappentext, Inhaltsverzeichnis, Impressum) beginnt beim ersten Kapitel; Buch ohne Titelei bleibt unverändert; Buch ohne Überschriften bleibt unverändert; ein Vorwort wird nicht übersprungen; englische Titelei wird erkannt.
- **Freigabe zur Teständerung (ausdrücklich beauftragt):** Tests aus Task_03, die für `ebook.pdf` den Klappentext („Hundert schmale Seiten reichen“) oder den Beginn mit der Titelei erwarten, werden an die neue Vorgabe angepasst. Alle anderen bestehenden Tests bleiben unverändert.
- Fixture-EPUB: Kapitelreihenfolge, Bild exportiert, Bildunterschrift zugeordnet, Tabelle mit Zellen.
- HTML-Parser: Entities, `br`, verschachtelte Inline-Elemente, leere Absätze, Skript-/Style-Inhalte ignoriert.
- Fehlerfälle: defektes ZIP, EPUB ohne Spine, abgeschnittene MOBI-Datei.

## Akzeptanzkriterien

Der Task gilt erst als fertig, wenn alle Punkte erfüllt und durch Tests oder einen konkreten Befehl belegt sind:

- `uv run pytest` läuft grün.
- `uv run book2audio inspect ebook.epub` und `uv run book2audio inspect book.mobi` geben Titel, Autor und eine Zeichenzahl <= 2.500 aus.
- Die ersten 300 Zeichen Fließtext aus PDF, EPUB und MOBI beginnen inhaltlich gleich (Test vergleicht normalisierte Anfangspassagen).
- Bei allen drei Beispielbüchern nennt `inspect` das Vorwort als Beginn des Haupttexts, und `book.json` enthält keinen Block aus Klappentext, Autorenvita oder Inhaltsübersicht.
- Die Erkennung des Haupttext-Beginns macht keinen Netzwerkaufruf (die Netzwerksperre der Standardtests belegt das).

## Offene Fragen / Annahmen

- Annahme: `book.mobi` ist nicht DRM-geschützt (PyMuPDF kann es lesen). Ob das Paket `mobi` unter der gewählten Python-Version sauber läuft, klärt dieser Task; sonst eine Alternative wählen und in `Roadmap/README.md` festhalten.

## Notizen zu diesem Task

Taskspezifische Informationen während der Arbeit hier festhalten. Taskübergreifendes gehört in `Roadmap/README.md`.

- **Paket `mobi`:** `uv add mobi` → 0.4.1 (zieht `loguru`, `standard-imghdr`, `win32-setctime`). Läuft unter Python 3.13; `mobi.kindleunpack.unpackBook(src, outdir, epubver="A")` erzeugt bei `book.mobi` (Mobipocket 6) `mobi7/book.html`, `content.opf`, `toc.ncx`, `Images/`. Beim Import kommt eine `DeprecationWarning` (imghdr) – wird beim Import unterdrückt.
- **Belege der Akzeptanzkriterien:**
  - `uv run pytest`: 251 passed, 3 deselected (live); `uv run ruff check` und `uv run ruff format --check` sauber.
  - `inspect` (Ausschnitt): PDF „Titel: Sieben kurze Lektionen über Physik / Autor: Carlo Rovelli / Zeichen: verarbeitet werden 2.418 von 99.815 / Beginn: Vorwort (Titelei übersprungen: 2.532 Zeichen in 25 Blöcken) / Blöcke: 6 (2 Überschriften, 4 Absätze, 0 Abbildungen, 0 Tabellen)“; EPUB 2.418 von 99.925, Beginn Vorwort (2.550 Zeichen in 26 Blöcken), 6 Blöcke; MOBI 2.419 von 99.890, Beginn Vorwort (2.533 Zeichen in 25 Blöcken), 7 Blöcke (3 Überschriften).
  - Gleicher Anfang: `tests/test_sample_books.py::test_first_300_characters_agree_across_formats`.
  - Keine Titelei im `book.json`: `tests/test_sample_books.py::test_inspect_names_the_preface_and_book_json_has_no_front_matter` (+ `test_front_matter_is_not_in_the_text`, `test_headings_alone_also_find_the_preface`).
  - Kein Netzwerk: Netzwerksperre in `tests/conftest.py`, zusätzlich `tests/test_load_book_front_matter.py::test_front_matter_detection_makes_no_network_call`.
- **Text gelesen (alle drei Formate gleich):** beginnt „Vorwort\n\nDiese Lektionen wurden für Leser geschrieben, die eher wenig über die modernen Naturwissenschaften wissen. …“, endet „… Der zweite öffnet die Tür zur Quantenmechanik, von der in der nächsten Lektion die Rede sein wird.“ Umlaute, « », Absätze korrekt, keine Markup-Reste, keine zerrissenen Wörter.
- **Angepasste Task_03-Tests (freigegeben):** in `tests/test_load_book.py` `test_ebook_text_is_limited_and_ends_at_a_boundary` (Fenster liegt jetzt hinter der Titelei: Start = `front_matter_chars + 2`), `test_ebook_text_quality` (beginnt mit „Vorwort“, kein Klappentext/Autorenvita), `test_ebook_images_of_the_opening_pages_are_written` (kein Cover mehr im Fenster; Bilder nur ab Haupttext). `tests/test_models.py` nur um neue Tests ergänzt.

## Abschluss-Checkliste

Reihenfolge und Details stehen in `AGENTS.md`, Abschnitt "Abschluss- und Archivierungs-Workflow".

- [x] Falls vorhanden: "Research vorab" abgeschlossen und verlinkt (kein Research-Abschnitt vorhanden)
- [x] Alle Akzeptanzkriterien erfüllt, Tests liegen permanent in `tests/` und laufen grün
- [x] Abschnitt "Erkenntnisse für Folge-Agenten" unten ausgefüllt
- [x] Folge-Tasks und `Roadmap/README.md` geprüft und bei Bedarf angepasst
- [x] Datei ohne `RUN_` nach `Roadmap/Archiv/` verschoben

## Erkenntnisse für Folge-Agenten

- **Umgesetzt (und Abweichungen vom Plan):** EPUB-Import (`extract/epub.py`, nur Standardbibliothek), MOBI-Import (`extract/mobi.py`, Paket `mobi` + eigener Header-Leser, Rückfall PyMuPDF), gemeinsamer HTML-Parser (`extract/html.py`), lokale Titelei-Erkennung für alle Formate (`extract/frontmatter.py`) mit Outline aus PDF-Lesezeichen/EPUB-nav/NCX, neue `Book`-Felder `main_text_start`, `front_matter_blocks`, `front_matter_chars`, `front_matter_skipped`, CLI-Zeile „Beginn:“. Abweichung: `schema_version` bleibt 1 (Felder rein additiv mit Standardwerten; ein bestehender Test prüft `schema_version == 1`, alte `book.json` laden weiter). Tabellen aus EPUB/MOBI haben kein gerendertes Bild (`image_path = None`).
- **Learnings & Stolpersteine:** `guide`-Einträge („Textanfang“/`type="text"`) sind bei beiden Beispieldateien falsch (zeigen ans Buchende) – nie darauf verlassen. Die NCX der Beispiele kennzeichnet Titelei mit eckigen Klammern; das ist ein starkes Signal. MOBI 6 hat keine `h1`: Überschriften nur über „kurz, ganz fett“ erkennbar; Seitenmarken sind leere `<font>`-Elemente mitten in Wörtern. Der Klappentext enthält eine fette Unterzeile („Hundert schmale Seiten …“), die ohne Outline als eigener Abschnitt mit zusammenhängendem Text galt – gelöst, indem ein per Titel als Titelei erkannter Abschnitt seine tieferen Unterabschnitte mitnimmt. `kindleunpack` schreibt per `print` und `loguru`: beides umleiten bzw. abschalten. Die PDF-Outline muss auf die passende Überschrift der Zielseite gemappt werden (Lesezeichen zeigen nur auf Seiten).
- **Wichtige Entscheidungen und ihre Gründe:** Titelei-Erkennung bewusst konservativ: im Zweifel Dokumentanfang (lieber etwas Titelei vorlesen als Haupttext verlieren); Obergrenzen 15.000 Zeichen bzw. 1/3 des Buchs. Erkennung arbeitet auf dem **ungekürzten** Buch und vor `limit_book`; `MAX_SOURCE_CHARS` bleibt unangetastet und gilt ab Haupttext; Extraktoren bekommen `detail_chars = MAX_SOURCE_CHARS + MAX_FRONT_MATTER_CHARS`. Block-IDs bleiben die des ungekürzten Buchs (Titelei mitgezählt), damit Quellbezüge stabil sind. Impressum/Werbung am Buchende werden nicht erkannt – sie liegen weit hinter dem 2.500-Zeichen-Fenster. Kein `ebooklib`/`lxml`, weil `zipfile` + `ElementTree` + `html.parser` genügen und MOBI-HTML ohnehin kein XML ist.
- **Auswirkungen auf Folge-Tasks:** Task_05: Text beginnt mit „Vorwort“, keine Titelei- oder Inhaltsverzeichnisreste mehr; Titel/Autor für die Ansage aus den Metadaten; MOBI liefert die Lektionsüberschrift als zwei Überschriften. Task_06: im Fenster der Beispielbücher liegt keine Abbildung mehr (Cover-Test auf eigenes Fixture umgestellt). Task_10/11: Felder `main_text_start`, `front_matter_skipped`, `front_matter_chars` für die Anzeige; `total_chars` enthält die Titelei. Alle Folge-Tasks sind entsprechend angepasst.
- **Hinweise zu Tests und Befehlen:** Fixtures: `tests/epub_factory.py` (`build_epub`, `build_sample_epub`, `build_epub_with_front_matter`), `tests/mobi_factory.py` (`build_mobi_bytes`, `build_sample_mobi` – echte, von `mobi` und PyMuPDF lesbare MOBI-Datei). Temp-Rückstände prüfen: `monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))` und danach das Verzeichnis prüfen. Beispielbücher: `tests/test_sample_books.py` (überspringt fehlende Dateien). Ohne Outline testen: `find_main_text_start(book, [])`. `uv run book2audio inspect <Datei> --out <Ordner>` zeigt die Zeile „Beginn:“.
