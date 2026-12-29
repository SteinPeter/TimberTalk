// Auswahlfeld mit Suche: Man wählt aus einer Liste oder tippt, was man weiß – z. B. Kunde,
// Kundennummer oder Adresse. Vor dem Tippen stehen oben die zuletzt verwendeten Einträge.
// Für wenige feste Werte genügt weiter ein <select>.
//
//   const project = picker("Projekt", { placeholder: "…", onChange: () => … });
//   form.append(project.box);
//   project.setItems([{ id, title, detail, search, numbers }], [zuletzt verwendete ids]);
//   project.value            // die gewählte id oder null
//   project.incomplete       // true: Es steht Text im Feld, aber nichts ist gewählt
//
// Bedienung mit der Tastatur wie bei einer Combobox (WAI-ARIA): Pfeile, Enter, Escape.
// Alles aus der API kommt mit textContent in die Seite (el() aus dom.js).

import { el } from "./dom.js";

// Mehr Zeilen liest niemand; darunter steht, dass man weitertippen soll.
const MAX_SHOWN = 50;

let counter = 0; // für eindeutige ids

// Macht Texte vergleichbar: „Lindenstraße 4“ → „lindenstrasse 4“, „80×200“ → „80x200“,
// „160mm“ → „160 mm“.
function normalize(text) {
  return text
    .toLowerCase()
    .replaceAll("ß", "ss")
    .replaceAll("×", "x")
    .replaceAll("²", "2")
    .replaceAll("³", "3")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/(\d)(mm|cm|m|kg|km)\b/g, "$1 $2")
    .replace(/[^\p{L}\p{N}]+/gu, " ")
    .trim();
}

// „Müller“ soll auch mit „Mueller“ gefunden werden.
const spellOut = (text) =>
  text.toLowerCase().normalize("NFC").replaceAll("ä", "ae").replaceAll("ö", "oe").replaceAll("ü", "ue");

// Der Text, in dem gesucht wird – einmal je Eintrag gebildet.
const searchText = (text) => `${normalize(text)} ${normalize(spellOut(text))}`;

// Passt, wenn jedes getippte Wort irgendwo vorkommt; die Reihenfolge ist egal.
export function matches(text, query) {
  const haystack = searchText(text);
  return normalize(query).split(" ").every((word) => haystack.includes(word));
}

// Reihenfolge der Treffer: erst eine genau getippte Nummer („1“ meint Kunde 1, nicht jede Nummer
// mit einer 1), dann Wörter, die so anfangen, dann der Rest.
function rank(item, words) {
  if (words.some((word) => item.numbers.includes(word))) {
    return 0;
  }
  return words.every((word) => ` ${item.haystack}`.includes(` ${word}`)) ? 1 : 2;
}

