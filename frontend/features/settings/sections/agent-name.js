// Der Abschnitt „Assistent“ im Reiter „Einstellungen“ (Feature F17): wie der Assistent im ganzen
// Betrieb heißt. Mit diesem Namen begrüßt er im Chat. Sichtbar mit „finance.edit“ (wer auch die
// Firmendaten ändern darf). Eingetragen in settings/sections.js.

import { RENAMED_EVENT } from "../../../shared/agent/agent.js";
import { getJson, sendJson } from "../../../shared/api.js";
import { el, field, messageBox } from "../../../shared/dom.js";

export const id = "agent-name";
export const title = "Assistent";
export const permission = "finance.edit";

export async function render(container) {
  const { name } = await getJson("/api/agent");
  const input = el("input", { type: "text", maxlength: "30", required: "", autocomplete: "off", value: name });
  const button = el("button", { type: "submit", class: "button" }, "Name speichern");
  const message = messageBox();
  const form = el(
    "form",
    { class: "form", novalidate: "" },
    field("Name des Assistenten", input, "Gilt für den ganzen Betrieb. So stellt er sich im Chat vor."),
    el("div", { class: "form-actions" }, button),
    message,
  );
  container.append(form);

  input.addEventListener("input", () => (button.disabled = !input.value.trim()));
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    try {
      const saved = await sendJson("PUT", "/api/agent/name", { name: input.value });
      input.value = saved.name;
      message.show(`Gespeichert. Der Assistent heißt jetzt ${saved.name}.`);
      window.dispatchEvent(new Event(RENAMED_EVENT));
    } catch (error) {
      message.show(error.message, true);
    }
  });
}
