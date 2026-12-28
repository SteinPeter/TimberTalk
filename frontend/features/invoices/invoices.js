// Reiter F9: Vorschau, Festschreibung und Ausgabe einer Rechnung.
import { getJson, sendJson } from "../../shared/api.js";
import { el, field, messageBox } from "../../shared/dom.js";

export const id = "invoices";
export const title = "Rechnungen";

const euro = (value) => `${Number(value || 0).toLocaleString("de-DE", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} €`;

export async function render(panel) {
  const projectId = el("input", { type: "number", min: "1", required: "" });
  const advance = el("input", { type: "text", inputmode: "decimal", value: "0" });
  const reverseCharge = el("input", { type: "checkbox" });
  const summarize = el("select", {}, el("option", { value: "" }, "Positionen einzeln"), el("option", { value: "Material" }, "Material zusammenfassen"), el("option", { value: "Arbeit" }, "Arbeit zusammenfassen"));
  const message = messageBox();
  const output = el("div", { class: "invoice-preview" });
  let current = null;

  const form = el("form", { class: "materials-form" }, el("h2", {}, "Rechnung aus Projektbuchungen"), field("Projekt-ID", projectId, "Nur bestätigte Stunden, Materialien und Fahrten werden übernommen."), field("Abschlag netto", advance), field("Positionen", summarize), el("label", { class: "form-field" }, el("span", {}, "§ 13b UStG"), reverseCharge), el("div", { class: "materials-actions" }, el("button", { type: "submit", class: "materials-button" }, "Vorschau berechnen")), message);
  const actionBar = el("div", { class: "materials-actions", hidden: true });
  const releaseButton = el("button", { type: "button", class: "materials-button" }, "Festschreiben (OK)");
  const pdfButton = el("button", { type: "button", class: "materials-button-quiet" }, "PDF öffnen");
  const xmlButton = el("button", { type: "button", class: "materials-button-quiet" }, "XRechnung öffnen");
  actionBar.append(releaseButton, pdfButton, xmlButton);
  panel.replaceChildren(el("h1", {}, "Rechnungen"), el("p", { class: "hint" }, "Entwurf prüfen, ausdrücklich freigeben, danach nur noch stornieren."), form, actionBar, output);

  function show(invoice) {
    current = invoice;
    actionBar.hidden = !invoice?.id;
    output.replaceChildren(
      el("h2", {}, invoice.status === "issued" ? `Rechnung ${invoice.number}` : "Vorschau"),
      el("p", {}, `Projekt ${invoice.project_id} · ${invoice.customer_name}`),
      ...invoice.lines.map((line) => el("p", {}, `${line.group_name}: ${line.description} — ${line.quantity} ${line.unit} · ${euro(line.net_amount)}`)),
      el("hr"),
      el("p", {}, `Arbeitslohn: ${euro(invoice.labor_net)} · Netto: ${euro(invoice.total_net)} · Zahlbetrag: ${euro(invoice.amount_due ?? invoice.total_gross)}`),
    );
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    message.clear();
    try {
      const groups = summarize.value ? [summarize.value] : [];
      const invoice = await sendJson("POST", "/api/invoices", { project_id: Number(projectId.value), advance_net: advance.value.replace(",", ".") || 0, reverse_charge: reverseCharge.checked, summarize_groups: groups });
      show(invoice);
      message.show("Entwurf erstellt. Bitte Positionen und Summen prüfen.");
    } catch (error) {
      message.show(error.message, true);
    }
  });

  releaseButton.addEventListener("click", async () => {
    if (!current?.id || !window.confirm("Rechnung wirklich festschreiben? Danach ist sie nicht mehr bearbeitbar.")) return;
    try {
      await sendJson("POST", `/api/invoices/${current.id}/release`, { confirm: true });
      current = await getJson(`/api/invoices/${current.id}`);
      show(current);
      message.show("Rechnung festgeschrieben.");
    } catch (error) { message.show(error.message, true); }
  });

  pdfButton.addEventListener("click", () => { if (current?.id) window.open(`/api/invoices/${current.id}/pdf`, "_blank", "noopener"); });
  xmlButton.addEventListener("click", () => { if (current?.id) window.open(`/api/invoices/${current.id}/xrechnung`, "_blank", "noopener"); });
}
