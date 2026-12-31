/** Drawings may come from a notebook someone else wrote, so only known-safe shapes get onto the page. */
const TAGS = new Set("svg g path rect circle ellipse line polyline polygon text tspan title desc defs linearGradient radialGradient stop clipPath".split(" ").map((t) => t.toLowerCase()));
const ATTRIBUTES = /^(d|x|y|x1|x2|y1|y2|cx|cy|r|rx|ry|dx|dy|width|height|points|fill(-opacity|-rule)?|stroke(-width|-linecap|-linejoin|-dasharray|-opacity|-miterlimit)?|opacity|transform|viewbox|class|id|offset|stop-color|stop-opacity|text-anchor|dominant-baseline|font-(size|family|weight|style)|role|aria-label|pointer-events|clip-path|gradientunits|gradienttransform|preserveaspectratio)$/i;

export function drawing(source) {
  const root = new DOMParser().parseFromString(source, "image/svg+xml").documentElement;
  if (root.nodeName.toLowerCase() !== "svg") return null;
  clean(root);
  for (const title of root.querySelectorAll("title")) {
    if (title.parentNode !== root) title.parentNode.dataset.tip = title.textContent;
    title.remove();
  }
  root.removeAttribute("width");
  root.removeAttribute("height");
  root.classList.add("drawing");
  return document.importNode(root, true);
}

function clean(node) {
  for (const { name, value } of [...node.attributes]) {
    if (!ATTRIBUTES.test(name) || /url\s*\(\s*['"]?\s*[^#\s'"]|javascript:/i.test(value)) node.removeAttribute(name);
  }
  for (const child of [...node.childNodes]) {
    if (child.nodeType === Node.ELEMENT_NODE && TAGS.has(child.nodeName.toLowerCase())) clean(child);
    else if (child.nodeType !== Node.TEXT_NODE) child.remove();
  }
}

/** One tooltip for the whole page: anything with data-tip gets it. */
export function startTooltips() {
  const box = document.getElementById("tip");
  document.addEventListener("pointermove", (event) => {
    const target = event.target.closest?.("[data-tip]");
    if (!target) { box.hidden = true; return; }
    const [first, ...rest] = target.dataset.tip.split("\n");
    box.replaceChildren(Object.assign(document.createElement("b"), { textContent: first }), ...rest.map((t) => Object.assign(document.createElement("span"), { textContent: t })));
    box.hidden = false;
    const { offsetWidth: w, offsetHeight: h } = box;
    box.style.left = `${Math.max(8, Math.min(event.clientX + 14, innerWidth - w - 8))}px`;
    box.style.top = `${event.clientY + 18 + h > innerHeight ? event.clientY - h - 12 : event.clientY + 18}px`;
  });
}

export function saveDrawing(source, name) {
  const url = URL.createObjectURL(new Blob([source], { type: "image/svg+xml" }));
  Object.assign(document.createElement("a"), { href: url, download: `${name.replace(/[^\p{L}\p{N} -]+/gu, " ").trim() || "chart"}.svg` }).click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
