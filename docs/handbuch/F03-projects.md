# F3 – Projekte (Handbuch-Kapitel)

> **Steckbrief:** `docs/features/F03-projects.md` · **Pate:** Licheng Ou, Tingyu Li · **Stand:** 2026-11-30

## Dateien

| Datei | Wofür |
| --- | --- |
| `backend/timbertalk/features/projects/models.py` | Tabellen `Project` und `ProjectDraft`, Statuskonstanten sowie Eingabe- und Antwortklassen. |
| `backend/timbertalk/features/projects/service.py` | Geschäftslogik: Projekte suchen, anlegen, ändern, Status setzen, archivieren, S-03 (`get_project`, `get_customer`), Kunden-Gruppierung und Entwürfe (`confirm_draft`, `reject_draft`). |
| `backend/timbertalk/features/projects/api.py` | REST-Endpunkte unter `/api/projects`. |
| `backend/timbertalk/features/projects/tools.py` | Fünf KI-Werkzeuge nach S-09 / S-12 (`TOOLS` und `call_tool()`). |
| `backend/timbertalk/features/projects/test_projects.py` | Tests für Service, S-03 (mit und ohne F2), Endpunkte und alle Werkzeuge. |
| `frontend/features/projects/projects.js` | Reiter „Projekte“: Suche, Filter, Ansicht „Alle Projekte“ und „Nach Kunde“, Formular zum Anlegen/Bearbeiten, Statuswechsel und Archivieren. |
| `frontend/features/projects/customer-projects.js` | Liste der Projekte eines Kunden und der Baustein `renderCustomerProjects()`; dazu Statusnamen und Zeitraum-Text. |

Außerhalb der Feature-Ordner geändert:

| Datei | Was |
| --- | --- |
| `backend/timbertalk/features/accounts/permissions.py` | Recht `projects.manage` (Bereich „Projekte“); Standard: Admin, Chef, Meister, Verwaltung. |
| `backend/timbertalk/demo.py` | Beispielprojekte „Carport“, „Dachsanierung“, „Dachgaube“; Buchungen und Termine verweisen auf sie. Kann F2 Kunden anlegen (`create_customer`), entstehen auch die Kunden; sonst nimmt ein Beispielprojekt die nächste Kundennummer, an der kein anderer Name hängt. |
| `backend/tests/test_demo.py` | Prüft die Beispielprojekte. |
| `frontend/style.css` | Abschnitt „Projekte“ (Klassen `projects-…`). Formulare, Knöpfe und Meldungen sind die gemeinsamen Klassen. |
| `docs/handbuch.md` | Dateiliste und Reiter-Tabelle. |

Der Reiter benutzt die gemeinsamen Helfer: `getJson()`/`sendJson()` aus `shared/api.js`, `el()`,
`field()`, `messageBox()` aus `shared/dom.js` und `can()` aus `shared/session.js`.

## Endpunkte

Alle Endpunkte verlangen eine Anmeldung. „Recht“ nennt, was zusätzlich nötig ist.

| Methode und Adresse | Recht | Service-Funktion | Was sie tut |
| --- | --- | --- | --- |
| `GET /api/projects?text=&customer_id=&status=&include_archived=` | – | `list_projects()` | Sucht und filtert Projekte (standardmäßig ohne archivierte). Die Suche findet auch die Projektnummer, mit oder ohne „Nr.“. |
| `POST /api/projects` | `projects.manage` | `create_project()` | Legt ein neues Projekt zu einem Kunden an (ohne Kunde: 422). |
| `GET /api/projects/customers` | – | `list_customers()` | Liefert Kunden für die Auswahl im Frontend (aus F2 ohne archivierte, sonst aus vorhandenen Projekten). |
| `GET /api/projects/by-customer?include_archived=` | – | `list_customer_projects()` | Gruppiert alle Projekte je Kunde. |
| `GET /api/projects/{project_id}` | – | `get_project()` | Liefert ein einzelnes Projekt (sonst 404). |
| `PATCH /api/projects/{project_id}` | `projects.manage` | `update_project()` | Ändert die übergebenen Felder eines Projekts. Pflicht: `version`. |
| `PATCH /api/projects/{project_id}/status` | `projects.manage` | `set_project_status()` | Setzt den Status eines Projekts. Pflicht: `version`. |
| `POST /api/projects/{project_id}/archive` | `projects.manage` | `archive_project()` | Archiviert ein Projekt (`archived: true`) oder stellt es wieder her (`archived: false`). Pflicht: `version`. |

