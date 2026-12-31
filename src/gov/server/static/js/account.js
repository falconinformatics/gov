import { post } from "./api.js";
import { dialog, h, toast } from "./dom.js";
import { app, setAccount } from "./state.js";

/** Sign in or create an account. Both are optional; everything works without one. */
export function accountDialog(welcome = false) {
  let creating = false;
  const box = h("div");
  const window_ = dialog(welcome ? "Welcome to GOV" : "Your account", box);
  const paint = () => {
    const name = h("input", { autocomplete: "username", required: true, minlength: 2, maxlength: 40 });
    const password = h("input", { type: "password", autocomplete: creating ? "new-password" : "current-password", required: true, minlength: creating ? 8 : 1 });
    const problem = h("p.problem", { role: "alert" });
    box.replaceChildren(
      h("p.muted", welcome ? "Open government data from every country, on your own computer. An account keeps your saved datasets separate from other people who use this computer. It is optional."
        : "Accounts stay on this computer. Nothing is sent to the internet."),
      h("form", { onsubmit: async (event) => {
        event.preventDefault();
        problem.textContent = "";
        try {
          setAccount(await post(creating ? "account/create" : "account/enter", { name: name.value, password: password.value }));
          window_.close();
          toast(`Signed in as ${app.user}`);
        } catch (error) { problem.textContent = error.message; }
      } },
      h("label.field", h("span", "Username"), name), h("label.field", h("span", creating ? "Password, 8 characters or more" : "Password"), password), problem,
      h("div.actions", h("button.primary", creating ? "Create account" : "Sign in"), h("button", { type: "button", onclick: () => { creating = !creating; paint(); } }, creating ? "I have an account" : "Create account"),
        welcome && h("button.text", { type: "button", onclick: () => window_.close() }, "Continue without an account"))));
    name.focus();
  };
  paint();
}

export async function signOut() {
  setAccount(await post("account/leave"));
  toast("Signed out");
}

const KEY_NAMES = { data_gov_in: ["data.gov.in", "https://www.data.gov.in/user/login", "Sign in there and copy the key from My Account."] };

export function askForKey(name, onSaved) {
  const [portal, url, how] = KEY_NAMES[name];
  const input = h("input", { autocomplete: "off", spellcheck: false, placeholder: app.keys[name] ? "A key is saved. Paste a new one to replace it" : "Paste the key here" });
  const box = dialog(`API key for ${portal}`, h("p.muted", `${portal} gives free keys to anyone who registers. ${how} The key is kept in a file on this computer and only sent to ${portal}.`),
    h("form", { onsubmit: async (event) => {
      event.preventDefault();
      try {
        app.keys = await post("key", { name, value: input.value });
        box.close();
        toast(input.value.trim() ? "Key saved" : "Key removed");
        onSaved?.();
      } catch (error) { toast(error.message, "error"); }
    } }, h("label.field", h("span", "API key"), input), h("div.actions", h("button.primary", "Save key"), h("a.button", { href: url, target: "_blank", rel: "noreferrer noopener" }, "Get a key"))));
}
