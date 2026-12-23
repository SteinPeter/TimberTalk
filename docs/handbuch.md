# TimberTalk – Code-Handbuch

Dieses Handbuch erklärt den gesamten Code von TimberTalk so, dass jemand ohne Vorwissen über das
Projekt versteht, wie das Programm aufgebaut ist und was jede Datei tut. Es wächst mit jedem
Feature mit und beschreibt immer den **aktuellen** Stand des Arbeitszweigs – nicht Pläne und nicht
den alten Code aus Block 1.

> **Stand:** Feature F10 „Benutzerkonten und Rechte“ (Anmeldung im Grundgerüst) · zuletzt aktualisiert am 2026-12-01

Wer nur wissen will, *was* ein Feature können soll, liest den Steckbrief in `docs/features/`.
Wer wissen will, *wie* der Code das umsetzt, liest hier – und für jedes fachliche Feature dessen
eigenes Kapitel unter `docs/handbuch/` (Abschnitt 10).

---

## 1. Das Programm in einem Bild

```
┌──────────────────────────────────────────────────────────────┐
│  PC im Betrieb                                               │
│                                                              │
│   Browser ──fetch──►  Backend (FastAPI, uvicorn)  ──► SQLite  │
│   (frontend/)         /api/...                    backend/   │
│                       /  → liefert frontend/      data/      │
└──────────────────────────────────────────────────────────────┘
```

- **Backend** (`backend/timbertalk/`): ein Python-Programm. Es hält die Daten, enthält die
  Logik und bietet alles über eine API unter `/api` an. Es ist die einzige Quelle der Wahrheit.
- **Frontend** (`frontend/`): einfache HTML-, CSS- und JavaScript-Dateien. Sie holen ihre Daten
  ausschließlich über die API. Das Backend liefert diese Dateien gleich mit aus.
- **Datenbank**: eine SQLite-Datei, standardmäßig `backend/data/timbertalk.db`.

Im Betrieb läuft dasselbe als installiertes Programm, und Handys kommen über ein VPN dazu; das
beschreibt das Kapitel `handbuch/F16-installation.md`.

Spätere Oberflächen (Desktop-App, Smartphone-App) sind genauso nur Clients derselben API.

---

## 2. Was beim Start passiert

Befehl im Ordner `backend/`: `uv run timbertalk`

1. `uv` liest `backend/pyproject.toml`. Unter `[project.scripts]` steht
   `timbertalk = "timbertalk.main:run"` – also wird die Funktion `run()` in `main.py` aufgerufen.
2. `run()` liest die Einstellungen (`settings.py`): Adresse und Port, Standard `127.0.0.1:8000`.
3. `run()` stellt einen Zeitgeber, der nach einer Sekunde den Browser öffnet.
4. `run()` startet den Webserver `uvicorn` mit der FastAPI-App `app` aus `main.py`. Beim Laden
   von `main.py` ruft `load_features()` jeden Feature-Ordner unter `features/` auf: Es lädt
   dessen `models.py` (Tabellen) und hängt den `router` aus dessen `api.py` an die App (Abschnitt 5).
5. Beim Hochfahren der App läuft `lifespan()` in `main.py` und ruft `create_tables()` aus `db.py`.
   Ist die Datenbank neu (noch kein Konto) und `TIMBERTALK_DEMO` an, legt `demo.seed()` den
   Beispielbetrieb an; sonst entsteht beim allerersten Start nur das Konto `admin`.
   Dabei wird die Datenbankdatei angelegt (falls nötig) und fehlende Tabellen entstehen.
6. Der Browser lädt `/`. Das Backend liefert `frontend/index.html` aus; `app.js` baut daraus mit
   der Liste in `reiter.js` die Reiterleiste und zeigt den Reiter „Start“ (Abschnitt 7).

---

## 3. Was bei einer Anfrage passiert

Beispiel: der Reiter „Start“ zeigt den Zustand von Backend und Datenbank.

1. Der Browser lädt `index.html`, darin wird `app.js` als Modul geladen. `app.js` lädt über
   `reiter.js` alle Reiter-Dateien und ruft beim ersten Öffnen von „Start“ `render()` in
   `features/start/start.js` auf.
2. Das Dashboard lädt das Widget `features/start/widgets/status.js`. Es ruft
   `getJson("/api/health")` aus `shared/api.js` auf (und zeigt sich nur, wenn etwas nicht läuft). `api.js` holt die
   API-Adresse aus `config.js` (leer = dieselbe Adresse wie die Seite) und fragt
   `GET /api/health`.
3. FastAPI leitet die Anfrage an die Funktion `health()` in `main.py`.
4. `health()` fragt `database_ok()` in `db.py`. Diese Funktion schickt `SELECT 1` an die
   Datenbank und meldet `True` oder `False`.
5. Die Antwort `{"status": "ok", "database": "ok"}` geht als JSON zurück.
6. `start.js` schreibt „antwortet“ oder eine Fehlermeldung in die Seite.

So läuft später jede Anfrage: **Frontend → API → Service → Datenbank** und zurück.

Seit F10 steht davor die **Anmeldung**: `app.js` fragt beim Start `GET /api/accounts/me`. Ist
niemand angemeldet (401), zeigt die Seite nur die Anmeldung (`shared/login.js`). Jeder
Feature-Endpunkt prüft über `require_login` (Abschnitt 5), ob das Cookie mit dem
Sitzungsschlüssel gültig ist. `/api/health` geht ohne Anmeldung. Wie das im Einzelnen
funktioniert, steht im Kapitel `docs/handbuch/F10-accounts.md`.
Ab dem ersten echten Feature steht zwischen API und Datenbank die Service-Schicht (siehe
Abschnitt 6).

---

## 4. Ordner und Dateien

Nur Dateien, die im Repository liegen. Erzeugte Dinge (`.venv/`, `backend/data/`, Caches) stehen
in `.gitignore`.

### Hauptordner

| Datei / Ordner | Wofür |
| --- | --- |
| `CLAUDE.md` | Regeln für die Arbeit mit Claude Code – gelten aber genauso für Menschen. |
| `README.md` | Kurzer Einstieg: was TimberTalk ist und wie man es startet. |
| `.gitignore` | Was nicht ins Repository gehört (Datenbank, `.env`, virtuelle Umgebung, Caches). |
| `.github/workflows/backend.yml` | Automatische Prüfung des Backends bei jedem Pull Request (Abschnitt 8). |
| `.github/workflows/handbuch.yml` | Prüft bei jedem Pull Request, ob das Handbuch mitgepflegt wurde (Abschnitt 8). |
| `.github/workflows/installer.yml` | Baut und prüft die Installationsprogramme (Kapitel `handbuch/F16-installation.md`). |
| `packaging/` | Alles, um aus TimberTalk ein Installationsprogramm zu machen (F16). |
| `.github/pull_request_template.md` | Vorlage, die sich beim Öffnen eines Pull Requests füllt. |

### `backend/`

