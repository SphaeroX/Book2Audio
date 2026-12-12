# Task_19: Ergebnisse der Web-Oberfläche dauerhaft behalten

> ## ⚠️ PFLICHT – BEVOR DU IRGENDETWAS ANDERES TUST
>
> 1. **Lies als Allererstes die Datei `AGENTS.md` im übergeordneten Ordner `Roadmap/`** (von hier: `../AGENTS.md`) und befolge sie strikt.
> 2. **Deine allererste Aktion** ist, diese Datei in `RUN_Task_19.md` umzubenennen, um den Task als laufend zu markieren. Das passiert **noch bevor irgendein Code geschrieben** wird.

## Ziel

Fertige Hörbücher aus der Web-Oberfläche überleben einen Serverneustart. Die Oberfläche zeigt eine Liste früherer Ergebnisse (Titel, Autor, Modus, Stimme, Dauer, Datum), aus der man sie wieder abspielen, herunterladen oder löschen kann.

## Kontext & Abhängigkeiten

- **Voraussetzung:** Task_18 ist archiviert. Auftrag des Nutzers vom 12.12.2026 (Known limitation „Results of the web interface are deleted when the server starts“). Benutzerkonten und Mehrbenutzerbetrieb bleiben Nicht-Ziele (lokale Einzelplatz-App).
- **Relevantes Vorwissen:** `web/jobs.py` (`JobManager`, Jobs nur im Speicher, `purge_leftovers` beim Start), `web/app.py` (`lifespan`), `web/uploads.py`, Ordner `data/jobs/<id>/` mit `result.json` (`models.ConversionResult`); Endpunkte in `docs/api.md`; Oberfläche mit drei Screens (`config-screen.js`, `progress-screen.js`, `result-screen.js`), Player `player.js`.

## Umfang

- **Drin:** Beim Start fertige Jobs (`result.json` vorhanden und gültig) aus `data/jobs/` laden statt löschen; unfertige/abgebrochene Reste und verwaiste Uploads weiterhin entfernen; `GET /api/jobs` (Liste, neueste zuerst); bestehendes `DELETE /api/jobs/{id}` löscht auch den Ordner; Oberfläche: Bereich „Frühere Hörbücher“ mit Öffnen (Ergebnis-Screen), Download, Löschen (mit Bestätigung); Texte in beiden Wörterbüchern; optionale Speichergrenze (Anzahl oder MB) in `config.py` mit Hinweis statt automatischem Löschen – Entscheidung hier notieren.
- **Draußen:** Konten, Teilen, Synchronisierung, Suche/Filter.
- **Design:** Die Ergebnisliste ist eine neue Komponente → zuerst im Design-Artefakt ergänzen und abnehmen lassen (Roadmap/AGENTS.md, Abschnitt 6).

## Umsetzungsschritte

1. Design-Ergänzung vorlegen und Abnahme einholen; `docs/design.md` ergänzen.
2. Tests (rot): Wiederherstellen nach Neustart (zweite App-Instanz auf demselben `data/`), Aufräumen unfertiger Reste, Liste und Löschen über die API, Pfadsicherheit (IDs nie als Pfad, nur bekannte Ordner), Browser-Test der Liste in beiden Sprachen.
3. `JobManager`: Laden beim Start, Liste, Löschen mit Ordner; `web/api.py`: `GET /api/jobs`.
4. Oberfläche: Liste, Aktionen, leerer Zustand.
5. Doku: `docs/api.md`, `docs/architecture.md`, README (Known limitations), `Roadmap/README.md` (Eintrag Task_10 „Altordner werden beim Serverstart gelöscht“ aktualisieren).

## Tests

- Fertiger Job → nach Neustart in `GET /api/jobs` und unter `/api/jobs/{id}/audio` abrufbar.
- Laufender/abgebrochener/fehlgeschlagener Job → nach Neustart entfernt.
- Beschädigtes `result.json` → übersprungen und entfernt, Server startet trotzdem.
- `DELETE` entfernt Eintrag und Ordner; unbekannte ID → `not_found`.

## Akzeptanzkriterien

- Alle Tests grün (`uv run pytest`), `ruff check` sauber.
- Manuell im Fake-Betrieb: Hörbuch erzeugen, Server neu starten, Hörbuch in der Liste abspielen.

## Offene Fragen / Annahmen

- Annahme: Gespeichert wird nur `data/jobs/<id>/`; der ursprüngliche Upload wird nach Abschluss nicht aufbewahrt.

## Notizen zu diesem Task

## Abschluss-Checkliste

- [ ] Design-Ergänzung abgenommen
- [ ] Tests grün
- [ ] Doku aktualisiert
- [ ] Erkenntnisse dokumentiert, README der Roadmap aktualisiert
- [ ] Archiviert

## Erkenntnisse für Folge-Agenten
