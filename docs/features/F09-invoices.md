# F9 – Rechnung (S-15)

## Zweck

Aus bestätigten Stunden (F4), Material- und Fahrtbuchungen (F5) wird ein prüfbarer
Rechnungsentwurf berechnet. Der Entwurf kann vor der Festschreibung gruppiert werden.

## API

- `POST /api/invoices/preview` berechnet eine Vorschau ohne Speicherung.
- `POST /api/invoices` speichert einen Entwurf.
- `PUT /api/invoices/{id}` aktualisiert nur einen Entwurf.
- `POST /api/invoices/{id}/release` mit `{ "confirm": true }` vergibt die laufende Nummer.
- `POST /api/invoices/{id}/cancel` erzeugt Storno und Korrekturrechnung.
- `GET /api/invoices/{id}/pdf` gibt das PDF aus.
- `GET /api/invoices/{id}/xrechnung` gibt die XRechnung-XML aus.

Festgeschriebene Rechnungen sind unveränderbar. Abschläge werden separat ausgewiesen;
der Zahlbetrag ist Brutto minus Abschlag. Die Arbeitsleistung wird nach § 35a EStG
getrennt angezeigt. Bei Privatkunden erscheint der Aufbewahrungshinweis, bei § 13b
UStG der Reverse-Charge-Hinweis.

Die Stammdaten einschließlich Steuernummer/USt-IdNr., Zahlungsziel, Skonto und
Materialaufschlag werden unter `/api/materials/company` (F5) gepflegt.
