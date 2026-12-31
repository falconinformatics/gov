import { get } from "./api.js";
import { day, format, h, icon } from "./dom.js";
import { app, isSaved, link, toggleSaved } from "./state.js";

const PAGE = 20;

/** Searches every source for a place at the same time and keeps the answers. */
export class Search {
  constructor(scope, onChange) {
    this.scope = scope;
    this.onChange = onChange;
    this.sources = [];
    this.stopper = new AbortController();
  }

  async start() {
    if (!this.sources.length) {
      const keys = await get("sources", this.scope, this.stopper.signal);
      this.sources = keys.map((key) => ({ key, state: "waiting", total: 0, items: [] }));
    }
    this.onChange();
    // The browser allows six connections; leave one for the rest of the page.
    const queue = this.sources.filter((s) => s.state === "waiting");
    await Promise.all(Array.from({ length: 5 }, async () => { while (queue.length) await this.ask(queue.shift()); }));
  }

  async ask(source) {
    source.state = "waiting";
    try {
      const page = await get("search", { ...this.scope, source: source.key, limit: PAGE, offset: source.items.length }, this.stopper.signal);
      const known = new Set(source.items.map((d) => d.id));
      const fresh = page.items.filter((d) => !known.has(d.id));
      source.items.push(...fresh);
      source.total = fresh.length ? Math.max(page.total, source.items.length) : source.items.length;
      source.state = "done";
    } catch (error) {
      if (error.name === "AbortError") return;
      source.state = "failed";
      source.problem = error.message;
    }
    this.onChange();
  }

  more(key) {
    return Promise.all(this.sources.filter((s) => (!key || s.key === key) && s.state === "done" && s.items.length < s.total).map((s) => this.ask(s)));
  }

  stop() { this.stopper.abort(); }

  /** Carry on after stop(): answers already here stay, and only unanswered sources are asked. */
  resume(onChange) {
    this.onChange = onChange;
    this.stopper = new AbortController();
    return this;
  }

  /**
   * Sources take turns, so one large portal does not bury the others. When browsing without
   * words or a category, each turn takes the subject shown least so far.
   */
  items(key) {
    if (key) return this.sources.find((s) => s.key === key)?.items || [];
    const vary = !this.scope.q && !this.scope.category;
    const shown = {}, out = [];
    // One page at a time, so "Show more" adds to the end and never reorders what is on screen.
    for (let start = 0; this.sources.some((s) => start < s.items.length); start += PAGE) {
      const waiting = this.sources.map((s) => s.items.slice(start, start + PAGE));
      while (waiting.some((items) => items.length)) {
        for (const items of waiting) {
          if (!items.length) continue;
          const counts = items.slice(0, vary ? 8 : 1).map((d) => shown[d.category] || 0);
          const [chosen] = items.splice(counts.indexOf(Math.min(...counts)), 1);
          shown[chosen.category] = (shown[chosen.category] || 0) + 1;
          out.push(chosen);
        }
      }
    }
    return out;
  }

  get total() { return this.sources.reduce((sum, s) => sum + s.total, 0); }
  get busy() { return this.sources.some((s) => s.state === "waiting"); }
}

export function saveButton(id) {
  const button = h("button.icon.save", { "aria-label": "Save dataset", title: "Save dataset" }, icon("star"));
  const paint = () => button.setAttribute("aria-pressed", isSaved(id));
  button.onclick = async (event) => { event.preventDefault(); event.stopPropagation(); await toggleSaved(id); paint(); };
  paint();
  return button;
}

/** One dataset in a list. With onPick it is a button, otherwise a link to the dataset page. */
export function resultRow(d, countries, onPick) {
  const source = app.bySource[d.source];
  const where = d.place || (d.country && app.byCode[d.country]?.name) || (d.worldwide ? "Worldwide" : "");
  const facts = [source?.name, d.publisher !== source?.name && d.publisher, where, d.updated && `Updated ${day(d.updated)}`].filter(Boolean);
  const body = [
    h("span.result-title", d.title),
    d.description && d.description !== d.title && h("span.result-text", d.description),
    h("span.result-facts", facts.map((f) => h("span", f))),
  ];
  const tags = h("span.result-tags", d.category !== "other" && h("span.tag", app.byCategory[d.category]), !d.opens && h("span.tag.quiet", { title: "This dataset has no file gov can open as a table" }, "Listing only"));
  if (onPick) return h("li.result", h("button.result-main", { onclick: () => onPick(d), disabled: !d.opens }, body, tags));
  return h("li.result", h("a.result-main", { href: link("/dataset", { id: d.id, countries: d.worldwide ? countries : "" }) }, body, tags), saveButton(d.id));
}

export function sourceList(search, chosen, onChoose) {
  const row = (key, name, count, about, state) => h("li", h("button.pick", { "aria-pressed": chosen === key, onclick: () => onChoose(key), title: about || "" }, h("span", name),
    state === "waiting" ? h("span.spinner.small") : state === "failed" ? h("span.failed", icon("warn", 14)) : h("span.count", format.format(count))));
  return h("ul.picks", row("", "All sources", search.total, "", search.sources.length && !search.busy ? "done" : "waiting"),
    search.sources.map((s) => row(s.key, app.bySource[s.key].name, s.total, s.problem || app.bySource[s.key].about, s.state)));
}
