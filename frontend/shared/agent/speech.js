// Antworten vorlesen (F17, freiwillig): mit der Stimme, die das Gerät selbst mitbringt. Stimmen,
// die den Text erst an einen Dienst im Internet schicken, werden nicht benutzt.

const KEY = "timbertalk.agent.speak";

function localVoice() {
  return window.speechSynthesis?.getVoices().find((voice) => voice.localService && voice.lang.startsWith("de"));
}

// Ruft callback(true/false) auf, sobald feststeht, ob es eine passende Stimme gibt.
export function watchVoices(callback) {
  callback(Boolean(localVoice()));
  window.speechSynthesis?.addEventListener?.("voiceschanged", () => callback(Boolean(localVoice())));
}

export function speechOn() {
  try {
    return localStorage.getItem(KEY) === "1";
  } catch {
    return false;
  }
}

export function setSpeech(on) {
  try {
    localStorage.setItem(KEY, on ? "1" : "0");
  } catch {
    // Merken geht nicht – dann gilt es eben nicht.
  }
  if (!on) {
    window.speechSynthesis?.cancel();
  }
}

export function speak(text) {
  const voice = localVoice();
  if (!speechOn() || !voice) {
    return;
  }
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.voice = voice;
  utterance.lang = voice.lang;
  window.speechSynthesis.cancel();
  window.speechSynthesis.speak(utterance);
}
