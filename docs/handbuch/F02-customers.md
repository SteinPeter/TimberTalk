# F2 – Kunden (Handbuch-Kapitel)

> **Steckbrief:** `docs/features/F02-customers.md` · **Pate:** noch mit Peter/Anton zu klären · **Stand:** 2026-11-25
> (Tabelle, Service, Endpunkte, Demo-Datensatz und S-11-Vorbereitung mit Tests; Reiter mit
> Formularen und Dialogen, Speichern ausgeschaltet; Registrierung der KI-Werkzeuge folgt)

## Dateien

| Datei | Wofür |
| --- | --- |
| `backend/timbertalk/features/customers/models.py` | Tabelle `Customer`; Eingaben `CustomerInput` (Anlegen) und `CustomerUpdate` (Ändern) mit Kundenart und Höchstlängen; Antwort `CustomerRead` (ohne `search_text`) |
| `backend/timbertalk/features/customers/service.py` | Prüfen, Anlegen, Lesen, Suchen, Bearbeiten, Archivieren, Wiederherstellen, Löschen, CSV-Export; Fehler `CustomerError` |
| `backend/timbertalk/features/customers/api.py` | Endpunkte unter `/api/customers`; übersetzt `CustomerError` in HTTP-Statuscodes |
| `backend/timbertalk/features/customers/demo.py` | Demo-Datensatz (LD-09): zehn erfundene Kunden, `load_demo_customers()` und Befehl zum Laden in eine eigene Datei |
| `backend/timbertalk/features/customers/tools.py` | S-11-Vorbereitung: übersetzt Werkzeug-Eingaben auf den Service, prüft ohne Speichern; kein Katalog, keine Registrierung |
| `backend/timbertalk/features/customers/test_customers.py` | Tests für Service, Endpunkte, Demo-Datensatz, Export und `tools.py` mit erfundenen Daten; Anmeldung (401), Protokoll-Namen (`summary`); Regelprüfungen am Quelltext von `customers.js` (nur `getJson`/`sendJson`, `innerHTML` nur fest, Schreiben nur mit `sendJson`, Längen, Pflicht und E-Mail-Muster wie im Backend) |
| `frontend/features/customers/customers.js` | Reiter „Kunden“: Liste mit Suche, Schalter „Archivierte zeigen“, Kundendaten, Knopf „Als CSV exportieren“; Formular Anlegen/Bearbeiten, Dialoge Archivieren/Wiederherstellen/Löschen; Speichern über `sendChange()` → `sendJson()` |

## Der Reiter

Abfragen laufen nur über `shared/api.js`: Lesen mit `getJson()`, Schreiben mit
`sendJson(method, path, body)`. Beide schicken das Anmelde-Cookie mit; bei 401 lädt `api.js` die
Seite neu und zeigt die Anmeldung. Eigene CSS-Klassen: `customers-dialog` (Formular und
Rückfragen) und `customers-type` (Kundenart). Der Reiter benutzt die
gemeinsamen Klassen aus `style.css` wie die anderen Reiter: `button` für die Hauptaktion („Neuer
Kunde“, „Kunde anlegen“, „Archivieren“ …), `button-quiet` für alle anderen Knöpfe, `form`,
`form-field` (Beschriftung und Feld wie `field()` in `shared/dom.js`; die Meldung steht darunter,
aber außerhalb des `<label>` und ist über `aria-describedby` verknüpft – so liest ein Screenreader
nur „E-Mail“ als Feldnamen),
`form-check` für Häkchen und Auswahl, `form-hint` für Meldungen am Feld, `form-actions` für
Knopfreihen und `form-message` für Fehler im Dialog; dazu `hint`, `empty`, `status`. Ohne
gemeinsame Klasse bleibt `<details>`.

- **Liste:** `GET /api/customers` über `getJson()`. Jeder Kunde ist ein `<details>`: die Zeile
  zeigt Name und Ort, aufgeklappt die Daten als `<dl class="status">` und die Aktionen.
