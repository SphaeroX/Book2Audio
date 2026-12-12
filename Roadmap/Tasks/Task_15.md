# Task_15: Ausführlichere Ansage und Abspann

> ## ⚠️ PFLICHT – BEVOR DU IRGENDETWAS ANDERES TUST
>
> 1. **Lies als Allererstes die Datei `AGENTS.md` im übergeordneten Ordner `Roadmap/`** (von hier: `../AGENTS.md`) und befolge sie strikt.
> 2. **Deine allererste Aktion** ist, diese Datei in `RUN_Task_15.md` umzubenennen, um den Task als laufend zu markieren. Das passiert **noch bevor irgendein Code geschrieben** wird.

## Ziel

Das Hörbuch beginnt mit einer vollständigeren Ansage und endet mit einem kurzen Abspann statt mitten im Buch abzubrechen. Hörer wissen am Anfang, was sie hören (Titel, Autor, ggf. Kapitel bzw. Abschnitt, Sprecher bzw. Stimme), und am Ende, dass der Auszug hier endet.

## Kontext & Abhängigkeiten

- **Voraussetzung:** Task_14 ist archiviert. Auftrag des Nutzers vom 12.12.2026: Roadmap-Tasks für die „Known limitations“ der README (hier: „Intro is short“, „ends mid-book … without an outro“).
- **Relevantes Vorwissen:** Hörbuchfassung in `rewrite.py` mit Prompt `prompts/rewrite_system.md` (Segmentart `announcement`, lokale Prüfungen „genau eine Ansage, an erster Stelle“); Podcast in `podcast.py` (Begrüßung mit Titel/Autor, `prompts/podcast_system.md`); Pausen je Segmentart in `tts.py`; `Book.truncated` sagt, ob ein Lauf mit `max_chars` das Buch abschneidet (seit Task_14 ist das ganze Buch der Standard). Mehrteilige Skripte (Task_14, `parts.py`): die Ansage steht nur in Teil 1 (`part_note`), der Abspann gehört entsprechend nur in den letzten Teil.
- **Kosten:** Ansage und Abspann sind zusätzlicher Sprechtext und zählen nicht als Fließtext des Buchs; sie müssen kurz bleiben (Richtwert je ≤ 300 Zeichen), damit Länge und TTS-Kosten kaum steigen.

## Umfang

- **Drin:** neue Segmentart `outro` (Hörbuch) bzw. Verabschiedung im Podcast; Ansage mit Titel, Autor und – falls das Fenster mit einer Kapitelüberschrift beginnt – dem Kapitel; Abspann, der bei `truncated` ausdrücklich sagt, dass der Auszug hier endet (in der Sprache des Buchs), sonst ein schlichtes „Ende“; Pausen vor dem Abspann; lokale Prüfungen (genau ein Abspann, an letzter Stelle, reiner Sprechtext, Längengrenze); Fake-Standardantworten in `llm/fake_defaults.py`; Anzeige im Skript (`script.md`, Oberfläche).
- **Draußen:** Musik, Jingles, Geräusche; Inhaltsangabe des restlichen Buchs; Änderungen an der Zeichengrenze.

## Umsetzungsschritte

1. Tests (rot): Prüfregeln für `outro` in `tests/test_rewrite*.py`, Podcast-Verabschiedung in `tests/test_podcast*.py`, Pausen in `tests/test_tts*.py`, Fake-Lauf in `tests/test_pipeline*.py`.
2. `SegmentKind.OUTRO` in `models.py` (additiv, `schema_version` prüfen), Prüfungen in `rewrite.py`, Pause in `tts.py`.
3. Prompts `rewrite_system.md`/`rewrite.md` und `podcast_system.md`/`podcast.md`: Ansage- und Abspannregeln, Information `truncated` und erste Kapitelüberschrift in den Prompt geben. Beispiele in der Sprache des Buchs (Erkenntnis aus Task_13).
4. Längenregel prüfen: Ansage/Abspann nicht in die 130-%/175-%-Rechnung des Fließtexts einbeziehen oder die Grenze begründet anpassen; Entscheidung hier notieren.
5. Live-Stichprobe (`-m live`, ein Buch, Temp-Verzeichnis) für Hörbuch und Podcast.
6. Doku: `docs/architecture.md` (Segmentarten), `docs/api.md` falls `script`-Ausgabe betroffen, README (Known limitations), `Roadmap/README.md`.

## Tests

- Skript ohne `outro` oder mit `outro` nicht an letzter Stelle → `InvalidAnswerError` und eine Wiederholung.
- Bei `truncated=True` enthält der Prompt den Hinweis auf den Auszug; bei `False` nicht.
- Abspann > Längengrenze oder mit Markdown/Klammern → abgelehnt.
- Podcast: letzte Runde ist eine Verabschiedung, Prüfungen zu Rundenfolge bleiben gültig.
- Vor dem Abspann liegt die längere Pause; Fake-Lauf `convert` in beiden Modi grün.

## Akzeptanzkriterien

- Alle Tests grün (`uv run pytest`), `ruff check` sauber.
- Live-Stichprobe: Das Hörbuch endet hörbar mit einem Abspann, der den Auszug benennt; Gesamtlänge steigt um höchstens ≈ 20 s.
- README-Abschnitt „Known limitations“ angepasst.

## Offene Fragen / Annahmen

- Annahme: Die Stimme wird in der Ansage nicht genannt (wirkt bei Gemini-Stimmnamen unnatürlich); bei Bedarf beim Nutzer nachfragen.

## Notizen zu diesem Task

## Abschluss-Checkliste

- [ ] Tests grün
- [ ] Doku aktualisiert
- [ ] Erkenntnisse dokumentiert, README der Roadmap aktualisiert
- [ ] Archiviert

## Erkenntnisse für Folge-Agenten