| Datei | Wofür |
| --- | --- |
| `pyproject.toml` | Paketbeschreibung: Abhängigkeiten, Startbefehl, Einstellungen für ruff und pytest. |
| `uv.lock` | Genau festgelegte Versionen aller Abhängigkeiten, damit jeder dasselbe installiert. |
| `.env.example` | Vorlage für eigene Einstellungen. Kopiert als `backend/.env` wird sie gelesen. |
| `timbertalk/__init__.py` | Markiert den Ordner als Python-Paket. Sonst leer. |
| `timbertalk/main.py` | Die App: FastAPI-Objekt, `/api/health`, Auslieferung des Frontends, `run()`. |
| `timbertalk/launcher.py` | Start des installierten Programms mit Fenster und Hilfsprogrammen (F16). Beim Entwickeln genügt `main.py`. |
| `timbertalk/settings.py` | Einstellungen (Datenbankadresse, Host, Port, Demo) aus Umgebung oder `.env` und der Datenordner. |
| `timbertalk/demo.py` | Beispielbetrieb zum Ausprobieren (Firma, Kataloge, Konten, Termine, Buchungen) über die `service.py` der Features; `uv run python -m timbertalk.demo` für eine bestehende Datenbank. |
| `timbertalk/db.py` | Verbindung zur Datenbank, Sitzung je Anfrage (`get_session`), Anlegen der Tabellen, Gesundheitsprüfung. |
| `timbertalk/features/__init__.py` | Findet die Feature-Ordner selbst und lädt ihre Tabellen und Router (`load_features()`). |
| `timbertalk/features/<name>/` | Je Feature ein eigener Ordner (Abschnitt 6). Einige Ordner sind angelegt, aber noch ohne Inhalt (Tabelle in Abschnitt 6). |
| `conftest.py` | Gemeinsame Test-Hilfen (Fixtures) `engine`, `session`, `anonymous_client`, `client_as` und `client` für alle Tests. |
| `tests/test_health.py` | Tests für `/api/health`, das Gerüst der Startseite, `no-cache` für die Frontend-Dateien, dass jeder Reiter-Ordner in `reiter.js` steht und jeder Abschnitt in der `sections.js` seines Reiters. |
| `tests/test_grundlagen.py` | Tests für die Datenbank im Arbeitsspeicher und für `load_features()`. |

### `frontend/`

| Datei | Wofür |
| --- | --- |
| `index.html` | Die einzige Seite – nur das Gerüst: Logo mit Schriftzug als Link zur Startseite, leere Reiterleiste `<nav class="tabs">` und leeres `<main>`. Im `<head>` ein kleines Skript, das die gespeicherte Hell/Dunkel-Wahl und die kompakte Reiter-Leiste setzt, bevor die Seite gezeichnet wird. |
| `app.js` | Prüft die Anmeldung, baut aus `reiter.js` je Reiter einen Link und einen Bereich (außer „Start“ – dorthin führt das Logo), schaltet die Reiter um und ruft beim ersten Öffnen `render()` des Reiters auf. Rechts in der Leiste: Glocke (Mitteilungen) und Foto mit Nachname als Konto-Menü. Lässt mehrzeilige Felder in älteren Browsern mitwachsen. |
| `reiter.js` | Liste aller Reiter in der Reihenfolge der Leiste. |
| `config.js` | Die einzige Stelle mit der Adresse der API. |
| `shared/api.js` | `getJson(path)` und `sendJson(method, path, body)`: der gemeinsame Weg aller Reiter zur API. Bei 401 lädt die Seite neu und zeigt die Anmeldung. Ist der Server gar nicht erreichbar, sagen sie das auf Deutsch statt „Failed to fetch“. Nach jeder erfolgreichen Änderung löst `sendJson` das Ereignis `CHANGED_EVENT` („timbertalk:changed“) auf `window` aus. |
| `shared/session.js` | Das angemeldete Konto: `loadAccount()`, `currentAccount()`, `can(recht)` – auch `can([recht1, recht2])`: eines genügt –, `logout()` (F10). |
| `shared/login.js` | Anmeldeseite, „eigenes Passwort festlegen“ und das Formular `passwordForm()` (F10). |
| `shared/dom.js` | Helfer für Formulare und Tabellen: `el()`, `field()`, `messageBox()`, `formatDateTime()`. |
| `shared/maps.js` | `addressLink(adresse)`: eine Adresse als Link (mit Stecknadel) zur Route in Google Maps, öffnet ein neues Fenster bzw. auf dem Handy die Maps-App; `routeUrl(adresse)` nur die Adresse des Links. Startpunkt ist der aktuelle Standort. Die Adresse geht erst beim Klick an Google. Der vorlesbare Name beginnt mit dem sichtbaren Text (für die Sprachsteuerung). |
| `shared/tab-icons.js` | `tabIcon(id)`: das Piktogramm eines Reiters für die Leiste links (Linien, 24 × 24). Ein Reiter ohne eigenes bekommt einen Punkt; ein eigenes ist eine Zeile in `ICONS`. |
| `shared/theme.js` | Erscheinungsbild: `themeChoice()` liefert `"auto"`, `"light"` oder `"dark"`, `setThemeChoice()` setzt es. Hell oder dunkel steht als `data-theme` auf `<html>` (bei „Automatisch“ fehlt es) und bleibt im Browser gespeichert (`localStorage`, Schlüssel `tt-theme`). |
| `features/settings/sections/appearance.js` | Abschnitt „Erscheinungsbild“ in den Einstellungen: Automatisch (wie das Gerät), Hell oder Dunkel. Für alle Konten, gilt sofort und nur in diesem Browser. |
| `shared/tables.js` | `watchTables()` (aufgerufen in `app.js`): Tabellen, die nicht in die Breite passen, werden eng gesetzt, verlieren verzichtbare Spalten (`data-priority`) und stehen erst als letzter Ausweg untereinander – keine Seite scrollt quer. |
| `shared/sections.js` | `renderSections()`: baut in einem gemeinsamen Reiter die Auswahl der Abschnitte und zeigt immer einen davon – nur die, für die das Konto das Recht hat (Abschnitt 7). |
| `features/start/start.js` | Reiter „Start“: das Dashboard mit Widgets (F12, Kapitel `handbuch/F12-dashboard.md`). |
| `features/planning/planning.js` | Reiter „Kalender“: Plantafel und persönlicher Kalender (F8, Kapitel `handbuch/F08-planning.md`). |
| `features/projects/projects.js` | Reiter „Projekte“ (F3, Kapitel `handbuch/F03-projects.md`). |
| `features/projects/customer-projects.js` | Die Projekte eines Kunden als Liste, auch für andere Reiter (F3). |
| `features/customers/customers.js` | Reiter „Kunden“, noch leer. |
| `features/bookings/bookings.js` | Reiter „Buchungen“: zeigt seine Abschnitte als Reiter über dem Inhalt. |
| `features/bookings/sections.js` | Liste der Abschnitte im Reiter „Buchungen“. |
| `features/settings/settings.js` | Reiter „Einstellungen“: zeigt seine Abschnitte in einer Seitenleiste. |
| `features/settings/sections.js` | Liste der Abschnitte im Reiter „Einstellungen“. |
| `features/<id>/sections/<name>.js` | Ein Abschnitt eines gemeinsamen Reiters. Den Ordner legt der erste Abschnitt an. |
| `style.css` | Gestaltung: Farben als Variablen für hell, dunkel und erhöhten Kontrast, Reiterleiste, Bereiche, Statuskasten, Abschnitte, gemeinsame Formulare und Tabellen (`form-…`, `button…`, `table…`), Anmeldung. |

