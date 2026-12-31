import { get } from "./api.js";
import { compact, debounce, format, h, icon, placeholders, toast } from "./dom.js";
import { worldMap } from "./map.js";
import { Search, resultRow, sourceList } from "./results.js";
import { app, go, link } from "./state.js";

/** The last search, kept so that coming back from a dataset returns to the same place in the list. */
let last;

/** Drop questions still waiting for an answer, so the next page does not queue behind them. */
export function leaveExplore() {
  if (!last?.pane.isConnected) return;
  last.search.stop();
  last.top = last.scroller.scrollTop;
}

/** Explore: choose a place and a subject on the left, see what the world publishes about it on the right. */
export async function explore(page, params) {
  const { continent, country, state, city, category, q } = params;
  const place = app.byCode[country];
  const within = place?.continent || continent;
  const move = (changes) => go("/", { ...params, source: "", ...changes });
  const toCountry = (iso3) => move({ continent: "", country: iso3, state: "", city: "" });

  const results = h("div.results");
  const sources = h("div");
  const map = h("div.map-box", { class: place ? "small" : q || category ? "short" : "" });
  const pane = h("div.explore-scroll",
    h("div.explore-main", trail({ ...params, continent: within }, place), searchBox({ ...params, continent: within }, place, move),
      place ? h("div.place-card", map, placeFacts(place, state, city)) : map, results));
  page.replaceChildren(h("div.explore",
    h("aside.filters", { "aria-label": "Filters" }, placePicker(params, move, toCountry), subjectPicker(category, move), h("section", h("h3", "Source"), sources)), pane));
  worldMap(within, country, toCountry).then((svg) => map.replaceChildren(svg)).catch(() => map.remove());

  const scope = { q, continent: country ? "" : continent, country, state, city, category };
  const key = JSON.stringify([scope, params.source]);
  const earlier = last?.key === key ? last : null;
  const search = earlier ? earlier.search : new Search(scope);
  const mine = last = { key, search, pane, chosen: earlier ? earlier.chosen : params.source || "", top: earlier?.top || 0,
    scroller: matchMedia("(max-width: 900px)").matches ? page : pane };
  const paint = () => {
    const top = mine.scroller.scrollTop;
    sources.replaceChildren(sourceList(search, mine.chosen, (choice) => { mine.chosen = choice; paint(); }));
    paintResults(results, search, mine.chosen, country);
    mine.scroller.scrollTop = top;
  };
  search.resume(debounce(() => mine === last && pane.isConnected && paint(), 60));
  if (search.sources.length) {
    paint();
    mine.scroller.scrollTop = mine.top;
  } else results.replaceChildren(h("div.result-head", h("h2", "Finding datasets")), placeholders("Asking the data portals"));
  try {
    await search.start();
  } catch (error) {
    if (error.name !== "AbortError") results.replaceChildren(h("div.empty", icon("warn", 26), h("h2", "Search did not start"), h("p", error.message)));
  }
}

function trail({ continent, country, state, city, category, q }, place) {
  const keep = { category, q };
  const steps = [["World", keep], continent && [continent, { ...keep, continent }], place && [place.name, { ...keep, country }], state && [state, { ...keep, country, state }], city && [city, { ...keep, country, state, city }]].filter(Boolean);
  return h("nav.trail", { "aria-label": "Place" }, steps.map(([name, to], i) => [i > 0 && icon("right", 14), i === steps.length - 1 ? h("h1", name) : h("a", { href: link("/", to) }, name)]));
}

function searchBox({ q, city, state, continent }, place, move) {
  const where = city || state || place?.name || continent || "the whole world";
  const input = h("input", { type: "search", value: q || "", placeholder: `Search datasets for ${where}`, "aria-label": `Search datasets for ${where}` });
  return h("form.search", { onsubmit: (event) => { event.preventDefault(); move({ q: input.value.trim() }); } }, icon("search", 20), input, h("kbd", { title: "Press / to search" }, "/"), h("button.primary", "Search"));
}

