import { post } from "./api.js";
import { toast } from "./dom.js";

/** Facts loaded once at the start: countries, categories, sources, the user and their saved datasets. */
export const app = { byCode: {}, bySource: {}, saved: [], user: null };

const listeners = new Set();
export const onAccount = (run) => listeners.add(run);

export function setStart(data) {
  Object.assign(app, data);
  app.byCode = Object.fromEntries(data.countries.map((c) => [c.iso3, c]));
  app.bySource = Object.fromEntries(data.sources.map((s) => [s.key, s]));
  app.byCategory = Object.fromEntries(data.categories.map((c) => [c.key, c.name]));
}

export function setAccount({ user, saved }) {
  app.user = user;
  app.saved = saved;
  listeners.forEach((run) => run());
}

export const isSaved = (id) => app.saved.some((d) => d.id === id);

export async function toggleSaved(id) {
  try {
    app.saved = await post(isSaved(id) ? "saved/remove" : "saved/add", { id });
  } catch (error) {
    toast(error.message, "error");
  }
}

/** The address after # holds the whole state of a page, so Back, bookmarks and reload all work. */
export function readAddress() {
  const [path, query] = (location.hash.slice(1) || "/").split("?");
  return { path, params: Object.fromEntries(new URLSearchParams(query)) };
}

export function link(path, params = {}) {
  const query = new URLSearchParams(Object.entries(params).filter(([, v]) => v)).toString();
  return `#${path}${query ? `?${query}` : ""}`;
}
export const go = (path, params) => { location.hash = link(path, params); };
/** Change a setting of the page without adding a step to Back. */
export const adjust = (path, params) => location.replace(link(path, params));
