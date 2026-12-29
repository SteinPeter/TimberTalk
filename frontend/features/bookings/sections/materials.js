// Der Abschnitt „Material und Fahrten“ im Reiter „Buchungen“ (Feature F5):
// Man wählt ein Projekt, bucht Material und Fahrten darauf und sieht die Gesamtkosten.
// Projekt und Material wählt man in Suchfeldern (shared/picker.js): zuletzt verwendete oder Text.
// Eingetragen ist der Abschnitt in bookings/sections.js.
// Ohne das Recht „finance.view“ (z. B. Gesellen, F10) bleiben Preise, Beträge und Gesamtkosten
// ausgeblendet; buchen geht trotzdem – den Preis setzt das Backend.
// Fahrten werden mit einem Fahrzeug gebucht; der Kilometersatz kommt vom Fahrzeug (F8,
// Einstellungen → Fahrzeuge und Maschinen).

import { getJson, sendJson } from "../../../shared/api.js";
import { el, field, messageBox } from "../../../shared/dom.js";
import { picker } from "../../../shared/picker.js";
import { can } from "../../../shared/session.js";
import {
  formatDate,
  formatEuro,
  formatNumber,
  today,
  toDecimalText,
} from "../materials-helpers.js";
import { loadProjectChoices, projectPicker } from "../project-choices.js";

const KIND_LABEL = { material: "Material", travel: "Fahrt" };
const STATUS_LABEL = { confirmed: "Gebucht", draft: "Entwurf" };

export const id = "materials";
export const title = "Material und Fahrten";