Jeder ändernde Endpunkt hat ein `summary`; unter diesem Namen steht er im Änderungsprotokoll
(F11), zum Beispiel „Projekt anlegen“.

Fehler aus dem Service werden in `api.py` über `_run()` übersetzt: `LookupError` → 404,
`OutdatedProjectError` → 409, sonstige `ValueError` → 422, jeweils mit deutschem Fehlertext.

Zusätzliche Service-Funktionen ohne eigenen Endpunkt (für andere Features):
- `get_project(session, project_id)` und `get_customer(session, customer_id)` für Team B (S-03) und F5.
- `list_projects_for_customer(session, customer_id)` für die Kundenliste in F2.
- `create_project_draft()`, `update_project_draft()`, `set_project_status_draft()`,
  `archive_project_draft()`, `confirm_draft()` und `reject_draft()` für F7 und `tools.py`.

## Tabellen

Alle Tabellennamen beginnen mit `projects_`.

| Tabelle | Spalten (wichtigste) | Verweist auf |
| --- | --- | --- |
| `projects_project` | `id` (Projektnummer), `customer_id`, `customer_name`, `name`, `site_address`, `status`, `start_date`, `duration_days`, `end_date`, `notes`, `archived`, `version` | `customer_id` (logischer Verweis auf F2) |
| `projects_draft` | `id`, `action`, `project_id`, `project_version`, `payload_json`, `status` | `projects_project` (optional bei `update`, `set_status`, `archive`) |

- Erlaubte Statuswerte: `angefragt`, `geplant`, `in_arbeit`, `abgeschlossen`, `abgerechnet`.
- Ohne Migrationen (`create_tables()` ändert bestehende Tabellen nicht): Wer einen früheren Stand
  dieses Features schon gestartet hat, dessen Tabellen fehlen `version` und `project_version`.
  Dann hilft, die Beispieldatenbank zu löschen oder die beiden `projects_`-Tabellen zu entfernen.

## Projektnummern

Die Nummer eines Projekts ist seine `id`: das Geschäftsjahr mit vier laufenden Stellen, z. B.
`20260001`.

- `_next_project_number()` nimmt die höchste Nummer des Geschäftsjahres plus 1, im neuen Jahr
  wieder `0001`. Archivierte Projekte zählen mit; gelöscht wird nie, also kommt keine Nummer
  zweimal. Nach `9999` Projekten in einem Jahr wird abgelehnt.
- Das Geschäftsjahr beginnt im Monat `FISCAL_YEAR_START_MONTH` (Januar) und heißt nach dem
  Kalenderjahr, in dem es beginnt.
- Maßgeblich ist der Tag des Anlegens (`today` in `create_project()`, sonst heute), nicht der
  geplante Beginn. Ein Entwurf bekommt seine Nummer erst in `confirm_draft()`.
- Gleichzeitiges Anlegen: `_insert_with_next_number()` schreibt mit „ON CONFLICT DO NOTHING“.
  Ist die Nummer gerade vergeben worden, passiert nichts, und die nächste wird versucht – ohne
  `rollback()`, damit der Entwurf in der Sitzung erhalten bleibt. Dieser Befehl kommt aus
  SQLAlchemy für SQLite.
