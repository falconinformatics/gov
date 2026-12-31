import { get, post } from "./api.js";
import { day, dialog, h, icon, loading, toast } from "./dom.js";
import { resultRow } from "./results.js";
import { app, go, link } from "./state.js";

/** The notebook files in the folder gov was started in. */
export async function notebooks(page) {
  const list = h("div", loading("Reading the folder"));
  const create = async () => {
    try { go("/notebook", { name: (await post("notebooks/create", {})).name }); } catch (error) { toast(error.message, "error"); }
  };
  page.replaceChildren(h("div.sheet", h("header.sheet-head", h("div", h("h1", "Notebooks"), h("p.muted", app.folder)), h("button.primary", { onclick: create }, icon("plus", 16), "New notebook")), list));
  const paint = async () => {
    let files;
    try { files = await get("notebooks"); } catch (error) { list.replaceChildren(h("p.problem", error.message)); return; }
    const act = (name, data) => async () => { try { await post(name, data); await paint(); } catch (error) { toast(error.message, "error"); } };
    const remove = (name) => {
      const box = dialog("Delete notebook?", h("p", `${name} moves to the .gov-trash folder beside your notebooks.`), h("div.actions", h("button.danger", { onclick: () => { box.close(); act("notebook/delete", { name })(); } }, "Delete"), h("button", { onclick: () => box.close() }, "Keep it")));
    };
    list.replaceChildren(files.length ? h("ul.files", files.map((f) => h("li", h("a", { href: link("/notebook", { name: f.name }) }, icon("book"), h("b", f.name.replace(/\.ipynb$/, "")), f.running && h("span.tag", "Running")),
      h("span.muted", day(f.modified)), f.running ? h("button.text", { onclick: act("kernel/stop", { name: f.name }) }, "Shut down") : h("span"), h("button.icon", { "aria-label": `Delete ${f.name}`, title: "Delete", onclick: () => remove(f.name) }, icon("trash", 16)))))
      : h("div.empty", icon("book", 26), h("h2", "No notebooks here yet"), h("p", "Start an empty one, or open a dataset and choose Open in notebook."), h("button.primary", { onclick: create }, "New notebook")));
  };
  paint();
}

export function saved(page) {
  page.replaceChildren(h("div.sheet", h("header.sheet-head", h("div", h("h1", "Saved datasets"), h("p.muted", app.user ? `Saved by ${app.user}` : "Saved on this computer"))),
    app.saved.length ? h("ul.result-list", app.saved.map((d) => resultRow(d))) : h("div.empty", icon("star", 26), h("h2", "Nothing saved yet"), h("p", "Use the star beside any dataset to keep it here."))));
}

/** Every source gov reads from, plus a directory of other portals to visit. */
export async function portals(page) {
  const box = h("div", loading("Loading the directory"));
  const find = h("input", { type: "search", placeholder: "Find a country, city or portal", "aria-label": "Find a portal" });
  page.replaceChildren(h("div.sheet", h("header.sheet-head", h("div", h("h1", "Portals"), h("p.muted", `${app.sources.length} sources open inside gov. The directory below lists more to visit.`)), find), box));
  let others = [];
  const iso2 = {};
  const regionNames = new Intl.DisplayNames(["en"], { type: "region" });
  const nameOf = (code) => (iso2[code] ??= /^[A-Z]{2}$/.test(code) ? regionNames.of(code) : "International");
  const paint = () => {
    const words = find.value.trim().toLowerCase();
    const has = (...texts) => !words || texts.join(" ").toLowerCase().includes(words);
    const own = app.sources.filter((s) => has(s.name, s.about, s.place, app.byCode[s.country]?.name));
    const listed = others.filter((o) => has(o.title, o.place, nameOf(o.country)));
    const groups = Object.entries(Object.groupBy ? Object.groupBy(own, (s) => app.byCode[s.country]?.continent || "International") : own.reduce((all, s) => { (all[app.byCode[s.country]?.continent || "International"] ||= []).push(s); return all; }, {}));
    groups.sort(([a], [b]) => (b === "International") - (a === "International") || a.localeCompare(b));
    box.replaceChildren(...groups.map(([name, list]) => h("section.portal-group", h("h2", name), h("div.portal-cards", list.map((s) =>
      h("a.portal", { href: s.country ? link("/", { country: s.country, source: s.key }) : link("/", { source: s.key }) }, h("b", s.name), h("span", s.about), h("span.muted", [s.place, app.byCode[s.country]?.name].filter(Boolean).join(", ") || "Worldwide")))))),
    h("section.portal-group", h("h2", "Directory"), h("p.muted", "Portals listed by dataportals.org. They open in a new tab."), h("ul.directory", listed.slice(0, 400).map((o) => h("li", h("a", { href: o.url, target: "_blank", rel: "noreferrer noopener" }, o.title), h("span.muted", nameOf(o.country)))))));
  };
  find.oninput = paint;
  try { others = await get("directory"); } catch (error) { toast(error.message, "error"); }
  paint();
}
