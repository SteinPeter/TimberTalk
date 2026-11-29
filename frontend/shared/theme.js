// Hell, dunkel oder automatisch – das Erscheinungsbild der Seite. Gewählt wird es in den
// Einstellungen (Abschnitt „Erscheinungsbild“, features/settings/sections/appearance.js).
//
// "auto" (Voreinstellung): Die Seite folgt der Einstellung des Geräts (prefers-color-scheme).
// "light" / "dark":       Die Seite bleibt hell bzw. dunkel, egal was das Gerät sagt.
// Die Wahl steht als data-theme="light" oder "dark" auf <html> (bei "auto" fehlt es) und bleibt
// in diesem Browser gespeichert (localStorage, Schlüssel "tt-theme"). Sie gilt also je Gerät,
// nicht je Konto. Das kleine Skript im <head> von index.html setzt sie, bevor die Seite gezeichnet
// wird – sonst blitzt kurz die falsche Farbe auf. Die Farben stehen in style.css.

const STORAGE_KEY = "tt-theme";
const root = document.documentElement;

// Die gespeicherte Wahl: "auto", "light" oder "dark".
export function themeChoice() {
  const theme = root.dataset.theme;
  return theme === "light" || theme === "dark" ? theme : "auto";
}

export function setThemeChoice(choice) {
  if (choice === "light" || choice === "dark") {
    root.dataset.theme = choice;
  } else {
    delete root.dataset.theme;
  }
  try {
    if (choice === "light" || choice === "dark") {
      localStorage.setItem(STORAGE_KEY, choice);
    } else {
      localStorage.removeItem(STORAGE_KEY);
    }
  } catch {
    // Privates Fenster o. Ä.: Die Wahl gilt dann nur, bis die Seite neu geladen wird.
  }
}
