# Design der Web-Oberfläche

> Wann lesen: bevor du an der Oberfläche arbeitest.

**Status: abgenommen am 12.12.2026** (Task_01, Abnahme durch den Projektleiter-Agenten kraft Delegation des Nutzers). Die Werte sind verbindlich; Änderungen nur über eine erneute Abnahme.

Visuelle Referenz mit allen Zuständen und bedienbaren Screens: [`docs/design/book2audio-design.html`](design/book2audio-design.html) (lokal im Browser öffnen). Diese Datei ist die maschinenlesbare Textfassung; bei Abweichungen gilt das CSS in der HTML-Datei, und beide werden gemeinsam gepflegt.

## Richtung

„Lesesaal“: kühles, steingraues Papier, tintenschwarzer Text, als einzige Farbe das tiefe Grün einer Bibliotheks-Leselampe. Literata (Buchschrift) trägt alles, was zum Buch gehört (Titel, Autor, Skript), Hanken Grotesk die Bedienung. Der Akzent ist reserviert für Primäraktion, Auswahl, Fortschritt und Fokus. Dichte großzügig: 16 px Grundschrift, 44 px Bedienhöhe, 4-px-Raster. Keine Großbuchstaben-Labels, keine Emoji, Icons als Inline-SVG (24er Raster, Strich 1,75, `stroke="currentColor"`).

## Technische Umsetzung der Tokens

- Alle Werte sind CSS-Custom-Properties. Nicht-Farb-Tokens stehen in `:root`.
- Farben: Hell in `:root, [data-theme="light"]`, Dunkel in `[data-theme="dark"]` **und** identisch in `@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) { … } }`. Beide Dunkel-Blöcke immer gemeinsam ändern.
- Farbschema-Umschalter: „System“ entfernt `data-theme` am `<html>`, „Hell“/„Dunkel“ setzen es; Wahl in `localStorage` merken (mit try/catch).
- Layouts reagieren auf die Breite des Containers `.app` (`container: app / inline-size`, Abfragen `@container app (min-width: 600px | 900px)` und `(max-width: 420px)`). In der App sitzt `.app` direkt im `<body>`, damit entspricht das der Fensterbreite.
- Klassen mit Präfix `doc-` und die Zustandshilfsklassen `.is-hover`, `.is-focus`, `.is-active`, `.is-checked` dienen nur dem Design-Dokument; in der App greifen `:hover`, `:focus-visible`, `:active`, `:checked`. (`.is-error`, `.is-disabled`, `.is-dragover`, `.is-indeterminate` sind echte Zustandsklassen.)
- Keine Werte fest eintragen, immer über Tokens.

## Tokens

### Farben

| Token | Hell | Dunkel | Verwendung |
|---|---|---|---|
| `--color-bg` | `#F1F2EE` | `#121816` | Seitenhintergrund |
| `--color-surface` | `#FBFBF9` | `#19211E` | Karten, Eingabefelder, App-Leiste |
| `--color-surface-raised` | `#FFFFFF` | `#212A26` | Player, gewähltes Segment, Toast |
| `--color-surface-sunken` | `#E6E9E3` | `#0D1210` | Segment-Spur, Tags, Begründung, Balkenspur |
| `--color-control-hover` | `#E9ECE6` | `#232D29` | Hover-Fläche neutraler Bedienelemente |
| `--color-control-active` | `#DDE1DA` | `#2B3632` | Gedrückt-Fläche neutraler Bedienelemente |
| `--color-text` | `#17201C` | `#E3E8E4` | Haupttext |
| `--color-text-muted` | `#4B5751` | `#A8B3AD` | Sekundärtext, Hinweise |
| `--color-text-subtle` | `#5E6A64` | `#8F9B95` | Platzhalter, Zeitangaben |
| `--color-border` | `#D2D7D0` | `#2D3833` | Trennlinien, Kartenrahmen (dekorativ) |
| `--color-border-strong` | `#77827C` | `#6C7A73` | Rahmen von Bedienelementen (≥ 3 : 1) |
| `--color-accent` | `#1B6A4E` | `#5DBA97` | Primärbutton, Auswahl, Fortschritt |
| `--color-accent-hover` | `#155B42` | `#73C7A6` | Primärbutton Hover |
| `--color-accent-active` | `#0F4C36` | `#4AA683` | Primärbutton gedrückt |
| `--color-accent-subtle` | `#DDEBE3` | `#1C3A2F` | Gewählte Chips/Stimmen, Info-Banner, Passagen |
| `--color-accent-text` | `#18624A` | `#6CC3A1` | Akzent als Textfarbe |
| `--color-on-accent` | `#FFFFFF` | `#0A1E16` | Text/Icon auf Akzentfläche |
| `--color-focus` | `#1B6A4E` | `#6CC3A1` | Fokus-Ring |
| `--color-success` | `#3A6A1E` | `#9DC97C` | Erfolg (Text/Icon) |
| `--color-success-subtle` | `#E4EDDA` | `#22321A` | Erfolg (Fläche) |
| `--color-warning` | `#855000` | `#E2B460` | Warnung (Text/Icon) |
| `--color-warning-subtle` | `#F5EAD4` | `#352A14` | Warnung (Fläche) |
| `--color-error` | `#A5302A` | `#F08B81` | Fehler (Text/Icon/Rahmen) |
| `--color-error-subtle` | `#F7E2DF` | `#3A1E1B` | Fehler (Fläche) |
| `--color-disabled-bg` | `#E3E6E1` | `#232C28` | Deaktivierte Fläche |
| `--color-disabled-text` | `#737D78` | `#75817B` | Deaktivierter Text |
| `--color-toggle-off` | `#77827C` | `#6C7A73` | Toggle-Spur aus |
| `--color-knob` | `#FFFFFF` | `#E3E8E4` | Toggle-Knopf aus (an: `--color-on-accent`) |

