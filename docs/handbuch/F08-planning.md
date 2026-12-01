# F8 – Kalender je Mitarbeiter (Handbuch-Kapitel)

> **Steckbrief:** `docs/features/F08-planning.md` · **Pate:** offen · **Stand:** 2026-11-29

## Dateien

| Datei | Wofür |
| --- | --- |
| `backend/timbertalk/features/planning/models.py` | Die Arten von Terminen (`KINDS`, `ABSENCE_KINDS`), Fahrzeug-Arten (`RESOURCE_CATEGORIES`), Antrags-Status (`REQUEST_STATUS`), die Tabellen und die Antwort- und Eingabeklassen. |
| `backend/timbertalk/features/planning/service.py` | Die Logik: Termine prüfen, eintragen, ändern, löschen, lesen, Überschneidungen finden, Mitteilungen schicken; Fahrzeuge und Maschinen; Urlaubsanträge; Kalender-Abo (iCalendar). |
| `backend/timbertalk/features/planning/api.py` | Die Endpunkte unter `/api/planning` mit den Rechten aus F10. |
| `backend/timbertalk/features/planning/test_planning.py` | Tests für Service und Endpunkte. |
| `frontend/features/planning/planning.js` | Der Reiter „Kalender“: Plantafel mit Personen und Fahrzeugen, Ziehen mit „Rückgängig“, persönlicher Kalender, Tag/Woche/Monat, Filter nach Art, Dialog „Termin eintragen“. |
| `frontend/features/planning/dialog.js` | `makeDialog(titel)`: ein Fenster mit Überschrift, Inhalt und „Schließen“. |
| `frontend/features/planning/requests.js` | `card()` und `range()` für die Anzeige eines Antrags im Dashboard-Widget. Beantragt wird im Reiter „Zeitkonto“ (`timeaccount/absence.js`, F14) über dieselben Endpunkte. |
| `frontend/features/planning/widgets/absence-requests.js`, `my-week.js` | Dashboard-Widgets (F12): offene Urlaubsanträge entscheiden; eigene nächste Termine. |
| `frontend/features/planning/ical.js` | `openIcal()`: Fenster „Kalender aufs Handy holen“ (über „Mehr ▾“): Abo-Link erzeugen, kopieren, ungültig machen. |
| `frontend/features/settings/sections/planning-resources.js` | Abschnitt „Fahrzeuge und Maschinen“ in den Einstellungen (Recht `calendar.dispatch`). |
| `backend/timbertalk/features/notifications/` | Eigenes kleines Feature „Mitteilungen“: Tabellen `notifications_message` und `notifications_topic` (Thema einer Aufgabe), `notify(..., topic=)`, `resolve(topic)`, `dismiss()`, `list_notifications()`, `unread_count()`, `mark_all_read()`; Endpunkte `GET /api/notifications`, `GET /api/notifications/unread-count`, `POST /api/notifications/read-all`, `DELETE /api/notifications/{id}` (jeweils nur die eigenen). |
| `frontend/shared/notifications.js` | Knopf „Mitteilungen“ oben rechts mit Zahl der ungelesenen; holt die Zahl jede Minute und nach jeder Änderung (`CHANGED_EVENT` aus `api.js`) neu; ✕ entfernt eine Mitteilung. Auf dem Handy (unter 40rem) liegt die Liste über die volle Bildschirmbreite direkt unter der Leiste (`position: fixed`, Oberkante setzt `open()`). |

In gemeinsamen Dateien geändert:

| Datei | Änderung |
| --- | --- |
| `backend/timbertalk/features/accounts/permissions.py` | Rechte `calendar.view_all`, `calendar.dispatch`, `calendar.request_absence`, `calendar.approve_absence` mit Voreinstellung. |
| `backend/timbertalk/features/accounts/service.py`, `models.py` | Neue Funktionen `list_people()` (Antwortklasse `Person`: nur Nummer und Name – die Rolle sieht nur der Admin) und `people_with_permission()` (an wen ein Urlaubsantrag geht). |
| `backend/timbertalk/features/accounts/deps.py` | `PUBLIC_PREFIXES`: Der Abo-Link `/api/planning/ical/…` geht ohne Anmeldung. |
| `frontend/app.js` | Hängt den Knopf „Mitteilungen“ vor den Namen in der Leiste. |
| `frontend/features/settings/sections.js` | Abschnitt `planning-resources` eingetragen. |
| `frontend/style.css` | Ein Block am Ende mit Klassen `planning-…`. Keine neuen Farben. |

