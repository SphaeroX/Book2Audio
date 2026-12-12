# Gemini für Book2Audio: Stand 12.12.2026

Legende: **[API]** = mit dem Key aus `.env` gegen die echte API geprüft · **[DOKU]** = aus offizieller Doku, URL in (G) · **[ANNAHME]** = abgeleitet oder nicht belegt

> **Wichtigste Befunde vorab**
> 1. Das SDK liest nur `GOOGLE_API_KEY` oder `GEMINI_API_KEY` automatisch. (Der ursprüngliche Tippfehler `GOOLE_API_KEY` in der `.env` wurde beim Projekt-Setup am 12.12.2026 korrigiert.)
> 2. Die Doku ist umgezogen: `ai.google.dev/gemini-api/docs/*` leitet per 301 auf `aistudio.google.com/docs/*` um.
> 3. **Die Interactions API (`client.interactions.create`) ist seit Juni 2026 GA und für neue Projekte empfohlen.** `generate_content` gilt als „legacy“, wird aber weiter voll unterstützt; ein Abschaltdatum gibt es nicht. [DOKU] Die TTS-Doku zeigt nur noch Beispiele mit Interactions.
> 4. **Alle älteren TTS-Modelle werden am 18.12.2026 abgeschaltet**, also in 6 Tagen: `gemini-2.5-flash-preview-tts`, `gemini-2.5-pro-preview-tts` und `gemini-3.1-flash-tts-preview`. [DOKU] Aktuell und GA sind `gemini-3.8-flash-tts` und `gemini-3.8-flash-lite-tts`.
> 5. `temperature`, `top_p` und `top_k` sind seit 21.07.2026 als Parameter **deprecated**. [DOKU, Changelog] Nicht mehr setzen.
> 6. Ab 01.01.2027 verdoppeln sich die Preise für die 3.8-Flash-TTS-Modelle, `gemini-3.8-flash` und `gemini-3.6-flash`. [DOKU]

> **Nachtrag Task_02 (12.12.2026, mit `google-genai` 3.9.0 real geprüft) [API+SDK]:**
> 7. **Der Client muss `api_version="v1beta"` setzen.** Das SDK nutzt standardmäßig `v1`; dort antwortet `client.interactions.create(model="gemini-3.8-flash-tts", ...)` mit HTTP 404 „Model not found … only available in v1beta“. Mit `genai.Client(api_key=..., http_options=types.HttpOptions(api_version="v1beta"))` funktionieren Text, JSON-Schema, Bild und TTS.
> 8. Die Python-Schreibweise der Abschnitte B2–B4 stimmt: `client.interactions.create(model=..., store=False, input=..., system_instruction=..., response_format=..., generation_config=...)` ist so im SDK definiert (`google/genai/_gaos/interactions.py`) und real bestätigt. Rückgabe ist `Interaction` mit `status`, `steps`, `usage` und den SDK-Hilfsfeldern `output_text` (str) und `output_audio` (`AudioContent`, `data` = Base64-**String**, `mime_type="audio/wav"`).
> 9. Im `response_format`-Dict heißt der Schlüssel `"schema"` (im TypedDict `schema_`, Alias `schema`). Pydantic-Schemas mit verschachtelten Modellen (`$defs`/`$ref`) werden akzeptiert.
> 10. Das SDK wiederholt Interactions-Aufrufe selbst (Standard: 4 Wiederholungen bei 408/409/429/5xx). Wer selbst wiederholt, schaltet das mit `types.HttpOptions(retry_options=types.HttpRetryOptions(attempts=1))` ab. Fehlerklassen: `google.genai._interactions.RateLimitError`, `InternalServerError`, `BadRequestError`, `NotFoundError`, `AuthenticationError`, `PermissionDeniedError` (alle mit `status_code`), Netzwerk: `APIConnectionError`/`APITimeoutError`.
> 11. Ein 16 × 16-px-PNG kostete bei `gemini-4-hydrogen` 1.089 Bild-Token (nicht 258); `thinking_level="low"` funktioniert. Die TTS-Antwort für „Willkommen bei Book2Audio.“: 8 Input-, 49 Audio-Token, 1,95 s.
> 12. `response_format={"type": "audio", "mime_type": ...}` kennt laut SDK-Typen auch `audio/mp3` und `audio/ogg_opus` (dazu `bit_rate`, `sample_rate`). **Nicht live getestet** – für den MP3-Export (Task_07) eine Option ohne ffmpeg.

