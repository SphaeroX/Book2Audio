// Toasts: success (role=status, disappears after 6 s), error (role=alert, stays until closed).
import { h, icon } from "./dom.js";
import { t } from "./i18n.js";

const SUCCESS_MS = 6000;

export function showToast({ kind = "success", title, text = "" }) {
  const region = document.getElementById("toasts");
  if (!region) return null;
  const error = kind === "error";
  const close = h("button", { class: "toast__close", type: "button", "aria-label": t("toast.close") }, icon("x"));
  const toast = h(
    "div",
    { class: `toast toast--${error ? "error" : "success"}`, role: error ? "alert" : "status" },
    icon(error ? "alert" : "check"),
    h("div", { class: "toast__body" }, h("p", { class: "toast__title", text: title }), text ? h("p", { class: "toast__text", text }) : null),
    close,
  );
  const remove = () => toast.remove();
  close.addEventListener("click", remove);
  region.append(toast);
  if (!error) window.setTimeout(remove, SUCCESS_MS);
  return toast;
}
