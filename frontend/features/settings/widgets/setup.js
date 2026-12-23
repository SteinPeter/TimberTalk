// Widget „TimberTalk einrichten“ für das Dashboard (Feature F16/F12): was nach der Installation
// noch fehlt – Handys verbinden und, wenn der Rechner dafür reicht, das lokale KI-Modell laden.
// Ist alles erledigt, erscheint die Karte nicht. Bauplan: siehe frontend/features/start/start.js.

import { getJson } from "../../../shared/api.js";
import { el, openSettings } from "../../../shared/dom.js";

export const title = "TimberTalk einrichten";
export const permission = "setup.manage";
export const order = 5;
export const defaultOn = true;
export const showsWhen = "wenn nach der Installation noch etwas fehlt";

function step(heading, text, button, sectionId) {
  return el(
    "li",
    {},
    el("strong", {}, heading),
    el("small", {}, text),
    el("button", { type: "button", class: "button-quiet", onclick: () => openSettings(sectionId) }, button),
  );
}

export async function render(container) {
  const [vpn, ai] = await Promise.all([getJson("/api/setup/vpn"), getJson("/api/setup/ai")]);
  const steps = [];
  if (vpn.available && vpn.devices.length === 0) {
    steps.push(step("Handy verbinden", "Damit das Team TimberTalk auch unterwegs benutzen kann.", "Handy verbinden", "setup-phones"));
  }
  if (ai.hardware.suggestion === "lokal" && ai.state !== "bereit") {
    steps.push(
      step("Lokale KI laden", "Dieser Rechner ist stark genug: Sprache und Texte bleiben dann im Betrieb.", "Lokale KI ansehen", "setup-ai"),
    );
  }
  if (steps.length === 0) {
    return false;
  }
  container.append(el("ul", { class: "dashboard-list setup-todo" }, ...steps));
}
