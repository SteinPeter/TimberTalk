// Der Abschnitt „Erscheinungsbild“ im Reiter „Einstellungen“: hell, dunkel oder automatisch wie
// das Gerät. Die Wahl gilt sofort (ohne Speichern-Knopf) und nur in diesem Browser – auf dem Handy
// kann jemand also etwas anderes wählen als am PC. Die Logik steht in shared/theme.js.
// Jedes Konto sieht den Abschnitt, es braucht kein Recht. Eingetragen in settings/sections.js.

import { el } from "../../../shared/dom.js";
import { setThemeChoice, themeChoice } from "../../../shared/theme.js";

export const id = "appearance";
export const title = "Erscheinungsbild";

const CHOICES = [
  { value: "auto", label: "Automatisch", hint: "Wie am Gerät eingestellt – wechselt mit, z. B. abends auf dunkel." },
  { value: "light", label: "Hell", hint: "Immer hell." },
  { value: "dark", label: "Dunkel", hint: "Immer dunkel." },
];

export function render(container) {
  const current = themeChoice();
  const options = CHOICES.map(({ value, label, hint }) =>
    el(
      "label",
      { class: "form-check appearance-choice" },
      el("input", {
        type: "radio",
        name: "appearance",
        value,
        checked: value === current,
        onchange: () => setThemeChoice(value),
      }),
      el("span", {}, el("strong", {}, label), el("small", { class: "form-hint" }, hint)),
    ),
  );

  container.append(
    el(
      "div",
      { class: "form" },
      el(
        "fieldset",
        { class: "appearance-choices" },
        el("legend", {}, "Darstellung"),
        ...options,
      ),
      el("p", { class: "form-hint" }, "Gilt nur für diesen Browser auf diesem Gerät."),
    ),
  );
}