> **Nachtrag Task_05 (12.12.2026) [API]:**
> 13. **Modellwahl der Textstufen bestätigt:** Buchanalyse mit `gemini-3.5-flash-lite` (`MODEL_FAST`, ≈ 1,4 s, Profil korrekt: `de`, Sachbuch, Physik) – eine Klassifikation braucht kein Qualitätsmodell. Hörbuchfassung mit `gemini-4-hydrogen` (`MODEL_TEXT`, Standard-Thinking „high“, ≈ 8–10 s für 2.418 Zeichen, bei sehr dichten Absätzen bis ≈ 50 s): inhaltstreu, vollständig, Zahlen/Abkürzungen/Einheiten sauber ausgeschrieben. Kein Wechsel auf `gemini-4-neon` nötig.
> 14. Strukturierte Ausgabe mit `enum`-Feld (Segmentart) und Listen von IDs funktioniert mit Hydrogen zuverlässig; in allen Läufen kam das JSON beim ersten Versuch gültig an. Fehlschläge gab es nur bei der eigenen Längenprüfung (siehe 15).
> 15. **Längengrenze und Formeln:** Ein formeldichter Absatz (Formel, sechs Zahlen, Einheiten in 333 Zeichen) braucht ausgeschrieben ≈ 160 % der Quelllänge; die 130-%-Grenze ist dort mit „nichts weglassen“ nicht vereinbar (zweiter Versuch: 433 statt höchstens 432 Zeichen → `ScriptTooLongError`). Bei normaler Sachbuchprosa liegen die Skripte bei 103–120 %.
> 16. Pausen-Tags: Ohne ausdrückliche Regel setzt Hydrogen `<short pause>`/`<long pause>` gern an Segmentanfang und -ende (nach Ansage, um Überschriften). Die Regel „Pausen zwischen Segmenten setzt die Vertonung“ unterbindet das; zusätzlich entfernt `rewrite.strip_edge_pauses` solche Randtags.
> 17. **Folge (Task_06):** Die Längengrenze ist seit Task_06 zweistufig – 130 % Zielwert (eine Wiederholung), bis 175 % mit Warnung akzeptiert, darüber Fehler (`config.HARD_SCRIPT_RATIO`).
>
> **Nachtrag Task_06 (12.12.2026) [API]:**
> 18. **Bildverständnis mit `gemini-4-hydrogen` (`MODEL_VISION`) bestätigt:** Strukturierte Ausgabe (`generate_structured` mit `images=[{"type":"image","data":…}]` und JSON-Schema mit zwei `enum`-Feldern) kam in allen Läufen beim ersten Versuch gültig an. Ein gerendertes Liniendiagramm (768 × 499 px, Werte als Beschriftung an den Punkten) wurde fehlerfrei abgelesen (alle sieben Werte korrekt), eine gerenderte Tabelle (625 × 226 px, plus Zellen als Text) ebenso; eine Schmuckvignette (360 × 80 px) wurde in allen Läufen als `decorative`/`none` eingestuft. Abgeleitete Verhältnisse (Temperaturabfall 30 zu 2 Grad = „fünfzehnmal“, 400/0,025 = „sechzehntausendmal“, 400/0,15 ≈ „zweitausendsiebenhundertmal“) waren richtig gerechnet. Dauer ≈ 10–15 s je Abbildung (Standard-Thinking), drei Abbildungen ≈ 30–40 s. Kein Wechsel auf `gemini-4-neon` nötig.
> 19. Bilder werden vor dem Senden auf höchstens 768 px Kantenlänge verkleinert (`config.MAX_IMAGE_EDGE_PX`, eine 768er-Kachel laut Doku); die tatsächlichen Bild-Token pro Aufruf wurden nicht gemessen (der Wrapper liest keine Usage-Daten aus). Nach Nachtrag 11 kostet bei Hydrogen schon ein Mini-PNG ≈ 1.089 Token – kleiner als 768 px zu skalieren spart also vermutlich wenig, würde aber Beschriftungen unleserlich machen.
> 20. Beispiele im System-Prompt übernimmt Hydrogen gern wörtlich (z. B. „In einem Liniendiagramm verfolgt das Buch …“). Beispiele im Prompt deshalb nie aus den Testdaten ableiten, sonst misst der Live-Test den Prompt statt des Modells.

> **Nachtrag Task_07 (12.12.2026) [API]:**
> 21. **Voice-Library-IDs funktionieren als Stimme:** Ein Probeaufruf `synthesize_speech("Guten Tag, dies ist ein kurzer Stimmtest.", voice="de-de-storyteller-3", model="gemini-3.8-flash-tts")` lieferte HTTP 200 und ein gültiges WAV (2,55 s, 24 kHz, mono). Die ID wird also genauso wie `"Kore"` in `speech_config: [{"voice": …}]` übergeben. Zehn deutsche Library-Stimmen stehen seither im Katalog (`voices.LIBRARY_VOICES`). Seit Task_09 bestätigt: Library-Stimmen sind auch im Mehrsprecher-Modus (`speakers`) erlaubt (Nachtrag Task_09, Punkt 25).
> 22. **Sprechtempo und Randstille:** In zwei vollständigen Läufen (Rasalgethi, Stil „sachlich und klar, ruhiges gleichmäßiges Tempo, deutliche Aussprache“, `ebook.pdf`, 7 Segmente, 2.488 Zeichen) sprach `gemini-3.8-flash-tts` Erzähltext mit 15,0–17,5 Zeichen/s, kurze Ansagen/Überschriften mit 10–13 Zeichen/s; alle 14 Antworten waren beim ersten Versuch plausibel, kein Rückfall nötig. Die Antworten haben praktisch **keine Randstille** (0–0,3 s am Anfang, 0–0,6 s am Ende) – Pausen zwischen Segmenten muss man selbst einfügen. Längste Pause innerhalb einer Antwort 1,3 s; Spitzenpegel −1,3 bis −5 dBFS, RMS ≈ −17 bis −21 dBFS, keine übersteuerten Samples. 7 Aufrufe à 1–47 s Audio dauerten bei 2 parallelen Anfragen ≈ 23–25 s.
> 23. **MP3:** Die API-Option `response_format={"type": "audio", "mime_type": "audio/mp3"}` wurde bewusst nicht genutzt (Teil-MP3s haben je eigene Encoder-Verzögerung und Kopf, Pausen und Plausibilitätsprüfung brauchen ohnehin PCM). WAV von der API holen und einmal lokal mit `lameenc` kodieren.

> **Nachtrag Task_08 (12.12.2026) [API]:**
> 24. **`enum` im JSON-Schema mit `gemini-3.5-flash-lite`:** Die Stimmenwahl schickt ein Schema, dessen Felder `{"type": "string", "enum": [40 Stimmen-IDs]}` bzw. `[6 Stil-IDs]` sind (in Pydantic über `WithJsonSchema`, weil `Literal` bei einem einzigen Wert `const` statt `enum` erzeugt). In allen vier Live-Aufrufen kam beim ersten Versuch gültiges JSON mit Werten aus dem `enum` und einer deutschen Begründung (≈ 250–300 Zeichen; Vorgabe ≤ 300 wird knapp eingehalten bzw. leicht überschritten, deshalb lokal erst ab 400 Zeichen verworfen). Eine Auswahl dauert ≈ 1–2 s. Flash-Lite übernimmt ohne Gegenregel englische Persona-Bezeichnungen aus dem Katalog („Educational Tutor“) in die Begründung.

