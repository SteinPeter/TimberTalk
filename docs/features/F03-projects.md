# F3 – Projekte

## Ziel

Jeder Auftrag hat ein eigenes Projekt mit Kunde, Baustelle, Zeitraum und Status – über die
Weboberfläche, als Service für Team B (S-03) und als KI-Werkzeuge nach S-09 / S-12.
Lastenheft LA-03, LA-04 und LS-03.

## Was der Zimmerer danach kann

Im Reiter „Projekte“ legt er neue Projekte zu einem Kunden mit Baustelle, Zeitraum, Notiz und
Status an – ohne Kunde lässt sich ein Projekt nicht speichern. Er sucht und filtert nach Projekt,
Kunde, Baustelle, Status oder Archiv, ändert Angaben oder den Status direkt in der Liste,
archiviert abgeschlossene Aufträge und kann alle Projekte gruppiert nach Kunde ansehen. Beginn,
Dauer und Ende passen sich beim Ausfüllen gegenseitig an; ein widersprüchlicher Zeitraum wird
nicht gespeichert. Anlegen, ändern und archivieren darf nur, wer das Recht dafür hat (Admin,
Chef, Meister, Verwaltung); Gesellen und Azubis sehen die Projekte. Hat inzwischen jemand anderes
dasselbe Projekt geändert, sagt das Programm Bescheid, statt die Änderung still zu überschreiben.
Jedes neue Projekt
bekommt von selbst die nächste freie Projektnummer (Geschäftsjahr und laufende Nummer, z. B.
20260001), unter der man Stunden, Material und Termine darauf bucht. Bevor Eingaben im Formular
verloren gehen, fragt das Programm nach.
Die KI kann dieselben Aktionen über fünf Werkzeuge ausführen; schreibende Werkzeuge legen zuerst
einen Entwurf zur Bestätigung an.

## Abnahme

Im Meeting wird genau das vorgeführt:

1. **Projekte verwalten (LA-03):** Ein Projekt zu einem Kunden mit Baustelle und Status lässt sich
   über die Oberfläche anlegen, suchen, ändern und archivieren (sowie wiederherstellen). Ohne Kunde
   ist der Speichern-Knopf deaktiviert und auch die API lehnt das Speichern ab.
2. **Status und Kundenübersicht (LA-04):** Alle fünf Statuswerte (`angefragt`, `geplant`,
   `in_arbeit`, `abgeschlossen`, `abgerechnet`) lassen sich über die Oberfläche und per Werkzeug
   setzen und werden in der Projektliste und in der Ansicht „Nach Kunde“ richtig angezeigt.
3. **Service für Team B (S-03):** `get_project(session, project_id)` und
   `get_customer(session, customer_id)` liefern die dokumentierten Felder (und `None` bei
   unbekannter ID), geprüft durch Tests.
4. **Werkzeuge (S-09, S-12):** `projekt_suchen`, `projekt_anlegen`, `projekt_aendern`,
   `projekt_status_setzen` und `projekt_archivieren` sind mit deutschem Namen, Beschreibung,
   JSON-Schema und Beispiel registriert. Ein automatischer Test ruft jedes Werkzeug mit seinem
   Beispiel auf und erhält das dokumentierte Ergebnis.
5. **Zentrale Datenbank (LS-03):** Alle Projekte liegen in derselben lokalen SQLite-Datenbank.
   Ein Eintrag von einem anderen Gerät erscheint, sobald man auf den Reiter „Projekte“ oder in das
   Browser-Fenster zurückkehrt – ohne die Seite neu zu laden.
6. **Rechte (F10):** Ohne das Recht `projects.manage` zeigt der Reiter keine Knöpfe zum Ändern,
   und die API lehnt Anlegen, Ändern, Statuswechsel und Archivieren mit 403 ab.
7. **Kein stilles Überschreiben:** Zwei Browser öffnen dasselbe Projekt und speichern
   nacheinander – die zweite Änderung wird mit einer verständlichen Meldung abgelehnt (409). Wer
   selbst bei offenem Formular den Status in der Liste ändert oder archiviert, kann danach
   trotzdem speichern; bis die Antwort da ist, sind die Bedienelemente des Projekts gesperrt.
8. **Kunden:** Für einen archivierten Kunden lässt sich kein neues Projekt anlegen und kein
   vorhandenes zu ihm verschieben. Ohne F2 wird abgelehnt, wenn zu einer bekannten Kundennummer
   ein anderer Name angegeben wird.
9. **Protokoll (F11):** Jede Änderung steht mit lesbarem Namen im Änderungsprotokoll.
10. **Projektnummer:** Ein neues Projekt bekommt die nächste freie Nummer seines
    Geschäftsjahres (`20260001`, `20260002`, …; ab Januar 2027 `20270001`). Es zählt der Tag des
    Anlegens, bei KI-Entwürfen der Tag der Bestätigung. Archivierte Projekte zählen mit, keine
    Nummer wird zweimal vergeben, auch nicht bei gleichzeitigem Anlegen. Von Hand eingeben oder
    ändern lässt sie sich nicht; sie steht in der Liste, in „Nach Kunde“ und in der Meldung nach
    dem Anlegen.
