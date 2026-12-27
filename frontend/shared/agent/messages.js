// Eine Zeile im Chat (F17): Sprechblase, Rückfrage mit Antwort-Knöpfen oder Aktionskarte.
// Alles aus der API kommt über el() als Text in die Seite, nie als HTML.

import { el } from "../dom.js";

const CARD_STATE = { ausgefuehrt: "✓ Bestätigt", verworfen: "✕ Verworfen" };

// message: Form wie in GET /api/agent. isLast: Nur auf die letzte Frage kann man noch antworten.
export function messageRow(message, { isLast, onAnswer, onDecide }) {
  const row = el(
    "li",
    { class: `agent-row ${message.von_mir ? "agent-row-me" : "agent-row-assistant"}` },
    // Wer spricht, ist sonst nur an Seite und Farbe zu erkennen.
    el("span", { class: "agent-hidden" }, message.von_mir ? "Sie: " : "Assistent: "),
  );
  if (message.karte) {
    row.append(card(message, onDecide));
    return row;
  }
  row.append(el("p", { class: "agent-bubble" }, message.text));
  if (isLast && message.optionen.length > 0) {
    row.append(
      el(
        "div",
        { class: "agent-chips", role: "group", "aria-label": "Antworten" },
        ...message.optionen.map((option) =>
          el("button", { type: "button", class: "agent-chip", onclick: () => onAnswer(option) }, option),
        ),
      ),
    );
  }
  return row;
}

// Was gebucht würde, als Tabelle, mit „Bestätigen“ und „Verwerfen“. Entschiedene Karten
// zeigen statt der Knöpfe, was daraus wurde.
function card(message, onDecide) {
  const rows = message.aenderungen.flatMap(({ feld, alt, neu }) => [
    el("dt", {}, feld),
    el("dd", {}, alt ? `${alt} → ${neu ?? "–"}` : (neu ?? "–")),
  ]);
  const box = el(
    "div",
    { class: "agent-card", role: "group", "aria-label": "Vorschlag" },
    el("p", { class: "agent-card-title" }, message.text),
    el("dl", {}, ...rows),
  );
  if (message.karte !== "offen") {
    box.append(el("p", { class: "agent-card-state" }, CARD_STATE[message.karte]));
    return box;
  }
  const decide = (aktion) => () => {
    for (const button of box.querySelectorAll("button")) {
      button.disabled = true;
    }
    onDecide(message.id, aktion);
  };
  box.append(
    el(
      "div",
      { class: "agent-card-actions" },
      el("button", { type: "button", class: "button-quiet", onclick: decide("verwerfen") }, "Verwerfen"),
      el("button", { type: "button", class: "button", onclick: decide("bestaetigen") }, "Bestätigen"),
    ),
  );
  return box;
}
