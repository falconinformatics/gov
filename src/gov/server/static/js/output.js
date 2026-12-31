import { chartCode } from "./dataset.js";
import { format, h, icon } from "./dom.js";
import { markdown } from "./markdown.js";
import { app } from "./state.js";
import { drawing, saveDrawing } from "./svg.js";
import { cell } from "./table.js";

const TABLE = "application/vnd.gov.table+json";
// Terminal colour codes, which many libraries print.
const plain = (text) => text.replace(/\u001b\[[\d;]*[A-Za-z]/g, "");

/** Draw one saved notebook output. onChart is given the code for a chart of a table. */
export function output(item, code, onChart) {
  if (item.output_type === "stream") return h("pre.stream", { class: item.name }, plain(item.text));
  if (item.output_type === "error") return h("div.error", h("b", `${item.ename}${item.evalue ? `: ${item.evalue}` : ""}`), item.traceback?.length > 1 && h("details", h("summary", "Details"), h("pre", plain(item.traceback.join("\n")))));
  const data = item.data || {};
  if (data[TABLE]) return tableOutput(data[TABLE], code, onChart);
  if (data["image/svg+xml"]) {
    const node = drawing(data["image/svg+xml"]);
    if (node) return h("div.figure", node, h("button.icon", { title: "Save chart", "aria-label": "Save chart", onclick: () => saveDrawing(data["image/svg+xml"], "chart") }, icon("download", 16)));
  }
  for (const kind of ["image/png", "image/jpeg"]) if (data[kind]) return h("img.picture", { src: `data:${kind};base64,${data[kind].replace(/\s/g, "")}`, alt: "Picture made by this cell" });
  if (data["text/markdown"]) return markdown(data["text/markdown"]);
  // Other libraries' HTML goes in a locked frame: it can be looked at but cannot run scripts here.
  if (data["text/html"]) return h("iframe.html", { sandbox: "", title: "Output", srcdoc: `<style>body{font:13px "Segoe UI",sans-serif;color:#1B2B38;margin:4px}table{border-collapse:collapse}td,th{padding:4px 10px;border-bottom:1px solid #DCE4EB;text-align:right}</style>${data["text/html"]}` });
  return h("pre", data["text/plain"] || "");
}

function tableOutput(table, code, onChart) {
  const last = code.trim().split("\n").pop().trim();
  const name = /^[A-Za-z_]\w*$/.test(last) ? last : "_";
  const kinds = table.columns.map((_, i) => (table.rows.every((r) => r[i] === null || (Number.isInteger(r[i]) && r[i] > 1000 && r[i] < 2500)) ? "time" : ""));
  const shown = table.rows.length < table.total ? `First ${format.format(table.rows.length)} of ${format.format(table.total)} rows` : `${format.format(table.total)} rows`;
  return h("div.table-output", h("div.grid-box", { tabindex: 0, role: "region", "aria-label": "Table" }, h("table.grid.auto", h("thead", h("tr", table.columns.map((c, i) => h("th", { class: table.rows.some((r) => typeof r[i] === "number") ? "number" : "" }, h("span", c))))), h("tbody", table.rows.map((r) => h("tr", r.map((v, i) => cell(v, kinds[i]))))))),
    h("div.table-foot", h("span.muted", `${shown}, ${table.columns.length} columns`), onChart && !table.columns.includes("id") && h("label.inline", icon("chart", 16), h("select", { "aria-label": "Chart this table", onchange: (e) => { const kind = e.target.value; e.target.value = ""; onChart(chartCode(name, { kind })); } },
      h("option", { value: "" }, "Chart this table"), Object.entries(app.charts).map(([kind, label]) => h("option", { value: kind }, label))))));
}
