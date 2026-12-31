import { address, get, post } from "./api.js";
import { askForKey } from "./account.js";
import { day, debounce, format, h, icon, loading, toast } from "./dom.js";
import { saveButton } from "./results.js";
import { adjust, app, go, link } from "./state.js";
import { drawing, saveDrawing } from "./svg.js";
import { TableView } from "./table.js";

let opening;

/** One dataset: its table, charts, and where it came from. */
export async function dataset(page, params) {
  const query = { id: params.id, countries: params.countries, continent: params.continent, file: params.file };
  const back = h("button.icon.back", { "aria-label": "Back", title: "Back", onclick: () => (history.length > 1 ? history.back() : go("/")) }, icon("left", 20));
  let screen = page.querySelector(".dataset");
  if (screen?.dataset.id === params.id) {
    // Same dataset, other countries: keep it in view until the new figures are here.
    screen.setAttribute("aria-busy", "true");
    screen.querySelector(".compare")?.prepend(h("span.spinner.small"));
  } else page.replaceChildren(screen = h("div.dataset", back, loading("Opening the dataset")));
  const mine = (opening = {});
  let info, table, problem;
  await Promise.all([
    get("dataset", { id: params.id }).then((d) => { info = d; }).catch((e) => { problem ||= e; }),
    get("table", { ...query, first: 1, limit: 200 }).then((t) => { table = t; }).catch((e) => { problem = e; }),
  ]);
  if (!screen.isConnected || mine !== opening) return; // the user has moved on
  info = table?.info || info;
  if (!info) {
    page.replaceChildren(h("div.dataset", back, failure(problem, null, () => dataset(page, params))));
    return;
  }
  document.title = `${info.title} - gov`;
  const move = (changes) => adjust("/dataset", { ...params, ...changes });
  const body = h("div.dataset-body");
  const views = { table: () => tablePane(table, query), chart: () => chartPane(table, query, info), about: () => aboutPane(info, table) };
  const tabs = h("div.tabs", { role: "tablist", onkeydown: (event) => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
    if (!step) return;
    const all = [...tabs.children], next = all[(all.indexOf(event.target) + step + all.length) % all.length];
    next.focus();
    next.click();
  } }, [["table", "Table"], ["chart", "Chart"], ["about", "About"]].map(([key, label]) => h("button", { role: "tab", "data-view": key, onclick: () => show(key) }, icon(key === "about" ? "info" : key, 16), label)));
  const show = (name) => {
    for (const tab of tabs.children) {
      tab.setAttribute("aria-selected", tab.dataset.view === name);
      tab.tabIndex = tab.dataset.view === name ? 0 : -1;
    }
    // The address remembers the tab, so choosing another country or reloading stays on it.
    params = { ...params, view: name === "table" ? "" : name };
    history.replaceState(null, "", link("/dataset", params));
    body.replaceChildren(views[name]());
  };
  const source = app.bySource[info.source];
  const picker = info.worldwide ? countryPicker(params, move) : info.files.filter((f) => f.readable).length > 1 && filePicker(info, params, move);
  page.replaceChildren(h("div.dataset", { "data-id": params.id },
    h("header.dataset-head", back,
      h("div.dataset-name", h("h1", { title: info.title }, info.title), h("p.muted", [source?.name, info.publisher !== source?.name && info.publisher, info.updated && `Updated ${day(info.updated)}`].filter(Boolean).join(" · "))),
      h("div.actions", saveButton(info.id), h("a.button", { href: info.url, target: "_blank", rel: "noreferrer noopener" }, icon("link", 16), "Source"),
        table && h("a.button", { href: address("export", query), download: "" }, icon("download", 16), "CSV"),
        table && h("button.primary", { onclick: () => toNotebook(info, params) }, icon("book", 16), "Open in notebook"))),
    (table || picker) && h("div.dataset-bar", table && tabs, picker),
    table ? body : [failure(problem, info, () => dataset(page, params)), aboutPane(info)]));
  if (table) show(views[params.view] ? params.view : "table");
}

function failure(problem, info, retry) {
  const needsKey = problem.kind === "KeyNeeded";
  return h("div.empty", icon(needsKey ? "key" : "warn", 26), h("h2", needsKey ? "This portal needs a free key" : "This dataset did not open"), h("p", problem.message),
    h("div.actions", needsKey ? h("button.primary", { onclick: () => askForKey(problem.key, retry) }, "Add key") : h("button.primary", { onclick: retry }, "Try again"),
      info && h("a.button", { href: info.url, target: "_blank", rel: "noreferrer noopener" }, "See it on the portal")));
}

