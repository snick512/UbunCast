(() => {
  "use strict";
  const root = document.documentElement;
  const $ = id => document.getElementById(id);
  const topics = [...document.querySelectorAll("article[data-topic]")];
  const topicMap = new Map(topics.map(n => [n.id, n]));
  const menu = $("topic-menu"), sidebar = $("sidebar"), search = $("search-form");
  const input = $("wiki-search"), results = $("search-results"), list = $("result-list"), toc = $("contents");
  const narrow = matchMedia("(max-width:800px)");
  const navLinks = [...sidebar.querySelectorAll("a[data-nav-topic]")];
  const theme = $("theme"), accent = $("accent");
  const colors = ["pink","green","purple","blue","red","orange"];
  const pref = name => { try { return localStorage.getItem(name); } catch (_) { return null; } };
  const save = (name,val) => { try { localStorage.setItem(name,val); } catch (_) {} };
  const setTheme = value => {
    const selected = value === "light" ? "light" : "dark";
    root.dataset.theme = selected;
    theme.value = selected;
    save("ubuncast-pages-theme", selected);
  };
  const setAccent = value => {
    const selected = colors.includes(value) ? value : "pink";
    root.dataset.accent = selected;
    accent.value = selected;
    save("ubuncast-pages-accent", selected);
  };
  setTheme(pref("ubuncast-pages-theme"));
  setAccent(pref("ubuncast-pages-accent"));
  theme.addEventListener("change", () => setTheme(theme.value));
  accent.addEventListener("change", () => setAccent(accent.value));
  $("appearance-controls").hidden = false;
  $("search-row").hidden = false;
  root.classList.add("enhanced");

  const showMenu = open => {
    menu.setAttribute("aria-expanded", String(open));
    sidebar.classList.toggle("is-open", open);
  };
  menu.addEventListener("click", () => showMenu(menu.getAttribute("aria-expanded") !== "true"));
  document.addEventListener("keydown", event => {
    if (event.key === "Escape" && narrow.matches && menu.getAttribute("aria-expanded") === "true") {
      showMenu(false); menu.focus();
    }
  });
  narrow.addEventListener?.("change", () => {
    if (narrow.matches && sidebar.contains(document.activeElement)) menu.focus();
    showMenu(false);
  });

  const setContents = article => {
    const ul = $("contents-list");
    ul.replaceChildren();
    if (!article) { toc.hidden = true; return; }
    const headings = [...article.querySelectorAll("h3[id],h4[id]")];
    toc.hidden = headings.length === 0;
    for (const heading of headings) {
      const li = document.createElement("li"), a = document.createElement("a");
      if (heading.tagName === "H4") li.className = "sub";
      a.href = "#" + heading.id;
      a.textContent = heading.textContent;
      li.append(a); ul.append(li);
    }
  };

  let current = "welcome", inSearch = false;
  const getHash = () => {
    try { return decodeURIComponent(location.hash.replace(/^#/, "")); } catch (_) { return "welcome"; }
  };
  const route = (moveFocus = false) => {
    const hash = getHash();
    if (hash === "main") return; // native skip link
    const all = hash === "all";
    const target = hash && document.getElementById(hash);
    const article = topicMap.get(hash) || target?.closest?.("article[data-topic]") || topicMap.get("welcome");
    current = all ? "all" : article.id;
    results.hidden = true; inSearch = false;
    for (const node of topics) node.hidden = !all && node !== article;
    for (const link of navLinks) {
      if (link.dataset.navTopic === current) link.setAttribute("aria-current","page");
      else link.removeAttribute("aria-current");
    }
    setContents(all ? null : article);
    document.title = all ? "All topics · UbunCast Wiki" : article.querySelector("h2").textContent + " · UbunCast Wiki";
    if (narrow.matches) showMenu(false);
    if (moveFocus) {
      const dest = all ? $("main") : target && target.closest?.("article[data-topic]") === article ? target : article;
      if (!dest.hasAttribute("tabindex")) dest.setAttribute("tabindex","-1");
      dest.focus({preventScroll:true}); dest.scrollIntoView({block:"start"});
    }
  };
  const normalize = str => str.toLowerCase().normalize("NFKD").replace(/\p{Diacritic}/gu,"").trim();
  const catalog = topics.map(article => ({
    slug:article.id,
    title:article.querySelector("h2").textContent,
    description:article.dataset.description,
    group:article.dataset.group,
    corpus:normalize(article.textContent + " " + article.dataset.keywords + " " + article.dataset.description)
  }));
  const performSearch = () => {
    const query = input.value.trim();
    if (!query) { route(true); return; }
    const words = normalize(query).split(/[\s,;]+/).filter(Boolean).slice(0,12);
    const matches = catalog.map(topic => {
      const title = normalize(topic.title + " " + topic.description);
      const found = words.every(word => topic.corpus.includes(word));
      const score = words.reduce((n,word) => n + (title.includes(word) ? 6 : 0) + (topic.corpus.includes(word) ? 1 : 0),0);
      return {topic,found,score};
    }).filter(x => x.found).sort((a,b) => b.score-a.score);
    for (const topic of topics) topic.hidden = true;
    list.replaceChildren();
    for (const {topic} of matches) {
      const li = document.createElement("li"), link = document.createElement("a"), desc = document.createElement("p");
      link.href = "#" + topic.slug; link.textContent = topic.title;
      desc.textContent = topic.description + " · " + topic.group;
      li.append(link,desc); list.append(li);
    }
    results.hidden = false; inSearch = true;
    $("result-status").textContent = matches.length
      ? matches.length + (matches.length === 1 ? " topic" : " topics") + " found for “" + query + "”."
      : "No topics found for “" + query + "”. Try a simpler term, such as microphone, captions, recording or Relay.";
    for (const link of navLinks) link.removeAttribute("aria-current");
    setContents(null);
    if (narrow.matches) showMenu(false);
    $("search-heading").focus({preventScroll:true}); results.scrollIntoView({block:"start"});
  };
  search.addEventListener("submit", event => {event.preventDefault(); performSearch();});
  $("clear-search").addEventListener("click", () => {input.value = ""; route(false); input.focus();});
  // Handle local links, including the same hash after a search, without breaking
  // native modified clicks or opening deep links in separate tabs.
  document.addEventListener("click", event => {
    const link = event.target.closest("a[href^='#']");
    if (!link || event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.altKey || event.shiftKey) return;
    const ref = link.getAttribute("href").slice(1);
    if (ref === "main" || !ref) return;
    if (ref !== "all" && !document.getElementById(ref)) return;
    event.preventDefault();
    if (location.hash !== "#" + ref) {
      history.pushState(null,"","#" + ref);
    }
    route(true);
  });
  window.addEventListener("popstate", () => route(true));
  window.addEventListener("hashchange", () => route(true));
  route(Boolean(getHash() && getHash() !== "main"));
})();