- **Suche:** sucht 250 ms nach dem letzten Tastendruck (`SEARCH_DELAY`). Jede Suche hat eine
  Nummer; eine verspätete ältere Antwort wird verworfen.
- **Export:** ein Knopf. `downloadExport()` legt kurz einen unsichtbaren Link mit `download` auf
  `/api/customers/export.csv` an (mit `API_BASE` aus `config.js`) und klickt ihn. Der Browser lädt
  die Datei; das ist keine `fetch`-Abfrage.
- **Felder:** `FIELDS` sagt je Feld: Beschriftung, Kundenart (`types`), Pflicht (`required`) und
  Höchstlänge (`max`, wie in `models.py`), beim E-Mail-Feld auch den Platzhalter
  `name@example.com`. Anzeige, Formular und Prüfung nutzen dieselbe Liste.
- **E-Mail:** freiwillig. Ist sie ausgefüllt, prüft `validateCustomer()` sie mit `EMAIL_PATTERN` –
  demselben Muster wie `EMAIL_PATTERN` in `service.py` (ein Test vergleicht beide): genau ein `@`,
  davor etwas; danach mindestens zwei durch Punkte getrennte, nicht leere Teile; keine Leerzeichen
  und keine spitzen Klammern. Beim Bearbeiten wird eine **unveränderte** gespeicherte Adresse
  nicht geprüft (`storedEmail`); ist sie ungültig (aus der Zeit vor der Prüfung), steht sofort
  der Hinweis `STORED_EMAIL_NOTICE` am Feld, und Speichern bleibt möglich.
- **Formular** (`openCustomerForm`): ein `<dialog>` mit Kundenart als Auswahl (Privatkunde/Firma);
  es zeigt nur die Felder dieser Art. `validateCustomer()` prüft bei jeder Eingabe; Meldungen
  erscheinen unter dem Feld, sobald jemand hineingetippt oder „Speichern“ versucht hat. Solange
  etwas fehlt, ist der Knopf gesperrt. Esc oder „Abbrechen“ schließt ohne Änderung.
- **Dialoge** (`openConfirmDialog`): Archivieren und Wiederherstellen fragen einmal nach;
  „Endgültig löschen“ (nur bei archivierten Kunden) braucht zusätzlich das Häkchen
  „Ja, ich möchte diesen Kunden endgültig löschen.“. „Abbrechen“ hat jeweils den Fokus.
- **Schreiben** (`sendChange(action, id, body)`): der einzige Weg für Änderungen. Methode und
  Adresse stehen in `ACTIONS`; abgeschickt wird mit `sendJson()`. Ist `WRITE_ENABLED` aus, wirft
  die Funktion sofort einen Fehler – es geht keine Abfrage hinaus. Sonst prüft `confirmsChange()`
  die Antwort: Anlegen/Bearbeiten
  müssen jeden gesendeten Wert zurückgeben, Archivieren `archived: true`, Wiederherstellen
  `archived: false`, Löschen eine leere Antwort (204). Nur dann schließt der Dialog und oben
  erscheint „… wurde gespeichert/archiviert/…“. Sonst bleibt er offen mit einer Meldung aus
  `errorMessage()`: „Nicht gespeichert: “ und der deutsche Text des Servers, ohne Text ein Satz zum
  Statuscode (403, 404, 409, 422); dazu „ausgeschaltet“ und „unbestätigt“.
- **`WRITE_ENABLED`** ist `true`. Der Test `test_schreiben_nur_an_wenn_shared_api_js_sendjson_hat`
  schlägt fehl, wenn `shared/api.js` kein `sendJson(method, path, body)` mehr anbietet.
- `validateCustomer`, `confirmsChange` und `errorMessage` sind zusätzlich exportiert, damit sie
  sich im Browser prüfen lassen; `app.js` nutzt nur `id`, `title` und `render`.
- Alle Daten kommen mit `textContent` oder als `value` in die Seite; `innerHTML` steht nur einmal,
  für das feste Gerüst. Ein Name wie `<b>Test</b>` erscheint als Text.

## Endpunkte

