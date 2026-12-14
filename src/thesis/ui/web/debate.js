function company(v) {
  const c = v.company;
  return el("header", "company",
    el("div", "", el("h1", "", c.name),
      el("div", "label", [c.exchange && c.ticker ? `${c.exchange}: ${c.ticker}` : c.ticker, c.industry].filter(Boolean).join(", "))),
    el("div", "figures", v.figures.map((f) => el("div", "figure",
      el("div", "label", `${f.label}, ${f.period}`),
      el("div", "value mono", f.value),
      f.recent ? el("div", "label", `${f.recent_label} `, el("span", "mono", f.recent)) : null))));
}

function trace(t) {
  // while a run is live, `step` says how far along it is
  const node = (name, did, at) => {
    const state = t.step === undefined || t.step > at ? "" : t.step === at && t.running ? " now" : " todo";
    return el("div", `node${state}`, el("div", "name", name), el("div", "did", state === " todo" ? "Waiting" : did));
  };
  const fork = (d) => svg("svg", { class: "fork", viewBox: "0 0 40 72", preserveAspectRatio: "none", "aria-hidden": "true" },
    ...d.map((x) => svg("path", { d: x })));
  const root = el("section", "trace",
    node("Evidence", t.facts ? `${t.facts} figures, ${count(t.passages, "passage")}` : "Reading", 0),
    fork(["M0 36H20V17H40", "M20 36V55H40"]),
    el("div", "pair", node("Bear", t.bear ? count(t.bear, "claim") : "Writing", 2), node("Bull", t.bull ? count(t.bull, "claim") : "Writing", 1)),
    fork(["M0 17H20V36H40", "M0 55H20V36"]),
    node("Code checks", t.total ? `${t.passed} of ${t.total} passed` : "Checking", 3),
    el("div", "wire"),
    node("Referee", `${t.audited} judged blind`, 4),
    el("div", "wire"),
    node("Verdict", t.step === 5 ? "Writing" : "Calculated", 5));
  root.setAttribute("aria-label", "How this report was made");
  return root;
}

function ruler(v) {
  const wrap = el("div", "");
  const bar = el("div", "ruler");
  const at = (x) => ((x + 1) / 2) * 100;
  const ticks = el("div", "ticks");
  const N = 80;
  for (let i = 0; i <= N; i += 1) {
    const x = (i / N) * 2 - 1;
    const between = v.gap !== null && x >= Math.min(0, v.gap) && x <= Math.max(0, v.gap);
    ticks.append(el("i", i === N / 2 ? "zero" : between ? "on" : ""));
  }
  const band = el("div", "band");
  band.style.left = `${at(-v.band)}%`; band.style.width = `${v.band * 100}%`;
  bar.append(ticks, band);
  if (v.gap !== null) {
    const needle = el("div", "needle");
    needle.style.left = `${at(v.gap)}%`;
    bar.append(needle);
  }
  bar.setAttribute("role", "img");
  bar.setAttribute("aria-label", v.gap === null ? "No comparison possible"
    : `Bear ${v.bear}, Bull ${v.bull}. Difference ${v.gap} on a scale from -1, all Bear, to 1, all Bull.`);
  const scale = el("div", "scale");
  const put = (x, text, move) => {
    const s = el("span", "", text);
    s.style.left = `${at(x)}%`; s.style.transform = `translateX(${move})`;
    scale.append(s);
  };
  put(-1, "All Bear", "0"); put(0, "Mixed", "-50%"); put(1, "All Bull", "-100%");
  wrap.append(bar, scale);
  return wrap;
}

function verdict(v) {
  const side = (name, n) => el("div", "", el("div", "label", name), el("div", "value", n.toFixed(2)));
  return el("section", "verdict glass",
    el("h2", "", v.headline),
    el("div", "scores", side("Bear", v.bear), side("Bull", v.bull)),
    ruler(v),
    el("details", "more", el("summary", "", "Confidence not yet measured"),
      el("p", "", [...v.notes, "Ratings can shift between runs, and how much has not been measured yet."].join(" ")),
      el("p", "", "Each side scores 0 to 1 for how well its claims held up against the filings. "
        + `A gap under ${v.band} counts as mixed. This is not a view on the share price.`)));
}

const sentence = (x) => x[0].toUpperCase() + x.slice(1);
const part = (title, text, cls) => (text ? [el("h4", "", title), el("p", cls || "", text)] : null);

