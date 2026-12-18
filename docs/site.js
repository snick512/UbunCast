(() => {
  "use strict";
  const root = document.documentElement;
  const themeToggle = document.getElementById("theme-toggle");
  const themeMeta = document.querySelector('meta[name="theme-color"]');
  const colors = ["pink", "green", "purple", "blue", "red", "orange"];
  const swatches = [...document.querySelectorAll("[data-color]")];
  const read = key => { try { return localStorage.getItem(key); } catch { return null; } };
  const write = (key, value) => { try { localStorage.setItem(key, value); } catch { /* private storage unavailable */ } };
  const setTheme = theme => {
    root.dataset.theme = theme === "light" ? "light" : "dark";
    const light = root.dataset.theme === "light";
    themeToggle.textContent = light ? "Dark mode" : "Light mode";
    themeToggle.setAttribute("aria-pressed", String(light));
    themeMeta.setAttribute("content", light ? "#f3f4f9" : "#000000");
    write("ubuncast-pages-theme", root.dataset.theme);
  };
  const setAccent = color => {
    root.dataset.accent = colors.includes(color) ? color : "pink";
    swatches.forEach(button => button.setAttribute("aria-pressed", String(button.dataset.color === root.dataset.accent)));
    write("ubuncast-pages-accent", root.dataset.accent);
  };
  setTheme(read("ubuncast-pages-theme"));
  setAccent(read("ubuncast-pages-accent"));
  themeToggle.addEventListener("click", () => setTheme(root.dataset.theme === "dark" ? "light" : "dark"));
  swatches.forEach(button => button.addEventListener("click", () => setAccent(button.dataset.color)));
  const copy = document.getElementById("copy-install");
  const status = document.getElementById("copy-status");
  copy.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(document.getElementById("install-code").textContent);
      copy.textContent = "Copied!";
      status.textContent = "Installation commands copied.";
    } catch {
      copy.textContent = "Select & copy";
      status.textContent = "Clipboard unavailable. Select the installation commands to copy manually.";
      const range = document.createRange();
      range.selectNodeContents(document.getElementById("install-code"));
      const selection = window.getSelection();
      if (selection) { selection.removeAllRanges(); selection.addRange(range); }
    }
  });
})();
