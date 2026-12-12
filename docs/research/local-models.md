# Lokale KI-Modelle für Text, Bild und TTS (Recherche, Stand 12.12.2026)

Grundlage für Task_21 (optionales lokales Backend). Primärquellen sind unten verlinkt. **(n. v.)** = nicht auf einer Primärquelle verifiziert. Vor der Umsetzung Versionen und Lizenzen erneut prüfen.

## Kurzfassung

- **Text und Bild:** [Ollama](https://github.com/ollama/ollama) (MIT, Windows nativ) mit einem Vision-Modell der Familie Gemma 4 oder Qwen 3.5. Strukturierte Ausgabe per JSON-Schema (`format` nativ, `response_format` über die OpenAI-API). Ein generischer OpenAI-kompatibler Client mit `base_url` deckt auch llama.cpp `llama-server` und LM Studio ab.
- **TTS mit GPU:** [Qwen3-TTS 1.7B CustomVoice](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice) (Apache-2.0, Deutsch nativ, Stil als Freitext über `instruct`, PyPI `qwen-tts`).
- **TTS nur mit CPU:** [Piper](https://github.com/OHF-Voice/piper1-gpl) (`piper-tts`, GPL-3.0, Windows-Wheel, espeak-ng eingebettet) mit `de_DE-thorsten-high`. Alternative: [Kyutai Pocket TTS](https://github.com/kyutai-labs/pocket-tts) (Code MIT, Gewichte CC-BY-4.0, deutsche Stimme, für CPU gebaut).
- **Podcast:** Runde für Runde mit zwei Stimmen erzeugen und zusammenfügen (wie der heutige Ausweichpfad `per_turn`). Ein echtes Dialogmodell ([MOSS-TTSD](https://github.com/OpenMOSS/MOSS-TTS), Apache-2.0) wäre möglich, ist aber schwerer zu installieren.

## Laufzeiten

| Laufzeit | JSON-Schema | Bild | Windows | Lizenz | Einschätzung |
|---|---|---|---|---|---|
| Ollama | ja ([Doku](https://docs.ollama.com/capabilities/structured-outputs)) | ja, Base64 ([OpenAI-Kompatibilität](https://docs.ollama.com/api/openai-compatibility)) | nativ | MIT | Standard |
| llama.cpp `llama-server` | ja (Grammatik, `json_schema`) ([README](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)) | ja mit `--mmproj` (experimentell) | Binaries | MIT | für Fortgeschrittene |
| LM Studio | ja ([Doku](https://lmstudio.ai/docs/developer/openai-compat/structured-output)) | ja | ja | proprietär ([Bedingungen](https://lmstudio.ai/app-terms)) | nur als vom Nutzer installiertes Backend |
| vLLM | ja | ja | nur WSL ([Doku](https://docs.vllm.ai/en/latest/getting_started/installation/gpu/)) | Apache-2.0 | kein Desktop-Ziel |

## Textmodelle (Ollama-Tags)

| VRAM | Modell | Kontext | Bild | Lizenz |
|---|---|---|---|---|
| ≈ 8 GB | `qwen3.5:9b` ([HF](https://huggingface.co/Qwen/Qwen3.5-9B)) | 262K | ja | Apache-2.0 |
| 8–12 GB | `gemma4:12b`, `gemma4:e4b` ([Ollama](https://ollama.com/library/gemma4)) | 128–256K | ja | Apache-2.0 |
| 8–16 GB | `ministral-3:8b`/`14b` ([Ollama](https://ollama.com/library/ministral-3)) – nennt Deutsch ausdrücklich | 256K | ja | Apache-2.0 |
| 24 GB | `gemma4:26b` (MoE), `gemma4:31b`, `qwen3.5:27b`, `qwen3.8:27b` (Lizenz n. v.) | 256K | ja | Apache-2.0 |
| 32 GB+ | `qwen4:35b-a3b` ([HF](https://huggingface.co/Qwen/Qwen4-35B-A3B)) | 1M | ja | Apache-2.0 |

Deutschqualität von Gemma und Qwen ist nicht unabhängig belegt (n. v.). Selbst mit den Beispielbüchern testen. Den Denkmodus für JSON-Aufgaben abschalten (`think: false`). `num_ctx` ausdrücklich setzen, passend zu `SCRIPT_PART_CHARS`.

## TTS-Modelle

| Modell | Deutsch | Stil per Text | Dialog | Rate | Hardware | Lizenz | Bemerkung |
|---|---|---|---|---|---|---|---|
| Qwen3-TTS 0.6B/1.7B | nativ | ja (`instruct`, 1.7B) | Runde für Runde | 24 kHz (n. v.) | CUDA-GPU | Apache-2.0 | keine deutsche Preset-Stimme; VoiceDesign/Klonen |
| Piper | nativ (thorsten, kerstin, eva_k, …) | nein | über Stimmwechsel | 22,05 kHz | CPU | GPL-3.0, Stimmen je Model Card ([kommerzielle Nutzung](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/COMMERCIAL_USE.md)) | Projekt sucht Maintainer |
| Kyutai Pocket TTS | nativ („juergen“) | nein | nein | 24 kHz (n. v.) | CPU | MIT / CC-BY-4.0 (Gated) | aktiv |
| MOSS-TTS / MOSS-TTSD | nativ | ja | **ja** | 24 kHz mono oder 48 kHz stereo | GPU, Nano CPU | Apache-2.0 | nicht auf PyPI, FFmpeg nötig |
| KugelAudio-0-Open (7B) | Fokus Deutsch | nein | n. v. | 24 kHz | ≈ 19 GB VRAM | MIT | Wasserzeichen (AudioSeal) |
| Fun-CosyVoice3-0.5B | nativ | ja | nein | n. v. | GPU | Apache-2.0 | Installation nur Linux beschrieben |

**Nicht geeignet:** Kokoro (kein Deutsch); Chatterbox (seit August 2026 eingestellt); VibeVoice (TTS-Code entfernt); Zonos (Windows nicht offiziell). Nicht kommerziell nutzbar, daher nie Standard: F5-TTS (CC-BY-NC), Fish S2 Pro, Voxtral-4B-TTS, Higgs Audio v3, Gradium Phonon 40m.

## XTTS-v2 als Opt-in für den Privatgebrauch

Entscheidung des Nutzers vom 12.12.2026: XTTS-v2 ([Model Card](https://huggingface.co/coqui/XTTS-v2), Paket `coqui-tts` aus dem gepflegten [Fork von idiap](https://github.com/idiap/coqui-ai-TTS)) kommt als optionales Backend dazu.

- **Stärken:** Deutsch nativ, eingebaute Sprecher, 24 kHz, Windows-Wheels.
- **Lizenz:** Die Gewichte stehen unter der Coqui Public Model License, also nur nicht-kommerziell, auch für die erzeugten Audiodateien. Privates Vertonen eigener Bücher ist gedeckt, Veröffentlichen mit Einnahmen oder Verkauf nicht. Eine kommerzielle Lizenz gibt es nicht mehr, weil es Coqui nicht mehr gibt.
- **Umsetzung:** nur mit ausdrücklicher Bestätigung (`BOOK2AUDIO_ACCEPT_NONCOMMERCIAL_LICENSE=1`), eigenes uv-Extra, Hinweis in Ergebnis und Oberfläche, nie Standard.

## Fallstricke

- **Abtastrate:** Alles auf 24 kHz mono 16 bit bringen. Piper liefert 22,05 kHz (Faktor 160/147, z. B. `scipy.signal.resample_poly` oder `soxr`), MOSS liefert 48 kHz stereo. Immer die vom Modell gemeldete Rate lesen.
- **Lizenzen:** Apache-2.0, MIT und GPL-3.0 sind mit AGPL-3.0 kombinierbar. Gewichte werden nie mitgeliefert, der Nutzer lädt sie selbst herunter. Lizenzen von Stimmen bzw. Gewichten getrennt prüfen.
- **Windows:** PyTorch mit CUDA über einen eigenen uv-Index einbinden; FlashAttention weglassen; espeak-ng-Systemabhängigkeiten (Kokoro, Zonos) vermeiden.
- **Optionale Abhängigkeiten:** Schwere Pakete (torch, qwen-tts, piper-tts) gehören in ein uv-Extra (`book2audio[local]`), damit die Cloud-Installation schlank bleibt.
