const TOKEN = /(#[^\n]*)|((?:\b[rbfu]{1,2})?(?:"""[\s\S]*?(?:"""|$)|'''[\s\S]*?(?:'''|$)|"(?:\\.|[^"\\\n])*"?|'(?:\\.|[^'\\\n])*'?))|\b(\d[\w.]*)\b|\b(False|None|True|and|as|assert|async|await|break|class|continue|def|del|elif|else|except|finally|for|from|global|if|import|in|is|lambda|nonlocal|not|or|pass|raise|return|try|while|with|yield)\b|\b([A-Za-z_]\w*)(?=\s*\()/gi;
const KINDS = ["comment", "string", "literal", "keyword", "call"];

/** Colour Python source. Returns nodes, so nothing in the code can become markup. */
export function highlight(code) {
  const out = [];
  let at = 0;
  for (const match of code.matchAll(TOKEN)) {
    const kind = match.slice(1).findIndex((g) => g !== undefined);
    out.push(code.slice(at, match.index), Object.assign(document.createElement("span"), { className: `py-${KINDS[kind]}`, textContent: match[0] }));
    at = match.index + match[0].length;
  }
  out.push(code.slice(at), "\n");
  return out;
}