## Endpunkte

| Methode und Adresse | Recht | Service-Funktion | Was sie tut |
| --- | --- | --- | --- |
| `GET /api/planning/kinds` | angemeldet | `kinds()` | Arten von Terminen (Baustelle, Werkstatt, Termin, Urlaub, Krank, Berufsschule). |
| `GET /api/planning/people` | angemeldet | `visible_people()` | Personen, deren Kalender man sehen darf: alle oder nur sich selbst. |
| `GET /api/planning/entries?start=&end=&account_id=` | angemeldet | `list_entries()` | Termine im Zeitraum (höchstens 62 Tage); mit `account_id` nur die dieser Person. Ohne `calendar.view_all` immer nur die eigenen. |
| `POST /api/planning/entries` | `calendar.dispatch` | `create_entry()` | Termin eintragen; Antwort mit `warnings`. |
| `PUT /api/planning/entries/{id}` | `calendar.dispatch` | `update_entry()` | Termin ändern; Antwort mit `warnings`. |
| `DELETE /api/planning/entries/{id}` | `calendar.dispatch` | `delete_entry()` | Termin mit allen Einplanungen löschen. |
| `GET /api/planning/resources?include_inactive=` | angemeldet | `list_resources()` | Fahrzeuge und Maschinen (ausgemusterte nur auf Wunsch); `rate_per_km` nur mit `finance.view`. |
| `PUT /api/planning/resources/{id}/rate` | `finance.edit` | `set_vehicle_rate()` | Kilometersatz eines Fahrzeugs (0 bis 10 €, leer = keiner). |
| `POST /api/planning/resources` | `calendar.dispatch` | `create_resource()` | Fahrzeug oder Maschine anlegen. |
| `PUT /api/planning/resources/{id}` | `calendar.dispatch` | `update_resource()` | Umbenennen, Art ändern, ausmustern. |
| `GET /api/planning/requests` | angemeldet | `list_requests()` | Mit `calendar.approve_absence` alle Anträge, sonst die eigenen; offene zuerst, mit `conflicts`. |
| `POST /api/planning/requests` | `calendar.request_absence` | `request_absence()` | Urlaub beantragen; Genehmigende bekommen eine Mitteilung. |
| `POST /api/planning/requests/{id}/approve` | `calendar.approve_absence` | `decide_request()` | Genehmigen: Termin „Urlaub“ entsteht; Antwort mit `warnings`. |
| `POST /api/planning/requests/{id}/reject` | `calendar.approve_absence` | `decide_request()` | Ablehnen, wahlweise mit Grund. |
| `DELETE /api/planning/requests/{id}` | angemeldet | `withdraw_request()` | Eigenen offenen Antrag zurückziehen. |
| `GET /api/planning/ical-link` | angemeldet | `ical_link()` | Gibt es einen Abo-Link? (`active`) |
| `POST /api/planning/ical-link` | angemeldet | `new_ical_link()` | Neuen Abo-Link erzeugen; `path` steht nur in dieser Antwort. |
| `DELETE /api/planning/ical-link` | angemeldet | `delete_ical_link()` | Abo-Link ungültig machen. |
| `GET /api/planning/ical/{schlüssel}.ics` | **ohne Anmeldung** | `ical_feed()` | Der Kalender der Person als iCalendar (60 Tage zurück, 365 voraus). |

Fehler: `ValueError` → 422, `LookupError` → 404, jeweils mit deutschem Text (`_run()` in `api.py`).

## Tabellen

