# Task_01: Design-System und Kern-Screens (Abnahme)

> ## ⚠️ PFLICHT – BEVOR DU IRGENDETWAS ANDERES TUST
>
> 1. **Lies als Allererstes die Datei `AGENTS.md` im übergeordneten Ordner `Roadmap/`** (von hier: `../AGENTS.md`) und befolge sie strikt, insbesondere den Abschnitt "Design-Abnahme".
> 2. **Deine allererste Aktion** ist, diese Datei in `RUN_Task_01.md` umzubenennen, um den Task als laufend zu markieren. Das passiert **noch bevor irgendetwas erstellt** wird.

**Typ: Design-Abnahme** – Dieser Task schreibt keinen Anwendungscode. Er ist erst fertig, wenn der Nutzer das Design ausdrücklich abgenommen hat.

## Ziel

Für die lokale Web-Oberfläche von Book2Audio liegen das Design-System (Tokens, Grundkomponenten mit Zuständen, Hell und Dunkel) und die drei Kern-Screens als Design-Artefakt vor und sind abgenommen. Alle späteren Oberflächen-Tasks bauen auf dieser einen, verbindlichen Gestaltung auf.

## Kontext & Abhängigkeiten

- **Voraussetzung:** Keine (erster Task). Das Projekt ist initialisiert (`docs/`, Root-`AGENTS.md`).
- **Vorgaben aus dem Interview:** 
- **Marke:** keine Vorgaben (kein Logo, keine Hausfarben, keine Hausschrift). Produktname: Book2Audio.
- **Anmutung:** ruhig, konzentriert, hochwertig – eher „Hörbuch-Studio / Lesesaal“ als Tech-Dashboard. Klare Typo-Hierarchie, großzügiger Weißraum, genau eine Akzentfarbe. Keine generische KI-Optik (keine Lila-Verläufe, kein Glassmorphism, keine Emoji-Icons).
- **Farbschema:** Hell und Dunkel; folgt `prefers-color-scheme`, zusätzlich umschaltbar.
- **Plattformen:** Desktop zuerst (ab 1024 px), bis 375 px Breite nutzbar.
- **Barrierefreiheit:** WCAG-AA-Kontraste, sichtbarer Fokus, vollständige Tastaturbedienung.
- **Sprache der Oberfläche:** Deutsch.
- **Technische Randbedingung:** Die Umsetzung erfolgt ohne Build-Schritt als statisches HTML/CSS/JS (Vanilla, CSS-Variablen). Das Design darf keine framework-spezifische Komponentenbibliothek voraussetzen.
- **Kern-Screens:** (1) Start/Konfiguration, (2) Verarbeitung/Fortschritt, (3) Ergebnis mit Player und Skript.
- **Abnahme-Delegation:** Der Nutzer hat am 12.12.2026 entschieden, dass der Projektleiter-Agent (Hauptsession) das Design in seinem Namen abnimmt, damit die Umsetzung autonom durchläuft. Wo in dieser Datei „Nutzer“ steht, ist für die Abnahme der Projektleiter-Agent gemeint. Ein Subagent, der den Entwurf erstellt, nimmt ihn nie selbst ab.

## Umfang

**Gehört dazu:**

- Design-Tokens mit Namen und Werten für Hell und Dunkel: Farben (Flächen, Text, Akzent, Erfolg, Warnung, Fehler, Rahmen), Typografie (Familien, Größenstufen, Zeilenhöhen, Gewichte), Abstände, Radien, Schatten, Fokus-Ring, Übergänge.
- Grundkomponenten mit Zuständen (default, hover, focus, active, disabled, Fehler): Button (primär, sekundär, ghost), Datei-Dropzone, Segment-Schalter (Hörbuch/Podcast), Toggle (Auto-Mode), Auswahlfeld/Listbox für Stimmen mit Kurzbeschreibung, Stil-Chips, Texteingabe (freier Stil), Hinweis-Banner, Karte, Schritt-/Fortschrittsliste, Fortschrittsbalken, Audio-Player, Fehlermeldung/Toast, Farbschema-Umschalter.
- Screen 1 „Start/Konfiguration“: Dropzone für PDF, EPUB, MOBI; Modus Hörbuch/Podcast; Auto-Mode-Schalter (an = Stil und Stimme automatisch); manuelle Stil- und Stimmenwahl (im Podcast-Modus zwei Stimmen); Ausgabeformat MP3/WAV; Hinweis-Banner „Testbetrieb: Es werden nur die ersten 2.500 Zeichen verarbeitet“; Start-Button.
- Screen 2 „Verarbeitung“: Schritte Einlesen, Analyse, Abbildungen, Hörbuchfassung, Vertonung, Export mit Status (wartet, läuft, fertig, Fehler) und Gesamtfortschritt; Fehlerzustand mit Meldung; Abbrechen.
- Screen 3 „Ergebnis“: Audio-Player, Download, Buchtitel/Autor, verwendete Stimme(n) und Stil (im Auto-Mode mit Begründung), Skript-Ansicht mit erkennbar markierten Abbildungs-/Tabellen-Passagen (im Podcast-Modus als Dialog), Aktion „Neues Buch“.
- Alle drei Screens in Hell und Dunkel, jeweils Desktop und 375 px.