### `docs/`

| Datei / Ordner | Wofür |
| --- | --- |
| `handbuch.md` | Dieses Handbuch: das Grundgerüst. |
| `handbuch/_vorlage.md` | Vorlage für das Handbuch-Kapitel eines Features. |
| `handbuch/F<nr>-<name>.md` | Je fachliches Feature ein Kapitel. |
| `features/_vorlage.md` | Vorlage für einen neuen Steckbrief. |
| `features/F00-skelett.md` | Steckbrief von F0. |
| `features/F00b-reiter.md` | Steckbrief von F0b. |
| `features/F00c-reiter-module.md` | Steckbrief von F0c. |
| `features/F00d-parallele-features.md` | Steckbrief von F0d. |
| `features/F00e-abschnitte.md` | Steckbrief von F0e. |
| `features/F00f-oberflaeche.md` | Steckbrief von F0f. |
| `ki-nutzung.md` | Protokoll, welche Teile mit KI-Hilfe entstanden sind – Stand bis 2026-11-20, wird nicht mehr ergänzt. |
| `ki-nutzung/<datum>-<thema>.md` | Neue Einträge im KI-Protokoll, eine Datei je Änderung. |
| `archiv/` | Unterlagen aus Block 1, nur zum Nachschlagen. |

---

## 5. Das Backend im Detail

### `main.py` – die App

- **`app = FastAPI(...)`**: das zentrale Objekt. Alle Endpunkte hängen daran.
- **`lifespan()`**: läuft einmal beim Start (vor dem `yield`) und einmal beim Beenden (danach).
  Es legt die Tabellen an und beim allerersten Start das Konto `admin` / `admin`
  (`ensure_initial_admin()` aus F10).
- **`health()`** unter `GET /api/health`: meldet `status` und `database`. Er ist bewusst die
  einfachste Frage an das Programm und wird bei jedem Feature mitgetestet.
- **Features einbinden**: `for router in load_features(): app.include_router(router, ...)`. Jedes
  Feature bringt seine Endpunkte als `router` in seiner `api.py` mit; `main.py` kennt die
  Features nicht mit Namen und wird für ein neues Feature nicht geändert.
- **Änderungsprotokoll** (F11): `app.add_middleware(AuditMiddleware)` schreibt jede erfolgreiche
  Änderung über die API mit (Kapitel `docs/handbuch/F11-audit.md`). Ein ändernder Endpunkt
  bekommt dafür einen lesbaren Namen: `@router.post(..., summary="Preis eintragen")`.
- **Anmeldung für alle Features**: Jeder Router bekommt dabei `dependencies=[Depends(require_login)]`
  aus `features/accounts/deps.py`. Ohne gültige Anmeldung antwortet jeder Feature-Endpunkt mit
  401; nur die Anmeldung selbst ist frei. Ein Feature muss dafür nichts tun. Welche **Rechte** ein
  Endpunkt braucht, sagt das Feature selbst mit `Depends(require("…"))` (Kapitel F10).
- **Frontend-Auslieferung**: `app.mount("/", FrontendFiles(...))` liefert den Ordner `frontend/`
  unter `/` aus. `FrontendFiles` ist `StaticFiles` mit dem Kopf `Cache-Control: no-cache`: Der
  Browser fragt bei jeder Datei nach, ob sie sich geändert hat – sonst zeigt er nach einem Update
  noch alte Dateien (z. B. ohne einen neuen Reiter). Diese Zeile steht **nach** allen API-Endpunkten, weil FastAPI in Reihenfolge
  sucht – sonst würde `/api/health` als Datei im Frontend gesucht.
- **`run()`**: Startbefehl. Öffnet nach einer Sekunde den Browser und startet `uvicorn`.

### `settings.py` – die Einstellungen

- Die Klasse `Settings` erbt von `BaseSettings` (pydantic-settings). Jedes Feld hat einen
  Standardwert und kann über eine Umgebungsvariable mit dem Präfix `TIMBERTALK_` oder über die
  Datei `backend/.env` überschrieben werden. Beispiel: `TIMBERTALK_PORT=8080`.
- `BACKEND_DIR` und `DATA_DIR` werden vom Speicherort der Datei aus berechnet. Dadurch liegt die
  Datenbank immer am selben Platz, egal aus welchem Ordner der Server gestartet wird.
- Im installierten Programm (`INSTALLED`) ist `DATA_DIR` der Datenordner des Betriebssystems, die
  `.env` liegt dort, und `demo` und `dev_login_hint` sind von selbst aus (F16).
  `TIMBERTALK_DATA_DIR` setzt in jedem Fall einen anderen Ordner.
- `get_settings()` liest die Einstellungen nur einmal (`lru_cache`) und gibt danach immer
  dasselbe Objekt zurück.

| Einstellung | Umgebungsvariable | Standard |
| --- | --- | --- |
| `database_url` | `TIMBERTALK_DATABASE_URL` | `sqlite:///…/backend/data/timbertalk.db` |
| `host` | `TIMBERTALK_HOST` | `127.0.0.1` |
| `port` | `TIMBERTALK_PORT` | `8000` |
| `demo` | `TIMBERTALK_DEMO` | `true` – neue Datenbank bekommt den Beispielbetrieb, Demo-Modus an, bis jemand ihn ausschaltet; im Betrieb `false` |
| `dev_login_hint` | `TIMBERTALK_DEV_LOGIN_HINT` | `true` – Fenster mit Anmeldedaten vor der ersten Anmeldung (F10); im Betrieb `false` |

### `db.py` – die Datenbank

Alle Features teilen sich **eine** Datenbank. Jedes Feature bringt eigene Tabellen mit.

- **`make_engine(database_url)`**: baut eine Verbindung zur Datenbank unter dieser Adresse. Bei
  SQLite wird vorher der Ordner `backend/data/` angelegt. `check_same_thread=False` ist nötig,
  weil der Webserver Anfragen in mehreren Threads beantwortet.
- **`IN_MEMORY_URL`** (`sqlite://`) bedeutet: Datenbank nur im Arbeitsspeicher, ohne Datei – so
  laufen die Tests. Dort hätte jede neue Verbindung eine eigene, leere Datenbank. Deshalb benutzt
  `make_engine()` dafür `StaticPool`: alle Verbindungen teilen sich eine und sehen dieselben Tabellen.
- **`get_engine()`**: die Verbindung aus den Einstellungen, einmal gebaut und danach gemerkt.
- **`get_session()`**: gibt einer Anfrage ihre Datenbank-Sitzung und schließt sie danach. Ein
  Endpunkt bekommt sie mit `session: Session = Depends(get_session)`. Die Tests tauschen genau
  diese Funktion gegen eine leere Datenbank aus (Abschnitt 8).
