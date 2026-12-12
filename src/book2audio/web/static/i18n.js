// Interface language (German, English). The language follows the browser ("de*" → German,
// anything else → English) unless the user picked one in the app bar; the choice is stored.
// Static texts carry data-i18n="key" (text) or data-i18n-attr="attr:key;attr:key".
// Labels the server sends with stable IDs (styles, voices, steps …) are translated with
// `label()`; German uses the server text itself.
export const STORAGE_KEY = "book2audio-lang";
export const LANGS = ["de", "en"];
const CHOICES = ["system", ...LANGS];

export const MESSAGES = {
  de: {
    "meta.description": "Wandelt E-Books lokal mit Google Gemini in Hörbücher um.",
    "theme.label": "Farbschema",
    "theme.system": "System",
    "theme.light": "Hell",
    "theme.dark": "Dunkel",
    "lang.label": "Sprache",
    "lang.system": "Auto",

    "config.title": "Neues Hörbuch",
    "config.lede": "Lade ein E-Book hoch und lege fest, wie es klingen soll.",
    "config.bannerTitle": "Vertont wird das ganze Buch ab dem Haupttext.",
    "config.bannerText": "Ein Roman ergibt mehrere Stunden Audio; Dauer und Kosten wachsen mit der Länge.",
    "config.book": "Buch",
    "drop.lead": "E-Book hierher ziehen oder ",
    "drop.link": "Datei auswählen",
    "drop.hint": "PDF, EPUB oder MOBI, bis {mb} MB",
    "drop.checking": "„{name}“ wird geprüft …",
    "drop.uploading": "Das Buch wird hochgeladen und gelesen.",
    "drop.release": "Loslassen, um hochzuladen",
    "file.change": "Ändern",
    "config.format": "Format",
    "config.formatHint": "Hörbuch: eine Stimme liest. Podcast: zwei Stimmen sprechen über das Buch.",
    "mode.audiobook": "Hörbuch",
    "mode.podcast": "Podcast",
    "auto.heading": "Auto-Mode",
    "auto.label": "Stil und Stimme automatisch wählen",
    "auto.hint": "Book2Audio analysiert Inhalt und Ton des Buchs und entscheidet selbst. Die Begründung siehst du im Ergebnis.",
    "auto.note": "Stil und Stimme werden nach der Analyse gewählt. Du kannst den Auto-Mode jederzeit ausschalten und selbst wählen.",
    "style.legend": "Stil",
    "style.free": "Eigener Stil ",
    "style.freeHint": "(optional, ersetzt das Preset)",
    "style.placeholder": "z. B. wie ein Abendvortrag im Planetarium",
    "style.tooLong": "Höchstens {max} Zeichen. Kürze die Beschreibung um {over} Zeichen.",
    "voice.legend": "Stimme",
    "voices.legend": "Stimmen",
    "voices.hint": "Stimme A führt als Gastgeber durch das Gespräch, Stimme B erklärt als Fachperson.",
    "voices.a": "Stimme A, Gastgeber",
    "voices.b": "Stimme B, Fachperson",
    "voices.differ": "Wähle zwei verschiedene Stimmen.",
    "voices.more": "Alle Stimmen anzeigen",
    "voices.fewer": "Nur empfohlene Stimmen anzeigen",
    "output.legend": "Ausgabeformat",
    "output.hint": "MP3 ist kleiner, WAV ist verlustfrei.",
    "summary.title": "Zusammenfassung",
    "summary.book": "Buch",
    "summary.format": "Format",
    "summary.style": "Stil",
    "summary.voice": "Stimme",
    "summary.voices": "Stimmen",
    "summary.output": "Ausgabe",
    "summary.notChosen": "noch nicht gewählt",
    "summary.auto": "automatisch",
    "summary.ownStyle": "eigener Stil",
    "summary.noStyle": "kein Stil",
    "summary.noteEmpty": "Wähle ein Buch. Verarbeitet wird das ganze Buch ohne Titelei.",
    "summary.noteProcessed": "Verarbeitet werden {body} von {total} Zeichen.",
    "summary.noteStart": " Beginnt bei: {start} (Titelei übersprungen).",
    "start.audiobook": "Hörbuch erstellen",
    "start.podcast": "Podcast erstellen",

    "progress.retry": "Erneut versuchen",
    "common.newBook": "Neues Buch",
    "progress.steps": "Schritte",
    "progress.title": "Fortschritt",
    "progress.total": "Gesamt",
    "progress.totalAria": "Gesamtfortschritt",
    "progress.totalAriaHalted": "Gesamtfortschritt, angehalten",
    "progress.preparing": "Wird vorbereitet",
    "progress.choice": "Auswahl des Auto-Mode",
    "progress.noteAudiobook": "Lass das Fenster offen. Das Hörbuch erscheint hier, sobald es fertig ist.",
    "progress.notePodcast": "Lass das Fenster offen. Der Podcast erscheint hier, sobald er fertig ist.",
    "progress.cancel": "Abbrechen",
    "progress.statusWaiting": "wartet",
    "progress.statusRunning": "läuft",
    "progress.statusDone": "fertig",
    "progress.statusError": "Fehler",
    "progress.podcastScript": "Dialogfassung",
    "progress.voiceAuto": "Stimme automatisch",
    "progress.voicesAuto": "Stimmen automatisch",
    "progress.styleAuto": "Stil automatisch",
    "progress.queued": "Wartet auf den Start",
    "progress.queuedHint": "Ein anderer Auftrag läuft noch; dieser startet direkt danach.",
    "progress.step": "Schritt {index} von {total}: {label}",
    "progress.creating": "Wird erstellt",
    "progress.waiting": "Wartet",
    "progress.halted": "Angehalten",
    "progress.haltedAt": "Angehalten bei Schritt {index} von {total}",
    "progress.failedTitle": "{step} fehlgeschlagen",
    "progress.creation": "Erstellung",
    "progress.failedText": "Die Erstellung ist fehlgeschlagen.",
    "progress.cancelled": "Abgebrochen",
    "progress.cancelledAt": "Abgebrochen bei Schritt {index} von {total}",
    "progress.cancelledTitle": "Erstellung abgebrochen",
    "progress.cancelledText": "Du hast die Erstellung abgebrochen. Es wurde nichts gespeichert.",
    "progress.retryHint": "„Erneut versuchen“ startet die Erstellung mit denselben Einstellungen neu.",

    "player.play": "Abspielen",
    "player.pause": "Pausieren",
    "player.scrub": "Position im Hörbuch",
    "player.position": "{time} von {total}",
    "player.error": "Audiodatei konnte nicht geladen werden.",
    "player.rate": "Wiedergabegeschwindigkeit {rate}-fach",
    "result.readyAudiobook": "Hörbuch fertig, {duration}",
    "result.readyPodcast": "Podcast fertig, {duration}",
    "result.download": "{format} herunterladen",
    "result.script": "Skript ",
    "result.legend": "erklärte Abbildung",
    "result.facts": "So wurde vertont",
    "result.voice": "Stimme",
    "result.voices": "Stimmen",
    "result.style": "Stil",
    "result.choice": "Auswahl",
    "result.reason": "Begründung des Auto-Mode",
    "result.file": "Datei",
    "result.manualVoice": "Stimme",
    "result.manualSecondVoice": "Stimme B",
    "result.manualStyle": "Stil",
    "result.auto": "Auto-Mode",
    "result.byRules": "nach Regeln gewählt, Gemini war nicht verfügbar",
    "result.byGemini": "von Gemini gewählt",
    "result.given": "{list} vorgegeben",
    "result.manual": "manuell",
    "result.manualNote": "Stimme und Stil wurden vorgegeben.",
    "result.warning": "Hinweis zur Erstellung",
    "result.warnings": "Hinweise zur Erstellung",
    "result.table": "Tabelle",
    "result.figure": "Abbildung",
    "result.tableExplained": "Tabelle erklärt: {name}",
    "result.figureExplained": "Abbildung erklärt: {name}",
    "result.audiobookMeta": "Hörbuchfassung, {words} Wörter",
    "result.podcastMeta": "Dialog, {words} Wörter",
    "result.scriptLoading": "Skript wird geladen …",
    "result.scriptFailed": "Das Skript konnte nicht geladen werden: {message}",

    "toast.close": "Meldung schließen",
    "toast.doneAudiobook": "Hörbuch fertig",
    "toast.donePodcast": "Podcast fertig",
    "toast.doneText": "„{title}“ ist bereit zum Anhören.",
    "toast.connectionLost": "Verbindung zum Server verloren",
    "toast.serverGone": "Book2Audio läuft nicht mehr. Starte die App neu und lade die Seite.",
    "toast.retryFailed": "Erneuter Versuch nicht möglich",
    "toast.startFailed": "Start nicht möglich",
    "toast.cancelFailed": "Abbrechen nicht möglich",
    "toast.jobGone": "Auftrag nicht mehr vorhanden",
    "toast.jobGoneText": "Nach einem Neustart von Book2Audio sind frühere Aufträge gelöscht. Wähle das Buch erneut.",

    "format.minutes": "{clock} Minuten",
    "format.and": "und",
    "format.etaUnknown": "Restzeit wird berechnet …",
    "format.etaSoon": "Gleich fertig",
    "format.etaSeconds": "Noch etwa {seconds} Sekunden",
    "format.etaMinute": "Noch etwa eine Minute",
    "format.etaMinutes": "Noch etwa {minutes} Minuten",

    "error.offline": "Der Server ist nicht erreichbar. Läuft Book2Audio noch? Starte die App neu und lade die Seite.",
    "error.http": "Die Anfrage ist fehlgeschlagen (HTTP {status}).",
  },

  en: {
    "meta.description": "Turns e-books into audiobooks locally with Google Gemini.",
    "theme.label": "Colour scheme",
    "theme.system": "System",
    "theme.light": "Light",
    "theme.dark": "Dark",
    "lang.label": "Language",
    "lang.system": "Auto",

    "config.title": "New audiobook",
    "config.lede": "Upload an e-book and decide how it should sound.",
    "config.bannerTitle": "The whole book is narrated, starting at the main text.",
    "config.bannerText": "A novel gives several hours of audio; time and cost grow with its length.",
    "config.book": "Book",
    "drop.lead": "Drag an e-book here or ",
    "drop.link": "choose a file",
    "drop.hint": "PDF, EPUB or MOBI, up to {mb} MB",
    "drop.checking": "Checking “{name}” …",
    "drop.uploading": "The book is being uploaded and read.",
    "drop.release": "Release to upload",
    "file.change": "Change",
    "config.format": "Format",
    "config.formatHint": "Audiobook: one voice reads. Podcast: two voices talk about the book.",
    "mode.audiobook": "Audiobook",
    "mode.podcast": "Podcast",
    "auto.heading": "Auto mode",
    "auto.label": "Choose style and voice automatically",
    "auto.hint": "Book2Audio analyses the content and tone of the book and decides for you. You will see the reasoning in the result.",
    "auto.note": "Style and voice are chosen after the analysis. You can switch auto mode off at any time and choose yourself.",
    "style.legend": "Style",
    "style.free": "Custom style ",
    "style.freeHint": "(optional, replaces the preset)",
    "style.placeholder": "e.g. like an evening lecture at the planetarium",
    "style.tooLong": "At most {max} characters. Shorten the description by {over} characters.",
    "voice.legend": "Voice",
    "voices.legend": "Voices",
    "voices.hint": "Voice A hosts the conversation, voice B explains as the expert.",
    "voices.a": "Voice A, host",
    "voices.b": "Voice B, expert",
    "voices.differ": "Choose two different voices.",
    "voices.more": "Show all voices",
    "voices.fewer": "Show recommended voices only",
    "output.legend": "Output format",
    "output.hint": "MP3 is smaller, WAV is lossless.",
    "summary.title": "Summary",
    "summary.book": "Book",
    "summary.format": "Format",
    "summary.style": "Style",
    "summary.voice": "Voice",
    "summary.voices": "Voices",
    "summary.output": "Output",
    "summary.notChosen": "not chosen yet",
    "summary.auto": "automatic",
    "summary.ownStyle": "custom style",
    "summary.noStyle": "no style",
    "summary.noteEmpty": "Choose a book. The whole book is processed, without front matter.",
    "summary.noteProcessed": "{body} of {total} characters will be processed.",
    "summary.noteStart": " Starts at: {start} (front matter skipped).",
    "start.audiobook": "Create audiobook",
    "start.podcast": "Create podcast",

    "progress.retry": "Try again",
    "common.newBook": "New book",
    "progress.steps": "Steps",
    "progress.title": "Progress",
    "progress.total": "Overall",
    "progress.totalAria": "Overall progress",
    "progress.totalAriaHalted": "Overall progress, stopped",
    "progress.preparing": "Preparing",
    "progress.choice": "Auto mode choice",
    "progress.noteAudiobook": "Keep this window open. The audiobook appears here as soon as it is ready.",
    "progress.notePodcast": "Keep this window open. The podcast appears here as soon as it is ready.",
    "progress.cancel": "Cancel",
    "progress.statusWaiting": "waiting",
    "progress.statusRunning": "running",
    "progress.statusDone": "done",
    "progress.statusError": "error",
    "progress.podcastScript": "Dialogue script",
    "progress.voiceAuto": "Voice automatic",
    "progress.voicesAuto": "Voices automatic",
    "progress.styleAuto": "Style automatic",
    "progress.queued": "Waiting to start",
    "progress.queuedHint": "Another job is still running; this one starts right after it.",
    "progress.step": "Step {index} of {total}: {label}",
    "progress.creating": "Creating",
    "progress.waiting": "Waiting",
    "progress.halted": "Stopped",
    "progress.haltedAt": "Stopped at step {index} of {total}",
    "progress.failedTitle": "{step} failed",
    "progress.creation": "Creation",
    "progress.failedText": "Creating the audio failed.",
    "progress.cancelled": "Cancelled",
    "progress.cancelledAt": "Cancelled at step {index} of {total}",
    "progress.cancelledTitle": "Creation cancelled",
    "progress.cancelledText": "You cancelled the creation. Nothing was saved.",
    "progress.retryHint": "“Try again” restarts the creation with the same settings.",

    "player.play": "Play",
    "player.pause": "Pause",
    "player.scrub": "Position in the audio",
    "player.position": "{time} of {total}",
    "player.error": "The audio file could not be loaded.",
    "player.rate": "Playback speed {rate}×",
    "result.readyAudiobook": "Audiobook ready, {duration}",
    "result.readyPodcast": "Podcast ready, {duration}",
    "result.download": "Download {format}",
    "result.script": "Script ",
    "result.legend": "explained figure",
    "result.facts": "How it was voiced",
    "result.voice": "Voice",
    "result.voices": "Voices",
    "result.style": "Style",
    "result.choice": "Choice",
    "result.reason": "Auto mode reasoning",
    "result.file": "File",
    "result.manualVoice": "voice",
    "result.manualSecondVoice": "voice B",
    "result.manualStyle": "style",
    "result.auto": "Auto mode",
    "result.byRules": "chosen by rules, Gemini was unavailable",
    "result.byGemini": "chosen by Gemini",
    "result.given": "{list} set by you",
    "result.manual": "manual",
    "result.manualNote": "Voice and style were set by you.",
    "result.warning": "Note on the creation",
    "result.warnings": "Notes on the creation",
    "result.table": "Table",
    "result.figure": "Figure",
    "result.tableExplained": "Table explained: {name}",
    "result.figureExplained": "Figure explained: {name}",
    "result.audiobookMeta": "audiobook version, {words} words",
    "result.podcastMeta": "dialogue, {words} words",
    "result.scriptLoading": "Loading script …",
    "result.scriptFailed": "The script could not be loaded: {message}",

    "toast.close": "Close message",
    "toast.doneAudiobook": "Audiobook ready",
    "toast.donePodcast": "Podcast ready",
    "toast.doneText": "“{title}” is ready to listen to.",
    "toast.connectionLost": "Connection to the server lost",
    "toast.serverGone": "Book2Audio is no longer running. Restart the app and reload the page.",
    "toast.retryFailed": "Could not try again",
    "toast.startFailed": "Could not start",
    "toast.cancelFailed": "Could not cancel",
    "toast.jobGone": "Job no longer available",
    "toast.jobGoneText": "Earlier jobs are deleted when Book2Audio restarts. Choose the book again.",

    "format.minutes": "{clock} minutes",
    "format.and": "and",
    "format.etaUnknown": "Estimating remaining time …",
    "format.etaSoon": "Almost done",
    "format.etaSeconds": "About {seconds} seconds left",
    "format.etaMinute": "About one minute left",
    "format.etaMinutes": "About {minutes} minutes left",

    "error.offline": "The server cannot be reached. Is Book2Audio still running? Restart the app and reload the page.",
    "error.http": "The request failed (HTTP {status}).",
  },
};

