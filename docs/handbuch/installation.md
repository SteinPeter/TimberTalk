# Installation, Handy-Zugang und lokale KI (Handbuch-Kapitel)

> **Steckbrief:** `docs/features/installation.md` · **Pate:** Tingyu Li · **Stand:** 2026-12-23

## Das Ganze in einem Bild

```
 Handy ──WireGuard (UDP 51820)──► wireproxy ──► 127.0.0.1:8000  TimberTalk
         10.86.13.2                10.86.13.1    127.0.0.1:8001  CAD-Modul (nicht über das VPN)
                                                 127.0.0.1:11434 Ollama (lokale KI, nur wenn geladen)
```

Von außen ist nur der UDP-Port des VPN offen. TimberTalk selbst lauscht wie beim Entwickeln nur auf
`127.0.0.1`. `wireproxy` ist WireGuard als normales Programm: Es braucht keine Administratorrechte
und keinen eigenen Netzwerkadapter und reicht genau eine Adresse weiter – TimberTalk.

## Dateien

| Datei | Wofür |
| --- | --- |
| `backend/timbertalk/launcher.py` | Start des installierten Programms: Server, Fenster, VPN, Ollama, CAD-Modul; `--beenden` und `--aufraeumen` für Update und Deinstallation. |
| `backend/timbertalk/features/setup/models.py` | Tabellen des Handy-Zugangs, Eingaben und Antworten. |
| `backend/timbertalk/features/setup/service.py` | Handys einrichten und entfernen, Stand der lokalen KI, Hilfsprogramme starten und beenden. |
| `backend/timbertalk/features/setup/vpn.py` | Schlüssel, Dateien für `wireproxy`, QR-Codes, Start und Stopp des VPN. |
| `backend/timbertalk/features/setup/hardware.py` | Liest Grafikkarte und Speicher und schlägt den KI-Modus vor. |
| `backend/timbertalk/features/setup/ollama.py` | Lädt Ollama und das Modell, startet und entfernt sie. |
| `backend/timbertalk/features/setup/processes.py` | Hilfsprogramme mit Wächter starten und beenden. |
| `backend/timbertalk/features/setup/updates.py` | Kopie der Datenbank vor dem ersten Start einer neuen Version. |
| `backend/timbertalk/features/setup/api.py` | Die Endpunkte. |
| `backend/timbertalk/features/setup/test_setup.py` | Tests, auch ein echter Tunnel, wenn `wireproxy` installiert ist. |
| `frontend/features/settings/sections/setup-phones.js` | Abschnitt „Handy verbinden“. |
| `frontend/features/settings/sections/setup-ai.js` | Abschnitt „Lokale KI“. |
| `frontend/features/settings/widgets/setup.js` | Widget „TimberTalk einrichten“, solange noch etwas fehlt. |
| `packaging/build.py` | Baut das Installationsprogramm für das eigene Betriebssystem. |
| `packaging/start.py` | Einstieg, aus dem PyInstaller das Programm macht. |
| `packaging/windows.iss` | Installer für Windows (Inno Setup). |
| `packaging/linux/` | Beschreibung, Menüeintrag und Aufräumskript des `.deb`-Pakets. |
| `packaging/macos-deinstallieren.command` | Liegt im `.dmg` und entfernt TimberTalk vom Mac. |
| `packaging/icon.svg`, `icon.png`, `icon-256.png` | Programmsymbol; die PNG-Dateien sind aus der SVG-Datei gerendert. |
| `packaging/probelauf.py` | Prüft ein installiertes TimberTalk: neu, nach Update, nach Deinstallation. |
| `packaging/ci-installation.sh` | Installiert und deinstalliert in der CI ohne Rückfragen. |
| `.github/workflows/installer.yml` | Baut und prüft alle drei Installer und sucht nach eingecheckten Schlüsseln. |

## Endpunkte

Alle verlangen das Recht `setup.manage` (Standard: Admin und Chef).

