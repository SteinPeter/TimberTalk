# F17 – Spracheingabe und Chat (Oberfläche für Handy und PC)

> Im PM-Tool heißt dieses Feature **F8 (AP-1.12)**. Die Nummer F8 trägt im Repository schon der
> Kalender (`F08-planning.md`), deshalb hier F17 – wie AP-1.13, das hier F16 ist.

## Ziel

Buchen durch Sprechen oder Tippen: Der Assistent versteht einen Satz, fragt nach, was fehlt, und
bucht erst, wenn man die Karte bestätigt.

## Was der Zimmerer danach kann

Auf dem Handy ist unten in der Mitte ein großer Sprachknopf, auch mit Handschuhen zu treffen. Er
tippt ihn an (oder hält ihn gedrückt), spricht und sieht den Text, bevor er ihn abschickt – falsche
Zahlen und Namen korrigiert er dort. Fehlt etwas, fragt der Assistent und bietet Antworten zum
Antippen an. Am Ende steht eine Karte mit Material, Menge, Projekt und Datum; erst „Bestätigen“
bucht. Am PC ist dasselbe Gespräch eine Seitenleiste neben den Reitern und geht ganz mit der
Tastatur.

**Noch ohne KI:** Den Agenten (AP-4.4) und die Spracherkennung (AP-4.3) bauen die Leads. Bis dahin
antwortet ein Platzhalter mit festen Regeln, der nur Materialbuchungen versteht. Nach einer Aufnahme
liefert er immer denselben Beispielsatz und sagt das dazu.

## Abnahme

Im Meeting wird genau das vorgeführt:

1. **Sprechen (Handy):** Sprachknopf antippen, „Hört zu …“ erscheint und der Ring folgt der
   Lautstärke; noch einmal antippen beendet. Dasselbe geht mit Halten und Loslassen. Der Text steht
   im Eingabefeld, gesendet ist noch nichts.
2. **Kein Mithören:** Ohne Druck auf den Knopf fragt die Seite das Mikrofon nicht an; nach der
   Aufnahme erlischt die Mikrofon-Anzeige des Browsers. Nach 2 Minuten endet sie von selbst.
3. **Rückfrage:** „2,5 m³ Konstruktionsvollholz verbaut“ → „Welches Material meinen Sie?“ mit zwei
   Antworten zum Antippen, danach „Auf welches Projekt?“.
4. **Karte:** Die Karte zeigt Material, Menge, Projekt und Datum. „Bestätigen“ bucht, die Buchung
   steht sofort unter „Buchungen → Material und Fahrten“. „Verwerfen“ bucht nichts. Eine Karte gilt
   nur einmal, auch wenn Handy und PC gleichzeitig bestätigen.
5. **PC:** ⌘K bzw. Strg+K öffnet den Chat, Enter sendet, Umschalt+Enter macht eine neue Zeile,
   Escape schließt.
6. **Ein Gespräch je Konto (OP-45):** Am Handy begonnen, am PC mit demselben Konto weitergeführt.
   Andere Konten sehen es nicht. „+“ beginnt ein neues Gespräch.
7. **Schlechtes Netz:** Ohne Verbindung bleibt die Aufnahme auf dem Gerät, auch nach dem Neuladen,
   mit „Erneut versuchen“ und „Aufnahme löschen“. Nach 30 Sekunden ohne Antwort kommt eine Meldung.
8. **Name:** In „Einstellungen → Assistent“ heißt er jetzt „Balthasar“ und begrüßt damit im Chat.
9. **Rechte:** Ohne „Material und Fahrten buchen“ gibt es keine Karte, und eine ältere lässt sich
   nicht bestätigen (403). Den Namen ändert nur, wer Firmendaten ändern darf.
10. `uv run pytest`, `uv run ruff check .` und `uv run ruff format --check .` sind grün – ohne KI.

## Nicht dabei

- **Verstehen und Erkennen:** Agent (AP-4.4), Spracherkennung (AP-4.3), CAD-Modul (AP-4.5).
- **Kostenanzeige (Tokens, Monatsausgaben):** steht im Arbeitspaket, braucht aber `ki/usage.py` aus
  dem KI-Client (AP-4.2), den es noch nicht gibt. Der Platzhalter kostet nichts.
- **Gemeinsame Entwürfe (F7, S-10):** Die Karten liegen bis dahin in den Tabellen dieses Features.
- **Mikrofon über http:** Browser geben es nur auf https oder localhost frei. OP-48 legt den Weg
  per VPN fest, aber noch kein https. Bis dahin geht am Handy nur Tippen; die Seite sagt das.
- Native App und Aktivierungswort.

## Neues Konzept fürs Team

- **Platzhalter mit fester Kante:** `service.py` kennt vom Agenten nur `NOTICE`, `MODE`,
  `transcribe()`, `reply()` und `execute()`. Die KI ersetzt diese eine Datei.
- **Planen und ausführen getrennt:** `reply()` speichert nie etwas, erst `execute()` bucht.
- **MediaRecorder, IndexedDB, Pointer Events:** Aufnahme im Browser, Ablage für Töne, Drücken und
  Loslassen für Maus und Finger gleich.

## Reiter

Keiner: Der Assistent liegt über allen Reitern (`frontend/shared/agent/`, wie die Mitteilungen).
Dazu der Abschnitt `frontend/features/settings/sections/agent-name.js` („Assistent“).

## Pate

Tingyu Li, Yuchen Guan
