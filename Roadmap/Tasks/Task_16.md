# Task_16: Kapitelmarken und M4B-Export

> ## ⚠️ PFLICHT – BEVOR DU IRGENDETWAS ANDERES TUST
>
> 1. **Lies als Allererstes die Datei `AGENTS.md` im übergeordneten Ordner `Roadmap/`** (von hier: `../AGENTS.md`) und befolge sie strikt.
> 2. **Deine allererste Aktion** ist, diese Datei in `RUN_Task_16.md` umzubenennen, um den Task als laufend zu markieren. Das passiert **noch bevor irgendein Code geschrieben** wird.

## Ziel

Hörbücher tragen Kapitelmarken, die Player anzeigen und anspringen können, und lassen sich zusätzlich zu MP3 und WAV als M4B (AAC im MP4-Container, das übliche Hörbuchformat) exportieren. MP3 bekommt die Kapitel als ID3-Kapitelrahmen (`CTOC`/`CHAP`), M4B als MP4-Kapitel.

## Kontext & Abhängigkeiten

- **Voraussetzung:** Task_15 ist archiviert (Ansage und Abspann sind eigene Segmente und werden eigene Kapitel). Auftrag des Nutzers vom 12.12.2026 („chapter marks, M4B“).
- **Relevantes Vorwissen:** Export in `audio.py` (`concat_pcm`, `encode_mp3` mit `lameenc`, eigenes `id3v2_tag`, `wav_bytes`, `export_audio`), kein ffmpeg; Teile `parts/c001.wav …` je Skriptsegment und `speech.json` in `pipeline.py`; Segmente kennen ihre `source_block_ids`, Überschriften sind Blöcke der Art `heading` in `book.json`; Podcast-Runden in `podcast.py`. `ConvertOptions.output_format` ist `mp3|wav`; Web-API und Oberfläche bieten das Format an (`docs/api.md`, `config-screen.js`, `i18n.js`).
- **Hinweis zum Umfang:** Seit Task_14 wird das ganze Buch vertont, Kapitelmarken lohnen sich also voll. In Probeläufen mit `--max-chars 2500` liegen meist nur ein bis zwei Kapitelüberschriften. Kapitel sind deshalb: Ansage, jeder Abschnitt ab einer Überschrift (vor der ersten Überschrift: ein Abschnitt mit dem Buchtitel bzw. dem Kapitel aus der Navigation), Abspann. Für Tests mit mehreren Kapiteln das Demo-Sachbuch (`tests/make_demo_pdf.py`) oder eigene Testbücher verwenden. Die Kapitelzeiten ergeben sich aus den Teildateien in `parts/` (Dauer je Teil + Pausen), weil der Export seit Task_14 gestreamt läuft (`audio.export_parts`); der M4B-Export muss ebenfalls stückweise kodieren, nicht im Speicher.

## Research vorab

Vor jedem Code vollständig abarbeiten und in `docs/research/audio-formats.md` aufarbeiten, Link hier eintragen:

1. **AAC-Kodierung ohne ffmpeg-Installation:** Kandidaten vergleichen (z. B. PyAV mit gebündelten FFmpeg-Bibliotheken, andere Python-Pakete mit AAC-Encoder) nach Lizenz (Projekt ist AGPL-3.0; FDK-AAC ist nicht GPL-kompatibel), Wheels für Windows/macOS/Linux unter Python 3.13, Größe, Qualität bei 64 kbit/s mono 24 kHz. Ergebnis mit Begründung; neue Abhängigkeit nur über `uv add` und in `docs/architecture.md` und der README-Lizenzliste vermerken.
2. **MP4-Kapitel:** Nero-Kapitel (`chpl`) vs. QuickTime-Textspur; welche Player (Apple Bücher, VLC, Android-Hörbuch-Apps) was lesen; ob `mutagen` Kapitel schreiben kann oder eine eigene Atom-Erzeugung nötig ist. Metadaten (Titel `©nam`, Autor `©ART`, Album, Genre „Audiobook“, ggf. Cover `covr`).
3. **ID3 `CTOC`/`CHAP`** (ID3v2.4, Kapitel-Spezifikation 1.0): Byte-Layout, Zeitangaben in ms, Unterrahmen `TIT2`; Testorakel: `mutagen` liest die Kapitel zurück.
4. Testorakel ableiten (erwartete Startzeiten aus den Teil-Dauern plus Pausen, Toleranz durch Encoder-Verzögerung/Priming bei AAC und MP3).

## Umfang