| Methode und Adresse | Service-Funktion | Was sie tut |
| --- | --- | --- |
| `GET /api/customers?q=&include_archived=` | `read_customers()` | Liste und Suche, ohne archivierte |
| `GET /api/customers/export.csv?include_archived=` | `export_customers_csv()` | CSV-Datei `kunden.csv` zum Herunterladen |
| `GET /api/customers/{customer_id}` | `read_customer()` | Ein Kunde, mit `customers.manage` auch archiviert und mit Notiz |
| `POST /api/customers` | `create_customer()` | Anlegen → 201 |
| `PATCH /api/customers/{customer_id}` | `update_customer()` | Mitgeschickte Felder ändern |
| `POST /api/customers/{customer_id}/archive` | `archive_customer()` | Archivieren |
| `POST /api/customers/{customer_id}/restore` | `restore_customer()` | Wiederherstellen |
| `DELETE /api/customers/{customer_id}` | `delete_customer()` | Endgültig löschen, nur archivierte ohne Projekte → 204 |

Fehler: `nicht_gefunden` → 404, `ungueltig` → 422, `nicht_archiviert` und `hat_projekte` → 409, jeweils mit der
deutschen Meldung als Text: `{"detail": "Kunde 4 gibt es nicht."}` – so zeigt `shared/api.js` sie
an. Falsche Kundenart oder zu lange Texte → 422 von FastAPI.

Anmeldung: `main.py` hängt `require_login` an den Router; ohne Anmeldung antwortet jeder
Endpunkt, auch `export.csv`, mit 401. Rechte (Steckbrief D11), geprüft mit
`require(…)` aus `accounts/deps.py`, sonst 403: Sehen darf jede angemeldete Person, Notizen (sonst `note: null`) und archivierte Kunden (sonst 404) nur mit `customers.manage`. `customers.manage` (anlegen, ändern, archivieren, wiederherstellen): Admin, Chef, Meister, Verwaltung. `customers.export`: Admin, Chef, Verwaltung. `customers.delete`: Admin, Chef.
Der Reiter blendet Knöpfe und „Archivierte zeigen“ ohne Recht mit `can(…)` aus `shared/session.js` aus.

Änderungsprotokoll (F11): Die ändernden Endpunkte haben `summary` – „Kunde anlegen“, „Kunde
bearbeiten“, „Kunde archivieren“, „Kunde wiederherstellen“, „Kunde löschen“; der Bereich ist der
Tag „Kunden“.
`export.csv` steht in `api.py` vor `/{customer_id}`, damit es nicht als Kundennummer gilt.
Wegen `Depends(...)` im Parameter steht oben in `api.py` `# ruff: noqa: B008`.

## Service-Funktionen