| Methode und Adresse | Service-Funktion | Was sie tut |
| --- | --- | --- |
| `GET /api/setup/vpn` | `vpn_info()` | Einstellungen, Zustand und Handys. |
| `PUT /api/setup/vpn` | `save_vpn()` | Zugang ein- oder ausschalten, Adresse und Port speichern. |
| `POST /api/setup/vpn/devices` | `add_device()` | Ein Handy einrichten; die Antwort enthält einmalig die QR-Codes. |
| `DELETE /api/setup/vpn/devices/{id}` | `remove_device()` | Ein Handy aussperren. |
| `GET /api/setup/ai` | `ai_info()` | Hardware, Vorschlag und Stand des Modells. |
| `POST /api/setup/ai` | `install_ai()` | Laden im Hintergrund beginnen. |
| `POST /api/setup/ai/cancel` | `cancel_ai()` | Laden abbrechen. |
| `DELETE /api/setup/ai` | `remove_ai()` | Selbst geladenes Ollama samt Modell löschen. |

## Tabellen

| Tabelle | Spalten (wichtigste) | Verweist auf |
| --- | --- | --- |
| `setup_vpn` | `enabled`, `public_host`, `port` (genau eine Zeile) | – |
| `setup_vpn_device` | `name`, `address`, `public_key`, `created_at` | – |

## Weg einer typischen Anfrage

„Handy einrichten“: `setup-phones.js` schickt den Namen mit `sendJson()` an
`POST /api/setup/vpn/devices`. `add_device()` erzeugt ein Schlüsselpaar für das Handy, sucht die
nächste freie Adresse (ab `10.86.13.2`) und speichert Name, Adresse und **öffentlichen** Schlüssel.
Änderungen laufen nacheinander (`_changing`), damit nie eine alte Liste von Handys gilt.
`apply_vpn()` schreibt danach `server.conf` neu und startet `wireproxy` neu. Die Antwort enthält je
Verbindung einen QR-Code als Bild:

- **„Unterwegs“** mit der Adresse des Betriebs im Internet – nur, wenn eine eingetragen ist.
- **„Im Betrieb“** mit der Adresse des Rechners im eigenen Netz. Er funktioniert auch ohne Internet.

Der private Schlüssel des Handys steht nur im QR-Code. Er wird nirgends gespeichert, auch nicht im
Änderungsprotokoll. Ist der Code weg, entfernt man das Handy und richtet es neu ein.

## Was beim Start des installierten Programms passiert

1. Läuft TimberTalk schon, öffnet sich nur der Browser.
2. `updates.prepare()` vergleicht `version.txt` mit der eigenen Version. Ist sie anders, kopiert es
   die Datenbank nach `sicherungen/`. Die letzten fünf Kopien bleiben.
3. Der Server startet wie in `main.py`. Im installierten Programm sind Demo-Modus und der Hinweis
   mit den Anmeldedaten aus; beides steht in `settings.py` (`INSTALLED`).
4. `start_helpers()` startet das VPN (wenn eingeschaltet und mindestens ein Handy eingerichtet ist)
   und Ollama (wenn geladen). Danach startet das CAD-Modul.
5. Das Fenster zeigt „TimberTalk öffnen“, „CAD öffnen“ und „Beenden“. Schließt man es, endet alles.
   Auf einem Rechner ohne Bildschirm läuft TimberTalk ohne Fenster weiter, bis `--beenden` kommt.

**Der Wächter:** Jedes Hilfsprogramm läuft unter einem zweiten TimberTalk mit `--waechter`. Endet
TimberTalk, auch durch einen Absturz, schließt das Betriebssystem die Verbindung zum Wächter, und
der beendet das Hilfsprogramm. Sonst bliebe ein VPN mit alten Zugängen offen.

## Wo die Daten liegen

| System | Ordner |
| --- | --- |
| Windows | `%LOCALAPPDATA%\TimberTalk` |
| macOS | `~/Library/Application Support/TimberTalk` |
| Linux | `~/.local/share/timbertalk` |

Darin: `timbertalk.db`, `sicherungen/`, `entwuerfe/` (CAD), `vpn/` (Schlüssel des Servers, nur für
das eigene Konto lesbar), `ki/` (Ollama und Modell) und die Protokolle `protokoll.txt`, `cad.log`,
`vpn/vpn.log`. Eigene Einstellungen stehen dort in einer Datei `.env` wie in `backend/.env.example`.
Beim Entwickeln ist es wie bisher `backend/data/`; `TIMBERTALK_DATA_DIR` setzt einen anderen Ordner.

