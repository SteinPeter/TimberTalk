// Der Reiter „Projekte“ (Feature F3): Projekte zu einem Kunden anlegen, suchen, ändern,
// Status setzen, archivieren und je Kunde anzeigen.
// Alle Daten aus der API kommen ausschließlich über textContent in die Seite, nie über innerHTML.

import { getJson, sendJson } from "../../shared/api.js";
import { el, field, messageBox } from "../../shared/dom.js";
import { can } from "../../shared/session.js";
import {
  customerProjectList,
  formatRange,
  projectTitle,
  STATUS_LABEL,
  STATUS_OPTIONS,
} from "./customer-projects.js";

export const id = "projects";
export const title = "Projekte";

// Dieselbe Obergrenze wie MAX_DURATION_DAYS in service.py.
const MAX_DURATION_DAYS = 3650;
// Dieselben Höchstlängen wie SHORT_TEXT und LONG_TEXT in models.py.
const SHORT_TEXT = "200";
const LONG_TEXT = "2000";

// --- Kleine Helfer ----------------------------------------------------------------

const DAY_IN_MS = 24 * 60 * 60 * 1000;

// Ende = Beginn + Dauer - 1 Tag, wie in service.py. Gerechnet wird in UTC, damit die
// Zeitumstellung keinen Tag verschiebt.
function addDays(iso, days) {
  const date = new Date(Date.parse(`${iso}T00:00:00Z`) + days * DAY_IN_MS);
  return Number.isNaN(date.getTime()) ? "" : date.toISOString().slice(0, 10);
}

function daysBetween(startIso, endIso) {
  return (Date.parse(`${endIso}T00:00:00Z`) - Date.parse(`${startIso}T00:00:00Z`)) / DAY_IN_MS;
}

function makeFact(label, value) {
  return el("div", { class: "projects-fact" }, el("dt", {}, label), el("dd", {}, value));
}

// --- Reiter aufbauen -----------------------------------------------------------

