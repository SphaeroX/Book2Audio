// Screen 1: choose a book (click or drag and drop → POST /api/uploads), mode, auto mode,
// style, voice(s), output format; start (POST /api/jobs). In auto mode neither voice nor
// style is sent – the server chooses and explains the choice.
import { api, ApiError } from "./api.js";
import { $, h, icon, setText, show } from "./dom.js";
import { formatBytes, formatNumber, joinAnd } from "./format.js";
import { label, t } from "./i18n.js";
import { showToast } from "./toast.js";

export function createConfigScreen({ app, options, onStarted }) {
  const form = $("#config-form");
  const dropzone = $("#dropzone");
  const fileInput = $("#book-file");
  const dropTitle = $("#dropzone-title");
  const dropHint = $("#dropzone-hint");
  const uploadError = $("#upload-error");
  const chosen = $("#file-chosen");
  const toggle = $("#auto-toggle");
  const chips = $("#style-chips");
  const freeStyle = $("#style-free");
  const styleError = $("#style-error");
  const voiceList = $("#voice-list");
  const voiceA = $("#voice-a");
  const voiceB = $("#voice-b");
  const voiceBError = $("#voice-b-error");
  const startButton = $("#start-button");
  const note = $("#summary-note");
  const voices = options.voices;
  const voiceById = new Map(voices.map((voice) => [voice.id, voice]));
  const styleById = new Map(options.styles.map((style) => [style.id, style]));
  const dropTitleDefault = [...dropTitle.childNodes].map((node) => node.cloneNode(true));
  const dropHintDefault = [...dropHint.childNodes].map((node) => node.cloneNode(true));
  const state = { upload: null, uploading: false, starting: false };

  // --- build option lists from /api/options ----------------------------------------------
  for (const style of options.styles) {
    chips.append(
      h(
        "label",
        { class: "chip", title: label("styleDescription", style.id, style.description) },
        h("input", { type: "radio", name: "style", value: style.id }),
        h("span", { class: "chip__label" }, icon("check"), label("style", style.id, style.label)),
      ),
    );
  }
  const describe = (voice) => label("voice", voice.id, voice.description);
  // Only the recommended voices of a mode are shown until "Alle Stimmen anzeigen" is pressed;
  // a chosen voice outside the recommendation always stays visible.
  const isRecommended = (voice, forMode) => (voice.recommended ?? []).includes(forMode);
  const moreTiles = $("#voice-list-more");
  const moreSelects = $("#voices-more");
  for (const voice of voices) {
    voiceList.append(
      h(
        "label",
        { class: "voice-option", "data-voice": voice.id },
        h("input", { type: "radio", name: "voice", value: voice.id }),
        h("span", { class: "voice-option__radio" }),
        h(
          "span",
          { class: "voice-option__body" },
          h("span", { class: "voice-option__name", text: voice.name }),
          h("span", { class: "voice-option__desc", text: describe(voice) }),
        ),
      ),
    );
  }

  const expanded = (button) => button.getAttribute("aria-expanded") === "true";

  function renderVoiceChoices() {
    const allTiles = expanded(moreTiles);
    for (const label of voiceList.querySelectorAll(".voice-option")) {
      const voice = voiceById.get(label.dataset.voice);
      const checked = label.querySelector("input").checked;
      label.hidden = !(allTiles || checked || isRecommended(voice, "audiobook"));
    }
    const allOptions = expanded(moreSelects);
    for (const select of [voiceA, voiceB]) {
      const current = select.value;
      const offered = voices.filter((v) => allOptions || v.id === current || isRecommended(v, "podcast"));
      select.replaceChildren(
        ...offered.map((v) => h("option", { value: v.id, text: `${v.name}, ${describe(v)}` })),
      );
      if (current) select.value = current;
    }
  }

  /** Select a voice in a podcast select, adding its option first if it is not offered. */
  function selectVoice(select, id) {
    if (![...select.options].some((option) => option.value === id)) {
      const voice = voiceById.get(id);
      if (!voice) return;
      select.append(h("option", { value: voice.id, text: `${voice.name}, ${describe(voice)}` }));
    }
    select.value = id;
    renderVoiceChoices();
  }

  for (const button of [moreTiles, moreSelects]) {
    button.addEventListener("click", () => {
      const open = !expanded(button);
      button.setAttribute("aria-expanded", open ? "true" : "false");
      setText(button, t(open ? "voices.fewer" : "voices.more"));
      renderVoiceChoices();
    });
  }
  renderVoiceChoices();
  fileInput.accept = options.accepted_extensions.join(",");

  // --- values ---------------------------------------------------------------------------
  const mode = () => $('input[name="mode"]:checked').value;
  const auto = () => toggle.getAttribute("aria-checked") === "true";
  const outputFormat = () => $('input[name="format"]:checked').value;
  const chip = () => $('input[name="style"]:checked');
  const tile = () => $('input[name="voice"]:checked');
  const voiceName = (id) => voiceById.get(id)?.name ?? id;
  const styleText = () => freeStyle.value.trim();
  const styleTooLong = () => styleText().length > options.max_style_chars;
  const sameVoices = () => mode() === "podcast" && !auto() && voiceA.value === voiceB.value;

  /** Partner for the podcast preselection: first voice of another gender, else any other. */
  function partnerFor(id) {
    const own = voiceById.get(id);
    const pool = [...voices.filter((v) => isRecommended(v, "podcast")), ...voices];
    const other = pool.find((v) => v.id !== id && own && v.gender !== own.gender);
    return (other ?? pool.find((v) => v.id !== id))?.id ?? id;
  }

  function applyManualDefaults() {
    const defaults = options.manual_defaults;
    if (!chip()) {
      const preset = $(`input[name="style"][value="${CSS.escape(defaults.style)}"]`);
      if (preset) preset.checked = true;
    }
    if (!tile()) {
      const preset = $(`input[name="voice"][value="${CSS.escape(defaults.voice)}"]`);
      if (preset) preset.checked = true;
    }
    if (!voiceA.dataset.touched) selectVoice(voiceA, defaults.voice);
    if (!voiceB.dataset.touched) selectVoice(voiceB, partnerFor(voiceA.value));
    renderVoiceChoices();
  }

  function setAuto(on) {
    toggle.setAttribute("aria-checked", on ? "true" : "false");
    app.dataset.auto = on ? "on" : "off";
    if (!on) applyManualDefaults();
    refresh();
  }

  // --- summary and validation -----------------------------------------------------------
  function refresh() {
    app.dataset.mode = mode();
    app.dataset.auto = auto() ? "on" : "off";
    setText($("#summary-book"), state.upload ? state.upload.book.title : t("summary.notChosen"));
    setText($("#summary-format"), outputFormat().toUpperCase());
    if (auto()) {
      setText($("#summary-style"), t("summary.auto"));
      setText($("#summary-voice"), t("summary.auto"));
    } else {
      const preset = styleById.get(chip()?.value);
      setText($("#summary-style"), styleText() ? t("summary.ownStyle") : preset ? label("style", preset.id, preset.label) : t("summary.noStyle"));
      setText(
        $("#summary-voice"),
        mode() === "podcast" ? joinAnd([voiceName(voiceA.value), voiceName(voiceB.value)]) : voiceName(tile()?.value),
      );
    }

    const tooLong = styleTooLong();
    freeStyle.setAttribute("aria-invalid", tooLong ? "true" : "false");
    show(styleError, tooLong);
    if (tooLong) {
      const over = styleText().length - options.max_style_chars;
      setText($("#style-error-text"), t("style.tooLong", { max: options.max_style_chars, over }));
    }
    const same = sameVoices();
    voiceB.setAttribute("aria-invalid", same ? "true" : "false");
    show(voiceBError, same);

    const invalid = !auto() && (tooLong || same);
    startButton.disabled = !state.upload || state.uploading || state.starting || invalid;
  }

  function renderNote() {
    note.replaceChildren();
    if (!state.upload) {
      note.append(t("summary.noteEmpty", { max: formatNumber(options.max_source_chars) }));
      return;
    }
    const book = state.upload.book;
    let text = t("summary.noteProcessed", { body: formatNumber(book.body_chars), total: formatNumber(book.total_chars) });
    if (book.front_matter_skipped && book.main_text_start) {
      text += t("summary.noteStart", { start: book.main_text_start });
    }
    note.append(text);
  }

  // --- upload ---------------------------------------------------------------------------
  function setDropzoneBusy(file) {
    dropzone.classList.add("is-disabled");
    dropzone.classList.remove("is-error", "is-dragover");
    fileInput.disabled = true;
    dropTitle.replaceChildren(t("drop.checking", { name: file.name }));
    dropHint.replaceChildren(t("drop.uploading"));
  }

  function resetDropzone() {
    dropzone.classList.remove("is-disabled", "is-dragover");
    fileInput.disabled = false;
    dropTitle.replaceChildren(...dropTitleDefault.map((node) => node.cloneNode(true)));
    dropHint.replaceChildren(...dropHintDefault.map((node) => node.cloneNode(true)));
  }

  function showUploadError(message) {
    setText($("#upload-error-text"), message);
    show(uploadError, Boolean(message));
    dropzone.classList.toggle("is-error", Boolean(message));
    fileInput.setAttribute("aria-invalid", message ? "true" : "false");
  }

  function renderChosen(upload) {
    const book = upload.book;
    setText($("#file-chosen-type"), upload.format_label);
    setText($("#file-chosen-title"), book.title);
    setText($("#file-chosen-meta"), [book.author, upload.file_name, formatBytes(upload.bytes)].filter(Boolean).join(", "));
  }

  async function uploadFile(file) {
    if (!file || state.uploading) return;
    const previous = state.upload;
    state.uploading = true;
    showUploadError("");
    show(dropzone, true);
    show(chosen, false);
    setDropzoneBusy(file);
    refresh();
    try {
      const upload = await api.upload(file);
      state.upload = upload;
      if (previous && previous.upload_id !== upload.upload_id) api.deleteUpload(previous.upload_id).catch(() => {});
      renderChosen(upload);
      resetDropzone();
      show(dropzone, false);
      show(chosen, true);
      $("#change-file").focus();
    } catch (error) {
      state.upload = null;
      resetDropzone();
      showUploadError(error instanceof ApiError ? error.message : String(error));
    } finally {
      state.uploading = false;
      fileInput.value = "";
      renderNote();
      refresh();
    }
  }

  fileInput.addEventListener("change", () => uploadFile(fileInput.files[0]));
  $("#change-file").addEventListener("click", () => fileInput.click());

  const hasFiles = (event) => [...(event.dataTransfer?.types ?? [])].includes("Files");
  dropzone.addEventListener("dragenter", (event) => {
    if (!hasFiles(event) || state.uploading) return;
    event.preventDefault();
    dropzone.classList.add("is-dragover");
    dropTitle.replaceChildren(t("drop.release"));
  });
  dropzone.addEventListener("dragover", (event) => {
    if (hasFiles(event)) event.preventDefault();
  });
  dropzone.addEventListener("dragleave", (event) => {
    if (dropzone.contains(event.relatedTarget)) return;
    if (!state.uploading) resetDropzone();
  });
  dropzone.addEventListener("drop", (event) => {
    event.preventDefault();
    if (state.uploading) return;
    resetDropzone();
    uploadFile(event.dataTransfer?.files?.[0]);
  });
  // A file dropped next to the drop zone must not make the browser leave the app.
  window.addEventListener("dragover", (event) => event.preventDefault());
  window.addEventListener("drop", (event) => event.preventDefault());

  // --- other controls -------------------------------------------------------------------
  toggle.addEventListener("click", () => setAuto(!auto()));
  form.addEventListener("change", (event) => {
    if (event.target === voiceA || event.target === voiceB) event.target.dataset.touched = "1";
    if (event.target === voiceA && !voiceB.dataset.touched && voiceB.value === voiceA.value) {
      selectVoice(voiceB, partnerFor(voiceA.value));
    }
    if (event.target.name === "voice" || event.target === voiceA || event.target === voiceB) {
      renderVoiceChoices();
    }
    refresh();
  });
  freeStyle.addEventListener("input", refresh);

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (startButton.disabled) return;
    const fields = { upload_id: state.upload.upload_id, mode: mode(), output_format: outputFormat() };
    if (!auto()) {
      fields.auto = "false";
      fields.style = styleText() || chip()?.value || "";
      if (mode() === "podcast") {
        fields.voice = voiceA.value;
        fields.second_voice = voiceB.value;
      } else {
        fields.voice = tile()?.value;
      }
    }
    state.starting = true;
    refresh();
    try {
      const job = await api.startJob(fields);
      onStarted(job);
    } catch (error) {
      const message = error instanceof ApiError ? error.message : String(error);
      if (error instanceof ApiError && error.status === 404) {
        // The upload is gone (server restarted): the book has to be chosen again.
        state.upload = null;
        show(chosen, false);
        show(dropzone, true);
        renderNote();
        showUploadError(message);
      } else {
        showToast({ kind: "error", title: t("toast.startFailed"), text: message });
      }
    } finally {
      state.starting = false;
      refresh();
    }
  });

  // --- initial state --------------------------------------------------------------------
  if (options.auto?.default === false) setAuto(false);
  else setAuto(true);
  renderNote();

  return {
    focus() {
      $("#config-title").focus();
    },
    /** "Neues Buch": forget the chosen file, keep the settings. */
    reset() {
      state.upload = null;
      show(chosen, false);
      show(dropzone, true);
      resetDropzone();
      showUploadError("");
      renderNote();
      refresh();
    },
    refresh,
  };
}
