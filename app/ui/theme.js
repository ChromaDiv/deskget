// Runs before the first paint, so the window opens in the theme and view it was left in.
try {
  var t = localStorage.getItem("deskget-theme");
  if (t === "light" || t === "dark") document.documentElement.dataset.theme = t;
  else if (matchMedia("(prefers-color-scheme: light)").matches) document.documentElement.dataset.theme = "light";
  var v = localStorage.getItem("deskget-view");
  document.documentElement.dataset.view = v === "full" ? "full" : "simple";
} catch (e) { document.documentElement.dataset.view = "simple"; }
