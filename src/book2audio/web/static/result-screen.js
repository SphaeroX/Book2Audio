// Screen 3: result with player, download, warnings, script (audiobook segments with
// explained figures, or the podcast conversation) and "So wurde vertont".
import { api } from "./api.js";
import { $, h, icon, setText, show } from "./dom.js";
import { countWords, formatBytes, formatMinutes, joinAnd, stripPauses } from "./format.js";
import { label, t } from "./i18n.js";
import { createPlayer } from "./player.js";

const MANUAL_KEYS = { voice: "result.manualVoice", second_voice: "result.manualSecondVoice", style: "result.manualStyle" };

export function createResultScreen({ app, options }) {
  const player = createPlayer($("#player"));
  const voiceById = new Map(options.voices.map((voice) => [voice.id, voice]));
  const categoryLabels = options.figure_category_labels ?? {};
  let token = 0;

  function audioFile(result) {
    return result.files.find((file) => file.kind === "audio");
  }

  function renderFacts(result) {
    const podcast = result.mode === "podcast";
    setText($("#fact-voice-label"), t(podcast ? "result.voices" : "result.voice"));
    if (podcast && result.speakers.length) {
      setText($("#fact-voice"), joinAnd(result.speakers.map((speaker) => speaker.voice_name)));
      setText(
        $("#fact-voice-note"),
        joinAnd(result.speakers.map((speaker) => `${speaker.name} (${label("role", speaker.role, speaker.role_label)})`)),
      );
    } else {
      setText($("#fact-voice"), result.voice_name);
      const voice = voiceById.get(result.voice);
      setText($("#fact-voice-note"), voice ? label("voice", voice.id, voice.description) : "");
    }
    setText($("#fact-style"), result.style_label ? label("style", result.style_label, result.style_label) : t("summary.noStyle"));
    setText($("#fact-style-note"), result.style ? "" : (result.style_instruction ?? ""));

    if (result.auto) {
      setText($("#fact-choice"), t("result.auto"));
      const parts = [t(result.choice_source === "rules" ? "result.byRules" : "result.byGemini")];
      const manual = (result.manual ?? []).map((name) => (MANUAL_KEYS[name] ? t(MANUAL_KEYS[name]) : name));
      if (manual.length) parts.push(t("result.given", { list: joinAnd(manual) }));
      setText($("#fact-choice-note"), parts.join(", "));
    } else {
      setText($("#fact-choice"), t("result.manual"));
      setText($("#fact-choice-note"), t("result.manualNote"));
    }
    show($("#fact-reason"), Boolean(result.auto && result.choice_reason));
    setText($("#fact-reason-text"), result.choice_reason ?? "");

    const file = audioFile(result);
    setText(
      $("#fact-file"),
      [result.output_format.toUpperCase(), formatMinutes(result.duration_s), file ? formatBytes(file.bytes) : ""]
        .filter(Boolean)
        .join(", "),
    );
  }

  function renderWarnings(warnings) {
    const box = $("#result-warnings");
    const unique = [...new Set(warnings.filter(Boolean))];
    box.replaceChildren();
    show(box, unique.length > 0);
    if (!unique.length) return;
    box.append(
      h(
        "div",
        { class: "banner banner--warning" },
        icon("alert"),
        h(
          "div",
          { class: "banner__body" },
          h("p", { class: "banner__title", text: t(unique.length === 1 ? "result.warning" : "result.warnings") }),
          ...unique.map((text) => h("p", { class: "banner__text", text })),
        ),
      ),
    );
  }

  function figureNotes(figures) {
    const notes = new Map();
    for (const note of figures?.notes ?? []) notes.set(note.block_id, note);
    return notes;
  }

  function passage(kind, note, text) {
    const table = kind === "table" || note?.block_type === "table";
    const name = note
      ? label("figureCategory", note.category, categoryLabels[note.category] ?? note.category)
      : t(table ? "result.table" : "result.figure");
    return h(
      "figure",
      { class: "passage" },
      h("figcaption", { class: "passage__label" }, icon(table ? "table" : "image"), t(table ? "result.tableExplained" : "result.figureExplained", { name })),
      h("p", { text }),
    );
  }

  function renderAudiobook(script, notes) {
    const nodes = [];
    let passages = 0;
    for (const segment of script.segments ?? []) {
      const text = stripPauses(segment.text);
      if (segment.kind === "figure" || segment.kind === "table") {
        passages += 1;
        nodes.push(passage(segment.kind, notes.get(segment.source_block_ids?.[0]), text));
      } else if (segment.kind === "transition") {
        nodes.push(h("h3", { class: "script__heading", text }));
      } else {
        nodes.push(h("p", { text }));
      }
    }
    const words = countWords((script.segments ?? []).map((segment) => segment.text));
    return { nodes, passages, meta: t("result.audiobookMeta", { words }) };
  }

  function renderPodcast(script, notes) {
    const speakers = Object.fromEntries((script.speakers ?? []).map((speaker) => [speaker.role, speaker.name]));
    const roles = options.role_labels ?? {};
    const nodes = [];
    let passages = 0;
    for (const turn of script.turns ?? []) {
      const text = stripPauses(turn.text);
      const note = (turn.source_block_ids ?? []).map((id) => notes.get(id)).find((item) => item && item.explanation);
      let body;
      if (note) {
        passages += 1;
        body = passage(note.block_type, note, text);
      } else {
        body = h("p", { text });
      }
      nodes.push(
        h(
          "div",
          { class: turn.speaker === "expert" ? "turn turn--b" : "turn" },
          h("span", { class: "turn__speaker" }, speakers[turn.speaker] ?? turn.speaker, h("small", { text: label("role", turn.speaker, roles[turn.speaker] ?? "") })),
          body,
        ),
      );
    }
    const words = countWords((script.turns ?? []).map((turn) => turn.text));
    return { nodes, passages, meta: t("result.podcastMeta", { words }) };
  }

  async function loadScript(view, current) {
    const box = $("#script");
    box.replaceChildren(h("p", { class: "script__empty", text: t("result.scriptLoading") }));
    setText($("#script-meta"), "");
    show($("#script-legend"), false);
    try {
      const data = await api.script(view.script_url);
      if (current !== token) return;
      const notes = figureNotes(data.figures);
      const rendered = data.kind === "podcast_script" ? renderPodcast(data.script, notes) : renderAudiobook(data.script, notes);
      box.replaceChildren(...rendered.nodes);
      setText($("#script-meta"), rendered.meta);
      show($("#script-legend"), rendered.passages > 0);
      renderWarnings([...(view.result.warnings ?? []), ...(data.script.warnings ?? [])]);
    } catch (error) {
      if (current !== token) return;
      box.replaceChildren(h("p", { class: "field-error" }, icon("alert"), t("result.scriptFailed", { message: error.message })));
    }
  }

  return {
    show(view) {
      token += 1;
      const result = view.result;
      app.dataset.mode = result.mode;
      app.dataset.auto = result.auto ? "on" : "off";
      setText($("#result-status-text"), t(result.mode === "podcast" ? "result.readyPodcast" : "result.readyAudiobook", { duration: formatMinutes(result.duration_s) }));
      setText($("#result-title"), result.title);
      setText($("#result-author"), result.author ?? "");
      show($("#result-author"), Boolean(result.author));
      const link = $("#download-link");
      link.href = view.download_url;
      const file = audioFile(result);
      link.setAttribute("download", ""); // file name from the server (Content-Disposition)
      setText($("#download-label"), t("result.download", { format: result.output_format.toUpperCase() }));
      setText($("#download-size"), file ? formatBytes(file.bytes) : "");
      renderFacts(result);
      renderWarnings(result.warnings ?? []);
      player.load(view.audio_url, result.duration_s);
      loadScript(view, token);
    },
    focus() {
      $("#result-title").focus();
    },
    reset() {
      token += 1;
      player.reset();
    },
  };
}