export function render(panel) {
  // Ohne dieses Recht zeigt der Reiter die Projekte nur an; die Prüfung macht das Backend.
  const mayManage = can("projects.manage");
  let customerSource = "fallback";
  let customers = [];
  let projects = [];
  let customerGroups = [];
  let editingProject = null; // das Projekt im Formular, null beim Anlegen
  let openedValues = null; // das Formular, wie es geöffnet wurde (für „nicht gespeichert“)
  let durationEmptiedByEnd = false; // ging die Dauer nur, weil das Ende geleert wurde?
  let nameTyped = false; // hat der Mensch den Kundennamen selbst eingetippt?
  let saving = false;
  // Projekte, für die gerade eine Änderung unterwegs ist: Ihre Bedienelemente sind gesperrt.
  const busy = new Set();
  let viewMode = "list"; // "list" oder "customers"
  let searchTimer = null;
  // Zähler der Anfragen: Eine verspätete Antwort darf eine neuere nicht überschreiben.
  let listRequest = 0;
  let overviewRequest = 0;

  const message = messageBox();
  message.classList.add("projects-message");
  const formMessage = messageBox();

  // --- Kopfleiste ---
  const newButton = el(
    "button",
    { type: "button", class: "button", hidden: !mayManage },
    "Neues Projekt",
  );
  const header = el("div", { class: "projects-header" }, el("h1", {}, "Projekte"), newButton);

  // --- Formular zum Anlegen und Bearbeiten ---
  const formTitle = el("h2", {}, "Neues Projekt anlegen");
  const customerSelect = el("select", {
    id: "projects-customer-select",
    name: "customer_id",
    required: "",
  });
  const customerDatalist = el("datalist", { id: "projects-known-customers" });
  const customerIdInput = el("input", {
    id: "projects-customer-id",
    name: "customer_id_fallback",
    type: "number",
    min: "1",
    step: "1",
    inputmode: "numeric",
    list: "projects-known-customers",
    placeholder: "z. B. 4",
  });
  const customerNameInput = el("input", {
    id: "projects-customer-name",
    name: "customer_name",
    type: "text",
    maxlength: SHORT_TEXT,
    placeholder: "z. B. Familie Berger",
    autocomplete: "off",
  });
  const customerSelectWrap = field("Kunde (Pflichtfeld)", customerSelect);
  const customerFallbackWrap = el(
    "div",
    { class: "form-row" },
    field(
      "Kundennummer (Pflichtfeld)",
      customerIdInput,
      "Ohne Kunde lässt sich kein Projekt speichern. Sobald Kunden angelegt sind, erscheinen sie als Auswahl.",
    ),
    field(
      "Kundenname (optional)",
      customerNameInput,
      "Wird aus den Kundendaten übernommen, sobald vorhanden.",
    ),
  );

  const nameInput = el("input", {
    id: "projects-name",
    name: "name",
    type: "text",
    required: "",
    maxlength: SHORT_TEXT,
    placeholder: "z. B. Carport oder Dachstuhl",
  });
  const siteInput = el("input", {
    id: "projects-site",
    name: "baustelle",
    type: "text",
    maxlength: SHORT_TEXT,
    placeholder: "z. B. Hauptstr. 12, Potsdam",
  });
  const statusSelect = el(
    "select",
    { id: "projects-status", name: "status" },
    ...STATUS_OPTIONS.map((opt) => el("option", { value: opt.value }, opt.label)),
  );
  const startInput = el("input", { id: "projects-start", name: "start_date", type: "date" });
  const durationInput = el("input", {
    id: "projects-duration",
    name: "duration_days",
    type: "number",
    min: "1",
    max: String(MAX_DURATION_DAYS),
    step: "1",
    inputmode: "numeric",
    placeholder: "z. B. 4",
  });
  const endInput = el("input", { id: "projects-end", name: "end_date", type: "date" });
  const notesInput = el("textarea", {
    id: "projects-notes",
    name: "notes",
    maxlength: LONG_TEXT,
    placeholder: "Hinweise zur Baustelle",
  });

  const saveButton = el(
    "button",
    { type: "submit", class: "button", disabled: true },
    "Projekt anlegen",
  );
  const cancelButton = el("button", { type: "button", class: "button-quiet" }, "Abbrechen");
  const formFields = [
    customerSelect,
    customerIdInput,
    customerNameInput,
    nameInput,
    siteInput,
    statusSelect,
    startInput,
    durationInput,
    endInput,
    notesInput,
  ];

  const form = el(
    "form",
    { class: "form projects-form", hidden: true, novalidate: "" },
    formTitle,
    customerDatalist,
    customerSelectWrap,
    customerFallbackWrap,
    el(
      "div",
      { class: "form-row" },
      field("Projektname (Pflichtfeld)", nameInput),
      field("Baustelle / Ort", siteInput),
      field("Status", statusSelect),
    ),
    el(
      "div",
      { class: "form-row" },
      field("Geplanter Start", startInput),
      field(
        "Dauer in Tagen",
        durationInput,
        "Beginn, Dauer und Ende passen sich an. Wer das Ende leert, leert auch die Dauer.",
      ),
      field("Geplantes Ende", endInput),
    ),
    field("Notiz", notesInput),
    el("div", { class: "form-actions" }, saveButton, cancelButton),
    formMessage,
  );

  // --- Suche und Filter ---
  const searchInput = el("input", {
    id: "projects-search",
    name: "search",
    type: "search",
    placeholder: "Name, Kunde oder Ort",
    autocomplete: "off",
  });
  const statusFilter = el(
    "select",
    { id: "projects-filter-status", name: "filter_status" },
    el("option", { value: "" }, "Alle Status"),
    ...STATUS_OPTIONS.map((opt) => el("option", { value: opt.value }, opt.label)),
  );
  const customerFilter = el(
    "select",
    { id: "projects-filter-customer", name: "filter_customer" },
    el("option", { value: "" }, "Alle Kunden"),
  );

  const toolbar = el(
    "div",
    { class: "form-row projects-toolbar" },
    field("Suchen", searchInput),
    field("Status", statusFilter),
    field("Kunde", customerFilter),
  );

  // --- Ansicht umschalten & Archiv-Filter ---
  // Eine Tab-Ansicht, kein Segment-Schalter (apple-design: segmented-controls.md).
  const makeViewTab = (name, label) =>
    el(
      "button",
      {
        type: "button",
        role: "tab",
        id: `projects-tab-${name}`,
        class: "projects-tab",
        "aria-controls": `projects-panel-${name}`,
      },
      label,
    );
  const listViewBtn = makeViewTab("list", "Alle Projekte");
  const customerViewBtn = makeViewTab("customers", "Nach Kunde");
  const archivedToggle = el("input", {
    id: "projects-filter-archived",
    name: "include_archived",
    type: "checkbox",
  });
  const viewBar = el(
    "div",
    { class: "projects-view-bar" },
    el(
      "div",
      { class: "projects-tabs", role: "tablist", "aria-label": "Ansicht" },
      listViewBtn,
      customerViewBtn,
    ),
    el("label", { class: "form-check" }, archivedToggle, "Archivierte anzeigen"),
  );

  // --- Ausgabebereiche ---
  const makeViewPanel = (name) =>
    el("div", {
      id: `projects-panel-${name}`,
      role: "tabpanel",
      "aria-labelledby": `projects-tab-${name}`,
    });
  const listArea = makeViewPanel("list");
  listArea.append(el("p", { class: "form-hint", role: "status" }, "Projekte werden geladen …"));
  let loaded = false; // ist die Liste schon einmal angekommen?
  const customerArea = makeViewPanel("customers");

  const readOnlyHint = el(
    "p",
    { class: "form-hint projects-readonly", hidden: mayManage },
    "Anlegen und ändern darf, wer das Recht „Projekte anlegen, ändern und archivieren“ hat.",
  );

  // --- Rückfrage vor dem Verwerfen ---
  // Der sichere Knopf steht vorn und hat den Fokus; Escape bedeutet „weiter bearbeiten“.
  const keepButton = el(
    "button",
    { type: "button", class: "button-quiet", autofocus: "" },
    "Weiter bearbeiten",
  );
  const discardButton = el(
    "button",
    { type: "button", class: "button projects-discard" },
    "Änderungen verwerfen",
  );
  const discardDialog = el(
    "dialog",
    {
      class: "projects-dialog",
      "aria-labelledby": "projects-dialog-title",
      "aria-describedby": "projects-dialog-text",
    },
    el("h2", { id: "projects-dialog-title" }, "Änderungen verwerfen?"),
    el("p", { id: "projects-dialog-text" }, "Die Eingaben im Formular sind noch nicht gespeichert."),
    el("div", { class: "form-actions" }, keepButton, discardButton),
  );

  const root = el(
    "div",
    { class: "projects-root" },
    header,
    readOnlyHint,
    message,
    form,
    toolbar,
    viewBar,
    listArea,
    customerArea,
    discardDialog,
  );
  panel.replaceChildren(root);

  // --- Hilfsfunktionen für Formular und Anzeige ---

  function selectedCustomerId() {
    const raw = customerSource === "customers" ? customerSelect.value : customerIdInput.value;
    const parsed = Number.parseInt(raw, 10);
    return Number.isInteger(parsed) && parsed >= 1 ? parsed : null;
  }

  function updateSaveButton() {
    const hasCustomer = selectedCustomerId() !== null;
    const hasName = nameInput.value.trim().length > 0;
    saveButton.disabled = saving || busy.has(editingProject?.id) || !(hasCustomer && hasName);
  }

  // Sperrt, was während einer laufenden Änderung nichts auslösen darf: Eine zweite Änderung
  // trüge noch die alte Version und ginge verloren. Beim Speichern bleibt auch das Formular offen,
  // und seine Felder sind gesperrt – was dann getippt würde, ginge beim Schließen verloren.
  function updateLocks() {
    newButton.disabled = saving;
    cancelButton.disabled = saving;
    for (const input of formFields) {
      input.disabled = saving;
    }
    for (const control of root.querySelectorAll("[data-project]")) {
      const opensForm = control.hasAttribute("data-edit");
      control.disabled = busy.has(Number(control.dataset.project)) || (saving && opensForm);
    }
    updateSaveButton();
  }

  function durationValue() {
    const days = Number(durationInput.value);
    return Number.isInteger(days) && days >= 1 && days <= MAX_DURATION_DAYS ? days : null;
  }

  // Neuer Beginn oder neue Dauer: das Ende rückt nach.
  function syncEndDate() {
    const days = durationValue();
    if (startInput.value && days !== null) {
      endInput.value = addDays(startInput.value, days - 1);
    }
  }

  // Neues Ende: die Dauer rückt nach. Leeres Ende: Die Dauer geht mit, sonst würde der Service
  // das Ende aus Beginn und Dauer wieder ausrechnen.
  function syncDuration() {
    if (!endInput.value) {
      // Ein halb eingetipptes Datum (badInput) ist noch nicht „geleert“.
      if (!endInput.validity.badInput && startInput.value && durationInput.value) {
        durationInput.value = "";
        durationEmptiedByEnd = true;
      }
      return;
    }
    if (!startInput.value || !(durationInput.value || durationEmptiedByEnd)) {
      return;
    }
    const days = daysBetween(startInput.value, endInput.value) + 1;
    if (days >= 1 && days <= MAX_DURATION_DAYS) {
      durationInput.value = String(days);
    }
  }

  // Eine Meldung zu unfertigen Eingaben, sonst null. Ohne diese Prüfung kämen sie als leer
  // an, und ein gespeicherter Wert würde stillschweigend gelöscht.
  function inputProblem() {
    if (startInput.validity.badInput || endInput.validity.badInput) {
      return "Bitte das Datum vollständig eingeben.";
    }
    if (durationInput.validity.badInput || (durationInput.value && durationValue() === null)) {
      return `Die Dauer muss eine ganze Zahl zwischen 1 und ${MAX_DURATION_DAYS} Tagen sein.`;
    }
    return null;
  }

  // Prüft den Zeitraum schon beim Ausfüllen, nicht erst beim Speichern.
  function checkSchedule() {
    let problem = inputProblem();
    if (!problem && startInput.value && endInput.value && endInput.value < startInput.value) {
      problem = "Das Enddatum darf nicht vor dem Startdatum liegen.";
    }
    if (problem) {
      formMessage.show(problem, true);
    } else {
      formMessage.clear();
    }
  }

  // Die Kunden der Auswahl. Der Kunde des bearbeiteten Projekts gehört immer dazu, auch wenn
  // er nicht (mehr) in der Kundenliste steht – sonst ließe sich das Projekt nicht speichern.
  function customerChoices() {
    if (!editingProject || customers.some((c) => c.id === editingProject.customer_id)) {
      return customers;
    }
    const own = { id: editingProject.customer_id, name: editingProject.customer_name };
    return [...customers, own];
  }

  function syncCustomerInputs() {
    const useSelect = customerSource === "customers";
    customerSelectWrap.hidden = !useSelect;
    customerFallbackWrap.hidden = useSelect;

    const currentSelect = customerSelect.value;
    customerSelect.replaceChildren(
      el("option", { value: "" }, "Bitte Kunde wählen …"),
      ...customerChoices().map((c) =>
        el("option", { value: String(c.id) }, `${c.name} (#${c.id})`),
      ),
    );
    if (currentSelect) {
      customerSelect.value = currentSelect;
    }

    customerDatalist.replaceChildren(
      ...customers.map((c) => el("option", { value: String(c.id) }, c.name)),
    );

    const currentFilter = customerFilter.value;
    customerFilter.replaceChildren(
      el("option", { value: "" }, "Alle Kunden"),
      ...customers.map((c) => el("option", { value: String(c.id) }, c.name)),
    );
    if (currentFilter) {
      customerFilter.value = currentFilter;
    }
  }

  // Alles, was man im Formular eintragen kann – zum Vergleich mit dem Stand beim Öffnen.
  function formValues() {
    return {
      customer: customerSelect.value,
      customerId: customerIdInput.value,
      customerName: customerNameInput.value,
      name: nameInput.value,
      site: siteInput.value,
      status: statusSelect.value,
      start: startInput.value,
      duration: durationInput.value,
      end: endInput.value,
      notes: notesInput.value,
      unfinished: [startInput, durationInput, endInput].map((input) => input.validity.badInput),
    };
  }

  function hasUnsavedInput() {
    return !form.hidden && JSON.stringify(formValues()) !== JSON.stringify(openedValues);
  }

  // Fragt, ob die Eingaben verworfen werden dürfen.
  function askDiscard() {
    return new Promise((resolve) => {
      discardDialog.returnValue = "";
      discardDialog.addEventListener(
        "close",
        () => resolve(discardDialog.returnValue === "discard"),
        { once: true },
      );
      discardDialog.showModal();
    });
  }

  // „Neues Projekt“ und „Bearbeiten“: nie ungefragt über Eingaben hinweg.
  async function requestForm(project = null) {
    if (!hasUnsavedInput() || (await askDiscard())) {
      openForm(project);
    }
  }

  async function requestClose() {
    if (!hasUnsavedInput() || (await askDiscard())) {
      closeForm();
    }
  }

  function openForm(project = null) {
    formMessage.clear();
    editingProject = project;
    nameTyped = false;
    durationEmptiedByEnd = false;
    syncCustomerInputs();
    formTitle.textContent = project
      ? `Projekt Nr. ${project.id} bearbeiten`
      : "Neues Projekt anlegen";
    saveButton.textContent = project ? "Änderungen speichern" : "Projekt anlegen";

    if (project) {
      customerSelect.value = String(project.customer_id);
      customerIdInput.value = String(project.customer_id);
      customerNameInput.value = project.customer_name || "";
      nameInput.value = project.name;
      siteInput.value = project.baustelle || "";
      statusSelect.value = project.status;
      startInput.value = project.start_date || "";
      durationInput.value = project.duration_days ? String(project.duration_days) : "";
      endInput.value = project.end_date || "";
      notesInput.value = project.notes || "";
    } else {
      customerSelect.value = "";
      customerIdInput.value = "";
      customerNameInput.value = "";
      nameInput.value = "";
      siteInput.value = "";
      statusSelect.value = "angefragt";
      startInput.value = "";
      durationInput.value = "";
      endInput.value = "";
      notesInput.value = "";
    }
    form.hidden = false;
    openedValues = formValues();
    updateSaveButton();
    (customerSource === "customers" ? customerSelect : customerIdInput).focus();
  }

  function hideForm() {
    form.hidden = true;
    editingProject = null;
    formMessage.clear();
  }

  function closeForm() {
    const editedId = editingProject?.id;
    hideForm();
    focusEditButton(editedId);
  }

  // Nach dem Formular zurück zum „Bearbeiten“-Knopf des Projekts, beim Anlegen (oder wenn das
  // Projekt nicht mehr zu sehen ist) zu „Neues Projekt“.
  function focusEditButton(projectId) {
    const area = viewMode === "list" ? listArea : customerArea;
    (area.querySelector(`[data-edit="${projectId}"]`) ?? newButton).focus();
  }

  // Übernimmt die Antwort auf eine eigene Änderung sofort in Liste, Kundenansicht und Formular.
  // sentVersion ist die Version, die mit der Änderung geschickt wurde.
  function takeOver(saved, sentVersion) {
    const replace = (list) => list.map((p) => (p.id === saved.id ? saved : p));
    projects = replace(projects);
    customerGroups = customerGroups.map((g) => ({ ...g, projects: replace(g.projects) }));
    // Das offene Formular bekommt die neue Version nur, wenn es auf demselben Stand beruht.
    // Sonst würde das Speichern still überschreiben, was jemand anderes geändert hat.
    if (editingProject?.id === saved.id && editingProject.version === sentVersion) {
      if (editingProject.status !== saved.status) {
        statusSelect.value = saved.status;
        openedValues.status = saved.status;
      }
      editingProject = saved;
    }
  }

  // Eine Änderung direkt aus der Liste (Status, Archiv). Bis die neue Liste da ist, sind die
  // Bedienelemente dieses Projekts gesperrt.
  async function changeFromList(project, send, successText) {
    message.clear();
    busy.add(project.id);
    updateLocks();
    let failure = null;
    try {
      takeOver(await send(), project.version);
      message.show(successText);
    } catch (error) {
      failure = error;
    }
    // Neu laden holt den aktuellen Stand samt Version, danach kommt eine Fehlermeldung.
    await reloadAll();
    busy.delete(project.id);
    renderViews();
    if (failure) {
      message.show(failure.message, true);
    }
  }

  // Liste und Kundenansicht neu zeichnen und die Sperren auf den neuen Stand bringen.
  function renderViews() {
    if (loaded) {
      renderProjectList();
      renderCustomerGroups();
    }
    updateLocks();
  }

  function renderProjectList() {
    if (projects.length === 0) {
      let text = mayManage
        ? "Noch keine Projekte angelegt. Mit „Neues Projekt“ legen Sie den ersten an."
        : "Noch keine Projekte angelegt.";
      if (searchInput.value.trim() || statusFilter.value || customerFilter.value) {
        text = "Zu Ihrer Suche wurden keine Projekte gefunden.";
      } else if (!archivedToggle.checked) {
        text = mayManage
          ? "Keine aktiven Projekte. Mit „Neues Projekt“ legen Sie eines an; " +
            "archivierte sehen Sie über „Archivierte anzeigen“."
          : "Keine aktiven Projekte. Archivierte sehen Sie über „Archivierte anzeigen“.";
      }
      listArea.replaceChildren(el("p", { class: "empty" }, text));
      return;
    }

    const list = el("ul", { class: "projects-list" });
    for (const [index, project] of projects.entries()) {
      const statusChoice = el(
        "select",
        {
          id: `projects-status-${project.id}`,
          name: `status_${project.id}`,
          class: "projects-status-select",
          "aria-label": `Status für ${project.name}`,
          "data-project": project.id,
          onchange: async (event) => {
            const status = event.target.value;
            await changeFromList(
              project,
              () =>
                sendJson("PATCH", `/api/projects/${project.id}/status`, {
                  version: project.version,
                  status,
                }),
              `Status von „${project.name}“ auf „${STATUS_LABEL[status]}“ gesetzt.`,
            );
            // Die Liste ist neu aufgebaut: Wer mit der Tastatur arbeitet, bleibt am Feld.
            if (document.activeElement === document.body) {
              document.getElementById(`projects-status-${project.id}`)?.focus();
            }
          },
        },
        ...STATUS_OPTIONS.map((opt) => el("option", { value: opt.value }, opt.label)),
      );
      statusChoice.value = project.status;

      const editBtn = el(
        "button",
        {
          type: "button",
          id: `projects-edit-${project.id}`,
          class: "button-quiet",
          "aria-label": `Bearbeiten: ${project.name}`,
          "data-project": project.id,
          "data-edit": project.id,
          onclick: () => requestForm(project),
        },
        "Bearbeiten",
      );
      const archiveBtn = el(
        "button",
        {
          type: "button",
          id: `projects-archive-${project.id}`,
          class: "button-quiet",
          "aria-label": `${project.archived ? "Wiederherstellen" : "Archivieren"}: ${project.name}`,
          "data-project": project.id,
          onclick: async () => {
            const nextArchived = !project.archived;
            await changeFromList(
              project,
              () =>
                sendJson("POST", `/api/projects/${project.id}/archive`, {
                  version: project.version,
                  archived: nextArchived,
                }),
              nextArchived
                ? `Projekt „${project.name}“ archiviert.`
                : `Projekt „${project.name}“ wiederhergestellt.`,
            );
            if (document.activeElement === document.body) {
              focusArchiveButton(project.id, index);
            }
          },
        },
        project.archived ? "Wiederherstellen" : "Archivieren",
      );

      const facts = el(
        "dl",
        { class: "projects-facts" },
        makeFact("Kunde:", `${project.customer_name} (#${project.customer_id})`),
        makeFact("Baustelle:", project.baustelle || "–"),
        makeFact("Zeitraum:", formatRange(project)),
      );

      const item = el(
        "li",
        { class: "projects-item" },
        el(
          "div",
          { class: "projects-item-head" },
          projectTitle(project),
          mayManage
            ? statusChoice
            : el("span", { class: "projects-badge" }, STATUS_LABEL[project.status] ?? project.status),
        ),
        facts,
      );
      if (project.notes) {
        item.append(el("p", { class: "projects-meta" }, project.notes));
      }
      if (mayManage) {
        item.append(el("div", { class: "projects-row-actions" }, editBtn, archiveBtn));
      }
      list.append(item);
    }

    // Baut ein Neuladen die Liste um, bleibt der Tastaturfokus am selben Element.
    const focusedId = listArea.contains(document.activeElement) ? document.activeElement.id : "";
    listArea.replaceChildren(list);
    updateLocks();
    if (focusedId) {
      document.getElementById(focusedId)?.focus();
    }
  }

  // Die Liste ist neu aufgebaut: Der Fokus geht an denselben Knopf zurück. Ist das Projekt aus
  // der Liste verschwunden, an den Knopf an seiner Stelle, sonst an „Archivierte anzeigen“.
  function focusArchiveButton(projectId, index) {
    const buttons = listArea.querySelectorAll("[id^='projects-archive-']");
    const target =
      document.getElementById(`projects-archive-${projectId}`) ??
      buttons[Math.min(index, buttons.length - 1)] ??
      archivedToggle;
    target.focus();
  }

  function renderCustomerGroups() {
    if (customerGroups.length === 0) {
      customerArea.replaceChildren(
        el("p", { class: "empty" }, "Noch keine Kunden mit Projekten vorhanden."),
      );
      return;
    }

    const cards = customerGroups.map((group) => {
      const heading = el("h2", {}, `${group.customer.name} (Kunde #${group.customer.id})`);
      if (group.projects.length === 0) {
        return el(
          "article",
          { class: "projects-group-card" },
          heading,
          el("p", { class: "form-hint" }, "Noch keine Projekte bei diesem Kunden."),
        );
      }

      const editButton = (project) =>
        el(
          "button",
          {
            type: "button",
            class: "button-quiet",
            "aria-label": `Bearbeiten: ${project.name}`,
            "data-project": project.id,
            "data-edit": project.id,
            onclick: () => requestForm(project),
          },
          "Bearbeiten",
        );
      return el(
        "article",
        { class: "projects-group-card" },
        heading,
        customerProjectList(group.projects, mayManage ? editButton : null),
      );
    });

    customerArea.replaceChildren(el("div", { class: "projects-group-list" }, ...cards));
    updateLocks();
  }

  function updateViewVisibility() {
    const isList = viewMode === "list";
    listArea.hidden = !isList;
    customerArea.hidden = isList;
    toolbar.hidden = !isList;
    for (const [tab, selected] of [
      [listViewBtn, isList],
      [customerViewBtn, !isList],
    ]) {
      tab.setAttribute("aria-selected", String(selected));
      tab.tabIndex = selected ? 0 : -1;
    }
  }

  function showView(mode) {
    viewMode = mode;
    updateViewVisibility();
  }

  // Wie bei jeder Tab-Ansicht: Pfeiltasten, Pos1 und Ende wechseln die Ansicht.
  function onTabKey(event) {
    const target = {
      ArrowLeft: viewMode === "list" ? "customers" : "list",
      ArrowRight: viewMode === "list" ? "customers" : "list",
      Home: "list",
      End: "customers",
    }[event.key];
    if (target) {
      event.preventDefault();
      showView(target);
      (target === "list" ? listViewBtn : customerViewBtn).focus();
    }
  }

  function buildProjectsQuery() {
    const params = new URLSearchParams();
    if (searchInput.value.trim()) {
      params.set("text", searchInput.value.trim());
    }
    if (statusFilter.value) {
      params.set("status", statusFilter.value);
    }
    if (customerFilter.value) {
      params.set("customer_id", customerFilter.value);
    }
    if (archivedToggle.checked) {
      params.set("include_archived", "true");
    }
    const query = params.toString();
    return query ? `/api/projects?${query}` : "/api/projects";
  }

  // Nach erfolgreichem Laden verschwindet eine alte Fehlermeldung.
  function clearLoadError() {
    if (message.dataset.kind === "error") {
      message.clear();
    }
  }

  async function reloadProjectsOnly() {
    const request = ++listRequest;
    try {
      const result = await getJson(buildProjectsQuery());
      if (request !== listRequest) {
        return;
      }
      projects = result;
      clearLoadError();
      renderProjectList();
    } catch (error) {
      message.show(error.message, true);
    }
  }

  async function reloadAll() {
    const request = ++overviewRequest;
    const ownListRequest = ++listRequest;
    const archiveParam = archivedToggle.checked ? "?include_archived=true" : "";
    try {
      const [customerResp, projectResp, groupResp] = await Promise.all([
        getJson("/api/projects/customers"),
        getJson(buildProjectsQuery()),
        getJson(`/api/projects/by-customer${archiveParam}`),
      ]);
      if (request !== overviewRequest) {
        return;
      }
      customerSource = customerResp.source;
      customers = customerResp.customers;
      customerGroups = groupResp;
      if (ownListRequest === listRequest) {
        projects = projectResp;
      }
      clearLoadError();
      syncCustomerInputs();
      loaded = true;
      renderProjectList();
      renderCustomerGroups();
      updateSaveButton();
    } catch (error) {
      if (!loaded) {
        listArea.replaceChildren(); // den Hinweis „werden geladen“ wegnehmen
      }
      message.show(error.message, true);
    }
  }

  // --- Ereignisse ---

  newButton.addEventListener("click", () => requestForm(null));
  cancelButton.addEventListener("click", requestClose);
  keepButton.addEventListener("click", () => discardDialog.close("keep"));
  discardButton.addEventListener("click", () => discardDialog.close("discard"));

  customerSelect.addEventListener("change", updateSaveButton);
  customerIdInput.addEventListener("input", () => {
    // Der Name folgt der Nummer, solange er nicht selbst eingetippt wurde. Sonst bliebe beim
    // Wechsel der Nummer der Name des vorigen Kunden stehen.
    if (!nameTyped) {
      const cid = selectedCustomerId();
      customerNameInput.value = customers.find((c) => c.id === cid)?.name ?? "";
    }
    updateSaveButton();
  });
  customerNameInput.addEventListener("input", () => {
    nameTyped = customerNameInput.value.trim().length > 0;
  });
  nameInput.addEventListener("input", updateSaveButton);
  startInput.addEventListener("input", syncEndDate);
  durationInput.addEventListener("input", () => {
    durationEmptiedByEnd = false;
    syncEndDate();
  });
  endInput.addEventListener("change", syncDuration);
  for (const input of [startInput, durationInput, endInput]) {
    input.addEventListener("change", checkSchedule);
  }

  // app.js baut jeden Reiter nur einmal auf. Damit Einträge von anderen Geräten (LS-03) und
  // neue Kunden erscheinen, wird bei jeder Rückkehr neu geladen.
  window.addEventListener("hashchange", () => {
    if (window.location.hash === `#${id}`) {
      reloadAll();
    } else if (discardDialog.open) {
      // Im verborgenen Reiter wäre die Rückfrage unsichtbar, die Seite aber gesperrt.
      discardDialog.close("keep");
    }
  });
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible" && !panel.hidden) {
      reloadAll();
    }
  });

  searchInput.addEventListener("input", () => {
    window.clearTimeout(searchTimer);
    searchTimer = window.setTimeout(reloadProjectsOnly, 200);
  });
  statusFilter.addEventListener("change", reloadProjectsOnly);
  customerFilter.addEventListener("change", reloadProjectsOnly);
  archivedToggle.addEventListener("change", reloadAll);

  listViewBtn.addEventListener("click", () => showView("list"));
  customerViewBtn.addEventListener("click", () => showView("customers"));
  listViewBtn.addEventListener("keydown", onTabKey);
  customerViewBtn.addEventListener("keydown", onTabKey);

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (saving || busy.has(editingProject?.id)) {
      return;
    }
    formMessage.clear();
    message.clear();

    const cid = selectedCustomerId();
    if (cid === null) {
      formMessage.show("Bitte zuerst einen Kunden angeben.", true);
      return;
    }
    const problem = inputProblem();
    if (problem) {
      formMessage.show(problem, true);
      return;
    }

    const payload = {
      customer_id: cid,
      name: nameInput.value.trim(),
      baustelle: siteInput.value.trim(),
      status: statusSelect.value,
      start_date: startInput.value || null,
      duration_days: durationValue(),
      end_date: endInput.value || null,
      notes: notesInput.value.trim(),
    };
    if (customerSource !== "customers") {
      payload.customer_name = customerNameInput.value.trim();
    }

    // Solange gespeichert wird, sind die Knöpfe gesperrt – ein Doppelklick legt nichts doppelt
    // an, und das Formular lässt sich nicht nebenbei schließen oder wechseln.
    const editing = editingProject;
    const focused = document.activeElement;
    saving = true;
    if (editing) {
      busy.add(editing.id);
    }
    updateLocks();
    let failure = null;
    try {
      const saved = editing
        ? await sendJson("PATCH", `/api/projects/${editing.id}`, {
            version: editing.version,
            ...payload,
          })
        : await sendJson("POST", "/api/projects", payload);
      if (editing) {
        takeOver(saved, editing.version);
      }
      hideForm();
      message.show(
        editing
          ? `Projekt „${saved.name}“ (Nr. ${saved.id}) wurde gespeichert.`
          : `Projekt „${saved.name}“ wurde angelegt. Projektnummer zum Buchen: ${saved.id}.`,
      );
    } catch (error) {
      failure = error;
    }
    // Auch nach einem Fehler: Die Eingaben bleiben im Formular, die Liste zeigt den neuen Stand.
    await reloadAll();
    // Hat jemand anderes gespeichert, gilt im Formular noch die alte Version: Erneutes
    // Speichern würde wieder abgelehnt. Dann sagt die Meldung, wie es weitergeht.
    // Gefragt wird das Projekt selbst: In der gefilterten Liste kann es inzwischen fehlen.
    const current =
      failure && editing && (await getJson(`/api/projects/${editing.id}`).catch(() => null));
    saving = false;
    busy.delete(editing?.id);
    renderViews();

    if (!failure) {
      if (editing) {
        focusEditButton(editing.id);
      } else {
        newButton.focus();
      }
      return;
    }
    const outdated = current && current.version !== editing.version;
    formMessage.show(
      outdated
        ? `${failure.message} Dazu beim Projekt noch einmal „Bearbeiten“ wählen – ` +
            "dann zeigt das Formular den neuen Stand. Eigene Eingaben vorher kopieren: " +
            "Sie werden dabei nach einer Rückfrage verworfen." +
            (projects.some((p) => p.id === editing.id)
              ? ""
              : " Das Projekt steht gerade nicht in der Liste: Suche, Filter und " +
                "„Archivierte anzeigen“ prüfen.")
        : failure.message,
      true,
    );
    // Das Sperren hat den Fokus gelöst: zurück ins Feld, aus dem gespeichert wurde.
    if (document.activeElement === document.body) {
      (formFields.includes(focused) ? focused : saveButton).focus();
    }
  });

  updateViewVisibility();
  return reloadAll();
}
