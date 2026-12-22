const menu = document.querySelector("#menu");
const toggle = document.querySelector("#toggle");
function showMenu(open) {
  toggle.setAttribute("aria-expanded", String(open));
  menu.classList.toggle("show", open);
}
toggle.onclick = () => showMenu(!menu.classList.contains("show"));
menu.onclick = () => showMenu(false);
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && menu.classList.contains("show")) {
    showMenu(false);
    toggle.focus();
  }
});

// On the home page, Overview and the logo scroll back to the top.
if (document.body.classList.contains("home")) {
  const home = [menu.querySelector("a"), ...document.querySelectorAll(".brand")];
  for (const link of home) {
    link.addEventListener("click", (event) => {
      if (event.ctrlKey || event.metaKey || event.shiftKey) return;
      event.preventDefault();
      history.replaceState(null, "", location.pathname);
      scrollTo({ top: 0 });
    });
  }
}

const diagram = document.querySelector(".diagram");
if (diagram) {
  const buttons = [...document.querySelectorAll(".step button")];
  const iris = diagram.querySelector(".iris");
  function select(index, replay = false) {
    buttons.forEach((button, i) => {
      button.parentElement.classList.toggle("active", index === i);
      button.setAttribute("aria-pressed", String(index === i));
    });
    if (index < 0) {
      diagram.classList.remove("open");
      delete diagram.dataset.stage;
      diagram.querySelector("output").textContent = "";
      diagram.querySelector("b").textContent = "";
      return;
    }
    diagram.dataset.stage = index;
    diagram.querySelector("b").textContent = "0" + (index + 1) + " / 04";
    const open = index !== 3;
    if (replay && (index === 0 || index === 3)) {
      // Finish the reset before paint so only the requested direction plays.
      diagram.classList.toggle("open", !open);
      for (const transition of iris.getAnimations({ subtree: true })) {
        transition.finish();
      }
    }
    diagram.classList.toggle("open", open);
    if (replay && (index === 1 || index === 2)) {
      for (const animation of diagram.getAnimations({ subtree: true })) {
        if (
          animation.animationName === "packet" ||
          animation.animationName === "reject"
        ) {
          animation.currentTime = 0;
        }
      }
    }
    diagram.querySelector("output").textContent = buttons[index].dataset.status;
  }
  buttons.forEach((button, index) => {
    button.onclick = () => {
      select(index, true);
      if (window.innerWidth <= 800) {
        diagram.scrollIntoView({ block: "nearest" });
      }
    };
  });
  let lastStep = -1;
  function update() {
    const { top, height } = diagram.getBoundingClientRect();
    const visibleFromTop = window.innerHeight - top;
    // Separate thresholds keep small scroll reversals from restarting the iris.
    if (visibleFromTop < height * 0.3) {
      if (diagram.dataset.stage !== undefined) select(-1);
      lastStep = -1;
    } else if (window.innerWidth > 800) {
      const focus = Math.max(180, window.innerHeight * 0.54);
      const index = buttons.findLastIndex(
        (button) => button.getBoundingClientRect().top <= focus,
      );
      if (index >= 0 && index !== lastStep) select(index);
      lastStep = index;
    }
    if (visibleFromTop >= height * 0.4 && diagram.dataset.stage === undefined) {
      select(0);
    }
  }
  window.addEventListener("scroll", update, { passive: true });
  window.addEventListener("resize", update);
  update();
}

for (const group of document.querySelectorAll(".choices")) {
  const options = group.querySelectorAll(".switch button");
  const panels = group.querySelectorAll(".choice");
  options.forEach((button, index) => {
    button.addEventListener("click", () => {
      options.forEach((option, i) => {
        option.setAttribute("aria-pressed", String(i === index));
        panels[i].hidden = i !== index;
      });
    });
  });
}

if (navigator.clipboard) {
  for (const block of document.querySelectorAll("pre:has(code)")) {
    const button = document.createElement("button");
    button.className = "copy";
    button.textContent = "Copy";
    block.before(button);
    button.onclick = async () => {
      try {
        await navigator.clipboard.writeText(
          (block.dataset.full ?? block.textContent).trimEnd(),
        );
        button.textContent = "Copied";
      } catch {
        button.textContent = "Copy failed";
      }
      setTimeout(() => (button.textContent = "Copy"), 1800);
    };
  }
}

