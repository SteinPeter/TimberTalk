// Die Piktogramme der Reiter in der Leiste links. In der kompakten Leiste stehen nur sie, in der
// ausgeklappten stehen sie vor dem Namen. Alle sind Linien im Stil der Glocke oben rechts
// (24 × 24, Strichfarbe = Textfarbe; Aussehen in style.css, Klasse tab-icon).
// Ein neuer Reiter ohne eigenes Piktogramm bekommt einen Punkt (FALLBACK) – er funktioniert also
// sofort; ein eigenes trägt man hier mit einer Zeile unter seiner id ein.

// Je Reiter eine Liste von SVG-Formen: [Name der Form, { Eigenschaften }].
const ICONS = {
  // Kalenderblatt mit zwei Ringen
  planning: [
    ["rect", { x: 3, y: 5, width: 18, height: 16, rx: 2 }],
    ["path", { d: "M3 10h18M8 3v4M16 3v4" }],
  ],
  // Klemmbrett mit Zeilen
  projects: [
    ["rect", { x: 5, y: 5, width: 14, height: 16, rx: 2 }],
    ["path", { d: "M9 3h6v4H9zM9 12h6M9 16h4" }],
  ],
  // Visitenkarte: Kunde mit Adresse
  customers: [
    ["rect", { x: 3, y: 5, width: 18, height: 14, rx: 2 }],
    ["circle", { cx: 9, cy: 10.5, r: 2.2 }],
    ["path", { d: "M5.5 16c.8-1.7 2-2.5 3.5-2.5s2.7.8 3.5 2.5M15 10h3M15 14h3" }],
  ],
  // Beleg mit gezacktem Rand: gebuchte Stunden, Material, Fahrten
  bookings: [["path", { d: "M6 3h12v18l-3-2-3 2-3-2-3 2zM9 8h6M9 12h6M9 16h3" }]],
  // Sanduhr: Zeitkonto
  timeaccount: [["path", { d: "M7 3h10M7 21h10M8 3v2c0 3 4 4.5 4 7s-4 4-4 7v2M16 3v2c0 3-4 4.5-4 7s4 4 4 7v2" }]],
  // Zwei Personen: Personal
  employees: [
    ["circle", { cx: 9, cy: 8, r: 3 }],
    ["path", { d: "M3 20c0-3.5 2.7-6 6-6s6 2.5 6 6M15.5 5.3a3 3 0 0 1 0 5.4M17 14.2c2.4.6 4 2.8 4 5.8" }],
  ],
  // Schieberegler: Einstellungen
  settings: [
    ["path", { d: "M4 7h9M17 7h3M4 17h3M11 17h9" }],
    ["circle", { cx: 15, cy: 7, r: 2 }],
    ["circle", { cx: 9, cy: 17, r: 2 }],
  ],
};

const FALLBACK = [["circle", { cx: 12, cy: 12, r: 3 }]];

export function tabIcon(id) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("class", "tab-icon");
  for (const [tag, attributes] of ICONS[id] ?? FALLBACK) {
    const shape = document.createElementNS(ns, tag);
    for (const [key, value] of Object.entries(attributes)) {
      shape.setAttribute(key, String(value));
    }
    svg.append(shape);
  }
  return svg;
}