**Gehört nicht dazu:**

- Anwendungscode jeder Art, auch keine Theme- oder Token-Datei im Code (das übernimmt der erste Code-Task).

- Logo-Entwicklung, Marketing-/Landingpage.
- Weitere Screens (Bibliothek/Verlauf, Einstellungen, Stimmen-Hörproben).

## Umsetzungsschritte

1. Das Design als Claude-Design-Artefakt anlegen: Artifact-Tool mit `action: "quickstart"` aufrufen (`mcp__claude-artifacts__guide` mit `intent: "design"`; vor dem Entwurf zusätzlich `topic: "design"` lesen) und den dort genannten Typ verwenden. Ohne Artifact-Tool eine eigenständige HTML-Datei unter `docs/design/` anlegen.
2. Falls verfügbar, den Skill `frontend-design` für die gestalterische Richtung nutzen. Eine klare Richtung wählen (Schrift, Farbe, Dichte) und in zwei Sätzen begründen.
3. Design-System ausarbeiten: alle Tokens (Hell/Dunkel) und alle Komponenten aus „Gehört dazu“ mit Zuständen.
4. Die drei Kern-Screens auf Basis dieser Tokens und Komponenten entwerfen (Hell/Dunkel, Desktop/375 px), mit realistischen Inhalten (Beispielbuch: Carlo Rovelli, „Sieben kurze Lektionen über Physik“).
5. Kontraste für Text/Fläche und Akzent/Fläche gegen WCAG AA prüfen und die Werte nennen.
6. Denselben Stand als eigenständige HTML-Datei unter `docs/design/book2audio-design.html` ablegen (lokale Referenz für Code-Agenten; ohne externe Abhängigkeiten außer Webfonts). Scheitert das Artifact-Tool, ist diese Datei das Artefakt.
- Dem Nutzer den Link nennen, die wichtigsten Entscheidungen kurz erklären und ausdrücklich um Abnahme oder Änderungswünsche bitten.
- Änderungswünsche am selben Artefakt umsetzen und erneut vorlegen, bis der Nutzer ausdrücklich zustimmt.
- Abnahme unten im Abschnitt "Abnahme" dokumentieren, Link und Stand in `Roadmap/README.md` unter "Design-Referenz" eintragen, die abgenommenen Werte in `docs/design.md` festhalten.

## Abnahme

Ersetzt bei diesem Task die automatisierten Tests. Erst ausfüllen, wenn der Nutzer ausdrücklich zugestimmt hat; der Agent erklärt das Design nie selbst für abgenommen.

- **Abgenommen am:** 12.12.2026
- **Artefakt (Link/Pfad, Stand):** `docs/design/book2audio-design.html` (lokale, maßgebliche Fassung); inhaltsgleich als privates Artefakt https://claude.ai/artifact/8K3oBk1GzSbeS1fRJMx8qL (Version `1797036263-286f`).
- **Zustimmung des Nutzers (wörtlich):** Abnahme durch den Projektleiter-Agenten kraft Delegation des Nutzers vom 12.12.2026 (Antwort des Nutzers auf die Frage zur Design-Abnahme: „Autonom durchlaufen“). Wortlaut der Abnahme: „Abgenommen. Richtung ‚Lesesaal‘, Tokens, Komponenten und die drei Screens in Hell und Dunkel sind stimmig und vollständig; so umsetzen.“ Geprüft im Browser: Screen 1 (Konfiguration), Screen 3 (Ergebnis), Hell und Dunkel, Komponentenabschnitt.
- **Änderungen gegenüber dem ersten Entwurf:** Keine nach Vorlage. Vor der Vorlage hat der Entwurfs-Agent die helle Rahmenfarbe für Bedienelemente wegen des Kontrasts von #7F8A84 auf #77827C geändert und drei Layoutfehler behoben (Linie durch Abschnittsüberschriften, Dateizeile bei 375 px, Position des Abspielknopfs mobil).