> **Nachtrag Task_09 (12.12.2026) [API+SDK, google-genai 3.9.0]:**
> 25. **Mehrsprecher-TTS bestätigt (Aufrufform B5):** `client.interactions.create(model="gemini-3.8-flash-tts", store=False, input=[{"type": "user_input", "content": [{"type": "text", "text": "Hallo Ben, worum geht es heute?", "annotations": [{"type": "speech_metadata", "speaker": "Anna", "style": "neugierig"}]}, {"type": "text", "text": "Um die Relativitätstheorie, Anna.", "annotations": [{"type": "speech_metadata", "speaker": "Ben", "style": "erklärend"}]}]}], response_format={"type": "audio"}, generation_config={"speech_config": {"speakers": [{"speaker": "Anna", "voice": "Kore"}, {"speaker": "Ben", "voice": "Charon"}]}})` (mit `api_version="v1beta"`) → HTTP 200, WAV 24 kHz mono 16 bit, 4,9 s, 3,7 s Laufzeit. Der Sprecherwechsel ist hörbar und messbar: Grundfrequenz ≈ 224 Hz im ersten Satz (Kore, w), ≈ 112 Hz im zweiten (Charon, m). Jede Runde ist ein eigenes Text-Item mit `speech_metadata.speaker`; die Sprecherbezeichnung muss einem Eintrag in `speakers` entsprechen.
> 26. **Voice-Library-Stimmen im Mehrsprecher-Modus erlaubt:** Derselbe Aufruf mit `{"speaker": "Anna", "voice": "de-de-podcaster-1"}` und `{"speaker": "Ben", "voice": "de-de-storyteller-3"}` → HTTP 200, gültiges WAV (3,9 s). Im vollständigen Live-Lauf (`ebook.pdf --mode podcast`, Auto-Mode wählte `de-de-podcaster-2` (w) und `de-de-podcaster-1` (m)) lag die Grundfrequenz der Begrüßung bei ≈ 189 Hz, die der Erklärungen bei ≈ 107–123 Hz – beide Stimmen sind in einer Antwort klar getrennt. Der Podcast-Modus bietet deshalb den ganzen Katalog an (Library-Stimmen weiterhin nur für Bücher derselben Sprache).
> 27. **Längere Mehrsprecher-Anfragen:** Anfragen mit 5–9 Runden und ≈ 1.300–1.500 Zeichen lieferten in zwei vollständigen Läufen (4 Anfragen) je ≈ 79–91 s Audio beim ersten Versuch (≈ 16–17 Zeichen/s inklusive Sprecherwechsel, längste Stille im fertigen Podcast ≈ 1,1 s); kein Rückfall nötig. Die Wechsel zwischen den Runden setzt das Modell selbst (natürliche kurze Pausen), eigene Stille wird nur zwischen zwei Anfragen eingefügt.

---

## (A) Empfehlung

| Zweck | Primär | Fallback | Begründung |
|---|---|---|---|
| **SDK** | `google-genai` **3.9.0** (vom 10.12.2026), Python **>= 3.11** [DOKU, PyPI] | – | `google-generativeai` ist tot, Support endete am 30.11.2025 [DOKU] |
| **Analyse/Umschreiben** (lange Texte, hohe Qualität) | `gemini-4-hydrogen` (GA 12.11.2026; $1.50/$7.50 je 1M Token; im Free Tier verfügbar) | `gemini-4-neon` (GA 18.11.2026; $3/$15; **kein Free Tier**), für maximale Qualität | Hydrogen ist die Standardwahl in allen aktuellen Doku-Beispielen. 1M Kontext, 64K Output [API] |
| **Günstig/schnell** (Kapitel-Vorverarbeitung, Klassifikation, Bereinigung) | `gemini-3.5-flash-lite` ($0.30/$2.50; Thinking-Level `minimal` möglich) | `gemini-3.1-flash-lite` ($0.25/$1.50; **Abschaltung am 07.05.2027**) | [DOKU] |
| **Bildinterpretation** (Diagramme, Tabellen, Grafiken) | `gemini-4-hydrogen` | `gemini-3.8-flash` (bis 31.12. $0.75/$3.75, danach so teuer wie Hydrogen) | Die Beispiele der Image-Understanding-Doku nutzen Hydrogen [DOKU]. Für sehr dichte Diagramme notfalls `gemini-4-neon` [ANNAHME] |
| **TTS, ein Sprecher** | `gemini-3.8-flash-tts` (GA 22.09.2026; über 130 Sprachen) | `gemini-3.8-flash-lite-tts` (GA; über 100 Sprachen; etwa 33 % günstiger beim Audio-Output) | [DOKU + API-Test] |
| **TTS, zwei Sprecher (Podcast)** | `gemini-3.8-flash-tts` mit `speech_config.speakers` (max. 2 vorgefertigte Stimmen) | `gemini-3.8-flash-lite-tts` | Überlappende Einwürfe (`\|oh really?\|`) funktionieren laut Doku am besten mit Flash-TTS [DOKU] |

Weitere Hinweise:
- Für reproduzierbare Ergebnisse keine Aliase wie `gemini-flash-latest` oder `gemini-pro-latest` verwenden, obwohl sie für den Key verfügbar sind [API]. Ein `latest`-Alias kann auf Preview-Modelle zeigen [DOKU].
- Die Gemini-4-Modelle melden in ListModels **kein `createCachedContent`** (nur implizites Caching) [API]. Laut Changelog vom 11.12.2026 kosten Cache-Writes bei Gemini 4 ab 12.01.2027 das 1,25-Fache des Input-Preises [DOKU].
- Mit dem TTS-Modell `gemini-3.8-flash-tts` wird jeder Text-Chunk vertont. Die Hörbuchfassung schreibt vorher Hydrogen.
- Speicherung: `store` ist standardmäßig `true` (Paid: 55 Tage, Free: 1 Tag). Für Buchinhalte `store=False` setzen. Dann funktionieren aber `previous_interaction_id` und Background-Ausführung nicht [DOKU].