- Die API nimmt keine Nummer an: `ProjectCreate` und `ProjectUpdate` haben kein Feld `id`.
- Projekte aus einem früheren Stand behalten ihre kleinen Nummern; neue zählen unabhängig davon.

## Zeitraum

- Sind `start_date` und `duration_days` angegeben, aber kein `end_date`, berechnet `service.py`
  `end_date = start_date + (duration_days - 1) Tage`. Gezählt werden Kalendertage.
- Passen alle drei Angaben nicht zusammen oder liegt das Ende vor dem Beginn, wird abgelehnt.
- Beim Ändern (`_merge_schedule()`) zählt, was sich wirklich ändert: Bei neuem Beginn oder neuer
  Dauer rückt das Ende nach, bei neuem Ende und gleicher Dauer rückt die Dauer nach. Ein
  unverändert mitgeschicktes Feld zählt nicht – deshalb darf die Oberfläche immer alle Felder
  senden.
- `projects.js` rechnet beim Ausfüllen genauso (`syncEndDate()`, `syncDuration()`). Wird das
  Ende geleert und ein Beginn steht da, leert der Reiter auch die Dauer – sonst rechnete der
  Service das Ende wieder aus.

## Längengrenzen

Projektname, Baustelle und Kundenname dürfen `SHORT_TEXT` (200) Zeichen haben, die Notiz
`LONG_TEXT` (2000). Geprüft wird in den Eingabeklassen (API: 422), noch einmal im Service (für
Werkzeuge, Entwürfe und andere Features) und über `maxlength` in den Feldern des Reiters.

## Ändern ohne halbe Stände

`update_project()` prüft zuerst alles (`_clean_changes()`, `_merge_schedule()`) und schreibt erst
dann. So bleibt nach einer abgelehnten Änderung nichts in der Sitzung zurück. Bleibt der Kunde
derselbe, wird er nicht erneut gegen F2 geprüft – Projekte eines archivierten Kunden lassen sich
also weiter ändern.

## Gleichzeitig arbeiten: die Versionsnummer

Jedes Projekt beginnt mit `version` 1; jede Änderung zählt eins weiter. Die Endpunkte zum Ändern
verlangen die Version, die der Mensch gesehen hat. `update_project()` schreibt in **einem**
Datenbankbefehl nur, wenn die Version noch stimmt (`UPDATE … WHERE version = …`); sonst entsteht
`OutdatedProjectError`. So können auch zwei gleichzeitige Anfragen nichts überschreiben.

Im Service ist `expected_version` freiwillig: Wer ohne sie ruft, ändert den aktuellen Stand.

Der Reiter lädt nach so einer Ablehnung neu und zeigt dann die Meldung. Im Formular bleiben die
Eingaben stehen; erneutes „Bearbeiten“ zeigt den neuen Stand (nach einer Rückfrage). Steht das
Projekt wegen Suche, Filter oder Archiv nicht mehr in der Liste, sagt die Meldung das dazu.

Damit man sich nicht selbst im Weg steht:

- **Sperren:** Solange eine Änderung unterwegs ist (`busy`), sind Statusauswahl, „Archivieren“
  und „Bearbeiten“ dieses Projekts gesperrt, ebenso „Speichern“, wenn es im Formular steht
  (`updateLocks()`). Beim Speichern sind außerdem „Neues Projekt“, „Abbrechen“, alle
  „Bearbeiten“-Knöpfe und die Felder des Formulars gesperrt.
- **Eigene Änderung:** `takeOver()` übernimmt die Antwort sofort in die Liste. Steht dasselbe
  Projekt auf demselben Stand im Formular, bekommt auch das Formular die neue Version (und den
  neuen Status). Beruht das Formular auf einem älteren Stand, bleibt es dabei, und Speichern wird
  abgelehnt.
- **Ungespeicherte Eingaben:** Weicht das Formular vom Stand beim Öffnen ab (`formValues()`),
  fragt ein Dialog nach, bevor „Neues Projekt“, „Bearbeiten“ oder „Abbrechen“ es verwerfen.

