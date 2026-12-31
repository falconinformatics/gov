import { get, post, stream } from "./api.js";
import { loadCode } from "./dataset.js";
import { debounce, dialog, h, icon, loading, toast } from "./dom.js";
import { markdown } from "./markdown.js";
import { output } from "./output.js";
import { highlight } from "./python.js";
import { Search, resultRow } from "./results.js";
import { app, link, readAddress } from "./state.js";

let open = null;

/** Save before leaving the page. */
export async function closeNotebook() {
  const leaving = open;
  open = null;
  leaving?.panel?.stop();
  if (leaving?.dirty) await leaving.save();
}
addEventListener("beforeunload", (event) => { if (open?.dirty) { open.save(); event.preventDefault(); } });

export async function notebook(page, params) {
  page.replaceChildren(loading("Opening the notebook"));
  try {
    const file = await get("notebook", { name: params.name });
    const now = readAddress(); // the same address can be written in more than one way
    if (now.path !== "/notebook" || now.params.name !== params.name) return;
    open = new Notebook(page, file);
    document.title = `${file.name.replace(/\.ipynb$/, "")} - gov`;
    if (params.run === "all") {
      history.replaceState(null, "", link("/notebook", { name: file.name }));
      open.runAll();
    }
  } catch (error) {
    page.replaceChildren(h("div.empty", icon("warn", 26), h("h2", "This notebook did not open"), h("p", error.message), h("a.button", { href: "#/notebooks" }, "All notebooks")));
  }
}

let counter = 0;

class Cell {
  constructor(book, { cell_type: kind = "code", source = "", outputs = [], execution_count: count = null, metadata = {}, id } = {}) {
    Object.assign(this, { book, kind, source, outputs, count, metadata, id: id || `c${Date.now().toString(36)}${(counter += 1)}`, running: false });
    this.root = h("section.cell", { tabindex: -1 });
    this.root.addEventListener("focusin", () => book.select(this));
    this.paint();
  }

  paint() {
    this.paper = h("pre.paper", { "aria-hidden": "true" });
    this.input = h("textarea", { spellcheck: this.kind === "markdown", rows: 1, value: this.source, "aria-label": this.kind === "code" ? "Python code" : "Text", autocapitalize: "off", autocomplete: "off",
      oninput: () => { this.source = this.input.value; this.colour(); this.book.changed(); }, onkeydown: (event) => this.key(event) });
    this.editor = h("div.editor", this.paper, this.input);
    this.mark = h("div.count");
    this.results = h("div.outputs");
    this.root.className = `cell ${this.kind}`;
    this.root.replaceChildren(h("div.gutter", this.mark, this.kind === "code" && h("button.icon.run", { title: "Run (Shift+Enter)", "aria-label": "Run cell", tabindex: -1, onclick: () => this.run() }, icon("play", 15))), h("div.cell-body", this.editor, this.results));
    this.colour();
    this.paintCount();
    if (this.kind === "markdown") this.preview(Boolean(this.source.trim()));
    else this.paintOutputs();
  }

  colour() {
    if (this.kind === "code") this.paper.replaceChildren(...highlight(this.source));
    else this.paper.textContent = `${this.source}\n`;
  }

  paintCount() { this.mark.textContent = this.kind === "code" ? `[${this.running ? "*" : this.count ?? " "}]` : ""; }

  preview(on) {
    this.editor.hidden = on;
    this.results.replaceChildren(...(on ? [Object.assign(markdown(this.source), { ondblclick: () => this.edit() })] : []));
  }

  edit() {
    if (this.kind === "markdown") this.preview(false);
    this.input.focus();
  }

  paintOutputs() {
    this.results.replaceChildren(...this.outputs.map((o) => output(o, this.source, (code) => {
      const chart = this.book.insert(this, { source: code });
      chart.run().then(() => chart.root.scrollIntoView({ block: "nearest", behavior: "smooth" }));
    })));
  }