- **`create_tables()`**: legt alle Tabellen an, die als SQLModel-Klassen bekannt sind und noch
  fehlen. Bestehende Tabellen werden **nicht** verändert – dafür kommen mit F3 Migrationen.
- **`database_ok()`**: schickt `SELECT 1` und meldet, ob das klappt.

### `features/__init__.py` – Features finden

- **`feature_names()`**: alle Unterordner von `features/`, die eine `__init__.py` haben,
  alphabetisch. Ein Ordner ohne `__init__.py` ist kein Feature und wird übergangen.
- **`load_features()`**: importiert je Feature `models.py` und `api.py`, sofern es sie gibt.
  `models.py` muss geladen sein, bevor `create_tables()` läuft – sonst kennt SQLModel die Tabellen
  nicht. Aus `api.py` sammelt es das Objekt `router`. Fehlt `router`, bricht der Start mit einer
  klaren Meldung ab. Fehlt eine Datei, die `models.py` oder `api.py` selbst importiert, bleibt
  dieser Fehler sichtbar und wird nicht verschluckt.

---

## 6. Wie ein Feature aufgebaut ist

Für jedes geplante Feature ist der Ordner schon angelegt – mit den fünf Dateien, aber noch
ohne Inhalt. `api.py` enthält nur den leeren `router`, die anderen Dateien nur einen Kommentar.
Wer ein Feature baut, findet so sofort seinen Platz. `__init__.py` nennt jeweils den Reiter, der
das Feature im Frontend zeigt.

| Ordner | Feature | Reiter | Adresse |
| --- | --- | --- | --- |
| `customers/` | Kunden | `customers` | `/api/customers` |
| `employees/` | Mitarbeitende: Stunden- und Urlaubskonto (F14; Anmeldung und Rechte in `accounts/`) | `timeaccount` („Zeitkonto“), `employees` („Personal“) | `/api/employees` |
| `projects/` | Projekte | `projects` | `/api/projects` |
| `hours/` | Stunden buchen | `bookings` | `/api/hours` |
| `materials/` | Material, Fahrten und Preise | `bookings` | `/api/materials` |
| `drafts/` | Entwurf, Bestätigung und Werkzeugkatalog | – | `/api/drafts` |
| `invoices/` | Rechnung als PDF, später E-Rechnung | – | `/api/invoices` |
| `planning/` | Planung: Kalender und Gantt | `planning` | `/api/planning` |
| `accounts/` | Benutzerkonten, Rollen und gleichzeitiges Arbeiten | `settings` | `/api/accounts` |
| `backup/` | Datensicherung, Wiederherstellung und Export (F13: Einstellungen exportieren/importieren) | `settings` | `/api/backup` |
| `notifications/` | Mitteilungen an Personen (F8) | Knopf in der Leiste | `/api/notifications` |
| `audit/` | Änderungsprotokoll (F11) | `settings` | `/api/audit` |
| `holidays/` | Feiertage je Bundesland, Bundesland aus der PLZ der Firmenadresse (F15) | `settings` | `/api/holidays` |
| `dashboard/` | Dashboard mit Widgets (F12) | `start` | `/api/dashboard` |

Ordnernamen sind englisch (Regel: Bezeichner auf Englisch) – im Backend wie im Frontend. Nur die
Titel, die man auf der Webseite liest, sind deutsch. Ein Ordner ohne Inhalt schadet nicht: `load_features()`
lädt ihn, hängt den leeren `router` an und `pytest` findet in der Testdatei einfach keine Tests.

So sieht ein Feature-Ordner aus:

```
backend/timbertalk/features/<name>/
├── __init__.py        leer – macht den Ordner zum Feature, das load_features() findet
├── models.py          Tabellen als SQLModel-Klassen
├── service.py         die Logik, als einfache Funktionen
├── api.py             router = APIRouter(prefix="/api/<name>") mit den Endpunkten
└── test_<name>.py     Tests für den Service und die Endpunkte

frontend/features/<id>/
└── <id>.js            der Reiter, der das Feature zeigt (Abschnitt 7)

docs/features/F<nr>-<name>.md    Steckbrief
docs/handbuch/F<nr>-<name>.md    Handbuch-Kapitel nach docs/handbuch/_vorlage.md
```

Ein neues Feature legt **nur neue Dateien** an. `main.py`, `db.py`, die Tests in `tests/` und
dieses Handbuch bleiben unverändert. Im Frontend kommt höchstens eine Zeile in `reiter.js` dazu,
wenn es einen ganz neuen Reiter braucht.

So sieht `api.py` im Kern aus:

```python
router = APIRouter(prefix="/api/customers", tags=["Kunden"])


@router.get("")
def list_customers(session: Session = Depends(get_session)) -> list[Customer]:
    return service.list_customers(session)
```

Backend und Reiter eines Features baut dieselbe Person, parallel zu den anderen Features. Der
Reiter-Ordner heißt wie der Reiter in der Adresse; welcher Reiter dazugehört, steht im Steckbrief
unter „Reiter“.

Der Weg einer Anfrage durch ein Feature:

```
<id>.js ──getJson──► api.py ──ruft──► service.py ──liest/schreibt──► models.py (Tabellen)
```

- **`api.py`** nimmt die Anfrage an, ruft eine Funktion aus `service.py` und gibt das Ergebnis
  zurück. Sonst nichts – keine Rechnungen, keine Datenbankabfragen.
- **`service.py`** enthält die eigentliche Logik. Dieselben Funktionen können später auch von
  anderen Stellen (z. B. dem Sprach-Agenten) aufgerufen werden.
- **Geld und Mengen** sind immer `Decimal`, nie `float`.
- **Andere Features** werden nur über deren `service.py` benutzt, nie über deren Tabellen oder
  `api.py`. Wer ein anderes Feature braucht, nennt das im eigenen Handbuch-Kapitel unter
  „Abhängigkeiten“.
- **Tests** (`test_<name>.py`) nennen die Fixtures aus `backend/conftest.py` als Parameter:
  `session` für Tests von `service.py`, `client` für Tests der Endpunkte (Abschnitt 8).

---

## 7. Das Frontend im Detail

- **Ohne Bauschritt und ohne Framework**: Die Dateien werden genau so ausgeliefert, wie sie
  im Ordner liegen. Kein npm, kein Webpack.
- **`config.js`** exportiert `API_BASE`. Leer bedeutet: die API liegt auf derselben Adresse wie
  die Seite. Für eine andere Adresse (z. B. Backend auf einem anderen PC) wird nur diese eine
  Zeile geändert.
- **ES-Module**: `app.js` wird mit `<script type="module">` geladen. Dadurch können alle Dateien
  einander mit `import` einbinden – ohne Bauschritt.
- **`shared/api.js`** enthält `getJson(path)` und `sendJson(method, path, body)`. Alle Reiter
  fragen die API darüber; antwortet sie mit einem Fehler, werfen sie eine Ausnahme mit dem
  deutschen Text der API (`detail`) oder dem Statuscode. Bei 401 (Anmeldung abgelaufen) lädt die
  Seite neu und zeigt die Anmeldung. Nach jeder erfolgreichen Änderung (`sendJson`) löst es das
  Ereignis `CHANGED_EVENT` auf `window` aus; so holt z. B. die Glocke ihre Zahl sofort neu.