Ein Update ersetzt nur den Programmordner. Die Deinstallation löscht Programm, `ki/` und Protokolle;
Datenbank, Sicherungen, Entwürfe und Schlüssel bleiben.

## Installationsprogramme bauen

```bash
cd backend
uv sync --group installer
uv run python ../packaging/build.py        # Ergebnis in build/installer/
```

Nötig sind git, Go, unter Windows Inno Setup und unter Linux `dpkg-deb`. Ein Installer lässt sich nur
auf seinem eigenen System bauen; für alle drei sorgt `installer.yml` in der CI.

`build.py` legt `backend/`, `frontend/` und `cad/` als normale Dateien ins Programm, in derselben
Anordnung wie im Repository. Deshalb funktionieren `load_features()` und die Pfade in `main.py`
unverändert. PyInstaller sieht diese Dateien nicht als Code; `used_modules()` liest deshalb ihre
`import`-Zeilen und nennt sie ihm. Festgelegte Stände (`CAD_COMMIT`, `WIREPROXY_VERSION`) stehen oben
in `build.py`, der von Ollama mit Prüfsummen in `ollama.py`.

Hat das Python des Systems kein tkinter (z. B. unter Ubuntu), bricht `build.py` ab; mit
`uv sync --managed-python --group installer` nimmt uv sein eigenes.

**Probelauf in der CI:** `probelauf.py` startet das installierte Programm einmal ohne und einmal mit
Fenster, richtet ein Handy ein, prüft die offenen Ports und nach Update und Deinstallation die
Daten. Von Hand nur mit `TIMBERTALK_DATA_DIR` auf einem leeren Ordner benutzen.

Zum Entwickeln mit VPN muss `wireproxy` im `PATH` liegen, dann statt `uv run timbertalk`:
`uv run python -m timbertalk.launcher`. Ohne `wireproxy` meldet „Handy verbinden“, dass es fehlt.

## Welcher KI-Modus vorgeschlagen wird

`hardware.suggest()`: „lokal“ ab 22 GB Grafikspeicher (Karten mit 24 GB melden etwas weniger) oder ab
32 GB gemeinsamem Speicher bei Apple-Chips, sonst „abo“. Viel normaler Arbeitsspeicher zählt nicht,
weil das Modell ohne Grafikkarte zu langsam ist. Läuft schon ein Ollama auf dem Rechner, benutzt
TimberTalk dieses und lädt nur das Modell.

## Im Betrieb einzurichten

- **Router:** den UDP-Port 51820 an den Rechner weiterleiten, und nur diesen. Der Rechner braucht im
  Netz eine feste Adresse, sonst stimmen Weiterleitung und Code „Im Betrieb“ irgendwann nicht mehr.
- **Adresse:** eine DynDNS-Adresse, z. B. MyFRITZ!, wenn der Anschluss keine feste hat. Anschlüsse
  ohne eigene IPv4-Adresse (DS-Lite) sind über IPv4 von außen nicht erreichbar.

## Abhängigkeiten zu anderen Features

- Konten (`accounts`): Recht `setup.manage`; das Fenster fragt `accounts.service.login_info()`,
  ob die erste Anmeldung noch aussteht.
- Datensicherung (`backup`): Eine Sicherung enthält die Liste der Handys, nicht den
  Schlüssel des Servers. Auf einem neuen Rechner richtet man die Handys neu ein.

## Begriffe

| Begriff | Bedeutung |
| --- | --- |
| VPN, WireGuard | Verschlüsselte Verbindung zwischen Handy und Betrieb. Jede Seite hat einen privaten und einen öffentlichen Schlüssel; nur bekannte Schlüssel kommen hinein. |
| `wireproxy` | Das Programm, das auf dem Rechner die WireGuard-Verbindungen annimmt. |
| Wächter | Ein kleiner Prozess, der ein Hilfsprogramm beendet, sobald TimberTalk endet (`processes.guard()`). |
| PyInstaller | Packt Python, Bibliotheken und Code zu einem Programm ohne Installation von Python. |
| Ollama | Programm, das Sprachmodelle auf dem eigenen Rechner ausführt. |
| `installed_data_dir()` | Der Datenordner des installierten Programms. |
