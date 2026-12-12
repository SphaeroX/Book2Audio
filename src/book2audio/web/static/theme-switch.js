// Colour scheme switch: "system" removes data-theme, "light"/"dark" set it; choice is stored.
export const STORAGE_KEY = "book2audio-theme";
const THEMES = ["system", "light", "dark"];

function readStoredTheme() {
  try {
    const value = window.localStorage.getItem(STORAGE_KEY);
    return THEMES.includes(value) ? value : "system";
  } catch {
    return "system";
  }
}

function storeTheme(value) {
  try {
    if (value === "system") window.localStorage.removeItem(STORAGE_KEY);
    else window.localStorage.setItem(STORAGE_KEY, value);
  } catch {
    // Storage unavailable: the choice applies to this page view only.
  }
}

export function applyTheme(value, root = document.documentElement) {
  if (value === "light" || value === "dark") root.setAttribute("data-theme", value);
  else root.removeAttribute("data-theme");
}

export function initThemeSwitch(container = document) {
  const current = readStoredTheme();
  applyTheme(current);
  for (const radio of container.querySelectorAll('.theme-switch input[name="theme"]')) {
    radio.checked = radio.value === current;
    radio.addEventListener("change", () => {
      if (!radio.checked) return;
      applyTheme(radio.value);
      storeTheme(radio.value);
    });
  }
}