// English for messages the server sends in German, by error code (German keeps the server text).
const ERRORS_EN = {
  unsupported_type: "This file type is not supported, or the content does not match the extension. Please choose a PDF, EPUB or MOBI file.",
  too_large: "The file is too large.",
  unreadable_book: "The book could not be read (no text found, protected by DRM or damaged).",
  invalid_upload: "The file could not be uploaded (it is empty or incomplete).",
  not_found: "The file or job no longer exists (Book2Audio was restarted?). Choose the book again.",
  in_use: "The file is currently used by a job.",
  not_ready: "The result is not ready yet.",
};

// English for labels the server sends with stable IDs (German uses the server text).
const LABELS_EN = {
  mode: { audiobook: "Audiobook", podcast: "Podcast" },
  step: {
    extract: "Reading",
    analyze: "Analysis",
    figures: "Figures",
    script: "Audiobook script",
    speech: "Voicing",
    export: "Export",
  },
  style: {
    "sachlich-klar": "clear and factual",
    "warm-erzählend": "warm storytelling",
    lebendig: "lively",
    dramatisch: "dramatic",
    ruhig: "calm",
    didaktisch: "instructive",
    "eigener Stil": "custom style",
  },
  styleDescription: {
    "sachlich-klar": "sober and clear, for non-fiction and textbooks",
    "warm-erzählend": "warm and engaging, for stories and biographies",
    lebendig: "lively and varied, for entertaining books",
    dramatisch: "suspenseful, for crime and adventure",
    ruhig: "soft and slow, for poetry and contemplative books",
    didaktisch: "explaining and patient, for textbooks",
  },
  role: { host: "host", expert: "expert" },
  figureCategory: {
    diagram: "diagram",
    schematic: "schematic/graphic",
    table: "table",
    photo: "photo/illustration",
    formula: "formula",
    decorative: "decorative",
  },
  voice: {
    Achernar: "soft, calm, for quiet narration",
    Achird: "friendly, warm",
    Algenib: "gravelly, grounded, for drama",
    Algieba: "smooth, relaxed, polished",
    Alnilam: "firm, direct, assertive",
    Aoede: "breezy, light, relaxed",
    Autonoe: "bright, upbeat, enthusiastic",
    Callirrhoe: "easy-going, relaxed",
    Charon: "informative, calm",
    Despina: "smooth, gentle, for learning content",
    Enceladus: "breathy, intimate, for stories",
    Erinome: "clear, precise",
    Fenrir: "excitable, energetic",
    Gacrux: "mature, authoritative",
    Iapetus: "clear, articulate",
    Kore: "firm, direct, good for non-fiction",
    Laomedeia: "upbeat, energetic",
    Leda: "youthful, lively",
    Orus: "firm, serious",
    Puck: "upbeat, cheerful",
    Pulcherrima: "forward, confident",
    Rasalgethi: "informative, measured, recommended for audiobooks",
    Sadachbia: "lively, engaged",
    Sadaltager: "knowledgeable, calm, for science",
    Schedar: "even, calm",
    Sulafat: "warm, inviting",
    Umbriel: "easy-going, relaxed",
    Vindemiatrix: "gentle, soothing",
    Zephyr: "bright, upbeat",
    Zubenelgenubi: "casual, conversational",
    "de-de-storyteller-1": "German, curious, at eye level",
    "de-de-storyteller-3": "German, professional and approachable",
    "de-de-storyteller-4": "German, mature, confident and clear",
    "de-de-storyteller-5": "German, factual, nature documentary narrator",
    "de-de-storyteller-6": "German, resonant, soothing",
    "de-de-storyteller-7": "German, thoughtful, calm",
    "de-de-podcaster-1": "German, relaxed, self-assured",
    "de-de-podcaster-2": "German, professional and approachable",
    "de-de-podcaster-3": "German, energetic, fast",
    "de-de-podcaster-4": "German, relaxed, self-assured",
  },
};