| Tabelle | Spalten (wichtigste) | Verweist auf |
| --- | --- | --- |
| `planning_entry` | `title`, `kind`, `start_date`, `end_date` (beide eingeschlossen), `start_time`, `end_time` (beide leer = ganzer Tag), `location`, `note`, `project_id` (freiwillig, für F4), `created_by` | – |
| `planning_assignment` | `entry_id`, `account_id` (zusammen der Schlüssel) | `planning_entry`; `account_id` ist ein Konto aus F10 |
| `planning_resource` | `name`, `category` (`vehicle`/`machine`), `active`, `rate_per_km` (Euro je km, nur Fahrzeuge, als Text-Decimal) | – |
| `planning_resource_assignment` | `entry_id`, `resource_id` (zusammen der Schlüssel) | `planning_entry`, `planning_resource` |
| `planning_absence_request` | `account_id`, `start_date`, `end_date`, `note`, `status` (`pending`/`approved`/`rejected`), `decided_by`, `decided_at`, `decision_note`, `entry_id` | `entry_id` → der Termin „Urlaub“ |
| `planning_ical_token` | `account_id` (Schlüssel), `token_hash` | – |

`account_id` hat bewusst keinen Fremdschlüssel auf `accounts_account`: Tabellen anderer Features
werden nicht direkt benutzt. Namen holt der Service über `accounts.service.list_people()`.

## Wie die Prüfung auf Überschneidungen funktioniert

`_warnings()` sucht alle Termine, in denen eine der eingeplanten Personen steckt und die sich mit
dem Zeitraum des neuen Termins überschneiden (`start_date <= neues Ende` und
`end_date >= neuer Anfang`). `_overlaps()` lässt eine Ausnahme zu: Liegen beide Termine an
**demselben einzelnen Tag** und haben beide Uhrzeiten, zählen sie nur, wenn sich die Zeiten
treffen. Je Treffer entsteht ein Satz; bei Urlaub, krank und Schule heißt es „abwesend“. Beim
Ändern zählt der Termin selbst nicht mit (`except_id`). Gespeichert wird immer – die Hinweise
gehen in der Antwort als `warnings` zurück und stehen in der Oberfläche über der Plantafel.

## Mitteilungen, Ziehen, Urlaub, Abo

- **Mitteilungen:** `create_entry()`, `update_entry()` und `delete_entry()` schicken nach dem
  Speichern über `notifications.service.notify()` je eine Zeile an die Betroffenen – außer an die
  Person, die plant (`created_by`/`acting_id`). Den Text baut `describe()`, z. B.
  „Carport Berger, Mo 30.11.–Mi 02.12., 07:00–16:00 Uhr, Potsdam“. Beim Ändern bekommen neue
  Personen „Neu eingeplant“, entfernte „Ausgeplant“, verbliebene nur dann „Geändert“, wenn sich
  `describe()` geändert hat.
- **Fahrzeuge und Maschinen** werden wie Personen behandelt: eigene Zuordnungstabelle, eigene
  Hinweise auf Überschneidungen („… ist am … schon verplant“), eigene Zeilen auf der Plantafel.
  Ein Termin braucht mindestens eine Person **oder** ein Fahrzeug.
- **Ziehen** (nur `planning.js`, kein eigener Endpunkt): Beim Ablegen berechnet `moveEntry()` den
  Abstand in Tagen, verschiebt ersten und letzten Tag, ersetzt bei einem Zeilenwechsel die alte
  Person (das alte Fahrzeug) durch die neue und schickt alles mit `PUT /entries/{id}`. „Rückgängig“
  schickt den alten Stand mit demselben Endpunkt zurück.
- **Urlaubsanträge:** `request_absence()` speichert den Antrag und benachrichtigt alle Konten mit
  `calendar.approve_absence` (`accounts.service.people_with_permission()`, voreingestellt der Chef)
  mit dem Link `#start` – ein Klick auf die Mitteilung öffnet das Dashboard. `list_requests()`
  rechnet für offene Anträge mit `_warnings()` aus, was in der Zeit schon eingeplant ist.
  `decide_request()` legt beim Genehmigen mit `create_entry(..., notify=False)` den Termin
  „Urlaub“ an und schickt stattdessen „Urlaub genehmigt: …“.
