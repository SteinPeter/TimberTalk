# F8 – Spracheingabe und Chat (Handbuch-Kapitel)

> **Steckbrief:** `docs/features/F08-agent.md` · **Pate:** Tingyu Li, Yuchen Guan · **Stand:** 2026-12-27 · **Arbeitspaket:** AP-1.12

## Dateien

| Datei | Wofür |
| --- | --- |
| `backend/timbertalk/features/agent/models.py` | Tabellen sowie die Formen der Anfragen und Antworten (deutsche Feldnamen aus S-17). |
| `backend/timbertalk/features/agent/service.py` | Gespräch je Konto, Nachricht annehmen, Karte bestätigen oder verwerfen, Name. |
| `backend/timbertalk/features/agent/placeholder.py` | Der Platzhalter für die KI: feste Regeln für Materialbuchungen. **Wird durch AP-4.3/AP-4.4 ersetzt.** |
| `backend/timbertalk/features/agent/prompts.py` | Feste Texte: Begrüßung mit Namen, Beispiele. |
| `backend/timbertalk/features/agent/api.py` | Die Endpunkte. |
| `backend/timbertalk/features/agent/test_agent.py` | Tests ohne KI: Satz → Rückfrage → Karte → Buchung, Rechte, Konten, Name. |
| `frontend/shared/agent/agent.js` | `mountAgent()`: Sprachknopf, Chat, Zustände, Tastenkürzel. |
| `frontend/shared/agent/recorder.js` | Aufnahme mit dem Mikrofon, Lautstärke, Höchstdauer. |
| `frontend/shared/agent/store.js` | Bewahrt eine nicht gesendete Aufnahme je Konto in IndexedDB auf. |
| `frontend/shared/agent/messages.js` | Eine Zeile im Chat: Sprechblase, Antwort-Knöpfe, Karte. |
| `frontend/shared/agent/speech.js` | Vorlesen mit einer deutschen Stimme, die auf dem Gerät selbst liegt. |
| `frontend/features/settings/sections/agent-name.js` | Abschnitt „Assistent“ in den Einstellungen. |

In gemeinsamen Dateien geändert (mit Peter oder Anton abzustimmen):

| Datei | Änderung |
| --- | --- |
| `frontend/app.js` | Ruft nach der Anmeldung `mountAgent()` auf. |
| `frontend/style.css` | Ein eigener Block mit Klassen `agent-…`. Keine neuen Farben. |
| `frontend/features/settings/sections.js` | Eine `import`-Zeile und ein Eintrag für `agent-name`. |
| `frontend/features/bookings/sections/materials.js` | Lädt nach `BOOKED_EVENT` die Buchungen neu. |
| `backend/timbertalk/features/audit/middleware.py` | `/message` und `/transcribe` in `SKIP_PATHS`. |

## Endpunkte

| Methode und Adresse | Service-Funktion | Was sie tut |
| --- | --- | --- |
| `GET /api/agent` | `get_state()` | Name, Begrüßung und das letzte Gespräch des eigenen Kontos (höchstens 100 Zeilen). |
| `POST /api/agent/message` | `send_message()` | S-17: Text oder Aufnahme → Info, Rückfrage oder Karte. Ohne `gespraech_id` beginnt ein neues Gespräch. |
| `POST /api/agent/confirm` | `decide_card()` | S-17: Karte bestätigen oder verwerfen. 409, wenn sie unbekannt oder erledigt ist, 403 ohne Recht. |
| `POST /api/agent/transcribe` | `transcribe()` | Aufnahme → Text, ohne ihn zu senden. |
| `PUT /api/agent/name` | `save_name()` | Name des Assistenten (Recht `finance.edit`). |

**Was S-17 ergänzt** (noch mit Anton abzustimmen): `GET /api/agent` und `/transcribe` stehen dort
nicht. `/transcribe` ist nötig, weil der erkannte Text *vor* dem Absenden korrigierbar sein soll –
`/message` mit Aufnahme antwortet sofort. `antwort.aenderungen` sind die Zeilen der Karte in der
Form aus S-10. Aufnahmen kommen als Base64 im JSON, dafür braucht es keine neue Bibliothek.

`/message` und `/transcribe` stehen nicht im Änderungsprotokoll (Gespräche sind privat und ändern
nichts), `/confirm` schon. Aufnahmen speichert der Server nicht.

## Tabellen