### Schatten (je Schema)

| Token | Hell | Dunkel |
|---|---|---|
| `--shadow-1` | `0 1px 2px rgba(23,32,28,.06), 0 1px 1px rgba(23,32,28,.04)` | `0 1px 2px rgba(0,0,0,.4)` |
| `--shadow-2` | `0 8px 24px rgba(23,32,28,.12), 0 2px 6px rgba(23,32,28,.06)` | `0 12px 32px rgba(0,0,0,.5), 0 2px 6px rgba(0,0,0,.35)` |

### Typografie (schemaunabhängig)

| Token | Wert |
|---|---|
| `--font-serif` | `"Literata", "Iowan Old Style", "Charter", "Cambria", Georgia, serif` |
| `--font-sans` | `"Hanken Grotesk", "Segoe UI", system-ui, -apple-system, "Helvetica Neue", Arial, sans-serif` |
| `--text-xs` / `--text-sm` / `--text-base` / `--text-md` | `0.8125rem` (13) / `0.875rem` (14) / `1rem` (16) / `1.125rem` (18) |
| `--text-lg` / `--text-xl` / `--text-2xl` / `--text-3xl` | `1.375rem` (22) / `1.75rem` (28) / `2.25rem` (36) / `3rem` (48) |
| `--leading-tight` / `--leading-snug` / `--leading-normal` / `--leading-relaxed` | `1.15` / `1.3` / `1.5` / `1.7` |
| `--weight-regular` / `--weight-medium` / `--weight-semibold` | `400` / `500` / `600` |
| `--tracking-tight` | `-0.01em` |

Im Entwurf über Google Fonts: `Hanken Grotesk` 400/500/600, `Literata` (opsz 7–72) 400/500/600 und 400 kursiv. **In der App (seit Task_11) keine Webfonts:** Die Oberfläche lädt nichts von fremden Hosts, die Schriftdateien liegen nicht im Repository. Es greifen die Fallback-Ketten aus `--font-serif`/`--font-sans` (unter Windows Cambria/Georgia bzw. Segoe UI); sind Literata oder Hanken Grotesk lokal installiert, werden sie genutzt. Layout hängt nicht davon ab. Sollen die Originalschriften kommen, als WOFF2 unter `web/static/fonts/` mit `@font-face` in `tokens.css` einbinden (Lizenz: SIL OFL).

### Abstände, Radien, Maße, Bewegung, Fokus

