// Report text comes from models and filings, so it is only ever added with textContent.
const NS = "http://www.w3.org/2000/svg";

function el(tag, cls, ...kids) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  node.append(...kids.flat().filter((k) => k !== null && k !== undefined && k !== ""));
  return node;
}
function svg(tag, attrs, ...kids) {
  const node = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  node.append(...kids);
  return node;
}
function link(url, text) {
  if (!url) return document.createTextNode(text);
  const a = el("a", "", text);
  a.href = url; a.target = "_blank"; a.rel = "noreferrer";
  return a;
}
const count = (n, one, many = one + "s") => `${n} ${n === 1 ? one : many}`;

// Every rating has its own shape, so none depends on colour.
function shape(status) {
  const ring = { cx: 7, cy: 7, r: 5.5, fill: "none", stroke: "currentColor", "stroke-width": 1.5 };
  const parts = {
    supported: [svg("circle", { cx: 7, cy: 7, r: 6, fill: "currentColor" })],
    partly_supported: [svg("circle", ring), svg("path", { d: "M7 1.5a5.5 5.5 0 0 0 0 11z", fill: "currentColor" })],
    unsupported: [svg("circle", ring)],
    contradicted: [svg("path", { d: "M2.5 2.5l9 9m0-9l-9 9", stroke: "currentColor", "stroke-width": 1.75 })],
    failed_checks: [svg("rect", { x: 2, y: 2, width: 10, height: 10, fill: "none", stroke: "currentColor", "stroke-width": 1.5 })],
    not_audited: [svg("path", { d: "M2 7h10", stroke: "currentColor", "stroke-width": 1.75 })],
  }[status];
  return svg("svg", { class: `s ${status}`, viewBox: "0 0 14 14", "aria-hidden": "true" }, ...parts);
}

function company(v) {
  const c = v.company;
  return el("header", "company",
    el("div", "", el("h1", "", c.name),
      el("div", "label", [c.exchange && c.ticker ? `${c.exchange}: ${c.ticker}` : c.ticker, c.industry].filter(Boolean).join(", "))),
    el("div", "figures", v.figures.map((f) => el("div", "figure",
      el("div", "label", f.label),
      el("div", "value mono", f.value),
      el("div", "move mono", `${f.period} `, el("b", "", f.change)),
      f.latest ? el("div", "move mono", `${f.latest_period} ${f.latest} `, el("b", "", f.latest_change)) : null))));
}

function trace(t) {
  const node = (name, did) => el("div", "node", el("div", "name", name), el("div", "did", did));
  const fork = (d) => svg("svg", { class: "fork", viewBox: "0 0 40 76", preserveAspectRatio: "none", "aria-hidden": "true" },
    ...d.map((x) => svg("path", { d: x })));
  const root = el("section", "trace",
    node("Evidence", `${count(t.facts, "figure")}, ${count(t.passages, "passage")} from ${count(t.filings, "filing")}`),
    fork(["M0 38H16V16H32", "M16 38V60H32"]),
    el("div", "pair", node("Bear", `${count(t.bear, "claim")}, without seeing the Bull`),
      node("Bull", `${count(t.bull, "claim")}, without seeing the Bear`)),
    fork(["M0 16H16V38H32", "M0 60H16V38"]),
    node("Code checks", `${t.passed} of ${t.total} passed` + (t.fixed ? `, ${t.fixed} after one fix` : "")),
    el("div", "wire"),
    node("Referee", `${count(t.audited, "claim")} judged, author hidden`),
    el("div", "wire"),
    node("Verdict", "Calculated from the ratings"));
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
  return el("section", "verdict",
    el("h2", "", v.headline),
    el("p", "sub", "This compares how well each side's claims held up against the filings. It is not a view on the share price."),
    el("div", "scores", side("Bear strength", v.bear), side("Bull strength", v.bull)),
    ruler(v),
    el("div", "why",
      el("div", "", el("b", "", "How to read it"),
        "Strength runs from 0 to 1. It rises when claims are supported and important. The marker shows the gap; under "
        + `${v.band} counts as mixed.`),
      el("div", "", el("b", "", "Confidence: not yet calibrated"),
        v.notes.length ? v.notes.join(" ") + " " : "",
        "Ratings can shift between runs, and how much has not been measured yet.")));
}

function evidence(c) {
  const box = el("div", "wide");
  if (c.facts.length) {
    const body = el("tbody", "", c.facts.map((f) => el("tr", "",
      el("td", "", f.label, f.note ? el("span", "note", f.note) : null),
      el("td", "per", f.period),
      el("td", "num", f.value),
      el("td", "", link(f.url, f.calculated ? `Calculated from ${f.form}` : f.form)))));
    const th = (t, cls) => el("th", cls || "", t);
    box.append(el("h4", "", "Figures cited"), el("div", "scroll", el("table", "",
      el("thead", "", el("tr", "", th("Measure"), th("Period"), th("Value", "num"), th("Source"))), body)));
  }
  c.passages.forEach((p) => {
    const d = el("details", "passage",
      el("summary", "", `${p.section}, filed ${p.filed}${p.quote ? ", quoted by the claim" : ""}`),
      el("blockquote", "", p.before, p.quote ? el("mark", "", p.quote) : null, p.after),
      link(p.url, "Open the filing on sec.gov"));
    d.open = Boolean(p.quote);
    box.append(d);
  });
  return box;
}

