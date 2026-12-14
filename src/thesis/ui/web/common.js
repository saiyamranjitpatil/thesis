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