11. **Eingaben schützen:** „Bearbeiten“, „Neues Projekt“ und „Abbrechen“ verwerfen ein geändertes
    Formular erst nach Rückfrage. Wer das Ende leert, leert auch die Dauer. Texte haben
    Höchstlängen (200 Zeichen, Notiz 2000).
12. `uv run pytest`, `uv run ruff check .` und `uv run ruff format --check .` sind grün.

## Nicht dabei

- **Kunden anlegen oder pflegen:** Gehört zu F2 (`customers`). Sobald `customers/service.py`
  `get_customer()` und `list_customers()` bereitstellt, nutzt F3 diese automatisch und prüft jede
  Kundennummer gegen F2. Bis dahin ist eine gültige Kundennummer (ab 1) Pflicht.
- **Löschschutz für Kunden mit Projekten:** Löscht F2 einen archivierten Kunden endgültig,
  behalten seine Projekte die Nummer. Wer das verhindert, ist mit F2 abzustimmen.
- **Kundenreiter selbst ändern:** Der Ordner `frontend/features/customers/` gehört zu F2. Für
  „Kundenliste zeigt die Projekte“ stellt F3 den Baustein `renderCustomerProjects()` in
  `customer-projects.js`, die Service-Funktionen `list_projects_for_customer()` und
  `list_customer_projects()` sowie die Ansicht „Nach Kunde“ im Reiter „Projekte“ bereit.
- **Projektnummern in anderen Features prüfen:** Buchungen (F4, F5) und Termine (F8) speichern
  weiterhin nur die Nummer, auch eine frei eingetippte; das ändern die Features selbst. Neue
  Projektnummern wie `20260001` treffen alte kleine Nummern nicht.
- **Dashboard-Widget für Projekte:** Der Steckbrief F12 erwartet es von F3; es ist noch offen.
- **Gemeinsamer Werkzeugkatalog (`@werkzeug`) und Bestätigungskarte:** Kommen mit AP-0.5 / F7
  (`drafts`). Bis dahin hat F3 einen eigenen kleinen Katalog `TOOLS` nach S-09 und eine eigene
  Entwurfstabelle `projects_draft` mit `confirm_draft()` und `reject_draft()`.
- **Datenbank-Migrationen (Alembic):** `CLAUDE.md`, das Handbuch und `db.py` kündigen sie „mit
  F3“ an. Im Arbeitspaket AP-1.5 stehen sie nicht, und sie bräuchten eine neue Bibliothek und
  Änderungen an gemeinsamen Dateien (`pyproject.toml`, `db.py`). Das entscheiden die Leads; F3
  legt nur neue Tabellen an, dafür reicht `create_all`.
- **Teile von S-09 und S-10, die in den Kern gehören:** `list_tools()` sowie die Angaben `quelle`
  und `originaltext` bei `call_tool()` kommen mit AP-0.5 / F7. Dass ein veralteter Entwurf beim
  Bestätigen abgelehnt wird, prüft F3 schon selbst (`OutdatedProjectError`).
- **Projektkosten und Gantt-Planung:** Kosten kommen aus F4/F5, die Gantt-Ansicht aus F12. F3
  speichert dafür bereits `start_date`, `duration_days` und `end_date`.

## Neues Konzept fürs Team

- **Archivieren statt Löschen:** Projekte werden über ein Kennzeichen `archived` ausgeblendet,
  nicht aus der Datenbank entfernt – damit spätere Buchungen und Rechnungen ihren Bezug behalten.
- **Übergangs-Kopplung an F2 (`customers/service.py`):** F3 liest Kunden ausschließlich über
  `customers/service.py` (nie aus fremden Tabellen). Solange F2 noch leer ist, greift ein kleiner
  Übergangsweg, der automatisch verschwindet, sobald F2 `get_customer()` anbietet.
- **Sprechende Projektnummer:** Die Nummer (`id`) ist eine ganze Zahl aus Geschäftsjahr und
  vier laufenden Stellen. So sortiert sie sich zeitlich und passt in die Zahlenfelder der anderen
  Features. Das Geschäftsjahr beginnt im Januar (`FISCAL_YEAR_START_MONTH` in `service.py`).
- **Versionsnummer gegen stilles Überschreiben:** Jedes Projekt zählt seine Änderungen
  (`version`). Wer ändert, schickt die Version mit, die er gesehen hat; passt sie nicht mehr,
  antwortet die API mit 409 („inzwischen geändert“).
- **Baustein für andere Reiter:** `renderCustomerProjects(container, customerId)` zeigt die
  Projekte eines Kunden, ohne dass ein anderes Feature die Projektlogik kopiert.

## Reiter

`frontend/features/projects/projects.js` (bestehender Reiter `#projects`, keine Änderung an
`frontend/reiter.js`). Das Aussehen steht in `frontend/style.css` (Klassen `projects-…`).

## Pate

Licheng Ou, Tingyu Li