const search = document.querySelector("#find");
if (search) {
  const modal = document.querySelector("dialog");
  const input = modal.querySelector("input");
  const results = document.querySelector("#results");
  function showResults() {
    const query = input.value.toLowerCase().trim();
    const terms = query.split(/\s+/);
    const matches = [];
    for (const [url, title, words] of window.guideIndex) {
      if (!query && url.includes("#")) continue;
      const text = (title + " " + words).toLowerCase();
      if (!terms.every((term) => text.includes(term))) continue;
      const score = title.toLowerCase().includes(query)
        ? 2
        : text.includes(query)
          ? 1
          : 0;
      matches.push({ url, title, words, score });
    }
    results.replaceChildren();
    results.scrollTop = 0;
    matches.sort((a, b) => b.score - a.score);
    for (const { url, title, words } of matches.slice(0, 35)) {
      const row = document.createElement("a");
      row.href =
        location.protocol === "file:"
          ? new URL(
              "./" + url.slice(1).replace(/\/(?=#|$)/, "/index.html"),
              document.querySelector('script[src*="search-index.js"]').src,
            )
          : url;
      row.textContent = title;
      const snippet = document.createElement("p");
      const start = Math.max(0, words.toLowerCase().indexOf(terms[0]) - 42);
      snippet.textContent =
        words.slice(start, start + 140) +
        (words.length > start + 140 ? "…" : "");
      row.append(snippet);
      row.onclick = () => modal.close();
      results.append(row);
    }
    if (!matches.length)
      results.textContent =
        "No matching guides. Try a provider or component name.";
  }
  search.onclick = () => {
    modal.showModal();
    input.focus();
    input.select();
    showResults();
  };
  input.oninput = showResults;
  input.onkeydown = (event) => {
    if (event.key === "Enter") {
      event.preventDefault();
      results.querySelector("a")?.click();
    }
  };
  document.addEventListener("keydown", (event) => {
    if (event.key === "/" && !modal.open && !event.ctrlKey && !event.metaKey) {
      event.preventDefault();
      search.click();
    }
  });
}

const browse = document.querySelector("#browse");
if (browse) {
  browse.onclick = () => {
    const expanded = browse.getAttribute("aria-expanded") === "true";
    browse.setAttribute("aria-expanded", String(!expanded));
    browse.textContent =
      browse.textContent.slice(0, -1) + (expanded ? "＋" : "−");
  };
}

// Each request sequence plays once on entry. Selecting a step pauses playback.
const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");
for (const trace of document.querySelectorAll(".trace")) {
  const steps = [...trace.querySelectorAll(".timeline button")];
  const stations = trace.querySelectorAll(".station");
  const captions = trace.querySelectorAll(".caption");
  const track = trace.querySelector(".track");
  const wires = track.querySelectorAll(".wire");
  const play = trace.querySelector(".play");
  let index = 0;
  let timer;
  let started = false;

  function display(position) {
    index = position;
    const { from, to, status } = steps[index].dataset;
    steps.forEach((step, i) => {
      step.setAttribute("aria-pressed", String(i === index));
      captions[i].hidden = i !== index;
    });
    stations.forEach((node, i) => {
      node.classList.toggle(
        "lit",
        i >= Math.min(from, to) && i <= Math.max(from, to),
      );
      node.classList.toggle("target", i === Number(to));
    });
    track.dataset.status = status;
    track.classList.toggle("checking", from === to);
    track.classList.toggle("reverse", from > to);
    wires.forEach((wire, i) => {
      wire.classList.toggle(
        "lit",
        i >= Math.min(from, to) && i < Math.max(from, to),
      );
      wire.classList.toggle(
        "second",
        Math.abs(to - from) === 2 && i !== (from > to ? 1 : 0),
      );
    });
    for (const animation of track.getAnimations({ subtree: true }))
      animation.currentTime = 0;
  }

  function pause(freeze = true) {
    trace.classList.toggle("paused", freeze && started);
    clearInterval(timer);
    timer = null;
    play.textContent = index === steps.length - 1 ? "↻ Replay" : "▶ Play";
  }
  function run() {
    const firstRun = !started;
    started = true;
    trace.classList.remove("paused");
    if (firstRun || index === steps.length - 1) display(0);
    play.textContent = "Ⅱ Pause";
    timer = setInterval(() => {
      display(index + 1);
      if (index === steps.length - 1) pause(false);
    }, 6500);
  }
  steps.forEach(
    (button, i) =>
      (button.onclick = () => {
        started = true;
        display(i);
        pause(false);
      }),
  );
  play.onclick = () => (timer ? pause() : run());
  display(0);
  new IntersectionObserver(
    ([entry]) => {
      trace.classList.toggle("in-view", entry.isIntersecting);
      if (!entry.isIntersecting) pause();
      else if (
        !started &&
        entry.intersectionRatio >= 0.55 &&
        !reducedMotion.matches
      )
        run();
    },
    { threshold: [0, 0.55] },
  ).observe(trace);
}

// Motion. Everything below is skipped when the visitor prefers less of it.
const bar = document.querySelector("header");
const markScroll = () => bar.classList.toggle("scrolled", scrollY > 8);
window.addEventListener("scroll", markScroll, { passive: true });
markScroll();

for (const card of document.querySelectorAll(".cards a")) {
  card.addEventListener("pointermove", (event) => {
    const box = card.getBoundingClientRect();
    card.style.setProperty("--mx", event.clientX - box.left + "px");
    card.style.setProperty("--my", event.clientY - box.top + "px");
  });
}

if (!reducedMotion.matches) {
  // Fade sections up as they enter, staggering siblings.
  const order = new Map();
  const watcher = new IntersectionObserver(
    (entries) => {
      for (const { target, isIntersecting } of entries) {
        if (!isIntersecting) continue;
        watcher.unobserve(target);
        target.classList.add("in");
        const delay = parseFloat(target.style.getPropertyValue("--d")) || 0;
        // Drop the classes afterwards so hover transitions return to normal.
        setTimeout(
          () => {
            target.classList.remove("rv", "in");
            target.style.removeProperty("--d");
          },
          900 + delay * 1000,
        );
      }
    },
    { threshold: 0.1, rootMargin: "0px 0px -5% 0px" },
  );
  const targets = document.querySelectorAll(
    "main section .label, main section h2, .section > p, .more, .step, " +
      ".directory > div > p, .directory > div > a, .directory-list a, " +
      ".cards a, .rows > div, .choices, .trace, .terminal, .diagram, " +
      ".pair, .access, .trio, .joins, .partner .split > div > p, .ticks, .explainer .plate, .explainer dl > div, .operations details, .about-story p, .chapter .wrap > p, " +
      ".chapter .wrap > a, .foot > div, .family",
  );
  for (const target of targets) {
    if (target.closest(".choice, .subhero, #overview")) continue;
    const position = order.get(target.parentElement) ?? 0;
    order.set(target.parentElement, position + 1);
    target.style.setProperty("--d", Math.min(position, 6) * 0.07 + "s");
    target.classList.add("rv");
    watcher.observe(target);
  }

  // Type the quick start once it scrolls into view.
  const demo = document.querySelector(".start .terminal");
  if (demo) {
    const block = demo.querySelector("pre");
    const code = block.querySelector("code");
    const text = code.textContent;
    block.dataset.full = text;
    block.style.minHeight = block.offsetHeight + "px";
    code.textContent = "";
    demo.classList.add("typing");
    const typist = new IntersectionObserver(
      ([entry]) => {
        if (!entry.isIntersecting) return;
        typist.disconnect();
        let length = 0;
        const timer = setInterval(() => {
          code.textContent = text.slice(0, ++length);
          if (length < text.length) return;
          clearInterval(timer);
          demo.classList.replace("typing", "typed");
        }, 34);
      },
      { threshold: 0.6 },
    );
    typist.observe(demo);
  }
}

// Highlight the current heading in the guide outline.
const rail = document.querySelector(".rail");
if (rail) {
  const headings = [...document.querySelectorAll("article :is(h2, h3)[id]")];
  const spy = () => {
    const current = headings.findLast(
      (heading) => heading.getBoundingClientRect().top <= 150,
    );
    for (const link of rail.querySelectorAll("a")) {
      link.classList.toggle(
        "here",
        Boolean(current) && link.getAttribute("href") === "#" + current.id,
      );
    }
  };
  window.addEventListener("scroll", spy, { passive: true });
  spy();
}
