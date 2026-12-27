// Der Assistent (Feature F17): Sprachknopf und Chat über allen Reitern. app.js ruft nach der
// Anmeldung mountAgent() auf.
// - Handy: großer Sprachknopf unten in der Mitte. Antippen (und zum Beenden noch einmal) oder
//   gedrückt halten. Nach der Aufnahme öffnet sich der Chat mit dem erkannten Text zum Prüfen.
// - PC: Chat als Seitenleiste rechts, geöffnet mit dem Knopf in der Leiste oder ⌘K / Strg+K.
//   Tippen ist der Normalfall, Enter sendet; das Mikrofon ist ein kleiner Knopf daneben.
//
// Hier wird nichts gerechnet und nichts verstanden: Alles geht an /api/agent (S-17), und gebucht
// wird erst, wenn jemand auf einer Karte „Bestätigen“ drückt. Das Gespräch liegt beim Konto auf
// dem Server, deshalb lädt der Chat es bei jedem Öffnen neu.

import { getJson, sendJson } from "../api.js";
import { el } from "../dom.js";
import { currentAccount } from "../session.js";
import { messageRow } from "./messages.js";
import { createRecorder } from "./recorder.js";
import { setSpeech, speak, speechOn, watchVoices } from "./speech.js";
import { deleteRecording, loadRecording, saveRecording } from "./store.js";

// Wird nach einer bestätigten Karte ausgelöst – offene Reiter laden dann ihre Daten neu.
export const BOOKED_EVENT = "timbertalk:agent-booked";
// Wird nach dem Umbenennen in den Einstellungen ausgelöst.
export const RENAMED_EVENT = "timbertalk:agent-renamed";

const HOLD_MS = 400; // länger gedrückt heißt „halten“, kürzer „antippen“
const TIMEOUT_MS = 30_000; // danach eine Meldung statt endlosem Laden
const PHONE = window.matchMedia("(max-width: 40rem)");
const IS_MAC = /Mac|iPhone|iPad/.test(navigator.platform);

const ICONS = {
  mic: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v3"/>',
  stop: '<rect x="7" y="7" width="10" height="10" rx="1.5" fill="currentColor"/>',
  chat: '<path d="M4 5h16v11H10l-4 4v-4H4zM8 9h8M8 12h5"/>',
  close: '<path d="M6 6l12 12M18 6 6 18"/>',
  speaker: '<path d="M4 10v4h3l5 4V6L7 10zM15.5 9a4 4 0 0 1 0 6M18 6.5a8 8 0 0 1 0 11"/>',
  fresh: '<path d="M12 5v14M5 12h14"/>',
};

function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("class", "agent-icon");
  svg.innerHTML = ICONS[name]; // fester Text aus dieser Datei
  return svg;
}

function iconButton(name, label, onclick) {
  return el("button", { type: "button", class: "agent-icon-button", title: label, "aria-label": label, onclick }, icon(name));
}

// Schickt etwas an die API, wartet aber höchstens TIMEOUT_MS.
function post(path, body) {
  let timer;
  const tooLong = new Promise((_, reject) => {
    timer = setTimeout(() => reject(new Error("Der Server antwortet nicht. Ist die Verbindung schlecht?")), TIMEOUT_MS);
  });
  return Promise.race([sendJson("POST", `/api/agent/${path}`, body), tooLong]).finally(() => clearTimeout(timer));
}

function toBase64(blob) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result.slice(reader.result.indexOf(",") + 1));
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(blob);
  });
}