  async run() {
    if (this.kind === "markdown") { this.preview(true); return true; }
    if (!this.source.trim() || this.running) return true;
    this.running = true;
    this.outputs = [];
    this.root.classList.add("running");
    this.paintCount();
    this.book.paintStatus();
    this.results.replaceChildren(h("div.working", h("span.spinner.small"), "Running"));
    let ok = false;
    try {
      await stream("kernel/run", { name: this.book.name, code: this.source }, (m) => {
        if (m.type === "done") { ok = m.ok; this.count = m.count; return; }
        const last = this.outputs[this.outputs.length - 1];
        if (m.type === "stream" && last?.output_type === "stream" && last.name === m.name) last.text += m.text;
        else if (m.type === "stream") this.outputs.push({ output_type: "stream", name: m.name, text: m.text });
        else if (m.type === "error") this.outputs.push({ output_type: "error", ename: m.ename, evalue: m.evalue, traceback: m.traceback });
        else this.outputs.push({ output_type: m.type === "result" ? "execute_result" : "display_data", data: m.data, metadata: {}, ...(m.type === "result" && { execution_count: null }) });
        this.later ||= requestAnimationFrame(() => { this.later = null; this.paintOutputs(); });
      });
    } catch (error) {
      this.outputs.push({ output_type: "error", ename: "gov", evalue: error.message, traceback: [] });
    }
    for (const o of this.outputs) if (o.output_type === "execute_result") o.execution_count = this.count;
    this.running = false;
    this.root.classList.remove("running");
    this.paintCount();
    this.paintOutputs();
    this.book.changed();
    this.book.paintStatus();
    return ok;
  }

  key(event) {
    const { input } = this;
    const { selectionStart: start, selectionEnd: end, value } = input;
    if (event.key === "Enter" && (event.shiftKey || event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      this.run();
      if (event.shiftKey) this.book.after(this);
    } else if (event.key === "Escape") {
      event.preventDefault();
      if (this.kind === "markdown" && this.source.trim()) this.preview(true);
      this.root.focus();
    } else if (event.key === "Tab" && this.kind === "code" && !event.shiftKey && !event.ctrlKey) {
      event.preventDefault();
      const line = value.lastIndexOf("\n", start - 1) + 1;
      if (start === end) document.execCommand("insertText", false, " ".repeat(4 - ((start - line) % 4)));
      else { input.setSelectionRange(line, end); document.execCommand("insertText", false, value.slice(line, end).replace(/^/gm, "    ")); }
    } else if (event.key === "Enter" && this.kind === "code") {
      event.preventDefault();
      const line = value.slice(value.lastIndexOf("\n", start - 1) + 1, start);
      document.execCommand("insertText", false, `\n${line.match(/^\s*/)[0]}${/:\s*(#.*)?$/.test(line) ? "    " : ""}`);
    }
  }

  toJSON() {
    const { kind, source, outputs, count, metadata, id } = this;
    return { cell_type: kind, source, metadata, id, ...(kind === "code" && { outputs, execution_count: count }) };
  }
}

class Notebook {
  constructor(page, file) {
    Object.assign(this, { name: file.name, metadata: file.metadata, dirty: false });
    this.list = h("div.cells");
    this.status = h("span.status");
    this.saved = h("span.muted", "Saved");
    this.title = h("input.title", { value: this.stem, "aria-label": "Notebook name", onchange: () => this.rename(), onkeydown: (e) => { if (e.key === "Enter") e.target.blur(); } });
    this.side = h("aside.data-panel", { hidden: true, "aria-label": "Add data" });
    const tool = (sign, label, run, text) => h("button", { class: text ? "" : "icon", title: label, "aria-label": label, onclick: run }, icon(sign, 17), text);
    this.kindBox = h("select", { "aria-label": "Cell type", onchange: (e) => this.convert(e.target.value) }, h("option", { value: "code" }, "Code"), h("option", { value: "markdown" }, "Text"));
    page.replaceChildren(h("div.book", h("div.book-head", this.title, this.saved, this.status),
      h("div.toolbar", { role: "toolbar", "aria-label": "Notebook" }, h("button.primary", { onclick: () => this.togglePanel() }, icon("data", 17), "Add data"), h("i"),
        tool("plus", "Add cell below (B)", () => this.insert(this.current).edit()), tool("up", "Move cell up", () => this.shift(-1)), tool("lower", "Move cell down", () => this.shift(1)), tool("trash", "Delete cell (D D)", () => this.remove()), h("i"),
        tool("play", "Run cell (Shift+Enter)", () => { const c = this.current; c.run(); this.after(c); }), tool("stop", "Stop", () => this.call("kernel/interrupt")), tool("restart", "Restart Python", () => this.restart()), tool("fast", "Run all cells", () => this.runAll(), "Run all"), h("i"), this.kindBox,
        h("button.text.keys", { onclick: shortcuts }, "Shortcuts")),
      h("div.book-body", h("div.scroll", this.list, h("div.adders", h("button", { onclick: () => this.insert(this.cells.at(-1)).edit() }, icon("plus", 15), "Code"), h("button", { onclick: () => this.insert(this.cells.at(-1), { cell_type: "markdown" }).edit() }, icon("plus", 15), "Text"))), this.side)));
    this.cells = (file.cells.length ? file.cells : [{}]).map((c) => new Cell(this, c));
    this.list.append(...this.cells.map((c) => c.root));
    this.list.addEventListener("keydown", (event) => this.command(event));
    this.autosave = debounce(() => this === open && this.dirty && this.save(), 1500);
    this.select(this.cells[0]);
    this.paintStatus();
  }