- **Anmeldung** (F10): Bevor `app.js` die Reiter baut, holt es mit `loadAccount()` aus
  `shared/session.js` das eigene Konto. Ohne Anmeldung zeigt `<main>` nur die Anmeldung, mit
  Startpasswort nur „eigenes Passwort festlegen“. Danach fragt jeder Reiter mit `can("…")`, ob er
  etwas zeigen darf – die eigentliche Prüfung macht immer das Backend.
- Kommt keine Antwort, zeigt „Start“ „nicht erreichbar“ mit dem Grund statt einer leeren Seite.
- **Daten aus der API** kommen mit `textContent` in die Seite, nie über `innerHTML`.
  `innerHTML` steht nur für festen Text aus der eigenen Datei (Regel in `CLAUDE.md`).

### Reiter

Die Oberfläche ist **eine** Seite (`index.html`), die nur das Gerüst enthält. Jeder Reiter ist
eine eigene Datei `features/<id>/<id>.js` – ein **Reiter-Modul**. So kann jede Person den Reiter
ihres Features bauen, ohne die Dateien der anderen anzufassen.

| Reiter | Adresse | Datei | Inhalt |
| --- | --- | --- | --- |
| Start = Dashboard (über das Logo oben links, kein eigener Reiter) | `/#start` (auch `/`) | `features/start/start.js` | Überschrift „Übersicht“, darunter „TimberTalk läuft“ und der Status von Backend und Datenbank |
| Kalender | `/#planning` | `features/planning/planning.js` | Plantafel der Woche und persönlicher Kalender (F8) |
| Projekte | `/#projects` | `features/projects/projects.js` | Projekte suchen, anlegen, ändern und je Kunde ansehen (F3) |
| Kunden | `/#customers` | `features/customers/customers.js` | noch leer – ein Satz sagt, was hier hinkommt |
| Buchungen | `/#bookings` | `features/bookings/bookings.js` | Abschnitte als Reiter über dem Inhalt; noch keiner – ein Satz sagt, was hier hinkommt |
| Einstellungen | `/#settings` | `features/settings/settings.js` | Abschnitte in einer Seitenleiste; noch keiner – ein Satz sagt, was hier hinkommt |

Ein Reiter-Modul exportiert drei Dinge:

| Export | Bedeutung |
| --- | --- |
| `id` | Name hinter `#` in der Adresse und `id` des Bereichs, z. B. `"customers"`. Englisch wie der Ordner im Backend; der sichtbare Titel ist deutsch. |
| `title` | Text in der Reiterleiste, z. B. `"Kunden"`. |
| `render(panel)` | Füllt den Bereich `panel` (ein `<section>`). Darf `async` sein. |

Wahlweise exportiert ein Reiter – genauso ein Abschnitt – zusätzlich `permission`, z. B.
`"finance.view"`. Dann erscheint er nur für Konten mit diesem Recht (F10).

So entsteht die Seite:

1. `app.js` importiert `REITER` aus `reiter.js` und legt für jeden Eintrag einen Link
   `<a href="#<id>">` in der Leiste und einen leeren `<section id="<id>" class="panel" hidden>`
   in `<main>` an.
2. Wird ein Reiter zum ersten Mal gezeigt, ruft `renderOnce()` seine Funktion `render(panel)` auf.
   Danach bleibt der Inhalt stehen; beim nächsten Öffnen wird nichts neu aufgebaut.
3. Wirft `render()` einen Fehler, zeigt nur dieser Bereich „Dieser Bereich konnte nicht geladen
   werden“ mit dem Grund; der Fehler steht zusätzlich in der Browser-Konsole. Die anderen Reiter
   funktionieren weiter.

So funktioniert das Umschalten:

1. Jeder Reiter ist ein normaler Link auf `#<id>`. Ein Klick ändert nur den Teil hinter `#` in
   der Adresse; die Seite wird nicht neu geladen und der Server wird nicht gefragt.
2. Der Browser meldet die Änderung mit dem Ereignis `hashchange` – auch bei Zurück und Vor.
3. `showTabFromAddress()` in `app.js` liest den Namen hinter `#`, blendet den `<section>` mit
   dieser `id` ein und alle anderen aus (Attribut `hidden`) und ruft `renderOnce()` für ihn auf.
   Den passenden Link markiert es mit `aria-current="page"`; `style.css` hebt ihn darüber hervor.
4. Ist der Name leer oder unbekannt, wird der Reiter `start` gezeigt.

Weil der Reiter in der Adresse steht, öffnen Neu laden und Lesezeichen denselben Bereich.

**Einen bestehenden Reiter füllen:** nur die eigene Datei `features/<id>/<id>.js` ändern.

**Einen neuen Reiter ergänzen:**

1. Ordner `features/<id>/` mit der Datei `<id>.js` anlegen – am einfachsten eine leere Datei wie
   `customers.js` kopieren und `id`, `title` und Text anpassen.
2. In `reiter.js` eine `import`-Zeile und einen Eintrag in `REITER` ergänzen. Die Reihenfolge in
   `REITER` ist die Reihenfolge in der Leiste.
`index.html`, `app.js` und die Tests werden dafür nicht geändert – der Test liest die Reiter
selbst aus den Ordnern unter `frontend/features/` und prüft, dass jeder in `reiter.js` steht.

**Eigene CSS-Klassen** eines Reiters beginnen mit `<id>-` (z. B. `customers-list`) und stehen in
`style.css`. Eine eigene CSS-Datei je Reiter gibt es noch nicht.

### Abschnitte in gemeinsamen Reitern

„Einstellungen“ und „Buchungen“ werden von mehreren Features gefüllt. Damit niemand die Datei
eines anderen ändern muss, bringt jedes Feature dort einen **Abschnitt** als eigene Datei mit.

- Ein Abschnitt liegt in `features/<id>/sections/<feature>.js` – oder `<feature>-<thema>.js`, wenn
  ein Feature mehrere Abschnitte hat. Er exportiert wie ein Reiter `id` (gleich dem Dateinamen),
  `title` und `render(container)`.
- Die Reihenfolge steht in der Liste `SECTIONS` in `features/<id>/sections.js`.
- `settings.js` und `bookings.js` rufen nur `renderSections()` aus `shared/sections.js` auf und
  werden für einen neuen Abschnitt nicht geändert.

So funktioniert `renderSections(panel, { tabId, sections, layout, emptyText })`:

1. Ist die Liste leer, zeigt der Reiter nur `emptyText`.
2. Sonst legt es je Abschnitt einen Knopf in der Auswahl und einen leeren Bereich an. `layout`
   bestimmt das Aussehen: `"sidebar"` (Liste links, für die Einstellungen) oder `"tabs"` (Reiter
   über dem Inhalt, für die Buchungen). Auf schmalen Bildschirmen steht auch die Seitenleiste als
   Zeile über dem Inhalt.