---

## (B) Python-Codebeispiele (google-genai >= 3.9, Interactions API)

Installation: `pip install "google-genai>=3.9" pydantic`

### B1: Client

```python
import os
from google import genai
from google.genai import types

# Liest GOOGLE_API_KEY bzw. GEMINI_API_KEY automatisch; GOOGLE_API_KEY hat Vorrang. [DOKU]
# api_version="v1beta" ist Pflicht für die Interactions API mit den TTS-Modellen [API, Task_02].
client = genai.Client(http_options=types.HttpOptions(api_version="v1beta"))
# Im Projekt: book2audio.llm.client.GeminiClient baut den Client so (plus attempts=1, Timeout).
# Async: client.aio.<...> bietet dieselben Methoden async an [DOKU], z. B. await client.aio.models.generate_content(...)
```

### B2: Text-Aufruf mit Bild (Diagramm aus dem Buch beschreiben)

```python
import base64
from google import genai

client = genai.Client()

with open("figure_3_2.png", "rb") as f:
    img_b64 = base64.b64encode(f.read()).decode("utf-8")

interaction = client.interactions.create(
    model="gemini-4-hydrogen",
    store=False,
    system_instruction="Du beschreibst Abbildungen aus Sachbüchern so, dass sie in einem Hörbuch verständlich vorgelesen werden können.",
    input=[
        {"type": "text", "text": "Beschreibe dieses Diagramm in 3-5 gut sprechbaren Sätzen. Nenne die wichtigsten Werte und Trends."},
        {"type": "image", "data": img_b64, "mime_type": "image/png"},
    ],
    generation_config={"thinking_level": "medium"},   # Hydrogen: low|medium|high|xhigh, Standard high [DOKU]
)
print(interaction.output_text)

# Große Dateien (Anfrage > 20 MB) über die Files API:
# f = client.files.upload(file="figure.png")
# input=[{"type": "text", "text": "..."}, {"type": "image", "uri": f.uri, "mime_type": f.mime_type}]
```
Quelle für die Struktur `{"type": "image", "data"|"uri", "mime_type"}`: Image-Understanding-Doku [DOKU]. `system_instruction` als Keyword-Argument (str) ist im SDK definiert und in Task_02 real bestätigt [API+SDK].

### B3: Strukturierte Ausgabe (Pydantic)

```python
from pydantic import BaseModel
from google import genai

class Segment(BaseModel):
    kind: str            # "narration" | "figure_description" | "table_summary"
    text: str

class ChapterScript(BaseModel):
    chapter_title: str
    segments: list[Segment]

client = genai.Client()
interaction = client.interactions.create(
    model="gemini-4-hydrogen",
    store=False,
    input="Schreibe folgenden Kapiteltext in eine sprechbare Hörbuchfassung um ...\n\n<KAPITELTEXT>",
    response_format={
        "type": "text",
        "mime_type": "application/json",
        "schema": ChapterScript.model_json_schema(),
    },
)
script = ChapterScript.model_validate_json(interaction.output_text)
```
Muster laut PyPI-README [DOKU]; in Task_02 mit `gemini-3.5-flash-lite` und einem verschachtelten Schema real bestätigt [API]. Legacy-Variante: `client.models.generate_content(..., config={"response_mime_type": "application/json", "response_json_schema": ChapterScript.model_json_schema()})` [DOKU: `response_json_schema` und `response_schema` sind in der SDK-Doku belegt].

### B4: TTS mit einem Sprecher, als WAV speichern

```python
import base64
from google import genai

client = genai.Client()
interaction = client.interactions.create(
    model="gemini-3.8-flash-tts",
    store=False,
    input=[{"type": "user_input", "content": [{
        "type": "text",
        "text": "Kapitel eins. <short pause> Es war ein kalter Morgen in Hamburg.",
        "annotations": [{"type": "speech_metadata", "style": "ruhiger, warmer Hörbucherzähler, gemäßigtes Tempo"}],
    }]}],
    response_format={"type": "audio"},
    generation_config={"speech_config": [{"voice": "Kore"}]},
)
# Unary-Antwort ist bereits eine vollständige WAV-Datei (RIFF, 24 kHz, mono, 16 bit) [DOKU + API]
with open("kapitel01_teil01.wav", "wb") as f:
    f.write(base64.b64decode(interaction.output_audio.data))
```
In Task_02 genau so mit dem Python-SDK bestätigt (mit `api_version="v1beta"`, siehe Nachtrag oben) [API+SDK]. Ohne Stil-Anweisung entfällt `annotations` ganz. Real getestet per REST [API]: HTTP 200, `steps[0].type="model_output"`, `content[0]` mit `type="audio"` und `mime_type="audio/wav"`. Header: RIFF/WAVE, 1 Kanal, 24000 Hz, 16 bit. 8 Input-Token und 57 Audio-Token für etwa 2,4 s Audio.

### B5: TTS mit zwei Sprechern (Podcast)

