# F12 – Planung: Kalender und Gantt (Handbuch-Kapitel)

<!-- Umsetzung des Features F12/S-16. Das bestehende Kalender-Feature F8 wird erweitert. -->

> **Steckbrief:** `docs/features/F12-planning.md` · **Pate:** Licheng Ou · **Stand:** 2026-12-31

## Zweck

F12 ergänzt den Kalender um eine einfache Projektplanung. Aktive Projekte erscheinen
automatisch im Gantt-Bereich. Ein Projekt kann über die Oberfläche verschoben, verlängert
oder verkürzt werden. Zusätzlich gibt es eine Tagesübersicht mit den heutigen Terminen und
der Zahl der offenen Projekte. Die bestehende Kalenderlogik bleibt für Termine, Personen,
Fahrzeuge, Maschinen und Doppelbelegungen zuständig.

## Dateien

| Datei | Wofür |
| --- | --- |
| `backend/timbertalk/features/planning/models.py` | Kalender-, Ressourcen-, Urlaubs-, Gantt- und Tagesübersicht-Modelle. |
| `backend/timbertalk/features/planning/service.py` | Termine, Überschneidungswarnungen, Gantt-Zeiträume, Verschieben, Tagesübersicht, Ressourcen und iCalendar. |
| `backend/timbertalk/features/planning/api.py` | HTTP-Schnittstelle unter `/api/planning`; Rechte und Fehlerübersetzung. |
| `backend/timbertalk/features/planning/tools.py` | S-09-Werkzeuge `termin_anlegen`, `termin_verschieben`, `gantt_anzeigen`, `gantt_verschieben` und `tagesuebersicht`. |
| `backend/timbertalk/features/planning/test_f12.py` | Prüft automatische Gantt-Aufnahme, Verschieben/Verlängern, Tagesübersicht und Doppelbelegung. |
| `frontend/features/planning/planning.js` | Kalender-Reiter mit Tag/Woche/Monat, Gantt-Bereich, Tageshinweis und Terminverwaltung. |
| `frontend/features/planning/dialog.js` | Dialog für das Anlegen und Ändern von Terminen. |
| `frontend/features/planning/requests.js` | Darstellung von Urlaubsanträgen im Dashboard. |
| `frontend/features/planning/ical.js` | Kalender-Abo-Link für iCalendar-kompatible Programme. |

## Endpunkte für Kalender und Gantt

| Methode und Adresse | Recht | Service-Funktion | Was sie tut |
| --- | --- | --- | --- |
| `GET /api/planning/kinds` | angemeldet | `kinds()` | Terminarten für das Formular liefern. |
| `GET /api/planning/people` | angemeldet | `visible_people()` | Sichtbare Mitarbeitende liefern. |
| `GET /api/planning/entries?start=&end=&account_id=` | angemeldet | `list_entries()` | Termine des Zeitraums lesen. |
| `POST /api/planning/entries` | `calendar.dispatch` | `create_entry()` | Termin mit Personen/Ressourcen anlegen. |
| `PUT /api/planning/entries/{entry_id}` | `calendar.dispatch` | `update_entry()` | Termin verschieben, verlängern oder Zuordnung ändern. |
| `DELETE /api/planning/entries/{entry_id}` | `calendar.dispatch` | `delete_entry()` | Termin löschen. |
| `GET /api/planning/gantt?start=&end=` | angemeldet | `gantt()` | Aktive Projekte mit automatisch berechnetem Zeitraum lesen. |
| `PATCH /api/planning/gantt/projects/{project_id}` | `calendar.dispatch` | `move_project()` | Start/Ende oder Dauer mit Versionsprüfung ändern. |
| `GET /api/planning/today?day=` | angemeldet | `today_overview()` | Termine des Tages und offene Projekte lesen. |

Die übrigen Kalender-Endpunkte für Fahrzeuge/Maschinen, Urlaubsanträge und iCalendar bleiben
unter demselben Prefix verfügbar: `/resources`, `/requests`, `/ical-link` und `/ical/{token}.ics`.

## Tabellen

| Tabelle | Wichtige Felder | Verweist auf |
| --- | --- | --- |
| `planning_entry` | `title`, `kind`, `start_date`, `end_date`, Uhrzeiten, Ort, Notiz, `project_id`, `created_by` | Projekt-ID wird über den Projekt-Service geprüft |
| `planning_assignment` | `entry_id`, `account_id` | `planning_entry`; Kontonummer aus F10 |
| `planning_resource` | `name`, `category`, `active`, `rate_per_km` | – |
| `planning_resource_assignment` | `entry_id`, `resource_id` | `planning_entry`, `planning_resource` |
| `planning_absence_request` | Person, Zeitraum, Status, Entscheidung und erzeugter Termin | Termin in `planning_entry` |
| `planning_ical_token` | `account_id`, gehashter Token, Erzeugungszeit | – |