| Token | Wert | Verwendung |
|---|---|---|
| `--space-1` … `--space-6` | 4, 8, 12, 16, 20, 24 px | Innenabstände, Lücken |
| `--space-8`, `--space-10`, `--space-12`, `--space-16` | 32, 40, 48, 64 px | Abschnitte, Seitenränder |
| `--radius-sm` | 4px | Tags, Datei-Icon, Tempo-Knopf |
| `--radius-md` | 8px | Buttons, Eingaben, Banner, Stimmen-Kacheln, Toast |
| `--radius-lg` | 12px | Karten, Dropzone, Player |
| `--radius-pill` | 999px | Segment-Schalter, Chips, Toggle, Balken |
| `--control-height` / `--control-height-sm` | 44px / 36px | Bedienhöhe normal / klein |
| `--layout-max` | 1120px | maximale Inhaltsbreite |
| `--measure-text` | 68ch | maximale Zeilenlänge Skript |
| `--app-bar-height` | 64px | App-Leiste |
| `--duration-fast` / `--duration-base` / `--duration-slow` | 120ms / 200ms / 320ms | Hover / Toggle / Fortschrittsbalken |
| `--ease-standard` | `cubic-bezier(0.2, 0, 0, 1)` | alle Übergänge |
| `--focus-ring-width` / `--focus-ring-offset` | 2px / 2px | Fokus-Ring |
| `--focus-ring` | `0 0 0 2px var(--color-bg), 0 0 0 4px var(--color-focus)` | als `box-shadow`, `outline: none` |

**Abgeleitete Komponenten-Maße** (Task_02, keine neuen Gestaltungswerte: im Entwurf stehen sie direkt im Komponenten-CSS; in `tokens.css` sind sie benannt, damit außerhalb von `tokens.css` kein Wert fest steht): `--border-width` 1px, `--border-width-dashed` 1.5px (Dropzone), `--icon-size` 20px, `--icon-size-sm` 18px (Statuszeile), `--icon-size-lg` 32px (Dropzone), `--wordmark-icon-size` 26px, `--icon-stroke` 1.75, `--segmented-padding` 3px, `--segmented-gap` 2px. Seit Task_11 (Werte aus dem Komponenten-CSS des Entwurfs): `--leading-none` 1, `--space-0-5` 2px, `--radius-xs` 3px, `--icon-size-xs` 16px (Feldfehler), `--icon-size-2xs` 14px (Tags, Passagen-Label), `--icon-size-play` 24px, `--icon-stroke-bold` 2.25 (Haken), `--underline-offset` 3px, `--file-icon-width` 40px, `--file-icon-height` 48px, `--toggle-width` 48px, `--toggle-height` 28px, `--toggle-knob` 22px, `--toggle-inset` 3px, `--toggle-travel` 20px, `--radio-dot-size` 8px, `--voice-tile-min` 210px, `--step-icon-size` 28px, `--step-line-width` 2px, `--step-body-offset` 3px, `--spinner-border` 2px, `--duration-spin` 0.9s, `--duration-indeterminate` 1.4s, `--progress-height` 8px, `--player-play-size` 56px, `--player-play-size-sm` 48px, `--player-track-height` 48px, `--player-rate-height` 28px, `--waveform-bar-min` 2px, `--waveform-head-width` 2px, `--toast-max` 380px, `--toast-close-size` 32px, `--toast-close-offset` 6px, `--passage-edge` 3px, `--turn-speaker-col` 96px, `--sidebar-width` 320px, `--summary-label-col` 7.5em, `--measure-title` 26ch, `--measure-lede` 56ch, `--measure-hint` 52ch, `--measure-section-hint` 60ch. Weitere Ableitungen bei Bedarf hier ergänzen.

In der App ist `--focus-ring` als ausgeschriebener Wert hinterlegt (`0 0 0 2px var(--color-bg), 0 0 0 4px var(--color-focus)`), im Entwurf als gleichwertiges `calc()` aus `--focus-ring-offset`/`--focus-ring-width`.

`prefers-reduced-motion: reduce` schaltet Animationen und Übergänge ab (Spinner zeigt einen statischen Halbring).

## Typografie-Hierarchie