```python
import base64
from google import genai

client = genai.Client()
turns = [
    ("Anna", "Heute sprechen wir über Kapitel drei. <short pause> Ben, was war für dich der Kern?", "neugierig, lebhaft"),
    ("Ben",  "Ganz klar die Grafik zur Bevölkerungsentwicklung. |ah ja| Die zeigt einen steilen Anstieg ab 1950.", "nachdenklich, erklärend"),
]
interaction = client.interactions.create(
    model="gemini-3.8-flash-tts",
    store=False,
    input=[{"type": "user_input", "content": [
        {"type": "text", "text": text,
         "annotations": [{"type": "speech_metadata", "speaker": spk, "style": style}]}
        for spk, text, style in turns
    ]}],
    response_format={"type": "audio"},
    generation_config={"speech_config": {"speakers": [
        {"speaker": "Anna", "voice": "Kore"},
        {"speaker": "Ben",  "voice": "Charon"},
    ]}},
)
with open("podcast_kap03.wav", "wb") as f:
    f.write(base64.b64decode(interaction.output_audio.data))
```
In Task_09 genau so live bestätigt, auch mit Voice-Library-IDs (Nachtrag Task_09, Punkte 25–27) [API+SDK]. [DOKU] Höchstens **2** vorgefertigte Stimmen pro Request. Bei mehr Sprechern oder bei Custom Voices jede Sprecherrunde einzeln synthetisieren. Jede Runde ist ein eigenes Text-Item mit `speaker`-Annotation (nicht mehr das alte Format „Name: Text“ in einem einzigen String).

### B6: Mehrere Chunks zu einem WAV zusammenfügen

```python
import base64, io, wave

def append_chunks(wav_b64_list: list[str], out_path: str) -> None:
    with wave.open(out_path, "wb") as out:
        out.setnchannels(1); out.setsampwidth(2); out.setframerate(24000)
        for b64 in wav_b64_list:
            with wave.open(io.BytesIO(base64.b64decode(b64)), "rb") as w:   # verwirft den 44-Byte-Header jedes Chunks
                out.writeframes(w.readframes(w.getnframes()))
```
Laut Doku hat jede Unary-Antwort einen 44-Byte-WAV-Header. Vor dem Aneinanderhängen also den Header entfernen oder `audio/l16` (Roh-PCM) anfordern. Beim Streaming (`stream=True`) kommt headerloses PCM, das sich direkt aneinanderhängen lässt [DOKU]. Abtastrate über `response_format={"type": "audio", "sample_rate": 24000|16000|8000}` [DOKU].

---

## (C) Stimmen

**Die 30 klassischen Stimmen.** Alle funktionieren mehrsprachig (die Sprache wird automatisch erkannt [DOKU]). Geschlecht, Tonhöhe und Persona stammen aus `GET /v1beta/voices` [API]:

| Stimme | Geschl. | Tonhöhe | Persona | Beschreibung (gekürzt) |
|---|---|---|---|---|
| Achernar | w | hoch | Storyteller & Narrator | sanft, ruhig, beruhigend; leises, persönliches Erzählen |
| Achird | m | tief | Companion & Peer | freundlich, warm |
| Algenib | m | tief | Storyteller & Narrator | rau, geerdet; dramatische Erzählung |
| Algieba | m | tief | High-Trust Advisor | glatt, entspannt, poliert |
| Alnilam | m | tief | High-Trust Advisor | fest, direkt, bestimmend |
| Aoede | w | mittel | Video Voiceover & Host | luftig, leicht, entspannt |
| Autonoe | w | mittel | Advertising | hell, positiv, enthusiastisch |
| Callirrhoe | w | mittel | Companion & Peer | locker, entspannt |
| **Charon** | m | tief | News & Podcast Host | informativ, ruhig; Erklärstücke, Dokus |
| Despina | w | mittel | Educational Tutor | glatt, sanft, poliert; E-Learning |
| **Enceladus** | m | tief | Storyteller & Narrator | hauchig, intim, leise; Erzählungen |
| Erinome | w | mittel | Educational Tutor | klar, präzise |
| Fenrir | m | tief | Video Voiceover & Host | aufgeregt, energiegeladen |
| Gacrux | w | mittel | High-Trust Advisor | reif, autoritativ |
| Iapetus | m | tief | Tech Support | klar, deutlich |
| **Kore** | w | mittel | News & Podcast Host | fest, direkt, autoritativ |
| Laomedeia | w | hoch | Advertising | munter, energisch |
| Leda | w | hoch | Video Voiceover & Host | jugendlich, lebhaft |
| Orus | m | tief | High-Trust Advisor | fest, ernst |
| **Puck** | m | tief | Podcaster | munter, fröhlich; Podcasts |
| Pulcherrima | neutral | mittel | Customer Support | forsch, selbstbewusst |
| **Rasalgethi** | m | mittel | Educational Tutor | informativ, gemessen; **ausdrücklich für Hörbücher empfohlen** |
| Sadachbia | m | tief | News & Podcast Host | lebendig, engagiert; Podcasts |
| Sadaltager | m | mittel | Educational Tutor | kundig, ruhig; Wissenschaft |
| Schedar | m | tief | Tech Support | ausgeglichen, ruhig |
| **Sulafat** | w | mittel | Customer Support | warm, einladend |
| Umbriel | m | tief | Companion & Peer | locker, entspannt |
| Vindemiatrix | w | mittel | Coach | sanft, beruhigend |
| Zephyr | w | hoch | Advertising | hell, positiv |
| Zubenelgenubi | m | tief | Companion & Peer | lässig, gesprächig |

**Neue Voice Library** [API, seit 22.09.2026]: `GET /v1beta/voices` (im SDK `client.voices.list()`, ab google-genai 2.25) liefert **2150 vorgefertigte Stimmen in 53 Locales**, darunter **87 × de-DE**, 2 × de-CH, 217 × en-US und 117 × en-GB. Gefiltert wird u. a. nach `language_code`, `gender`, `pitch`, `persona` und `search`.
Passende deutsche Erzählstimmen (IDs aus der API): `de-de-storyteller-1` bis `-8` (z. B. `-3` m/51 J./„professional yet approachable“, `-5` und `-8` m/Naturdoku-Erzähler, `-6` w/„textured, resonant, soothing“, `-7` m/Philosoph, ruhig) und `de-de-podcaster-1` bis `-4` (für den Podcast-Modus).
[ANNAHME] Diese IDs werden vermutlich als `"voice": "de-de-storyteller-3"` übergeben. Nicht getestet; vor der Nutzung mit einem Probe-Call prüfen. Laut Doku unterstützen Voice Design, Replikation und Remixing nur die 3.8-TTS-Modelle. Stateful Custom Voices: max. 200 pro Projekt, TTL 1 Jahr [DOKU].

