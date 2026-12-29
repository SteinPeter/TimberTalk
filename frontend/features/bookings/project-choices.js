// Projekte für das Auswahlfeld (shared/picker.js) in „Stunden“ und „Material und Fahrten“.
// Gebucht wird immer auf ein Projekt. Gefunden wird es über alles, was man vom Auftrag weiß:
// Projekt, Projektnummer, Baustelle, Kunde, Kundennummer, Adresse und Telefon des Kunden.
// Die Datei liegt bewusst nicht in sections/, dort dürfen nur Abschnitte liegen.

import { getJson } from "../../shared/api.js";
import { matches, picker } from "../../shared/picker.js";

export const PROJECT_PLACEHOLDER = "Kunde, Nummer oder Adresse";

const addressOf = (customer) =>
  [customer.street, `${customer.zip} ${customer.city}`.trim()].filter(Boolean).join(", ");

const customerText = (customer) =>
  `${customer.name} ${customer.company_name} ${customer.first_name} ${customer.last_name} ` +
  `${addressOf(customer)} ${customer.phone} Kundennr. ${customer.id}`;

// Holt Projekte (ohne archivierte) und Kunden und macht daraus Einträge für das Auswahlfeld.
export async function loadProjectChoices() {
  const [projects, customers] = await Promise.all([getJson("/api/projects"), getJson("/api/customers")]);
  const byId = new Map(customers.map((customer) => [customer.id, customer]));
  const items = projects.map((project) => {
    const customer = byId.get(project.customer_id);
    const place = project.baustelle || (customer ? addressOf(customer) : "");
    return {
      id: project.id,
      title: `${project.customer_name} – ${project.name}`,
      detail: [place, `Projekt\u00a0${project.id}`, `Kunde\u00a0${project.customer_id}`].filter(Boolean).join(" · "),
      search: customer ? customerText(customer) : "",
      numbers: [project.id, project.customer_id],
    };
  });
  const withProject = new Set(projects.map((project) => project.customer_id));
  return { items, customersWithoutProject: customers.filter((customer) => !withProject.has(customer.id)) };
}

// Ein Auswahlfeld für Projekte. setChoices() nimmt das Ergebnis von loadProjectChoices().
export function projectPicker(label, options = {}) {
  let customersWithoutProject = [];
  const field = picker(label, {
    placeholder: PROJECT_PLACEHOLDER,
    allLabel: "Projekte",
    // Den Kunden gibt es, aber es fehlt das Projekt: Das sagen statt „nichts gefunden“.
    noResult: (query) => {
      const customer = customersWithoutProject.find((c) => matches(customerText(c), query));
      return customer ? `${customer.name} hat kein Projekt, auf das man buchen kann. Anlegen geht im Reiter „Projekte“.` : null;
    },
    ...options,
  });
  field.setChoices = (choices, recentIds) => {
    customersWithoutProject = choices.customersWithoutProject;
    field.setItems(choices.items, recentIds);
  };
  return field;
}
