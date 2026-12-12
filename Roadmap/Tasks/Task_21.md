# Task_21: Lokale KI-Modelle für Text, Abbildungen und Vertonung

> ## ⚠️ PFLICHT – BEVOR DU IRGENDETWAS ANDERES TUST
>
> 1. **Lies als Allererstes die Datei `AGENTS.md` im übergeordneten Ordner `Roadmap/`** (von hier: `../AGENTS.md`) und befolge sie strikt.
> 2. **Deine allererste Aktion** ist, diese Datei in `RUN_Task_21.md` umzubenennen, um den Task als laufend zu markieren. Das passiert **noch bevor irgendein Code geschrieben** wird.

## Ziel

Book2Audio kann optional ganz ohne Cloud laufen. Analyse, Hörbuchfassung, Podcast-Dialog und Abbildungserklärungen nutzen dann ein lokales Sprachmodell über eine OpenAI-kompatible Schnittstelle (Standard: Ollama). Die Vertonung läuft mit einem lokalen TTS-Modell. Gemini bleibt der Standard; Text- und TTS-Backend sind unabhängig voneinander wählbar (z. B. lokaler Text mit Gemini-TTS).

## Kontext & Abhängigkeiten

- **Voraussetzung:** Task_20 ist archiviert. Auftrag des Nutzers vom 12.12.2026: „lokale KI-Modelle sollen auch unterstützt werden, suche dazu passende raus, also Textverarbeitung und TTS“.
- **Recherche:** `docs/research/local-models.md` (Laufzeiten, Modelle, Lizenzen, Fallstricke). Vor dem Start Versionen und Lizenzen erneut prüfen, denn lokale Modelle ändern sich schnell.
- **Relevantes Vorwissen:**
  - Jeder Modellaufruf läuft über `book2audio.llm` (`LLMClient`-Protokoll: `generate_structured`, `synthesize_speech`, `synthesize_dialogue`; `GeminiClient`, `FakeLLMClient`, `build_llm_client`).
  - Strukturierte Antworten werden lokal geprüft und einmal wiederholt (`generate_validated`).
  - Seit Task_14 werden Bücher in Teilen (`SCRIPT_PART_CHARS` = 8.000) geschrieben und TTS-Teile sofort nach `parts/` gestreamt.
  - Audioformat intern: 24 kHz mono 16 bit.
  - Voice-Katalog und Auto-Mode (`voices.py`, `voice_choice.py`) sind auf Gemini-Stimmen zugeschnitten.
- **Regeländerung nötig:** Root-`AGENTS.md` erlaubt bisher nur Gemini-Modelle aus `docs/research/gemini-api.md`. Ergänzen: lokale Modelle aus `docs/research/local-models.md`, IDs ebenfalls nur in `config.py`. `docs/project-brief.md` und das Nicht-Ziel „andere Sprachmodelle oder TTS-Dienste als Gemini“ in `Roadmap/README.md` anpassen.

## Umfang