function countryPicker(params, move) {
  const chosen = (params.countries || "").split(",").filter(Boolean);
  const add = h("select", { "aria-label": "Add a country to compare", onchange: (e) => move({ countries: [...chosen, e.target.value].join(","), continent: "" }) },
    h("option", { value: "" }, chosen.length ? "Compare with" : "Choose a country"), app.countries.filter((c) => !chosen.includes(c.iso3)).map((c) => h("option", { value: c.iso3 }, c.name)));
  const area = h("select", { "aria-label": "Show a whole area", onchange: (e) => move({ countries: "", continent: e.target.value === "World" ? "" : e.target.value }) },
    chosen.length > 0 && h("option", { value: "" }, "Whole area"), ["World", ...app.continents.filter((c) => c !== "Antarctica")].map((c) => h("option", { value: c, selected: !chosen.length && c === (params.continent || "World") }, c === "World" ? "Whole world" : `All of ${c}`)));
  return h("div.compare", chosen.map((code) => h("span.chip", app.byCode[code]?.name || code, h("button", { "aria-label": `Remove ${app.byCode[code]?.name}`, onclick: () => move({ countries: chosen.filter((c) => c !== code).join(",") }) }, icon("close", 13)))), add, area);
}

function filePicker(info, params, move) {
  const files = info.files.map((f, i) => [f, i]).filter(([f]) => f.readable);
  return h("div.compare", h("label.inline", "File", h("select", { onchange: (e) => move({ file: e.target.value }) }, h("option", { value: "" }, `Best match of ${files.length}`),
    files.map(([f, i]) => h("option", { value: i, selected: params.file === String(i) }, `${f.title} (${f.format})`)))));
}

function tablePane(table, query) {
  const view = new TableView(query, table);
  const cut = table.total > table.count && h("span.muted", `First ${format.format(table.count)} rows of a longer file`);
  return h("div.pane", h("div.pane-bar", view.finder, view.count, cut), view.box);
}

function chartPane(table, query, info) {
  const best = table.suggested[0] || { kind: "missing" };
  const choice = { kind: best.kind, x: best.x || "", y: best.y || "", by: best.by || "", how: "" };
  const stage = h("div.stage");
  const bar = h("div.chart-options");
  const keep = h("button", { disabled: true, onclick: () => made && saveDrawing(made.svg, made.title) }, icon("download", 16), "Save chart");
  const actions = h("div.actions", keep, h("button", { onclick: () => toNotebook(info, query, choice) }, icon("book", 16), "Put in notebook"));
  let made, asked, shape;
  // Charts are drawn for the space they get, so labels stay the same size on every screen.
  const room = () => [Math.min(Math.max(stage.clientWidth - 24, 280), 1240), Math.min(Math.max(stage.clientHeight - 24, 300), 720)].map(Math.round);
  const draw = async () => {
    const mine = (asked = {});
    stage.classList.add("busy");
    try {
      const [width, height] = shape = room();
      const answer = await get("chart", { ...query, ...choice, width, height });
      if (mine !== asked) return;
      made = answer;
      stage.replaceChildren(fitted(made.svg));
    } catch (error) {
      if (mine === asked) made = null;
      if (mine === asked) stage.replaceChildren(h("div.empty", icon("chart", 26), h("p", error.message)));
    }
    if (mine !== asked) return;
    stage.classList.remove("busy");
    keep.disabled = !made;
  };
  const uses = { line: ["x", "y", "by"], bar: ["x", "y", "how"], map: ["y", "how"], scatter: ["x", "y", "by"], histogram: ["x"], box: ["y", "by"], donut: ["x", "y", "how"], heatmap: [], missing: [] };
  const names = { x: "Across", y: "Value", by: "Split by", how: "Combine rows" };
  const allowed = (kind, role, c) => role === "by" ? c.kind !== "number" : role === "y" ? c.kind === "number" : kind === "histogram" || kind === "scatter" ? c.kind !== "text" : kind === "line" ? c.kind !== "text" : true;
  const paint = () => {
    const field = (role) => h("label.inline", names[role], h("select", { onchange: (e) => { choice[role] = e.target.value; draw(); } }, h("option", { value: "" }, "Automatic"),
      (role === "how" ? ["latest", "mean", "sum", "median", "min", "max", "count"].map((v) => [v, { latest: "Latest", mean: "Average", sum: "Total", median: "Median", min: "Lowest", max: "Highest", count: "Count rows" }[v]])
        : table.columns.filter((c) => allowed(choice.kind, role, c)).map((c) => [c.name, c.name])).map(([v, label]) => h("option", { value: v, selected: v === choice[role] }, label))));
    bar.replaceChildren(h("div.kinds", { role: "group", "aria-label": "Chart type" }, Object.entries(app.charts).map(([kind, label]) => h("button", { "aria-pressed": kind === choice.kind, onclick: () => pick(kind) }, label))),
      h("div.fields", uses[choice.kind].map(field), actions));
  };
  const pick = (kind) => {
    const hint = table.suggested.find((s) => s.kind === kind) || {};
    Object.assign(choice, { kind, x: hint.x || "", y: hint.y || "", by: hint.by || "", how: "" });
    paint();
    draw();
  };
  paint();
  // The first size arrives as soon as the pane is on the page, and again whenever the window changes.
  const resized = debounce(() => { if (stage.isConnected && String(room()) !== String(shape)) draw(); }, 150);
  new ResizeObserver(() => (shape ? resized() : draw())).observe(stage);
  return h("div.pane", bar, stage);
}