| Rolle | Schrift | Größe | Gewicht | Zeilenhöhe |
|---|---|---|---|---|
| Buchtitel (Ergebnis) | serif | `--text-3xl` (unter 600 px `--text-2xl`), max. 26ch, `text-wrap: balance` | 500 | tight |
| Buchtitel (Verarbeitung), Seitentitel | serif | `--text-2xl` (unter 600 px Seitentitel `--text-xl`) | 500 | tight |
| Autor | serif kursiv | `--text-md`, `--color-text-muted` | 400 | normal |
| Abschnittstitel, Kartentitel | sans | `--text-md` | 600 | snug |
| Fließtext UI | sans | `--text-base` | 400 | normal |
| Skript | serif | `--text-md`, max. `--measure-text`, `hyphens: auto` | 400 | relaxed |
| Labels | sans | `--text-sm` | 600 | normal |
| Hinweise | sans | `--text-sm`, `--color-text-muted` | 400 | normal |
| Tags, Bildunterschriften | sans | `--text-xs` | 500 | normal |
| Zahlen (Zeiten, Prozent) | `font-variant-numeric: tabular-nums` | | | |

## Komponenten

Alle Bedienelemente: Fokus über `:focus-visible` mit `--focus-ring`; deaktiviert mit `--color-disabled-bg`/`--color-disabled-text` und `cursor: not-allowed`.

| Komponente | Klassen / Markup | Zustände | Wichtigste Maße |
|---|---|---|---|
| Button | `.btn` + `--primary` / `--secondary` / `--ghost` / `--danger`; `--sm`, `--block`, `--icon`; Icon-SVG vor dem Text | default, hover, focus, active, disabled; danger = Abbruch/Fehleraktion | Höhe 44 (sm 36), Padding 0 20 (sm 0 12), Radius md, 16/600, Icon 20, Lücke 8 |
| Datei-Dropzone | `label.dropzone` mit unsichtbarem `input[type=file]` über der ganzen Fläche; nach Wahl `.file-chosen` (Typ-Kachel, Titel serif, Meta, Button „Ändern“) | default, hover, focus (focus-within), aktiv `.is-dragover`, `.is-disabled`, `.is-error` + `.field-error` darunter | Padding 32/24, Rahmen 1,5 gestrichelt `--color-border-strong`, Radius lg, Icon 32 |
| Segment-Schalter | `fieldset.segmented` > `label.segmented__option` > `input[type=radio]` + `span.segmented__label`; `--block`, `--sm` | default, hover, focus, checked (Fläche raised, 1 px Akzentrahmen, Akzenttext, 600), disabled; kein Fehlerzustand | Spur Radius pill, Padding 3, Option Höhe 38 (sm 30), Padding 0 20 |
| Toggle (Auto-Mode) | `button.toggle[role=switch][aria-checked]` in `.toggle-row` mit Label und Hinweis | aus, an, hover (aus: Spur `--color-text-muted`, an: `--color-accent-hover`), focus, disabled; kein Fehlerzustand | 48 × 28, Knopf 22, Weg 20 px |
| Auswahlfeld | `.select-wrap` > `select.select` + Chevron-SVG | default, hover (Rahmen `--color-text-muted`), focus (Akzentrahmen + Ring), disabled, Fehler (`aria-invalid`, Rahmen `--color-error`) | Höhe 44, Padding rechts 40 |
| Stimmen-Listbox | `fieldset.voice-list[role=radiogroup]` > `label.voice-option` (`input[type=radio]`, `.voice-option__radio`, Name, Kurzbeschreibung) | default, hover, checked (Akzentrahmen, `--color-accent-subtle`, Punkt), focus, disabled, Fehler (`.voice-list.is-error`) | Kacheln `auto-fill, minmax(210px, 1fr)`, Lücke 8, Padding 12/16, Radius md |
| Stil-Chips | `.chips[role=radiogroup]` > `label.chip` > `input[type=radio]` + `span.chip__label` (Häkchen-SVG) | default, hover, focus, active, checked (Häkchen sichtbar, Akzentrahmen, `--color-accent-subtle`), disabled; kein Fehlerzustand | Höhe 36, Padding 0 16, Radius pill, 14/500 |
| Texteingabe | `.field` > `label.field__label` (+ `small` für „optional“) + `input.input` + `.field__hint` / `.field-error` | default, hover, focus, disabled, Fehler (`aria-invalid="true"`) | Höhe 44, Padding 0 12, Radius md; freier Stil max. 200 Zeichen |
| Hinweis-Banner | `.banner` + `--info` / `--success` / `--warning` / `--error`; Icon, `.banner__title`, `.banner__text`, optional `.banner__actions` | vier Statusvarianten; Fehler mit `role="alert"` | Padding 16/20, Radius md, Icon 20, kein Rahmen |
| Karte | `.card`, `.card--raised` (nur Player-artige Hervorhebung), `.card--quiet` (gestrichelt) | statisch | Padding 24 (unter 420 px 20), Radius lg, Rahmen 1 px `--color-border` |
| Meta-Tag | `.tags` > `.tag` | statisch, nicht klickbar | 13/500, Padding 2/8, Radius sm |
| Schritt-Liste | `ol.steps` > `li.step[data-status=waiting|running|done|error]` mit `.step__icon`, `.step__title` (+ visually-hidden Status), `.step__detail`, `.step__time` | wartet (leerer Kreis), läuft (`.spinner`), fertig (Akzentkreis + Haken, Verbindungslinie Akzent), Fehler (Fehlerkreis + Ausrufezeichen, Titel rot) | Icon 28, Spalten `28px 1fr auto`, Lücke 16, Abstand 20 |
| Fortschrittsbalken | `.progress` > `.progress__head` + `.progress__track[role=progressbar]` > `.progress__fill` (Breite über `--value`) | bestimmt, `.is-indeterminate`, `.is-error` | Höhe 8, Radius pill |
| Audio-Player | `.player` > `button.player__play`, `.player__track` (`.waveform` mit `.waveform__bar`, `.player__head`, unsichtbares `input.player__scrub[type=range]`), `.player__time` mit `button.player__rate` | pausiert, spielt (Pause-Icon), hover/focus/active am Knopf, Fokus der Tonspur (Ring um `.player__track`), disabled, `.is-error` | Knopf 56 (unter 420 px 48), Tonspur 48 hoch, Balken min. 2 px, Lücke 2, ca. 1 Balken je 5 px Breite; Pfeiltasten ±5 s |
| Toast | `.toast` + `--success` / `--error`, `.toast__close` | Erfolg (`role=status`, verschwindet nach 6 s), Fehler (`role=alert`, bleibt) | max. 380 breit, Padding 16, Radius md, `--shadow-2`; unten rechts, mobil unten mit 16 px Rand |
| Fehlermeldung | `.field-error` (Icon 16 + Text in `--color-error`, 14/500) | – | direkt unter dem Feld |
| Farbschema-Umschalter | `.segmented.segmented--sm.theme-switch` mit System/Hell/Dunkel (Icons Monitor/Sonne/Mond) | wie Segment-Schalter; unter 600 px nur Icons, Text bleibt für Screenreader | wie Segment klein |
| Skript-Passage | `figure.passage` > `figcaption.passage__label` (Icon Bild/Tabelle + „Abbildung erklärt: …“ / „Tabelle erklärt: …“) + Text | statisch | Fläche `--color-accent-subtle`, innere 3-px-Kante Akzent (`box-shadow: inset 3px 0 0`), Padding 16/20, Radius md |
| Dialog-Zeile (Podcast) | `.turn` (`.turn--b` für Stimme 2) > `.turn__speaker` (Name + `small` Rolle) + Text | statisch | Spalten `96px 1fr`, unter 420 px einspaltig |