Die Tabellen anderer Features werden nicht direkt angesprochen. Namen von Mitarbeitenden
kommen über `accounts.service.list_people()`, Projekte über `projects.service`.

## Wie der Gantt-Zeitraum entsteht

`service.gantt()` liest die aktiven Projekte über den Projekt-Service. Der Projektstart kommt
aus `start_date`; das Ende wird aus einem vorhandenen Projektende beziehungsweise aus der
Projektdauer berechnet. Jeder Eintrag enthält Projekt-ID, Name, Kundenname, Status,
Versionsnummer und die zugeordneten Personen. Ein neues Projekt ist deshalb ohne zusätzlichen
Planungsschritt im Gantt sichtbar.

`PATCH /api/planning/gantt/projects/{project_id}` akzeptiert `start_date`, `end_date` oder
`duration_days` sowie die aktuelle `version`. Bei einer veralteten Versionsnummer wird die
Änderung abgelehnt, damit eine ältere Oberfläche keine neuere Planung überschreibt. Nach
erfolgreicher Änderung lädt die Oberfläche den Gantt-Bereich neu.

## Weg einer typischen Anfrage

Eine Person klickt im Kalender auf „→ 1 Tag“ bei einem Projekt:

1. `planning.js` berechnet den neuen Start- und Endtag und verwendet die im Gantt gelesene Versionsnummer.
2. Die Oberfläche sendet `PATCH /api/planning/gantt/projects/{project_id}`.
3. `api.move_project()` prüft `calendar.dispatch` und ruft `service.move_project()` auf.
4. Der Service prüft Projekt und Version, berechnet den neuen Zeitraum und speichert ihn über den Projekt-Service.
5. Die aktualisierte Antwort enthält die neue Version; `planning.js` lädt danach `GET /api/planning/gantt`.

## Kalender und Doppelbelegung

Beim Anlegen oder Ändern eines Termins werden Personen und Ressourcen geprüft. `_warnings()`
findet Termine mit überschneidendem Zeitraum. Die Buchung wird gespeichert, aber die Antwort
enthält deutsche `warnings`; dadurch wird eine Doppelbelegung sichtbar, ohne den Nutzer
unbemerkt zu blockieren. Termine können einen Projektbezug (`project_id`) tragen, sodass die
Arbeitszeit später dem Projekt zugeordnet werden kann.

Die Oberfläche bietet Tag-, Wochen- und Monatsansicht, Filter nach Terminart, Ziehen auf einen
anderen Tag beziehungsweise eine andere Zeile und „Rückgängig“. Fahrzeuge und Maschinen werden
als eigene Ressourcenzeilen angezeigt. Die Tagesübersicht zeigt zusätzlich die heutigen
Termine und die Anzahl noch offener Projekte.

## Werkzeuge (S-09)

`planning/tools.py` registriert fünf Werkzeuge mit deutscher Beschreibung, JSON-Schema und
Beispiel:

- `termin_anlegen` legt einen Termin an und gibt Termin plus Überschneidungswarnungen zurück.
- `termin_verschieben` ändert Zeitraum und Personen eines bestehenden Termins.
- `gantt_anzeigen` liefert Projekte mit ihrem automatisch berechneten Zeitraum.
- `gantt_verschieben` verschiebt oder verlängert einen Projektbalken mit Versionsprüfung.
- `tagesuebersicht` liefert Termine und offenen Projektstand für einen Tag.

Fehlende Pflichtfelder werden als Rückfrage ausgegeben; unbekannte oder ungültige Eingaben
werden als deutscher Fehler zurückgegeben.

## Abhängigkeiten zu anderen Features

- F2/F3: Projekte und Kunden liefern Projektname, Kundendaten und Status.
- F4: Termine können über `project_id` mit Arbeitszeit verknüpft werden.
- F5/F14: Fahrzeuge, Maschinen und weitere Buchungen nutzen dieselben Ressourcen- und Kalenderdaten.
- F10: `calendar.view_all`, `calendar.dispatch`, `calendar.request_absence` und `calendar.approve_absence` steuern die Aktionen.
- Benachrichtigungen: Änderungen und Urlaubsentscheidungen können Mitteilungen erzeugen.
- F15: Feiertage werden in der Kalenderansicht zusätzlich geladen und angezeigt.

## Begriffe

- **Gantt-Item:** Ein Projektbalken mit Start, Ende, Status und Versionsnummer.
- **Versionsprüfung:** Schutz gegen das Überschreiben einer zwischenzeitlich geänderten Planung.
- **Doppelbelegung:** Überschneidung zweier Termine derselben Person oder Ressource; sie wird als Warnung zurückgegeben.
- **Tagesübersicht:** Termine eines Tages plus Anzahl der offenen Projekte.
- **Ressource:** Fahrzeug oder Maschine, die wie eine Person einem Termin zugeordnet wird.
