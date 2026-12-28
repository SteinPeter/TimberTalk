# F12 – Planung (S-16)

Die bestehende Kalenderansicht wird um die einfache Projektplanung erweitert:

- `GET /api/planning/gantt` liefert aktive Projekte mit Start, Ende, Status und zugeordneten Personen.
- `PATCH /api/planning/gantt/projects/{project_id}` verschiebt oder verlängert einen Balken mit Versionsprüfung.
- `GET /api/planning/today` liefert die Tagesübersicht und offene Projekte.

Neue Projekte werden aus den Projektdaten automatisch im Gantt angezeigt. Termine und
Ressourcen bleiben die Kalenderobjekte; die vorhandene Überschneidungsprüfung zeigt
Doppelbelegungen an.
