# F4 – Stunden buchen (Handbuch-Kapitel)

> **Steckbrief:** `docs/features/F04-hours.md` · **Pate:** offen · **Stand:** 2026-12-29

## Dateien

| Datei | Wofür |
| --- | --- |
| `backend/timbertalk/features/hours/models.py` | Tabellen `HoursBooking`, `HoursDraft`, Typ `DecimalText`; Eingaben `HoursIn`, `HoursChange`, `DayIn`; Antworten `HoursInfo`, `HoursSummary`, `ProjectSum`, `PersonSum`, `Suggestion`. |
| `backend/timbertalk/features/hours/service.py` | Vorschläge aus dem Kalender, buchen, Tag bestätigen, ändern, löschen, lesen, Summen; Pausen nach Arbeitszeitgesetz; Entwürfe für die KI-Werkzeuge. |
| `backend/timbertalk/features/hours/api.py` | Endpunkte unter `/api/hours`. |
| `backend/timbertalk/features/hours/tools.py` | KI-Werkzeuge nach S-09 (Schnittstelle S-13) mit eigenem Katalog `TOOLS` und `call_tool()`. |
| `backend/timbertalk/features/hours/test_hours.py` | Tests für Service, Endpunkte und Werkzeuge (jedes Werkzeug mit seinem Beispiel). |
| `frontend/features/bookings/sections/hours.js` | Abschnitt „Stunden“: Tag wählen, Vorschläge bestätigen, von Hand buchen, Woche mit „Ändern“ (Fenster) und „Löschen“, Summen je Projekt und je Mitarbeiter. |
| `frontend/features/bookings/project-choices.js` | Projekte für das Auswahlfeld, auch für „Material und Fahrten“ (F5): `loadProjectChoices()` verbindet `GET /api/projects` mit `GET /api/customers`, `projectPicker()` baut das Feld auf `shared/picker.js`. |

In gemeinsamen Dateien geändert:

| Datei | Änderung |
| --- | --- |
| `backend/timbertalk/features/accounts/permissions.py` | Rechte `hours.book_own`, `hours.view_all`, `hours.manage`. |
| `backend/timbertalk/features/planning/` | Termine haben eine freiwillige `project_id` (Feld „Projektnummer“ im Dialog). |
| `frontend/features/bookings/sections.js`, `frontend/style.css` | Abschnitt `hours` eingetragen (vor „Material und Fahrten“); Klassen `hours-…`. |

## Endpunkte

| Methode und Adresse | Recht | Service-Funktion | Was sie tut |
| --- | --- | --- | --- |
| `GET /api/hours/suggestions?day=` | `hours.book_own` | `suggestions()` | Termine dieser Person an dem Tag (ohne Abwesenheiten) mit vorgeschlagenen Stunden und `booked`. |
| `GET /api/hours?start=&end=&account_id=&project_id=` | angemeldet | `list_hours()` | Gebuchte Stunden (höchstens 62 Tage); ohne `hours.view_all` nur die eigenen. |
| `GET /api/hours/summary?start=&end=&account_id=&project_id=` | angemeldet | `summarize_hours()` | Summe gesamt, je Projekt und je Mitarbeiter (höchstens 366 Tage); sieht dasselbe wie die Liste. |
| `GET /api/hours/recent-projects` | angemeldet | `recent_projects()` | Die fünf Projektnummern, auf die dieses Konto zuletzt gebucht hat (auch für andere), die neueste zuerst. |
| `POST /api/hours` | `hours.book_own` | `book()` | Stunden buchen; mit `account_id` für andere (nur mit `hours.manage`). |
| `POST /api/hours/confirm-day` | `hours.book_own` | `confirm_day()` | Mehrere Vorschläge auf einmal – alle oder keiner. |
| `PUT /api/hours/{id}` | `hours.book_own` oder `hours.manage` | `update_hours()` | Tag, Stunden, Projekt, Text und Notiz ändern; eigene, fremde nur mit `hours.manage`. Die Person bleibt. |
| `DELETE /api/hours/{id}` | `hours.book_own` oder `hours.manage` | `delete_hours()` | Eigene Buchung löschen; fremde nur mit `hours.manage`. |

Fehler: `PermissionError` → 403, `LookupError` → 404, `ValueError` → 422. Eine fremde Buchung ohne
`hours.manage` gilt als „gibt es nicht“ (404), damit niemand fremde Nummern abtasten kann.
Wer beide Rechte nicht hat, kann auch seine alten Buchungen nur noch ansehen (`may_change()` in
`api.py`, sonst 403).

## Tabellen

| Tabelle | Spalten (wichtigste) | Verweist auf |
| --- | --- | --- |
| `hours_booking` | `account_id`, `work_date`, `hours` (Decimal als Text), `project_id`, `title`, `note`, `calendar_entry_id`, `created_by`, `created_at`, `updated_at` | `calendar_entry_id` → Termin in F8 (ohne Fremdschlüssel) |
| `hours_draft` | `action` (book, update, delete), `hours_id`, `payload_json`, `requested_by`, `status` (offen, bestaetigt, verworfen) | `hours_id` → `hours_booking` (ohne Fremdschlüssel) |

Die Grundversion speicherte Minuten in `hours_entry`. Diese Tabelle wird nicht mehr gelesen; weil
es noch keine Migrationen gibt, entsteht `hours_booking` beim Start von selbst neu.