// label: Beschriftung, bei hideLabel nur für Bildschirmleser. allLabel: Überschrift über der
// ganzen Liste. noResult(text): eigener Satz, wenn nichts passt (oder null für den üblichen).
export function picker(
  label,
  { placeholder = "", allLabel = "Alle", hideLabel = false, noResult = () => null, onChange = () => {} } = {},
) {
  const id = `picker-${++counter}`;
  let items = [];
  let recent = [];
  let value = null;
  let fallback = null; // Name eines gewählten Eintrags, den es in der Liste nicht (mehr) gibt
  let options = []; // die sichtbaren Zeilen: { item, node }
  let active = -1;
  let typed = false; // seit dem Öffnen getippt? Erst dann wird gefiltert.

  const input = el("input", {
    id,
    type: "text",
    role: "combobox",
    autocomplete: "off",
    autocapitalize: "off",
    spellcheck: "false",
    placeholder,
    "aria-autocomplete": "list",
    "aria-expanded": "false",
    "aria-controls": `${id}-list`,
    "aria-describedby": `${id}-hint`,
  });
  if (hideLabel) {
    input.setAttribute("aria-label", label);
  }
  const clearButton = el("button", { type: "button", class: "picker-clear", "aria-label": `${label}: Auswahl löschen`, hidden: true }, "×");
  // Der Pfeil zeigt: Hier gibt es eine Liste. Er ist nur ein Zeichen, der Klick trifft das Feld.
  const arrow = el("span", { class: "picker-arrow", "aria-hidden": "true" });
  const list = el("div", { id: `${id}-list`, class: "picker-list", role: "listbox", "aria-label": label, hidden: true });
  const hint = el("small", { id: `${id}-hint`, class: "form-hint picker-hint", hidden: true });
  const status = el("span", { class: "picker-status", role: "status" });
  const control = el("div", { class: "picker" }, input, arrow, clearButton, list, status);
  // Kein <label> um alles herum: Ein Klick auf eine Zeile würde sonst wieder das Feld anklicken.
  const box = el(
    "div",
    { class: "form-field" },
    ...(hideLabel ? [] : [el("span", {}, el("label", { for: id }, label))]),
    control,
    hint,
  );

  const find = (wanted) => items.find((item) => item.id === wanted) ?? null;
  const incomplete = () => value === null && input.value.trim() !== "";

  function showHint() {
    const wrong = incomplete() && list.hidden;
    hint.textContent = wrong ? "Bitte einen Eintrag aus der Liste wählen." : "";
    hint.hidden = !wrong;
    input.setAttribute("aria-invalid", String(wrong));
    clearButton.hidden = input.value === "" || input.disabled;
    arrow.hidden = !clearButton.hidden || input.disabled;
  }

  // Das Feld zeigt den Namen des gewählten Eintrags; title zeigt ihn ganz, wenn er zu lang ist.
  function showValue() {
    const item = find(value);
    input.value = value === null ? "" : (item?.title ?? fallback ?? `Nr. ${value}`);
    input.title = [input.value, item?.detail].filter(Boolean).join("\n");
    showHint();
  }

  function close() {
    list.hidden = true;
    active = -1;
    typed = false;
    status.textContent = "";
    input.setAttribute("aria-expanded", "false");
    input.removeAttribute("aria-activedescendant");
    showHint();
  }

  function choose(newValue) {
    const changed = newValue !== value;
    value = newValue;
    fallback = null;
    showValue();
    close();
    if (changed) {
      onChange(value);
    }
  }

  function setActive(index) {
    options[active]?.node.classList.remove("picker-active");
    active = index;
    const option = options[active];
    if (option) {
      option.node.classList.add("picker-active");
      option.node.scrollIntoView({ block: "nearest" });
      input.setAttribute("aria-activedescendant", option.node.id);
    } else {
      input.removeAttribute("aria-activedescendant");
    }
  }

  function row(item) {
    const node = el(
      "div",
      { id: `${id}-option-${options.length}`, class: "picker-option", role: "option", "aria-selected": String(item.id === value) },
      el("span", { class: "picker-title" }, item.title),
      ...(item.detail ? [el("small", {}, item.detail)] : []),
    );
    node.addEventListener("click", () => {
      choose(item.id);
      input.focus();
    });
    options.push({ item, node });
    return node;
  }

  function group(title, entries, index) {
    const titleId = `${id}-group-${index}`;
    return el(
      "div",
      { role: "group", "aria-labelledby": titleId },
      el("div", { id: titleId, class: "picker-group" }, title),
      ...entries.map(row),
    );
  }

  function open() {
    options = [];
    active = -1;
    input.removeAttribute("aria-activedescendant");
    const query = typed ? normalize(input.value) : "";
    let content;
    let found;
    if (query) {
      const words = query.split(" ");
      found = items
        .filter((item) => words.every((word) => item.haystack.includes(word)))
        .sort((a, b) => rank(a, words) - rank(b, words));
      content = found.slice(0, MAX_SHOWN).map(row);
    } else {
      // Erst die zuletzt verwendeten, darunter alle übrigen – keiner steht doppelt da.
      const last = recent.map(find).filter(Boolean);
      const others = items.filter((item) => !last.includes(item));
      found = items;
      content = [
        ...(last.length ? [group("Zuletzt verwendet", last, 0)] : []),
        ...(others.length ? [group(last.length ? `Weitere ${allLabel}` : allLabel, others.slice(0, MAX_SHOWN), 1)] : []),
      ];
    }
    if (found.length === 0) {
      const text = (query && noResult(input.value)) || (query ? "Nichts gefunden. Bitte anders schreiben oder weniger tippen." : "Noch keine Einträge vorhanden.");
      content = [el("p", { class: "picker-note" }, text)];
      status.textContent = text;
    } else {
      status.textContent = query ? `${found.length} Treffer` : "";
      if (found.length > options.length) {
        content.push(el("p", { class: "picker-note" }, `${found.length - options.length} weitere – bitte weitertippen.`));
      }
    }
    list.replaceChildren(...content);
    list.scrollTop = 0;
    list.hidden = false;
    input.setAttribute("aria-expanded", "true");
    showHint();
    if (query && options.length) {
      setActive(0); // Enter nimmt den ersten Treffer
    }
  }

  // --- Bedienen ---

  input.addEventListener("focus", () => input.select());
  input.addEventListener("click", () => list.hidden && open());
  input.addEventListener("input", () => {
    typed = true;
    // Wer am Text ändert, hat noch nichts Neues gewählt – so wird nie auf das alte gebucht.
    value = null;
    fallback = null;
    input.title = "";
    open();
    // Auch ohne vorherige Auswahl melden: Ob Text ohne Auswahl im Feld steht, sperrt den Knopf.
    onChange(null);
  });
  input.addEventListener("keydown", (event) => {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      if (list.hidden) {
        open();
      }
      if (options.length) {
        const step = event.key === "ArrowDown" ? 1 : -1;
        const start = active === -1 && step === -1 ? 0 : active;
        setActive((start + step + options.length) % options.length);
      }
    } else if (event.key === "Enter" && !list.hidden) {
      event.preventDefault(); // wählt nur aus, das Formular wird nicht abgeschickt
      if (options[active]) {
        choose(options[active].item.id);
      }
    } else if (event.key === "Escape" && !list.hidden) {
      event.preventDefault(); // schließt nur die Liste, nicht das Fenster darum
      event.stopPropagation();
      close();
    }
  });
  // Ein Klick in die Liste nimmt dem Feld nicht den Fokus – sonst ginge sie vorher zu.
  list.addEventListener("mousedown", (event) => event.preventDefault());
  input.addEventListener("blur", close);
  clearButton.addEventListener("click", () => {
    value = null;
    fallback = null;
    showValue();
    close();
    onChange(null);
    input.focus();
  });

  return {
    box,
    input,
    get value() {
      return value;
    },
    get incomplete() {
      return incomplete();
    },
    // Der Text des gewählten Eintrags, z. B. für eine Meldung.
    get text() {
      return value === null ? "" : input.value;
    },
    // Setzt die Auswahl ohne onChange. name: Anzeige, falls es den Eintrag nicht (mehr) gibt.
    setValue(newValue, name = null) {
      value = newValue ?? null;
      fallback = name;
      showValue();
    },
    setItems(newItems, recentIds = []) {
      items = newItems.map((item) => ({
        ...item,
        numbers: (item.numbers ?? [item.id]).map(String),
        haystack: searchText(`${item.title} ${item.detail ?? ""} ${item.search ?? ""}`),
      }));
      recent = recentIds;
      if (value !== null) {
        showValue();
      }
      if (!list.hidden) {
        open();
      }
    },
  };
}