- **Drin:**
  - **Einstellungen:**
    - `BOOK2AUDIO_TEXT_BACKEND` = `gemini` | `local`
    - `BOOK2AUDIO_TTS_BACKEND` = `gemini` | `qwen3-tts` | `piper` | `xtts`
    - `BOOK2AUDIO_LOCAL_BASE_URL` (Standard `http://127.0.0.1:11434/v1`)
    - `BOOK2AUDIO_LOCAL_MODEL` (Standard `gemma4:12b`), optional eigenes Vision-Modell
    - Ein `GOOGLE_API_KEY` ist nur Pflicht, wenn ein Gemini-Backend gewählt ist.
  - **Lokaler Textclient** (`llm/local.py`):
    - OpenAI-kompatibel (Ollama, llama.cpp `llama-server`, LM Studio).
    - JSON-Schema aus dem Pydantic-Modell als `response_format`, Bilder als Base64, `temperature` 0, Denkmodus aus.
    - `num_ctx` passend zur Teilgröße.
    - Fehler (Server nicht erreichbar, Modell fehlt) erscheinen als verständliche deutsche Meldung mit Hinweis, z. B. `ollama pull <modell>`.
    - Nur Verbindungen zu der konfigurierten lokalen Adresse.
  - **Lokale TTS** (`tts_local/` oder `llm/local_tts.py`):
    - **Qwen3-TTS 1.7B CustomVoice** (GPU): Stil-Anweisung als `instruct`.
    - **Piper** (CPU): deutsche Stimmen, z. B. `de_DE-thorsten-high` / `kerstin`.
    - Ausgabe auf 24 kHz mono 16 bit umrechnen; die vom Modell gemeldete Rate lesen.
    - Podcast Runde für Runde mit zwei Stimmen (wie der Ausweichpfad `per_turn`).
  - **XTTS-v2 als optionales Backend nur für den Privatgebrauch** (Entscheidung des Nutzers vom 12.12.2026):
    - Gutes Deutsch, eingebaute Sprecherstimmen, 24 kHz, Paket `coqui-tts` (gepflegter Fork von idiap, Windows-Wheels).
    - Die Gewichte stehen unter der Coqui Public Model License (CPML): nur nicht-kommerziell, auch für die erzeugten Hörbücher. Eine kommerzielle Lizenz ist nicht mehr erhältlich, weil es Coqui nicht mehr gibt.
    - Nie Standard, nie automatisch gewählt. Zum Einschalten braucht es `BOOK2AUDIO_TTS_BACKEND=xtts` **und** eine ausdrückliche Bestätigung `BOOK2AUDIO_ACCEPT_NONCOMMERCIAL_LICENSE=1`; ohne Bestätigung bricht der Lauf mit einer deutschen Meldung ab, die die Lizenz nennt und verlinkt.
    - CLI, Ergebnis (`result.json`) und Oberfläche zeigen bei XTTS den Hinweis „Nur für den privaten, nicht-kommerziellen Gebrauch (CPML)“ (beide Wörterbücher).
    - Eigenes uv-Extra `xtts`, getrennt von `local`, damit niemand die Lizenz unbemerkt installiert. Die Gewichte lädt der Nutzer selbst; das Repository enthält und lädt sie nicht.
    - Nur eingebaute Sprecher, kein Stimmenklonen.
  - **Stimmenkatalog je TTS-Backend:**
    - Gemini wie bisher; Qwen3-TTS mit seinen Preset-Sprechern; Piper mit den installierten Stimmen.
    - Der Auto-Mode wählt nur aus dem Katalog des aktiven Backends; beim Piper-Backend wird die Stilwahl ignoriert, mit Hinweis.
    - Plausibilitätsprüfung (`check_speech`) mit Grenzen je Backend.
  - **Schwere Abhängigkeiten** (`torch`, `qwen-tts`, `piper-tts`, Resampling) als uv-Extra `local` (`uv sync --extra local`). Ohne Extra bleibt die Installation wie heute; Wahl eines lokalen Backends ohne Extra ergibt eine klare Fehlermeldung.
  - **Modellgewichte** werden nie mitgeliefert oder eingecheckt; der Nutzer lädt sie selbst (Ollama-Pull, Hugging Face).
  - **Schnittstellen:**
    - CLI: Optionen `--text-backend`/`--tts-backend` oder nur Umgebung (im Task entscheiden und begründen).
    - `/options` meldet die aktiven Backends und den passenden Stimmenkatalog.
    - Die Oberfläche zeigt bei lokalem Betrieb „lokal“ statt Kostenhinweis (beide Wörterbücher).
  - **Doku:** `docs/architecture.md`, `docs/api.md`, `docs/testing.md`, README (Abschnitt „Local models“ mit Hardware-Empfehlung und Einrichtung), `.env.example`.
- **Draußen:**
  - Mitliefern oder automatisches Herunterladen von Modellen.
  - Stimmenklonen.
  - Echte Dialog-TTS-Modelle (MOSS-TTSD); höchstens als Notiz für später.
  - Weitere Modelle mit nicht-kommerzieller Lizenz (F5-TTS, Fish S2, Voxtral-TTS, Higgs v3, Phonon 40m); XTTS-v2 ist die einzige Ausnahme, als Opt-in (siehe oben).
  - vLLM/WSL-Setups.
  - Feinabstimmung von Modellen.

## Umsetzungsschritte

1. **Research vorab:**
   - Aktuelle Ollama-Tags, `qwen-tts`-, `piper-tts`- und `coqui-tts`-Versionen (Python 3.13, Windows, Liste der eingebauten XTTS-Sprecher, aktueller CPML-Text), Lizenzen der Piper-Stimmen und Python-3.13/Windows-Tauglichkeit prüfen.
   - Ergebnis in `docs/research/local-models.md` nachtragen.
   - Ist eine der Empfehlungen nicht tragfähig, dem Nutzer die Alternative vorlegen.
