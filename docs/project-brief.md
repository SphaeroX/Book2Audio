# Projektbild

> Wann lesen: wenn Ziel, Umfang oder Abgrenzung des Projekts unklar sind.

Ziel, Funktionsumfang, Zielgruppe und Nicht-Ziele werden in [../Roadmap/README.md](../Roadmap/README.md) gepflegt (Abschnitt „Projektziel“) und hier nicht wiederholt.

## Kernfunktionen (Kurzform)

- E-Books in PDF, EPUB und MOBI einlesen; Text und Abbildungen extrahieren.
- Text per Gemini in eine gut sprechbare Hörbuchfassung umschreiben, dann vertonen.
- Grafiken, Diagramme und Tabellen in Sach- und Fachbüchern multimodal auswerten und didaktisch erklären.
- Stil und Stimme manuell einstellen; Auto-Mode wählt beides passend zum Buch.
- Optionaler Podcast-Modus: Dialog zweier Sprecher.
- Bedienung über lokale Web-Oberfläche und CLI.

## Rahmenbedingungen

- **Plattform:** lokal unter Windows 11; kein Hosting, kein Mehrbenutzerbetrieb.
- **Dienste:** ausschließlich die Gemini Developer API mit `GOOGLE_API_KEY` aus `.env`.
- **Kosten:** Verarbeitet wird das ganze Buch (seit Task_14; ein Roman ergibt mehrere Stunden Audio). Ein optionales `max_chars` begrenzt einen Lauf, z. B. auf `PREVIEW_CHARS` = 2.500 Zeichen (rund drei Minuten) als günstigen Probelauf.
- **Fertigstellungskriterium:** Ein End-to-End-Lauf mit `ebook.pdf` läuft fehlerfrei durch und erzeugt eine abspielbare Audiodatei.
- **Arbeitsweise:** Ein Projektleiter-Agent koordiniert; Subagenten (Opus 5.5) bearbeiten die Tasks nach `Roadmap/AGENTS.md`.
- **Sprachen:** Dokumentation und Oberfläche deutsch, Code englisch.

---
Pflege: Bei Änderungen an Zielen oder Umfang diese Datei aktualisieren.
