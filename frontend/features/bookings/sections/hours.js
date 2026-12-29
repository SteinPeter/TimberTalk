// Der Abschnitt „Stunden“ im Reiter „Buchungen“ (Feature F4, Grundversion):
// Abends den Tag bestätigen – was im Kalender stand, ist schon als Vorschlag ausgefüllt
// (Arbeitszeit laut Kalender minus gesetzlicher Pause, ohne Uhrzeit 8 h). Dazu weitere Stunden
// von Hand und die Liste der Woche. Jede Buchung lässt sich in einem Fenster ändern oder löschen.
// Darunter die Summen der Woche je Projekt und je Mitarbeiter – gerechnet vom Backend in Decimal
// (/api/hours/summary), nicht hier im Browser. Wer „hours.view_all“ hat, sieht auch alle anderen.
// Das Projekt wählt man in einem Suchfeld (project-choices.js): zuletzt verwendete oder Text.
// Eingetragen in bookings/sections.js.

import { getJson, sendJson } from "../../../shared/api.js";
import { el, field, messageBox } from "../../../shared/dom.js";
import { can, currentAccount } from "../../../shared/session.js";
import { loadProjectChoices, projectPicker } from "../project-choices.js";

export const id = "hours";
export const title = "Stunden";
export const permission = "hours.book_own";

const isoDate = (day) => day.toLocaleDateString("sv-SE");
const parseDate = (text) => new Date(`${text}T12:00:00`);
const addDays = (text, days) => {
  const day = parseDate(text);
  day.setDate(day.getDate() + days);
  return isoDate(day);
};
const mondayOf = (text) => addDays(text, -((parseDate(text).getDay() + 6) % 7));
const longDate = (text) =>
  parseDate(text).toLocaleDateString("de-DE", { weekday: "long", day: "numeric", month: "long" });
const shortDate = (text) =>
  parseDate(text).toLocaleDateString("de-DE", { weekday: "short", day: "numeric", month: "numeric" });
const hoursText = (value) => Number(value).toLocaleString("de-DE", { minimumFractionDigits: 0, maximumFractionDigits: 2 });

// „7,5“ oder „7.5“ → „7.5“; keine Zahl oder mehr als zwei Nachkommastellen → null.
function toDecimalText(input) {
  const text = input.trim().replace(",", ".");
  return /^\d+(\.\d{1,2})?$/.test(text) ? text : null;
}

// Stunden als ganze Hundertstel – nur um eine Rückmeldung zu summieren, ohne Kommafehler.
const toCents = (value) => Math.round(Number(value) * 100);