function placeFacts(place, state, city) {
  const count = app.sources.filter((s) => s.country === place.iso3).length;
  const fact = (name, value) => h("div", h("dt", name), h("dd", value));
  return h("dl.facts", fact("Capital", place.capital || "None"), fact("Population", compact.format(place.population)), fact("Continent", place.continent),
    fact("Own portals", count ? format.format(count) : "None yet"),
    (state || city) && h("p.hint", "International agencies publish national figures only, so just local sources are searched here."));
}

function subjectPicker(category, move) {
  return h("section", h("h3", "Category"), h("ul.picks", [{ key: "", name: "All categories" }, ...app.categories].map((c) =>
    h("li", h("button.pick", { "aria-pressed": (category || "") === c.key, onclick: () => move({ category: c.key }) }, c.name)))));
}

function placePicker(params, move, toCountry) {
  const { continent, country, state, city } = params;
  const place = app.byCode[country];
  const box = h("section", h("h3", "Place"));
  const select = (label, value, options, onPick, empty) => h("label.field", h("span", label),
    h("select", { onchange: (event) => onPick(event.target.value) }, h("option", { value: "" }, empty), options.map(([v, name]) => h("option", { value: v, selected: v === value }, name))));
  const within = place?.continent || continent;
  const countries = app.countries.filter((c) => !within || c.continent === within).map((c) => [c.iso3, c.name]);
  box.append(
    select("Continent", within, app.continents.map((c) => [c, c]), (v) => move({ continent: v, country: "", state: "", city: "" }), "Whole world"),
    select("Country", country, countries, (v) => (v ? toCountry(v) : move({ continent: within, country: "", state: "", city: "" })), within ? `All of ${within}` : "All countries"));
  if (place) {
    const local = h("div");
    box.append(local);
    Promise.all([get("regions", { country }), get("regions", { country, state })]).then(([all, inside]) => {
      if (all.states.length) local.append(select("State or region", state, all.states.map((s) => [s, s]), (v) => move({ state: v, city: "" }), "Whole country"));
      const cities = inside.cities.slice().sort((a, b) => a.localeCompare(b));
      if (cities.length) local.append(select("City", city, [...new Set(cities)].map((c) => [c, c]), (v) => move({ city: v }), "All cities"));
    }).catch((error) => toast(error.message, "error"));
  }
  return box;
}

function paintResults(box, search, chosen, country) {
  const items = search.items(chosen);
  const one = chosen && search.sources.find((s) => s.key === chosen);
  const busy = one ? one.state === "waiting" : search.busy;
  const total = one ? one.total : search.total;
  const failed = one ? (one.state === "failed" ? [one] : []) : search.sources.filter((s) => s.state === "failed");
  const waiting = search.sources.filter((s) => s.state === "waiting").length;
  const open = box.querySelector(".notice")?.open;
  box.replaceChildren(
    h("div.result-head", h("h2", `${format.format(total)} dataset${total === 1 ? "" : "s"}`), busy && h("span.muted", h("span.spinner.small"), one ? "Loading" : `${waiting} source${waiting === 1 ? "" : "s"} still answering`)),
    failed.length ? h("details.notice", { open }, h("summary", icon("warn", 16), `${failed.length} source${failed.length === 1 ? "" : "s"} did not answer`),
      h("ul", failed.map((s) => h("li", h("b", app.bySource[s.key].name), ` ${s.problem} `, h("button.text", { onclick: () => search.ask(s) }, "Try again"))))) : "",
    items.length ? h("ul.result-list", items.map((d) => resultRow(d, country))) : busy ? placeholders("Asking the data portals")
      : h("div.empty", icon("search", 26), h("h2", "Nothing found here"), h("p", "Try fewer words, another category, or a wider place.")),
    items.length && items.length < total ? h("button.more", { disabled: busy, onclick: (event) => { event.target.disabled = true; search.more(chosen); } }, busy ? "Loading" : "Show more") : "");
}
