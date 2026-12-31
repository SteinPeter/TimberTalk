// Der Reiter "Kalender" (Feature F8): wer ist wann wo – nach Tag, Woche oder Monat.
//
// Zwei Ansichten (Auswahl „Plantafel – alle“ oder eine Person), beide als Raster:
// - Plantafel: eine Zeile je Person, eine Spalte je Tag. Für die Planung im Büro.
// - Persönlicher Kalender: die Tage einer Person, ein Kästchen je Tag, nebeneinander im Streifen.
// Dazu der Zeitraum (Knöpfe „Tag | Woche | Monat“, gemerkt im Browser):
// - Tag: nur ein Tag; jeder Termin zeigt gleich Zeit, Ort und wer dabei ist.
// - Woche: Montag bis Sonntag, die Kalenderwoche (KW) groß oben.
// - Monat: Monatsraster Mo–So. In einem Tag stehen höchstens drei Termine, sonst „+ N weitere“.
//   Ein Klick auf den Tag öffnet ihn in der Tagesansicht. Auf der Plantafel steht ein Termin dort
//   nur einmal, auch wenn mehrere Personen dabei sind. Ziehen gibt es im Monat nicht.
// Scrollen: In Tag und Woche scrollt bzw. wischt man seitlich Tag für Tag weiter – in der Woche
// kann also auch ein Mittwoch vorne stehen (showStrip()). Monate scrollt man nach unten oder oben
// (showMonths()). Beides endlos, es wird nachgeladen. Die Knöpfe zum Blättern gibt es zusätzlich.
// Ein Termin zeigt im Raster nur seinen Namen (z. B. „Carport Berger“). Alles Weitere – Art, Zeit,
// Ort, wer noch dabei ist – steht im Tooltip, für Bildschirmleser im Namen des Knopfs und nach
// einem Klick: mit Planungsrecht im Dialog, sonst klappt der Termin auf.
// Mit dem Recht „calendar.dispatch“ trägt man Termine ein (Klick auf + in einer Zelle oder
// „Termin eintragen“) und ändert sie (Klick auf den Termin). Wer „calendar.view_all“ nicht hat,
// sieht nur den eigenen Kalender. Alles aus der API kommt mit textContent in die Seite.
//
// Fahrzeuge und Maschinen stehen als eigene Zeilen unter den Personen. Wer planen darf, zieht
// einen Termin mit der Maus auf einen anderen Tag oder eine andere Zeile; „Rückgängig“ holt ihn
// zurück. Auf dem Handy (ohne Ziehen) geht dasselbe über den Dialog.
//
// Farben: Jede Art von Termin (Baustelle, Werkstatt, Termin wie Beratung oder Besichtigung, Urlaub,
// krank, Berufsschule) hat eine eigene Farbe (Klasse planning-kind-<art> in style.css); eine
// Legende unter der Leiste erklärt sie. Feiertage (Feature holidays, F15) stehen mit Namen im
// Tageskopf und sind farbig hinterlegt – Farbe ist nie das Einzige, der Name steht immer dabei.
//
// Filter: Die Arten in der Legende sind zugleich Knöpfe. Wer z. B. „Baustelle“ und „Werkstatt“
// drückt, sieht nur noch diese Termine – in jeder Ansicht und jedem Zeitraum. „Alle zeigen“ hebt
// den Filter auf. Er gilt nur, solange die Seite offen ist (bewusst nicht gemerkt, damit niemand
// beim nächsten Mal Termine vermisst). Gefiltert wird nur die Anzeige, nicht die API.

import { getJson, sendJson } from "../../shared/api.js";
import { el, field, menuButton, messageBox } from "../../shared/dom.js";
import { addressLink } from "../../shared/maps.js";
import { can, currentAccount } from "../../shared/session.js";
import { openIcal } from "./ical.js";

export const id = "planning";
export const title = "Kalender";

const BOARD = "board"; // Wert der Ansicht „Plantafel“; sonst steht dort die Nummer einer Person
const VIEW_KEY = "timbertalk.planning.view";
const RANGE_KEY = "timbertalk.planning.range";
const DAY_NAMES = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"];
const MONTH_LIMIT = 3; // so viele Termine stehen höchstens in einem Tag der Monatsansicht
const STRIP_STEP = 14; // Tag und Woche: so viele Tage lädt der Streifen auf einmal nach
const SNAP_SHARE = 0.15; // so weit (Anteil einer Tagesspalte) muss man ziehen, um weiterzukommen

// Die drei Zeiträume mit den Texten der Knöpfe zum Blättern.
const RANGES = {
  day: { label: "Tag", back: "‹ Vortag", next: "Folgetag ›" },
  week: { label: "Woche", back: "‹ Vorwoche", next: "Nächste ›" },
  month: { label: "Monat", back: "‹ Vormonat", next: "Folgemonat ›" },
};

// --- Datum ohne Zeitzonen-Ärger: immer als Text JJJJ-MM-TT, gerechnet am Mittag ---------

function isoDate(day) {
  return day.toLocaleDateString("sv-SE");
}

function parseDate(text) {
  return new Date(`${text}T12:00:00`);
}

function addDays(text, days) {
  const day = parseDate(text);
  day.setDate(day.getDate() + days);
  return isoDate(day);
}

function mondayOf(text) {
  const day = parseDate(text);
  return addDays(text, -((day.getDay() + 6) % 7));
}

// Kalenderwoche nach ISO 8601: Die Woche gehört zu dem Jahr, in dem ihr Donnerstag liegt, und
// KW 1 ist die Woche mit dem ersten Donnerstag im Januar.
// Math.round auf ganze Tage: In der Sommerzeit fehlt eine Stunde, sonst wäre die KW um 1 zu klein.
function weekNumber(monday) {
  const thursday = parseDate(addDays(monday, 3));
  const januaryFirst = new Date(thursday.getFullYear(), 0, 1, 12);
  const days = Math.round((thursday - januaryFirst) / 86400000);
  return 1 + Math.floor(days / 7);
}

// Erster und letzter Tag des Monats, in dem `text` liegt.
function firstOfMonth(text) {
  return `${text.slice(0, 7)}-01`;
}

function lastOfMonth(text) {
  const day = parseDate(firstOfMonth(text));
  day.setMonth(day.getMonth() + 1, 0); // Tag 0 des Folgemonats = letzter Tag dieses Monats
  return isoDate(day);
}

function addMonths(text, months) {
  const day = parseDate(firstOfMonth(text));
  day.setMonth(day.getMonth() + months);
  return isoDate(day);
}

const shortDate = (text) => parseDate(text).toLocaleDateString("de-DE", { day: "numeric", month: "numeric" });
const longDate = (text) =>
  parseDate(text).toLocaleDateString("de-DE", { weekday: "long", day: "numeric", month: "long" });
const monthName = (text) => parseDate(text).toLocaleDateString("de-DE", { month: "long", year: "numeric" });
const shortTime = (text) => (text ? text.slice(0, 5) : "");

function savedRange() {
  try {
    const saved = localStorage.getItem(RANGE_KEY);
    return saved in RANGES ? saved : "week";
  } catch {
    return "week";
  }
}

