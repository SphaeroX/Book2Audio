# Task_14: Ganze Bücher verarbeiten (2.500-Zeichen-Grenze entfernen)

> ## ⚠️ PFLICHT – BEVOR DU IRGENDETWAS ANDERES TUST
>
> 1. **Lies als Allererstes die Datei `AGENTS.md` im übergeordneten Ordner `Roadmap/`** (von hier: `../AGENTS.md`) und befolge sie strikt.
> 2. **Deine allererste Aktion** ist, diese Datei in `RUN_Task_14.md` umzubenennen, um den Task als laufend zu markieren. Das passiert **noch bevor irgendein Code geschrieben** wird.

## Ziel

Book2Audio vertont standardmäßig das ganze Buch (ab dem Haupttext, ohne Titelei). Die feste Kostenbremse `MAX_SOURCE_CHARS` entfällt; eine optionale Grenze `max_chars` bleibt für kurze Probeläufe und für Tests.

## Kontext & Abhängigkeiten

- **Voraussetzung:** Task_13 ist archiviert. Auftrag des Nutzers vom 12.12.2026: „Grenze direkt entfernen“ (Antwort auf die Frage, ob die 2.500-Zeichen-Grenze für ganze Bücher aufgehoben werden soll). Damit sind auch die Änderungen an bestehenden Tests gedeckt, die die alte Grenze festschreiben (`test_config`, `test_limit`, `test_load_book`, `test_cli`, `tests/e2e`).
- **Warum mehr als eine Konstante:** Das Umschreiben ist bisher ein einziger Gemini-Aufruf für den ganzen Text, und der Export setzt das gesamte PCM im Speicher zusammen (ein Buch mit 10 Stunden wären ≈ 1,7 GB). Beides trägt keine ganzen Bücher.

## Umfang

- **Drin:**
  - `config.MAX_SOURCE_CHARS` entfällt; `config.PREVIEW_CHARS = 2500` ist der Richtwert für Probeläufe und Tests. `ConvertOptions.max_chars: int | None` (Standard `None` = ganzes Buch), CLI `--max-chars`, Web-API-Feld `max_chars`. `load_book(..., max_chars=None)`, `limit_book` ohne Obergrenze; `MAX_VISUALS` gilt nur noch bei gesetztem `max_chars`.
  - Analyse auf einer Stichprobe (`ANALYSIS_SAMPLE_CHARS`).
  - Hörbuchfassung und Podcast abschnittsweise: Aufteilung an Überschriften bzw. Blockgrenzen (`SCRIPT_PART_CHARS`), bis zu `SCRIPT_MAX_WORKERS` Aufrufe parallel; Ansage bzw. Begrüßung nur im ersten Teil; jeder Teil wird lokal geprüft wie bisher; ein Buch, das in einen Teil passt, läuft exakt wie bisher.
  - Speicher: fertige TTS-Teile gehen sofort auf die Platte (`parts/`), der Export liest sie gestreamt (MP3 über `lameenc` stückweise, WAV stückweise); die Pegelanpassung vor dem MP3 (−3 dBFS) wird über alle Teile bestimmt und mit `numpy` angewandt.
  - Oberfläche: Hinweise auf „Testbetrieb, nur 2.500 Zeichen“ ersetzen (beide Wörterbücher).
  - Doku und Regeln: Root-`AGENTS.md` (Grenzen), `Roadmap/README.md` (Kostenregel, Nicht-Ziele), `docs/`, README (Kosten, Known limitations).
- **Draußen:** Fortsetzen eines abgebrochenen Laufs; Kostenvoranschlag vor dem Start; Kapitelmarken (Task_16).

## Umsetzungsschritte

1. Tests (rot) je Baustein, dann Umsetzung: Grenze/Optionen → Analyse-Stichprobe → Aufteilung und Teil-Prompts → Streaming-Teile und -Export → CLI/API/Oberfläche.
2. Bestehende Tests, die die alte Grenze festschreiben, auf die neue Vorgabe umstellen (Begründung oben).
3. Live-Tests und E2E laufen mit `max_chars = PREVIEW_CHARS`, damit ein Lauf weiterhin wenig kostet.
4. Doku, Regeln, Folge-Tasks (Task_15–Task_20) anpassen.

## Tests

