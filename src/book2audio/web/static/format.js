// Formatting of numbers, durations and file sizes in the interface language.
import { locale, t } from "./i18n.js";

const numbers = new Intl.NumberFormat(locale);
const decimals = new Intl.NumberFormat(locale, { minimumFractionDigits: 1, maximumFractionDigits: 1 });

export function formatNumber(value) {
  return numbers.format(Math.round(value ?? 0));
}

/** 184.2 → "3:04" */
export function formatClock(seconds) {
  const total = Math.max(0, Math.round(Number.isFinite(seconds) ? seconds : 0));
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, "0")}`;
}

/** 184.2 → "3:04 Minuten" / "3:04 minutes" */
export function formatMinutes(seconds) {
  return t("format.minutes", { clock: formatClock(seconds) });
}

/** 1.25 → "1,25" / "1.25" */
export function formatRate(rate) {
  return rate.toLocaleString(locale, { minimumFractionDigits: 1, maximumFractionDigits: 2 });
}

/** 3040000 → "2,9 MB" */
export function formatBytes(bytes) {
  if (!Number.isFinite(bytes)) return "";
  if (bytes >= 1024 * 1024) return `${decimals.format(bytes / (1024 * 1024))} MB`;
  return `${formatNumber(Math.max(1, bytes / 1024))} KB`;
}

/** Remaining time as a short sentence. */
export function formatRemaining(seconds) {
  if (!Number.isFinite(seconds) || seconds < 0) return t("format.etaUnknown");
  if (seconds < 10) return t("format.etaSoon");
  if (seconds < 60) return t("format.etaSeconds", { seconds: Math.max(10, Math.round(seconds / 5) * 5) });
  const minutes = Math.round(seconds / 60);
  return minutes === 1 ? t("format.etaMinute") : t("format.etaMinutes", { minutes });
}

export function formatSeconds(seconds) {
  if (!Number.isFinite(seconds)) return "";
  return `${Math.max(1, Math.round(seconds))} s`;
}

/** Join names: ["A", "B"] → "A und B" / "A and B". */
export function joinAnd(parts) {
  const items = parts.filter(Boolean);
  if (items.length <= 1) return items.join("");
  return `${items.slice(0, -1).join(", ")} ${t("format.and")} ${items.at(-1)}`;
}

/** Remove spoken pause tags like <short pause> for display. */
export function stripPauses(text) {
  return (text ?? "").replace(/<(?:short|long) pause>/g, " ").replace(/\s{2,}/g, " ").trim();
}

export function countWords(texts) {
  return texts.reduce((sum, text) => sum + (stripPauses(text).match(/\S+/g) || []).length, 0);
}
