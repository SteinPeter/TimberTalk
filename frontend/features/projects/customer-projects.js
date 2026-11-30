// Die Projekte eines Kunden als Liste (Feature F3). Die Ansicht „Nach Kunde“ im Reiter
// „Projekte“ benutzt sie, und der Kunden-Reiter kann sie einbinden, ohne Projektlogik zu
// kopieren:
//
//   import { renderCustomerProjects } from "../projects/customer-projects.js";
//   renderCustomerProjects(container, customer.id);
//
// Das Aussehen steht in style.css (Klassen projects-…). Daten kommen nur über textContent in
// die Seite.

import { getJson } from "../../shared/api.js";
import { el } from "../../shared/dom.js";

export const STATUS_OPTIONS = [
  { value: "angefragt", label: "Angefragt" },
  { value: "geplant", label: "Geplant" },
  { value: "in_arbeit", label: "In Arbeit" },
  { value: "abgeschlossen", label: "Abgeschlossen" },
  { value: "abgerechnet", label: "Abgerechnet" },
];

export const STATUS_LABEL = Object.fromEntries(
  STATUS_OPTIONS.map((item) => [item.value, item.label]),
);

function formatDate(iso) {
  return iso ? iso.split("-").reverse().join(".") : "";
}

export function formatRange(project) {
  if (project.start_date && project.end_date) {
    return `${formatDate(project.start_date)} – ${formatDate(project.end_date)}`;
  }
  if (project.start_date) {
    return `ab ${formatDate(project.start_date)}`;
  }
  if (project.end_date) {
    return `bis ${formatDate(project.end_date)}`;
  }
  if (project.duration_days) {
    return `${project.duration_days} ${project.duration_days === 1 ? "Tag" : "Tage"}`;
  }
  return "–";
}

// Projektname und Projektnummer (die braucht man zum Buchen), bei archivierten Projekten mit dem
// Wort „Archiviert“ dahinter.
export function projectTitle(project) {
  const wrap = el(
    "div",
    { class: "projects-title-wrap" },
    el("span", { class: "projects-name" }, project.name),
    el("span", { class: "projects-number" }, `Nr. ${project.id}`),
  );
  if (project.archived) {
    wrap.append(el("span", { class: "projects-badge" }, "Archiviert"));
  }
  return wrap;
}

// Eine Zeile je Projekt: Name, Baustelle, Zeitraum und Status. actionFor(project) kann je
// Zeile einen Knopf dazugeben.
export function customerProjectList(projects, actionFor) {
  return el(
    "ul",
    { class: "projects-group-items" },
    ...projects.map((project) => {
      const left = el(
        "div",
        {},
        projectTitle(project),
        el(
          "span",
          { class: "projects-meta" },
          `${project.baustelle || "Ohne Baustelle"} · ${formatRange(project)}`,
        ),
      );
      const right = el(
        "div",
        { class: "projects-row-actions" },
        el("span", { class: "projects-badge" }, STATUS_LABEL[project.status] ?? project.status),
      );
      if (actionFor) {
        right.append(actionFor(project));
      }
      return el("li", {}, left, right);
    }),
  );
}

// Baustein für andere Reiter: lädt die Projekte eines Kunden und zeigt sie in container.
export async function renderCustomerProjects(container, customerId, { includeArchived = false } = {}) {
  const note = el("p", { class: "form-hint", role: "status" }, "Projekte werden geladen …");
  container.replaceChildren(note);
  const params = new URLSearchParams({ customer_id: String(customerId) });
  if (includeArchived) {
    params.set("include_archived", "true");
  }
  try {
    const projects = await getJson(`/api/projects?${params}`);
    // Wurde inzwischen ein anderer Kunde angezeigt, kommt diese Antwort zu spät.
    if (note.parentNode !== container) {
      return;
    }
    if (projects.length === 0) {
      note.textContent = "Noch keine Projekte bei diesem Kunden.";
      return;
    }
    container.replaceChildren(customerProjectList(projects));
  } catch (error) {
    note.textContent = `Projekte konnten nicht geladen werden: ${error.message}`;
  }
}
