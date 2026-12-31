# F4 – Stunden buchen (mit Vorschlägen aus dem Kalender, Ändern, Summen und KI-Werkzeugen)

## Ziel

Die Zeit wird für jedes Projekt und jede Person erfasst: Jede Person bucht ihre Arbeitsstunden je
Tag und Projekt. Was im Kalender (F8) steht, ist schon als Vorschlag ausgefüllt – abends genügt
„Bestätigen“. Buchungen lassen sich ändern und löschen; die Summen je Projekt und je Mitarbeiter
sind die Grundlage für die Abrechnung. Jede Aktion gibt es auch als Werkzeug für die KI (S-09),
damit Stunden später per Sprache gebucht werden können.

Schnittstelle: **S-13 Stunden**. Abschluss: Lastenheft **LA-09**.

## Was der Zimmerer danach kann

Im Reiter „Buchungen“ öffnet der Geselle abends den Abschnitt „Stunden“. Unter „Aus dem Kalender“
steht z. B. „Carport Berger, 07:00–16:00, Projekt 17, 8,5 Stunden“ – die Arbeitszeit laut Kalender
minus gesetzlicher Pause. Er prüft, ändert wenn nötig die Stunden und tippt auf „Ausgewählte
bestätigen“. Was nicht im Kalender stand, bucht er unter „Weitere Stunden“. Darunter sieht er,
was er diese Woche gebucht hat, mit Summe und der Summe je Projekt. Das Projekt wählt er in einem
Suchfeld: Oben stehen seine zuletzt verwendeten, oder er tippt Kunde, Kundennummer, Adresse,
Projekt oder Projektnummer. Hat er sich vertippt, tippt
er bei der Buchung auf „Ändern“, korrigiert Tag, Stunden, Projekt oder Text und speichert.
Meister und Verwaltung sehen die Stunden aller und zusätzlich die Summe je Mitarbeiter.

## Abnahme

Im Meeting wird genau das vorgeführt:

1. Der Chef plant Max heute „Carport Berger“ 07:00–16:00 mit Projektnummer 17 und
   „Werkstatt: Abbund“ 16:00–17:30 ein.
2. Max sieht unter „Stunden“ beide Vorschläge: 8,5 h (9 h minus 30 Minuten Pause) und 1,5 h.
   Urlaub, krank und Berufsschule werden nicht vorgeschlagen; ein Termin ohne Uhrzeit mit 8 h.
3. Max bestätigt beide: Die Woche zeigt 10 h, die Vorschläge stehen auf „schon gebucht“. Ein
   zweites Bestätigen desselben Termins am selben Tag wird abgelehnt.
4. Max bucht von Hand 2,5 h „Aufmaß“ auf Projekt 18. 0 h, mehr als 16 h oder ohne Projekt und
   Beschreibung werden mit deutschem Text abgelehnt.
5. Max ändert die 2,5 h „Aufmaß“ auf 3 h: Woche und Summe je Projekt stimmen sofort. „7,555“
   wird schon beim Tippen mit deutschem Hinweis abgelehnt.
6. Max sieht nur seine eigenen Stunden; die Verwaltung wählt „Alle Mitarbeitenden“ und sieht die
   Summe der Woche, je Projekt und je Person. Fremde Buchungen ändern und löschen darf nur, wer
   „Stunden für andere buchen und löschen“ hat.
7. Stunden sind `Decimal` und liegen als Text in der Datenbank („7.50“, Speichertyp aus Block 1);
   die Summen rechnet das Backend. Ein Test prüft 0,1 + 0,2 = 0,30.
8. Die vier Werkzeuge stehen im Katalog (Name, deutsche Beschreibung, JSON-Schema, Beispiel); ein
   Test ruft jedes mit seinem Beispiel auf und erhält genau das dokumentierte Ergebnis.
9. Im Feld „Projekt“ stehen vor dem Tippen die zuletzt verwendeten Projekte oben. „Berger“, die
   Kundennummer, die Straße und die Projektnummer finden jeweils das Projekt. Steht Text im Feld,
   ohne dass etwas gewählt ist, bleibt „Buchen“ gesperrt.