- **Erledigte Mitteilungen verschwinden:** Die Mitteilung „bitte entscheiden“ trägt das Thema
  `absence-request:<nr>` (`_request_topic()`). `decide_request()` und `withdraw_request()` rufen
  `notifications.service.resolve()` mit diesem Thema auf – die Mitteilung verschwindet bei allen
  Genehmigenden. Das Thema steht in einer eigenen Tabelle `notifications_topic`, damit vorhandene
  Datenbanken ohne neue Spalte (also ohne Migration) weiterlaufen.
- **Kilometersatz für F5:** `vehicle_rate()` liefert Nummer, Name und Satz des Fahrzeugs für eine
  Fahrt. Ohne Fahrzeug nimmt es das einzige Fahrzeug mit Satz; gibt es mehrere oder keines, kommt
  ein Fehler mit deutschem Text. `vehicles_with_rate()` nutzt das KI-Werkzeug `fahrt_buchen` zum
  Nachfragen, `resource_name()` die Buchungsliste („Fahrt (Transporter)“).
- **Oberfläche:** Was man selten braucht, öffnet ein Fenster (`dialog.js`) statt dauerhaft unter
  der Woche zu stehen. Notizen sind mehrzeilige Felder, die mit dem Text wachsen.
- **Kalender-Abo:** `new_ical_link()` erzeugt 32 Byte Zufall, speichert nur den SHA-256-Hash und
  gibt die Adresse einmal zurück. `ical_feed()` sucht den Hash, liest die Termine der Person und
  schreibt iCalendar: ganztägige Termine mit `DTSTART;VALUE=DATE` (Ende = Tag nach dem letzten
  Tag), Termine mit Uhrzeit als Ortszeit mit `RRULE:FREQ=DAILY;COUNT=…` über mehrere Tage. Texte
  werden mit `_ical_text()` maskiert, Zeilen mit `_fold()` nach 75 Byte umbrochen.

## Weg einer typischen Anfrage

Der Chef klickt in der Zeile von Max beim Montag auf „+“:

1. `planning.js` öffnet den `<dialog>` mit Max und dem Montag vorausgefüllt.
2. „Speichern“ schickt `sendJson("POST", "/api/planning/entries", {...})`.
3. `require_login` (aus `main.py`) und `require("calendar.dispatch")` prüfen Anmeldung und Recht.
4. `service.create_entry()` prüft die Angaben in `_clean()` (Titel, Art, Zeitraum, Uhrzeiten,
   Personen aktiv?), sammelt die Hinweise, speichert `planning_entry` und je Person eine
   `planning_assignment`.
5. Die Antwort `{entry, warnings}` geht zurück; `planning.js` zeigt „Gespeichert …“ mit den
   Hinweisen und lädt den gezeigten Zeitraum neu (`load()`, `GET /api/planning/entries?start=…&end=…`).

## Oberfläche

- **Datum ohne Zeitzonen-Ärger:** `planning.js` rechnet nur mit Text `JJJJ-MM-TT` und erzeugt
  Datumsobjekte immer mittags (`parseDate()`), damit die Sommerzeit keinen Tag verschiebt. Abstände
  werden auf ganze Tage gerundet (`weekNumber()`), weil in der Sommerzeit eine Stunde fehlt.
- **Ansicht:** Die Auswahl oben wechselt zwischen „Plantafel – alle“ und einer Person. Sie wird im
  Browser gemerkt (`timbertalk.planning.view`). Wer planen darf, beginnt mit der Plantafel, alle
  anderen mit dem eigenen Kalender. Ein Klick auf einen Namen in der Plantafel öffnet dessen Kalender.
- **Zeitraum Tag | Woche | Monat:** Drei Knöpfe (`.planning-range`, der gewählte mit
  `aria-pressed="true"`) wählen den Zeitraum. Er wird im Browser gemerkt
  (`timbertalk.planning.range`); ohne Eintrag gilt „Woche“. `range` und `anchor` (ein Tag im
  Zeitraum; in Tag und Woche der vorderste sichtbare Tag) bestimmen alles: `period()` liefert
  ersten und letzten sichtbaren Tag, `daysOf()` die Tage dazwischen, `fillHeading()` Überschrift und
  Beschriftung der Knöpfe zum Blättern, `move()` blättert um einen Tag, eine Woche oder einen
  Monat. `fetchRange()` holt Termine und Feiertage; die API wird nicht geändert – sie liefert jeden
  Zeitraum bis 62 Tage.
