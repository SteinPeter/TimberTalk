// Der Abschnitt „Lokale KI“ im Reiter „Einstellungen“ (Feature F16): zeigt, was dieser Rechner
// kann, schlägt den passenden KI-Modus vor und lädt das lokale Modell.
// Nur mit dem Recht „setup.manage“. Eingetragen in settings/sections.js.

import { getJson, sendJson } from "../../../shared/api.js";
import { el, messageBox } from "../../../shared/dom.js";

export const id = "setup-ai";
export const title = "Lokale KI";
export const permission = "setup.manage";

const REFRESH_MS = 1000;
const number = (value) => value.toLocaleString("de-DE", { maximumFractionDigits: 0 });

// Der Rechner in einem Satz, z. B. „NVIDIA GeForce RTX 4090 mit 24 GB Grafikspeicher“.
function describe(hardware) {
  if (hardware.unified) {
    return `${hardware.gpu} mit ${number(hardware.memory_gb)} GB gemeinsamem Speicher`;
  }
  if (!hardware.gpu) {
    return `Keine passende Grafikkarte gefunden, ${number(hardware.memory_gb)} GB Arbeitsspeicher`;
  }
  return `${hardware.gpu} mit ${number(hardware.gpu_gb)} GB Grafikspeicher`;
}

export async function render(container) {
  let timer = null;

  const machine = el("dd", {});
  const suggestion = el("dd", {});
  const reason = el("p", { class: "form-hint" });
  const state = el("p", { class: "setup-state", role: "status" });
  const progress = el("progress", { max: "1", "aria-label": "Fortschritt beim Laden", hidden: true });
  const loadButton = el("button", { type: "button", class: "button", onclick: load }, "Modell laden");
  const cancelButton = el("button", { type: "button", class: "button-quiet", onclick: () => act("POST", "/api/setup/ai/cancel") }, "Abbrechen");
  const removeButton = el("button", { type: "button", class: "button-quiet", onclick: remove }, "Vom Rechner löschen");
  const message = messageBox();

  function show(info) {
    const local = info.hardware.suggestion === "lokal";
    const loading = info.state === "laedt";
    const ready = info.state === "bereit";
    machine.textContent = describe(info.hardware);
    suggestion.textContent = local ? "Lokales Modell auf diesem Rechner" : "Abo (KI im Internet)";
    reason.textContent = local
      ? "Sprache und Texte bleiben im Betrieb."
      : "Das lokale Modell braucht eine Grafikkarte mit 24 GB oder einen Mac mit Apple-Chip und 32 GB. Auf diesem Rechner wäre es zu langsam.";
    if (loading) {
      const percent = info.progress === null ? "" : `: ${number(info.progress * 100)} %`;
      state.textContent = `${info.step || "Wird vorbereitet"}${percent}. Sie können weiterarbeiten.`;
    } else if (ready) {
      state.textContent = `Das Modell ${info.model} ist geladen.`;
    } else {
      state.textContent = `Noch nicht geladen. Der Download ist etwa ${number(info.download_gb)} GB groß, frei sind ${number(info.hardware.disk_free_gb)} GB.`;
    }
    progress.hidden = !loading;
    if (info.progress === null) {
      progress.removeAttribute("value"); // Balken ohne festen Stand
    } else {
      progress.setAttribute("value", String(info.progress));
    }
    loadButton.hidden = loading || ready;
    // Auf einem zu schwachen Rechner ist Laden möglich, aber nicht der empfohlene Weg.
    loadButton.className = local ? "button" : "button-quiet";
    cancelButton.hidden = !loading;
    removeButton.hidden = loading || !info.own_program;
    if (info.problem && !loading) {
      message.show(info.problem, true);
    }
    window.clearTimeout(timer);
    if (loading) {
      timer = window.setTimeout(refresh, REFRESH_MS);
    }
  }

  async function refresh() {
    try {
      show(await getJson("/api/setup/ai"));
    } catch (error) {
      message.show(error.message, true);
    }
  }

  async function act(method, path) {
    message.clear();
    try {
      show(await sendJson(method, path));
    } catch (error) {
      message.show(error.message, true);
    }
  }

  function load() {
    act("POST", "/api/setup/ai");
  }

  function remove() {
    if (window.confirm("Die lokale KI von diesem Rechner löschen?\n\nZum erneuten Benutzen muss sie wieder geladen werden.")) {
      act("DELETE", "/api/setup/ai");
    }
  }

  container.append(
    el(
      "div",
      { class: "form" },
      el(
        "dl",
        { class: "setup-facts" },
        el("dt", {}, "Dieser Rechner"),
        machine,
        el("dt", {}, "Vorschlag"),
        suggestion,
      ),
      reason,
      el("h2", {}, "Lokales Modell"),
      state,
      progress,
      message,
      el("div", { class: "form-actions" }, loadButton, cancelButton, removeButton),
    ),
  );
  show(await getJson("/api/setup/ai"));
}