## Screens

Gemeinsamer Rahmen: `.app` > `header.app-bar` (Wortmarke links in Literata 22/600 mit Buch-Schallwellen-Icon, Farbschema-Umschalter rechts; Höhe 64, Fläche `--color-surface`, Linie unten) > `main.app-main` (max. 1120, Padding 24/20 mobil, 40/32 ab 600 px). Zustände werden über Datenattribute am `.app` gesteuert: `data-mode="audiobook|podcast"`, `data-auto="on|off"`, `data-state="running|error"` mit den Hilfsklassen `.only-podcast`, `.only-audiobook`, `.only-auto`, `.only-manual`, `.only-error`, `.only-running`.

1. **Start/Konfiguration** (`tpl-config`): Seitenkopf „Neues Hörbuch“ + Lede. Ab 900 px zweispaltig `minmax(0,1fr) 320px` (Lücke 48), rechts Karte „Zusammenfassung“ (sticky) mit Buch, Format, Stil, Stimme(n), Ausgabe, Hinweis „Verarbeitet werden 2.500 von … Zeichen“ (seit Task_14: „Wähle ein Buch. Verarbeitet wird das ganze Buch ohne Titelei.“ bzw. Zeichenzahl des ganzen Fließtexts) und der einzigen Primäraktion „Hörbuch erstellen“ bzw. „Podcast erstellen“ (volle Breite). Links, durch Linien getrennt (Abstand 32/32): Info-Banner „Testbetrieb: Es werden nur die ersten 2.500 Zeichen verarbeitet.“ (seit Task_14: „Vertont wird das ganze Buch ab dem Haupttext.“ + „Ein Roman ergibt mehrere Stunden Audio; Dauer und Kosten wachsen mit der Länge.“; der Entwurf `docs/design/book2audio-design.html` zeigt noch den alten Text), Buch (Dropzone bzw. gewählte Datei), Format (Segment Hörbuch/Podcast), Auto-Mode-Toggle (an: Stil und Stimme ausgeblendet, gestrichelte Hinweiskarte), Stil (sechs Chips + Eingabe „Eigener Stil“), Stimme (Hörbuch: Kachel-Listbox; Podcast: zwei Auswahlfelder „Stimme 1, Moderation“ / „Stimme 2, fragt nach“, ab 600 px nebeneinander), Ausgabeformat (Segment MP3/WAV). Unter 900 px einspaltig, Zusammenfassung unten.
2. **Verarbeitung** (`tpl-progress`): Buchkopf mit Statuszeile („Wird erstellt“ mit Spinner bzw. „Angehalten“ in Fehlerfarbe), Titel, Autor, Tags (Datei, Format, Stimme, Stil, Ausgabe). Im Fehlerfall Fehler-Banner mit „Erneut versuchen“ (primär) und „Neues Buch“. Ab 900 px zweispaltig `1.4fr 1fr`: links Karte „Schritte“ (Einlesen, Analyse, Abbildungen, Hörbuchfassung, Vertonung, Export mit Detail und Dauer), rechts Karte „Fortschritt“ (Balken mit Prozent, „Schritt 5 von 6: Vertonung“, Restzeit, Hinweis, Button „Abbrechen“ in danger; im Fehlerfall roter Balken und Hinweis, dass fertige Schritte erhalten bleiben). Laufende Statusänderungen in `aria-live="polite"`.
3. **Ergebnis** (`tpl-result`): Statuszeile „Hörbuch fertig, 3:04 Minuten“ (Erfolgsfarbe), großer Buchtitel, Autor; darunter der Player in voller Breite, dann Aktionen „MP3 herunterladen“ (primär, mit Dateigröße) und „Neues Buch“ (sekundär). Ab 900 px zweispaltig `1fr 320px`: links Skript mit Kopf („Skript“, Wortzahl, Legende „erklärte Abbildung“) und markierten Passagen (Podcast: Dialog-Zeilen), rechts Karte „So wurde vertont“ (Stimme(n), Stil, Auswahl Auto-Mode/manuell, im Auto-Mode Begründung auf `--color-surface-sunken`, Datei). Unter 420 px Aktionen volle Breite.

