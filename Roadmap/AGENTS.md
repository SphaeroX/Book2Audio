# Roadmap-Regelwerk für KI-Agenten – Book2Audio

Diese Datei legt fest, wie Tasks dieses Projekts abgearbeitet werden. Lies sie vollständig, bevor du an einem Task arbeitest, und halte dich strikt daran. Die Regeln sind bewusst starr: Mehrere Agenten arbeiten nacheinander am selben Projekt, und nur ein einheitlicher Ablauf stellt sicher, dass jeder den Stand des Vorgängers findet.

## 1. Ordner-Logik

| Ort | Inhalt |
|---|---|
| `Roadmap/Tasks/` | Offene und aktuell laufende Tasks (`Task_01.md`, `Task_02.md`, ...). |
| `Roadmap/Archiv/` | Vollständig erledigte Tasks. |
| `tests/` (Hauptverzeichnis des Projekts, **nicht** in `Roadmap/`) | Die permanente Testing-Suite des Projekts. |
| `Roadmap/README.md` | Projekt- und taskübergreifendes Gedächtnis: Ziel, Status, globale Entwicklungsinfos, Auffälligkeiten. |

## 2. Strikte Reihenfolge

Die Tasks in `Roadmap/Tasks/` werden streng numerisch nacheinander abgearbeitet: erst `Task_01`, dann `Task_02`, dann `Task_03` und so weiter. Es wird nie ein Task übersprungen, vorgezogen oder parallel begonnen. Der nächste Task ist immer der mit der kleinsten Nummer, der noch in `Roadmap/Tasks/` liegt.

Liegt dort eine Datei mit dem Präfix `RUN_`, ist das der laufende Task: Mache dort weiter, statt einen neuen zu beginnen. Es darf nie mehr als eine `RUN_`-Datei geben.

## 3. Start-Prozedur (`RUN`-Kürzel)

Wenn du einen Task beginnst, ist die **allererste Aktion** das Umbenennen der Task-Datei: Setze `RUN_` vor den Dateinamen.

```
Task_01.md  →  RUN_Task_01.md
```

Das passiert vor allem anderen: bevor du Code schreibst, planst oder recherchierst. So ist auf einen Blick erkennbar, welcher Task gerade läuft. Verwende `git mv`, wenn das Projekt ein Git-Repository ist.

Danach, in dieser Reihenfolge:

1. `Roadmap/README.md` lesen.
2. Den laufenden Task vollständig lesen.
3. Die Abschnitte "Erkenntnisse für Folge-Agenten" der Vorgänger-Tasks in `Roadmap/Archiv/` lesen, mindestens die der Tasks, von denen dieser Task abhängt.
4. Enthält der Task einen Abschnitt "Research vorab", diesen vollständig abarbeiten, bevor Code entsteht: Theorie recherchieren und in `docs/research/` aufarbeiten, Testorakel ableiten, Link im Task eintragen. Den Abschnitt nie überspringen und nie erst nach dem Code nachholen; einen fehlenden Abschnitt nicht eigenmächtig hinzufügen, sondern bei Bedarf beim Nutzer anregen.

## 4. Informations-Trennung

- **Taskspezifische** Informationen (Entscheidungen, Stolpersteine, Notizen zu diesem Task) gehören in die jeweilige Task-Datei.
- **Projekt- und taskübergreifende** Informationen (Architekturentscheidungen, globales Wissen, Besonderheiten, die mehrere Tasks betreffen) gehören in `Roadmap/README.md`.

Im Zweifel: Würde ein Agent bei einem *anderen* Task davon profitieren? Dann in die README.

## 5. Testing-Pflicht

Ist ein Task fertig programmiert, muss alles zwingend durch Testing bestätigt werden. Die dafür erstellten Tests liegen **permanent** im Hauptverzeichnis unter `tests/` und bauen dort eine dauerhafte Testing-Suite auf. Sie werden nie in `Roadmap/` abgelegt und beim Archivieren eines Tasks nie gelöscht.

Testing-Suite dieses Projekts: `pytest`, aufgerufen mit `uv run pytest` (ohne Netzwerk und ohne API-Kosten). Tests gegen die echte Gemini-API tragen den Marker `live` und laufen nur gezielt mit `uv run pytest -m live` (jeder Lauf nutzt `--max-chars 2500` bzw. `max_chars = PREVIEW_CHARS`, verarbeitet also höchstens 2.500 Zeichen Fließtext). Details und weitere Befehle stehen in `docs/testing.md`.

Ausnahme: Design-Tasks (`Typ: Design-Abnahme`) schreiben keinen Code; bei ihnen ersetzt die ausdrückliche Abnahme durch den Nutzer das Testing (Abschnitt 6).

