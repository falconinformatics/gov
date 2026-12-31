import { get } from "./api.js";
import { accountDialog, askForKey, signOut } from "./account.js";
import { dataset } from "./dataset.js";
import { h, icon } from "./dom.js";
import { explore, leaveExplore } from "./explore.js";
import { notebooks, portals, saved } from "./lists.js";
import { closeNotebook, notebook } from "./notebook.js";
import { app, onAccount, readAddress, setStart } from "./state.js";
import { startTooltips } from "./svg.js";

const PAGES = { "/": explore, "/notebooks": notebooks, "/notebook": notebook, "/saved": saved, "/portals": portals, "/dataset": dataset };
const TABS = [["/", "Explore", "globe"], ["/notebooks", "Notebooks", "book"], ["/saved", "Saved", "star"], ["/portals", "Portals", "grid"]];
const OWNER = { "/dataset": "/", "/notebook": "/notebooks" };

function paintBar() {
  const { path } = readAddress();
  const menu = h("div.menu", { hidden: true },
    app.user ? [h("p", "Signed in as ", h("b", app.user)), h("button", { onclick: signOut }, "Sign out")] : h("button", { onclick: () => accountDialog() }, icon("user", 16), "Sign in or create account"),
    h("button", { onclick: () => askForKey("data_gov_in") }, icon("key", 16), "Key for data.gov.in"), h("p.muted", `gov ${app.version}`), h("a", { href: "https://falconinformatics.com", target: "_blank", rel: "noreferrer noopener" }, "Falcon Informatics"));
  const button = h("button.account", { "aria-haspopup": "true", "aria-expanded": "false" }, icon("user"), h("span", app.user || "Guest"), icon("down", 14));
  const toggle = (open) => { menu.hidden = !open; button.setAttribute("aria-expanded", open); };
  button.onclick = (event) => { event.stopPropagation(); toggle(menu.hidden); };
  document.onclick = () => toggle(false);
  menu.onkeydown = button.onkeydown = (event) => { if (event.key === "Escape" && !menu.hidden) { toggle(false); button.focus(); } };
  document.getElementById("bar").replaceChildren(h("a.brand", { href: "#/" }, h("img", { src: "/img/gov.svg", alt: "gov", height: 25 })),
    h("nav", { "aria-label": "Main" }, TABS.map(([to, name, sign]) => h("a", { href: `#${to}`, "aria-current": (OWNER[path] || path) === to ? "page" : null }, icon(sign, 17), h("span", name)))), h("div.account-box", button, menu));
}

/** "/" jumps to the search box of the page, as on most sites with a lot to search. */
function searchKey(event) {
  if (event.key !== "/" || event.ctrlKey || event.metaKey || event.altKey || event.target.closest("input, textarea, select, dialog, .book")) return;
  const box = document.querySelector("#page input[type=search]");
  if (box) { event.preventDefault(); box.focus(); box.select(); }
}

async function show() {
  document.getElementById("tip").hidden = true;
  leaveExplore();
  await closeNotebook();
  const { path, params } = readAddress();
  const page = document.getElementById("page");
  page.scrollTop = 0;
  page.className = path === "/notebook" ? "fixed" : "";
  paintBar();
  const tab = TABS.find(([to]) => to === path);
  document.title = tab && path !== "/" ? `${tab[1]} - gov` : "gov";
  await (PAGES[path] || explore)(page, params);
}

async function begin() {
  startTooltips();
  try {
    setStart(await get("start"));
  } catch (error) {
    document.getElementById("page").replaceChildren(h("div.empty", icon("warn", 26), h("h2", "gov did not start"), h("p", error.message)));
    return;
  }
  onAccount(() => { paintBar(); if (readAddress().path === "/saved") show(); });
  addEventListener("hashchange", show);
  addEventListener("keydown", searchKey);
  show();
  if (!app.user && !localStorage.getItem("gov-welcomed")) accountDialog(true);
  localStorage.setItem("gov-welcomed", "1");
}
begin();