Alle drei Screens liegen in der HTML-Referenz in Hell und Dunkel, Desktop (1200 px) und 375 px vor, dazu Varianten (Podcast, Auto-Mode an, Fehlerzustand).

## Präzisierungen bei der Umsetzung (Task_11)

Die App folgt dem abgenommenen Entwurf. Wo die API oder der Projekt-Brief etwas anderes verlangen, gilt Folgendes (Abgleich per Screenshots, siehe `docs/testing.md`):

- **Schriften:** keine Webfonts, Systemschriften als Rückfall (siehe Typografie).
- **Eigener Stil:** Label „(optional, ersetzt das Preset)“, denn die API wertet einen freien Stil statt des Presets (`voices.resolve_style`). Ohne `maxlength`, damit der Fehlerzustand bei mehr als 200 Zeichen erreichbar ist („Höchstens 200 Zeichen. Kürze die Beschreibung um N Zeichen.“).
- **Podcast-Stimmen:** „Stimme A, Gastgeber“ (`voice`) und „Stimme B, Fachperson“ (`second_voice`), passend zu den Rollen des Backends, statt „Stimme 1, Moderation“ und „Stimme 2, fragt nach“.
- **Stimmenliste (ergänzt in Task_12):** Zunächst nur die empfohlenen Stimmen des Modus (Feld `recommended` in `/api/options`): im Hörbuch die sechs des Entwurfs (Kore, Rasalgethi, Charon, Puck, Sulafat, Gacrux) plus drei deutsche Erzählstimmen der Voice Library (`de-de-storyteller-1`, `-3`, `-4`), im Podcast zusätzlich die vier deutschen Podcast-Stimmen. Darunter eine Ghost-Schaltfläche `btn btn--ghost btn--sm` „Alle Stimmen anzeigen“ (`aria-expanded`, `aria-controls`; aufgeklappt „Nur empfohlene Stimmen anzeigen“) – im Hörbuch unter der Kachelliste (`#voice-list-more`), im Podcast unter beiden Auswahlfeldern gemeinsam (`#voices-more`, steuert A und B). Aufgeklappt erscheinen alle 40 Stimmen. Eine gewählte, nicht empfohlene Stimme bleibt auch zugeklappt sichtbar. Die Partnerstimme B wird bevorzugt aus den empfohlenen Podcast-Stimmen vorbelegt.
- **Auto-Mode:** standardmäßig an (Vorgabe der API). Ist er an, werden weder Stimme noch Stil gesendet. Beim Ausschalten werden die `manual_defaults` vorausgewählt.
- **Zusammenfassung:** ohne „Das dauert etwa …“ (keine verlässliche Schätzung vor dem Start). Die Zeichenzeile kommt aus der Upload-Antwort.
- **Verarbeitung:** Die Auswahl von Stimme und Stil steht samt Begründung schon während des Laufs in der Fortschrittskarte (`.reason`), sobald sie bekannt ist. Schrittdauern zeigt die App nicht an, weil die Fortschrittsereignisse keine Dauer liefern. Im Fehlerfall gibt es keinen Satz „fertige Schritte bleiben erhalten“, denn „Erneut versuchen“ startet einen neuen Auftrag mit demselben Upload. Für den Abbruch gibt es einen eigenen Zustand: `banner--warning` mit `role="status"`, Titel „Erstellung abgebrochen“, Status „Abgebrochen“.
- **Wortwahl im Podcast-Modus:** Der Schritt `script` heißt in der Fortschrittsanzeige „Dialogfassung“ statt „Hörbuchfassung“, und der Hinweis lautet „Der Podcast erscheint hier, sobald er fertig ist.“ Die Oberfläche setzt das selbst (`progress-screen.js`); die Schrittnamen der API bleiben unverändert.
- **Ergebnis:** Warnungen der Pipeline erscheinen als `banner--warning` „Hinweise zur Erstellung“ unter den Aktionen. Die Legende „erklärte Abbildung“ erscheint nur, wenn das Skript Passagen enthält.
- **Sprachwahl (Task_13, Abnahme durch den Projektleiter-Agenten kraft Delegation):** In der App-Leiste links vom Farbschema-Umschalter ein Globus-Icon (`i-globe`, 24er Raster, Strich 1,75) und ein kompaktes natives Auswahlfeld (`.select--sm` in `.select-wrap--sm`, Höhe `--control-height-sm`, Schrift `--text-sm`) mit „Auto“, „Deutsch“, „English“; beide sitzen in `.app-bar__tools`. Unter 600 px zeigt die Wortmarke nur das Logo-Icon (`.wordmark__text` visually-hidden), damit die Leiste bei 375 px passt. Englische Texte folgen derselben Tonalität wie die deutschen (kurz, direkt, „you“).
- **Toasts:** Die Toast-Region liegt außerhalb von `.app`, weil das Container-Containment von `.app` sonst `position: fixed` einfängt. Das mobile Layout schaltet deshalb per `@media (max-width: 600px)` statt per Container-Abfrage.