- **Drin:** Kapitelberechnung (`chapters.json`: Titel, Start/Ende in ms, Segment-IDs) aus Segmenten und Pausen; ID3-Kapitel in MP3; neues Ausgabeformat `m4b` in `ConvertOptions`, CLI (`--format m4b`), Web-API, Oberfläche (Formatauswahl, beide Wörterbücher in `i18n.js`); Podcast-Modus (Kapitel an Abschnittswechseln laut `source_block_ids` der Runden); WAV bleibt ohne Kapitel (Hinweis in der Doku); Kapitel in `result.json`.
- **Draußen:** Kapitelliste als Navigation im Player der Oberfläche (eigener Folge-Task, braucht Design-Ergänzung); Coverbild, falls die Recherche es nicht als trivial einstuft (dann hier notieren); Musik und Geräusche; Änderungen an der Zeichengrenze.
- **Design:** Die Formatauswahl bekommt nur eine weitere Option im bestehenden Segment-Steuerelement. Passt sie unter 375 px nicht, zuerst das Design-Artefakt ergänzen und abnehmen lassen (Roadmap/AGENTS.md, Abschnitt 6).

## Umsetzungsschritte

1. Research (oben) abschließen, Abhängigkeitsentscheidung in `Roadmap/README.md` vermerken.
2. Tests (rot): Kapitelberechnung (`tests/test_chapters.py`), ID3-Kapitel (mit `mutagen`), M4B-Kodierung und -Kapitel, Pipeline-Fake-Lauf mit `m4b`, API-Validierung des Formats, Browser-Test der Formatauswahl.
3. `chapters.py` (oder in `audio.py`, Entscheidung begründen): reine Funktion aus Segmentliste, Teil-Dauern und Pausen → Kapitel.
4. `audio.py`: `CTOC`/`CHAP` im ID3-Tag, `encode_m4b` mit Kapiteln und Metadaten; `export_audio` erweitern.
5. Pipeline, CLI, Web-API (`/audio` mit passendem MIME-Typ `audio/mp4`, Download-Endung `.m4b`), Oberfläche.
6. Live-Stichprobe mit dem Demo-Sachbuch (Temp-Verzeichnis): Datei in mindestens einem echten Player öffnen bzw. mit `mutagen` prüfen; Messwerte hier notieren.
7. Doku: `docs/architecture.md`, `docs/api.md`, `docs/testing.md` (neue Prüfwerkzeuge), README (Formate, Known limitations, Lizenzen), `Roadmap/README.md`.

## Tests

- Kapitel-Startzeiten = Summe der vorherigen Teil-Dauern plus Vorlauf und Pausen (exakt in der PCM-Rechnung, im kodierten File innerhalb der Toleranz).
- Erstes Kapitel beginnt bei 0, letztes endet bei der Gesamtdauer, keine Lücken, keine Überlappung.
- Buch ohne Überschriften → Kapitel Ansage, ein Inhaltskapitel, Abspann.
- MP3: `mutagen` liest `CTOC` mit allen `CHAP`-Rahmen und deren Titeln; ID3-Titel/Autor bleiben erhalten.
- M4B: dekodierbar, Dauer stimmt, Kapitel und Metadaten lesbar; MIME-Typ und Endung in der API.
- Ungültiges Format → bestehende Fehlercodes; Oberfläche zeigt M4B in beiden Sprachen.

## Akzeptanzkriterien

- Alle Tests grün (`uv run pytest`), `ruff check` sauber.
- Ein M4B aus dem Demo-Sachbuch zeigt in einem gängigen Player (z. B. VLC) Kapitel mit richtigen Titeln.
- Lizenz der neuen Abhängigkeit ist AGPL-kompatibel und dokumentiert.

## Offene Fragen / Annahmen

- Annahme: Abbildungserklärungen werden keine eigenen Kapitel, sondern gehören zum umgebenden Abschnitt.
- Falls kein lizenzkompatibler AAC-Encoder ohne Systeminstallation existiert: anhalten und dem Nutzer Alternativen vorlegen (z. B. optionales System-ffmpeg), nicht eigenmächtig entscheiden.

## Notizen zu diesem Task

## Abschluss-Checkliste

- [ ] Research in `docs/research/audio-formats.md`, Link eingetragen
- [ ] Tests grün
- [ ] Doku aktualisiert
- [ ] Erkenntnisse dokumentiert, README der Roadmap aktualisiert
- [ ] Archiviert

## Erkenntnisse für Folge-Agenten