| Funktion | Was sie tut |
| --- | --- |
| `check_customer_input(data, check_email=True)` | Entfernt Leerzeichen und prüft die Pflicht: Nachname (privat) bzw. Firmenname (Firma); eine angegebene E-Mail muss zu `EMAIL_PATTERN` passen („Die E-Mail-Adresse ist ungültig …“ → 422). `check_email=False` lässt die E-Mail aus. Speichert nichts. |
| `create_customer(session, data)` | Prüft, holt die Nummer über `_next_customer_id()`, bildet Anzeigename und Suchtext, speichert. Ist die Nummer inzwischen vergeben, weil jemand gleichzeitig einen Kunden anlegt (`IntegrityError`), versucht es die Funktion mit der nächsten Nummer erneut, höchstens `CREATE_ATTEMPTS`-mal. |
| `_next_customer_id(session)` | Nächste Kundennummer: größer als die höchste vorhandene, die höchste je vergebene (`sqlite_sequence`, nur mit AUTOINCREMENT) und die höchste Kundennummer eines Projekts (`_highest_project_customer_id`, über `projects.service.list_projects(include_archived=True)`; Import in der Funktion gegen einen Import-Kreis). |
| `get_customer(session, customer_id)` | Ein Kunde, auch archiviert; unbekannte Nummer → `None` (für andere Features). |
| `require_customer(session, customer_id)` | Wie `get_customer`, aber unbekannte Nummer → `CustomerError` `nicht_gefunden` (für die API). |
| `list_customers(session, query=None, include_archived=False)` | Kunden alphabetisch, ohne archivierte; `query` sucht wortweise im Suchtext. |
| `check_customer_update(session, customer_id, changes)` | Wie sähe der Kunde nach der Änderung aus? Prüft alles, die E-Mail aber nur, wenn sie sich ändert – eine alte ungültige Adresse sperrt keine anderen Änderungen. Speichert nichts (Vorschau). |
| `update_customer(session, customer_id, changes)` | Ändert nur mitgeschickte Felder: prüft über `check_customer_update`, speichert dann. |
| `read_customer` / `read_customers` | Wie `require_customer` / `list_customers`, aber für die API: ohne `sees_all` (Recht `customers.manage`) keine archivierten Kunden und `note` = `None`. |
| `archive_customer` / `restore_customer` | Setzt bzw. löscht das Kennzeichen `archived`. |
| `delete_customer(session, customer_id)` | Löscht endgültig – nur archivierte Kunden ohne Projekte. `_count_projects()` zählt sie über `projects.service.list_projects_for_customer(include_archived=True)`. |
| `export_customers_csv(session, include_archived=False, sees_all=True)` | CSV als Bytes: Semikolon, UTF-8 mit BOM, Spalten aus `EXPORT_COLUMNS`; `_safe_cell` setzt `'` vor Werte, die mit `= + - @` (oder Tab/CR) beginnen. |

Fachliche Fehler sind `CustomerError` mit `code`: `ungueltig`, `nicht_gefunden`,
`nicht_archiviert`, `hat_projekte`; in `tools.py` zusätzlich `offen` (noch nicht festgelegt, z. B. `name` ändern). Falsche Kundenart oder zu lange Texte weist schon pydantic beim Bau von
`CustomerInput`/`CustomerUpdate` ab (`ValidationError`).

## Tabellen

| Tabelle | Spalten (wichtigste) | Verweist auf |
| --- | --- | --- |
| `customer` | `id` (ganze Zahl, mit `sqlite_autoincrement`: nie zweimal vergeben), `customer_type`, `name`, `company_name`, `first_name`, `last_name`, `street`, `zip`, `city`, `phone`, `email`, `note`, `search_text`, `archived`, `created_at`, `updated_at` | – (F3 `projects_project.customer_id` verweist hierher) |

`name` und `search_text` bildet nur der Service. Bankdaten werden nicht gespeichert.

## Weg einer typischen Anfrage

Archivierten Kunden löschen: `DELETE /api/customers/4`

1. `require_login` prüft die Anmeldung (sonst 401). FastAPI findet über den `router` aus `api.py`
   die Funktion `delete_customer` und gibt ihr über `Depends(get_session)` eine Datenbank-Sitzung.
2. `api.py` ruft über `_run` die Funktion `service.delete_customer(session, 4)`.
3. Der Service holt Kunde 4 aus der Tabelle `customer`. Ist er nicht archiviert, wirft er
   `CustomerError("nicht_archiviert", …)`; `_run` macht daraus 409 mit Meldung.
4. Sonst löscht er die Zeile; die API antwortet 204 ohne Inhalt. Die Middleware des
   Änderungsprotokolls schreibt „Kunde löschen“, „Nr. 4“ und das angemeldete Konto.

Andere Features lesen ohne HTTP: F3 ruft `customers.service.get_customer(session, 4)` und bekommt
einen `Customer` mit `id` und `name` – oder `None`.

Suche: `list_customers(session, query="Müller Musterstadt")` macht daraus mit `casefold()` die
Wörter `müller` und `musterstadt`. Jedes Wort muss in `search_text` vorkommen
(`contains(…, autoescape=True)`, damit `%` und `_` keine Platzhalter sind). Sortiert wird danach in
Python nach `name.casefold()`, damit Umlaute und Kleinschreibung richtig einsortiert werden.

## Demo-Datensatz (`demo.py`)