## Geprüfte Kontrastpaare (WCAG 2.2 AA)

Berechnet mit der WCAG-Formel der relativen Leuchtdichte (in der HTML-Datei live nachgerechnet, Abschnitt „Kontraste“). Anforderung Text 4,5 : 1, Bedienelement-Grenzen und Fokus 3 : 1. Alle Paare bestehen.

| Vordergrund | Hintergrund | Anforderung | Hell | Dunkel |
|---|---|---|---|---|
| `--color-text` | `--color-bg` | 4,5 | 14,82 | 14,49 |
| `--color-text` | `--color-surface` | 4,5 | 16,09 | 13,25 |
| `--color-text` | `--color-surface-sunken` | 4,5 | 13,60 | 15,24 |
| `--color-text-muted` | `--color-bg` | 4,5 | 6,71 | 8,32 |
| `--color-text-muted` | `--color-surface` | 4,5 | 7,29 | 7,61 |
| `--color-text-muted` | `--color-surface-sunken` | 4,5 | 6,16 | 8,74 |
| `--color-text-subtle` | `--color-bg` | 4,5 | 5,02 | 6,24 |
| `--color-text-subtle` | `--color-surface` | 4,5 | 5,45 | 5,71 |
| `--color-accent-text` | `--color-bg` | 4,5 | 6,47 | 8,53 |
| `--color-accent-text` | `--color-surface` | 4,5 | 7,03 | 7,79 |
| `--color-accent-text` | `--color-accent-subtle` | 4,5 | 5,92 | 5,87 |
| `--color-accent-text` | `--color-surface-raised` | 4,5 | 7,28 | 6,99 |
| `--color-on-accent` | `--color-accent` | 4,5 | 6,53 | 7,38 |
| `--color-on-accent` | `--color-accent-hover` | 4,5 | 8,06 | 8,63 |
| `--color-on-accent` | `--color-accent-active` | 4,5 | 9,97 | 5,84 |
| `--color-text` | `--color-accent-subtle` | 4,5 | 13,55 | 9,98 |
| `--color-text` | `--color-error-subtle` | 4,5 | 13,41 | 12,25 |
| `--color-text-muted` | `--color-accent-subtle` | 4,5 | 6,14 | 5,73 |
| `--color-text-muted` | `--color-warning-subtle` | 4,5 | 6,33 | 6,51 |
| `--color-success` | `--color-surface` | 4,5 | 6,22 | 8,67 |
| `--color-success` | `--color-success-subtle` | 4,5 | 5,34 | 7,20 |
| `--color-warning` | `--color-surface` | 4,5 | 6,45 | 8,56 |
| `--color-warning` | `--color-warning-subtle` | 4,5 | 5,60 | 7,32 |
| `--color-error` | `--color-surface` | 4,5 | 6,63 | 6,82 |
| `--color-error` | `--color-bg` | 4,5 | 6,11 | 7,46 |
| `--color-error` | `--color-error-subtle` | 4,5 | 5,53 | 6,31 |
| `--color-accent` | `--color-surface` | 3 | 6,30 | 6,99 |
| `--color-focus` | `--color-bg` | 3 | 5,80 | 8,53 |
| `--color-border-strong` | `--color-surface` | 3 | 3,85 | 3,65 |
| `--color-border-strong` | `--color-bg` | 3 | 3,54 | 4,00 |
| `--color-border-strong` | `--color-surface-sunken` | 3 | 3,25 | 4,20 |
| `--color-toggle-off` | `--color-surface` | 3 | 3,85 | 3,65 |
| `--color-disabled-text` | `--color-disabled-bg` | keine (deaktiviert) | 3,38 | 3,54 |

