const icon = () => svg("svg", { width: 20, height: 20, viewBox: "0 0 20 20", "aria-hidden": "true" },
  svg("path", { d: "M13.5 13.5L18 18M8.75 15a6.25 6.25 0 1 1 0-12.5 6.25 6.25 0 0 1 0 12.5z", fill: "none", stroke: "currentColor", "stroke-width": 1.5 }));

// Exact ticker first, then tickers that start with the text, then names. The list is already ordered by size.
function matches(companies, text) {
  const q = text.trim().toUpperCase();
  if (!q) return [];
  const score = ([ticker, name]) => {
    const n = name.toUpperCase();
    if (ticker === q) return 0;
    if (n.startsWith(q)) return 1;
    if (ticker.startsWith(q)) return 2;
    if (n.includes(` ${q}`)) return 3;
    return 9;
  };
  const found = [];
  companies.forEach((c, i) => { const s = score(c); if (s < 9) found.push([s, i, c]); });
  return found.sort((a, b) => a[0] - b[0] || a[1] - b[1]).slice(0, 6).map((x) => x[2]);
}

function search(data, send) {
  const input = el("input");
  Object.assign(input, { type: "text", placeholder: "Ticker or company", autocomplete: "off", spellcheck: false, id: "company" });
  for (const [k, x] of [["role", "combobox"], ["aria-label", "Ticker or company"], ["aria-controls", "options"], ["aria-expanded", "false"], ["aria-autocomplete", "list"]]) input.setAttribute(k, x);
  const go = el("button", "primary", "Research");
  go.type = "button"; go.disabled = true;
  const list = el("ul", "options");
  list.id = "options"; list.hidden = true; list.setAttribute("role", "listbox");
  const under = el("p", `under${data.error ? " bad" : ""}`, data.error || "US-listed, non-financial companies. Usually 10 to 20 minutes.");
  under.setAttribute("role", "status");
  let shown = [];
  let at = 0;
  let chosen = null;
  const mark = () => {
    [...list.children].forEach((li, i) => li.setAttribute("aria-selected", String(i === at)));
    if (shown.length) input.setAttribute("aria-activedescendant", `o${at}`); else input.removeAttribute("aria-activedescendant");
  };
  const close = () => { list.hidden = true; input.setAttribute("aria-expanded", "false"); input.removeAttribute("aria-activedescendant"); };
  const choose = (c) => { chosen = c; input.value = `${c[0]}  ${c[1]}`; go.disabled = false; close(); go.focus(); };
  const draw = () => {
    shown = matches(data.companies, input.value); at = 0; chosen = null; go.disabled = true;
    list.replaceChildren(...shown.map((c, i) => {
      const li = el("li", "", el("span", "t", c[0]), el("span", "n", c[1]));
      li.id = `o${i}`; li.setAttribute("role", "option");
      li.onmousemove = () => { if (at !== i) { at = i; mark(); } };
      li.onmousedown = (e) => { e.preventDefault(); choose(c); };
      return li;
    }));
    if (!shown.length && input.value.trim()) list.append(el("li", "none", "No US-listed company matches"));
    list.hidden = !input.value.trim();
    input.setAttribute("aria-expanded", String(!list.hidden));
    mark();
  };
  input.oninput = draw;
  input.onfocus = () => { if (chosen) input.select(); };
  input.onblur = close;
  input.onkeydown = (e) => {
    if (e.key === "Escape") close();
    else if (e.key === "Enter" && shown[at] && !list.hidden) { e.preventDefault(); choose(shown[at]); }
    else if ((e.key === "ArrowDown" || e.key === "ArrowUp") && shown.length) {
      e.preventDefault();
      at = (at + (e.key === "ArrowDown" ? 1 : -1) + shown.length) % shown.length; mark();
    }
  };
  go.onclick = () => {
    if (!chosen) return;
    go.disabled = true; input.disabled = true; go.textContent = "Checking";
    under.className = "under"; under.textContent = "Checking that the filings can be used";
    send("start", chosen[0]);
  };
  if (data.busy) { input.disabled = true; input.placeholder = `${data.busy} is running`; under.textContent = "One report runs at a time."; under.className = "under"; }
  return [el("div", "search glass", el("div", "field", icon(), input, go), list), under];
}

function recent(runs, send) {
  if (!runs.length) return null;
  return el("section", "recent", el("h2", "", "Recent research"), runs.map((r) => {
    const mini = el("span", "mini");
    if (r.gap !== null) { const i = el("i"); i.style.left = `${((r.gap + 1) / 2) * 100}%`; mini.append(i); }
    mini.setAttribute("aria-hidden", "true");
    const when = new Date(r.created).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
    const b = el("button", "", el("span", "t", r.ticker), el("span", "", r.name),
      el("span", "v", r.headline + (r.older ? " (older Referee)" : "")), r.gap !== null ? mini : el("span", "mini-none"), el("span", "d", when));
    b.type = "button";
    b.onclick = () => send("open", r.id);
    return b;
  }));
}

export default function ({ data, parentElement, setTriggerValue }) {
  const root = parentElement.querySelector(".thesis");
  const stamp = JSON.stringify([data.runs, data.error, data.busy, data.attempt]);
  if (root.dataset.stamp === stamp) return; // do not wipe what is being typed
  root.dataset.stamp = stamp;
  root.replaceChildren(el("section", "hero", el("h1", "", "See both sides, checked against the filings"),
    el("p", "sub", "Two AI agents argue. A third checks every claim."), search(data, setTriggerValue)),
  recent(data.runs, setTriggerValue) || "",
  el("footer", "foot", el("span", "", "Research tool only, not financial advice."), el("span", "", "The AI models run on this Mac.")));
}
