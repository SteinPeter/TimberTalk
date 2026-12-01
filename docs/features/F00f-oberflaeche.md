# F0f – Aussehen: Holz-Farben, Reiter-Leiste links, Erscheinungsbild

## Ziel

TimberTalk bekommt ein eigenes, ruhiges Aussehen in warmen Holzfarben, die Reiter stehen in einer
Leiste am linken Rand, und jede Person wählt selbst, ob die Seite hell, dunkel oder wie das Gerät
aussieht.

## Was der Zimmerer danach kann

Er sieht die Reiter links untereinander, jeder mit einem kleinen Bild (Piktogramm) vor dem Namen.
Mit ☰ oben links klappt er die Leiste auf schmale Bilder zusammen und hat mehr Platz für den
Kalender; fährt er mit der Maus darüber, klappt sie vorübergehend wieder auf. Auf dem Handy
öffnet ☰ das Menü von links. Glocke und Konto bleiben oben rechts. In „Einstellungen →
Erscheinungsbild“ wählt er „Automatisch (wie das Gerät)“, „Hell“ oder „Dunkel“; die Wahl gilt
sofort und nur in diesem Browser.

## Abnahme

Im Meeting wird genau das vorgeführt:

1. Am PC stehen die Reiter links mit Piktogramm und Namen, oben rechts Glocke und Konto. Die
   Farben sind warm (Seite hell-sandfarben, Akzent rotbraun); im dunklen Modus dunkelbraun mit
   hellem Akzent. Text und Akzent haben überall mindestens 4,5:1 Kontrast.
2. ☰ klappt die Leiste auf Piktogramme zusammen und wieder auf; nach dem Neuladen ist sie so, wie
   man sie verlassen hat. Fährt man mit der Maus über die kompakte Leiste oder springt mit Tab
   hinein, klappt sie über dem Inhalt auf, ohne dass der Inhalt verrutscht.
3. Auf dem Handy (375 px und 320 px) ist die Leiste versteckt, ☰ öffnet das Menü von links mit
   Piktogrammen und Namen. Keine Seite scrollt quer.
4. „Einstellungen → Erscheinungsbild“: Voreinstellung „Automatisch“ folgt dem Gerät, auch wenn es
   während der Arbeit umschaltet. „Hell“ und „Dunkel“ gelten sofort, auch nach dem Neuladen, und
   die Seite blitzt beim Laden nicht in der falschen Farbe auf. Jedes Konto sieht den Abschnitt.
5. Erhöhter Kontrast (System) macht graue Schrift und Linien in hell und dunkel kräftiger.
6. Die Oberfläche ist mit dem Skill `apple-design` durchgesehen; die Seiten sind im Pull Request
   genannt.
7. `uv run pytest`, `uv run ruff check .` und `uv run ruff format --check .` sind grün.

## Nicht dabei

- **Keine Wahl, die mit dem Konto wandert.** Hell/Dunkel und die kompakte Leiste merkt sich der
  Browser (`localStorage`), nicht der Server. Am Handy kann man also etwas anderes wählen als am
  PC.
- **Keine eigenen Farben je Betrieb** und keine weiteren Farbschemata.
- **Keine Reihenfolge der Reiter zum Umstellen.** Sie kommt aus `reiter.js`.

## Neues Konzept fürs Team

- **Farben nur über Variablen:** Alle Farben stehen als CSS-Variablen (`--text`, `--muted`,
  `--page`, `--card`, `--line`, `--accent`) in `style.css`, je einmal für hell, dunkel und
  erhöhten Kontrast. Ein Reiter benutzt nur diese Variablen; dann passt er von selbst zu allen
  Modi. Eine eigene Farbe für dunkel steht doppelt: einmal für „Automatisch“ (`prefers-color-scheme`)
  und einmal für die Wahl „Dunkel“ (`:root[data-theme="dark"]`).
- **Eigene Hell/Dunkel-Wahl trotz HIG:** `dark-mode.md › Best practices` rät von einer eigenen
  Einstellung ab. Sie ist bewusst gewünscht (Werkstatt-PC mit festem System-Modus). Deshalb ist
  „Automatisch“ voreingestellt und die Wahl steht versteckt in den Einstellungen, nicht in der
  Leiste (`settings.md › General settings`).
- **Gestaltung:** `sidebars.md › Best practices` (Leiste ausblendbar, nicht standardmäßig
  versteckt, Symbole vor den Namen), `color.md › Best practices` (hell, dunkel, erhöhter
  Kontrast), `accessibility.md › Vision` (Kontrast mindestens 4,5:1).

## Reiter

Kein neuer Reiter. Geändert werden das Grundgerüst (`frontend/index.html`, `frontend/app.js`,
`frontend/style.css`), neu sind `frontend/shared/theme.js`, `frontend/shared/tab-icons.js` und der
Abschnitt `frontend/features/settings/sections/appearance.js` (eingetragen in
`settings/sections.js`).

## Pate

<offen>
