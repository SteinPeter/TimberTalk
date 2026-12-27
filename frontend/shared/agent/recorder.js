// Die Aufnahme mit dem Mikrofon (F17). Aufgenommen wird nur zwischen start() und stop(): Erst
// start() fragt den Browser nach dem Mikrofon, stop() gibt es wieder frei. Es gibt kein
// Mithören und kein Aktivierungswort (LK-11).
//
// Das Mikrofon geben Browser nur auf „sicheren“ Seiten frei: https:// oder localhost. Ruft das
// Handy TimberTalk über http:// auf, meldet start() das – getippt werden kann trotzdem.

const MAX_SECONDS = 120; // vergessene Aufnahmen enden von selbst
const TYPES = ["audio/webm", "audio/ogg", "audio/mp4"]; // webm/ogg laut S-17, mp4 für ältere iPhones

const REASONS = {
  NotAllowedError: "Das Mikrofon ist gesperrt. Bitte im Browser für TimberTalk erlauben – oder tippen.",
  NotFoundError: "Es ist kein Mikrofon angeschlossen. Sie können stattdessen tippen.",
  NotReadableError: "Das Mikrofon wird gerade von einem anderen Programm benutzt.",
};

// onLevel(0…1): wie laut es gerade ist. onLimit(): die Höchstdauer ist erreicht.
export function createRecorder({ onLevel, onLimit }) {
  let stream = null;
  let recorder = null;
  let audioContext = null;
  let limitTimer = 0;
  let frame = 0;

  async function start() {
    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
      throw new Error("Hier gibt der Browser das Mikrofon nicht frei (es braucht https). Bitte tippen.");
    }
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mimeType = TYPES.find((type) => MediaRecorder.isTypeSupported(type));
      recorder = new MediaRecorder(stream, mimeType ? { mimeType } : {});
      recorder.start();
    } catch (error) {
      release();
      throw new Error(REASONS[error.name] ?? "Die Aufnahme ließ sich nicht starten. Bitte tippen.");
    }
    limitTimer = setTimeout(onLimit, MAX_SECONDS * 1000);
    watchLevel();
  }

  // Beendet die Aufnahme und gibt sie als Blob zurück.
  function stop() {
    return new Promise((resolve) => {
      const parts = [];
      const type = recorder.mimeType;
      recorder.addEventListener("dataavailable", (event) => parts.push(event.data));
      recorder.addEventListener("stop", () => {
        release();
        resolve(new Blob(parts, { type }));
      });
      recorder.stop();
    });
  }

  // Mikrofon freigeben – danach erlischt auch die Anzeige des Browsers.
  function release() {
    clearTimeout(limitTimer);
    cancelAnimationFrame(frame);
    for (const track of stream?.getTracks() ?? []) {
      track.stop();
    }
    audioContext?.close();
    stream = recorder = audioContext = null;
    onLevel(0);
  }

  function watchLevel() {
    audioContext = new AudioContext();
    const analyser = audioContext.createAnalyser();
    analyser.fftSize = 512;
    audioContext.createMediaStreamSource(stream).connect(analyser);
    const samples = new Float32Array(analyser.fftSize);
    const measure = () => {
      analyser.getFloatTimeDomainData(samples);
      const loudness = Math.sqrt(samples.reduce((sum, value) => sum + value * value, 0) / samples.length);
      onLevel(Math.min(1, loudness * 6)); // normales Sprechen liegt bei etwa 0,1
      frame = requestAnimationFrame(measure);
    };
    measure();
  }

  return { start, stop };
}