function readStoredChoice() {
  try {
    const value = window.localStorage.getItem(STORAGE_KEY);
    return LANGS.includes(value) ? value : "system";
  } catch {
    return "system";
  }
}

/** Language of the browser: German for "de*", English otherwise. */
export function browserLanguage(languages = navigator.languages ?? [navigator.language]) {
  const first = String(languages?.[0] ?? "").toLowerCase();
  return first.startsWith("de") ? "de" : "en";
}

export const choice = readStoredChoice();
export const lang = choice === "system" ? browserLanguage() : choice;
export const locale = lang === "de" ? "de-DE" : "en-US";
document.documentElement.lang = lang;

/** Translate a key; {name} placeholders are replaced from `params`. */
export function t(key, params = {}) {
  const text = MESSAGES[lang][key] ?? MESSAGES.de[key] ?? key;
  return text.replace(/\{(\w+)\}/g, (match, name) => (name in params ? String(params[name]) : match));
}

/** Label sent by the server with a stable ID: English from the table, German as sent. */
export function label(kind, id, fallback) {
  if (lang === "en") return LABELS_EN[kind]?.[id] ?? fallback ?? id;
  return fallback ?? id;
}

/** Message of a failed API call: English by error code, German as sent by the server. */
export function errorMessage(code, serverMessage) {
  if (lang === "en" && ERRORS_EN[code]) return ERRORS_EN[code];
  return serverMessage;
}