function detail(c, name) {
  const agent = el("div", "",
    el("h4", "", `${name}'s claim (${c.kind.replace(/^[A-Z](?=[a-z])/, (x) => x.toLowerCase())})`), el("p", "", c.statement),
    c.implication ? [el("h4", "", "What the agent concludes"), el("p", "soft", c.implication)] : null,
    c.counterpoint ? [el("h4", "", "Its own counterpoint"), el("p", "soft", c.counterpoint)] : null,
    c.disproof ? [el("h4", "", "What would prove it wrong"), el("p", "soft", c.disproof)] : null);
  const referee = el("div", "", el("h4", "", c.status === "failed_checks" ? "Code checks" : "Referee's ruling"),
    el("p", "", c.status === "failed_checks" || !c.reason ? c.meaning : c.reason),
    c.failures.length ? [el("h4", "", "What failed"), el("ul", "", c.failures.map((x) => el("li", "", x)))] : null,
    c.notes.length ? [el("h4", "", "Added by code"), el("ul", "", c.notes.map((x) => el("li", "", x)))] : null,
    c.materiality ? [el("h4", "", "Importance to the company"), el("p", "soft", c.materiality[0].toUpperCase() + c.materiality.slice(1))] : null,
    c.repaired ? [el("h4", "", "Corrected once"), el("p", "soft", "Code rejected the first draft, and the agent fixed it.")] : null);
  return el("div", "detail", agent, referee, evidence(c));
}

const NAMES = { bear: "Bear", bull: "Bull" };

function claims(v) {
  const root = el("section", "");
  root.append(el("div", "heads",
    el("div", "bear", el("h3", "", "Bear"), el("p", "", v.summaries.bear)),
    el("div", "ref", el("h3", "", "Referee"), el("p", "", "Select a claim to see the ruling and its evidence")),
    el("div", "bull", el("h3", "", "Bull"), el("p", "", v.summaries.bull))));
  let open = null; // { button, panel }
  const close = () => {
    if (!open) return;
    open.button.setAttribute("aria-expanded", "false");
    open.panel.remove();
    open = null;
  };
  const button = (c, row) => {
    const faded = ["unsupported", "contradicted", "failed_checks"].includes(c.status);
    const text = el("span", "text", el("span", "who", NAMES[c.side]), el("span", "title", c.title), el("span", "line", c.statement));
    const mark = el("span", "mark", c.side === "bear" ? [el("span", "", c.word), shape(c.status)] : [shape(c.status), el("span", "", c.word)]);
    const b = el("button", `claim ${c.side}${faded ? " out" : ""}`, c.side === "bear" ? [text, mark] : [mark, text]);
    b.type = "button";
    b.setAttribute("aria-expanded", "false");
    b.onclick = () => {
      const same = open && open.button === b;
      close();
      if (same) return;
      const panel = detail(c, NAMES[c.side]);
      panel.id = `detail-${c.ref}`;
      b.setAttribute("aria-expanded", "true");
      b.setAttribute("aria-controls", panel.id);
      row.after(panel);
      open = { button: b, panel };
    };
    return b;
  };
  const { bear, bull } = v.claims;
  for (let i = 0; i < Math.max(bear.length, bull.length); i += 1) {
    const row = el("div", "row");
    row.append(bear[i] ? button(bear[i], row) : el("span", "claim"), bull[i] ? button(bull[i], row) : "");
    root.append(row);
  }
  return root;
}

function closing(v) {
  const s = v.synthesis;
  if (!s) return el("p", "notice", "The Referee's written assessment is not available for this run.");
  const titles = Object.fromEntries([...v.claims.bear, ...v.claims.bull].map((c) => [c.ref, `${NAMES[c.side]}: ${c.title}`]));
  const list = (title, items) => (items.length ? [el("h4", "", title), el("ul", "", items.map((x) => el("li", "", x)))] : null);
  return el("section", "closing",
    el("div", "", el("h3", "", "The Referee's assessment"), el("p", "big", s.assessment),
      s.key_question ? [el("h4", "", "The question that matters most"), el("p", "soft", s.key_question)] : null),
    el("div", "", list("Claims that pull against each other", s.contradictions.map((c) =>
      `${titles[c.claim_a] || c.claim_a} / ${titles[c.claim_b] || c.claim_b}. ${c.explanation}`)),
    list("What is missing", s.missing_information), list("Check in the next filings", s.watch_next)));
}

export default function ({ data, parentElement }) {
  const root = parentElement.querySelector("#thesis-debate");
  const v = data;
  const stamp = JSON.stringify([v.run.id, v.run.created]);
  if (root.dataset.stamp === stamp) return; // keep an opened claim open when the page refreshes
  root.dataset.stamp = stamp;
  root.replaceChildren(
    ...(v.run.older_referee ? [el("p", "notice", "This run was judged by an earlier version of the Referee with known mistakes. Prefer a newer run.")] : []),
    ...v.problems.map((p) => el("p", "notice", p)),
    company(v), trace(v.trace), verdict(v.verdict), claims(v), closing(v),
    el("footer", "foot", el("span", "", "Research tool only, not financial advice."),
      el("span", "", "Written by AI and checked against SEC filings. Explanations can still be wrong."),
      el("span", "mono", `${v.run.model} run ${v.run.id}`)));
}
