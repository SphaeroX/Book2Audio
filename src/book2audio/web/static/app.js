// Entry module of the Book2Audio web interface (no build step, no framework).
// Screens: config → progress → result. The running job is kept in the URL (?job=<id>) and in
// the session storage, so a reload during a run resumes it.
import { api, ApiError } from "./api.js";
import { createConfigScreen } from "./config-screen.js";
import { $all } from "./dom.js";
import { formatNumber } from "./format.js";
import { applyTexts, initLanguageSwitch, t } from "./i18n.js";
import { createProgressScreen } from "./progress-screen.js";
import { createResultScreen } from "./result-screen.js";
import { initThemeSwitch } from "./theme-switch.js";
import { showToast } from "./toast.js";

const JOB_KEY = "book2audio-job";
const JOB_PARAM = "job";
const JOB_ID = /^[0-9a-f]{32}$/;

initThemeSwitch();
initLanguageSwitch();
applyTexts();
const app = document.querySelector(".app");

function showScreen(name) {
  app.dataset.view = name;
  for (const section of $all("main [data-screen]")) section.hidden = section.dataset.screen !== name;
  window.scrollTo(0, 0);
}

function storedJobId() {
  const fromUrl = new URL(window.location.href).searchParams.get(JOB_PARAM);
  let fromSession = null;
  try {
    fromSession = window.sessionStorage.getItem(JOB_KEY);
  } catch {
    // storage unavailable: only the URL is used
  }
  const id = fromUrl || fromSession;
  return id && JOB_ID.test(id) ? id : null;
}

function rememberJob(id) {
  const url = new URL(window.location.href);
  url.searchParams.set(JOB_PARAM, id);
  window.history.replaceState(null, "", url);
  try {
    window.sessionStorage.setItem(JOB_KEY, id);
  } catch {
    // storage unavailable: the URL still carries the job
  }
}

function forgetJob() {
  const url = new URL(window.location.href);
  url.searchParams.delete(JOB_PARAM);
  window.history.replaceState(null, "", url);
  try {
    window.sessionStorage.removeItem(JOB_KEY);
  } catch {
    // nothing to forget
  }
}

function retryFields(job) {
  const options = job.options;
  const fields = { upload_id: job.upload_id, mode: options.mode, output_format: options.output_format };
  if (options.auto === false) fields.auto = "false";
  for (const name of ["voice", "second_voice", "style"]) if (options[name]) fields[name] = options[name];
  return fields;
}

async function main() {
  let options;
  try {
    options = await api.options();
  } catch (error) {
    showToast({ kind: "error", title: t("toast.connectionLost"), text: error.message });
    return;
  }
  applyTexts(document, {
    max: formatNumber(options.max_source_chars),
    mb: formatNumber(options.max_upload_bytes / (1024 * 1024)),
  });

  const result = createResultScreen({ app, options });
  const progress = createProgressScreen({
    app,
    options,
    onDone(job) {
      showResult(job);
      const title = t(job.result.mode === "podcast" ? "toast.donePodcast" : "toast.doneAudiobook");
      showToast({ title, text: t("toast.doneText", { title: job.result.title }) });
    },
    async onRetry(job) {
      try {
        openJob(await api.startJob(retryFields(job)), true);
      } catch (error) {
        showToast({ kind: "error", title: t("toast.retryFailed"), text: error.message });
      }
    },
  });
  const config = createConfigScreen({ app, options, onStarted: (job) => openJob(job, true) });

  function showResult(job) {
    progress.stop();
    showScreen("result");
    result.show(job);
    result.focus();
  }

  function openJob(job, moveFocus) {
    rememberJob(job.id);
    if (job.status === "done") {
      showResult(job);
      return;
    }
    result.reset();
    showScreen("progress");
    progress.show(job);
    if (moveFocus) progress.focus();
  }

  function newBook() {
    progress.stop();
    result.reset();
    forgetJob();
    app.dataset.state = "running";
    config.reset();
    showScreen("config");
    config.focus();
  }

  document.addEventListener("click", (event) => {
    if (event.target.closest('[data-action="new-book"]')) newBook();
  });

  const id = storedJobId();
  if (!id) {
    showScreen("config");
    return;
  }
  try {
    openJob(await api.job(id), false);
  } catch (error) {
    forgetJob();
    showScreen("config");
    if (error instanceof ApiError && error.status === 404) {
      showToast({
        kind: "error",
        title: t("toast.jobGone"),
        text: t("toast.jobGoneText"),
      });
    } else {
      showToast({ kind: "error", title: t("toast.connectionLost"), text: error.message });
    }
  }
}

main();
