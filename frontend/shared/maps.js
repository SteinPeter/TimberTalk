// Adressen als Link zu Google Maps: Ein Klick öffnet die Route vom aktuellen Standort (am PC im
// Büro also vom Betrieb, auf dem Handy von dort, wo man gerade ist) zur Adresse – mit Fahrzeit.
// Auf dem Handy öffnet sich meist gleich die Maps-App.
// Erst mit dem Klick geht die Adresse an Google; vorher verlässt nichts den Betrieb.
// Die Adresse kommt als Text in den Link (el() benutzt textContent), nie als HTML.

import { el } from "./dom.js";

// Die Adresse von Google Maps für eine Route zu `address`. Ohne Startpunkt nimmt Google den
// aktuellen Standort.
export function routeUrl(address) {
  return `https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(address)}`;
}

// Ein Link mit kleiner Stecknadel vor der Adresse. Öffnet in einem neuen Fenster.
// text: was sichtbar dasteht (Voreinstellung: die Adresse selbst).
// Der Vorlesename beginnt mit genau dem sichtbaren Text – so findet auch die Sprachsteuerung
// („Klicke Route in Google Maps“) den Link; danach kommt, was man sonst nicht sieht.
export function addressLink(address, text = address) {
  const extra = text === address ? "Route in Google Maps" : `nach ${address}`;
  return el(
    "a",
    {
      href: routeUrl(address),
      target: "_blank",
      rel: "noopener noreferrer",
      class: "address-link",
      "aria-label": `${text} – ${extra} (öffnet ein neues Fenster)`,
      title: "Route in Google Maps",
    },
    pinIcon(),
    text,
  );
}

// Die Stecknadel: Linien wie die anderen Symbole, Farbe vom Link.
function pinIcon() {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("class", "address-pin");
  const path = document.createElementNS(ns, "path");
  path.setAttribute("d", "M12 21s-6.5-6-6.5-11a6.5 6.5 0 0 1 13 0c0 5-6.5 11-6.5 11Z");
  const dot = document.createElementNS(ns, "circle");
  dot.setAttribute("cx", "12");
  dot.setAttribute("cy", "10");
  dot.setAttribute("r", "2.2");
  svg.append(path, dot);
  return svg;
}
