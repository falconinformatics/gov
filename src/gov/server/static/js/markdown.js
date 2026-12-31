import { h } from "./dom.js";

/** The everyday part of Markdown, built as nodes so a shared notebook cannot inject markup. */
export function markdown(source) {
  const out = h("div.prose");
  const lines = source.replace(/\r/g, "").split("\n");
  let i = 0;
  const take = (test) => { const got = []; while (i < lines.length && test(lines[i])) got.push(lines[i++]); return got; };
  while (i < lines.length) {
    const line = lines[i];
    let m;
    if (!line.trim()) i += 1;
    else if ((m = line.match(/^(#{1,6})\s+(.*)/))) { out.append(h(`h${m[1].length}`, inline(m[2]))); i += 1; }
    else if (/^```/.test(line)) { i += 1; const code = take((l) => !/^```/.test(l)); i += 1; out.append(h("pre", h("code", code.join("\n")))); }
    else if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(line)) { out.append(h("hr")); i += 1; }
    else if (/^\s*[-*+]\s+/.test(line)) out.append(h("ul", take((l) => /^\s*[-*+]\s+/.test(l)).map((l) => h("li", inline(l.replace(/^\s*[-*+]\s+/, ""))))));
    else if (/^\s*\d+[.)]\s+/.test(line)) out.append(h("ol", take((l) => /^\s*\d+[.)]\s+/.test(l)).map((l) => h("li", inline(l.replace(/^\s*\d+[.)]\s+/, ""))))));
    else if (/^>/.test(line)) out.append(h("blockquote", inline(take((l) => /^>/.test(l)).map((l) => l.replace(/^>\s?/, "")).join(" "))));
    else if (/^\|.*\|\s*$/.test(line) && /^\|[\s:|-]+\|\s*$/.test(lines[i + 1] || "")) {
      const [head, , ...rows] = take((l) => /^\|/.test(l)).map((l) => l.trim().slice(1, -1).split("|").map((c) => c.trim()));
      out.append(h("table", h("thead", h("tr", head.map((c) => h("th", inline(c))))), h("tbody", rows.map((r) => h("tr", r.map((c) => h("td", inline(c))))))));
    } else { const first = lines[i++]; out.append(h("p", inline([first, ...take((l) => l.trim() && !/^(#{1,6}\s|```|>|\s*[-*+]\s|\s*\d+[.)]\s|\|)/.test(l))].join(" ")))); }
  }
  return out;
}

function inline(text) {
  const out = [];
  let at = 0;
  for (const m of text.matchAll(/`([^`]+)`|\*\*(.+?)\*\*|\*(\S.*?)\*|\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g)) {
    out.push(text.slice(at, m.index));
    if (m[1]) out.push(h("code", m[1]));
    else if (m[2]) out.push(h("strong", inline(m[2])));
    else if (m[3]) out.push(h("em", inline(m[3])));
    else out.push(h("a", { href: m[5], target: "_blank", rel: "noreferrer noopener" }, m[4]));
    at = m.index + m[0].length;
  }
  out.push(text.slice(at));
  return out;
}