export function render(container) {
  const viewAll = can("hours.view_all");
  const mayManage = can("hours.manage");
  const myId = currentAccount().id;
  let day = isoDate(new Date());
  let choices = null; // Projekte für die Auswahlfelder, siehe loadChoices()
  let recentProjects = [];
  let suggestionPickers = []; // die Auswahlfelder der Vorschläge des Tages

  // „Familie Berger – Carport“ statt nur der Nummer. Archivierte und alte Nummern: „Projekt 17“.
  const projectName = (projectId) =>
    choices?.items.find((item) => item.id === projectId)?.title ?? `Projekt ${projectId}`;

  let weekRequest = 0; // nur die Antwort der letzten Anfrage wird angezeigt

  // --- Tag wählen ---
  const dayInput = el("input", { type: "date", value: day, "aria-label": "Tag" });
  const dayLabel = el("h2", { class: "hours-day" });
  const nav = el(
    "div",
    { class: "hours-nav" },
    el("button", { type: "button", class: "button-quiet", onclick: () => setDay(addDays(day, -1)) }, "‹ Vortag"),
    dayInput,
    el("button", { type: "button", class: "button-quiet", onclick: () => setDay(isoDate(new Date())) }, "Heute"),
    el("button", { type: "button", class: "button-quiet", onclick: () => setDay(addDays(day, 1)) }, "Folgetag ›"),
  );

  // --- Aus dem Kalender ---
  const suggestionList = el("div", { class: "hours-suggestions" });
  const confirmButton = el("button", { type: "button", class: "button", disabled: true }, "Ausgewählte bestätigen");
  const suggestionMessage = messageBox();
  const fromCalendar = el(
    "section",
    { class: "form" },
    el("h2", {}, "Aus dem Kalender"),
    suggestionList,
    el("div", { class: "form-actions" }, confirmButton),
    suggestionMessage,
  );

  // --- Weitere Stunden von Hand ---
  const projectInput = projectPicker("Projekt", { onChange: () => updateBook() });
  const titleInput = el("input", { type: "text", autocomplete: "off", placeholder: "z. B. Aufmaß, Werkstatt" });
  const hoursInput = el("input", { type: "text", inputmode: "decimal", autocomplete: "off", placeholder: "z. B. 2,5" });
  const noteInput = el("textarea", { rows: "1" });
  const bookButton = el("button", { type: "submit", class: "button", disabled: true }, "Stunden buchen");
  const manualMessage = messageBox();
  // Von Hand bucht man selten – das Formular erscheint erst nach einem Klick.
  const manualToggle = el(
    "button",
    { type: "button", class: "button-quiet hours-toggle", "aria-expanded": "false" },
    "+ Weitere Stunden buchen",
  );
  const manualForm = el(
    "form",
    { class: "form", novalidate: "", hidden: true },
    el("h2", {}, "Weitere Stunden"),
    el("div", { class: "form-row" }, projectInput.box, field("Wofür", titleInput)),
    el("div", { class: "form-row" }, field("Stunden", hoursInput), field("Notiz", noteInput)),
    el(
      "div",
      { class: "form-actions" },
      bookButton,
      el("button", { type: "button", class: "button-quiet", onclick: () => showManual(false) }, "Abbrechen"),
    ),
  );

  function showManual(visible) {
    manualForm.hidden = !visible;
    manualToggle.hidden = visible;
    manualToggle.setAttribute("aria-expanded", String(visible));
    if (visible) {
      manualMessage.clear();
      projectInput.input.focus();
    }
  }
  manualToggle.addEventListener("click", () => showManual(true));

  // --- Woche ---
  const whoSelect = el(
    "select",
    { "aria-label": "Wessen Stunden", hidden: !viewAll },
    el("option", { value: "me" }, "Nur meine"),
    el("option", { value: "all" }, "Alle Mitarbeitenden"),
  );
  const weekTitle = el("h2", {});
  const weekBody = el("tbody");
  const weekFoot = el("tfoot");
  const weekEmpty = el("p", { class: "empty" }, "In dieser Woche ist noch nichts gebucht.");
  const weekTable = el(
    "div",
    { class: "table-scroll" },
    el("table", { class: "table" }, el("thead", {}, el("tr", {})), weekBody, weekFoot),
  );
  const weekMessage = messageBox();
  const sumsBox = el("div", { class: "hours-sums" });

  container.append(
    el("section", { class: "hours-section" }, nav, dayLabel, fromCalendar, manualToggle, manualForm, manualMessage),
    el("section", { class: "hours-week" }, el("div", { class: "hours-week-head" }, weekTitle, whoSelect), weekMessage, weekEmpty, weekTable, sumsBox),
  );

  // --- Anzeigen ---

  function showSuggestions(list) {
    suggestionPickers = [];
    if (list.length === 0) {
      suggestionList.replaceChildren(el("p", { class: "planning-free" }, "Für diesen Tag steht nichts im Kalender."));
      confirmButton.hidden = true;
      return;
    }
    confirmButton.hidden = false;
    suggestionList.replaceChildren(
      ...list.map((item) => {
        const box = el("input", { type: "checkbox", checked: !item.booked, disabled: item.booked, "aria-label": `${item.title} bestätigen` });
        const project = projectPicker(`Projekt für ${item.title}`, { hideLabel: true, onChange: () => updateConfirm() });
        project.input.disabled = item.booked;
        project.setValue(item.project_id, item.project_id && projectName(item.project_id));
        suggestionPickers.push(project);
        const hours = el("input", { type: "text", inputmode: "decimal", value: hoursText(item.hours), "aria-label": `Stunden für ${item.title}` });
        const row = el(
          "div",
          { class: `hours-suggestion${item.booked ? " hours-booked" : ""}` },
          el("label", { class: "form-check" }, box, el("span", {}, el("strong", {}, item.title), el("small", {}, item.booked ? `${item.time} · schon gebucht` : item.time))),
          el("div", { class: "hours-small-field" }, el("span", { "aria-hidden": "true" }, "Projekt"), project.box),
          el("label", { class: "hours-small-field" }, el("span", {}, "Stunden"), hours),
        );
        row.read = () => ({
          chosen: box.checked && !item.booked,
          incomplete: project.incomplete,
          data: {
            work_date: day,
            hours: toDecimalText(hours.value),
            project_id: project.value,
            title: item.title,
            calendar_entry_id: item.calendar_entry_id,
          },
        });
        for (const input of [box, hours]) {
          input.addEventListener("input", updateConfirm);
        }
        return row;
      }),
    );
    if (choices) {
      suggestionPickers.forEach((field) => field.setChoices(choices, recentProjects));
    }
    updateConfirm();
  }

  function chosenSuggestions() {
    return [...suggestionList.querySelectorAll(".hours-suggestion")].map((row) => row.read()).filter((r) => r.chosen);
  }

  function updateConfirm() {
    const chosen = chosenSuggestions();
    confirmButton.disabled = chosen.length === 0 || chosen.some((r) => r.data.hours === null || r.incomplete);
  }

  function showWeek(list, summary, monday) {
    const showPerson = viewAll && whoSelect.value === "all";
    weekTitle.textContent = `Gebucht in der Woche ab ${shortDate(monday)}`;
    weekEmpty.hidden = list.length > 0;
    weekTable.hidden = list.length === 0;
    sumsBox.hidden = list.length === 0;
    const headers = ["Tag", ...(showPerson ? ["Person"] : []), "Wofür", "Stunden", ""];
    weekTable.querySelector("thead tr").replaceChildren(
      ...headers.map((text) => el("th", { scope: "col", class: text === "Stunden" ? "hours-number" : "" }, text)),
    );
    weekBody.replaceChildren(
      ...list.map((entry) => {
        const label = `${entry.title || "Stunden"} vom ${shortDate(entry.work_date)}`;
        // Fremde Buchungen ändern und löschen nur, wer „hours.manage“ hat (prüft auch das Backend).
        const mine = entry.account_id === myId || mayManage;
        return el(
          "tr",
          {},
          el("td", {}, shortDate(entry.work_date)),
          ...(showPerson ? [el("td", {}, entry.person)] : []),
          el(
            "td",
            {},
            entry.title || projectName(entry.project_id),
            el("small", { class: "audit-area" }, [entry.title && entry.project_id ? projectName(entry.project_id) : "", entry.note].filter(Boolean).join(" · ")),
          ),
          el("td", { class: "hours-number" }, `${hoursText(entry.hours)} h`),
          el(
            "td",
            {},
            mine
              ? el(
                  "div",
                  { class: "hours-actions" },
                  el("button", { type: "button", class: "button-quiet", "aria-label": `Buchung ${label} ändern`, onclick: () => openEdit(entry) }, "Ändern"),
                  el("button", { type: "button", class: "button-quiet", "aria-label": `Buchung ${label} löschen`, onclick: () => remove(entry) }, "Löschen"),
                )
              : "",
          ),
        );
      }),
    );
    weekFoot.replaceChildren(
      el(
        "tr",
        {},
        el("th", { scope: "row", colspan: String(headers.length - 2) }, "Summe der Woche"),
        el("td", { class: "hours-number" }, `${hoursText(summary.total)} h`),
        el("td", {}),
      ),
    );

    // Summen je Projekt und – bei „Alle Mitarbeitenden“ – je Person, als kleine Tabellen.
    const sumTable = (caption, firstHeader, rows) =>
      el(
        "table",
        { class: "table hours-sum-table" },
        el("caption", {}, caption),
        el("thead", {}, el("tr", {}, el("th", { scope: "col" }, firstHeader), el("th", { scope: "col", class: "hours-number" }, "Stunden"))),
        el("tbody", {}, ...rows.map(([name, hours]) => el("tr", {}, el("th", { scope: "row" }, name), el("td", { class: "hours-number" }, `${hoursText(hours)} h`)))),
      );
    sumsBox.replaceChildren(
      sumTable(
        "Je Projekt",
        "Projekt",
        summary.per_project.map((item) => [item.project_id ? projectName(item.project_id) : "Ohne Projekt", item.hours]),
      ),
      ...(showPerson ? [sumTable("Je Mitarbeiter", "Person", summary.per_person.map((item) => [item.person, item.hours]))] : []),
    );
  }

  // --- Buchung ändern (Fenster) ---

  const editDate = el("input", { type: "date", required: "" });
  const editProject = projectPicker("Projekt", { onChange: () => updateEdit() });
  const editTitle = el("input", { type: "text", autocomplete: "off" });
  const editHours = el("input", { type: "text", inputmode: "decimal", autocomplete: "off" });
  const editNote = el("textarea", { rows: "1" });
  const editSave = el("button", { type: "submit", class: "button" }, "Speichern");
  const editCancel = el("button", { type: "button", class: "button-quiet" }, "Abbrechen");
  const editHint = el("p", { class: "hours-edit-who" });
  const editMessage = messageBox();
  const editHoursField = field("Stunden", editHours, "z. B. 7,5");
  const editHoursHint = editHoursField.querySelector(".form-hint");
  editHours.setAttribute("aria-describedby", "hours-edit-hint");
  editHoursHint.id = "hours-edit-hint";
  const editForm = el(
    "form",
    { class: "form", novalidate: "" },
    el("h2", { id: "hours-edit-title" }, "Buchung ändern"),
    editHint,
    el("div", { class: "form-row" }, field("Tag", editDate), editHoursField),
    el("div", { class: "form-row" }, editProject.box, field("Wofür", editTitle)),
    field("Notiz", editNote),
    editMessage,
    el("div", { class: "form-actions" }, editSave, editCancel),
  );
  const editDialog = el("dialog", { class: "hours-dialog", "aria-labelledby": "hours-edit-title" }, editForm);
  container.append(editDialog);
  let editing = null;

  // Gleich beim Tippen prüfen und sagen, was nicht passt – nicht erst beim Speichern.
  const updateEdit = () => {
    const hoursOk = toDecimalText(editHours.value) !== null;
    editSave.disabled = !editDate.value || !hoursOk || editProject.incomplete || !(editProject.value || editTitle.value.trim());
    const wrong = editHours.value.trim() !== "" && !hoursOk;
    editHoursHint.textContent = wrong ? "Bitte eine Zahl mit höchstens zwei Nachkommastellen, z. B. 7,5." : "z. B. 7,5";
    editHoursHint.classList.toggle("hours-hint-error", wrong);
    editHours.setAttribute("aria-invalid", String(wrong));
  };
  for (const input of [editDate, editTitle, editHours]) {
    input.addEventListener("input", updateEdit);
  }
  editCancel.addEventListener("click", () => editDialog.close());

  function openEdit(entry) {
    editing = entry;
    editHint.textContent = entry.account_id === myId ? "" : `Stunden von ${entry.person}`;
    editHint.hidden = entry.account_id === myId;
    editDate.value = entry.work_date;
    editProject.setValue(entry.project_id, entry.project_id && projectName(entry.project_id));
    editTitle.value = entry.title;
    editHours.value = hoursText(entry.hours);
    editNote.value = entry.note;
    editMessage.clear();
    updateEdit();
    editDialog.showModal();
    editHours.focus();
  }

  editForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    editMessage.clear();
    try {
      const changed = await sendJson("PUT", `/api/hours/${editing.id}`, {
        work_date: editDate.value,
        hours: toDecimalText(editHours.value),
        project_id: editProject.value,
        title: editTitle.value,
        note: editNote.value,
      });
      editDialog.close();
      await loadChoices();
      await loadDay(); // Vorschläge können sich ändern („schon gebucht“), dann die Woche
      weekMessage.show(`Geändert: ${hoursText(changed.hours)} h ${changed.title || projectName(changed.project_id)} am ${shortDate(changed.work_date)}`);
    } catch (error) {
      editMessage.show(error.message, true);
    }
  });

  // --- Laden ---

  // Projekte, Kunden und die zuletzt verwendeten für alle Auswahlfelder dieses Abschnitts.
  async function loadChoices() {
    try {
      [choices, recentProjects] = await Promise.all([loadProjectChoices(), getJson("/api/hours/recent-projects")]);
    } catch (error) {
      manualMessage.show(error.message, true);
      return;
    }
    for (const field of [projectInput, editProject, ...suggestionPickers]) {
      field.setChoices(choices, recentProjects);
    }
  }

  async function loadDay() {
    dayLabel.textContent = longDate(day);
    suggestionMessage.clear();
    try {
      showSuggestions(await getJson(`/api/hours/suggestions?day=${day}`));
    } catch (error) {
      suggestionMessage.show(error.message, true);
    }
    await loadWeek();
  }

  async function loadWeek() {
    const monday = mondayOf(day);
    const params = new URLSearchParams({ start: monday, end: addDays(monday, 6) });
    // Ohne „hours.view_all“ liefert die API ohnehin nur die eigenen; mit dem Recht wählt man.
    if (viewAll && whoSelect.value !== "all") {
      params.set("account_id", currentAccount().id);
    }
    const request = ++weekRequest;
    weekMessage.clear();
    try {
      const [list, summary] = await Promise.all([getJson(`/api/hours?${params}`), getJson(`/api/hours/summary?${params}`)]);
      if (request === weekRequest) {
        showWeek(list, summary, monday);
      }
    } catch (error) {
      if (request === weekRequest) {
        weekMessage.show(error.message, true);
      }
    }
  }

  function setDay(value) {
    day = value;
    dayInput.value = value;
    loadDay();
  }

  async function remove(entry) {
    if (!window.confirm(`Buchung „${entry.title || "Stunden"}“ vom ${shortDate(entry.work_date)} löschen?`)) {
      return;
    }
    try {
      await sendJson("DELETE", `/api/hours/${entry.id}`);
      await loadDay();
      weekMessage.show(`Gelöscht: ${hoursText(entry.hours)} h ${entry.title}.`);
    } catch (error) {
      weekMessage.show(error.message, true);
    }
  }

  // --- Bedienen ---

  dayInput.addEventListener("change", () => dayInput.value && setDay(dayInput.value));
  whoSelect.addEventListener("change", loadWeek);

  confirmButton.addEventListener("click", async () => {
    suggestionMessage.clear();
    const items = chosenSuggestions().map((r) => r.data);
    try {
      const booked = await sendJson("POST", "/api/hours/confirm-day", { items });
      const cents = booked.reduce((sum, entry) => sum + toCents(entry.hours), 0);
      await loadChoices();
      await loadDay(); // erst neu laden – das leert die Meldungen –, dann melden
      suggestionMessage.show(`Bestätigt: ${hoursText(cents / 100)} h am ${shortDate(day)}`);
    } catch (error) {
      suggestionMessage.show(error.message, true);
    }
  });

  const updateBook = () => {
    bookButton.disabled = toDecimalText(hoursInput.value) === null || projectInput.incomplete || !(projectInput.value || titleInput.value.trim());
  };
  for (const input of [titleInput, hoursInput]) {
    input.addEventListener("input", updateBook);
  }

  manualForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    manualMessage.clear();
    try {
      const booked = await sendJson("POST", "/api/hours", {
        work_date: day,
        hours: toDecimalText(hoursInput.value),
        project_id: projectInput.value,
        title: titleInput.value,
        note: noteInput.value,
      });
      manualForm.reset();
      projectInput.setValue(null);
      updateBook();
      showManual(false);
      manualMessage.show(`Gebucht: ${hoursText(booked.hours)} h ${booked.title || projectName(booked.project_id)}.`);
      await loadChoices();
      await loadWeek();
    } catch (error) {
      manualMessage.show(error.message, true);
    }
  });

  // app.js baut jeden Reiter nur einmal auf: Bei jeder Rückkehr neue Projekte und Kunden holen.
  window.addEventListener("hashchange", () => {
    if (window.location.hash === "#bookings") {
      loadChoices();
    }
  });

  return loadChoices().then(loadDay);
}
