// Audio player of the result screen: play/pause, waveform from the decoded audio file
// (heard part follows in the accent colour), jump by click or keyboard (arrows ±5 s), speed.
import { h } from "./dom.js";
import { formatClock, formatRate } from "./format.js";
import { t } from "./i18n.js";

const STEP_S = 5;
const BAR_PX = 5; // about one bar per 5 px of track width (design)
const MIN_BARS = 24;
const MIN_HEIGHT = 0.12;
const ENVELOPE_POINTS = 1200;
const RATES = [1, 1.25, 1.5, 0.75];

export function createPlayer(root) {
  const audio = root.querySelector("audio");
  const play = root.querySelector(".player__play");
  const track = root.querySelector(".player__track");
  const waveform = root.querySelector(".waveform");
  const scrub = root.querySelector(".player__scrub");
  const clock = root.querySelector(".player__clock");
  const error = root.querySelector(".player__error");
  const rate = root.querySelector(".player__rate");
  let envelope = null; // peak per slice of the file, 0..1
  let duration = 0;
  let loadToken = 0;

  function setRate(value) {
    rate.textContent = `${formatRate(value)}×`;
    rate.setAttribute("aria-label", t("player.rate", { rate: formatRate(value) }));
  }

  function setPlaying(playing) {
    play.querySelector("use").setAttribute("href", playing ? "#i-pause" : "#i-play");
    play.setAttribute("aria-label", t(playing ? "player.pause" : "player.play"));
  }

  function update() {
    const time = Math.min(audio.currentTime || 0, duration || 0);
    const fraction = duration > 0 ? time / duration : 0;
    track.style.setProperty("--progress", `${fraction * 100}%`);
    scrub.value = String(time);
    scrub.setAttribute("aria-valuetext", t("player.position", { time: formatClock(time), total: formatClock(duration) }));
    clock.textContent = `${formatClock(time)} / ${formatClock(duration)}`;
    const bars = waveform.children;
    for (let i = 0; i < bars.length; i += 1) {
      bars[i].classList.toggle("is-played", (i + 0.5) / bars.length <= fraction);
    }
  }

  function heights(count) {
    if (!envelope) return Array.from({ length: count }, () => 0.5);
    const out = [];
    for (let i = 0; i < count; i += 1) {
      const from = Math.floor((i / count) * envelope.length);
      const to = Math.max(from + 1, Math.floor(((i + 1) / count) * envelope.length));
      let peak = 0;
      for (let j = from; j < to; j += 1) peak = Math.max(peak, envelope[j]);
      out.push(Math.max(MIN_HEIGHT, peak));
    }
    return out;
  }

  function draw() {
    const width = waveform.clientWidth;
    if (!width) return;
    const count = Math.max(MIN_BARS, Math.floor(width / BAR_PX));
    const bars = heights(count).map((value) => {
      const bar = h("span", { class: "waveform__bar" });
      bar.style.setProperty("--h", value.toFixed(3));
      return bar;
    });
    waveform.replaceChildren(...bars);
    update();
  }

  async function decode(url, token) {
    try {
      const response = await fetch(url);
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const buffer = await response.arrayBuffer();
      const context = new OfflineAudioContext(1, 1, 44100);
      const decoded = await context.decodeAudioData(buffer);
      if (token !== loadToken) return;
      const data = decoded.getChannelData(0);
      const slice = Math.max(1, Math.floor(data.length / ENVELOPE_POINTS));
      const peaks = [];
      let max = 0;
      for (let start = 0; start < data.length; start += slice) {
        let peak = 0;
        const end = Math.min(data.length, start + slice);
        for (let i = start; i < end; i += 1) peak = Math.max(peak, Math.abs(data[i]));
        peaks.push(peak);
        max = Math.max(max, peak);
      }
      envelope = peaks.map((peak) => (max > 0 ? peak / max : 0));
      if (!duration) setDuration(decoded.duration);
      waveform.dataset.source = "audio";
    } catch {
      if (token !== loadToken) return;
      waveform.dataset.source = "fallback"; // plain bars: the player still works
    }
    draw();
  }

  function setDuration(value) {
    if (!Number.isFinite(value) || value <= 0) return;
    duration = value;
    scrub.max = String(value);
    update();
  }

  function seek(time) {
    if (!duration) return;
    audio.currentTime = Math.max(0, Math.min(duration, time));
    update();
  }

  function setError(failed) {
    root.classList.toggle("is-error", failed);
    track.classList.toggle("is-disabled", failed);
    play.disabled = failed;
    scrub.disabled = failed;
    rate.disabled = failed;
    clock.hidden = failed;
    error.hidden = !failed;
  }

  play.addEventListener("click", () => {
    if (audio.paused) audio.play().catch(() => setPlaying(false));
    else audio.pause();
  });
  audio.addEventListener("play", () => setPlaying(true));
  audio.addEventListener("pause", () => setPlaying(false));
  audio.addEventListener("ended", () => setPlaying(false));
  audio.addEventListener("timeupdate", update);
  audio.addEventListener("seeked", update);
  audio.addEventListener("loadedmetadata", () => setDuration(audio.duration));
  audio.addEventListener("error", () => {
    if (audio.getAttribute("src")) setError(true);
  });
  scrub.addEventListener("input", () => seek(Number(scrub.value)));
  scrub.addEventListener("keydown", (event) => {
    if (event.key !== "ArrowRight" && event.key !== "ArrowLeft") return;
    event.preventDefault();
    seek((audio.currentTime || 0) + (event.key === "ArrowRight" ? STEP_S : -STEP_S));
  });
  rate.addEventListener("click", () => {
    const next = RATES[(RATES.indexOf(audio.playbackRate) + 1) % RATES.length] ?? 1;
    audio.playbackRate = next;
    setRate(next);
  });
  new ResizeObserver(() => draw()).observe(waveform);

  return {
    /** Load an audio URL; `durationHint` (seconds, from result.json) until metadata arrive. */
    load(url, durationHint) {
      loadToken += 1;
      envelope = null;
      duration = 0;
      waveform.dataset.source = "pending";
      setError(false);
      audio.pause();
      audio.playbackRate = 1;
      setRate(1);
      audio.src = url;
      setDuration(durationHint);
      draw();
      decode(url, loadToken);
    },
    reset() {
      loadToken += 1;
      audio.pause();
      audio.removeAttribute("src");
      audio.load();
      envelope = null;
      duration = 0;
      setError(false);
      setPlaying(false);
      waveform.replaceChildren();
    },
  };
}