**Stil-Steuerung** [DOKU]:
- **Ganzer Turn:** `speech_metadata.style` (Emotion, Tempo, Prosodie, z. B. „speaking slowly“). Unveränderliche Merkmale wie Alter, Geschlecht oder Akzent gehören **nicht** in `style`. Lange Meta-Anweisungen à la „halte die Stimme konstant“ vermeiden, weil zusätzlicher Prompt-Text den Drift erhöht.
- **Punktuell:** Inline-Tags in spitzen Klammern, z. B. `<short pause>`, `<long pause>`, `<laugh>`, `<sigh>`, `<whispering>`, `<breath>`, `<chuckle>`, `<gasp>`, `<cough>`, `<yawn>` u. v. m. **Tags auch in deutschen Texten auf Englisch schreiben.**
- **Betonung:** einzelne Wörter in GROSSBUCHSTABEN.
- **Einwürfe/Backchannels:** `|oh really?|` erzeugt überlappende Sprache.
- **Sprachen:** Deutsch und Englisch werden von beiden 3.8-TTS-Modellen unterstützt, die Sprache wird automatisch erkannt.

---

## (D) Limits, Preise, Rate-Limits

**Token-Limits laut ListModels** [API]:

| Modell | Input | Output |
|---|---|---|
| gemini-4-hydrogen / gemini-4-neon | 1.048.576 | 65.536 |
| gemini-4-carbon | 1.048.576 | 32.768 (Doku sagt „64K“: Abweichung) |
| gemini-3.8-flash / 3.6-flash / 3.5-flash-lite / 3.1-flash-lite | 1.048.576 | 65.536 |
| gemini-3.8-flash-tts / -lite-tts / alle *-tts | **8.192** | **16.384** (Audio-Token) |

**TTS-Grenzen:**
- Input: höchstens **8.192 Token pro Request** [API].
- Audiolänge [ANNAHME, abgeleitet]: Im Test entsprachen 57 Audio-Token etwa 2,4 s, also rund 24–25 Token pro Sekunde. 16.384 Output-Token ergeben damit theoretisch **etwa 11 Minuten pro Request**. Die Doku nennt kein Zeichen- oder Längenlimit.
- **Chunking-Empfehlung** [ANNAHME]: etwa 2.000–4.000 Zeichen pro Request (eher 1–3 Minuten Audio), an Absatz- oder Satzgrenzen geschnitten, mit identischer Stimme und identischem `style` in jedem Chunk. Die Doku rät allgemein, lange Texte in kürzere Turns aufzuteilen [DOKU].

**Preise (Paid, Standard, USD je 1M Token)** [DOKU]:

| Modell | Input | Output | Batch/Flex | Free Tier |
|---|---|---|---|---|
| gemini-4-carbon | 4.00 | 20.00 | 2.00 / 10.00 | nein |
| gemini-4-neon | 3.00 | 15.00 | 1.50 / 7.50 | nein |
| **gemini-4-hydrogen** | 1.50 | 7.50 | 0.75 / 3.75 | ja |
| gemini-3.8-flash, gemini-3.6-flash | 0.75 → **1.50 ab 01.01.27** | 3.75 → **7.50** | 0.375 / 1.875 | ja |
| **gemini-3.5-flash-lite** | 0.30 | 2.50 | 0.15 / 1.25 | ja |
| gemini-3.1-flash-lite | 0.25 (Audio 0.50) | 1.50 | 0.125 / 0.75 | ja |
| **gemini-3.8-flash-tts** | 0.50 Text → **1.00 ab 01.01.27** | 9.00 Audio → **18.00** | 0.25 / 4.50 | ja |
| **gemini-3.8-flash-lite-tts** | 0.50 → **1.00** | 6.00 → **12.00** | 0.25 / 3.00 | ja |

TTS-Kosten pro Stunde Audio [ANNAHME, gerechnet mit ca. 25 Token/s = 90.000 Token/h]:

| Modell | bis 31.12.2026 | ab 01.01.2027 |
|---|---|---|
| gemini-3.8-flash-tts | ca. 0,81 $ | ca. 1,62 $ |
| gemini-3.8-flash-lite-tts | ca. 0,54 $ | ca. 1,08 $ |

Ein 10-Stunden-Hörbuch kostet nach dem Jahreswechsel also rund 11–16 $ allein für TTS. Batch halbiert diesen Betrag.

**Rate-Limits** [DOKU]: Konkrete RPM-, TPM- und RPD-Werte stehen **nicht mehr in der Doku**, sondern nur noch projektbezogen in AI Studio. Sie sind „nicht garantiert“. Bekannt sind die Stufen:

| Tier | Voraussetzung | Tier-Cap | Ausgabenlimit |
|---|---|---|---|
| Free | aktives Projekt oder Free Trial | – | – |
| Tier 1 | Prepay ab 5 $ oder Postpay | 250 $ | 10 $ pro 10 Min. |
| Tier 2 | 100 $ | 2.000 $ | 200 $ pro 10 Min. |
| Tier 3 | 1.000 $ | ab 20.000 $ | 200 $ pro 10 Min. |

RPD wird um Mitternacht pazifischer Zeit zurückgesetzt. Batch-Queue in Tier 1: Hydrogen 3M Token, 3.5-Flash-Lite 10M Token. Für die 3.8-TTS-Modelle ist kein Wert angegeben.
→ Im Code 429-Fehler mit exponentiellem Backoff behandeln und die Parallelität konfigurierbar machen [ANNAHME].