Schlägt das Testing fehl, wird der Task nicht archiviert: Er bleibt als `RUN_Task_NN.md` in `Roadmap/Tasks/`, bis die Tests bestehen. Bestehende Tests werden nicht abgeschwächt oder gelöscht, um Grün zu erreichen; der Fehler liegt in der Implementierung.

## 6. Design-Abnahme

Dieses Projekt hat eine Benutzeroberfläche. Das Design wird vor dem ersten UI-Code in festen Design-Tasks (Task_01) erstellt und vom Nutzer abgenommen.

- **Design-Tasks** (Kennzeichnung `Typ: Design-Abnahme` oben in der Task-Datei) erstellen das Design als Claude-Design-Artefakt (Artifact-Tool: zuerst `quickstart`, dann den Typ Design System bzw. Design verwenden; ohne Artifact-Tool als HTML-Datei unter `docs/design/`). Sie schreiben keinen Anwendungscode.
- **Abnahme statt Tests.** Für Design-Tasks ersetzt die ausdrückliche Abnahme durch den Nutzer die Testing-Pflicht aus Abschnitt 5. Lege das Design vor, iteriere am selben Artefakt, bis der Nutzer ausdrücklich zustimmt. Erkläre ein Design nie selbst für abgenommen; ohne Zustimmung bleibt der Task als `RUN_` liegen.
- **Dokumentation der Abnahme:** Datum, Link des Artefakts und die Zustimmung des Nutzers im Abschnitt "Abnahme" der Task-Datei; Link und Stand in `Roadmap/README.md` unter "Design-Referenz"; die abgenommenen Werte (Tokens, Komponenten, Screens) in `docs/design.md`.
- **Design-Treue:** Alle späteren Tasks setzen das abgenommene Design um. Gestaltungswerte kommen nur aus den zentralen Design-Tokens, nie fest eingetragen. Was das Design nicht abdeckt (neue Komponente, neues Muster, Abweichung), wird zuerst im Artefakt ergänzt und vom Nutzer abgenommen, dann implementiert.

**Projektspezifische Delegation der Abnahme (Entscheidung des Nutzers vom 12.12.2026):** Der Nutzer hat die Design-Abnahme für dieses Projekt an den Projektleiter-Agenten (die koordinierende Hauptsession) übertragen, damit die Umsetzung autonom durchläuft. Dessen ausdrückliche Abnahme gilt als Abnahme des Nutzers und wird im Abschnitt "Abnahme" so vermerkt. Ein Subagent, der einen Entwurf erstellt oder umsetzt, erklärt ihn weiterhin nie selbst für abgenommen.

## 7. Abschluss- und Archivierungs-Workflow

War das Testing erfolgreich (bei Design-Tasks: liegt die ausdrückliche Abnahme des Nutzers vor), passieren vor dem Verschieben ins Archiv noch genau drei Dinge, in dieser Reihenfolge:

1. **Erkenntnisse dokumentieren.** Schreibe wichtige Erkenntnisse, Learnings und Details unten in die aktuelle Task-Datei, in den Abschnitt "Erkenntnisse für Folge-Agenten". Nachfolgende Agenten profitieren davon bei späteren Tasks.
2. **Folge-Tasks prüfen und anpassen.** Wenn vorne etwas fertig wird, ändert sich hinten oft etwas. Prüfe, ob sich für die darauffolgenden Tasks (`Task_02`, `Task_03` usw.) etwas geändert hat, und passe sie bei Bedarf an. Aktualisiere ebenso die `Roadmap/README.md`: den aktuellen Status und alle neuen taskübergreifenden Erkenntnisse.
3. **Ins Archiv verschieben.** Erst wenn Testing bzw. Abnahme, Erkenntnis-Dokumentation und die Anpassung der Folge-Tasks erledigt sind, wird der Task **ohne** das `RUN_`-Präfix nach `Roadmap/Archiv/` verschoben:

   ```
   Roadmap/Tasks/RUN_Task_01.md  →  Roadmap/Archiv/Task_01.md
   ```

Danach kann der nächste Task begonnen werden (Abschnitt 3). Liegt in `Roadmap/Tasks/` kein Task mehr, ist die Roadmap abgeschlossen: Setze den Status in der `Roadmap/README.md` entsprechend und melde das dem Nutzer.

## 8. Zusammenspiel mit dem restlichen Projekt

Die Root-`AGENTS.md` und `docs/` gelten zusätzlich (z. B. TDD, Umgebung, Code-Style). Bei Widerspruch zu diesem Regelwerk anhalten und beim Nutzer nachfragen.