## Akzeptanzkriterien

- Das Artefakt zeigt alle Tokens mit Namen und Werten für Hell und Dunkel.
- Alle Komponenten aus „Gehört dazu“ sind mit ihren Zuständen dargestellt.
- Die drei Kern-Screens liegen in Hell und Dunkel vor, je für Desktop und 375 px.
- Text- und Akzentkontraste erfüllen WCAG AA; die geprüften Paare stehen in `docs/design.md`.
- `docs/design/book2audio-design.html` existiert und lässt sich lokal im Browser öffnen.
- Der Nutzer hat das Design ausdrücklich abgenommen; der Abschnitt "Abnahme" ist vollständig ausgefüllt.
- `Roadmap/README.md` (Abschnitt "Design-Referenz") und `docs/design.md` enthalten den abgenommenen Stand.

## Offene Fragen / Annahmen

Keine. Annahme: Die Abnahme erfolgt durch den Projektleiter-Agenten (Delegation des Nutzers, siehe oben).

## Notizen zu diesem Task

Taskspezifische Informationen während der Arbeit hier festhalten. Taskübergreifendes gehört in `Roadmap/README.md`.

**Entwurf vom 12.12.2026 (Subagent, zur Abnahme durch den Projektleiter vorgelegt):**

- **Gewählte Richtung „Lesesaal“:** kühles, steingraues Papier (`#F1F2EE`), tintenschwarzer Text, als einzige Akzentfarbe das tiefe Grün einer Bibliotheks-Leselampe (`#1B6A4E`, dunkel `#5DBA97`); Literata (Buchschrift) für alles, was zum Buch gehört, Hanken Grotesk für die Bedienung; großzügige Dichte (16 px, 44 px Bedienhöhe, 4-px-Raster). Begründung: Die Zweistimmigkeit trennt Werk und Werkzeug und trägt die „Hörbuch-Studio / Lesesaal“-Anmutung ohne Dekoration; der Akzent bleibt für Primäraktion, Auswahl, Fortschritt und Fokus reserviert und vermeidet die gängigen KI-Paletten (Creme/Terrakotta, Schwarz/Neon, Lila-Verlauf).
- **Lieferobjekte:** `docs/design/book2audio-design.html` (eigenständig, CSS inline, Tokens als Custom Properties, Hell/Dunkel über `[data-theme]` und `prefers-color-scheme`, Umschalter oben rechts; Abschnitte Richtung, Tokens, Typografie, Komponenten mit Zuständen, drei Screens je Desktop 1200 px und 375 px in Hell und Dunkel plus Varianten Podcast, Auto-Mode an, Fehlerzustand; Kontrasttabelle live berechnet). Textfassung: `docs/design.md`.
- **Artefakt:** https://claude.ai/artifact/8K3oBk1GzSbeS1fRJMx8qL (privat, Stand Version `1797036263-286f`, inhaltlich identisch mit der HTML-Datei). Veröffentlicht als eigenständige HTML-Seite, nicht im Design-Canvas-Typ: Der Canvas-Typ verlangt ein eigenes `.dc.html`-Format ohne skriptgebautes Markup; die Screens sind aber bewusst als übernehmbares HTML/CSS mit Container-Queries gebaut. Dabei wurde ein leerer Canvas „Book2Audio – Design-System und Kern-Screens“ angelegt (https://claude.ai/artifact/NU6sozgqJyumYEBQW72upW); er ist ungenutzt und kann gelöscht werden.
- **Geprüft:** Kontraste rechnerisch (alle Paare AA, Werte in `docs/design.md`); Darstellung im Browser-Pane (Desktop-Frames, 375-px-Frames, Dunkel-Komponenten); kein horizontaler Überlauf in den 375-px-Frames. Korrigiert: Legenden-Darstellung in Fieldsets, Dateizeile und Player bei 375 px, `--color-border-strong` hell.
- **Offene Punkte / Annahmen:** Gemini-Stimmen-Beschreibungen (Kore, Charon, Puck, Rasalgethi, Sulafat, Gacrux) folgen der Stimmentabelle in `docs/research/gemini-api.md`; die neue Voice Library (`de-de-storyteller-*`, `de-de-podcaster-*`) ist im Design nicht berücksichtigt – die Listbox trägt aber beliebig viele Einträge. Maximalgröße 50 MB, Länge „Eigener Stil“ 200 Zeichen, MP3 128 kbit/s und Toast-Dauer 6 s sind Annahmen. Skripttexte sind eigene Beispieltexte, keine Buchzitate. Ein Download-Link funktioniert im Artefakt-Viewer nicht (Sandbox), in der lokalen App schon. Tastaturbedienung nur stichprobenartig, kein Screenreader-Test.