  get stem() { return this.name.replace(/\.ipynb$/, ""); }

  select(cell) {
    this.current?.root.classList.remove("selected");
    this.current = cell;
    cell.root.classList.add("selected");
    this.kindBox.value = cell.kind;
  }

  changed() { this.dirty = true; this.saved.textContent = "Saving"; this.autosave(); }

  async save() {
    this.dirty = false;
    try {
      await post("notebook/save", { name: this.name, cells: this.cells, metadata: this.metadata });
      if (!this.dirty) this.saved.textContent = "Saved";
    } catch (error) {
      this.dirty = true;
      this.saved.textContent = "Not saved";
      toast(error.message, "error");
    }
  }

  async rename() {
    const wanted = this.title.value.trim();
    if (wanted === this.stem) return;
    try {
      if (this.dirty) await this.save();
      this.name = (await post("notebook/rename", { name: this.name, to: wanted })).name;
      history.replaceState(null, "", link("/notebook", { name: this.name }));
      document.title = `${this.stem} - gov`;
    } catch (error) { toast(error.message, "error"); }
    this.title.value = this.stem;
  }

  paintStatus() {
    const busy = this.cells?.some((c) => c.running);
    this.status.replaceChildren(h("span.dot", { class: busy ? "busy" : "" }), busy ? "Python is busy" : "Python is ready");
  }

  insert(near, cell = {}, before = false) {
    const made = new Cell(this, cell);
    const at = this.cells.indexOf(near) + (before ? 0 : 1);
    this.cells.splice(at, 0, made);
    if (near) near.root[before ? "before" : "after"](made.root); else this.list.append(made.root);
    this.select(made);
    this.changed();
    return made;
  }

  after(cell) {
    const next = this.cells[this.cells.indexOf(cell) + 1];
    if (!next) this.insert(cell).edit();
    else { this.select(next); next.root.focus({ preventScroll: true }); next.root.scrollIntoView({ block: "nearest" }); }
  }

  shift(way) {
    const at = this.cells.indexOf(this.current), to = at + way;
    if (to < 0 || to >= this.cells.length) return;
    this.cells[to].root[way < 0 ? "before" : "after"](this.current.root);
    [this.cells[at], this.cells[to]] = [this.cells[to], this.cells[at]];
    this.changed();
  }

  remove() {
    const cell = this.current, at = this.cells.indexOf(cell);
    if (cell.running) { toast("Stop this cell before deleting it", "error"); return; }
    this.undo = [cell, at];
    this.cells.splice(at, 1);
    cell.root.remove();
    if (!this.cells.length) this.insert(null);
    const next = this.cells[Math.min(at, this.cells.length - 1)];
    this.select(next);
    next.root.focus();
    this.changed();
  }

  restore() {
    if (!this.undo) return;
    const [cell, at] = this.undo;
    this.undo = null;
    this.cells.splice(at, 0, cell);
    if (this.cells[at + 1]) this.cells[at + 1].root.before(cell.root); else this.list.append(cell.root);
    this.select(cell);
    cell.root.focus();
    this.changed();
  }

  convert(kind) {
    const cell = this.current;
    if (cell.kind === kind || cell.running) return;
    Object.assign(cell, { kind, outputs: [], count: null });
    cell.paint();
    this.select(cell);
    cell.edit();
    this.changed();
  }