Eine Fehlermeldung in der Liste bleibt beim Scrollen oben sichtbar. Nach Statuswechsel, Archivieren und dem
Formular geht der Tastaturfokus zurück an die Stelle in der Liste (`focusArchiveButton()`,
`focusEditButton()`), weil die Liste dabei neu aufgebaut wird.

## Kunden

| Lage | Verhalten beim Speichern |
| --- | --- |
| F2 vorhanden, Kunde unbekannt | abgelehnt (`LookupError`) |
| F2 vorhanden, Kunde archiviert | abgelehnt, solange ein Projekt neu zu ihm kommt |
| F2 vorhanden | Der Name kommt immer aus F2. |
| Übergang ohne F2 | Eine Nummer hat nur einen Namen. Ein anderer Name wird abgelehnt (Groß- und Kleinschreibung zählt nicht); der Platzhalter „Kunde #4“ zählt nicht als Name. Berichtigen lässt sich ein Name, solange nur ein Projekt ihn trägt. |

„F2 vorhanden“ heißt: `customers/service.py` hat `get_customer()` und `list_customers()`
(`customers_from_f2_available()`). F3 benutzt von einem Kunden nur `id`, `name` und `archived`.
Der Übergangsweg kann entfernt werden, sobald F2 in `main` ist.

## Weg einer typischen Anfrage

Neues Projekt im Reiter „Projekte“ anlegen:

1. Der Zimmerer klickt auf „Neues Projekt“, wählt einen Kunden, trägt Name („Carport“), Baustelle
   („Potsdam“), Startdatum und Dauer ein und klickt auf „Projekt anlegen“.
2. `projects.js` sendet `POST /api/projects` über `sendJson()` aus `shared/api.js`.
3. `require("projects.manage")` prüft das Recht; dann ruft `create_project()` in `api.py`
   `service.create_project()` auf (über `_run()`).
4. Der Service prüft Kundennummer (über `customers/service.py`, sobald F2 aktiv ist), Name, Status
   und Zeitraum, berechnet das Enddatum, vergibt die Projektnummer und speichert die Zeile in
   `projects_project`.
5. Das neue `ProjectInfo` geht als JSON zurück. `projects.js` schließt das Formular, nennt in der
   Bestätigungsmeldung die Projektnummer zum Buchen und lädt Liste sowie Kundenansicht neu.

Derselbe Vorgang durch die KI: `call_tool(session, "projekt_anlegen", args)` in `tools.py` ruft
`service.create_project_draft()` auf. Das Projekt landet zuerst in `projects_draft` und entsteht
erst nach `service.confirm_draft(session, entwurf_id)`.

Der Reiter lädt neu, wenn man auf ihn oder in das Browser-Fenster zurückkehrt (`hashchange`,
`visibilitychange`), weil `app.js` jeden Reiter nur einmal aufbaut. So erscheinen Einträge von
anderen Geräten (LS-03) und neue Kunden. Eine verspätete Antwort überschreibt keine neuere
(`listRequest`, `overviewRequest`).

## Baustein für den Kunden-Reiter

```js
import { renderCustomerProjects } from "../projects/customer-projects.js";
renderCustomerProjects(container, customer.id); // dritter Wert: { includeArchived: true }
```

Er holt `GET /api/projects?customer_id=…` und zeigt Name, Baustelle, Zeitraum und Status. Wurde
inzwischen ein anderer Kunde angezeigt, verwirft er die verspätete Antwort. Die Ansicht „Nach
Kunde“ benutzt dieselbe Liste.

## Werkzeuge (S-09, S-12)