## Stunden als Decimal

- `DecimalText` speichert ein `Decimal` als Text und liest es als `Decimal` zurück – SQLite kennt
  kein Decimal (Speichertyp aus Block 1). In der Datenbank steht z. B. `7.50`.
- `check_hours()` lässt nur Zahlen über 0 bis 16 mit höchstens zwei Nachkommastellen durch und
  gibt sie mit zwei Stellen zurück (7.5 → 7.50). Mehr Stellen werden abgelehnt, nicht gerundet.
- Summen rechnet nur `summarize_hours()` in `Decimal`. Die Oberfläche zeigt sie an und rechnet
  selbst nichts nach.
- `to_hours()`/`to_minutes()` und `minutes_per_day()` bleiben für das Stundenkonto (F14), das in
  Minuten rechnet.

## Wie der Vorschlag entsteht

1. `suggestions()` holt mit `planning.service.list_entries(session, tag, tag, person, view_all=False)`
   die Termine der Person an dem Tag und lässt Urlaub, krank und Berufsschule weg.
2. Mit Uhrzeit: `working_minutes()` = Ende − Beginn, ab 6 Stunden minus 30 Minuten, ab 9 Stunden
   minus 45 Minuten (Arbeitszeitgesetz §4). Ohne Uhrzeit: 8 Stunden.
3. `booked` ist wahr, wenn es für Person, Tag und Termin schon eine Buchung gibt.
   `_check_entry()` lehnt eine solche zweite Buchung ab – auch beim Ändern auf einen anderen Tag
   und wenn derselbe Termin in einem `confirm_day()` zweimal vorkommt.

## Weg einer typischen Anfrage: Buchung ändern

1. In `hours.js` tippt man bei einer Buchung auf „Ändern“; `openEdit()` füllt das Fenster
   (`<dialog class="hours-dialog">`). Beim Tippen prüft `updateEdit()` die Stunden und zeigt
   unter dem Feld, was nicht passt.
2. „Speichern“ schickt `PUT /api/hours/{id}` mit allen Feldern (`HoursChange`).
3. `api.update_hours()` ruft `service.update_hours()`. Diese holt die Buchung mit `_get_booking()`
   (eigene oder mit `hours.manage`), prüft mit `_checked_change()` und speichert.
4. Die Oberfläche lädt Tag und Woche neu: Liste über `GET /api/hours`, Summen über
   `GET /api/hours/summary`. Kommt eine ältere Antwort zu spät, verwirft `weekRequest` sie.

## KI-Werkzeuge (`tools.py`)

| Werkzeug | Art | Service-Funktion |
| --- | --- | --- |
| `stunden_abfragen` | lesen | `list_hours()`, `summarize_hours()` |
| `stunden_buchen` | entwurf | `book_draft()` |
| `stunden_aendern` | entwurf | `get_hours()`, dann `update_draft()` (nicht genannte Felder bleiben) |
| `stunden_loeschen` | entwurf | `delete_draft()` |

- `@werkzeug(...)` trägt Name, deutsche Beschreibung, Art, `schema_ein`, `schema_aus` und
  `beispiel` in den Katalog `TOOLS` ein – wie in F3 und F5, bis F7 den gemeinsamen Baustein bringt.
- `call_tool(session, name, args, caller)` antwortet immer mit `status`: `ok`, `rueckfrage` (fehlende
  Angabe) oder `fehler` mit Code `unbekannt`, `ungueltig` oder `verboten`.
- `Caller` sagt, wer fragt, mit `view_all` und `may_manage` aus F10. Anders als bei Projekten
  braucht das F4: Ein Geselle sieht und bucht nur seine eigenen Stunden.
- Schreibende Werkzeuge prüfen alles wie die Endpunkte und legen dann nur einen `HoursDraft` an.
  `confirm_draft(session, id, person, may_manage)` führt ihn aus – erneut geprüft, mit den Rechten
  der bestätigenden Person; schlägt das fehl, bleibt der Entwurf offen. `discard_draft()` verwirft.
- Die Beispiele laufen im Test auf dem Stand `example_data` (oben in `tools.py` beschrieben);
  `test_jedes_werkzeug_liefert_sein_dokumentiertes_beispiel` vergleicht das Ergebnis genau.

## Abhängigkeiten zu anderen Features

- F2 und F3, nur im Frontend: `project-choices.js` holt Kunden und Projekte über deren API.
- F8 `planning`: `service.list_entries()`, `models.ABSENCE_KINDS`.
- Benutzt wird F4 von F14 `employees` über `service.minutes_per_day()` (gebuchte Minuten je Tag
  über einen beliebig langen Zeitraum, für das Stundenkonto) und `to_hours()`/`to_minutes()`.
- F10 `accounts`: `service.list_people()`, `deps.require()`, `deps.can()`, `deps.current_account`.

## Begriffe

| Begriff | Im Code |
| --- | --- |
| Stundenbuchung | `HoursBooking` (`hours_booking`) |
| Vorschlag aus dem Kalender | `Suggestion` |
| Tag bestätigen | `confirm_day()` |
| Summen je Projekt / je Mitarbeiter | `HoursSummary`, `ProjectSum`, `PersonSum` |
| Werkzeug, Entwurf | `Tool`, `HoursDraft` |
| Aufrufer eines Werkzeugs | `Caller` |