| Tabelle | Spalten (wichtigste) | Verweist auf |
| --- | --- | --- |
| `agent_conversation` | `id` (zufälliger Text), `account_id`, `updated_at`, `pending` (JSON: was zur offenen Rückfrage schon bekannt ist) | Konto (ohne Fremdschlüssel) |
| `agent_message` | `conversation_id`, `from_user`, `text`, `kind`, `options`; bei Karten `card_state`, `changes`, `tool`, `args` | `agent_conversation` |
| `agent_setting` | `key`, `value` (zurzeit nur `name`) | – |

Die `entwurf_id` aus S-17 ist die `id` der Karte in `agent_message`.

## Weg einer typischen Anfrage

„120 m Dachlatten bei Berger“, am PC getippt:

1. `agent.js` → `send()` → `POST /api/agent/message`.
2. `send_message()` sucht das Gespräch, prüft das Recht und ruft `placeholder.reply()`.
3. `reply()` sucht Menge (`_quantity()`), Material und Projekt (`_best_matches()`). Passt etwas nicht
   eindeutig, kommt eine Rückfrage; was schon bekannt ist, steht in `pending`. Hier ist alles
   eindeutig: Es entsteht ein Vorschlag mit `tool` und `args`. Gebucht ist nichts.
4. `send_message()` speichert beide Zeilen. `messages.js` zeigt die Karte.
5. „Bestätigen“ → `POST /api/agent/confirm` → `decide_card()`: Ein einziges
   `UPDATE … WHERE card_state = 'offen'` schließt die Karte. Wer zu spät kommt, ändert keine Zeile
   und bekommt 409. Dann bucht `placeholder.execute()` über `materials.service.book_material()`.
   Klappt das nicht, macht `rollback()` beides rückgängig und die Karte bleibt offen.
6. `agent.js` löst `BOOKED_EVENT` aus; ein offener Reiter „Buchungen“ lädt neu.

## Die KI anschließen (für AP-4.3 und AP-4.4)

`service.py` importiert `placeholder as agent` und benutzt nur:

| Name | Bedeutung |
| --- | --- |
| `NOTICE` | Hinweis oben im Chat; `None` blendet ihn aus. |
| `MODE` | `"lokal"` oder `"abo"`. |
| `transcribe(audio)` | Aufnahme → `(Text, Hinweis oder None)`. |
| `reply(session, text, project_id, pending)` | Eingabe → `Reply`. Darf nichts speichern. |
| `execute(session, tool, args)` | Führt eine bestätigte Karte aus, gibt den Satz für den Chat zurück. |

Zwei Dinge sind noch auf Materialbuchungen zugeschnitten: Das Recht ist fest
`BOOK_PERMISSION` (`bookings.create`) – mit mehr Werkzeugen gehört es zum Werkzeug. Und die Karten
ziehen um, sobald F7 gemeinsame Entwürfe (S-10) hat.

## Oberfläche

- **Zustände** (`phase`): `idle` → `starting` → `listening` → `transcribing` → `idle`; beim Senden
  `answering`. `setPhase()` stellt Symbol, Beschriftung und Sperre beider Sprachknöpfe ein.
- **Drücken:** `pointerdown` startet. Wer länger als `HOLD_MS` (0,4 s) drückt, beendet mit dem
  Loslassen, sonst beendet der nächste Tipp. Tastatur und Bildschirmleser lösen nur `click` aus.
- **Mikrofon:** `getUserMedia()` steht nur in `start()`; `release()` gibt es nach jeder Aufnahme
  frei. Sperrt man das Handy oder wechselt die Seite, endet die Aufnahme. ✕ verwirft sie.
- **Aufnahme sichern:** Erst in IndexedDB, dann senden, nach Erfolg löschen.
- **Handy (unter 40rem):** Der Chat füllt den Bildschirm, `<main>` ist so lange `inert`. Beim Tippen
  verschwindet der Sprachknopf, der Chat endet über der Bildschirmtastatur (`--agent-keyboard`).
- **PC:** Ab 64rem rückt der Inhalt zur Seite, dazwischen liegt der Chat darüber.
- **Neuer Stand:** Der Chat lädt beim Öffnen und bei der Rückkehr auf die Seite neu.

## Abhängigkeiten zu anderen Features

- F5 `materials.service`: `list_materials()`, `get_material()`, `book_material()`.
- F3 `projects.service`: `list_projects()`, `get_project()`.
- Konten `accounts`: `service.has_permission()`, `current_account` und `require()` aus `deps.py`.

## Begriffe

| Begriff | Im Code |
| --- | --- |
| Gespräch | `Conversation`, `gespraech_id` |
| Karte (Vorschlag mit „Bestätigen“/„Verwerfen“) | `ChatMessage` mit `card_state`, `entwurf_id` |
| Rückfrage | `kind = "rueckfrage"`, `options`, `pending` |
