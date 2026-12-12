# Task_17: Gescannte PDFs per Gemini-Texterkennung lesen

> ## ⚠️ PFLICHT – BEVOR DU IRGENDETWAS ANDERES TUST
>
> 1. **Lies als Allererstes die Datei `AGENTS.md` im übergeordneten Ordner `Roadmap/`** (von hier: `../AGENTS.md`) und befolge sie strikt.
> 2. **Deine allererste Aktion** ist, diese Datei in `RUN_Task_17.md` umzubenennen, um den Task als laufend zu markieren. Das passiert **noch bevor irgendein Code geschrieben** wird.

## Ziel

PDFs ohne Textebene (gescannte Bücher) brechen nicht mehr mit `NoTextError` ab, sondern werden seitenweise als Bild an Gemini geschickt, das den Text samt Überschriften und Abbildungsstellen zurückgibt. Danach läuft die bestehende Pipeline unverändert weiter.

## Kontext & Abhängigkeiten

- **Voraussetzung:** Task_16 ist archiviert. Auftrag des Nutzers vom 12.12.2026 (Known limitation „No OCR for scanned PDFs“). DRM-geschützte Dateien bleiben ausdrücklich ausgeschlossen (Nicht-Ziel, rechtlich).
- **Relevantes Vorwissen:** `extract/pdf.py` (PyMuPDF), `extract/errors.py` (`NoTextError` mit Hinweis auf gescannte PDFs), `load_book` und `limit_book` in `extract/loader.py`/`limit.py`, Titelei-Erkennung `extract/frontmatter.py`; Bildaufrufe über `generate_validated(..., images=[…])` (Task_06); nur Gemini-Modelle aus `docs/research/gemini-api.md`, IDs nur in `config.py`. Das Einlesen ruft bisher **kein** LLM auf – das ändert sich hier nur für gescannte PDFs.
- **Kosten:** Ohne `max_chars` werden alle Seiten erkannt (seit Task_14 ganze Bücher), parallel wie die Skriptteile (`parts.run_parts`). Mit `max_chars` nur so viele Seiten, bis die Titelei übersprungen und `max_chars` Fließtext erreicht ist (plus höchstens eine Seite Überhang). Live-Tests nutzen `max_chars = PREVIEW_CHARS`.

## Research vorab

Vor jedem Code in `docs/research/gemini-api.md` (Abschnitt „Texterkennung“) ergänzen, Link hier eintragen: geeignetes, nicht abgekündigtes Modell für Seiten-OCR (Qualität vs. Kosten, `MODEL_FAST` vs. `MODEL_VISION`), sinnvolle Bildauflösung je Seite, strukturierte Ausgabe (Blöcke mit Art `heading`/`paragraph`/`figure`/`table`, Bildbereiche als Koordinaten), Umgang mit Silbentrennung, Kopf-/Fußzeilen und Seitenzahlen. Testorakel: kleines selbst erzeugtes Scan-PDF (Text als Bild gerendert) mit bekanntem Text.

## Umfang

- **Drin:** Erkennung „keine Textebene“ (bestehende Logik von `NoTextError`); seitenweiser OCR-Aufruf über `book2audio.llm` (neue Methode bzw. Schema in Protokoll, `GeminiClient` **und** `FakeLLMClient`); Abbildungen aus erkannten Bildbereichen ausschneiden, damit Task_06-Auswertung greift; Titelei-Erkennung auf erkannte Blöcke; Kennzeichnung `Book.ocr = True` (additiv) und Warnung in `result.json`; neuer Fortschritts-Detailtext im Schritt `extract` (auch in `DETAILS_EN` von `i18n.js`); CLI und Web-API ohne neue Parameter.
- **Draußen:** OCR für EPUB/MOBI; lokale OCR-Engines (Tesseract o. ä.); gemischte PDFs mit nur einzelnen gescannten Seiten (Annahme unten); DRM.

## Umsetzungsschritte

1. Research (oben) abschließen.
2. Tests (rot): Erkennung gescannter PDFs, Seitenbegrenzung (Abbruch der Aufrufe, sobald Fenster gefüllt), Blockzuordnung und IDs, Fake-Lauf `convert` mit Scan-PDF, Warnung in `result.json`, Fortschrittstext; Live-Test (`-m live`) mit dem Scan-Testbuch.
3. Testhelfer `tests/make_scan_pdf.py` (rendert bekannten Text als Bild-PDF, analog `make_demo_pdf.py`).
4. `extract/ocr.py` und Anbindung in `load_book` (der LLM-Client wird nur bei Bedarf gebaut; Einlesen ohne Scan bleibt API-frei).
5. Doku: `docs/architecture.md` (Einlesen), `docs/api.md` (Warnung/Detail), `docs/testing.md`, README (Known limitations, Kosten), `Roadmap/README.md` (Nicht-Ziel „OCR“ streichen).

## Tests

- Text-PDF → kein OCR-Aufruf (Fake zählt Aufrufe: 0).
- Scan-PDF mit `max_chars=2500` → Aufrufe hören auf, sobald Titelei + 2.500 Zeichen erreicht sind; ohne `max_chars` werden alle Seiten erkannt.
- Erkannter Text ergibt dieselbe Blockstruktur wie ein gleichwertiges Text-PDF (Überschrift, Absätze, Abbildung).
- OCR-Antwort ungültig → eine Wiederholung, dann verständlicher Fehler im Schritt `extract`.
- Live: erkannter Text des Scan-Testbuchs weicht höchstens geringfügig vom Original ab (Zeichenvergleich mit Toleranz, Schwelle hier begründen).

## Akzeptanzkriterien

- Alle Tests grün (`uv run pytest`), `ruff check` sauber; Live-Test grün.
- Ein gescanntes Testbuch ergibt ein abspielbares Hörbuch; die Kosten je Lauf sind in der README beziffert.

## Offene Fragen / Annahmen

- Annahme: OCR nur, wenn das ganze PDF (bzw. der Bereich bis zum Fenster) keine Textebene hat; gemischte PDFs bleiben beim Textweg.

## Notizen zu diesem Task

## Abschluss-Checkliste

- [ ] Research ergänzt, Link eingetragen
- [ ] Tests grün (Standard und live)
- [ ] Doku aktualisiert
- [ ] Erkenntnisse dokumentiert, README der Roadmap aktualisiert
- [ ] Archiviert

## Erkenntnisse für Folge-Agenten