**Bild-Input** [DOKU]:
- Inline-Anfragen insgesamt bis 20 MB, darüber die Files API.
- Bis zu 3.600 Bilder pro Request.
- Formate: PNG, JPEG, WEBP, HEIC, HEIF.
- Ein Bild bis 384 × 384 px kostet 258 Token, größere Bilder werden in 768er-Kacheln zu je 258 Token zerlegt.
- PDF und Office-Dateien sind als Input bei Gemini 4 direkt möglich [DOKU, Models-Seite].

**Fallstricke** (teils [ANNAHME] aus früheren Modellgenerationen):
- Leere oder abgebrochene Audio-Antworten bei zu langen Chunks. Prüfen, ob `output_audio` vorhanden ist, und erwartete gegen tatsächliche Dauer vergleichen (mit `wave` die Frames zählen); bei Abweichung erneut versuchen.
- Stimm-Drift über viele Chunks: gleiche Stimme und gleicher kurzer `style` in jedem Chunk, keine langen Stil-Blöcke [DOKU]. Für maximale Konsistenz über Voice Design eine feste Custom Voice anlegen [DOKU].
- 44-Byte-Header pro Unary-Chunk beim Zusammenfügen beachten [DOKU].
- Migration von den Preview-TTS-Modellen [DOKU]: Unary-Output ist jetzt WAV statt Roh-PCM, und Stilanweisungen gehören in `speech_metadata.style`. Alter Code mit `response_modalities=["AUDIO"]`, `SpeechConfig` und `PrebuiltVoiceConfig` (legacy `generate_content`) gibt es im SDK weiterhin [DOKU, SDK-Doku]; neue Features kommen aber nur in der Interactions API.

---

## (E) Abgekündigte oder abgeschaltete Modelle: NICHT verwenden

| Modell | Status [DOKU] |
|---|---|
| alle `gemini-1.5-*` | abgeschaltet (in der Deprecations-Tabelle nicht mehr geführt, in ListModels nicht vorhanden [API]) |
| `gemini-2.0-flash`, `-001`, `gemini-2.0-flash-lite`, `-001` | abgeschaltet am 01.06.2026 |
| `gemini-2.5-pro` | deprecated, wird seit 01.12.2026 auf `gemini-3.8-flash` umgeleitet |
| `gemini-2.5-flash` | deprecated, wird seit 01.12.2026 auf `gemini-3.5-flash-lite` umgeleitet |
| `gemini-2.5-flash-lite` | nicht deprecated, aber nur für Bestandsnutzer; für neue Projekte nicht empfohlen |
| `gemini-2.5-*-preview-*` (alle Datumsvarianten), `gemini-2.5-computer-use-preview-10-2025` | abgeschaltet |
| **`gemini-2.5-flash-preview-tts`, `gemini-2.5-pro-preview-tts`, `gemini-3.1-flash-tts-preview`** | **Abschaltung am 18.12.2026**, Ersatz: 3.8-TTS-Modelle |
| `gemini-3-pro-preview` | abgeschaltet am 09.03.2026 (zeigt auf 3.1-pro-preview) |
| `gemini-3.1-flash-lite-preview` | abgeschaltet am 25.05.2026 |
| `gemini-3.5-flash` | wird auf `gemini-3.6-flash` umgeleitet |
| `gemini-3.7-flash` | wird auf `gemini-3.8-flash` umgeleitet |
| `gemini-4-argon` | deprecated, wird ab 15.12.2026 auf `gemini-4-carbon` (zu Carbon-Preisen) umgeleitet |
| `gemini-3.1-flash-lite` | noch nutzbar, aber Abschaltung am 07.05.2027 geplant, nur als Fallback |
| `gemini-3-flash-preview`, `gemini-3.1-pro-preview` | Preview; für Produktion stabile Modelle bevorzugen |

---

## (F) Abgleich mit ListModels (`GET /v1beta/models?pageSize=1000`, 70 Modelle, keine weitere Seite) [API]

**Text/multimodal mit `generateContent`:**
- Gemini 4: `gemini-4-carbon`, `gemini-4-neon`, `gemini-4-hydrogen`, `gemini-4-argon` (deprecated)
- Gemini 3.x: `gemini-3.8-flash`, `gemini-3.7-flash`, `gemini-3.6-flash`, `gemini-3.5-flash`, `gemini-3.5-flash-lite`, `gemini-3.1-flash-lite`, `gemini-3.1-flash-lite-preview`, `gemini-3-flash-preview`, `gemini-3.1-pro-preview`, `gemini-3.1-pro-preview-customtools`
- Gemini 2.5: `gemini-2.5-pro`, `gemini-2.5-flash`, `gemini-2.5-flash-lite`
- Aliase: `gemini-flash-latest`, `gemini-flash-lite-latest`, `gemini-pro-latest`
- Sonstige: `gemini-omni-flash-preview`, `gemini-omni-1.1-flash`, `gemini-omni-1.2-flash`, `gemma-4-26b-a4b-it`, `gemma-4-31b-it`, `gemini-robotics-er-2-preview`, `gemini-2.5-computer-use-preview-10-2025`, `antigravity-preview-*`, `deep-research(-max)-preview-04-2026`, `gemini-3.5-transcribe`, `gemini-transcribe-1`
- Methoden: Die 3.x- und 2.5-Textmodelle und die Aliase melden `generateContent, countTokens, createCachedContent, batchGenerateContent`. **Die Gemini-4-Modelle melden nur `generateContent, countTokens, batchGenerateContent`.**

**TTS (`generateContent, countTokens`, meist zusätzlich `batchGenerateContent`; jeweils in=8192, out=16384):**
- `gemini-3.8-flash-tts`, `gemini-3.8-flash-lite-tts`
- `gemini-3.1-flash-tts-preview`, `gemini-2.5-flash-preview-tts`, `gemini-2.5-pro-preview-tts` (alle drei werden am 18.12. abgeschaltet)

