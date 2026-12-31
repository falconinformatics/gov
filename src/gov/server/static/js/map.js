import { app } from "./state.js";
import { compact } from "./dom.js";

const SVG = "http://www.w3.org/2000/svg";
const VIEWS = {
  World: [0, 0, 1000, 487], Africa: [420, 135, 260, 265], Asia: [560, 40, 350, 260], Europe: [425, 18, 190, 135],
  "North America": [70, 10, 340, 235], "South America": [230, 215, 190, 245], Oceania: [760, 225, 240, 200], Antarctica: [0, 0, 1000, 487],
};
let world;

const make = (tag, attributes) => {
  const node = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(attributes)) node.setAttribute(k, v);
  return node;
};

/** The world as a menu: click a country to go there. */
export async function worldMap(continent, country, onPick) {
  world ||= await (await fetch("/world.json")).json();
  const svg = make("svg", { class: "world", role: "group", "aria-label": "World map. Choose a country." });
  const shapes = {};
  const add = (code, shape) => {
    const place = app.byCode[code];
    if (!place) return;
    shape.dataset.code = code;
    shape.dataset.tip = `${place.name}\n${place.continent}\n${compact.format(place.population)} people`;
    if (continent && place.continent !== continent) shape.classList.add("dim");
    if (code === country) shape.classList.add("chosen");
    (shapes[code] ||= []).push(shape);
    svg.append(shape);
  };
  for (const [code, d] of Object.entries(world.paths)) add(code, make("path", { d }));
  for (const [code, [cx, cy]] of Object.entries(world.dots)) add(code, make("circle", { cx, cy, r: continent ? 1.6 : 2.6 }));
  svg.addEventListener("click", (event) => { const code = event.target.dataset.code; if (code) onPick(code); });
  let view = VIEWS[continent] || VIEWS.World;
  if (country && shapes[country]) {
    // Shapes only have a size once they are on the page.
    requestAnimationFrame(() => {
      const boxes = shapes[country].map((s) => s.getBBox());
      const box = boxes.sort((a, b) => b.width * b.height - a.width * a.height)[0];
      const width = Math.max(box.width * 1.7, box.height * 2.6, 60), height = width * 0.6;
      svg.setAttribute("viewBox", [box.x + box.width / 2 - width / 2, box.y + box.height / 2 - height / 2, width, height].join(" "));
      svg.style.setProperty("--line", width / 900);
    });
  }
  svg.setAttribute("viewBox", view.join(" "));
  svg.style.setProperty("--line", view[2] / 1400);
  return svg;
}
