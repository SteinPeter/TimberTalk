# F8 – Kalender je Mitarbeiter (Dispatching)

## Ziel

Für jede Person im Betrieb gibt es einen Kalender. Wer plant, teilt Leute auf einer Plantafel
Baustellen und Terminen zu und sieht sofort, wer schon verplant oder abwesend ist.
Erster Teil des Features `planning/` aus dem Programmaufbau („Kalender je Mitarbeiter“).

## Was der Zimmerer danach kann

Im Reiter „Kalender“ sieht der Chef die Woche als Plantafel: eine Zeile je Person, eine Spalte je
Tag, die Kalenderwoche groß darüber („KW 48“). In den Zellen steht von jedem Termin nur der Name,
z. B. „Carport Berger“; Zeit, Ort und Kollegen zeigt der Tooltip und ein Klick. Jede Art von
Termin hat eine eigene Farbe – Baustelle blau, Werkstatt grün, Termin (Beratung, Besichtigung,
Abnahme) violett, Urlaub grau, krank rot, Berufsschule ocker –, eine Legende über der Woche nennt
sie. Feiertage stehen mit Namen im Tageskopf und sind farbig hinterlegt (F15). Mit einem Klick auf „+“ in einer Zelle oder auf „Termin eintragen“ legt er einen Termin an –
z. B. „Carport Berger“ von Montag bis Mittwoch für Max und Tom, mit Ort und Uhrzeit. Ist jemand
schon verplant oder im Urlaub, sagt TimberTalk es nach dem Speichern. Ein Geselle sieht auf dem
Handy seine eigene Woche als Raster mit einem Kästchen je Tag (2 bis 3 nebeneinander, seitlich
zu wischen); ein Klick auf
einen Termin klappt auf, wo er wann ist und mit wem.
Neben der Woche gibt es oben „Tag“ und „Monat“: Der Tag zeigt jeden Termin gleich mit Zeit, Ort und
wer dabei ist; der Monat zeigt ein Monatsblatt Mo–So mit den Terminen je Tag, und ein Klick auf
einen Tag öffnet ihn.
Die Legende der Farben ist zugleich ein Filter: Wer „Baustelle“ (und z. B. „Werkstatt“) antippt,
sieht nur noch diese Termine; „Alle zeigen“ hebt den Filter auf.
In Tag und Woche wischt bzw. scrollt man seitlich endlos durch die Tage – in der Woche Tag für
Tag, sodass z. B. auch Mittwoch vorne stehen kann; schon ein kurzer Wisch reicht für den nächsten
Tag. Im Monat scrollt man nach unten oder oben durch die Monate.
Jeder Ort eines Termins ist ein Link: Ein Klick zeigt in Google Maps die Route vom aktuellen
Standort dorthin, mit Fahrzeit.

Dazu: Fahrzeuge und Maschinen (Transporter, Kran) stehen als eigene Zeilen auf der Plantafel und
werden wie Personen eingeplant. Termine lassen sich mit der Maus auf einen anderen Tag oder zu
einer anderen Person ziehen, mit „Rückgängig“. Wer ein-, aus- oder umgeplant wird, bekommt oben
rechts eine Mitteilung (Glocke). Gesellen beantragen Urlaub im Reiter „Zeitkonto“ (F14);
hat jemand Urlaub beantragt, bekommt der Chef eine Mitteilung und sieht den Antrag auf dem
Dashboard (F12), bis er ihn genehmigt oder ablehnt. Jede Person kann ihren Kalender über „Mehr ▾ → Kalender
aufs Handy holen …“ in der Kalender-App des Handys abonnieren. Jedes Fahrzeug hat seinen eigenen
Kilometersatz für Fahrtbuchungen. Was man selten braucht, steht nicht dauerhaft auf der Seite.

## Abnahme

Im Meeting wird genau das vorgeführt:

1. **Plantafel:** Der Chef sieht KW 49 mit allen aktiven Konten als Zeilen (ohne das Admin-Konto), blättert mit
   „Vorwoche“, „Heute“, „Nächste“, und der heutige Tag ist hervorgehoben.
2. **Einplanen:** Er trägt „Carport Berger, Potsdam“ von Mo bis Mi für Max und Tom ein. Der
   Termin steht in beiden Zeilen an allen drei Tagen.
3. **Überschneidung:** Er trägt für Tom am Dienstag Urlaub ein. Nach dem Speichern steht dort
   „Achtung: Tom Adler ist am 01.12.2026 schon eingeplant: Carport Berger.“ – gespeichert ist es
   trotzdem. Vormittags- und Nachmittagstermine am selben Tag gelten nicht als Überschneidung.
