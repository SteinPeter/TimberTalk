// Widget „Laufende Projekte“ für das Dashboard (Feature F3/F12): die Projekte mit dem Status
// „In Arbeit“, zuerst die, die am frühesten fertig sein sollen.
// Bauplan eines Widgets: siehe frontend/features/start/start.js.

import { getJson } from "../../../shared/api.js";
import { el } from "../../../shared/dom.js";
import { addressLink } from "../../../shared/maps.js";
import { formatRange } from "../customer-projects.js";

export const title = "Laufende Projekte";
export const order = 40;
export const defaultOn = true;

// Mehr passt nicht auf einen Blick; den Rest zeigt der Reiter „Projekte“.
const MAX_SHOWN = 5;

export async function render(container) {
  const projects = await getJson("/api/projects?status=in_arbeit");
  if (projects.length === 0) {
    container.append(el("p", { class: "planning-free" }, "Gerade ist kein Projekt in Arbeit."));
    return;
  }
  // Projekte ohne Enddatum stehen hinten.
  projects.sort((a, b) => (a.end_date ?? "9999").localeCompare(b.end_date ?? "9999"));
  const more = projects.length - MAX_SHOWN;
  container.append(
    el(
      "ul",
      { class: "dashboard-list" },
      ...projects.slice(0, MAX_SHOWN).map((project) =>
        el(
          "li",
          {},
          el("strong", {}, `${project.name} – ${project.customer_name}`),
          el("small", {}, formatRange(project) === "–" ? "Ohne Termin" : formatRange(project)),
          ...(project.baustelle ? [el("small", {}, addressLink(project.baustelle))] : []),
        ),
      ),
    ),
    el(
      "p",
      {},
      el("a", { href: "#projects" }, more > 0 ? `Alle Projekte (${more} weitere)` : "Zu den Projekten"),
    ),
  );
}