- **Seitlich scrollen (Tag und Woche):** `showStrip()` stellt die geladenen Tage als Spalten in
  einen langen Streifen (`.planning-strip`), der seitlich scrollt – Finger, Trackpad oder
  Shift + Mausrad. Zu sehen sind in der Woche so viele Tage, wie bei mindestens 6,5rem je Tag
  nebeneinander passen (höchstens 7, mindestens 2: PC 7, Handy 2–3), am Tag einer. Die Breiten
  stehen in CSS-Variablen (`--planning-name`, `--planning-col`, `--planning-days`); die Zellen
  haben `box-sizing: border-box`, sonst wären die Spalten breiter als berechnet. Der Streifen
  rastet an Tagesgrenzen ein, aber nicht mit CSS `scroll-snap` (das bräuchte eine halbe Spalte
  Auslenkung): `settle()` prüft nach 100 ms Ruhe (und erst, wenn der Finger weg ist – `touchend`
  oder `touchcancel`, falls der Browser die Berührung abbricht), wie weit
  gezogen wurde – ab `SNAP_SHARE` (15 %) einer Spalte geht es zum nächsten bzw. vorigen Tag, mit
  Schwung auch weiter. So kann auch ein Mittwoch vorne stehen; `anchor` ist der vorderste Tag,
  die Überschrift nennt dann z. B. „KW 48–49, 25.11.–1.12.“. `load()` lädt zwei Wochen davor bis
  vier Wochen danach; kommt man dem Ende nahe, lädt `extendStrip()` zwei Wochen (`STRIP_STEP`)
  nach und hängt nur die neuen Spalten an (`strip.add()`, für die Plantafel `addBoardColumns()`
  mit `headCell()` und `cell()`, für den persönlichen Kalender `personalDay()`). Der Streifen
  bleibt dabei, wo er gerade ist – auch mitten im Wischen oder mit aufgeklapptem Termin; kommen
  vorne Tage dazu, rückt die Scrollposition um deren Breite nach (`overflow-anchor: none`, damit
  der Browser nicht zusätzlich nachrückt). Ein ersetzter Streifen tut nichts mehr, ein
  versteckter Reiter (Breite 0) baut nicht neu.
- **Nur die neueste Antwort zählt:** `generation` zählt jedes `load()`. `load()`,
  `extendStrip()` und `loadMoreMonths()` merken sich die Zahl vor der Anfrage und verwerfen die
  Antwort (auch einen Fehler), wenn inzwischen neu geladen wurde. Sonst könnte eine langsame
  Antwort für eine Person die gerade gewählte Plantafel überschreiben.
- **Tastatur im Streifen:** Es stehen immer mindestens 42 Tage in der Seite, mit allen „+“- und
  Terminknöpfen. Damit man mit Tab nicht durch Hunderte unsichtbare Knöpfe muss, setzt
  `markVisible()` jede Zelle bzw. jeden Tag außerhalb des Sichtbereichs auf `inert` (erkannt an
  `data-day`); beim Scrollen wird nachgeführt, einmal je Bild. Weiter kommt man mit
  „Folgetag“/„Nächste“. Die Plantafel hat `data-scroll="x"`, damit
  `shared/tables.js` sie nicht untereinander stellt. „Vorwoche“/„Nächste“ springen sieben Tage
  vom vordersten Tag aus, „Heute“ zum Montag dieser Woche. `overscroll-behavior` verhindert,
  dass der Browser beim Wischen am Rand „Zurück“ auslöst.
- **Woche:** Die Kalenderwoche steht groß über dem Streifen; weil vorne nicht immer ein Montag
  steht, nennt jeder Montag im Spaltenkopf seine KW (`.planning-week-start`), die Ecke heißt
  „Wer“. Die Namen bleiben beim Scrollen links stehen. Der persönliche Kalender zeigt die Tage als
  gleich breite Spalten (`.planning-week-grid` im Streifen), die Überschrift („Meine Woche“) steht
  darüber und scrollt nicht mit. Auf der Plantafel geht der Streifen bis 1rem vor den Rand
  (`.planning-board-wrap`).
