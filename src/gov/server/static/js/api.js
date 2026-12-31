/** Talking to the local server. Errors carry the plain-language message the server wrote. */
export class ApiError extends Error {
  constructor(answer) { super(answer.error); this.kind = answer.kind; this.key = answer.key; this.locked = answer.locked; }
}

async function open(url, options) {
  let response;
  try {
    response = await fetch(url, options);
  } catch (error) {
    if (error.name === "AbortError") throw error;
    throw new ApiError({ error: "gov has stopped. Run python -m gov in the terminal to start it again." });
  }
  if (!response.ok) throw new ApiError(await response.json().catch(() => ({ error: `Error ${response.status}` })));
  return response;
}

export function address(name, params = {}) {
  const query = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== ""));
  return `/api/${name}?${query}`;
}

export const get = async (name, params, signal) => (await open(address(name, params), { signal })).json();

const send = (data) => ({ method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data || {}) });
export const post = async (name, data) => (await open(`/api/${name}`, send(data))).json();

/** Post, then call onMessage for every line the server sends while it works. */
export async function stream(name, data, onMessage) {
  const reader = (await open(`/api/${name}`, send(data))).body.pipeThrough(new TextDecoderStream()).getReader();
  let rest = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    const lines = (rest + value).split("\n");
    rest = lines.pop();
    for (const line of lines) if (line) onMessage(JSON.parse(line));
  }
}