4. **Ändern und löschen:** Ein Klick auf den Termin öffnet ihn; Zeitraum, Personen und Uhrzeit
   lassen sich ändern, der Termin lässt sich nach Rückfrage löschen.
5. **Persönlicher Kalender:** Max meldet sich auf dem Handy an und sieht „Meine Woche“ mit seinen
   Terminen, Ort und Kollegen – ohne „+“ und ohne „Termin eintragen“.
6. **Rechte:** Nimmt der Chef (Admin-Konto) in „Rollen und Rechte“ den Gesellen das Häkchen „Kalender aller
   Mitarbeitenden sehen“, sieht Max nur noch seinen eigenen Kalender, auch über die API.
   Eintragen ohne „Termine für alle planen“ antwortet mit 403.
7. **Mitteilungen:** Max sieht oben rechts „Mitteilungen 1“: „Neu eingeplant: Carport Berger,
   Mo 30.11.–Mi 02.12., Potsdam.“ Ändert der Chef den Zeitraum, kommt „Geändert: …“, nimmt er
   Max heraus „Ausgeplant: …“, löscht er den Termin „Abgesagt: …“. Wer plant, bekommt selbst nichts.
   Mit ✕ entfernt Max eine Mitteilung. Die Mitteilung „Urlaubsantrag … bitte entscheiden“
   verschwindet von selbst, sobald der Antrag entschieden oder zurückgezogen ist.
8. **Fahrzeuge und Maschinen:** In „Einstellungen → Fahrzeuge und Maschinen“ legt der Chef
   „Transporter“ und „Autokran“ an. Sie erscheinen als Zeilen auf der Plantafel und im Dialog.
   Ist der Kran schon verplant, kommt der Hinweis „Autokran ist am … schon verplant: …“.
   Ausgemusterte erscheinen nicht mehr, alte Termine behalten sie.
9. **Ziehen:** Der Chef zieht „Carport Berger“ bei Max von Montag auf Dienstag: Der Termin läuft
   jetzt Di–Do, mit Hinweis auf Überschneidungen. „Rückgängig“ holt ihn zurück. Auf eine andere
   Person gezogen, tritt diese an die Stelle von Max.
10. **Urlaubsantrag:** Max beantragt im Reiter „Zeitkonto“ über „Urlaub beantragen“ Urlaub
    (darunter stehen seine Anträge; offene kann er zurückziehen). Der Chef bekommt eine Mitteilung, die per Klick zum Dashboard führt.
    Dort steht der Antrag im Widget „Offene Urlaubsanträge“ mit „Achtung: Max Berger ist am …
    schon eingeplant …“, bis der Chef genehmigt oder ablehnt. Der Urlaub steht
    im Kalender, Max bekommt „Urlaub genehmigt: …“. Abgelehnt mit Grund steht der Grund dabei.
11. **Kalender-Abo:** Max erzeugt über „Mehr ▾ → Kalender aufs Handy holen …“ einen Abo-Link. Die Adresse
    liefert ohne Anmeldung seinen Kalender als iCalendar; ein neuer Link macht den alten ungültig.
12. **Kilometersatz je Fahrzeug:** In „Einstellungen → Fahrzeuge und Maschinen“ trägt der Chef beim
    Transporter 0,55 € je km ein (Spalte „€ je km“; sehen nur mit „Preise sehen“, ändern nur mit
    „Preise ändern“). Beim Buchen einer Fahrt wählt man das Fahrzeug; die Buchung heißt
    „Fahrt (Transporter)“ und rechnet mit dessen Satz. In „Firma und Bank“ gibt es keinen
    Kilometersatz mehr.
13. **Tag und Monat:** Der Chef wählt oben „Monat“ und sieht November 2026 als Monatsblatt mit
    KW 44–49; „Carport Berger“ steht an jedem Tag einmal, auch mit zwei Personen. An einem Tag mit
    mehr als drei Terminen steht „+ 1 weitere“. Ein Klick auf den 24. öffnet die Tagesansicht
    „Dienstag, 24. November“: je Person die Termine mit Zeit, Ort und Kollegen. „Vortag“ und
    „Folgetag“ blättern. Max sieht auf dem Handy „Mein Monat“ mit Farbstrichen und öffnet einen Tag
    per Tippen. Die Wahl (Tag, Woche oder Monat) bleibt nach dem Neuladen erhalten.
14. **Filter:** Der Chef tippt in der Legende auf „Baustelle“ und „Werkstatt“. In Woche, Tag und
    Monat stehen nur noch Baustellen- und Werkstatt-Termine; beide Knöpfe tragen einen Haken.
    „Alle zeigen“ zeigt wieder alles. Nach dem Neuladen ist der Filter wieder aus.
