# F9 – Rechnung (Handbuch-Kapitel)

<!-- Umsetzung des Features F9/S-15. Das Kapitel beschreibt den aktuellen Code-Stand. -->

> **Steckbrief:** `docs/features/F09-invoices.md` · **Pate:** Licheng Ou · **Stand:** 2026-12-31

## Zweck

F9 berechnet aus den bestätigten Stunden-, Material- und Fahrtbuchungen eines Projekts
einen Rechnungsentwurf. Die Berechnung erfolgt mit `Decimal` und wird auf Cent gerundet.
Der Entwurf kann geprüft und über die Oberfläche angepasst werden. Erst eine ausdrückliche
Bestätigung schreibt die Rechnung mit einer fortlaufenden Nummer fest. Eine festgeschriebene
Rechnung wird nicht mehr bearbeitet; bei einem Fehler wird sie storniert und eine
Korrekturrechnung angelegt.

## Dateien

| Datei | Wofür |
| --- | --- |
| `backend/timbertalk/features/invoices/models.py` | Tabellen `invoices_invoice` und `invoices_line` sowie API-Eingaben und -Antworten. |
| `backend/timbertalk/features/invoices/calculation.py` | Holt abrechenbare Positionen über F4/F5, wendet Ausblendungen und Gruppierungen an und berechnet Netto, USt, Brutto und Zahlbetrag. |
| `backend/timbertalk/features/invoices/service.py` | Prüft das Projekt, erstellt Vorschau und Entwurf, schreibt fest, erzeugt PDF/XML und verarbeitet Storno. |
| `backend/timbertalk/features/invoices/api.py` | HTTP-Schnittstelle unter `/api/invoices`; Rechte werden über F10 geprüft. |
| `backend/timbertalk/features/invoices/tools.py` | S-09-Werkzeuge: `rechnung_vorschau`, `rechnung_entwurf_anlegen`, `rechnung_freigeben`, `rechnung_stornieren` und `rechnung_e_rechnung`. |
| `backend/timbertalk/features/invoices/test_invoices.py` | Prüft Kostenabgleich, Abschlag, Bestätigung, Rechnungsnummer, PDF, XML, Storno und Werkzeug-Registrierung. |
| `frontend/features/invoices/invoices.js` | Reiter „Rechnungen“: Projekt auswählen, Entwurf anzeigen, festschreiben sowie PDF/XRechnung öffnen. |
| `backend/timbertalk/features/materials/models.py` | Stammdaten des Betriebs: Steuerdaten, Zahlungsziel, Bankverbindung, USt-Satz und Materialaufschlag. |
| `frontend/features/settings/sections/materials-company.js` | Oberfläche zum Pflegen der Rechnungs-Stammdaten. |

## Endpunkte

| Methode und Adresse | Recht | Service-Funktion | Was sie tut |
| --- | --- | --- | --- |
| `GET /api/invoices?project_id=` | `finance.view` | `list_invoices()` | Rechnungen auflisten, optional für ein Projekt. |
| `POST /api/invoices/preview` | `finance.view` | `preview()` | Vorschau berechnen, ohne Datenbankeintrag. |
| `POST /api/invoices` | `finance.edit` | `create_draft()` | Rechnungsentwurf speichern. |
| `GET /api/invoices/{id}` | `finance.view` | `get_invoice()` / `info()` | Eine Rechnung mit Positionen lesen. |
| `PUT /api/invoices/{id}` | `finance.edit` | `update_draft()` | Nur einen Entwurf ändern. |
| `POST /api/invoices/{id}/release` | `finance.edit` | `release()` | Mit `{ "confirm": true }` festschreiben und Nummer vergeben. |
| `POST /api/invoices/{id}/cancel` | `finance.edit` | `cancel()` | Mit Grund und `{ "confirm": true }` stornieren und Korrekturrechnung anlegen. |
| `GET /api/invoices/{id}/pdf` | `finance.view` | `pdf()` | Festgeschriebene Rechnung als PDF herunterladen. |
| `GET /api/invoices/{id}/xrechnung` | `finance.view` | `xrechnung()` | Festgeschriebene Rechnung als XML ausgeben. |

## Tabellen und wichtige Felder

| Tabelle | Wichtige Felder | Verweist auf |
| --- | --- | --- |
| `invoices_invoice` | Projekt/Kunde, `status`, `number`, Datum, Zahlungsziel, Steuerdaten, Gruppen- und Gesamtsummen | Projekt und Kunde über Service-Funktionen |
| `invoices_line` | `invoice_id`, `group_name`, `description`, `quantity`, `unit_price`, `net_amount`, `labor`, `source_id`, `hidden`, `summarized` | `invoices_invoice` |
| `materials_company` | Firmenadresse, Steuernummer/USt-IdNr., Bank, USt-Satz, Zahlungsziel, Skonto, Materialaufschlag | F5-Stammdaten |

