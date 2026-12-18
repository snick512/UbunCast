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


  // Keep the background layer independent of page content and respect reduced motion.
  const motion = matchMedia("(prefers-reduced-motion: reduce)");
  const background = document.querySelector(".studio-background");
  let scheduled = false;
  const updateParallax = () => {
    scheduled = false;
    if (!background) return;
    if (motion.matches) {
      background.style.removeProperty("--scene-shift");
      return;
    }
    const range = Math.max(1, document.documentElement.scrollHeight - innerHeight);
    const progress = Math.max(0, Math.min(1, scrollY / range));
    background.style.setProperty("--scene-shift", ((progress - 0.5) * 12).toFixed(3) + "vh");
  };
  const requestParallax = () => {
    if (!scheduled) { scheduled = true; requestAnimationFrame(updateParallax); }
  };
  addEventListener("scroll", requestParallax, {passive: true});
  addEventListener("resize", requestParallax, {passive: true});
  motion.addEventListener?.("change", requestParallax);
  requestParallax();

  // Compact, keyboard-operable mobile navigation; no-JS navigation remains visible.
  const menu = document.getElementById("menu-toggle");
  const navigation = document.getElementById("main-navigation");
  const narrow = matchMedia("(max-width: 760px)");
  if (menu && navigation) {
    root.classList.add("nav-enhanced");
    const setMenu = open => {
      menu.setAttribute("aria-expanded", String(open));
      navigation.classList.toggle("is-open", open);
    };
    menu.addEventListener("click", () => setMenu(menu.getAttribute("aria-expanded") !== "true"));
    navigation.addEventListener("click", event => {
      if (event.target.closest("a") && narrow.matches) setMenu(false);
    });
    document.addEventListener("keydown", event => {
      if (event.key === "Escape" && narrow.matches && menu.getAttribute("aria-expanded") === "true") {
        setMenu(false); menu.focus();
      }
    });
    narrow.addEventListener?.("change", () => setMenu(false));
  }

  // Illustrative faders: native range controls support pointer, touch and keyboard.
  // They update the infographic only; this static site never connects to a studio.
  const faders = [...document.querySelectorAll(".demo-fader")];
  const syncFader = fader => {
    const value = Number(fader.value);
    fader.style.setProperty("--level", value + "%");
    fader.nextElementSibling.textContent = value + "%";
    fader.setAttribute("aria-valuetext", value + " percent");
  };
  faders.forEach(fader => {
    syncFader(fader);
    fader.addEventListener("input", () => syncFader(fader));
  });
  document.getElementById("reset-faders").addEventListener("click", () => {
    faders.forEach(fader => {
      fader.value = fader.defaultValue;
      syncFader(fader);
    });
  });

  // One native modal dialog for every screenshot; retain direct image links
  // for JavaScript-disabled visitors and modified clicks.
  const dialog = document.getElementById("image-lightbox");
  if (dialog && typeof dialog.showModal === "function") {
    const links = [...document.querySelectorAll("a[data-lightbox]")];
    const image = document.getElementById("lightbox-image");
    const caption = document.getElementById("lightbox-caption");
    const position = document.getElementById("lightbox-position");
    const close = document.getElementById("lightbox-close");
    let current = 0;
    let opener = null;
    const render = index => {
      current = (index + links.length) % links.length;
      const link = links[current];
      const thumbnail = link.querySelector("img");
      image.src = link.href;
      const description = thumbnail?.alt || link.dataset.caption || link.textContent.trim();
      image.alt = description;
      caption.textContent = description;
      position.textContent = (current + 1) + " / " + links.length;
    };
    links.forEach((link, index) => {
      link.setAttribute("aria-haspopup", "dialog");
      link.addEventListener("click", event => {
        if (event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
        if (dialog.open) return;
        event.preventDefault();
        opener = link;
        render(index);
        dialog.showModal();
        root.classList.add("lightbox-open");
        close.focus({preventScroll: true});
      });
    });
    close.addEventListener("click", () => dialog.close());
    document.getElementById("lightbox-prev").addEventListener("click", () => render(current - 1));
    document.getElementById("lightbox-next").addEventListener("click", () => render(current + 1));
    dialog.addEventListener("keydown", event => {
      if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
        event.preventDefault();
        render(current + (event.key === "ArrowLeft" ? -1 : 1));
      }
    });
    // Native Escape cancellation and backdrop clicks both restore the opener's focus.
    dialog.addEventListener("click", event => {
      if (event.target !== dialog) return;
      const bounds = dialog.getBoundingClientRect();
      if (event.clientX < bounds.left || event.clientX > bounds.right || event.clientY < bounds.top || event.clientY > bounds.bottom) dialog.close();
    });
    dialog.addEventListener("close", () => {
      root.classList.remove("lightbox-open");
      if (opener) opener.focus({preventScroll: true});
      opener = null;
    });
  }
})();
