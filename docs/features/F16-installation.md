# F16 – Installation, Handy-Zugang und lokale KI

## Ziel

TimberTalk lässt sich auf Windows, Linux und macOS in einem Schritt installieren, die Handys des
Teams kommen über ein VPN sicher hinein, und der Rechner zeigt, welcher KI-Modus zu ihm passt.

## Was der Zimmerer danach kann

Er öffnet eine Datei, und TimberTalk ist da: ein kleines Fenster und der Browser mit der Anmeldung.
Unter Einstellungen → „Handy verbinden“ trägt er den Namen eines Handys ein und scannt mit dem Handy
den QR-Code. Danach funktioniert TimberTalk dort auch auf der Baustelle; ein verlorenes Handy
entfernt er mit einem Klick. Unter „Lokale KI“ sieht er, ob sein Rechner für das lokale Modell
reicht, und lädt es bei Bedarf.

## Abnahme

Im Meeting wird genau das vorgeführt:

1. Auf einem frischen Windows-, Linux- und macOS-Rechner startet TimberTalk nach einem
   Installationsschritt, samt CAD-Modul (Modul B) und ohne dass Python installiert ist (LD-01, LS-05).
2. Ein Handy scannt den QR-Code und öffnet TimberTalk über mobile Daten, ohne etwas abzutippen; ohne
   VPN ist TimberTalk nicht erreichbar (LS-04, LS-09).
3. Ein entferntes Handy kommt sofort nicht mehr hinein.
4. Ein Portscan von außen findet nur den VPN-Zugang (LN-06).
5. „Lokale KI“ schlägt auf einem Rechner mit 24-GB-Grafikkarte das lokale Modell vor, auf einem
   Büro-PC das Abo; das Modell lässt sich laden (LS-08, LN-08).
6. Nach einem Update sind alle Daten noch da, nach der Deinstallation keine Programmdateien mehr
   (LS-13).
7. Ohne Internet funktioniert TimberTalk im WLAN des Betriebs weiter, auch vom Handy (LN-03).

## Nicht dabei

- Die KI selbst: Das geladene Modell benutzt noch kein Feature. Wo das Abo eingerichtet wird,
  gehört zum Sprachassistenten.
- Migrationen: Ein Update legt fehlende Tabellen an, ändert aber keine vorhandenen Spalten. Vorher
  entsteht eine Kopie der Datenbank.
- Einträge in Router und DynDNS: TimberTalk sagt, was einzutragen ist, ändert dort aber nichts.
- HTTPS im VPN: Die Verbindung ist durch das VPN verschlüsselt, aber für den Browser ist es eine
  `http`-Adresse. Mikrofon und Installation als App verlangen auf dem Handy HTTPS – offener Punkt
  OP-48.
- Signierte Pakete: Windows und macOS warnen beim ersten Öffnen, bis es Entwicklerkonten gibt.
- FreeCAD: Das CAD-Modul braucht es zum Zeichnen; es wird wie bisher getrennt installiert.

## Neues Konzept fürs Team

VPN (WireGuard) mit Schlüsselpaaren, PyInstaller (ein Programm mit eigenem Python), Wächter-Prozess.
Alles im Handbuch-Kapitel `docs/handbuch/F16-installation.md`.

## Reiter

Kein eigener. Abschnitte „Handy verbinden“ und „Lokale KI“ im Reiter „Einstellungen“
(`frontend/features/settings/sections/setup-phones.js`, `setup-ai.js`), Widget „TimberTalk
einrichten“ (`frontend/features/settings/widgets/setup.js`).

## Pate

Tingyu Li