## Abschluss-Checkliste

Reihenfolge und Details stehen in `AGENTS.md`, Abschnitte "Design-Abnahme" und "Abschluss- und Archivierungs-Workflow".

- [ ] Design vom Nutzer ausdrücklich abgenommen, Abschnitt "Abnahme" ausgefüllt
- [ ] `Roadmap/README.md` (Design-Referenz) und `docs/design.md` aktualisiert
- [ ] Abschnitt "Erkenntnisse für Folge-Agenten" unten ausgefüllt
- [ ] Folge-Tasks geprüft: UI-Tasks verweisen auf das abgenommene Design
- [ ] Datei ohne `RUN_` nach `Roadmap/Archiv/` verschoben

## Erkenntnisse für Folge-Agenten

- **Umgesetzt (und Abweichungen vom Plan):** Design-System und die drei Kern-Screens liegen als eine eigenständige HTML-Datei vor (`docs/design/book2audio-design.html`), die Textfassung in `docs/design.md`. Abweichung: Das Artefakt ist eine normale HTML-Seite, nicht der Design-Canvas-Typ, weil dessen Format kein übernehmbares Markup erlaubt hätte. Die lokale HTML-Datei ist maßgeblich.
- **Wichtige Design-Entscheidungen und ihre Gründe:** Richtung „Lesesaal“: steingraues Papier, tintenschwarzer Text, genau eine Akzentfarbe (Leselampen-Grün, hell #1B6A4E, dunkel #5DBA97) nur für Primäraktion, Auswahl, Fortschritt und Fokus. Literata für alles, was zum Buch gehört (Titel, Autor, Skript), Hanken Grotesk für die Bedienung; beide mit System-Fallbacks, damit die App auch ohne Netz gut aussieht. 16 px Grundschrift, 44 px Bedienhöhe, 4-px-Raster. Alle 32 Kontrastpaare bestehen WCAG AA.
- **Was der Nutzer ausdrücklich wollte oder abgelehnt hat:** Der Nutzer hat die Abnahme delegiert und keine inhaltlichen Vorgaben gemacht. Er kann nachträglich Änderungen verlangen; dann zuerst das Design anpassen, danach den Code.
- **Auswirkungen auf Folge-Tasks (Tokens, Komponenten, Screens):**
  - Task_02 übernimmt alle Tokens aus `docs/design.md` nach `tokens.css`. Die Dunkel-Werte stehen im Entwurf doppelt (für `[data-theme="dark"]` und für `prefers-color-scheme`); beim Übernehmen beide Stellen konsistent halten.
  - Das übernehmbare Markup der Screens steht in den `<template>`-Blöcken der HTML-Datei; die sichtbaren Frames werden per JavaScript daraus erzeugt.
  - Der Player zeigt eine Tonspur (Wellenform), deren gehörter Teil grün nachläuft. Task_11 muss die Spitzenwerte dafür aus der Audiodatei gewinnen (im Browser dekodieren oder von der API liefern lassen); eine schlichte Suchleiste ist nur die Rückfallebene.
  - Annahmen aus dem Entwurf, die Task_10/Task_11 übernehmen: Upload-Limit 50 MB, freier Stil bis 200 Zeichen, Toast verschwindet nach 6 s. Die Zusammenfassung rechts zeigt „Verarbeitet werden 2.500 von N Zeichen“ – die API sollte dafür die Gesamtzeichenzahl des Buchs liefern können.
  - Genutzte CSS-Funktionen (`:has()`, Container-Queries, `text-wrap: balance`) setzen einen aktuellen Browser voraus; geprüft wurde nur Chromium.
  - Tastaturbedienung und Screenreader sind im Entwurf nur stichprobenartig geprüft; Task_11 prüft sie am echten Code.
