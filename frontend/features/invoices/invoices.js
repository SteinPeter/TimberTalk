// Reiter F9: Vorschau, Bearbeitung, Festschreibung und Ausgabe einer Rechnung.
import { getJson, sendJson } from "../../shared/api.js";
import { el, field, messageBox } from "../../shared/dom.js";

export const id = "invoices";
export const title = "Rechnungen";

const euro = (value) =>
  `${Number(value || 0).toLocaleString("de-DE", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })} €`;

export async function render(panel) {
  const projectId = el("input", { type: "number", min: "1", required: "" });
  const advance = el("input", { type: "text", inputmode: "decimal", value: "0" });
  const reverseCharge = el("input", { type: "checkbox" });
  const summarize = el(
    "select",
    {},
    el("option", { value: "" }, "Positionen einzeln"),
    el("option", { value: "Material" }, "Material zusammenfassen"),
    el("option", { value: "Arbeit" }, "Arbeit zusammenfassen"),
    el("option", { value: "Fahrten" }, "Fahrten zusammenfassen"),
  );
  const message = messageBox();
  const output = el("div", { class: "invoice-preview" });
  let preview = null;
  let draft = null;
  const hiddenLineIds = new Set();

  const previewButton = el("button", { type: "submit", class: "button" }, "Vorschau berechnen");
  const form = el(
    "form",
    { class: "form" },
    el("h2", {}, "Rechnung aus Projektbuchungen"),
    field("Projekt-ID", projectId, "Nur bestätigte Stunden, Materialien und Fahrten werden übernommen."),
    field("Abschlag netto", advance),
    field("Positionen gruppieren", summarize),
    el(
      "label",
      { class: "form-check" },
      reverseCharge,
      el("span", {}, "§ 13b UStG (Reverse Charge, ohne Umsatzsteuer)"),
    ),
    el("div", { class: "form-actions" }, previewButton),
    message,
  );

  const saveDraftButton = el("button", { type: "button", class: "button", hidden: true }, "Entwurf speichern");
  const releaseButton = el("button", { type: "button", class: "button", hidden: true }, "Festschreiben (OK)");
  const cancelButton = el("button", { type: "button", class: "button-quiet", hidden: true }, "Stornieren");
  const pdfButton = el("button", { type: "button", class: "button-quiet", hidden: true }, "PDF öffnen");
  const xmlButton = el("button", { type: "button", class: "button-quiet", hidden: true }, "XRechnung öffnen");
  const actionBar = el(
    "div",
    { class: "form-actions" },
    saveDraftButton,
    releaseButton,
    cancelButton,
    pdfButton,
    xmlButton,
  );

  panel.replaceChildren(
    el("h1", {}, "Rechnungen"),
    el("p", { class: "hint" }, "Vorschau prüfen, Entwurf speichern und erst danach ausdrücklich festschreiben."),
    form,
    actionBar,
    output,
  );

  function payload() {
    const project = Number(projectId.value);
    if (!Number.isInteger(project) || project < 1) {
      throw new Error("Bitte eine gültige Projekt-ID angeben.");
    }
    return {
      project_id: project,
      advance_net: advance.value.replace(",", ".") || 0,
      reverse_charge: reverseCharge.checked,
      hidden_line_ids: [...hiddenLineIds],
      summarize_groups: summarize.value ? [summarize.value] : [],
    };
  }

  function setActions() {
    const hasPreview = Boolean(preview);
    const isDraft = draft?.status === "draft" && draft.id;
    const isIssued = draft?.status === "issued" && draft.id;
    saveDraftButton.hidden = !hasPreview || Boolean(draft && draft.status !== "draft");
    releaseButton.hidden = !isDraft;
    cancelButton.hidden = !isIssued;
    pdfButton.hidden = !isIssued;
    xmlButton.hidden = !isIssued;
  }

  function lineTable(invoice, editable) {
    const rows = invoice.lines.map((line) => {
      const hideable = line.source_id !== null && line.source_id !== undefined;
      const checkbox = el("input", {
        type: "checkbox",
        checked: !hiddenLineIds.has(line.source_id),
        disabled: !editable || !hideable,
        "aria-label": `Position ${line.description} übernehmen`,
      });
      if (editable && hideable) {
        checkbox.addEventListener("change", () => {
          if (checkbox.checked) {
            hiddenLineIds.delete(line.source_id);
          } else {
            hiddenLineIds.add(line.source_id);
          }
        });
      }
      return el(
        "tr",
        {},
        el("td", {}, line.group_name),
        el("td", {}, line.description),
        el("td", {}, `${line.quantity} ${line.unit}`),
        el("td", {}, euro(line.net_amount)),
        el("td", {}, checkbox),
      );
    });
    return el(
      "table",
      { class: "table" },
      el(
        "thead",
        {},
        el(
          "tr",
          {},
          el("th", { scope: "col" }, "Gruppe"),
          el("th", { scope: "col" }, "Beschreibung"),
          el("th", { scope: "col" }, "Menge"),
          el("th", { scope: "col" }, "Netto"),
          el("th", { scope: "col" }, editable ? "Übernehmen" : ""),
        ),
      ),
      el("tbody", {}, ...rows),
    );
  }

  function show(invoice, { isPreview = false } = {}) {
    if (isPreview) {
      preview = invoice;
    } else {
      draft = invoice;
    }
    const current = isPreview ? preview : draft;
    output.replaceChildren(
      el(
        "h2",
        {},
        isPreview ? "Rechnungsvorschau" : current.status === "issued" ? `Rechnung ${current.number}` : "Rechnungsentwurf",
      ),
      el("p", {}, `Projekt ${current.project_id} · ${current.customer_name}`),
      isPreview
        ? el("p", { class: "hint" }, "Nicht übernommene Positionen werden erst bei der nächsten Vorschau neu berechnet.")
        : el("p", { class: "hint" }, current.status === "issued" ? "Festgeschrieben und nicht mehr bearbeitbar." : "Entwurf – noch nicht festgeschrieben."),
      lineTable(current, isPreview && !draft),
      el("hr"),
      el("p", {}, `Arbeitslohn: ${euro(current.labor_net)} · Netto: ${euro(current.total_net)} · USt: ${euro(current.vat_amount)} · Zahlbetrag: ${euro(current.amount_due ?? current.total_gross)}`),
    );
    setActions();
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    message.clear();
    try {
      const body = payload();
      if (!draft || draft.project_id !== body.project_id) {
        draft = null;
      }
      preview = await sendJson("POST", "/api/invoices/preview", body);
      show(preview, { isPreview: true });
      message.show("Vorschau berechnet. Positionen prüfen und anschließend den Entwurf speichern.");
    } catch (error) {
      message.show(error.message, true);
    }
  });

  saveDraftButton.addEventListener("click", async () => {
    message.clear();
    try {
      const body = payload();
      draft =
        draft?.status === "draft"
          ? await sendJson("PUT", `/api/invoices/${draft.id}`, body)
          : await sendJson("POST", "/api/invoices", body);
      show(draft);
      message.show("Entwurf gespeichert. Bitte vor der Freigabe nochmals prüfen.");
    } catch (error) {
      message.show(error.message, true);
    }
  });

  releaseButton.addEventListener("click", async () => {
    if (!draft?.id || !window.confirm("Rechnung wirklich festschreiben? Danach ist sie nicht mehr bearbeitbar.")) {
      return;
    }
    message.clear();
    try {
      await sendJson("POST", `/api/invoices/${draft.id}/release`, { confirm: true });
      draft = await getJson(`/api/invoices/${draft.id}`);
      show(draft);
      message.show("Rechnung festgeschrieben.");
    } catch (error) {
      message.show(error.message, true);
    }
  });

  cancelButton.addEventListener("click", async () => {
    if (!draft?.id) return;
    const reason = window.prompt("Warum wird die Rechnung storniert?");
    if (reason === null) return;
    message.clear();
    try {
      const result = await sendJson("POST", `/api/invoices/${draft.id}/cancel`, { reason, confirm: true });
      draft = await getJson(`/api/invoices/${draft.id}`);
      show(draft);
      message.show(`${result.message} Korrekturrechnung: ${result.correction_invoice_id}.`);
    } catch (error) {
      message.show(error.message, true);
    }
  });

  pdfButton.addEventListener("click", () => {
    if (draft?.id && draft.status === "issued") {
      window.open(`/api/invoices/${draft.id}/pdf`, "_blank", "noopener");
    }
  });
  xmlButton.addEventListener("click", () => {
    if (draft?.id && draft.status === "issued") {
      window.open(`/api/invoices/${draft.id}/xrechnung`, "_blank", "noopener");
    }
  });
}