10. `uv run pytest`, `uv run ruff check .` und `uv run ruff format --check .` sind grün.

## KI-Werkzeuge (S-09, Schnittstelle S-13)

| Werkzeug | Art | Eingaben | Ergebnis |
| --- | --- | --- | --- |
| `stunden_abfragen` | lesen | `von`, `bis`, freiwillig `mitarbeiter_id`, `projekt_id` | Buchungen, `summe`, `je_projekt`, `je_mitarbeiter` |
| `stunden_buchen` | entwurf | `datum`, `stunden`, `projekt_id` oder `beschreibung`, freiwillig `notiz`, `mitarbeiter_id` | `entwurf_id` |
| `stunden_aendern` | entwurf | `buchung_id`, `felder` (`datum`, `stunden`, `projekt_id`, `beschreibung`, `notiz`) | `entwurf_id` |
| `stunden_loeschen` | entwurf | `buchung_id` | `entwurf_id` |

Stunden als Dezimal-Text („8.50“), Datum als JJJJ-MM-TT. Fehlt eine Angabe, fragt das Werkzeug
zurück. Schreibende Werkzeuge ändern nichts selbst: Erst wenn ein Mensch den Entwurf bestätigt,
wird gebucht – mit den Rechten dieser Person. Die Namen sind nach den Regeln aus S-09 gewählt und
noch mit dem Wortlaut von S-13 abzugleichen (S-13 liegt nicht im Repository).

## Rechte (Voreinstellung, in „Rollen und Rechte“ änderbar)

| Recht | Admin | Meister | Verwaltung | Geselle | Azubi |
| --- | :-: | :-: | :-: | :-: | :-: |
| Eigene Stunden buchen (`hours.book_own`) | – | ✓ | ✓ | ✓ | ✓ |
| Stunden aller Mitarbeitenden sehen (`hours.view_all`) | ✓ | ✓ | ✓ | – | – |
| Stunden für andere buchen, ändern und löschen (`hours.manage`) | ✓ | – | ✓ | – | – |

Eigene Buchungen ändern und löschen gehört zu „Eigene Stunden buchen“: Wird das Recht entzogen,
kann man seine alten Buchungen nur noch ansehen.

## Nicht dabei

- **Stundenkosten in den Projektkosten (F5):** `project_costs()` rechnet Stunden noch mit 0. Dafür
  braucht es die Zuordnung Person → Stundensatz aus dem Feature Mitarbeitende.
- **Prüfen in der API, ob es das Projekt gibt:** Die Oberfläche bietet nur vorhandene Projekte an.
  Die API nimmt weiter jede Projektnummer; die Prüfung gegen F3 kommt in einem eigenen Schritt.
- **Entwürfe bestätigen in der Oberfläche:** `confirm_draft()` und `discard_draft()` gibt es nur
  im Service. Die gemeinsame Bestätigung baut F7 (wie bei F3 und F5).
- **Bestehende Test-Buchungen übernehmen:** Die Grundversion speicherte Minuten in `hours_entry`.
  Der neue Speichertyp liegt in `hours_booking`; alte Test-Buchungen werden nicht übernommen
  (es gibt noch keine Migrationen).
- **Stempeluhr, Überstundenkonto, Freigabe durch den Chef, Erinnerung abends:** später.

## Neues Konzept fürs Team

- **Stunden als Decimal-Text:** gespeichert wird `Decimal` als Text („7.50“, Typ `DecimalText`),
  höchstens zwei Nachkommastellen; mehr wird abgelehnt, nicht gerundet. Summen rechnet nur das
  Backend.
- **Werkzeug mit Aufrufer:** Ein Stunden-Werkzeug weiß, wer fragt (`Caller`), denn ein Geselle
  sieht und bucht nur seine eigenen Stunden.
- **Ein Feature liest ein anderes über dessen Service:** Die Vorschläge kommen aus
  `planning.service.list_entries()`.

## Reiter

Abschnitt `frontend/features/bookings/sections/hours.js` („Stunden“) im Reiter „Buchungen“.

## Pate

<offen>