// Baut den Abschnitt in `container` auf.
export function render(container) {
  const showPrices = can("finance.view");
  let projectId = null;
  let materials = [];

  const message = messageBox(); // Fehler beim Laden von Projekt und Materialliste
  const materialMessage = messageBox();
  const travelMessage = messageBox();

  // --- Projekt wählen ---
  // Zur Auswahl stehen alle Projekte aus F3, die nicht archiviert sind.
  const projectSelect = projectPicker("Projekt", {
    onChange: (value) => {
      projectId = value;
      materialMessage.clear();
      travelMessage.clear();
      loadProject();
    },
  });
  const projectsEmpty = el(
    "p",
    { class: "empty", hidden: true },
    "Es gibt noch kein Projekt. Anlegen kann man es im Reiter „Projekte“.",
  );

  // --- Kosten ---
  const costs = el("dl", { class: "materials-costs", hidden: !showPrices });

  // --- Material buchen ---
  const materialSelect = picker("Material", {
    placeholder: "Name, Kategorie oder Nummer",
    allLabel: "Materialien",
    onChange: () => showPriceHint(),
  });
  const materialDate = el("input", { type: "date", required: "", value: today() });
  const materialQuantity = el("input", {
    type: "text",
    inputmode: "decimal",
    autocomplete: "off",
    required: "",
    placeholder: "z. B. 2,5",
  });
  const priceHint = el("p", { class: "form-hint" });
  const materialButton = el(
    "button",
    { type: "submit", class: "button", disabled: true },
    "Material buchen",
  );
  const materialForm = el(
    "form",
    { class: "form", novalidate: "" },
    el("h2", {}, "Material buchen"),
    materialSelect.box,
    el(
      "div",
      { class: "form-row" },
      field("Datum", materialDate),
      field("Menge", materialQuantity),
    ),
    priceHint,
    el("div", { class: "form-actions" }, materialButton),
    materialMessage,
  );

  // --- Fahrt buchen ---
  let vehicles = [];
  const vehicleSelect = el("select", { required: "" });
  const vehicleHint = el("p", { class: "form-hint" });
  const travelDate = el("input", { type: "date", required: "", value: today() });
  const travelKm = el("input", {
    type: "text",
    inputmode: "decimal",
    autocomplete: "off",
    required: "",
    placeholder: "z. B. 40",
  });
  const travelButton = el(
    "button",
    { type: "submit", class: "button", disabled: true },
    "Fahrt buchen",
  );
  const travelForm = el(
    "form",
    { class: "form", novalidate: "" },
    el("h2", {}, "Fahrt buchen"),
    field("Fahrzeug", vehicleSelect),
    vehicleHint,
    el(
      "div",
      { class: "form-row" },
      field("Datum", travelDate),
      field("Strecke in km", travelKm),
    ),
    el("div", { class: "form-actions" }, travelButton),
    travelMessage,
  );

  // --- Buchungen ---
  const bookingsBody = el("tbody");
  const bookingsEmpty = el("p", { class: "empty" }, "Auf dieses Projekt ist noch nichts gebucht.");
  const bookingsTable = el(
    "table",
    { class: "table" },
    el(
      "thead",
      {},
      el(
        "tr",
        {},
        ...["Datum", "Art", "Beschreibung", "Menge", "Preis", "Betrag", "Status"]
          .map((text, i) =>
            el("th", { scope: "col", class: i >= 3 && i <= 5 ? "materials-number" : "" }, text),
          )
          .filter((_, i) => showPrices || (i !== 4 && i !== 5)),
      ),
    ),
    bookingsBody,
  );
  const bookingsWrap = el("div", { class: "table-scroll" }, bookingsTable);

  const work = el(
    "div",
    { hidden: true },
    el("h2", { hidden: !showPrices }, "Gesamtkosten"),
    costs,
    materialForm,
    travelForm,
    el("h2", {}, "Buchungen auf dieses Projekt"),
    bookingsEmpty,
    bookingsWrap,
  );

  container.append(
    el(
      "section",
      { class: "materials-section" },
      projectSelect.box,
      projectsEmpty,
      message,
      work,
    ),
  );

  // --- Anzeigen ---

  function showCosts(data) {
    const rows = [
      ["Material", data.material],
      ["Fahrten", data.travel],
      ["Gesamt (netto)", data.total_net],
    ];
    costs.replaceChildren(
      ...rows.flatMap(([label, value]) => [
        el("dt", {}, label),
        el("dd", {}, formatEuro(value)),
      ]),
    );
  }

  function showBookings(list) {
    bookingsEmpty.hidden = list.length > 0;
    bookingsWrap.hidden = list.length === 0;
    bookingsBody.replaceChildren(
      ...list.map((booking) =>
        el(
          "tr",
          {},
          el("td", {}, formatDate(booking.booking_date)),
          el("td", {}, KIND_LABEL[booking.kind] ?? booking.kind),
          el("td", {}, booking.description),
          el("td", { class: "materials-number" }, `${formatNumber(booking.quantity)} ${booking.unit}`),
          ...(showPrices
            ? [
                el("td", { class: "materials-number" }, formatEuro(booking.unit_price)),
                el("td", { class: "materials-number" }, formatEuro(booking.amount)),
              ]
            : []),
          el("td", {}, STATUS_LABEL[booking.status] ?? booking.status),
        ),
      ),
    );
  }

  function showPriceHint() {
    const material = materials.find((m) => m.id === materialSelect.value);
    if (materials.length === 0) {
      priceHint.textContent = "Im Materialstamm (Einstellungen) ist noch kein Material angelegt.";
    } else if (!material) {
      priceHint.textContent = "";
    } else if (!showPrices) {
      priceHint.textContent = "Der Preis wird beim Buchen automatisch übernommen.";
    } else if (material.preis === null) {
      priceHint.textContent =
        "Für dieses Material ist noch kein Preis eingetragen. Das geht unter Einstellungen.";
    } else {
      priceHint.textContent =
        `Preis: ${formatEuro(material.preis)} je ${material.einheit}, ` +
        `gültig ab ${formatDate(material.gueltig_ab)}. Gebucht wird zum Preis des Buchungstags.`;
    }
    updateButtons();
  }

  // Die Knöpfe sind erst aktiv, wenn die Angaben stimmen (prüfen, während man tippt).
  function updateButtons() {
    const material = materials.find((m) => m.id === materialSelect.value);
    const quantityOk = toDecimalText(materialQuantity.value) !== null;
    const priceOk = !showPrices || material?.preis !== null;
    materialButton.disabled = !(material && priceOk && quantityOk);
    travelButton.disabled = toDecimalText(travelKm.value) === null || !vehicleSelect.value;
  }

  async function loadProject() {
    work.hidden = projectId === null;
    message.clear();
    if (projectId === null) {
      return;
    }
    try {
      const wanted = projectId;
      const [bookings, projectCosts] = await Promise.all([
        getJson(`/api/materials/bookings?project_id=${wanted}`),
        showPrices ? getJson(`/api/materials/projects/${wanted}/costs`) : null,
      ]);
      // Inzwischen ein anderes Projekt gewählt? Dann gehört die Antwort nicht mehr hierher.
      if (wanted !== projectId) {
        return;
      }
      showBookings(bookings);
      if (projectCosts) {
        showCosts(projectCosts);
      }
    } catch (error) {
      message.show(error.message, true);
    }
  }

  // Die Auswahl der Projekte. Das gewählte Projekt bleibt gewählt, solange es noch dabei ist.
  async function loadProjects() {
    let choices;
    let recent;
    try {
      [choices, recent] = await Promise.all([loadProjectChoices(), getJson("/api/materials/recent")]);
    } catch (error) {
      message.show(error.message, true);
      return;
    }
    projectSelect.box.hidden = choices.items.length === 0;
    projectsEmpty.hidden = choices.items.length > 0;
    projectSelect.setChoices(choices, recent.project_ids);
    const stillThere = choices.items.some((item) => item.id === projectId);
    if (!stillThere && projectId !== null) {
      projectId = null;
      projectSelect.setValue(null);
      await loadProject();
    }
  }

  // Fahrzeuge aus dem Kalender (F8). Wer Preise sehen darf, sieht den Satz je km dabei.
  async function loadVehicles() {
    try {
      const all = await getJson("/api/planning/resources");
      vehicles = all.filter((resource) => resource.category === "vehicle");
    } catch {
      vehicles = [];
    }
    vehicleSelect.replaceChildren(
      ...vehicles.map((vehicle) =>
        el(
          "option",
          { value: String(vehicle.id), "data-name": vehicle.name },
          showPrices && vehicle.rate_per_km ? `${vehicle.name} (${formatEuro(vehicle.rate_per_km)} je km)` : vehicle.name,
        ),
      ),
    );
    if (vehicles.length === 0) {
      vehicleHint.textContent = "Es ist noch kein Fahrzeug angelegt (Einstellungen → Fahrzeuge und Maschinen).";
    } else if (showPrices && vehicles.some((vehicle) => !vehicle.rate_per_km)) {
      vehicleHint.textContent = "Fahrzeuge ohne Kilometersatz lassen sich erst buchen, wenn er eingetragen ist.";
    } else {
      vehicleHint.textContent = "";
    }
    updateButtons();
  }

  async function loadMaterials() {
    try {
      const [list, recent] = await Promise.all([getJson("/api/materials/items"), getJson("/api/materials/recent")]);
      materials = list;
      materialSelect.setItems(
        materials.map((m) => ({
          id: m.id,
          title: `${m.name} (${m.einheit})`,
          detail: [m.kategorie, `Nr. ${m.id}`].filter(Boolean).join(" · "),
        })),
        recent.material_ids,
      );
    } catch (error) {
      materials = [];
      message.show(error.message, true);
    }
    showPriceHint();
  }

  // --- Bedienen ---

  // app.js baut jeden Reiter nur einmal auf. Damit neue Projekte und Materialien in der Auswahl
  // erscheinen, wird sie bei jeder Rückkehr zu „Buchungen“ neu geladen.
  window.addEventListener("hashchange", () => {
    if (window.location.hash === "#bookings") {
      loadProjects();
      loadMaterials();
    }
  });
  materialQuantity.addEventListener("input", updateButtons);
  travelKm.addEventListener("input", updateButtons);
  vehicleSelect.addEventListener("change", updateButtons);

  materialForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    materialMessage.clear();
    try {
      await sendJson("POST", "/api/materials/bookings/material", {
        project_id: projectId,
        material_id: materialSelect.value,
        quantity: toDecimalText(materialQuantity.value),
        booking_date: materialDate.value,
      });
      materialMessage.show(`Gebucht: ${materialQuantity.value.trim()} × ${materialSelect.text}.`);
      materialQuantity.value = "";
      updateButtons();
      await Promise.all([loadProject(), loadProjects(), loadMaterials()]);
    } catch (error) {
      materialMessage.show(error.message, true);
    }
  });

  travelForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    travelMessage.clear();
    try {
      await sendJson("POST", "/api/materials/bookings/travel", {
        project_id: projectId,
        km: toDecimalText(travelKm.value),
        booking_date: travelDate.value,
        vehicle_id: Number(vehicleSelect.value),
      });
      const vehicle = vehicleSelect.selectedOptions[0].dataset.name;
      travelMessage.show(`Gebucht: Fahrt über ${travelKm.value.trim()} km mit ${vehicle}.`);
      travelKm.value = "";
      updateButtons();
      await Promise.all([loadProject(), loadProjects()]);
    } catch (error) {
      travelMessage.show(error.message, true);
    }
  });

  return Promise.all([loadProjects(), loadMaterials(), loadVehicles()]);
}