  /** Single keys work when a cell is selected but not being typed in, as in Jupyter. */
  command(event) {
    if (event.target !== this.current?.root || event.ctrlKey || event.metaKey || event.altKey) {
      if (event.target === this.current?.root && event.key === "Enter") { event.preventDefault(); this.current.run(); }
      return;
    }
    const at = this.cells.indexOf(this.current);
    const focus = (cell) => cell && (this.select(cell), cell.root.focus());
    const twice = event.key === "d" && this.lastKey === "d" && event.timeStamp - this.lastTime < 800;
    const actions = { a: () => focus(this.insert(this.current, {}, true)), b: () => focus(this.insert(this.current)), m: () => { this.convert("markdown"); this.current.root.focus(); }, y: () => { this.convert("code"); this.current.root.focus(); }, z: () => this.restore(),
      ArrowUp: () => focus(this.cells[at - 1]), ArrowDown: () => focus(this.cells[at + 1]), k: () => focus(this.cells[at - 1]), j: () => focus(this.cells[at + 1]), d: () => twice && this.remove(),
      Enter: () => { if (event.shiftKey) { const c = this.current; c.run(); this.after(c); } else this.current.edit(); } };
    if (actions[event.key]) { event.preventDefault(); actions[event.key](); }
    this.lastKey = twice ? "" : event.key;
    this.lastTime = event.timeStamp;
  }

  async runAll() { for (const cell of [...this.cells]) if (!(await cell.run())) break; }
  async call(name) { try { await post(name, { name: this.name }); } catch (error) { toast(error.message, "error"); } }
  async restart() { await this.call("kernel/restart"); toast("Python restarted. Earlier variables are gone"); this.paintStatus(); }

  togglePanel() {
    this.side.hidden = !this.side.hidden;
    if (this.side.hidden || this.side.childElementCount) return;
    const words = h("input", { type: "search", placeholder: "Population, rainfall, budget", "aria-label": "Search datasets" });
    const where = h("select", { "aria-label": "Country" }, h("option", { value: "" }, "Whole world"), app.countries.map((c) => h("option", { value: c.iso3 }, c.name)));
    const list = h("div");
    const start = () => {
      this.panel?.stop();
      const mine = this.panel = new Search({ q: words.value.trim(), country: where.value }, debounce(() => {
        if (mine !== this.panel) return;
        const items = mine.items().slice(0, 60);
        list.replaceChildren(items.length ? h("ul.result-list", items.map((d) => resultRow(d, "", (chosen) => this.addData(chosen, where.value)))) : mine.busy ? loading("Searching") : h("p.muted", "Nothing found. Try other words."));
      }, 60));
      list.replaceChildren(loading("Searching"));
      mine.start().catch((error) => error.name !== "AbortError" && list.replaceChildren(h("p.problem", error.message)));
    };
    this.side.append(h("header", h("h2", "Add data"), h("button.icon", { "aria-label": "Close", onclick: () => { this.side.hidden = true; } }, icon("close"))), h("form", { onsubmit: (e) => { e.preventDefault(); start(); } }, words, where, h("button.primary", "Search")), list);
    where.onchange = start;
    words.focus();
    start();
  }

  addData(info, country) {
    const { code } = loadCode(info, { countries: info.worldwide ? country : "" });
    const empty = this.current.kind === "code" && !this.current.source.trim() && !this.current.running;
    const cell = empty ? this.current : this.insert(this.current);
    // gov is ready to use here, but the same file should also run in Jupyter.
    const imported = this.cells.some((c) => /^\s*(import gov\b|from gov\b)/m.test(c.source));
    cell.source = imported ? code : `import gov\n\n${code}`;
    cell.paint();
    cell.run();
    cell.root.scrollIntoView({ block: "center" });
  }
}

function shortcuts() {
  const rows = [["Shift + Enter", "Run the cell and go to the next"], ["Ctrl + Enter", "Run the cell"], ["Esc", "Leave typing"], ["Enter", "Start typing"], ["A / B", "Add a cell above / below"], ["D D", "Delete the cell"], ["Z", "Undo delete"], ["M / Y", "Change to text / code"], ["↑ / ↓", "Move between cells"]];
  dialog("Shortcuts", h("p.muted", "The same keys as Jupyter. Single letters work after pressing Esc."), h("table.keys-table", rows.map(([k, what]) => h("tr", h("th", h("kbd", k)), h("td", what)))));
}