Korrigiert während des Entwurfs: `--color-border-strong` hell von `#7F8A84` (2,92 : 1 auf `--color-surface-sunken`) auf `#77827C`; `--color-disabled-text` hell von `#7E8883` auf `#737D78` (bessere Lesbarkeit, keine Pflicht).

Nicht als Kontrastpaar geprüft, weil dekorativ: `--color-border` (Trennlinien), unbespielte Balken der Tonspur über `--color-border-strong` (besteht trotzdem 3 : 1 auf `--color-surface-raised`).

## Barrierefreiheit (Pflichten bei der Umsetzung)

- Native Elemente: Radiogruppen für Segment, Chips und Stimmen; `button` für alles Klickbare; `label` an jedem Feld; Toggle als `button[role=switch]`.
- Sichtbarer Fokus überall (`--focus-ring`), vollständige Tastaturbedienung (Tab, Pfeiltasten in Radiogruppen, Leertaste am Toggle, Pfeiltasten ±5 s am Player).
- Status nie nur über Farbe: Schritt-Icons + visually-hidden Statustext; Fehler mit Icon und Text.
- Fehler-Banner `role="alert"`, Fortschritt `aria-live="polite"`, Icon-Buttons mit `aria-label`, dekorative SVG `aria-hidden="true"`.
- Bedienziele mindestens 44 px hoch (Chips 36 px mit ausreichendem Abstand).

---
Pflege: Änderungen am Design zuerst in `docs/design/book2audio-design.html` vornehmen und abnehmen lassen, dann diese Datei im selben Schritt angleichen (Tokens, Komponenten, Screens, Kontrastpaare mit neu berechneten Werten).