`DEMO_CUSTOMERS` ist eine feste Liste mit zehn erfundenen Kunden (PLZ `00…`, Telefon `0000…`,
E-Mail unter `example.*`). `load_demo_customers(session)` legt sie in dieser Reihenfolge über
`create_customer()` an und archiviert die mit `archived: True` – nur in eine Datenbank ohne Kunden,
sonst `DemoRefused`. Gleiche Reihenfolge ergibt in jeder leeren Datenbank dieselben Nummern.

Befehl (im Ordner `backend/`): `uv run python -m timbertalk.features.customers.demo data/demo.db`.
`main()` prüft das Ziel mit `demo_database_url()`: nicht `data/timbertalk.db` (`REAL_DATABASE`),
nur Dateien mit `.db`. Dann legt es die Tabellen an und lädt. Vorführen:
`TIMBERTALK_DATABASE_URL=sqlite:///data/demo.db uv run timbertalk`. Der gemeinsame
Beispielbetrieb in `backend/timbertalk/demo.py` enthält noch keine Kunden (Steckbrief D12).

## S-11-Vorbereitung (`tools.py`)

Nur Übersetzung und Prüfung, kein Katalog (S-09), keine Bestätigung (S-10), nichts registriert.
`load_features()` lädt diese Datei nicht; sie wird erst über S-09 angeschlossen.

| Funktion | Werkzeug (S-11 v0.1) | Was sie tut |
| --- | --- | --- |
| `S11_FIELDS` | `kunde_anlegen`, `kunde_aendern` | `strasse`→`street`, `plz`→`zip`, `ort`→`city`, `telefon`→`phone`, `email`→`email` |
| `changes_from_s11(fields)` | `kunde_aendern` | `felder` → `CustomerUpdate`; leere, unbekannte Felder → `ungueltig`, `name` → `offen` (D10) |
| `search_customers(session, text)` | `kunde_suchen` | `list_customers(query=text)`, ohne archivierte |
| `preview_customer_change(session, id, fields)` | `kunde_aendern` | `check_customer_update()` – Vorschau, speichert nichts |
| `preview_customer_archive(session, id)` | `kunde_archivieren` | `require_customer()` – prüft, speichert nichts |

`kunde_anlegen` ist nicht vorbereitet: S-11 v0.1 kennt nur `name`, das Modell unterscheidet
Privat/Firma (Steckbrief D9).

## Abhängigkeiten zu anderen Features

F2 ruft keine anderen Features auf. Es nutzt die gemeinsame Infrastruktur: Anmeldung
(`require_login` aus `accounts`, über `main.py`), Änderungsprotokoll (`audit`-Middleware, über
`summary`) und `getJson()`/`sendJson()` aus `frontend/shared/api.js`.

Andere erwarten von F2 (aus den noch nicht gemergten Branches von F3): `get_customer(session, id)`
und `list_customers(session)` mit `id` und `name`. Offen und noch nicht angeschlossen:

- **S-09** (gemeinsamer Werkzeugkatalog, `drafts`): Registrierung von `kunde_suchen`,
  `kunde_anlegen`, `kunde_aendern`, `kunde_archivieren` – Pflicht im Arbeitspaket, noch offen.
- **S-10** (Bestätigung von Entwürfen): wird nicht in F2 nachgebaut; nach Bestätigung wären
  `update_customer()` bzw. `archive_customer()` aufzurufen.
- **S-11** (Entwurf v0.1): Eingaben in `tools.py` vorbereitet; `kunde_anlegen` offen (D9).
- **DSGVO:** Löschbar sind nur archivierte Kunden ohne Projekte; die offenen Fragen stehen im
  Steckbrief unter „Datenschutz“.

## Begriffe

| Begriff | Im Code |
| --- | --- |
| Privatkunde / Firma | `customer_type` = `private` / `business` |
| Anzeigename | `name` |
| Archivieren | `archived = True` |
| Suchtext | `search_text` |
| Demo-Datensatz | `demo.DEMO_CUSTOMERS`, `load_demo_customers()` |
| Vorschau (prüfen ohne Speichern) | `check_customer_input()`, `check_customer_update()`, `preview_…()` |
