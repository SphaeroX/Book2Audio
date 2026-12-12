# Task_18: Wählbarer Detailgrad für Abbildungen und Tabellen

> ## ⚠️ PFLICHT – BEVOR DU IRGENDETWAS ANDERES TUST
>
> 1. **Lies als Allererstes die Datei `AGENTS.md` im übergeordneten Ordner `Roadmap/`** (von hier: `../AGENTS.md`) und befolge sie strikt.
> 2. **Deine allererste Aktion** ist, diese Datei in `RUN_Task_18.md` umzubenennen, um den Task als laufend zu markieren. Das passiert **noch bevor irgendein Code geschrieben** wird.

## Ziel

Nutzer wählen, wie ausführlich Abbildungen und Tabellen erklärt werden: „Kompakt“ (heutiges Verhalten: Kernaussage und wenige Schlüsselwerte) oder „Ausführlich“ (alle wesentlichen Werte; kleine Tabellen vollständig, große Tabellen strukturiert Zeile bzw. Gruppe für Gruppe).

## Kontext & Abhängigkeiten

- **Voraussetzung:** Task_17 ist archiviert. Auftrag des Nutzers vom 12.12.2026 (Known limitation „Explanations … summarise and name the key values, not every single number“).
- **Relevantes Vorwissen:** `figures.interpret_figures` und Prompts `figures[_system].md` (Didaktik-Regeln, „Tabellen nicht zellenweise“, lokale Prüfungen); Längenregel der Hörbuchfassung (130 %/175 %, `HARD_SCRIPT_RATIO`) – ausführliche Erklärungen verlängern das Skript; `ConvertOptions` (`extra="forbid"`, additiv erweitern); Web-API `POST /api/jobs`, Oberfläche `config-screen.js`, beide Wörterbücher in `i18n.js`.
- **Kosten:** `MAX_VISUALS` (gilt seit Task_14 nur für Läufe mit `max_chars`) bleibt unverändert; ganze Bücher werten jede Abbildung aus, der Detailgrad wirkt sich also auf alle Erklärungen aus.

## Umfang

- **Drin:** Option `figure_detail` (`compact` | `detailed`, Standard `compact`) in `ConvertOptions`, CLI (`--figure-detail`), Web-API, Oberfläche; zweite Prompt-Variante bzw. Prompt-Abschnitt; angepasste lokale Prüfungen (z. B. Mindestanzahl genannter Werte bei `detailed`, weiterhin reiner Sprechtext); Längenregel: Abbildungserklärungen getrennt berücksichtigen, damit `detailed` nicht `ScriptTooLongError` auslöst (Entscheidung begründet hier notieren); Auto-Mode darf `detailed` für Fachbücher vorschlagen? – nur wenn einfach, sonst draußen.
- **Draußen:** mehr als zwei Stufen; Änderungen an `MAX_VISUALS`.
- **Design:** Neues Steuerelement auf dem Konfigurations-Screen → zuerst im Design-Artefakt (`docs/design/book2audio-design.html` und Artefakt-Link aus `Roadmap/README.md`) ergänzen und abnehmen lassen (Roadmap/AGENTS.md, Abschnitt 6), dann umsetzen.

## Umsetzungsschritte

1. Design-Ergänzung vorlegen und Abnahme einholen; `docs/design.md` ergänzen.
2. Tests (rot): Option in Modellen/CLI/API (Validierung, Standard), Prompt-Auswahl, Prüfregeln je Stufe, Längenregel mit ausführlichen Erklärungen, Browser-Test des Steuerelements in beiden Sprachen.
3. Umsetzung in `figures.py`, Prompts, `pipeline.py`, `cli.py`, `web/api.py`, Oberfläche.
4. Live-Stichprobe mit dem Demo-Sachbuch in beiden Stufen; Längen und genannte Werte hier notieren.
5. Doku: `docs/architecture.md`, `docs/api.md`, README (CLI-Optionen, Known limitations), `Roadmap/README.md`.

## Tests

- Ohne Angabe → `compact`, Prompt identisch zum bisherigen (Regression).
- `detailed` → Prompt enthält die Ausführlich-Regeln; Tabelle mit ≤ 12 Zellen wird vollständig genannt (Prüfung auf alle Werte im Fake-Fall).
- Skript mit ausführlichen Erklärungen bleibt innerhalb der (angepassten) Längenregel.
- Ungültiger Wert → 422 mit bestehendem Fehlerformat; Oberfläche sendet den Wert.

## Akzeptanzkriterien

- Alle Tests grün (`uv run pytest`), `ruff check` sauber.
- Live: Im Demo-Sachbuch nennt `detailed` alle Tabellenwerte, `compact` bleibt wie bisher.

## Offene Fragen / Annahmen

- Annahme: Der Podcast-Modus nutzt dieselbe Option (Fachperson erklärt ausführlicher).

## Notizen zu diesem Task

## Abschluss-Checkliste

- [ ] Design-Ergänzung abgenommen
- [ ] Tests grün
- [ ] Doku aktualisiert
- [ ] Erkenntnisse dokumentiert, README der Roadmap aktualisiert
- [ ] Archiviert

## Erkenntnisse für Folge-Agenten