- **Tag:** Dieselbe Plantafel bzw. derselbe persönliche Kalender mit nur einem Tag. Die Termine
  zeigen ihre Einzelheiten gleich mit (`chip(…, { full: true })`): Art, Zeit, Ort und wer noch
  dabei ist – die Person der eigenen Zeile steht dort nicht noch einmal (`exceptId`). Die Tafel
  bleibt in der Breite des Inhalts. Ziehen und „+“ gehen wie in der Woche.
- **Monat (nach unten scrollen):** Die Monate stehen untereinander in einem eigenen
  Scrollbereich (`showMonths()`, `.planning-months`), darüber fest die Wochentage. So bleiben
  Leiste und Knöpfe darüber erreichbar. Geladen werden zuerst der Monat und je einer davor und
  danach (`fetchMonth()`, je Monat eine Anfrage; `addMonthData()` führt sie in `monthData`
  zusammen); kommt man beim Scrollen nahe ans Ende
  oder an den Anfang, hängt `loadMoreMonths()` den nächsten an bzw. setzt den vorigen davor und
  rückt die Scrollposition um dessen Höhe nach, damit nichts springt. `followMonth()` macht den
  Monat, der oben steht, zum gezeigten (Überschrift, „Vormonat“/„Folgemonat“, Vorschlag für
  „Termin eintragen“). Der Filter baut die Monate neu, die Scrollposition bleibt
  (`show({ keepScroll: true })`); nach dem Blättern oder Wechsel der Ansicht steht der Monat von
  `anchor` oben. Ein Scrollbereich, für den schon neu geladen wird, ändert `anchor` nicht mehr.
  `monthSection()` baut einen Monat als Raster Mo–So (`.planning-month-grid`); vor dem Ersten
  stehen leere Felder (`.planning-month-blank`). Je Tag stehen die Zahl (ein Knopf, öffnet den Tag in der Tagesansicht, `openDay()`),
  ein Feiertag und höchstens drei Termine (`MONTH_LIMIT`), sonst „+ N weitere“. Auf der Plantafel
  steht ein Termin nur einmal, auch wenn mehrere Personen dabei sind. Mit Planungsrecht öffnet ein
  Termin den Dialog, ohne öffnet er den Tag. Ziehen gibt es im Monat nicht. Auf dem Handy werden
  die Termine zu Farbstrichen, und der ganze Tag ist der Knopf; wie viele Termine er hat, steht im
  vorlesbaren Namen.
- **Kurze Vorschau:** `chip()` zeigt nur den Namen des Termins (höchstens zwei Zeilen, lange
  Wörter mit Trennstrich). `detailLines()` sammelt Art, Zeit, Ort, Kollegen und Notiz für den
  Tooltip und den vorlesbaren Namen. Mit Planungsrecht ist der Termin ein Knopf, der den Dialog
  öffnet; ohne ist er ein `<details>`, das per Klick aufklappt.
- **Schmale Bildschirme:** Die Plantafel bleibt auch auf dem Handy eine Tafel; es sind nur
  weniger Tage nebeneinander zu sehen (2–3), die Namensspalte ist schmaler (6,5rem). Seitlich
  scrollt nur der Streifen selbst, nie die ganze Seite.
- **Farben je Terminart:** `chip()` setzt `planning-kind-<art>`; in `style.css` hat jede Art eine
  Farbe `--kind` (hell, dunkel), daraus Balken links und ein leichter Hintergrund
  (`color-mix()`). Die Akzentfarbe bleibt für „klickbar“ reserviert. `fillLegend()` baut die
  Legende aus `GET /api/planning/kinds` – eine neue Art braucht nur eine Zeile in `style.css`.