**Live/Bidi (`bidiGenerateContent`):** `gemini-4-live`, `gemini-3.8-live`, `gemini-3.8-live-extended-thinking`, `gemini-3.1-flash-live-preview`, `gemini-2.5-flash-native-audio-*`, `gemini-4-live-translate`, `gemini-3.5-live-translate-preview`, Transcribe-Live-Modelle, `lyria-realtime-exp`

**Sonstiges:**
- Bilderzeugung: Nano-Banana-Varianten
- Musik: Lyria
- Embeddings: `gemini-embedding-001`, `gemini-embedding-2`, `gemini-embedding-2-preview`
- `aqa`, `genie-4`, `gemini-decision-1`

**Abweichungen zwischen Doku und API:**
1. Mehrere deprecated oder umgeleitete Modelle sind noch gelistet: `gemini-2.5-pro`, `gemini-2.5-flash`, `gemini-3.5-flash`, `gemini-3.7-flash`, `gemini-4-argon`, `gemini-3.1-flash-lite-preview`. `gemini-3.1-flash-lite-preview` ist laut Doku seit 25.05.2026 abgeschaltet, steht aber trotzdem in ListModels. Die Endpunkte bleiben wegen der Umleitung erreichbar. **Die Liste ist also kein Beleg für Nutzbarkeit; maßgeblich ist die Deprecations-Seite.**
2. `gemini-4-carbon` hat laut API 32.768 Output-Token, laut Doku „64K“.
3. `gemini-3-pro-preview` fehlt in der API, wie erwartet, weil abgeschaltet.
4. Alle empfohlenen Modelle aus (A) sind für diesen Key **verfügbar**: `gemini-4-hydrogen`, `gemini-4-neon`, `gemini-3.5-flash-lite`, `gemini-3.1-flash-lite`, `gemini-3.8-flash`, `gemini-3.8-flash-tts`, `gemini-3.8-flash-lite-tts`.
5. Voices-Endpunkt: Die Doku spricht von 30 vorgefertigten Stimmen, die API liefert 2150 (die 30 klassischen plus die locale-spezifische Voice Library).
6. Der TTS-Test bestätigt die Doku: `audio/wav`, 24 kHz, mono, 16 bit, Interactions-Endpunkt `POST /v1beta/interactions`.

**Ausgeführte Aufrufe:** ListModels (kostenlos), Voices-Liste (kostenlos, 3 Seiten plus 1 Filterabfrage) und **genau ein** TTS-Aufruf (`gemini-3.8-flash-tts`, „Willkommen bei Book2Audio.“, `store=false`, 65 Token). Der Key wurde nur im Header `x-goog-api-key` an generativelanguage.googleapis.com gesendet und nirgends ausgegeben oder gespeichert.

---

## (G) Alternativen innerhalb von Google (Frage 4)

| Option | Mit reinem AI-Studio-API-Key? | Eignung |
|---|---|---|
| **Gemini-TTS über die Gemini API** (`gemini-3.8-flash-tts`) | **ja** [API-Test] | **Empfohlen.** Für Hörbücher und Podcasts ausgelegt [DOKU], Batch möglich, 2 Sprecher, Voice Library mit 87 deutschen Stimmen |
| Live API (`gemini-4-live`, `gemini-3.8-live`, WebSocket) | ja (bidi) | Für Echtzeit-Dialoge gebaut. Laut TTS-Doku gehört bidirektionale Audio-Interaktion zur Live API, nicht zur TTS. Für Offline-Hörbuchproduktion ungeeignet, weil es kein Skript-treues Vorlesen garantiert [ANNAHME] |
| Cloud Text-to-Speech (Chirp 3 HD, „Gemini-TTS“ in Cloud TTS) | eher nein: Die offizielle Doku setzt ein GCP-Projekt mit Billing und ADC/OAuth-Token voraus [DOKU, Suchergebnis]; API-Key-Unterstützung nicht bestätigt | Nur sinnvoll, wenn SSML oder Long-Audio-Synthese über GCP gebraucht wird. Mehr Aufwand, anderes Abrechnungsmodell |

**Empfehlung:** Ausschließlich die Gemini Developer API mit `google-genai` 3.9 und der Interactions API nutzen: `gemini-4-hydrogen` für Umschreiben und Bilder, `gemini-3.5-flash-lite` für günstige Vorverarbeitung, `gemini-3.8-flash-tts` für die Vertonung (Fallback `gemini-3.8-flash-lite-tts`). Für lange Bücher die Batch API einsetzen, das halbiert die Kosten.

---

## (H) Quellen

- Models (Umleitung von ai.google.dev): https://aistudio.google.com/docs/models · https://ai.google.dev/gemini-api/docs/models
- Changelog: https://aistudio.google.com/docs/changelog
- Deprecations: https://aistudio.google.com/docs/deprecations
- Speech generation (TTS): https://aistudio.google.com/docs/speech-generation
- Interactions API: https://aistudio.google.com/docs/interactions
- Image understanding: https://aistudio.google.com/docs/image-understanding
- Thinking: https://aistudio.google.com/docs/thinking
- Pricing: https://aistudio.google.com/docs/pricing
- Rate limits: https://aistudio.google.com/docs/rate-limits
- SDK auf PyPI: https://pypi.org/project/google-genai/
- SDK-Doku: https://googleapis.github.io/python-genai/
- SDK-Repo: https://github.com/googleapis/python-genai
- Altes SDK (deprecated): https://github.com/google-gemini/deprecated-generative-ai-python
- Cloud TTS (Vergleich): https://cloud.google.com/text-to-speech/docs/gemini-tts · https://docs.cloud.google.com/text-to-speech/docs/chirp3-hd
- API-Endpunkte (verifiziert): `https://generativelanguage.googleapis.com/v1beta/models`, `/v1beta/voices`, `/v1beta/interactions`

Rohdaten der Recherche (Modell- und Stimmenlisten, TTS-Probe) lagen nur lokal und sind nicht Teil des Repositorys.
