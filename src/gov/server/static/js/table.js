import { get } from "./api.js";
import { debounce, format, h, toast } from "./dom.js";

const ROW = 32, CHUNK = 200;

export function cell(value, kind) {
  if (value === null) return h("td.none", "");
  if (typeof value !== "number") return h("td", { title: String(value).length > 40 ? value : null }, String(value));
  const text = kind === "time" ? String(value) : Number.isInteger(value) ? format.format(value) : value.toLocaleString("en", { maximumSignificantDigits: 8 });
  return h("td.number", text);
}

/** A spreadsheet view that fills its pane and only draws the rows on screen, so 300,000 rows scroll like 30. */
export class TableView {
  constructor(query, first) {
    this.query = query;
    this.columns = first.columns;
    this.view = { find: "", sort: "", descending: "" };
    this.reset(first);
    this.head = h("tr");
    this.body = h("tbody");
    this.before = h("div");
    this.after = h("div");
    this.widths = this.columns.map((c, i) => {
      const longest = Math.max(c.name.length + 3, ...first.rows.slice(0, 60).map((r) => (r[i] === null ? 0 : c.kind === "number" ? format.format(r[i]).length : String(r[i]).length)));
      return Math.min(Math.max(longest * 7.6 + 26, 84), 340);
    });
    const width = this.widths.reduce((a, b) => a + b, 64);
    this.grid = h("table.grid", { style: `width:max(${width}px, 100%)` }, h("colgroup", h("col", { style: "width:64px" }), this.widths.map((w) => h("col", { style: `width:${w}px` })), h("col")), h("thead", this.head), this.body);
    this.box = h("div.grid-box", { tabindex: 0, role: "region", "aria-label": "Data table" }, h("div", { style: `min-width:${width}px` }, this.before, this.grid, this.after));
    this.box.addEventListener("scroll", () => requestAnimationFrame(() => this.draw()));
    new ResizeObserver(() => this.draw()).observe(this.box);
    this.count = h("span.muted");
    this.finder = h("input", { type: "search", placeholder: "Find in table", "aria-label": "Find in table", oninput: debounce((event) => this.change({ find: event.target.value.trim() }), 300) });
    this.paintHead();
    this.paintCount();
  }

  reset(page) {
    this.chunks = new Map([[0, page.rows]]);
    this.matching = page.matching;
    this.drawn = "";
  }

  async change(changes) {
    Object.assign(this.view, changes);
    const asked = (this.asked = {});
    try {
      const page = await get("table", { ...this.query, ...this.view, limit: CHUNK });
      if (asked !== this.asked) return;
      this.reset(page);
      this.box.scrollTop = 0;
      this.paintHead();
      this.paintCount();
      this.draw();
    } catch (error) {
      toast(error.message, "error");
    }
  }

  paintCount() {
    this.count.textContent = this.view.find ? `${format.format(this.matching)} matching rows` : `${format.format(this.matching)} rows, ${this.columns.length} columns`;
  }

  paintHead() {
    this.head.replaceChildren(h("th.index", ""), ...this.columns.map((c) => {
      const active = this.view.sort === c.name, down = this.view.descending === "1";
      const next = !active ? { sort: c.name, descending: "" } : down ? { sort: "", descending: "" } : { sort: c.name, descending: "1" };
      return h("th", { class: c.kind, "aria-sort": active ? (down ? "descending" : "ascending") : null }, h("button", { onclick: () => this.change(next), title: `${c.name}: click to sort` }, h("span", c.name), active && h("i", down ? "▼" : "▲")));
    }), h("th.rest", { "aria-hidden": "true" }));
  }

  draw() {
    const height = this.box.clientHeight;
    if (!height) return;
    const first = Math.max(0, Math.floor(this.box.scrollTop / ROW) - 10);
    const last = Math.min(this.matching, first + Math.ceil(height / ROW) + 20);
    const rows = [];
    let missing = false;
    for (let i = first; i < last; i += 1) {
      const chunk = this.chunks.get(Math.floor(i / CHUNK));
      if (!chunk) { this.fetch(Math.floor(i / CHUNK)); missing = true; }
      rows.push([i, Array.isArray(chunk) ? chunk[i % CHUNK] : null]);
    }
    const key = `${first}-${last}-${missing}`;
    if (key === this.drawn && !missing) return;
    this.drawn = key;
    this.before.style.height = `${first * ROW}px`;
    this.after.style.height = `${Math.max(0, this.matching - last) * ROW}px`;
    this.body.replaceChildren(...rows.map(([i, row]) => h("tr", h("td.index", format.format(i + 1)), row ? row.map((v, c) => cell(v, this.columns[c].kind)) : this.columns.map(() => h("td.wait", "")), h("td.rest", { "aria-hidden": "true" }))));
  }

  async fetch(chunk) {
    const chunks = this.chunks;
    chunks.set(chunk, "loading");
    try {
      const page = await get("table", { ...this.query, ...this.view, offset: chunk * CHUNK, limit: CHUNK });
      chunks.set(chunk, page.rows);
    } catch (error) {
      chunks.delete(chunk);
      toast(error.message, "error");
      return;
    }
    if (chunks === this.chunks) { this.drawn = ""; this.draw(); }
  }
}