// Step details of the pipeline (German, fixed formats; see pipeline.py) → English.
const num = (german) => german.replace(/\./g, ",");
const styleEn = (name) => (name === "ohne Stil" ? null : (LABELS_EN.style[name] ?? name));
const withStyle = (name) => (styleEn(name) ? `style ${styleEn(name)}` : "no style");
const DETAILS_EN = [
  [/^([\d.]+) von ([\d.]+) Zeichen$/, (m) => `${num(m[1])} of ${num(m[2])} characters`],
  [/^Stimme und Stil werden gewählt$/, () => "Choosing voice and style"],
  [/^Stimmen und Stil werden gewählt$/, () => "Choosing voices and style"],
  [/^(.*) · Stimme (.+), Stil (.+)$/, (m) => `${m[1]} · voice ${m[2]}, ${withStyle(m[3])}`],
  [/^(.*) · Stimmen (.+) und (.+), Stil (.+)$/, (m) => `${m[1]} · voices ${m[2]} and ${m[3]}, ${withStyle(m[4])}`],
  [/^(\d+) ausgewertet, (\d+) erklärt$/, (m) => `${m[1]} analysed, ${m[2]} explained`],
  [/^keine Abbildungen$/, () => "no figures"],
  [/^(\d+) Segmente, ([\d.]+) Zeichen$/, (m) => `${m[1]} segments, ${num(m[2])} characters`],
  [/^(\d+) Runden, ([\d.]+) Zeichen$/, (m) => `${m[1]} turns, ${num(m[2])} characters`],
  [/^Teil (\d+) von (\d+)$/, (m) => `part ${m[1]} of ${m[2]}`],
  [/^(\d+) Teile$/, (m) => `${m[1]} parts`],
  [/^(.+), (\d+:\d\d) Minuten$/, (m) => `${m[1]}, ${m[2]} minutes`],
];

