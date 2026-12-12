// Applies a stored colour scheme before the first paint (classic script, loaded in <head>).
(function () {
  "use strict";
  try {
    var theme = window.localStorage.getItem("book2audio-theme");
    if (theme === "light" || theme === "dark") {
      document.documentElement.setAttribute("data-theme", theme);
    }
  } catch (error) {
    // Storage unavailable (e.g. privacy mode): follow the system setting.
  }
})();