function ruling(c) {
  const failed = c.status === "failed_checks";
  const box = (title, items) => (items.length ? el("div", "note", el("span", "label", title), items.map((x) => el("p", "", x))) : null);
  return [
    // code findings first: they are more reliable than the model's explanation
    box("Failed a code check", c.failures),
    box("Found by code", c.notes),
    part(c.reason && !failed ? "Referee's explanation" : "What this means", failed || !c.reason ? c.meaning : c.reason, "lead"),
    c.materiality ? [el("h4", "", "Importance to the company"),
      el("p", "", sentence(c.materiality) + (c.scale.length ? "" : ", in the Referee's opinion")),
      c.scale.map((x) => el("p", "soft", x))] : null,
  ];
}
function argument(c) {
  return [
    el("p", "lead", c.statement),
    part("What it concludes", c.implication), part("Its own counterpoint", c.counterpoint),
    part("What would prove it wrong", c.disproof), part("Type of claim", c.kind),
    c.repaired ? part("Corrected once", "Code rejected the first draft, and the agent fixed it.") : null,
  ];
}
function evidence(c) {
  return [
    c.facts.map((f) => el("div", "fact", el("span", "", f.label), el("span", "num", f.value),
      el("span", "meta", `${f.period}, `, link(f.url, f.calculated ? `calculated from ${f.form}` : f.form), f.note ? `. ${f.note}` : ""))),
    c.passages.map((p) => {
      const d = el("details", "passage", el("summary", "", `${p.section}, ${p.covers ? `about ${p.covers}` : p.filed}`),
        el("blockquote", "", p.before, p.quote ? el("mark", "", p.quote) : null, p.after),
        link(p.url, "Open the filing on sec.gov"));
      d.open = Boolean(p.quote);
      return d;
    }),
  ];
}

// The browser's own dialog gives Escape to close, trapped focus and focus return.
function openSheet(c, root, opener) {
  const sheet = el("dialog", "glass");
  sheet.setAttribute("aria-label", c.title);
  const panel = el("div", "panel");
  panel.tabIndex = 0;
  panel.setAttribute("role", "tabpanel");
  const tabs = el("div", "tabs");
  tabs.setAttribute("role", "tablist");
  const views = [["Ruling", ruling], ["Argument", argument], ["Evidence", evidence]];
  const pick = (i) => {
    [...tabs.children].forEach((t, n) => { t.setAttribute("aria-selected", String(n === i)); t.tabIndex = n === i ? 0 : -1; });
    panel.setAttribute("aria-label", views[i][0]);
    panel.replaceChildren(...views[i][1](c).flat(3).filter(Boolean));
    panel.scrollTop = 0;
  };
  views.forEach(([name], i) => {
    const t = el("button", "", name);
    t.type = "button"; t.setAttribute("role", "tab");
    t.onclick = () => pick(i);
    t.onkeydown = (e) => {
      const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
      if (!step) return;
      const next = (i + step + views.length) % views.length;
      pick(next); tabs.children[next].focus();
    };
    tabs.append(t);
  });
  const close = el("button", "close", svg("svg", { width: 16, height: 16, viewBox: "0 0 16 16", "aria-hidden": "true" },
    svg("path", { d: "M3 3l10 10m0-10L3 13", stroke: "currentColor", "stroke-width": 1.5 })));
  close.type = "button"; close.setAttribute("aria-label", "Close");
  close.onclick = () => sheet.close();
  sheet.onclick = (e) => { if (e.target === sheet) sheet.close(); };
  sheet.onclose = () => { sheet.remove(); (root.querySelector(`[data-focus="${c.ref}"]`) || opener).focus(); };
  sheet.append(el("div", "top", el("div", "bar", el("span", "label", NAMES[c.side]), close), el("h3", "", c.title),
    el("div", "rating", shape(c.status), c.status === "partly_supported" ? "Partly supported" : c.word), tabs), panel);
  pick(0);
  root.append(sheet);
  sheet.showModal();
  tabs.children[0].focus({ focusVisible: false });
}

const NAMES = { bear: "Bear", bull: "Bull" };

let seen = { run: "", status: {} }; // so a rating only animates when it lands
const LIVE_WORDS = { waiting: "", judging: "Judging" };

function live(v, act) {
  const on = v.mode === "live";
  const ticks = el("div", "ticks");
  const N = 80;
  for (let i = 0; i <= N; i += 1) ticks.append(el("i", i / N <= v.fraction ? "on" : ""));
  const b = el("button", on ? "quiet" : "primary", on ? (v.stopping ? "Stopping" : "Stop") : "Continue this run");
  b.type = "button"; b.disabled = v.stopping; b.dataset.focus = "act";
  b.onclick = () => { b.disabled = true; act(on ? "stop" : "resume"); };
  const clock = el("span", "mono clock");
  if (on) clock.dataset.started = v.started;
  const bar = el("div", "progress", ticks, el("div", "scale", clock, on ? el("span", "", "Usually 10 to 20 minutes. You can leave this page.") : ""));
  bar.setAttribute("role", "progressbar");
  bar.setAttribute("aria-label", "Research progress");
  bar.setAttribute("aria-valuenow", Math.round(v.fraction * 100));
  return el("section", "verdict glass",
    el("div", "livebar", el("div", "", el("h2", "", v.headline), el("p", "sub", v.detail)), b), on ? bar : null);
}