15. **Route:** In der Tagesansicht, im Dashboard-Widget „Meine nächsten Termine“ und im Dialog
    steht der Ort „Potsdam, Lindenstraße 4“ als Link. Ein Klick öffnet Google Maps mit der Route
    dorthin in einem neuen Fenster (auf dem Handy die Maps-App); ein Klick daneben aufs Kärtchen
    öffnet wie bisher den Termin.
16. **Scrollen:** In der Woche (Mo 23.–So 29.11.) wischt der Chef am PC mit dem Trackpad zweimal
    kurz nach links: Vorne steht jetzt Mittwoch, oben „KW 48–49, 25.11.–1.12.2026“; der Montag
    30.11. zeigt im Kopf „KW 49“. Auf dem Handy stehen zwei Tage nebeneinander, ein kurzer Wisch
    (etwa ein Fünftel eines Tages) reicht für den nächsten. In der Tagesansicht geht es so von Tag
    zu Tag. Weiter hinten oder vorne lädt der Kalender von selbst nach. Im Monat scrollt er von November nach unten bis April
    und nach oben bis ins Vorjahr; oben steht immer der Monat, der gerade zu sehen ist. Die
    Knöpfe „Vormonat“, „Heute“, „Folgemonat“ funktionieren weiter – auch zweimal schnell
    hintereinander. Mit der Tastatur (Tab) erreicht man nur die Knöpfe der Tage, die zu sehen sind.
17. `uv run pytest`, `uv run ruff check .` und `uv run ruff format --check .` sind grün.

## Rechte (Voreinstellung, in „Rollen und Rechte“ änderbar)

| Recht | Admin | Chef | Meister | Verwaltung | Geselle | Azubi |
| --- | :-: | :-: | :-: | :-: | :-: | :-: |
| Kalender aller Mitarbeitenden sehen (`calendar.view_all`) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Termine für alle planen und ändern, Fahrzeuge pflegen (`calendar.dispatch`) | ✓ | ✓ | ✓ | ✓ | – | – |
| Urlaub beantragen (`calendar.request_absence`) | – | ✓ | ✓ | ✓ | ✓ | ✓ |
| Urlaubsanträge genehmigen oder ablehnen (`calendar.approve_absence`) | – | ✓ | – | – | – | – |

Ohne `calendar.view_all` sieht man nur den eigenen Kalender.

## Nicht dabei

- **Verknüpfung mit Projekten:** Der Termin hat einen freien Titel. Die Projektnummer kommt dazu,
  sobald F3 (Projekte) in `main` ist.
- **Arbeitspakete und Gantt-Ansicht:** späterer Teil von `planning/`.
- **Wiederkehrende Termine, Resturlaub zählen, Ziehen auf dem Handy und in der Monatsansicht:** später.
- **Mitteilungen per E-Mail oder Push aufs Handy:** Mitteilungen gibt es nur in TimberTalk selbst.
- **Kalender-Abo von unterwegs:** Das Handy muss den Rechner im Betrieb erreichen (WLAN oder VPN).

## Neues Konzept fürs Team

- **Termin über mehrere Tage und Personen:** Ein Termin (`planning_entry`) hat ersten und letzten
  Tag; wer dabei ist, steht in einer eigenen Tabelle (`planning_assignment`), eine Zeile je Person.
- **Hinweis statt Verbot:** Überschneidungen werden gemeldet, aber nicht verhindert – die
  Entscheidung bleibt beim Planenden.
- **`<dialog>`:** Der Browser bringt das Fenster „Termin eintragen“ selbst mit (`showModal()`);
  Escape und „Abbrechen“ schließen es.
- **Mitteilungen als eigenes kleines Feature** (`notifications/`): Jedes Feature kann mit
  `notifications.service.notify(session, [konten], "Text")` Personen etwas mitteilen.
- **Ziehen und Ablegen** (HTML Drag and Drop): `draggable`, `dragstart`, `dragover`, `drop`.
- **iCalendar** (RFC 5545): Kalender als Text, den jede Kalender-App abonnieren kann; der Link
  enthält einen geheimen Schlüssel, weil Kalender-Apps sich nicht anmelden können.

## Reiter

`frontend/features/planning/planning.js` („Kalender“) – war bisher leer – mit
`requests.js` (Anzeige eines Antrags für das Dashboard-Widget) und `ical.js` (Kalender-Abo) im
selben Ordner; das Formular „Urlaub beantragen“ liegt im Reiter „Zeitkonto“
(`frontend/features/timeaccount/absence.js`, F14). Dazu der Abschnitt
`frontend/features/settings/sections/planning-resources.js` („Fahrzeuge und Maschinen“) und der
Knopf „Mitteilungen“ in der Leiste (`frontend/shared/notifications.js`).

## Pate

<offen>