/** A chart fills its pane. One with many rows shrinks a little to fit, then scrolls before it gets hard to read. */
function fitted(svg) {
  const node = drawing(svg);
  node.style.minHeight = `${Math.round(Number(node.getAttribute("viewBox").split(" ")[3]) * 0.78)}px`;
  return node;
}

function aboutPane(info) {
  const row = (name, value) => value && h("div", h("dt", name), h("dd", value));
  return h("div.pane.about", info.description && h("p", info.description), h("dl",
    row("Source", app.bySource[info.source]?.name), row("Publisher", info.publisher), row("Licence", info.licence || "Not stated by the portal"), row("Last updated", info.updated ? day(info.updated) : "Not stated by the portal"),
    row("Category", app.byCategory[info.category]), row("Address", h("a", { href: info.url, target: "_blank", rel: "noreferrer noopener" }, info.url)), row("Dataset id", h("code", info.id)),
    row("Files", info.files.length > 0 && h("ul", info.files.slice(0, 40).map((f) => h("li", h("span.tag.quiet", f.format || "?"), " ", f.title))))));
}

/** The Python that loads a dataset, exactly as someone would write it by hand. */
export function loadCode(info, { countries, continent, file }) {
  const words = info.title.normalize("NFD").toLowerCase().match(/[a-z][a-z0-9]*/g)?.filter((w) => !/^(the|of|and|by|in|for|a|to|at|per|on|total)$/.test(w)).slice(0, 2) || [];
  let name = words.join("_") || "data";
  if (/^(gov|import|class|def|if|is|in|or|not|for|from|with|as|try|while|return|global|pass|raise|del|lambda|none|true|false|list|set|dict|print|str|int|max|min|sum|len|all|any|open|type|id)$/.test(name)) name += "_data";
  const names = (countries || "").split(",").filter(Boolean).map((c) => app.byCode[c]?.name || c);
  const options = [JSON.stringify(info.id)];
  if (info.worldwide && names.length) options.push(`country=${names.length === 1 ? JSON.stringify(names[0]) : `[${names.map((n) => JSON.stringify(n)).join(", ")}]`}`);
  else if (info.worldwide && continent) options.push(`continent=${JSON.stringify(continent)}`);
  if (file) options.push(`file=${file}`);
  return { name, code: `${name} = gov.load(${options.join(", ")})\n${name}` };
}

export function chartCode(name, { kind, ...columns }) {
  const options = Object.entries(columns).filter(([, v]) => v).map(([k, v]) => `, ${k}=${JSON.stringify(v)}`);
  return `gov.chart(${name}, ${JSON.stringify(kind)}${options.join("")})`;
}

async function toNotebook(info, params, choice) {
  try {
    const { name, code } = loadCode(info, params);
    const title = info.title.replace(/[<>:"/\\|?*\u0000-\u001f]+/g, " ").slice(0, 60).trim();
    const made = await post("notebooks/create", { name: title || "Untitled" });
    const facts = `# ${info.title}\n\nSource: [${app.bySource[info.source]?.name}](${info.url})${info.licence ? `. Licence: ${info.licence}` : ""}`;
    const cells = [{ cell_type: "markdown", source: facts }, { cell_type: "code", source: `import gov\n\n${code}` }, { cell_type: "code", source: choice ? chartCode(name, choice) : `gov.chart(${name})` }];
    await post("notebook/save", { name: made.name, cells });
    go("/notebook", { name: made.name, run: "all" });
  } catch (error) {
    toast(error.message, "error");
  }
}
