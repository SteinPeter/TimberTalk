// Der Abschnitt „Handy verbinden“ im Reiter „Einstellungen“ (Feature F16): den Zugang für Handys
// einschalten, ein Handy mit QR-Code einrichten und wieder entfernen. Der Zugang läuft über ein
// VPN (WireGuard). Nur mit dem Recht „setup.manage“. Eingetragen in settings/sections.js.

import { getJson, sendJson } from "../../../shared/api.js";
import { el, field, formatDateTime, messageBox } from "../../../shared/dom.js";

export const id = "setup-phones";
export const title = "Handy verbinden";
export const permission = "setup.manage";

export async function render(container) {
  let info;

  // --- Zugang ein- und ausschalten ---
  const problem = el("p", { class: "setup-problem", role: "status", hidden: true });
  const enabled = el("input", { type: "checkbox" });
  const host = el("input", {
    type: "text",
    maxlength: "253",
    placeholder: "z. B. zimmerei.dyndns.org",
    autocapitalize: "none",
    autocomplete: "off",
    spellcheck: "false",
  });
  const port = el("input", { type: "number", min: "1024", max: "65535", step: "1", inputmode: "numeric" });
  const saveButton = el("button", { type: "submit", class: "button" }, "Speichern");
  const settingsMessage = messageBox();
  const routerHint = el("p", { class: "form-hint" });
  const settingsForm = el(
    "form",
    { class: "form", novalidate: "" },
    el("p", {}, "Handys erreichen TimberTalk über eine verschlüsselte Verbindung (VPN). Von außen ist sonst nichts offen."),
    problem,
    el("label", { class: "form-check" }, enabled, el("span", {}, "Zugang für Handys einschalten")),
    el(
      "div",
      { class: "form-row" },
      field("Adresse des Betriebs im Internet", host, "Leer lassen, wenn Handys TimberTalk nur im WLAN des Betriebs brauchen."),
      field("Port (UDP)", port),
    ),
    routerHint,
    settingsMessage,
    el("div", { class: "form-actions" }, saveButton),
  );

  // --- Handys ---
  const name = el("input", { type: "text", maxlength: "60", placeholder: "z. B. Handy Max", autocomplete: "off" });
  const addButton = el("button", { type: "submit", class: "button", disabled: true }, "Handy einrichten");
  const deviceMessage = messageBox();
  const list = el("ul", { class: "setup-devices" });
  const empty = el("p", { class: "empty" }, "Noch kein Handy eingerichtet.");
  const deviceForm = el(
    "form",
    { class: "form", novalidate: "" },
    el("h2", {}, "Handys"),
    list,
    empty,
    field("Name des neuen Handys", name),
    deviceMessage,
    el("div", { class: "form-actions" }, addButton),
  );

  // --- QR-Codes ---
  const dialogTitle = el("h2", { id: "setup-qr-title", tabindex: "-1", autofocus: "" });
  const codes = el("div", { class: "setup-codes" });
  const address = el("strong", {});
  const dialog = el(
    "dialog",
    { class: "accounts-dialog setup-dialog", "aria-labelledby": "setup-qr-title" },
    el(
      "form",
      { class: "form accounts-form", method: "dialog" },
      dialogTitle,
      el(
        "ol",
        { class: "setup-steps" },
        el("li", {}, "Am Handy die kostenlose App „WireGuard“ installieren."),
        el("li", {}, "In der App auf „+“ tippen, den QR-Code scannen und als Namen eintragen, was darunter steht. Gibt es zwei Codes, beide nacheinander."),
        el("li", {}, "Die passende Verbindung in der App einschalten und im Browser ", address, " öffnen."),
      ),
      codes,
      el(
        "p",
        { class: "form-hint" },
        "Der Code ist der Schlüssel dieses Handys und nur jetzt zu sehen. Bitte nicht fotografieren oder verschicken.",
      ),
      el("div", { class: "form-actions" }, el("button", { type: "submit", class: "button" }, "Fertig")),
    ),
  );
  // Nach dem Schließen steht der Schlüssel auch nicht mehr in der Seite.
  dialog.addEventListener("close", () => codes.replaceChildren());

  function showCodes(created) {
    dialogTitle.textContent = `„${created.device.name}“ verbinden`;
    address.textContent = created.url;
    codes.replaceChildren(
      ...created.codes.map((code) =>
        el(
          "figure",
          {},
          el("img", { src: code.image, alt: `QR-Code „${code.label}“ für die WireGuard-App` }),
          el("figcaption", {}, el("strong", {}, code.label), el("span", { class: "form-hint" }, code.hint)),
        ),
      ),
    );
    dialog.showModal();
  }

  function showRouterHint() {
    routerHint.hidden = host.value.trim() === "";
    routerHint.textContent =
      `Im Router den UDP-Port ${port.value} an diesen Rechner` +
      `${info.lan_address ? ` (${info.lan_address})` : ""} weiterleiten. Mehr darf im Router nicht offen sein.`;
  }

  function show() {
    problem.hidden = info.problem === "";
    problem.textContent = info.problem;
    enabled.checked = info.enabled;
    host.value = info.public_host;
    port.value = String(info.port);
    showRouterHint();
    showDevices();
  }

  function showDevices() {
    deviceForm.hidden = !info.enabled;
    empty.hidden = info.devices.length > 0;
    list.replaceChildren(
      ...info.devices.map((device) =>
        el(
          "li",
          {},
          el("div", {}, el("strong", {}, device.name), el("small", {}, `Eingerichtet am ${formatDateTime(device.created_at)}`)),
          el(
            "button",
            { type: "button", class: "button-quiet", "aria-label": `Entfernen: ${device.name}`, onclick: () => remove(device) },
            "Entfernen",
          ),
        ),
      ),
    );
  }

  async function remove(device) {
    if (!window.confirm(`„${device.name}“ entfernen?\n\nDas Handy kommt dann sofort nicht mehr in TimberTalk. Zum erneuten Verbinden braucht es einen neuen QR-Code.`)) {
      return;
    }
    deviceMessage.clear();
    try {
      await sendJson("DELETE", `/api/setup/vpn/devices/${device.id}`);
      info = await getJson("/api/setup/vpn");
      show();
      deviceMessage.show(`„${device.name}“ hat keinen Zugang mehr.`);
    } catch (error) {
      deviceMessage.show(error.message, true);
    }
  }

  // --- Ereignisse ---
  host.addEventListener("input", showRouterHint);
  port.addEventListener("input", showRouterHint);
  name.addEventListener("input", () => {
    addButton.disabled = name.value.trim() === "";
  });

  settingsForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    settingsMessage.clear();
    const portNumber = Number(port.value);
    if (!Number.isInteger(portNumber) || portNumber < 1024 || portNumber > 65535) {
      settingsMessage.show("Der Port muss zwischen 1024 und 65535 liegen.", true);
      return;
    }
    saveButton.disabled = true;
    try {
      info = await sendJson("PUT", "/api/setup/vpn", { enabled: enabled.checked, public_host: host.value, port: portNumber });
      show();
      settingsMessage.show(info.enabled ? "Gespeichert. Der Zugang für Handys ist eingeschaltet." : "Gespeichert. Der Zugang für Handys ist ausgeschaltet.");
    } catch (error) {
      settingsMessage.show(error.message, true);
    } finally {
      saveButton.disabled = false;
    }
  });

  deviceForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (name.value.trim() === "") {
      return;
    }
    deviceMessage.clear();
    addButton.disabled = true;
    try {
      const created = await sendJson("POST", "/api/setup/vpn/devices", { name: name.value });
      name.value = "";
      showCodes(created);
      info = await getJson("/api/setup/vpn");
      show();
    } catch (error) {
      deviceMessage.show(error.message, true);
      addButton.disabled = false;
    }
  });

  info = await getJson("/api/setup/vpn");
  container.append(settingsForm, deviceForm, dialog);
  show();
}
