// Zahlen und Daten für die Oberfläche von „Material, Fahrten und Preise“ (F5) aufbereiten.
// Sie werden vom Reiter „Buchungen“ und vom Reiter „Einstellungen“ benutzt.
// Formulare bauen und Daten senden läuft wie in allen Reitern über shared/dom.js und shared/api.js.
// Zum Anzeigen werden Zahlen mit Intl formatiert; gerechnet wird im Backend mit Decimal.

const euro = new Intl.NumberFormat("de-DE", { style: "currency", currency: "EUR" });
const number = new Intl.NumberFormat("de-DE", { maximumFractionDigits: 4 });

export const formatEuro = (value) => euro.format(Number(value));
export const formatNumber = (value) => number.format(Number(value));
export const formatDate = (iso) => iso.split("-").reverse().join(".");

// Das heutige Datum als JJJJ-MM-TT, wie es ein Datumsfeld und die API erwarten.
export const today = () => new Date().toLocaleDateString("sv-SE");

// Macht aus „2,5“ oder „2.5“ den Dezimal-Text „2.5“. Ist es keine Zahl, kommt null zurück.
export function toDecimalText(input) {
  const text = input.trim().replace(",", ".");
  return /^\d+(\.\d+)?$/.test(text) ? text : null;
}
