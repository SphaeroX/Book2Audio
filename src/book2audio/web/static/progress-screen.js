// Screen 2: progress of a job via Server-Sent Events (`status` → `progress` … → `end`),
// six steps with state, overall percentage, chosen voice/style with reason, cancel, and the
// error/cancel state with "Erneut versuchen".
import { api } from "./api.js";
import { $, h, icon, setText, show } from "./dom.js";
import { formatRemaining, formatSeconds, joinAnd } from "./format.js";
import { label, t, translateDetail } from "./i18n.js";
import { showToast } from "./toast.js";

const STATUS_KEYS = {
  waiting: "progress.statusWaiting",
  running: "progress.statusRunning",
  done: "progress.statusDone",
  error: "progress.statusError",
};
const MIN_PERCENT_FOR_ETA = 5;
const PODCAST_STEP_KEYS = { script: "progress.podcastScript" };

export function createProgressScreen({ app, options, onDone, onRetry }) {
  const list = $("#steps");
  const statusLine = $("#progress-status");
  const banner = $("#progress-banner");
  const bar = $("#progress-bar");
  const track = $(".progress__track", bar);
  const fill = $(".progress__fill", bar);
  const cancelButton = $("#cancel-button");
  const voiceById = new Map(options.voices.map((voice) => [voice.id, voice]));
  const styleById = new Map(options.styles.map((style) => [style.id, style]));
  const modeLabel = Object.fromEntries(options.modes.map((mode) => [mode.id, label("mode", mode.id, mode.label)]));
  const steps = new Map();
  let source = null;
  let job = null;
  let runStartedAt = null;
  let connectionWarned = false;

  for (const step of options.steps) {
    const title = h(
      "span",
      { class: "step__title" },
      h("span", { class: "step__label" }, label("step", step.id, step.label)),
      " ",
      h("span", { class: "visually-hidden" }),
    );
    const item = h(
      "li",
      { class: "step", "data-step": step.id, "data-status": "waiting" },
      h("span", { class: "step__icon" }),
      h("span", { class: "step__body" }, title, h("span", { class: "step__detail" })),
      h("span", { class: "step__time" }),
    );
    steps.set(step.id, item);
    list.append(item);
  }

  // The pipeline names its steps for the audiobook; a podcast gets its own wording.
  function stepLabel(id, fallback) {
    if (job?.options?.mode === "podcast" && PODCAST_STEP_KEYS[id]) return t(PODCAST_STEP_KEYS[id]);
    return label("step", id, options.steps.find((step) => step.id === id)?.label ?? fallback);
  }

  function renderWording() {
    for (const step of options.steps) setText($(".step__label", steps.get(step.id)), stepLabel(step.id, step.label));
    setText(
      $("#progress-note"),
      t(job?.options?.mode === "podcast" ? "progress.notePodcast" : "progress.noteAudiobook"),
    );
  }

  function setStep(id, status, detail, seconds) {
    const item = steps.get(id);
    if (!item) return;
    if (item.dataset.status !== status) {
      item.dataset.status = status;
      const iconBox = $(".step__icon", item);
      if (status === "done") iconBox.replaceChildren(icon("check"));
      else if (status === "error") iconBox.replaceChildren(icon("alert"));
      else if (status === "running") iconBox.replaceChildren(h("span", { class: "spinner", "aria-hidden": "true" }));
      else iconBox.replaceChildren();
    }
    setText($(".step__title .visually-hidden", item), `(${STATUS_KEYS[status] ? t(STATUS_KEYS[status]) : status})`);
    if (detail !== undefined) setText($(".step__detail", item), translateDetail(detail ?? ""));
    if (seconds !== undefined) setText($(".step__time", item), status === "done" || status === "error" ? formatSeconds(seconds) : "");
  }

  function setPercent(percent) {
    const value = Math.max(0, Math.min(100, Math.round(percent ?? 0)));
    setText($("#progress-value"), `${value} %`);
    track.setAttribute("aria-valuenow", String(value));
    fill.style.setProperty("--value", `${value}%`);
  }

  function setStatusLine(kind, text) {
    statusLine.className = `status-line${kind === "running" ? "" : " status-line--error"}`;
    statusLine.replaceChildren(
      kind === "running" ? h("span", { class: "spinner", "aria-hidden": "true" }) : icon("alert"),
      text,
    );
  }

  function voiceText(view) {
    const choice = view.voice_choice;
    if (choice) return joinAnd([choice.voice_name, choice.second_voice_name]);
    const chosen = [view.options.voice, view.options.second_voice].filter(Boolean);
    if (chosen.length) return joinAnd(chosen.map((id) => voiceById.get(id)?.name ?? id));
    return t(view.options.mode === "podcast" ? "progress.voicesAuto" : "progress.voiceAuto");
  }

  function styleText(view) {
    const choice = view.voice_choice;
    if (choice) return choice.style_label ? label("style", choice.style_label, choice.style_label) : t("summary.noStyle");
    const style = view.options.style;
    if (style) return styleById.has(style) ? label("style", style, styleById.get(style).label) : t("summary.ownStyle");
    return view.options.auto === false ? t("summary.noStyle") : t("progress.styleAuto");
  }

  function renderHead(view) {
    const book = view.book ?? {};
    setText($("#progress-title"), book.title ?? view.file_name);
    setText($("#progress-author"), book.author ?? "");
    show($("#progress-author"), Boolean(book.author));
    $("#progress-tags").replaceChildren(
      h("span", { class: "tag" }, icon("file"), view.file_name),
      h("span", { class: "tag", text: modeLabel[view.options.mode] ?? view.options.mode }),
      h("span", { class: "tag" }, icon("mic"), voiceText(view)),
      h("span", { class: "tag", text: styleText(view) }),
      h("span", { class: "tag", text: String(view.options.output_format).toUpperCase() }),
    );
    const choice = view.voice_choice;
    show($("#progress-choice"), Boolean(choice && choice.auto && choice.reason));
    if (choice) setText($("#progress-choice-text"), choice.reason);
  }

  function currentStep(view) {
    const running = view.steps.find((step) => step.status === "running" || step.status === "error");
    return running ?? null;
  }

  function updateNow(view) {
    const total = options.steps.length;
    if (view.status === "queued") {
      setText($("#progress-step"), t("progress.queued"));
      setText($("#progress-eta"), t("progress.queuedHint"));
      return;
    }
    const progress = view.progress;
    const step = currentStep(view);
    const index = step?.index ?? progress?.index ?? 1;
    const stepId = step?.id ?? progress?.step ?? options.steps[0].id;
    const stepName = stepLabel(stepId, step?.label ?? progress?.label ?? options.steps[0].label);
    setText($("#progress-step"), t("progress.step", { index, total, label: stepName }));
    setText($("#progress-eta"), eta(view.percent));
  }

  function eta(percent) {
    if (!runStartedAt || !(percent >= MIN_PERCENT_FOR_ETA)) return formatRemaining(NaN);
    const elapsed = (Date.now() - runStartedAt) / 1000;
    return formatRemaining((elapsed * (100 - percent)) / percent);
  }

  function renderStopped(view) {
    const failed = view.status === "failed";
    app.dataset.state = "error";
    bar.classList.add("is-error");
    track.setAttribute("aria-label", t("progress.totalAriaHalted"));
    banner.className = `banner ${failed ? "banner--error" : "banner--warning"} progress-banner only-error`;
    banner.setAttribute("role", failed ? "alert" : "status");
    const errorStep = view.steps.find((step) => step.status === "error");
    const index = errorStep?.index ?? view.progress?.index;
    if (failed) {
      const failedStep = errorStep ? stepLabel(errorStep.id, view.error?.step_label) : (view.error?.step_label ?? t("progress.creation"));
      setStatusLine("error", t("progress.halted"));
      setText($("#progress-banner-title"), t("progress.failedTitle", { step: failedStep }));
      setText($("#progress-banner-text"), view.error?.message ?? t("progress.failedText"));
      setText($("#progress-step"), index ? t("progress.haltedAt", { index, total: options.steps.length }) : t("progress.halted"));
    } else {
      setStatusLine("error", t("progress.cancelled"));
      setText($("#progress-banner-title"), t("progress.cancelledTitle"));
      setText($("#progress-banner-text"), t("progress.cancelledText"));
      setText($("#progress-step"), index ? t("progress.cancelledAt", { index, total: options.steps.length }) : t("progress.cancelled"));
      for (const step of view.steps) if (step.status === "running") setStep(step.id, "waiting", step.detail, null);
    }
    setText($("#progress-eta"), t("progress.retryHint"));
  }

  function applyView(view) {
    job = view;
    renderWording();
    renderHead(view);
    for (const step of view.steps) setStep(step.id, step.status, step.detail, step.seconds);
    setPercent(view.percent);
    if (view.status === "running" && view.started_at && view.elapsed_s !== null && view.elapsed_s !== undefined) {
      runStartedAt = Date.now() - view.elapsed_s * 1000;
    }
    if (view.status === "failed" || view.status === "cancelled") {
      renderStopped(view);
      return;
    }
    app.dataset.state = "running";
    bar.classList.remove("is-error");
    track.setAttribute("aria-label", t("progress.totalAria"));
    setStatusLine("running", t(view.status === "queued" ? "progress.waiting" : "progress.creating"));
    cancelButton.disabled = Boolean(view.cancel_requested);
    updateNow(view);
  }

  function applyProgress(event) {
    if (!job) return;
    for (const step of options.steps) {
      const item = steps.get(step.id);
      const index = options.steps.indexOf(step) + 1;
      if (index < event.index && item.dataset.status !== "done") setStep(step.id, "done", undefined, undefined);
    }
    setStep(event.step, event.status, event.detail ?? "", undefined);
    setPercent(event.percent);
    setText($("#progress-step"), t("progress.step", { index: event.index, total: event.total, label: stepLabel(event.step, event.label) }));
    setText($("#progress-eta"), eta(event.percent));
  }

  function close() {
    if (source) source.close();
    source = null;
  }

  async function onStreamError(current) {
    if (current !== source) return;
    try {
      if (current.readyState === EventSource.CLOSED) {
        close();
        finish(await api.job(job.id));
        return;
      }
      await api.health();
    } catch (error) {
      if (connectionWarned) return;
      connectionWarned = true;
      showToast({
        kind: "error",
        title: t("toast.connectionLost"),
        text: error?.status === 404 ? error.message : t("toast.serverGone"),
      });
    }
  }

  function connect(view) {
    close();
    connectionWarned = false;
    const current = new EventSource(view.events_url);
    source = current;
    current.addEventListener("status", (event) => applyView(JSON.parse(event.data)));
    current.addEventListener("progress", (event) => applyProgress(JSON.parse(event.data)));
    current.addEventListener("end", (event) => {
      close();
      finish(JSON.parse(event.data));
    });
    current.addEventListener("error", () => onStreamError(current));
  }

  function finish(view) {
    applyView(view);
    if (view.status === "done") onDone(view);
  }

  cancelButton.addEventListener("click", async () => {
    if (!job) return;
    cancelButton.disabled = true;
    try {
      await api.cancelJob(job.id);
    } catch (error) {
      cancelButton.disabled = false;
      showToast({ kind: "error", title: t("toast.cancelFailed"), text: error.message });
    }
  });
  $("#retry-button").addEventListener("click", () => job && onRetry(job));

  return {
    /** Show a job (view from the API) and follow it until its end. */
    show(view) {
      runStartedAt = null;
      for (const step of options.steps) setStep(step.id, "waiting", "", null);
      applyView(view);
      if (view.status === "queued" || view.status === "running") connect(view);
    },
    focus() {
      $("#progress-title").focus();
    },
    stop: close,
  };
}
