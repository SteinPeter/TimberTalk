# TimberTalk – Lieferung F9, F12 und F10

Diese ZIP-Datei enthält nur die Dateien für die eigenen Arbeitspakete:

- F9: Rechnung als PDF
- F12: Planung, Kalender und Gantt
- F10/AP-1.15: E-Rechnung als XML/XRechnung-Grundstruktur

## Einfügen

Die Ordner `backend`, `frontend` und `docs` in den vollständigen TimberTalk-Projektordner kopieren und bei Nachfrage die gleichnamigen Dateien zusammenführen bzw. ersetzen. Die ZIP-Datei selbst muss nicht in Git kopiert werden.

## Prüfen

```powershell
cd backend
uv run ruff check .
uv run ruff format --check .
uv run pytest
```

Hier wurden Python- und JavaScript-Syntax sowie `git diff --check` geprüft. Die vollständige Test-Suite und die offizielle KoSIT-Validierung der XRechnung müssen noch in der Projektumgebung ausgeführt werden.

Die Dateien wurden nicht in GitHub eingespielt.