function tick(root) {
  const c = root.querySelector(".clock[data-started]");
  if (!c) return;
  const s = Math.max(0, Math.floor(Date.now() / 1000 - Number(c.dataset.started)));
  c.textContent = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

function claims(v, root) {
  const board = el("section", "board", el("div", "pillar glass"),
    el("div", "heads", el("h3", "bear", "Bear"), el("h3", "ref", "Referee"), el("h3", "bull", "Bull")));
  const button = (c) => {
    const faded = v.mode === "report" && ["unsupported", "contradicted", "failed_checks"].includes(c.status);
    const text = el("span", "text", el("span", "who", NAMES[c.side]), el("span", "title", c.title),
      c.key ? el("span", "key", `${c.key.label} `, el("b", "", c.key.value)) : null);
    const still = c.status in LIVE_WORDS;
    const sign = c.status === "judging" ? el("span", "judging-dot") : c.status === "waiting" ? null : shape(c.status);
    const before = seen.run === v.run.id ? seen.status[c.ref] : c.status;
    const mark = el("span", `mark${before in LIVE_WORDS && !still ? " fresh" : ""}`,
      c.side === "bear" ? [el("span", "", c.word), sign] : [sign, el("span", "", c.word)]);
    if (still) return el("div", `claim still ${c.side}`, c.side === "bear" ? [text, mark] : [mark, text]);
    const b = el("button", `claim ${c.side}${faded ? " out" : ""}`, c.side === "bear" ? [text, mark] : [mark, text]);
    b.type = "button";
    b.dataset.focus = c.ref;
    b.setAttribute("aria-haspopup", "dialog");
    b.onclick = () => openSheet(c, root, b);
    return b;
  };
  const ghost = (side) => {
    const parts = [el("span", "text", el("span", "ghost")), el("span", "mark")];
    const g = el("div", `claim still ${side}`, side === "bear" ? parts : parts.reverse());
    g.setAttribute("aria-hidden", "true");
    return g;
  };
  const { bear, bull } = v.claims;
  if (v.mode !== "report") {
    for (let i = 0; i < Math.max(4, bear.length, bull.length); i += 1) {
      board.append(el("div", "row", bear[i] ? button(bear[i]) : ghost("bear"), bull[i] ? button(bull[i]) : ghost("bull")));
    }
    seen = { run: v.run.id, status: Object.fromEntries([...bear, ...bull].map((c) => [c.ref, c.status])) };
    return board;
  }
  for (let i = 0; i < Math.max(bear.length, bull.length); i += 1) {
    board.append(el("div", "row", bear[i] ? button(bear[i]) : el("span", "claim bear"), bull[i] ? button(bull[i]) : null));
  }
  return board;
}

function closing(v) {
  const s = v.synthesis;
  if (!s) return el("p", "notice", "The Referee's written assessment is not available for this run.");
  const titles = Object.fromEntries([...v.claims.bear, ...v.claims.bull].map((c) => [c.ref, `${NAMES[c.side]}: ${c.title}`]));
  const fold = (title, body) => el("details", "more", el("summary", "", title), body);
  const list = (title, items) => (items.length ? fold(title, el("ul", "", items.map((x) => el("li", "", x)))) : null);
  return el("section", "closing",
    el("div", "", el("h3", "", "The question that matters most"), el("p", "question", s.key_question)),
    el("div", "folds", fold("Referee's assessment", el("p", "", s.assessment)),
      list("Claims in conflict", s.contradictions.map((c) =>
        `${titles[c.claim_a] || c.claim_a} / ${titles[c.claim_b] || c.claim_b}. ${c.explanation}`)),
      list("What is missing", s.missing_information), list("What to check next", s.watch_next)));
}

export default function ({ data, parentElement, setTriggerValue }) {
  const root = parentElement.querySelector(".thesis");
  const page = root.querySelector(".page") || root.appendChild(el("div", "page"));
  const v = data;
  const stamp = JSON.stringify(v);
  if (root.dataset.stamp !== stamp) {
    root.dataset.stamp = stamp;
    // an open claim sheet sits outside .page, so a live update never closes it
    const focused = root.getRootNode().activeElement?.dataset?.focus;
    const footer = el("footer", "foot", el("span", "", "Research tool only, not financial advice."),
      el("span", "", "AI explanations can be wrong."), v.run.model ? el("span", "", `${v.run.model}, run ${v.run.id}`) : null);
    const head = [company(v)];
    if (v.run.older_referee) head.unshift(el("p", "notice", "This run was judged by an earlier version of the Referee with known mistakes. Prefer a newer run."));
    head.unshift(...(v.problems || []).map((p) => el("p", "notice", p)));
    page.replaceChildren(...head, ...(v.mode === "report"
      ? [verdict(v.verdict), trace(v.trace), claims(v, root), closing(v)]
      : [live(v, (x) => setTriggerValue("act", x)), trace(v.trace), claims(v, root)]), footer);
    tick(root);
    if (focused) page.querySelector(`[data-focus="${focused}"]`)?.focus();
  }
  const timer = setInterval(() => tick(root), 1000);
  return () => clearInterval(timer);
}