/** Step detail from the server: English for the known formats, otherwise as sent. */
export function translateDetail(text) {
  if (lang !== "en" || !text) return text;
  for (const [pattern, render] of DETAILS_EN) {
    const match = pattern.exec(text);
    if (match) return render(match);
  }
  return text;
}

/** Fill every [data-i18n] / [data-i18n-attr] below `root`. */
export function applyTexts(root = document, params = {}) {
  for (const element of root.querySelectorAll("[data-i18n]")) {
    element.textContent = t(element.dataset.i18n, params);
  }
  for (const element of root.querySelectorAll("[data-i18n-attr]")) {
    for (const pair of element.dataset.i18nAttr.split(";").filter(Boolean)) {
      const [attr, key] = pair.split(":");
      element.setAttribute(attr, t(key, params));
    }
  }
}

/** Language select in the app bar: storing the choice reloads the page (the job stays open). */
export function initLanguageSwitch(select = document.getElementById("lang-select")) {
  if (!select) return;
  select.value = choice;
  select.addEventListener("change", () => {
    const value = CHOICES.includes(select.value) ? select.value : "system";
    try {
      if (value === "system") window.localStorage.removeItem(STORAGE_KEY);
      else window.localStorage.setItem(STORAGE_KEY, value);
    } catch {
      // Storage unavailable: the choice cannot be kept.
    }
    window.location.reload();
  });
}