Die Statuswerte sind `draft`, `issued` und `cancelled`. Nur `draft` ist änderbar.

## Berechnung

1. `service.preview()` beziehungsweise `service.create_draft()` prüft, ob das Projekt existiert,
   und liest den Kunden über `customers.service.get_customer()`.
2. `calculation.source_lines()` liest die Arbeitszeit über `hours.service.project_minutes()`.
   Material- und Fahrtpositionen kommen über `materials.service.list_confirmed_bookings()`.
   Entwürfe aus F5 werden nicht berechnet. Material erhält den in F5 gepflegten Aufschlag.
3. Die Positionen werden den Gruppen **Arbeit**, **Material**, **Fahrten** und **Geräte** zugeordnet.
   `hidden_line_ids` blendet einzelne Positionen aus; `summarize_groups` fasst eine ganze Gruppe zusammen.
4. `calculation.totals()` berechnet Netto, USt, Brutto und Zahlbetrag. Ein Abschlag wird vom
   Zahlbetrag abgezogen. Bei `reverse_charge=true` wird keine USt addiert.
5. Die Arbeitsleistung bleibt in `labor_net` getrennt ausweisbar.

## Weg einer typischen Anfrage

Eine berechtigte Person öffnet den Reiter „Rechnungen“ und gibt eine Projektnummer ein:

1. `invoices.js` sendet `POST /api/invoices/preview`; dabei wird noch nichts gespeichert.
2. `api.preview()` prüft `finance.view` und ruft `service.preview()` auf.
3. Die Oberfläche zeigt Positionen und Summen. Einzelne Quellpositionen können ausgeblendet und
   Gruppen zusammengefasst werden; die Auswahl wird erneut als Vorschau berechnet.
4. Erst „Entwurf speichern“ sendet `POST /api/invoices` (bei einem vorhandenen Entwurf `PUT`).
5. Nach „Festschreiben (OK)“ sendet die Oberfläche `/release` mit `confirm: true`.
6. Der Service vergibt eine Nummer im Format `JJJJ-000001` und setzt `issued`.

## PDF und E-Rechnung

Die PDF-Erzeugung enthält Kopf, Kunden- und Firmendaten, Rechnungsnummer und -datum,
Positionen, Gruppenbeträge, Netto/USt/Brutto, Zahlungsziel, Bankverbindung und die getrennte
Arbeitsleistung. Für Privatkunden werden der Hinweis zur Aufbewahrungspflicht und für
`reverse_charge` der Hinweis zu § 13b UStG ausgegeben.

`GET /api/invoices/{id}/xrechnung` erzeugt eine UTF-8-XML-Datei mit den Rechnungsdaten und
Positionen. Der automatische Test prüft, dass die XML-Datei wohlgeformt ist und die
Rechnungsnummer enthält. Eine erfolgreiche Prüfung mit dem offiziellen KoSIT-Validator ist
im Repository noch nicht dokumentiert und muss bei der Abnahme separat durchgeführt werden.

## Werkzeuge (S-09)

Die fünf Werkzeuge sind in `invoices/tools.py` mit deutscher Beschreibung, Eingabe- und
Ausgabe-Schema sowie Beispiel registriert. `rechnung_freigeben` und `rechnung_stornieren`
sind als Entwurf markiert; die Service-Funktionen verlangen zusätzlich die ausdrückliche
Bestätigung. Fehlende Pflichtfelder werden als Rückfrage zurückgegeben.

## Abhängigkeiten zu anderen Features

- F4: `hours.service.project_minutes()` für bestätigte Arbeitszeit.
- F5: Material-, Fahrt- und Stundensatz-Services sowie Rechnungs-Stammdaten.
- F2: `customers.service.get_customer()` für Name, Adresse und Kundentyp.
- F3: `projects.service.get_project()` für Projekt und Kundenbezug.
- F10: Rechte `finance.view` und `finance.edit`.

## Begriffe

- **Entwurf (`draft`):** Berechnet und gespeichert, aber noch nicht verbindlich.
- **Festschreiben (`release`):** Entwurf mit OK in eine unveränderbare Rechnung umwandeln.
- **Storno:** Originalrechnung auf `cancelled` setzen und eine Korrekturrechnung erzeugen.
- **Abschlag:** Bereits berechneter Betrag, der beim Zahlbetrag abgezogen wird.
- **Reverse Charge:** Keine USt-Berechnung im Rechnungslauf; Hinweis nach § 13b UStG.