| Werkzeug | Art | Service-Funktion |
| --- | --- | --- |
| `projekt_suchen` | `lesen` | `list_projects(..., limit=10)` |
| `projekt_anlegen` | `entwurf` | `create_project_draft()` |
| `projekt_aendern` | `entwurf` | `update_project_draft()` |
| `projekt_status_setzen` | `entwurf` | `set_project_status_draft()` |
| `projekt_archivieren` | `entwurf` | `archive_project_draft()` |

`test_projects.py` prüft automatisch für jedes registrierte Werkzeug, dass `call_tool()` mit dem
hinterlegten `beispiel["args"]` genau `beispiel["ergebnis"]` zurückgibt – auf dem Beispielstand
aus `seed_example_data()` – und dass das Beispiel zu den Schemata passt.

`call_tool()` antwortet immer mit `status`:

| Fall | Antwort |
| --- | --- |
| Pflichtangabe fehlt | `rueckfrage` mit Feldname und Frage |
| Eingabe verstößt gegen `schema_ein` (Typ, Wertliste, unbekanntes Feld) | `fehler` „ungueltig“ mit Feldname (`schema_violation()`) |
| Der Service lehnt ab | `fehler` „ungueltig“ mit seiner Meldung |
| Werkzeug unbekannt | `fehler` „unbekannt“ |

Eine freiwillige Angabe mit dem Wert `null` gilt als nicht gemacht; innerhalb von `felder` leert
`null` bei `start`, `dauer_tage` und `ende` das Feld.

## Entwürfe

Ein Änderungsentwurf merkt sich die verlangten Änderungen und die Version des Projekts; das
Enddatum wird erst beim Bestätigen berechnet. Wurde das Projekt inzwischen geändert, lehnt
`confirm_draft()` ab (`OutdatedProjectError`) – der Entwurf bleibt offen und kann verworfen
werden. Ein neues Projekt bekommt seine Nummer erst beim Bestätigen. `confirm_draft()` speichert Aktion und Abschluss gemeinsam. Ein Entwurf lässt sich nur
einmal abschließen; schlägt die Aktion fehl, bleibt er offen.

## Abhängigkeiten zu anderen Features

- **Ruft auf (optional, über `service.py`):** `timbertalk.features.customers.service` (`get_customer`,
  `list_customers`), sobald Feature F2 diese Funktionen bereitstellt. Solange F2 noch leer ist,
  arbeitet F3 übergangsweise mit Kundennummer + optionalem Kundennamen.
- **Nutzt:** `accounts` (`require()` aus `deps.py`, Recht in `permissions.py`); die
  Beispieldaten in `demo.py` ruft `create_project()` auf.
- **Wird aufgerufen von:**
  - Team B / `bridge.py` (S-03): `get_project()`, `get_customer()`.
  - F2 (Kunden): `renderCustomerProjects()` im Frontend, `list_projects_for_customer()`,
    `list_customer_projects()`.
  - F4 (Stunden), F5 (Material/Preise), F9 (Rechnung), F12 (Planung): `get_project()`, `list_projects()`.
  - F7 (Entwürfe/Bestätigung): `confirm_draft()`, `reject_draft()`.

## Begriffe

| Begriff | Im Code |
| --- | --- |
| Projekt | `Project` (Tabelle `projects_project`), `ProjectInfo` (Antwort) |
| Projektnummer | `id`, vergeben von `_insert_with_next_number()` |
| Baustelle | `site_address` in der Tabelle, `baustelle` in `ProjectInfo` (nach S-03) |
| Projektstatus | `PROJECT_STATUSES` (`angefragt`, `geplant`, `in_arbeit`, `abgeschlossen`, `abgerechnet`) |
| Archivierung | `archived` (Flag statt Löschen) |
| Entwurf | `ProjectDraft` (Tabelle `projects_draft`) mit `confirm_draft()` und `reject_draft()` |
| Version | `version` (Änderungszähler), `OutdatedProjectError` („inzwischen geändert“) |
| Recht zum Ändern | `projects.manage` |
| Werkzeug | `Tool` in `tools.py` nach S-09 / S-12 |