- **Ort als Link zu Google Maps:** Wo der Ort eines Termins sichtbar dasteht, ist er ein Link zur
  Route (`addressLink()` aus `shared/maps.js`): in den aufgeklappten Einzelheiten, in der
  Tagesansicht, im Widget „Meine nächsten Termine“ und im Dialog unter dem Feld „Ort“ (dort
  „Route in Google Maps“, erscheint, sobald ein Ort dasteht). Der vorlesbare Name beginnt mit dem
  sichtbaren Text, damit die Sprachsteuerung den Link findet. `detailLines()` liefert die Zeile mit
  dem Ort deshalb als `{ text, time, location }`, `detailNodes()` macht daraus den Link. In der
  Tagesansicht mit Planungsrecht ist das Kärtchen darum kein `<button>` mehr (in einem Knopf darf
  kein Link stehen), sondern ein `<div class="planning-chip-card">`: Der Name ist der Knopf zum
  Ändern (`.planning-chip-edit`), ein Klick irgendwo sonst aufs Kärtchen öffnet ebenfalls den
  Dialog, nur der Ort öffnet Google Maps. In den kurzen Kärtchen (Woche, Monat) steht der Ort nur im
  Tooltip; dorthin führen die Tagesansicht und der Dialog.
- **Filter nach Art:** Die Legende ist zugleich der Filter. `fillLegend()` baut je Art einen Knopf
  (`.planning-filter`, gedrückt mit `aria-pressed="true"`, Haken und Rahmen); `toggleKind()` wählt
  an oder ab, `null` hebt alles auf („Alle zeigen“, `.planning-filter-reset`). Die gewählten Arten
  stehen in `shownKinds` (leer = alle). `entriesOn()` lässt die anderen weg – damit gilt der Filter
  in jeder Ansicht und jedem Zeitraum. Gefiltert wird nur die Anzeige; die API liefert weiter alles.
  „frei“ steht im persönlichen Kalender nur, wenn wirklich nichts ansteht
  (`entriesOn(…, { all: true })`). Der Filter wird bewusst nicht gemerkt, damit niemand beim
  nächsten Öffnen Termine vermisst.
- **Feiertage:** `load()` holt zusätzlich `GET /api/holidays?start=…&end=…` (F15). Feiertage
  stehen mit Namen im Spaltenkopf bzw. im Tages-Kästchen (`planning-holiday-name`) und sind mit
  `--holiday` hinterlegt.
- **„+“ nur bei Bedarf:** Das „+“ in den Zellen erscheint erst beim Darüberfahren oder mit dem
  Tastatur-Fokus; auf Touch-Geräten (`@media (hover: none)`) ist es immer zu sehen.
- **Barrierefreiheit:** Jedes „+“ hat einen vorlesbaren Namen („Termin für Max Berger am Mo 30.11.
  eintragen“), der heutige Tag hat `aria-current="date"`, Abwesenheiten sind gestrichelt **und**
  tragen ihren Namen (nicht nur Farbe).
- Gestaltung nach `apple-design`: `modality.md` (kurze Aufgabe, Titel nennt die Aufgabe, klarer
  Weg hinaus), `sheets.md` (Speichern immer mit Abbrechen), `pickers.md` (Uhrzeit in
  15-Minuten-Schritten), `lists-and-tables.md` (kurze Spaltenköpfe).

## Abhängigkeiten zu anderen Features

- F10 `accounts`: `service.list_people()` für Namen und gültige Personen,
  `service.people_with_permission()` für Urlaubsanträge; `deps.current_account`, `deps.can()` und
  `deps.require()` für Rechte.
- `notifications`: `service.notify()`.
- Benutzt wird F8 von F14 `employees` über `service.absence_days()` (Abwesenheiten einer Person
  je Tag, ohne Höchstdauer) und `service.list_requests()` (offene Urlaubsanträge).

## Begriffe

| Begriff | Im Code |
| --- | --- |
| Termin, Einsatz | `CalendarEntry` (`planning_entry`) |
| Einplanung (Person bei einem Termin) | `CalendarAssignment` (`planning_assignment`) |
| Art des Termins | `kind`: `job`, `workshop`, `appointment`, `vacation`, `sick`, `school` |
| Abwesenheit | `ABSENCE_KINDS` (Urlaub, krank, Berufsschule) |
| Plantafel | Ansicht `board` in `planning.js` |
| Hinweis auf Überschneidung | `warnings` |