3. Ein Abschnitt wird erst aufgebaut, wenn man ihn zum ersten Mal öffnet. Wirft sein `render()`
   einen Fehler, zeigt nur dieser Abschnitt eine Meldung; der Fehler steht in der Konsole.
4. Der gewählte Abschnitt wird im Browser gemerkt (`localStorage`, Schlüssel
   `timbertalk.<tabId>.section`) und beim nächsten Öffnen wieder gewählt.
5. Für Bildschirmleser ist die Auswahl eine Reiterliste (`role="tablist"`, `role="tab"`,
   `aria-selected`). Mit den Pfeiltasten, Pos1 und Ende wechselt man den Abschnitt.

**Einen Abschnitt ergänzen:** Datei unter `sections/` anlegen und in `sections.js` eine
`import`-Zeile und einen Eintrag in `SECTIONS` ergänzen. Ein Test prüft, dass jede Datei unter
`sections/` dort steht.

Gestaltung nach dem Skill `apple-design`: `settings.md › Platform considerations` (Bereiche zum
Umschalten, zuletzt benutzten wieder öffnen), `sidebars.md › Best practices` (höchstens zwei
Ebenen, nichts Wichtiges unten) und `segmented-controls.md › Platform considerations` (zum
Umschalten von Ansichten im Hauptbereich eine Tab-Ansicht statt eines Umschalters).

### Dashboard und Widgets

Die Startseite ist das Dashboard (F12, Kapitel `docs/handbuch/F12-dashboard.md`). Ein Widget ist
eine Datei `features/<ordner>/widgets/<name>.js` im Ordner seines Features; das Backend findet sie
selbst (`GET /api/dashboard/widgets`), so wie `load_features()` die Feature-Ordner findet. Ein
neues Widget ändert also weder `start.js` noch eine Liste. Den Bauplan (`title`, `render()`,
wahlweise `permission`, `order`, `defaultOn`) beschreibt der Kommentar oben in `start.js`.

### Kopfzeile und Textfelder

- **Nie quer scrollen, aber kompakt bleiben:** Keine Seite darf seitlich scrollen müssen.
  - Kopfzeile: Oben steht eine Leiste mit Logo links sowie Glocke und Foto rechts. Die Reiter
    stehen untereinander in einer **Reiter-Leiste am linken Rand** (13rem breit, CSS-Variable
    `--sidebar-width`). Ab 40rem Breite ist sie immer zu sehen; die Leiste oben bleibt beim
    Scrollen stehen, und `<main>` steht mittig im Platz rechts daneben. Vor der Anmeldung gibt es
    keine Reiter und damit auch keine Leiste. Jeder Reiter hat ein **Piktogramm** vor dem Namen
    (`shared/tab-icons.js`). Der gewählte Reiter ist fett, hinterlegt und hat links einen Balken in
    Akzentfarbe.
  - **Leiste ein- und ausklappen (ab 40rem):** Der Knopf ☰ oben links schaltet die Reiter-Leiste
    zwischen ausgeklappt (Piktogramm und Name, 13rem) und **kompakt** (nur Piktogramm, 4,25rem)
    um. Kompakt ist der Name durchsichtig, bleibt aber für Bildschirmleser im Link (`.tab-label`).
    Fährt man mit der Maus über die kompakte Leiste (oder springt mit dem Tabulator hinein),
    **klappt sie vorübergehend auf** und legt sich mit Schatten über den Inhalt; der Inhalt bleibt
    stehen. Das ist nur CSS (`:hover`, `:has(:focus-visible)`) mit kurzer Verzögerung, damit sie
    beim Vorbeifahren nicht aufspringt. Die Piktogramme stehen in beiden Zuständen an derselben
    Stelle. Die Wahl bleibt im Browser gespeichert
    (`timbertalk.sidebar`); das Skript im `<head>` von `index.html` setzt die Klasse
    `sidebar-compact` auf `<html>` schon vor dem ersten Zeichnen. Der Knopf heißt für
    Bildschirmleser „Seitenleiste verkleinern“ bzw. „vergrößern“, mit `aria-expanded`.
  - **Handy (unter 40rem):** Die Mitteilungen der Glocke öffnen sich über die volle
    Bildschirmbreite unter der Leiste statt an der Glocke (sonst stünden sie links über den Rand).
  - **Handy (unter 40rem):** Die Reiter-Leiste ist versteckt und kommt als **Seitenmenü** von
    links (`sideMenu()` in `app.js`), immer mit Piktogramm und Namen – auch wenn die Leiste am PC
    kompakt eingestellt ist. Der Knopf ☰ links in der Leiste öffnet und schließt es; ein
    Klick auf einen Reiter öffnet ihn und schließt das Menü, ebenso ein Klick daneben oder Escape.
    Die Leiste (☰, Logo, Glocke, Foto) bleibt dabei sichtbar: Menü und Abdunklung beginnen an
    ihrer Unterkante. Das Symbol des Knopfs sind drei Holzlatten mit Maserung (`slatsIcon()` in
    `app.js`); bei offenem Menü ist es um 90° gedreht (ohne Animation, wenn das System „Bewegung
    reduzieren“ eingestellt hat). Neben dem
    Foto steht dort kein Nachname.
  - Einstellungen: Unter 60rem steht die Liste der Abschnitte oben statt links, damit Tabellen
    die volle Breite haben.
  - Tabellen: `shared/tables.js` (`watchTables()`, aufgerufen in `app.js`) prüft jede Tabelle.
    Passt sie nicht, versucht es der Reihe nach: (1) eng setzen (`table-tight`: weniger Abstand,
    Text bricht zwischen Wörtern um), (2) verzichtbare Spalten ausblenden – ein Reiter markiert
    sie am Kopf mit `data-priority="3"` (fällt zuerst weg) oder `"2"`; Spalten ohne Markierung
    bleiben immer –, (3) nur als letzter Ausweg untereinander (`table-stacked`, Spaltenname aus
    `data-label`). Ein Reiter muss sonst nichts tun – auch neue Tabellen sind von selbst dabei.
    Ausnahme: Eine Tabelle mit `data-scroll="x"` ist absichtlich breiter und scrollt in ihrem
    eigenen Bereich seitlich (die Plantafel im Kalender); `tables.js` lässt sie in Ruhe.
- **Keine Silbentrennung:** Wörter werden nicht mit Bindestrich getrennt (kein `hyphens: auto`).
  Umbrochen wird zwischen Wörtern; nur ein Wort, das allein nicht in die Zeile passt, wird
  notfalls ohne Bindestrich geteilt.
- **Oben links** steht das Logo mit dem Schriftzug TimberTalk. Es ist ein Link auf `#start` und
  ersetzt den früheren Reiter „Start“; auf der Startseite ist es unterstrichen wie ein gewählter
  Reiter.
- **Oben rechts** stehen die Glocke für Mitteilungen und das Foto (ohne Foto: die Initialen) mit
  dem Nachnamen daneben. Eine Mitteilung kann einen Link haben (z. B. zum Dashboard). Ein Klick darauf öffnet ein kleines Menü (`menuButton()` aus
  `shared/dom.js`) mit „Mein Konto“ und „Abmelden“.