export async function render(panel) {
  const me = currentAccount();
  const mayDispatch = can("calendar.dispatch");
  const today = isoDate(new Date());

  let range = savedRange(); // "day", "week" oder "month"
  let anchor = today; // ein Tag im gezeigten Zeitraum; Tag und Woche: der erste sichtbare Tag
  let stripStart = null; // Tag und Woche: geladene Tage im Streifen, erster …
  let stripEnd = null; // … und letzter
  let visibleCount = 7; // Woche: so viele Tage passen nebeneinander (strip(), je nach Breite)
  let generation = 0; // zählt jedes load() – Nachgeladenes für eine ältere Ansicht wird verworfen
  let people = [];
  let resources = [];
  let kinds = [];
  let entries = [];
  let holidays = new Map(); // Tag (JJJJ-MM-TT) → Name des Feiertags
  let months = []; // Monatsansicht: die geladenen Monate untereinander (je der Erste, JJJJ-MM-01)
  const monthData = new Map(); // Monat → { entries, holidays } aus der API
  const shownKinds = new Set(); // gewählte Arten im Filter; leer = alle zeigen
  let view = BOARD;

  // --- Gerüst ---
  const weekNumberLabel = el("strong", { class: "planning-week-number" });
  const weekRange = el("span", { class: "planning-week-range" });
  const weekLabel = el("p", { class: "planning-week", "aria-live": "polite" }, weekNumberLabel, weekRange);
  const viewSelect = el("select", { "aria-label": "Ansicht" });
  const newButton = el("button", { type: "button", class: "button", hidden: !mayDispatch }, "Termin eintragen");

  // Was man selten braucht, steht im Menü „Mehr“ statt dauerhaft auf der Seite.
  // Urlaub beantragt man im Reiter „Zeitkonto“ (F14), nicht hier.
  function moreMenu() {
    const items = [{ label: "Kalender aufs Handy holen …", onSelect: openIcal }];
    return menuButton(el("button", { type: "button", class: "button-quiet" }, "Mehr ▾"), items);
  }
  const backButton = el("button", { type: "button", class: "button-quiet", onclick: () => move(-1) });
  const nextButton = el("button", { type: "button", class: "button-quiet", onclick: () => move(1) });

  // Tag | Woche | Monat: drei Knöpfe nebeneinander, der gewählte ist gedrückt (aria-pressed).
  const rangeButtons = Object.entries(RANGES).map(([key, { label }]) =>
    el("button", { type: "button", "data-range": key, onclick: () => setRange(key) }, label),
  );
  const rangeSwitch = el("div", { class: "planning-range", role: "group", "aria-label": "Zeitraum" }, ...rangeButtons);

  const toolbar = el(
    "div",
    { class: "planning-toolbar" },
    el(
      "div",
      { class: "planning-nav" },
      backButton,
      el("button", { type: "button", class: "button-quiet", onclick: () => goTo(today) }, "Heute"),
      nextButton,
    ),
    weekLabel,
    el("div", { class: "planning-actions" }, rangeSwitch, viewSelect, newButton, moreMenu()),
  );
  const message = messageBox();
  const legend = el("ul", { class: "planning-legend", "aria-label": "Terminarten – zum Filtern antippen" });
  const content = el("div", { class: "planning-content" });
  const ganttBox = el("section", { class: "planning-gantt" });

  panel.replaceChildren(
    el("h1", {}, "Kalender"),
    el("p", { class: "hint" }, "Wer ist wann wo – nach Tag, Woche oder Monat."),
    toolbar,
    legend,
    message,
    ganttBox,
    content,
  );

  async function loadGantt() {
    try {
      const [items, todayData] = await Promise.all([
        getJson("/api/planning/gantt"),
        getJson(`/api/planning/today?day=${today}`),
      ]);
      const rows = items.map((item) => {
        const row = el("div", { class: "planning-gantt-item" });
        row.append(el("span", {}, `${item.name} (${item.customer_name}) · ${item.start_date || "offen"} – ${item.end_date || "offen"} · ${item.status}`));
        if (item.start_date && item.end_date) {
          const change = async (payload) => {
            try {
              await sendJson("PATCH", `/api/planning/gantt/projects/${item.project_id}`, { ...payload, version: item.version });
              await loadGantt();
            } catch (error) {
              message.show(error.message, true);
            }
          };
          const move = (delta) => change({ start_date: addDays(item.start_date, delta), end_date: addDays(item.end_date, delta) });
          const span = Math.round((parseDate(item.end_date) - parseDate(item.start_date)) / 86400000) + 1;
          row.append(
            el("button", { type: "button", class: "button-quiet", onclick: () => move(-1) }, "← 1 Tag"),
            el("button", { type: "button", class: "button-quiet", onclick: () => move(1) }, "→ 1 Tag"),
            el("button", { type: "button", class: "button-quiet", onclick: () => change({ duration_days: span + 1 }) }, "Verlängern"),
            el("button", { type: "button", class: "button-quiet", disabled: span <= 1, onclick: () => change({ duration_days: span - 1 }) }, "Verkürzen"),
          );
        }
        return row;
      });
      ganttBox.replaceChildren(
        el("h2", {}, "Projekt-Gantt"),
        el("p", { class: "hint" }, `Heute: ${todayData.entries.length} Termin(e), ${todayData.open_project_count} offene Projekte.`),
        ...rows,
      );
    } catch (error) {
      ganttBox.replaceChildren(el("p", { class: "hint" }, `Gantt nicht verfügbar: ${error.message}`));
    }
  }

  // Die Legende: je Art ein Knopf mit farbigem Kästchen und Namen – gedrückt heißt „nur diese
  // zeigen“ (aria-pressed). Dazu „Feiertag“ (nur Erklärung, kein Filter) und, sobald gefiltert
  // wird, „Alle zeigen“.
  function fillLegend() {
    const swatch = (className) => el("span", { class: `planning-swatch ${className}`, "aria-hidden": "true" });
    const filters = kinds.map((kind) =>
      el(
        "li",
        {},
        el(
          "button",
          {
            type: "button",
            class: "planning-filter",
            "aria-pressed": String(shownKinds.has(kind.kind)),
            onclick: () => toggleKind(kind.kind),
          },
          swatch(`planning-kind-${kind.kind}`),
          kind.label,
        ),
      ),
    );
    const holiday = el("li", { class: "planning-legend-note" }, swatch("planning-swatch-holiday"), "Feiertag");
    const reset = shownKinds.size
      ? [el("li", {}, el("button", { type: "button", class: "planning-filter-reset", onclick: () => toggleKind(null) }, "Alle zeigen"))]
      : [];
    legend.replaceChildren(...filters, holiday, ...reset);
  }

  // Eine Art an- oder abwählen; null wählt alle ab (= alle zeigen). Der Fokus bleibt auf dem
  // Knopf, damit man mit der Tastatur weiter wählen kann.
  function toggleKind(kind) {
    if (kind === null) {
      shownKinds.clear();
    } else if (shownKinds.has(kind)) {
      shownKinds.delete(kind);
    } else {
      shownKinds.add(kind);
    }
    fillLegend();
    show({ keepScroll: true });
    const focus = kind === null ? legend.querySelector(".planning-filter") : legend.querySelectorAll(".planning-filter")[kinds.findIndex((k) => k.kind === kind)];
    focus?.focus();
  }

  const dialog = buildDialog();
  panel.append(dialog.node);

  // --- Laden ---

  // Der gezeigte Zeitraum: erster und letzter sichtbarer Tag. In der Woche beginnt er beim Tag,
  // der links steht – das kann auch ein Mittwoch sein –, und umfasst so viele Tage, wie
  // nebeneinander passen. Der Monat beginnt am Montag vor dem Ersten und endet am Sonntag nach
  // dem Letzten – so füllt er ganze Wochen (höchstens 42 Tage).
  function period() {
    if (range === "day") {
      return { start: anchor, end: anchor };
    }
    if (range === "month") {
      return monthPeriod(anchor);
    }
    return { start: anchor, end: addDays(anchor, visibleCount - 1) };
  }

  function monthPeriod(day) {
    return { start: mondayOf(firstOfMonth(day)), end: addDays(mondayOf(lastOfMonth(day)), 6) };
  }

  // Alle Tage von start bis end, als Text JJJJ-MM-TT.
  function daysOf({ start, end }) {
    const list = [];
    for (let day = start; day <= end; day = addDays(day, 1)) {
      list.push(day);
    }
    return list;
  }

  // Termine und Feiertage von start bis end (höchstens 62 Tage, Grenze der API).
  async function fetchRange(start, end) {
    const params = new URLSearchParams({ start, end });
    if (view !== BOARD) {
      params.set("account_id", view);
    }
    const [found, free] = await Promise.all([
      getJson(`/api/planning/entries?${params}`),
      getJson(`/api/holidays?start=${start}&end=${end}`),
    ]);
    return { entries: found, holidays: new Map(free.map((holiday) => [holiday.day, holiday.name])) };
  }

  // Groß oben: der Tag, die KW oder der Monat; klein daneben der genaue Zeitraum.
  function fillHeading() {
    const { start, end } = period();
    if (range === "day") {
      weekNumberLabel.textContent = anchor === today ? `Heute, ${longDate(anchor)}` : longDate(anchor);
      weekRange.textContent = `KW ${weekNumber(mondayOf(anchor))}`;
    } else if (range === "month") {
      weekNumberLabel.textContent = monthName(anchor);
      weekRange.textContent = `KW ${weekNumber(start)}–${weekNumber(mondayOf(end))}`;
    } else {
      const first = weekNumber(mondayOf(start));
      const last = weekNumber(mondayOf(end));
      weekNumberLabel.textContent = first === last ? `KW ${first}` : `KW ${first}–${last}`;
      weekRange.textContent = `${shortDate(start)}–${parseDate(end).toLocaleDateString("de-DE")}`;
    }
    backButton.textContent = RANGES[range].back;
    nextButton.textContent = RANGES[range].next;
    for (const button of rangeButtons) {
      button.setAttribute("aria-pressed", String(button.dataset.range === range));
    }
  }

  // Lädt, was zu sehen ist, und zeigt es. Tag und Woche: zwei Wochen vor dem ersten sichtbaren
  // Tag bis vier Wochen danach; weitere lädt das Scrollen nach (extendStrip()). Monat: den Monat
  // und je einen davor und danach; weitere lädt das Scrollen nach (loadMonthData()).
  // Klickt man schneller, als die Antworten kommen (z. B. Person wählen und gleich zurück), gilt
  // nur das zuletzt Angefragte: Jede Antwort wird verworfen, wenn inzwischen neu geladen wurde
  // (generation) – sonst könnte eine langsame alte Antwort die neue Ansicht überschreiben.
  async function load() {
    generation += 1;
    const started = generation;
    fillHeading();
    try {
      if (range === "month") {
        const wanted = [addMonths(anchor, -1), firstOfMonth(anchor), addMonths(anchor, 1)];
        const found = await Promise.all(wanted.map(fetchMonth));
        if (started !== generation) {
          return;
        }
        months = wanted;
        monthData.clear();
        wanted.forEach((month, index) => addMonthData(month, found[index]));
      } else {
        const start = addDays(anchor, -STRIP_STEP);
        const end = addDays(anchor, 2 * STRIP_STEP - 1);
        const found = await fetchRange(start, end);
        if (started !== generation) {
          return;
        }
        stripStart = start;
        stripEnd = end;
        ({ entries, holidays } = found);
      }
    } catch (error) {
      if (started !== generation) {
        return;
      }
      // Nichts Altes unter der neuen Überschrift zeigen: Zeitraum vergessen, Anzeige leeren.
      // Der nächste erfolgreiche load() baut alles neu auf.
      entries = [];
      stripStart = null;
      stripEnd = null;
      months = [];
      monthData.clear();
      content.replaceChildren();
      message.show(error.message, true);
      return;
    }
    show();
  }

  // Termine und Feiertage eines Monats (ganze Wochen, wie das Monatsblatt sie zeigt).
  function fetchMonth(month) {
    const { start, end } = monthPeriod(month);
    return fetchRange(start, end);
  }

  // Einen geladenen Monat mit den anderen zusammenführen (entries, holidays), damit entriesOn()
  // für alle Monate gilt. Ein Termin über die Monatsgrenze steht nur einmal darin.
  function addMonthData(month, data) {
    monthData.set(month, data);
    const byId = new Map();
    holidays = new Map();
    for (const data of monthData.values()) {
      data.entries.forEach((entry) => byId.set(entry.id, entry));
      data.holidays.forEach((name, day) => holidays.set(day, name));
    }
    entries = [...byId.values()];
  }

  // Einen Zeitraum vor (1) oder zurück (-1). In der Woche sieben Tage weiter – vom gerade
  // vordersten Tag aus, der Wochentag bleibt.
  function move(step) {
    if (range === "month") {
      anchor = addMonths(anchor, step);
    } else {
      anchor = addDays(anchor, range === "day" ? step : 7 * step);
    }
    load();
  }

  // Zu einem Tag springen; in der Woche zum Montag seiner Woche („Heute“ zeigt die ganze Woche).
  function goTo(day) {
    anchor = range === "week" ? mondayOf(day) : day;
    load();
  }

  function setRange(value) {
    if (value === "week" && range !== "week") {
      anchor = mondayOf(anchor);
    }
    range = value;
    try {
      localStorage.setItem(RANGE_KEY, value);
    } catch {
      // Merken geht nicht (z. B. privates Fenster) – dann eben nicht.
    }
    load();
  }

  // Aus der Monatsansicht: diesen Tag in der Tagesansicht öffnen.
  function openDay(day) {
    anchor = day;
    setRange("day");
  }

  // Eine Zeile der Plantafel: eine Person ("p:3") oder ein Fahrzeug/eine Maschine ("r:2").
  const rowKey = (type, rowId) => `${type}:${rowId}`;
  const parseRow = (key) => ({ type: key[0], id: Number(key.slice(2)) });

  function inRow(entry, key) {
    const row = parseRow(key);
    const list = row.type === "p" ? entry.people : entry.resources;
    return list.some((item) => item.id === row.id);
  }

  // Die Termine an einem Tag (in einer Zeile). Ohne { all: true } nur die Arten aus dem Filter.
  function entriesOn(day, key, { all = false } = {}) {
    return entries.filter(
      (entry) =>
        entry.start_date <= day &&
        entry.end_date >= day &&
        (key === undefined || inRow(entry, key)) &&
        (all || shownKinds.size === 0 || shownKinds.has(entry.kind)),
    );
  }

  // Ein Termin als Eingabe für die API (für Verschieben und Rückgängig).
  function toBody(entry) {
    return {
      title: entry.title,
      kind: entry.kind,
      start_date: entry.start_date,
      end_date: entry.end_date,
      start_time: entry.start_time ? shortTime(entry.start_time) : null,
      end_time: entry.end_time ? shortTime(entry.end_time) : null,
      location: entry.location,
      note: entry.note,
      project_id: entry.project_id,
      people: entry.people.map((person) => person.id),
      resources: entry.resources.map((resource) => resource.id),
    };
  }

  // --- Verschieben per Ziehen ---

  // Zieht man einen Termin von Tag/Zeile A nach Tag/Zeile B, rücken erster und letzter Tag um
  // denselben Abstand. Wechselt die Zeile, tritt die neue Person (das neue Fahrzeug) an die Stelle
  // der alten; alle anderen Eingeplanten bleiben.
  async function moveEntry(entryId, fromKey, fromDay, toKey, toDay) {
    const entry = entries.find((item) => item.id === entryId);
    if (!entry || (fromKey === toKey && fromDay === toDay)) {
      return;
    }
    const from = parseRow(fromKey);
    const to = parseRow(toKey);
    if (from.type !== to.type) {
      message.show("Termine lassen sich nur von Person zu Person oder von Fahrzeug zu Fahrzeug ziehen.", true);
      return;
    }
    const before = toBody(entry);
    const after = toBody(entry);
    const shift = Math.round((parseDate(toDay) - parseDate(fromDay)) / 86400000);
    after.start_date = addDays(entry.start_date, shift);
    after.end_date = addDays(entry.end_date, shift);
    const listName = from.type === "p" ? "people" : "resources";
    if (from.id !== to.id) {
      after[listName] = [...new Set(after[listName].map((id) => (id === from.id ? to.id : id)))];
    }
    await saveMove(entry.id, after, before, `Verschoben: ${entry.title}`);
  }

  async function saveMove(entryId, body, undoBody, text) {
    try {
      const saved = await sendJson("PUT", `/api/planning/entries/${entryId}`, body);
      await load();
      const warning = saved.warnings.length ? ` Achtung: ${saved.warnings.join(" ")}` : "";
      message.show(`${text}.${warning}`);
      if (undoBody) {
        message.append(
          " ",
          el(
            "button",
            {
              type: "button",
              class: "button-quiet planning-undo",
              onclick: () => saveMove(entryId, undoBody, null, `Zurückgeholt: ${body.title}`),
            },
            "Rückgängig",
          ),
        );
      }
    } catch (error) {
      message.show(error.message, true);
    }
  }

  // --- Anzeigen ---

  // keepScroll: Der Monat bleibt, wo man hingescrollt hat (Filter an/aus). Sonst – nach load() –
  // steht der Monat von anchor oben.
  function show({ keepScroll = false } = {}) {
    if (range === "month") {
      showMonths(keepScroll);
      return;
    }
    showStrip();
  }

  // --- Tag und Woche: seitlich durch die Tage scrollen ---

  // Die geladenen Tage stehen als Spalten in einem langen Streifen (.planning-strip), der
  // seitlich scrollt – mit Finger, Trackpad oder Shift + Mausrad. Zu sehen sind in der Woche so
  // viele Tage, wie nebeneinander passen (PC 7, Handy 2), am Tag einer. Der Streifen rastet
  // immer an einer Tagesgrenze ein, und zwar schon bei wenig Auslenkung: Wer eine Spalte um
  // SNAP_SHARE weiterzieht, landet auf der nächsten (settle()). So kann auch ein Mittwoch vorne
  // stehen. Kommt man dem Ende nahe, lädt extendStrip() zwei Wochen nach und hängt nur die neuen
  // Spalten an (strip.add()) – der Streifen bleibt, wo er gerade ist, auch mitten im Wischen.
  // Die Namen der Personen bleiben links stehen.
  // Tastatur: Nur die Tage, die man gerade sieht, sind erreichbar; die anderen sind inert
  // (markVisible()). Sonst müsste man sich mit Tab durch Hunderte unsichtbare Knöpfe arbeiten.
  // Weiter kommt man mit „Folgetag“/„Nächste Woche“.
  let stripWatch = null; // beobachtet die Breite, um bei Größenänderung neu aufzuteilen
  let strip = null; // der gezeigte Streifen: { node, add } – damit extendStrip() Tage anhängen kann

  function showStrip() {
    if (stripStart === null) {
      return;
    }
    let days = daysOf({ start: stripStart, end: stripEnd });
    const board = view === BOARD;
    const node = el("div", { class: `planning-strip${range === "week" && board ? " planning-board-wrap" : ""}` });
    const person = people.find((p) => p.id === Number(view));
    content.replaceChildren(...(!board && person ? [personalHeading(person)] : []), node);

    // Breiten: Namensspalte fest, die Tage teilen sich den Rest.
    const rem = parseFloat(getComputedStyle(document.documentElement).fontSize);
    const narrow = matchMedia("(max-width: 40rem)").matches;
    const nameWidth = board ? (narrow ? 6.5 : 9) * rem : 0;
    const room = node.clientWidth - nameWidth;
    visibleCount = range === "day" ? 1 : Math.max(2, Math.min(7, Math.floor(room / (6.5 * rem))));
    const column = room / visibleCount;
    node.style.setProperty("--planning-name", `${nameWidth}px`);
    node.style.setProperty("--planning-col", `${column}px`);
    node.style.setProperty("--planning-days", String(days.length));
    node.append(board ? boardTable(days) : personalList(Number(view), days));
    fillHeading();

    let rest = Math.max(0, days.indexOf(anchor));
    node.scrollLeft = rest * column;
    let touching = false;
    let timer = null;
    const smooth = matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth";

    // Wenn das Scrollen zur Ruhe kommt: an der nächsten Tagesgrenze einrasten. Schon ab
    // SNAP_SHARE einer Spalte geht es zum nächsten bzw. vorigen Tag (mit Schwung auch weiter).
    function settle() {
      if (touching || !node.isConnected) {
        return; // Finger noch drauf – oder dieser Streifen ist schon durch einen neuen ersetzt
      }
      const position = node.scrollLeft / column;
      if (Math.abs(position - rest) < 0.02) {
        arrived();
        return;
      }
      const target =
        position > rest ? Math.floor(position + 1 - SNAP_SHARE) : Math.ceil(position - 1 + SNAP_SHARE);
      rest = Math.max(0, Math.min(days.length - visibleCount, target));
      if (Math.abs(position - rest) < 0.02) {
        arrived(); // steht schon genau dort – es kommt kein Scrollen mehr, das settle() auslöst
      } else {
        node.scrollTo({ left: rest * column, behavior: smooth });
      }
    }

    // Nur die sichtbaren Tage für Tastatur und Vorlesen freigeben, die übrigen inert. Läuft bei
    // jedem Scrollen (einmal je Bild), ändert aber nur etwas, wenn andere Tage zu sehen sind.
    let visibleKey = "";
    function markVisible() {
      const first = days[Math.max(0, Math.floor(node.scrollLeft / column + 0.02))];
      const last = days[Math.min(days.length - 1, Math.ceil((node.scrollLeft + room) / column - 0.02) - 1)];
      if (`${first}|${last}` === visibleKey) {
        return;
      }
      visibleKey = `${first}|${last}`;
      for (const item of node.querySelectorAll("[data-day]")) {
        item.inert = item.dataset.day < first || item.dataset.day > last;
      }
    }

    // Nachgeladene Tage vorne (-1) oder hinten (1) als Spalten einfügen, ohne neu zu bauen.
    // Vorne rückt die Scrollposition um die neue Breite nach, damit nichts springt.
    function add(direction, newDays) {
      const before = node.scrollWidth;
      const table = node.querySelector(".planning-board");
      const grid = node.querySelector(".planning-week-grid");
      if (table) {
        addBoardColumns(table, direction, newDays);
      } else if (grid) {
        const sections = newDays.map((day) => personalDay(Number(view), day));
        direction < 0 ? grid.prepend(...sections) : grid.append(...sections);
      }
      days = direction < 0 ? [...newDays, ...days] : [...days, ...newDays];
      node.style.setProperty("--planning-days", String(days.length));
      if (direction < 0) {
        rest += newDays.length;
        node.scrollLeft += node.scrollWidth - before;
      }
      visibleKey = "";
      markVisible();
    }
    strip = { node, add };
    markVisible();

    // Eingerastet: Dieser Tag steht jetzt vorne. Nahe am Ende wird nachgeladen.
    function arrived() {
      if (anchor !== days[rest]) {
        anchor = days[rest];
        fillHeading();
      }
      if (rest < 7) {
        extendStrip(-1);
      } else if (rest + visibleCount >= days.length - 7) {
        extendStrip(1);
      }
    }

    let frame = 0;
    node.addEventListener("scroll", () => {
      clearTimeout(timer);
      timer = setTimeout(settle, 100);
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(markVisible);
    });
    node.addEventListener("touchstart", () => (touching = true), { passive: true });
    // Finger weg – oder die Berührung abgebrochen (Systemgeste, Anruf): danach einrasten.
    const released = () => {
      touching = false;
      clearTimeout(timer);
      timer = setTimeout(settle, 100);
    };
    node.addEventListener("touchend", released);
    node.addEventListener("touchcancel", released);

    // Ändert sich die Breite (Fenster, Leiste ein-/ausgeklappt), neu aufteilen.
    stripWatch?.disconnect();
    let width = node.clientWidth;
    stripWatch = new ResizeObserver(() => {
      // Breite 0: Der Reiter ist gerade versteckt – dann nichts tun.
      if (node.isConnected && node.clientWidth > 0 && Math.abs(node.clientWidth - width) > 1) {
        width = node.clientWidth;
        showStrip();
      }
    });
    stripWatch.observe(node);
  }

  // Zwei Wochen vorne (-1) oder hinten (1) nachladen und als Spalten an den Streifen hängen
  // (strip.add()). Nur wenn der Streifen inzwischen ersetzt wurde, wird er neu gebaut.
  let extending = false;
  async function extendStrip(direction) {
    if (extending) {
      return;
    }
    extending = true;
    const started = generation;
    try {
      const start = direction < 0 ? addDays(stripStart, -STRIP_STEP) : addDays(stripEnd, 1);
      const end = direction < 0 ? addDays(stripStart, -1) : addDays(stripEnd, STRIP_STEP);
      const found = await fetchRange(start, end);
      if (started !== generation) {
        return; // inzwischen neu geladen (andere Ansicht, anderer Zeitraum) – verwerfen
      }
      const byId = new Map(entries.map((entry) => [entry.id, entry]));
      found.entries.forEach((entry) => byId.set(entry.id, entry));
      entries = [...byId.values()];
      found.holidays.forEach((name, day) => holidays.set(day, name));
      if (direction < 0) {
        stripStart = start;
      } else {
        stripEnd = end;
      }
      const newDays = daysOf({ start, end });
      if (strip?.node.isConnected) {
        strip.add(direction, newDays);
      } else if (range !== "month") {
        showStrip();
      }
    } catch (error) {
      if (started === generation) {
        message.show(error.message, true);
      }
    } finally {
      extending = false;
    }
  }

  // Kurzer Name des Wochentags („Mo“) – unabhängig davon, mit welchem Tag der Zeitraum beginnt.
  function dayName(day) {
    return DAY_NAMES[(parseDate(day).getDay() + 6) % 7];
  }

  // Vorschlag für „Termin eintragen“: heute, wenn heute im Zeitraum liegt, sonst der erste Tag
  // (im Monat: der Erste des Monats).
  function suggestedDay() {
    const { start, end } = period();
    if (today >= start && today <= end && (range !== "month" || today.slice(0, 7) === anchor.slice(0, 7))) {
      return today;
    }
    return range === "month" ? firstOfMonth(anchor) : start;
  }

  // Alles, was man über einen Termin wissen will, als Zeilen: Art, Zeit und Ort, wer noch dabei
  // ist. withPeople: auch die Personen nennen (im persönlichen Kalender die Kollegen) – außer der
  // Person mit der Nummer exceptId (in ihrer eigenen Zeile der Plantafel muss sie nicht stehen).
  // Jede Zeile ist { text } – die Zeile mit dem Ort hat zusätzlich { time, location }, damit der
  // Ort sichtbar als Link zu Google Maps erscheinen kann (detailNodes()).
  function detailLines(entry, withPeople, exceptId = null) {
    const lines = [];
    if (entry.title !== entry.kind_label) {
      lines.push({ text: entry.kind_label });
    }
    const time = entry.start_time ? `${shortTime(entry.start_time)}–${shortTime(entry.end_time)}` : "ganztägig";
    lines.push({ text: [time, entry.location].filter(Boolean).join(" · "), time, location: entry.location });
    const others = entry.people.filter((person) => person.id !== exceptId);
    const together = withPeople ? [...others, ...entry.resources] : entry.resources;
    if (together.length) {
      lines.push({ text: together.map((p) => p.display_name).join(", ") });
    }
    if (entry.note) {
      lines.push({ text: entry.note });
    }
    return lines;
  }

  // Die Zeilen sichtbar unter dem Namen – der Ort als Link „Route in Google Maps“.
  function detailNodes(lines) {
    return lines.map((line) =>
      line.location
        ? el("span", { class: "planning-chip-detail" }, `${line.time} · `, addressLink(line.location))
        : el("span", { class: "planning-chip-detail" }, line.text),
    );
  }

  // Ein Termin als kurzes Kärtchen: nur der Name. Mit Planungsrecht ist es ein Knopf zum Ändern
  // und lässt sich auf der Plantafel ziehen (drag = { key, day }: woher er gezogen wird). Ohne
  // Planungsrecht klappt es per Klick auf und zeigt die Einzelheiten.
  // full: die Einzelheiten stehen gleich darunter (Tagesansicht). Dann ist das Kärtchen kein
  // Knopf (in einem Knopf darf kein Link stehen), sondern der Name ist der Knopf zum Ändern; ein
  // Klick irgendwo sonst aufs Kärtchen tut dasselbe, nur der Ort öffnet Google Maps.
  // onOpen: ein Klick tut etwas anderes, z. B. den Tag öffnen (Monatsansicht ohne Planungsrecht).
  function chip(entry, { withPeople = false, exceptId = null, drag = null, full = false, onOpen = null } = {}) {
    const lines = detailLines(entry, withPeople, exceptId);
    const texts = lines.map((line) => line.text);
    const absent = kinds.find((kind) => kind.kind === entry.kind)?.absence;
    const className = `planning-chip planning-kind-${entry.kind}${absent ? " planning-chip-absence" : ""}`;
    const name = el("span", { class: "planning-chip-title" }, entry.title);
    const tooltip = [entry.title, ...texts].join("\n");
    if (onOpen) {
      return el(
        "button",
        { type: "button", class: className, title: tooltip, "aria-label": `${entry.title} – ${texts.join(", ")}`, onclick: onOpen },
        name,
      );
    }
    if (!mayDispatch && full) {
      return el("div", { class: `${className} planning-chip-full` }, name, ...detailNodes(lines));
    }
    if (!mayDispatch) {
      return el("details", { class: className, title: tooltip }, el("summary", {}, name), ...detailNodes(lines));
    }
    let node;
    if (full) {
      const edit = el(
        "button",
        { type: "button", class: "planning-chip-edit", "aria-label": `${entry.title} ändern – ${texts.join(", ")}`, onclick: () => dialog.open(entry) },
        name,
      );
      node = el("div", { class: `${className} planning-chip-full planning-chip-card` }, edit, ...detailNodes(lines));
      node.addEventListener("click", (event) => {
        if (!event.target.closest("a, button")) {
          dialog.open(entry);
        }
      });
    } else {
      node = el(
        "button",
        {
          type: "button",
          class: className,
          title: tooltip,
          "aria-label": `${entry.title} ändern – ${texts.join(", ")}`,
          onclick: () => dialog.open(entry),
        },
        name,
      );
    }
    if (drag) {
      node.draggable = true;
      node.addEventListener("dragstart", (event) => {
        event.dataTransfer.effectAllowed = "move";
        event.dataTransfer.setData("text/plain", JSON.stringify({ id: entry.id, ...drag }));
      });
    }
    return node;
  }

  // Eine Zelle der Plantafel: Termine dieser Zeile an diesem Tag, dazu „+“ und Ablegen.
  function cell(key, label, day) {
    const classes = [day === today ? "planning-today" : "", holidays.has(day) ? "planning-holiday" : ""];
    const td = el(
      "td",
      { class: classes.filter(Boolean).join(" "), "data-day": day },
      ...entriesOn(day, key).map((entry) =>
        chip(entry, {
          drag: mayDispatch ? { key, day } : null,
          full: range === "day",
          withPeople: range === "day",
          exceptId: parseRow(key).type === "p" ? parseRow(key).id : null,
        }),
      ),
    );
    if (!mayDispatch) {
      return td;
    }
    const row = parseRow(key);
    td.append(
      el(
        "button",
        {
          type: "button",
          class: "planning-add",
          "aria-label": `Termin für ${label} am ${dayName(day)} ${shortDate(day)} eintragen`,
          onclick: () =>
            dialog.open(null, row.type === "p" ? { day, personId: row.id } : { day, resourceId: row.id }),
        },
        "+",
      ),
    );
    td.addEventListener("dragover", (event) => {
      event.preventDefault();
      td.classList.add("planning-drop");
    });
    td.addEventListener("dragleave", () => td.classList.remove("planning-drop"));
    td.addEventListener("drop", (event) => {
      event.preventDefault();
      td.classList.remove("planning-drop");
      try {
        const data = JSON.parse(event.dataTransfer.getData("text/plain"));
        moveEntry(data.id, data.key, data.day, key, day);
      } catch {
        // Etwas anderes als ein Termin wurde abgelegt – nichts zu tun.
      }
    });
    return td;
  }

  // Die Plantafel für die Tage `days` – eine Tabelle, die im Streifen seitlich scrollt
  // (data-scroll="x": shared/tables.js stellt sie nicht untereinander). Der Montag nennt im Kopf
  // seine Kalenderwoche, weil vorne nicht immer ein Montag steht.
  function boardTable(days) {
    if (people.length === 0) {
      return el("p", { class: "empty" }, "Es gibt noch keine Konten, die man einplanen kann.");
    }
    const head = el(
      "tr",
      {},
      el("th", { scope: "col", class: "planning-person planning-corner" }, "Wer"),
      ...days.map(headCell),
    );
    // data-key und data-name: damit addBoardColumns() weiß, wessen Zeile es ist.
    const rows = people.map((person) =>
      el(
        "tr",
        { "data-key": rowKey("p", person.id), "data-name": person.display_name },
        el(
          "th",
          { scope: "row", class: "planning-person" },
          el("button", { type: "button", class: "planning-person-link", onclick: () => setView(String(person.id)) }, person.display_name),
        ),
        ...days.map((day) => cell(rowKey("p", person.id), person.display_name, day)),
      ),
    );
    if (resources.length) {
      rows.push(
        el("tr", { class: "planning-group" }, el("th", { scope: "rowgroup", colspan: String(days.length + 1) }, "Fahrzeuge und Maschinen")),
        ...resources.map((resource) =>
          el(
            "tr",
            { "data-key": rowKey("r", resource.id), "data-name": resource.name },
            el(
              "th",
              { scope: "row", class: "planning-person" },
              resource.name,
              el("small", { class: "planning-resource-kind" }, resource.category_label),
            ),
            ...days.map((day) => cell(rowKey("r", resource.id), resource.name, day)),
          ),
        ),
      );
    }
    return el("table", { class: "planning-board", "data-scroll": "x" }, el("thead", {}, head), el("tbody", {}, ...rows));
  }

  // Der Kopf einer Tagesspalte: Wochentag und Datum, am Montag die KW, am Feiertag sein Name.
  function headCell(day) {
    return el(
      "th",
      {
        scope: "col",
        class: [day === today ? "planning-today" : "", holidays.has(day) ? "planning-holiday" : ""].filter(Boolean).join(" "),
        "aria-current": day === today ? "date" : "false",
        "data-day": day,
      },
      `${dayName(day)} ${shortDate(day)}`,
      ...(dayName(day) === "Mo" ? [el("small", { class: "planning-week-start" }, `KW ${weekNumber(day)}`)] : []),
      ...(holidays.has(day) ? [el("small", { class: "planning-holiday-name" }, holidays.get(day))] : []),
    );
  }

  // Nachgeladene Tage als Spalten in die Plantafel: vorne (-1) gleich hinter die Namen, hinten (1)
  // ans Ende jeder Zeile. Die Zwischenzeile „Fahrzeuge und Maschinen“ wird nur breiter.
  function addBoardColumns(table, direction, newDays) {
    for (const row of table.rows) {
      if (row.classList.contains("planning-group")) {
        row.cells[0].colSpan += newDays.length;
        continue;
      }
      const cells = row.dataset.key
        ? newDays.map((day) => cell(row.dataset.key, row.dataset.name, day))
        : newDays.map(headCell);
      direction < 0 ? row.cells[0].after(...cells) : row.append(...cells);
    }
  }

  // Überschrift über dem Kalender einer Person: „Meine Woche“, „Tag von Max Berger“ …
  function personalHeading(person) {
    const own = { day: "Mein Tag", week: "Meine Woche", month: "Mein Monat" };
    const other = { day: "Tag", week: "Woche", month: "Monat" };
    return el("h2", {}, person.id === me.id ? own[range] : `${other[range]} von ${person.display_name}`);
  }

  // Woche oder Tag einer Person als Raster: ein Kästchen je Tag, nebeneinander im Streifen (am PC
  // bis zu 7, auf dem Handy 2 bis 3). Am einzelnen Tag stehen die Einzelheiten jedes Termins gleich
  // dabei. Die Überschrift („Meine Woche“) setzt showStrip() darüber, damit sie nicht mitscrollt.
  function personalList(personId, days) {
    const list = el("div", { class: "planning-list" });
    const grid = el("div", { class: "planning-week-grid" }, ...days.map((day) => personalDay(personId, day)));
    list.append(grid);
    return list;
  }

  // Ein Tag im persönlichen Kalender: Überschrift, Feiertag, Termine oder „frei“.
  function personalDay(personId, day) {
    const dayEntries = entriesOn(day, rowKey("p", personId));
    return el(
      "section",
      {
        class: `planning-day${day === today ? " planning-today" : ""}${holidays.has(day) ? " planning-holiday" : ""}`,
        "aria-label": longDate(day),
        "aria-current": day === today ? "date" : "false",
        "data-day": day,
      },
      el("h3", {}, day === today ? `Heute · ${shortDate(day)}` : `${dayName(day)} ${shortDate(day)}`),
      ...(holidays.has(day) ? [el("p", { class: "planning-holiday-name" }, `Feiertag: ${holidays.get(day)}`)] : []),
      ...(dayEntries.length
        ? dayEntries.map((entry) => chip(entry, { withPeople: entry.people.length > 1, exceptId: personId, full: range === "day" }))
        : // „frei“ nur, wenn wirklich nichts ansteht – nicht, wenn der Filter Termine ausblendet.
          holidays.has(day) || entriesOn(day, rowKey("p", personId), { all: true }).length
          ? []
          : [el("p", { class: "planning-free" }, "frei")]),
    );
  }

  // --- Monat: nach unten scrollen ---

  // Die Monate stehen untereinander in einem eigenen Scrollbereich (.planning-months), darüber
  // fest die Wochentage. Kommt man beim Scrollen nahe ans Ende, hängt loadMoreMonths() den
  // nächsten Monat an, nahe am Anfang setzt es den vorigen davor (und rückt die Scrollposition um
  // dessen Höhe nach, damit nichts springt). Die Überschrift oben zeigt den Monat, der gerade oben
  // im Bereich steht. Der Filter baut die Monate neu, die Scrollposition bleibt; nach dem Blättern
  // („Folgemonat“) steht der Monat von anchor oben.
  let monthScroller = null;

  function showMonths(keepScroll) {
    const keep = keepScroll && monthScroller?.isConnected ? monthScroller.scrollTop : null;
    const personId = view === BOARD ? null : Number(view);
    const person = people.find((p) => p.id === personId);
    monthScroller = el(
      "div",
      { class: "planning-months", "data-view": view },
      el("div", { class: "planning-month-weekdays", "aria-hidden": "true" }, ...DAY_NAMES.map((name) => el("span", {}, name))),
      ...months.map(monthSection),
    );
    content.replaceChildren(...(person ? [personalHeading(person)] : []), monthScroller);
    if (keep !== null) {
      monthScroller.scrollTop = keep;
    } else {
      const current = monthScroller.querySelector(`[data-month="${firstOfMonth(anchor)}"]`);
      monthScroller.scrollTop = current ? current.offsetTop - monthScroller.firstChild.offsetHeight : 0;
    }
    const scroller = monthScroller;
    const shownFor = generation;
    let busy = false;
    let frame = 0;
    scroller.addEventListener("scroll", () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(async () => {
        // Wird schon etwas anderes geladen (z. B. nach „Folgemonat“), zählt dieser Bereich nicht
        // mehr – sonst setzte er anchor auf seinen alten Monat zurück.
        if (shownFor !== generation || scroller !== monthScroller) {
          return;
        }
        followMonth();
        if (busy) {
          return;
        }
        busy = true;
        try {
          await loadMoreMonths();
        } catch (error) {
          if (shownFor === generation) {
            message.show(error.message, true);
          }
        }
        busy = false;
      });
    });
  }

  // Der Monat, der oben im Bereich steht, wird zum gezeigten (anchor) – für Überschrift,
  // „Vormonat“/„Folgemonat“ und „Termin eintragen“.
  function followMonth() {
    const top = monthScroller.scrollTop + monthScroller.firstChild.offsetHeight + 40;
    let visible = months[0];
    for (const section of monthScroller.querySelectorAll(".planning-month")) {
      if (section.offsetTop <= top) {
        visible = section.dataset.month;
      }
    }
    if (firstOfMonth(anchor) !== visible) {
      anchor = visible;
      fillHeading();
    }
  }

  async function loadMoreMonths() {
    const scroller = monthScroller;
    const started = generation;
    // Inzwischen neu geladen oder neu aufgebaut? Dann gehört die Antwort zu einer alten Ansicht.
    const stale = () => started !== generation || scroller !== monthScroller;
    const reach = scroller.clientHeight;
    if (scroller.scrollTop + scroller.clientHeight > scroller.scrollHeight - reach) {
      const next = addMonths(months.at(-1), 1);
      const found = await fetchMonth(next);
      if (stale()) {
        return;
      }
      addMonthData(next, found);
      months.push(next);
      scroller.append(monthSection(next));
    } else if (scroller.scrollTop < reach) {
      const before = addMonths(months[0], -1);
      const found = await fetchMonth(before);
      if (stale()) {
        return;
      }
      addMonthData(before, found);
      months.unshift(before);
      const height = scroller.scrollHeight;
      scroller.firstChild.after(monthSection(before));
      scroller.scrollTop += scroller.scrollHeight - height;
    }
  }

  // Ein Monat als Raster Mo–So, eine Zeile je Woche; vor dem Ersten leere Felder, damit er am
  // richtigen Wochentag beginnt. Je Tag: die Zahl (Klick öffnet den Tag), ein Feiertag mit Namen
  // und höchstens MONTH_LIMIT Termine, sonst „+ N weitere“. Auf der Plantafel steht ein Termin nur
  // einmal, auch wenn mehrere Personen dabei sind; wer dabei ist, steht im Tooltip und im Namen.
  // Auf dem Handy werden die Termine zu Farbstrichen und der ganze Tag ist der Knopf (style.css).
  function monthSection(month) {
    const personId = view === BOARD ? null : Number(view);
    const grid = el("div", { class: "planning-month-grid" });
    const blanks = (parseDate(month).getDay() + 6) % 7;
    for (let i = 0; i < blanks; i++) {
      grid.append(el("div", { class: "planning-month-blank", "aria-hidden": "true" }));
    }
    for (const day of daysOf({ start: month, end: lastOfMonth(month) })) {
      const dayEntries = entriesOn(day, personId === null ? undefined : rowKey("p", personId));
      const shown = dayEntries.slice(0, MONTH_LIMIT);
      const rest = dayEntries.length - shown.length;
      const holiday = holidays.get(day);
      const count = dayEntries.length === 0 ? "keine Termine" : dayEntries.length === 1 ? "1 Termin" : `${dayEntries.length} Termine`;
      const classes = ["planning-month-day", day === today ? "planning-today" : "", holiday ? "planning-holiday" : ""];
      grid.append(
        el(
          "section",
          { class: classes.filter(Boolean).join(" "), "aria-current": day === today ? "date" : "false" },
          el(
            "button",
            {
              type: "button",
              class: "planning-month-date",
              "aria-label": `${longDate(day)} öffnen – ${count}${holiday ? `, Feiertag: ${holiday}` : ""}`,
              onclick: () => openDay(day),
            },
            String(Number(day.slice(8))),
          ),
          ...(holiday ? [el("small", { class: "planning-holiday-name" }, holiday)] : []),
          ...shown.map((entry) => chip(entry, { withPeople: true, onOpen: mayDispatch ? null : () => openDay(day) })),
          ...(rest > 0
            ? [el("button", { type: "button", class: "planning-month-more", onclick: () => openDay(day) }, `+ ${rest} weitere`)]
            : []),
        ),
      );
    }
    return el("section", { class: "planning-month", "data-month": month, "aria-label": monthName(month) }, el("h3", { class: "planning-month-name" }, monthName(month)), grid);
  }

  function setView(value) {
    view = value;
    viewSelect.value = value;
    try {
      localStorage.setItem(VIEW_KEY, value);
    } catch {
      // Merken geht nicht (z. B. privates Fenster) – dann eben nicht.
    }
    load();
  }

  function fillViewSelect() {
    const options = [];
    if (people.length > 1) {
      options.push(el("option", { value: BOARD }, "Plantafel – alle"));
    }
    for (const person of people) {
      const label = person.id === me.id ? `Mein Kalender (${person.display_name})` : person.display_name;
      options.push(el("option", { value: String(person.id) }, label));
    }
    viewSelect.replaceChildren(...options);
    viewSelect.hidden = options.length < 2;

    let saved = null;
    try {
      saved = localStorage.getItem(VIEW_KEY);
    } catch {
      saved = null;
    }
    const allowed = options.map((option) => option.value);
    // Wer planen darf, beginnt mit der Plantafel; alle anderen mit dem eigenen Kalender.
    const own = String(me.id);
    const fallback = mayDispatch && allowed.includes(BOARD) ? BOARD : own;
    view = allowed.includes(saved) ? saved : fallback;
    viewSelect.value = view;
  }

  viewSelect.addEventListener("change", () => setView(viewSelect.value));
  newButton.addEventListener("click", () =>
    // Vorschlag für den Tag: heute, wenn heute im Zeitraum liegt; sonst der erste Tag (im Monat: der Erste).
    dialog.open(null, { day: suggestedDay(), personId: view === BOARD ? null : Number(view) }),
  );

  // --- Dialog: Termin eintragen oder ändern ---

  function buildDialog() {
    let editing = null;
    const heading = el("h2", { id: "planning-dialog-title" });
    const titleInput = el("input", { type: "text", required: "", autocomplete: "off", placeholder: "z. B. Carport Berger" });
    const kindSelect = el("select");
    const startInput = el("input", { type: "date", required: "" });
    const endInput = el("input", { type: "date", required: "" });
    const allDay = el("input", { type: "checkbox", checked: true });
    const startTime = el("input", { type: "time", step: "900", value: "07:00" });
    const endTime = el("input", { type: "time", step: "900", value: "16:00" });
    const times = el("div", { class: "form-row", hidden: true }, field("Beginn", startTime), field("Ende", endTime));
    const locationInput = el("input", { type: "text", autocomplete: "off", placeholder: "z. B. Potsdam, Lindenstraße 4" });
    // Unter dem Ort: Link zur Route in Google Maps, sobald ein Ort dasteht.
    const route = el("p", { class: "planning-route", hidden: true });
    function showRoute() {
      const place = locationInput.value.trim();
      route.hidden = !place;
      route.replaceChildren(...(place ? [addressLink(place, "Route in Google Maps")] : []));
    }
    locationInput.addEventListener("input", showRoute);
    const noteInput = el("textarea", { rows: "1", placeholder: "z. B. Material vorher in der Halle laden" });
    const projectInput = el("input", { type: "number", min: "1", step: "1", inputmode: "numeric" });
    const peopleBox = el("fieldset", { class: "planning-people" });
    const resourcesBox = el("fieldset", { class: "planning-people" });
    const saveButton = el("button", { type: "submit", class: "button" }, "Speichern");
    const deleteButton = el("button", { type: "button", class: "button-quiet planning-delete" }, "Löschen");
    const cancelButton = el("button", { type: "button", class: "button-quiet" }, "Abbrechen");
    const formMessage = messageBox();

    const form = el(
      "form",
      { class: "form planning-form", method: "dialog", novalidate: "" },
      heading,
      field("Worum geht es?", titleInput),
      field("Art", kindSelect),
      el("div", { class: "form-row" }, field("Erster Tag", startInput), field("Letzter Tag", endInput)),
      el("label", { class: "form-check" }, allDay, el("span", {}, "Ganzer Tag")),
      times,
      el(
        "div",
        { class: "form-row" },
        field("Ort", locationInput),
        field("Projektnummer", projectInput, "Freiwillig. Damit landen die Stunden auf dem Projekt."),
      ),
      route,
      field("Notiz", noteInput),
      peopleBox,
      resourcesBox,
      formMessage,
      el("div", { class: "form-actions" }, saveButton, cancelButton, deleteButton),
    );
    const node = el("dialog", { class: "planning-dialog", "aria-labelledby": "planning-dialog-title" }, form);

    allDay.addEventListener("change", () => {
      times.hidden = allDay.checked;
    });
    // Der letzte Tag folgt dem ersten, solange er davor läge.
    startInput.addEventListener("change", () => {
      if (!endInput.value || endInput.value < startInput.value) {
        endInput.value = startInput.value;
      }
    });
    cancelButton.addEventListener("click", () => node.close());

    function fillPeople(selected) {
      peopleBox.replaceChildren(
        el("legend", {}, "Wer?"),
        ...people.map((person) =>
          el(
            "label",
            { class: "form-check" },
            el("input", { type: "checkbox", value: String(person.id), checked: selected.includes(person.id) }),
            el("span", {}, person.display_name),
          ),
        ),
      );
    }

    function fillResources(selected) {
      resourcesBox.hidden = resources.length === 0;
      resourcesBox.replaceChildren(
        el("legend", {}, "Fahrzeuge und Maschinen"),
        ...resources.map((resource) =>
          el(
            "label",
            { class: "form-check" },
            el("input", { type: "checkbox", value: String(resource.id), checked: selected.includes(resource.id) }),
            el("span", {}, `${resource.name} (${resource.category_label})`),
          ),
        ),
      );
    }

    function open(entry, { day = today, personId = null, resourceId = null } = {}) {
      editing = entry;
      formMessage.clear();
      kindSelect.replaceChildren(...kinds.map((kind) => el("option", { value: kind.kind }, kind.label)));
      heading.textContent = entry ? "Termin ändern" : "Termin eintragen";
      titleInput.value = entry?.title ?? "";
      kindSelect.value = entry?.kind ?? "job";
      startInput.value = entry?.start_date ?? day;
      endInput.value = entry?.end_date ?? day;
      allDay.checked = !entry?.start_time;
      times.hidden = allDay.checked;
      startTime.value = shortTime(entry?.start_time) || "07:00";
      endTime.value = shortTime(entry?.end_time) || "16:00";
      locationInput.value = entry?.location ?? "";
      showRoute();
      noteInput.value = entry?.note ?? "";
      projectInput.value = entry?.project_id ?? "";
      fillPeople(entry ? entry.people.map((p) => p.id) : personId ? [personId] : []);
      fillResources(entry ? entry.resources.map((r) => r.id) : resourceId ? [resourceId] : []);
      deleteButton.hidden = !entry;
      node.showModal();
      titleInput.focus();
    }

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      formMessage.clear();
      const chosen = [...peopleBox.querySelectorAll("input:checked")].map((box) => Number(box.value));
      const chosenResources = [...resourcesBox.querySelectorAll("input:checked")].map((box) => Number(box.value));
      const body = {
        title: titleInput.value,
        kind: kindSelect.value,
        start_date: startInput.value,
        end_date: endInput.value || startInput.value,
        start_time: allDay.checked ? null : startTime.value,
        end_time: allDay.checked ? null : endTime.value,
        location: locationInput.value,
        note: noteInput.value,
        project_id: projectInput.value ? Number(projectInput.value) : null,
        people: chosen,
        resources: chosenResources,
      };
      try {
        const saved = editing
          ? await sendJson("PUT", `/api/planning/entries/${editing.id}`, body)
          : await sendJson("POST", "/api/planning/entries", body);
        node.close();
        const done = `Gespeichert: ${saved.entry.title}.`;
        message.show(saved.warnings.length ? `${done} Achtung: ${saved.warnings.join(" ")}` : done);
        const { start, end } = period();
        if (saved.entry.start_date > end || saved.entry.end_date < start) {
          anchor = saved.entry.start_date;
        }
        await load();
      } catch (error) {
        formMessage.show(error.message, true);
      }
    });

    deleteButton.addEventListener("click", async () => {
      if (!window.confirm(`Termin „${editing.title}“ wirklich löschen?`)) {
        return;
      }
      try {
        await sendJson("DELETE", `/api/planning/entries/${editing.id}`);
        node.close();
        message.show(`Gelöscht: ${editing.title}.`);
        await load();
      } catch (error) {
        formMessage.show(error.message, true);
      }
    });

    return { node, open };
  }

  // --- Start ---
  [people, resources, kinds] = await Promise.all([
    getJson("/api/planning/people"),
    getJson("/api/planning/resources"),
    getJson("/api/planning/kinds"),
  ]);
  fillViewSelect();
  fillLegend();
  if (range === "week") {
    anchor = mondayOf(anchor); // die Woche beginnt beim ersten Öffnen am Montag
  }
  await load();
  await loadGantt();
}
