/** Build an element: h("button.primary", { onclick: save }, "Save"). */
export function h(tag, props, ...children) {
  const [name, ...classes] = tag.split(".");
  const node = document.createElement(name);
  if (classes.length) node.className = classes.join(" ");
  if (props && (typeof props !== "object" || props instanceof Node || Array.isArray(props))) {
    children.unshift(props);
    props = null;
  }
  for (const [key, value] of Object.entries(props || {})) {
    if (value === undefined || value === null || (value === false && !key.startsWith("aria-"))) continue;
    if (key === "class") node.className += ` ${value}`;
    else if (key.startsWith("on") || key === "value" || key === "checked") node[key] = value;
    else node.setAttribute(key, value === true && !key.startsWith("aria-") ? "" : value);
  }
  node.append(...children.flat(3).filter((c) => c !== null && c !== undefined && c !== false));
  return node;
}

const PATHS = {
  search: "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14ZM16 16l4.5 4.5",
  globe: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18ZM3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18",
  book: "M5 4h12a2 2 0 0 1 2 2v14H7a2 2 0 0 1-2-2V4ZM5 17a2 2 0 0 1 2-1h12M9 8h6",
  star: "M12 4l2.5 5.1 5.6.8-4 4 .9 5.6-5-2.6-5 2.6.9-5.6-4-4 5.6-.8L12 4Z",
  grid: "M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z",
  user: "M12 4a4 4 0 1 0 0 8 4 4 0 0 0 0-8ZM5 20c.5-4 3.5-6 7-6s6.5 2 7 6",
  key: "M15 4a5 5 0 1 0 0 10 5 5 0 0 0 0-10ZM11.5 12.5 4 20M7 17l2 2",
  right: "M9 5l7 7-7 7", down: "M5 9l7 7 7-7", left: "M15 5l-7 7 7 7",
  plus: "M12 5v14M5 12h14", close: "M6 6l12 12M18 6 6 18",
  play: "M7 5l12 7-12 7V5Z", fast: "M4 5l8 7-8 7V5ZM12 5l8 7-8 7V5Z", stop: "M6 6h12v12H6z",
  restart: "M19 12a7 7 0 1 1-2.5-5.4M19 4v4h-4", trash: "M5 7h14M9 7V4h6v3M7 7l1 13h8l1-13",
  up: "M12 19V5M6 11l6-6 6 6", lower: "M12 5v14M6 13l6 6 6-6", data: "M12 4c4 0 7 1 7 2.5S16 9 12 9 5 8 5 6.5 8 4 12 4ZM5 6.5v11C5 19 8 20 12 20s7-1 7-2.5v-11M5 12c0 1.5 3 2.5 7 2.5s7-1 7-2.5",
  download: "M12 4v11M7 10l5 5 5-5M5 20h14", chart: "M5 20V10M12 20V4M19 20v-7", table: "M4 5h16v14H4zM4 10h16M10 5v14",
  info: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18ZM12 11v5M12 8v.01", link: "M14 4h6v6M20 4l-9 9M18 14v6H4V6h6",
  warn: "M12 4 3 20h18L12 4ZM12 10v5M12 17.5v.01", check: "M5 12.5l4.5 4.5L19 7", pen: "M4 20l1-4L16 5l3 3L8 19l-4 1Z",
};

export function icon(name, size = 18) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  for (const [k, v] of Object.entries({ viewBox: "0 0 24 24", width: size, height: size, fill: "none", stroke: "currentColor", "stroke-width": 1.8, "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true" })) svg.setAttribute(k, v);
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  path.setAttribute("d", PATHS[name]);
  svg.append(path);
  return svg;
}

export function toast(message, kind = "note") {
  const node = h(`div.toast.${kind}`, icon(kind === "error" ? "warn" : "check"), h("span", message));
  document.getElementById("toasts").append(node);
  setTimeout(() => node.remove(), kind === "error" ? 8000 : 3500);
}

/** A modal dialog. Esc and the close button both dismiss it. */
export function dialog(title, ...content) {
  const node = h("dialog", { "aria-label": title }, h("div.dialog-head", h("h2", title), h("button.icon", { onclick: () => node.close(), "aria-label": "Close" }, icon("close"))), ...content);
  node.addEventListener("close", () => node.remove());
  document.body.append(node);
  node.showModal();
  return node;
}

export const format = new Intl.NumberFormat("en");
export const compact = new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 });
export const loading = (words) => h("div.loading", h("span.spinner"), words);
/** Grey rows in the shape of the list that is on its way, so nothing jumps when it arrives. */
export const placeholders = (label, rows = 6) => h("div.placeholders", { role: "status", "aria-label": label }, Array.from({ length: rows }, () => h("div", h("i"), h("i"), h("i"))));
export const debounce = (run, wait) => { let timer; return (...args) => { clearTimeout(timer); timer = setTimeout(() => run(...args), wait); }; };

export function day(text) {
  const date = new Date(text.length === 10 ? `${text}T00:00` : text);
  return Number.isNaN(+date) || text.length < 8 ? text : date.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}