2. **Backend-Auswahl:**
   - `config.py`/`Settings` um die neuen Felder erweitern.
   - `build_llm_client` setzt aus Text- und TTS-Backend einen zusammengesetzten Client zusammen.
   - Tests mit Fake-Servern; kein Netzwerk im Standardlauf.
3. **Lokaler Textclient** gegen einen gemockten OpenAI-kompatiblen Endpunkt (`httpx.MockTransport`): Anfrageform, Schema, Bilder, Fehlerabbildung.
4. **TTS-Adapter** mit dünner Schicht um die Bibliotheken. Unit-Tests mit gefälschter Bibliothek prüfen Resampling (22,05 → 24 kHz), Stereo → Mono und die Stimmzuordnung.
5. **Kataloge und Auto-Mode** je Backend; CLI, API und Oberfläche; Doku.
6. **Lokale Tests** (Marker `local`, im Standardlauf abgewählt), nur wenn Ollama bzw. das Extra vorhanden ist, sonst `skip`:
   - Probelauf `convert ebook.pdf --max-chars 2500` mit lokalem Text und Piper.
   - Ein Lauf mit Qwen3-TTS, falls eine GPU vorhanden ist.

## Tests

- Standardbackend bleibt Gemini; alle bisherigen Tests laufen unverändert.
- Lokales Text-Backend: Strukturierte Antwort wird geprüft, bei ungültigem JSON genau einmal wiederholt; das Bild wird als Base64 mitgeschickt.
- Server nicht erreichbar bzw. Modell fehlt ergibt eine deutsche Meldung mit Lösungshinweis, keinen Stacktrace.
- Kein `GOOGLE_API_KEY` nötig, wenn beide Backends lokal sind; ohne Extra `local` gibt es eine klare Fehlermeldung.
- XTTS ohne `BOOK2AUDIO_ACCEPT_NONCOMMERCIAL_LICENSE=1` bricht vor dem ersten Aufruf mit Lizenzmeldung ab; mit Bestätigung tragen `result.json` und `/options` den Privatgebrauch-Hinweis; der Auto-Mode wählt XTTS nie von selbst.
- Piper-Ausgabe 22,05 kHz → 24 kHz mono 16 bit, Dauer bleibt erhalten (±1 Frame); MOSS-artige 48 kHz stereo → 24 kHz mono.
- Auto-Mode wählt nur Stimmen des aktiven TTS-Backends; der Podcast bekommt zwei verschiedene lokale Stimmen.
- `/options` und Oberfläche zeigen die aktiven Backends; der englische und der deutsche Text sind vorhanden.

## Akzeptanzkriterien

- Mit `BOOK2AUDIO_TEXT_BACKEND=local` und `BOOK2AUDIO_TTS_BACKEND=piper` läuft `convert ebook.pdf --max-chars 2500` ohne Internetzugang zu einer abspielbaren MP3 durch (manuell oder per Marker-`local`-Test belegt).
- `uv run pytest` grün ohne installiertes Extra und ohne laufendes Ollama; `ruff check` sauber.
- README erklärt Einrichtung, Hardware-Empfehlung und Lizenzhinweise, bei XTTS-v2 deutlich: nur privat, nicht für veröffentlichte oder verkaufte Hörbücher; keine Modellgewichte im Repository.

## Offene Fragen / Annahmen

- Annahme: Ollama ist die Standardlaufzeit; andere OpenAI-kompatible Server funktionieren über `BOOK2AUDIO_LOCAL_BASE_URL`.
- Annahme: Deutsche Qualität der lokalen Textmodelle wird mit den Beispielbüchern stichprobenartig geprüft. Reicht `gemma4:12b` nicht, wird ein anderes Standardmodell aus der Recherche gewählt und begründet.
- Offen: Soll die Web-Oberfläche das Backend pro Lauf wählen lassen oder nur die Server-Einstellung zeigen? (Vorschlag: nur anzeigen.)

## Notizen zu diesem Task

## Abschluss-Checkliste

- [ ] Tests grün
- [ ] Doku und Regeln aktualisiert
- [ ] Erkenntnisse dokumentiert, README der Roadmap aktualisiert
- [ ] Archiviert

## Erkenntnisse für Folge-Agenten