export function mountAgent() {
  const accountId = currentAccount().id;
  // idle | starting | listening | transcribing | answering
  let phase = "idle";
  let conversationId = null;
  let isNew = false; // „Neues Gespräch“ gewählt, aber noch nichts gesagt
  let messages = [];
  let intro = { begruessung: "", beispiele: [] };

  // --- Aufbau ---------------------------------------------------------------------

  const title = el("h2", { class: "agent-title", tabindex: "-1" }, "Assistent");
  const speakButton = iconButton("speaker", "Antworten vorlesen", () => {
    setSpeech(!speechOn());
    speakButton.setAttribute("aria-pressed", String(speechOn()));
  });
  speakButton.setAttribute("aria-pressed", String(speechOn()));
  watchVoices((available) => (speakButton.hidden = !available));

  const notice = el("p", { class: "agent-notice", hidden: true });
  const list = el("ol", { class: "agent-list" });
  const log = el("div", { class: "agent-log", tabindex: "0", role: "region", "aria-label": "Gespräch" }, list);
  // Neue Antworten für Bildschirmleser – der ganze Verlauf würde sonst jedes Mal vorgelesen.
  const announcer = el("p", { class: "agent-hidden", "aria-live": "polite" });
  // Was gerade passiert. Auf dem Handy steht es bei geschlossenem Chat über dem Sprachknopf.
  const status = el("div", { class: "agent-status", role: "status", hidden: true });

  const input = el("textarea", {
    class: "agent-input",
    rows: "1",
    maxlength: "2000",
    placeholder: "Nachricht",
    "aria-label": "Nachricht",
    enterkeyhint: "send",
  });
  const smallMic = micButton("agent-mic-small");
  const sendButton = el("button", { type: "submit", class: "button", disabled: true }, "Senden");
  const composer = el("form", { class: "agent-composer" }, input, smallMic, sendButton);

  const panel = el(
    "aside",
    { class: "agent-panel", id: "agent-panel", "aria-label": "Assistent", hidden: true },
    el(
      "header",
      { class: "agent-head" },
      title,
      speakButton,
      iconButton("fresh", "Neues Gespräch", startNew),
      iconButton("close", "Chat schließen", close),
    ),
    notice,
    log,
    announcer,
    status,
    composer,
  );

  const bigMic = micButton("agent-mic-big");
  const micBox = el("div", { class: "agent-mic-box" }, bigMic);

  const openButton = iconButton("chat", "", toggle);
  openButton.title = `Assistent (${IS_MAC ? "⌘K" : "Strg+K"})`;
  openButton.setAttribute("aria-label", "Assistent");
  openButton.setAttribute("aria-controls", "agent-panel");
  openButton.setAttribute("aria-expanded", "false");

  document.querySelector(".account").prepend(openButton);
  document.body.append(panel, micBox);
  document.documentElement.classList.add("agent-on"); // Platz für den Sprachknopf (style.css)
  placeStatus();

  const recorder = createRecorder({
    onLevel: (level) => document.documentElement.style.setProperty("--agent-level", level.toFixed(2)),
    onLimit: finishRecording,
  });

  // --- Öffnen und schließen -------------------------------------------------------

  async function open({ focus = true } = {}) {
    if (panel.hidden) {
      panel.hidden = false;
      document.documentElement.classList.add("agent-open");
      openButton.setAttribute("aria-expanded", "true");
      placeStatus();
      blockPage();
      if (focus) {
        // Auf dem Handy nicht ins Textfeld springen – sonst schiebt sich gleich die Tastatur hoch.
        (PHONE.matches ? title : input).focus();
      }
      await refresh();
    }
  }

  function close() {
    if (phase === "listening") {
      // ✕ während der Aufnahme heißt „doch nicht“: verwerfen, nichts abschicken.
      setPhase("idle");
      showStatus("");
      recorder.stop();
    } else if (phase === "idle" && !status.querySelector("button")) {
      showStatus(""); // Hinweise gehören zum Chat; nur eine wartende Aufnahme bleibt sichtbar
    }
    panel.hidden = true;
    document.documentElement.classList.remove("agent-open");
    openButton.setAttribute("aria-expanded", "false");
    placeStatus();
    blockPage();
    openButton.focus();
  }

  function toggle() {
    if (panel.hidden) {
      open();
    } else {
      close();
    }
  }

  // Auf dem Handy verdeckt der Chat die Seite – dann ist sie auch für die Tastatur nicht da.
  function blockPage() {
    document.querySelector("main").inert = PHONE.matches && !panel.hidden;
  }
  PHONE.addEventListener("change", blockPage);

  function placeStatus() {
    if (panel.hidden) {
      micBox.prepend(status);
    } else {
      composer.before(status);
    }
  }

  document.addEventListener("keydown", (event) => {
    if ((event.metaKey || event.ctrlKey) && !event.shiftKey && !event.altKey && event.key.toLowerCase() === "k") {
      // Über einem offenen Fenster (<dialog>) wäre der Chat nicht zu sehen.
      if (!document.querySelector("dialog[open]")) {
        event.preventDefault();
        toggle();
      }
    } else if (event.key === "Escape" && !event.defaultPrevented && panel.contains(document.activeElement)) {
      close();
    }
  });

  // Handy: Der Chat endet über der Bildschirmtastatur statt dahinter.
  window.visualViewport?.addEventListener("resize", () => {
    const covered = Math.max(0, window.innerHeight - window.visualViewport.height);
    document.documentElement.style.setProperty("--agent-keyboard", `${covered}px`);
  });

  // --- Verlauf --------------------------------------------------------------------

  async function refresh() {
    try {
      const state = await getJson("/api/agent");
      if (phase === "answering") {
        return; // Eine neuere Antwort ist unterwegs.
      }
      title.textContent = state.name;
      notice.textContent = state.hinweis ?? "";
      notice.hidden = !state.hinweis;
      intro = state;
      if (!isNew) {
        conversationId = state.gespraech_id;
        messages = state.nachrichten;
      }
      showMessages();
    } catch (error) {
      showStatus(error.message, { isError: true });
    }
  }

  function showMessages() {
    const rows = [el("li", { class: "agent-row agent-row-assistant" }, el("p", { class: "agent-bubble" }, intro.begruessung))];
    if (messages.length === 0) {
      rows[0].append(
        el(
          "div",
          { class: "agent-chips", role: "group", "aria-label": "Beispiele" },
          ...intro.beispiele.map((text) =>
            el("button", { type: "button", class: "agent-chip", onclick: () => send(text) }, text),
          ),
        ),
      );
    }
    rows.push(
      ...messages.map((message, index) =>
        messageRow(message, { isLast: index === messages.length - 1, onAnswer: send, onDecide: decide }),
      ),
    );
    list.replaceChildren(...rows);
    log.scrollTop = log.scrollHeight;
  }

  function startNew() {
    if (phase !== "idle") {
      return;
    }
    // Ohne gespraech_id beginnt der Server mit der nächsten Nachricht ein neues Gespräch.
    isNew = true;
    conversationId = null;
    messages = [];
    showStatus("");
    showMessages();
    (PHONE.matches ? title : input).focus();
  }

  // --- Senden und bestätigen ------------------------------------------------------

  async function send(text) {
    if (phase !== "idle" || !text.trim()) {
      return;
    }
    const before = messages;
    messages = [...messages, { von_mir: true, text: text.trim(), optionen: [], karte: null }];
    showMessages();
    setPhase("answering");
    showStatus("Antwortet …");
    try {
      const answer = await post("message", {
        modul: "A",
        text: text.trim(),
        gespraech_id: conversationId,
        kontext: { seite: window.location.hash.slice(1) || "start" },
      });
      const { art, text: reply, entwurf_id, optionen, aenderungen } = answer.antwort;
      conversationId = answer.gespraech_id;
      isNew = false;
      messages = [
        ...messages,
        { id: entwurf_id, von_mir: false, text: reply, art, optionen, aenderungen, karte: entwurf_id ? "offen" : null },
      ];
      input.value = "";
      showStatus("");
      announce(reply);
    } catch (error) {
      messages = before;
      input.value = text; // nichts geht verloren – noch einmal senden genügt
      showStatus(`Nicht gesendet: ${error.message}`, { isError: true });
    }
    setPhase("idle");
    showMessages();
    focusAfterAction();
  }

  async function decide(cardId, aktion) {
    let result = null;
    let problem = "";
    try {
      result = await post("confirm", { entwurf_id: cardId, aktion, gespraech_id: conversationId });
      problem = result.status === "fehler" ? result.text : "";
    } catch (error) {
      problem = error.message;
    }
    showStatus(problem && `Das hat nicht geklappt: ${problem}`, { isError: true });
    if (result?.status === "ausgefuehrt") {
      window.dispatchEvent(new Event(BOOKED_EVENT));
    }
    await refresh(); // zeigt, was wirklich gilt – auch, wenn am anderen Gerät entschieden wurde
    if (result && !problem) {
      announce(result.text);
    }
    focusAfterAction();
  }

  function announce(text) {
    announcer.textContent = text;
    speak(text);
  }

  // Der gedrückte Knopf ist nach der Antwort weg. Ohne das hier stünde die Tastatur im Nichts.
  function focusAfterAction() {
    if (!panel.hidden) {
      (PHONE.matches ? log : input).focus();
    }
  }

  composer.addEventListener("submit", (event) => {
    event.preventDefault();
    send(input.value);
  });
  input.addEventListener("input", updateButtons);
  input.addEventListener("keydown", (event) => {
    // Enter sendet, Umschalt+Enter macht eine neue Zeile. isComposing: Eingabe von Akzenten.
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      send(input.value);
    }
  });

  // --- Aufnehmen ------------------------------------------------------------------

  let pressedAt = 0;
  let holding = false;
  let releasedEarly = false; // losgelassen, bevor das Mikrofon bereit war

  function micButton(className) {
    const button = el("button", { type: "button", class: `agent-mic ${className}` });
    let lastPointer = 0; // wann zuletzt Maus oder Finger am Knopf war
    button.addEventListener("pointerdown", (event) => {
      if (event.button !== 0) {
        return;
      }
      lastPointer = Date.now();
      if (phase === "listening") {
        finishRecording();
      } else if (phase === "idle") {
        pressedAt = Date.now();
        holding = true;
        releasedEarly = false;
        button.setPointerCapture(event.pointerId); // Loslassen zählt auch neben dem Knopf
        startRecording();
      }
    });
    for (const type of ["pointerup", "pointercancel"]) {
      button.addEventListener(type, () => {
        lastPointer = Date.now();
        if (holding && Date.now() - pressedAt > HOLD_MS) {
          if (phase === "listening") {
            finishRecording();
          } else {
            releasedEarly = true;
          }
        }
        holding = false;
      });
    }
    // Tastatur und Bildschirmleser lösen nur „click“ aus: einmal starten, einmal beenden. Nach Maus
    // oder Finger kommt „click“ zusätzlich – das ist oben schon erledigt.
    button.addEventListener("click", () => {
      if (Date.now() - lastPointer < 500) {
        return;
      }
      if (phase === "listening") {
        finishRecording();
      } else if (phase === "idle") {
        releasedEarly = false;
        startRecording();
      }
    });
    button.addEventListener("contextmenu", (event) => event.preventDefault()); // langes Drücken
    return button;
  }

  async function startRecording() {
    setPhase("starting");
    window.speechSynthesis?.cancel(); // sonst nimmt das Mikrofon die Vorlesestimme auf
    try {
      await recorder.start();
    } catch (error) {
      setPhase("idle");
      await open();
      showStatus(error.message, { isError: true });
      return;
    }
    setPhase("listening");
    if (releasedEarly) {
      await recorder.stop();
      setPhase("idle");
      showStatus("Das Mikrofon war noch nicht bereit. Bitte noch einmal.");
      return;
    }
    showStatus("Hört zu … Zum Beenden loslassen oder antippen.");
  }

  async function finishRecording() {
    if (phase !== "listening") {
      return;
    }
    setPhase("transcribing");
    const recording = await recorder.stop();
    await saveRecording(accountId, recording);
    await transcribe(recording);
  }

  // Lässt die Aufnahme in Text umwandeln. Der Text kommt ins Feld – gesendet wird er erst, wenn
  // die Person ihn geprüft hat.
  async function transcribe(recording) {
    setPhase("transcribing");
    showStatus("Wird in Text umgewandelt …");
    try {
      const result = await post("transcribe", { audio: await toBase64(recording) });
      await deleteRecording(accountId);
      input.value = [input.value.trim(), result.text].filter(Boolean).join(" ").slice(0, input.maxLength);
      setPhase("idle");
      await open({ focus: false });
      showStatus(result.hinweis ?? "Stimmt der Text? Dann senden.");
      (PHONE.matches ? sendButton : input).focus();
    } catch (error) {
      setPhase("idle");
      await open({ focus: false });
      offerRecording(recording, `${error.message} Die Aufnahme ist auf diesem Gerät gespeichert.`, true);
    }
  }

  function offerRecording(recording, text, isError = false) {
    showStatus(text, {
      isError,
      actions: [
        ["Erneut versuchen", () => transcribe(recording)],
        [
          "Aufnahme löschen",
          async () => {
            await deleteRecording(accountId);
            showStatus("");
          },
        ],
      ],
    });
  }

  // Wer die Seite verlässt oder das Handy sperrt, wird nicht weiter aufgenommen.
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) {
      finishRecording();
    } else if (!panel.hidden && phase === "idle") {
      refresh(); // vielleicht ging das Gespräch inzwischen am anderen Gerät weiter
    }
  });
  window.addEventListener(RENAMED_EVENT, () => {
    if (!panel.hidden) {
      refresh();
    }
  });

  // --- Anzeige --------------------------------------------------------------------

  function setPhase(next) {
    phase = next;
    const listening = phase === "listening";
    for (const button of [bigMic, smallMic]) {
      button.dataset.phase = phase;
      button.replaceChildren(icon(listening ? "stop" : "mic"));
      const label = listening ? "Aufnahme beenden" : "Sprechen";
      button.setAttribute("aria-label", label);
      button.title = label;
      // Nicht `disabled`: Der Knopf verlöre sonst mitten im Drücken das Loslassen.
      button.setAttribute("aria-disabled", String(!["idle", "listening"].includes(phase)));
    }
    updateButtons();
  }

  function updateButtons() {
    sendButton.disabled = phase !== "idle" || !input.value.trim();
  }

  function showStatus(text, { isError = false, actions = [] } = {}) {
    status.hidden = !text;
    status.dataset.kind = isError ? "error" : "info";
    status.replaceChildren(
      el("span", {}, text),
      ...actions.map(([label, onclick]) => el("button", { type: "button", class: "button-quiet", onclick }, label)),
    );
  }

  setPhase("idle");
  loadRecording(accountId).then((recording) => {
    if (recording && phase === "idle") {
      offerRecording(recording, "Eine Aufnahme wurde noch nicht gesendet.");
    }
  });
}