- **Mehrzeilige Felder** (`<textarea>`) wachsen mit dem Text: neuere Browser über CSS
  `field-sizing: content`, ältere über einen kleinen `input`-Zuhörer in `app.js`.
- **Übersicht:** Was man selten braucht, steht nicht dauerhaft auf der Seite, sondern hinter einem
  Knopf („+ Neues Konto“, „+ Weitere Stunden buchen“), in einem Menü („Mehr ▾“) oder in einem
  Fenster. Was jemand erledigen muss (z. B. offene Urlaubsanträge), steht in den Mitteilungen
  und auf dem Dashboard, nicht als Popup.

### Farben, hell und dunkel

Alle Farben stehen als CSS-Variablen (`--text`, `--muted`, `--page`, `--card`, `--line`,
`--accent`) oben in `style.css`. Der Rest der Datei benutzt nur diese Variablen, nie feste Werte.
Ausnahme sind die Farben der Terminarten in der Plantafel (`--kind`, `--holiday`), die direkt bei
der Plantafel stehen.

- **Palette aus warmen Holztönen:** hell Birke (`--page` #f3ede3), Creme (`--card` #fffcf7),
  Espresso (`--text` #2e241b) und Nussbaum als Akzent (`--accent` #9a4f26); dunkel Walnuss
  (`--page` #16110d) mit Teak als Akzent (#e0a072). Die Terminarten benutzen dazu passende,
  gedämpfte Töne (Schiefer, Moos, Pflaume, Ziegel).

- **Hell oder dunkel** richtet sich in der Voreinstellung „Automatisch“ nach der Einstellung des
  Geräts. Der Block `@media (prefers-color-scheme: dark)` belegt die Variablen dafür neu.
- **Einstellungen → Erscheinungsbild:** Dort lässt sich statt „Automatisch“ fest „Hell“ oder
  „Dunkel“ wählen (`shared/theme.js`, `appearance.js`). Das setzt `data-theme="light"` oder
  `"dark"` auf `<html>` und speichert die Wahl im Browser (`localStorage`, `tt-theme`);
  „Automatisch“ löscht den Eintrag wieder. Ein kleines Skript im `<head>` von `index.html` setzt
  die Wahl vor dem ersten Zeichnen, damit nichts aufblitzt. Darum steht in `style.css` jede dunkle
  Regel zweimal: `:root:not([data-theme="light"])` im Block für das dunkle Gerät und
  `:root[data-theme="dark"]` für die feste Wahl. Wer eine dunkle Farbe ändert, ändert beide
  Stellen. Der Skill `apple-design` rät von einer app-eigenen Wahl ab (`dark-mode.md`); deshalb
  steht sie nicht in der Leiste, sondern in den Einstellungen, und „Automatisch“ ist die
  Voreinstellung.
- **Erhöhter Kontrast** (`@media (prefers-contrast: more)`) macht Grautöne und Rahmen kräftiger,
  für hell und dunkel getrennt.
- Hinter jeder Textfarbe steht im Kommentar ihr Kontrast zum Hintergrund. Untergrenze ist 4,5:1.
  Wer eine Farbe ändert, rechnet den Wert neu aus und trägt ihn ein.

---

## 8. Tests, Prüfungen und CI

Alle Befehle laufen im Ordner `backend/`.

| Befehl | Was er prüft |
| --- | --- |
| `uv run pytest` | Die Tests. |
| `uv run ruff check .` | Lint: typische Fehler und unsaubere Stellen. |
| `uv run ruff format --check .` | Ob der Code einheitlich formatiert ist. |

- **Wo Tests liegen**: in `tests/` (Grundgerüst) und neben jedem Feature in
  `timbertalk/features/<name>/test_<name>.py`. Beide Orte stehen in `pyproject.toml` unter
  `testpaths`; `uv run pytest` findet sie ohne weitere Angabe.
- **`backend/conftest.py`** lädt pytest von selbst, für alle Tests. Es setzt als Erstes
  `TIMBERTALK_DATABASE_URL=sqlite://`, damit Tests nie die echte Datei berühren, und stellt drei
  **Fixtures** bereit. Ein Test bekommt eine Fixture, indem er ihren Namen als Parameter nennt:

  | Fixture | Was der Test bekommt |
  | --- | --- |
  | `engine` | Eine frische, leere Datenbank im Arbeitsspeicher – für jeden Test eine neue. |
  | `session` | Eine Sitzung auf dieser Datenbank, zum Testen von `service.py`. |
  | `anonymous_client` | Einen `TestClient`, dessen Anfragen alle diese Datenbank benutzen – nicht angemeldet. |
  | `client_as` | Eine Funktion: `client_as("journeyman")` legt ein Konto dieser Rolle an und gibt einen damit angemeldeten `TestClient` zurück. |
  | `client` | Einen `TestClient` auf dieser Datenbank, angemeldet als Admin (darf alles). |

- **`TestClient`** aus FastAPI spielt einen Browser nach, ohne einen echten Server zu starten.
  `client` tauscht dafür `get_session` über `app.dependency_overrides` aus und setzt es nach dem
  Test zurück.
- **Frontend in den Tests**: Die Tests holen `index.html`, `reiter.js` und jede Reiter-Datei
  über den `TestClient`. Die Reiter werden nicht aufgezählt, sondern aus den Ordnern unter
  `frontend/features/` gelesen: Jeder Ordner muss in `reiter.js` stehen und eine Datei
  `<id>.js` haben, die genau diese `id` exportiert. Ebenso muss jede Datei unter
  `settings/sections/` und `bookings/sections/` in der `sections.js` ihres Reiters stehen und ihren
  Dateinamen als `id` exportieren. Das Verhalten im Browser selbst wird im Meeting
  vorgeführt (Abnahme im Steckbrief).
- **CI** (`.github/workflows/backend.yml`): Bei jedem Pull Request und jedem Push auf `main`,
  der etwas unter `backend/` oder `frontend/` ändert, laufen auf GitHub dieselben drei Prüfungen.
  `uv sync --locked` sorgt dafür, dass genau die Versionen aus `uv.lock` installiert werden.
- **Installer** (`.github/workflows/installer.yml`): Baut die Programme für Windows, Linux und macOS
  und installiert, aktualisiert und entfernt sie zur Probe (F16). Durchsucht außerdem den ganzen
  Verlauf mit gitleaks nach versehentlich eingecheckten Schlüsseln.
- **Handbuch-Prüfung** (`.github/workflows/handbuch.yml`): Ändert ein Pull Request etwas unter
  `backend/` oder `frontend/`, aber weder `docs/handbuch.md` noch eine Datei unter
  `docs/handbuch/`, schlägt die Prüfung fehl. Hat das
  Handbuch wirklich nichts Neues zu sagen, setzt man am Pull Request das Label
  `handbuch-unveraendert` – dann wird die Prüfung übersprungen.

---

## 9. Werkzeuge

| Werkzeug | Wofür |
| --- | --- |
| Python 3.12 | Sprache des Backends. |
| `uv` | Installiert Python-Pakete und führt Befehle in der richtigen Umgebung aus. |
| FastAPI | Baut die API: Endpunkte, JSON, Prüfung der Eingaben. |
| uvicorn | Der Webserver, der FastAPI ausführt. |
| SQLModel | Tabellen als Python-Klassen; baut auf SQLAlchemy und pydantic auf. |
| pydantic-settings | Liest Einstellungen aus Umgebung und `.env`. |
| cryptography, segno | Schlüssel und QR-Codes für den Handy-Zugang (F16). |
| PyInstaller, Inno Setup | Bauen die Installationsprogramme (F16); PyInstaller steht in der Gruppe `installer`. |
| pytest, httpx | Tests; httpx braucht der `TestClient`. |
| ruff | Lint und Formatierung. |
| Skill `apple-design` | Gestaltungsmaßstab für alle Oberflächen (Apple Human Interface Guidelines) für Claude Code. Nicht im Repository; Installation und festgelegter Commit stehen in `CLAUDE.md` unter „Gestaltung der Oberflächen“. |

---

## 10. Features im Überblick

**Grundgerüst** – in diesem Handbuch beschrieben:

| Nr. | Name | Steckbrief | Neue Endpunkte | Neue Tabellen |
| --- | --- | --- | --- | --- |
| F0 | Skelett | `docs/features/F00-skelett.md` | `GET /api/health` | – |
| F0b | Reiter für die Funktionsbereiche | `docs/features/F00b-reiter.md` | – | – |
| F0c | Ein Modul je Reiter | `docs/features/F00c-reiter-module.md` | – | – |
| F0d | Grundlagen für parallele Features | `docs/features/F00d-parallele-features.md` | – | – |
| F0e | Abschnitte in gemeinsamen Reitern | `docs/features/F00e-abschnitte.md` | – | – |
| F0f | Aussehen: Holz-Farben, Reiter-Leiste links, Erscheinungsbild | `docs/features/F00f-oberflaeche.md` | – | – |

Die Anmeldung (F10) greift ins Grundgerüst ein (`main.py`, `conftest.py`, `app.js`,
`shared/`). Ihr Inhalt steht trotzdem im Feature-Kapitel `docs/handbuch/F10-accounts.md`; hier sind
nur die Stellen im Grundgerüst beschrieben.

**Fachliche Features** – jedes hat sein eigenes Kapitel `docs/handbuch/F<nr>-<name>.md` mit
Dateien, Endpunkten, Tabellen und Abhängigkeiten. Sie werden hier bewusst **nicht** aufgezählt,
damit parallele Pull Requests nicht dieselbe Tabelle ändern. Die Liste ist der Ordner selbst.

---

## 11. Begriffe

| Begriff | Bedeutung |
| --- | --- |
| API | Die Schnittstelle des Backends unter `/api`. Alle Oberflächen reden nur über sie. |
| Endpunkt | Eine Adresse der API mit Methode, z. B. `GET /api/health`. |
| Service | Die Funktionen in `service.py`, in denen die Logik steht. |
| Steckbrief | Kurze Beschreibung eines Features in `docs/features/`: Ziel, Abnahme, Abgrenzung. |
| Lifespan | Code, der beim Start und beim Beenden der App einmal läuft. |
| Migration | Schrittweise Änderung bestehender Tabellen. Kommt mit F3. |
| CI | Automatische Prüfung auf GitHub bei jedem Pull Request. |
| Dunkelmodus | Dunkle Darstellung. Die Seite folgt dem Gerät (`prefers-color-scheme`), außer man hat in Einstellungen → Erscheinungsbild fest „Hell“ oder „Dunkel“ gewählt (`data-theme`). |
| Fixture | Eine Test-Hilfe aus `backend/conftest.py` (`engine`, `session`, `client`, `client_as`, `anonymous_client`). Ein Test bekommt sie, indem er ihren Namen als Parameter nennt. |
| Anmeldung | Ein Konto meldet sich mit Name oder Personalnummer und Passwort an; der Browser hält danach einen Sitzungsschlüssel im Cookie (F10). |
| Middleware | Code, der jede Anfrage auf dem Weg hinein und jede Antwort auf dem Weg hinaus sieht – z. B. `AuditMiddleware` (F11). |
| Recht | Was ein Konto sehen oder tun darf, z. B. `finance.view`. Welche Rolle welches Recht hat, steht in `accounts/permissions.py` und ist in den Einstellungen änderbar (F10). |
| Handbuch-Kapitel | Die Datei `docs/handbuch/F<nr>-<name>.md` eines Features: wie sein Code aufgebaut ist. |
| Router | Das Objekt `router` in der `api.py` eines Features. Es sammelt dessen Endpunkte; `load_features()` hängt es an die App. |
| Sitzung | Eine Verbindung zur Datenbank für die Dauer einer Anfrage (`Session`). Endpunkte bekommen sie über `get_session`. |
| Reiter | Ein Bereich der Oberfläche (Start, Kalender …), erreichbar über die Leiste oben und die Adresse `/#<id>`. |
| Reiter-Modul | Die Datei `frontend/features/<id>/<id>.js` eines Reiters. Exportiert `id`, `title` und `render(panel)`. |
| ES-Modul | JavaScript-Datei, die andere Dateien mit `import` einbindet. Der Browser lädt sie ohne Bauschritt. |
| Abschnitt | Ein Teil eines gemeinsamen Reiters („Einstellungen“, „Buchungen“), der einem Feature gehört: `features/<id>/sections/<name>.js`, eingetragen in `sections.js`. |

Fachbegriffe und ihre Namen im Code (Kunde → `customer` usw.) stehen im Glossar der `README.md`.

---

## 12. Wie dieses Handbuch gepflegt wird

Das Handbuch wird **im selben Commit** angepasst wie der Code, den es beschreibt. Ein
fachliches Feature pflegt dafür nur **sein eigenes Kapitel** unter `docs/handbuch/`; diese Datei
hier wird nur bei Änderungen am Grundgerüst angefasst. Ein Pull
Request ohne passende Änderung hier ist nicht fertig – die CI-Prüfung `Handbuch` meldet das
(Abschnitt 8).

Bei jeder Änderung prüfen:

1. **Neue, verschobene oder gelöschte Datei?** → Tabelle in Abschnitt 4.
2. **Neues fachliches Feature?** → eigenes Kapitel `docs/handbuch/F<nr>-<name>.md` nach
   `docs/handbuch/_vorlage.md`. Diese Datei bleibt unverändert.
   **Änderung am Grundgerüst?** → Zeile in Abschnitt 10 und die betroffenen Abschnitte hier.
3. **Start, Einstellungen oder Datenbank geändert?** → Abschnitte 2, 5 und die Tabelle der
   Einstellungen.
4. **Neues Werkzeug oder neue Abhängigkeit?** → Abschnitt 9.
5. **Neuer Begriff?** → Abschnitt 11.
6. **Stand-Zeile** oben auf das aktuelle Feature und Datum setzen.

Grundsätze: Es steht nur drin, was es im Code wirklich gibt. Falsches wird korrigiert, nicht
ergänzt. Erklärt wird in einfachem Deutsch, Bezeichner aus dem Code bleiben in `Code-Schrift`.