- Ohne `max_chars` wird das ganze Buch (ohne Titelei) eingelesen, `truncated` ist falsch; mit `max_chars` wie bisher gekürzt.
- Aufteilung: Teile ≤ `SCRIPT_PART_CHARS` (außer einzelnen übergroßen Blöcken), Schnitt bevorzugt vor Überschriften, kein winziger letzter Teil, Reihenfolge und Vollständigkeit.
- Mehrteiliges Skript: genau eine Ansage am Anfang, Segment-IDs fortlaufend, Fortsetzungsteile ohne Ansage; Podcast: Begrüßungsprüfung nur im ersten Teil.
- Export gestreamt ergibt dieselben Bytes wie der bisherige Export im Speicher (WAV) bzw. gleiche Dauer (MP3).
- Fake-Lauf `convert` mit einem langen Buch über mehrere Teile.

## Akzeptanzkriterien

- Alle Tests grün (`uv run pytest`), `ruff check` sauber.
- Fake-Lauf mit einem Buch > 50.000 Zeichen läuft durch, ohne dass der Speicher mit der Buchlänge wächst (Teile auf der Platte).

## Offene Fragen / Annahmen

- Annahme: Kosten trägt der Nutzer bewusst; README beziffert die Größenordnung je Buch.

## Notizen zu diesem Task

- Bestehende Tests, die die alte Grenze festschrieben, wurden auf Auftrag des Nutzers umgestellt (u. a. `test_config`, `test_limit`, `test_load_book*`, `test_cli*`, `test_web_*`, `test_browser_ui`, `test_sample_books`, `test_figures::test_sample_pdf_window…`, Live- und E2E-Tests). Ergebnis: 737 Tests grün (vorher 709), `ruff check` sauber.
- Zusätzlich zum Plan: `BOOK2AUDIO_MAX_CHARS` (Settings) als Server-Standardgrenze, damit der Web-Abnahmelauf (`tests/e2e/web_run.py`) günstig bleibt; `MAX_VISUALS` gilt nur noch bei gesetztem `max_chars` (ganze Bücher werten jede Abbildung aus).
- Fake-Lauf mit einem Buch von 71.596 Zeichen (12 Kapitel): 148 TTS-Teile, 73 min Audio, 163 s Laufzeit, höchster Python-Speicher (tracemalloc) 16 MB, keine `.pcm`-Reste. Die Laufzeit im Fake-Betrieb stammt vor allem aus der Pro-Sample-Verarbeitung in reinem Python (`trim_silence`, Pegel-Prüfungen); bei echter API dominiert ohnehin die TTS-Wartezeit.

## Abschluss-Checkliste

- [x] Tests grün
- [x] Doku und Regeln aktualisiert
- [x] Folge-Tasks angepasst
- [x] Erkenntnisse dokumentiert, README der Roadmap aktualisiert
- [x] Archiviert

## Erkenntnisse für Folge-Agenten

- **Teile statt Ganzes:** Alles, was pro Buch ein LLM-Aufruf war, läuft jetzt pro Teil (`parts.split_into_parts`, `parts.run_parts`). Neue Prompt-Regeln für Anfang/Ende des Buchs (Ansage, Abspann, Begrüßung, Verabschiedung) gehören über `part_note` nur in den ersten bzw. letzten Teil; `CONTINUATION_MARKER` steuert die Fake-Antworten.
- **Audio nie komplett im Speicher:** Die Pipeline schreibt jede TTS-Antwort über `on_audio` sofort nach `parts/` und leert `wav`/`pcm`; `ChunkAudio.pcm` ist nach der Vertonung leer. Export nur über `audio.export_parts` (bytegleich zu `export_audio(concat_pcm(...))`). Neue Exportformate (M4B, Task_16) müssen ebenso stückweise arbeiten.
- **Tests mit langen Büchern:** im Fake-Betrieb `SCRIPT_PART_CHARS` per `monkeypatch` verkleinern statt riesige PDFs zu bauen; alles mit echter API immer mit `max_chars = PREVIEW_CHARS`.
- **Performance-Kandidat:** `trim_silence`, `check_speech` und `levels` arbeiten in reinem Python pro Sample; bei Bedarf auf numpy umstellen (numpy ist seit Task_14 Abhängigkeit).
