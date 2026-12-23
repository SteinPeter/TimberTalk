# Update ohne Datenverlust (F16, LS-13): Vor dem ersten Start einer neuen Version wird die Datenbank
# kopiert. Der Programmordner enthält nie Daten; ein Update ersetzt nur ihn.

import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

DATABASE_NAME = "timbertalk.db"
KEEP_COPIES = 5


def prepare(data_dir: Path, version: str) -> Path | None:
    """Kopiert die Datenbank, wenn zuletzt eine andere Version lief. Gibt die Kopie zurück.

    Muss laufen, bevor die neue Version die Datenbank zum ersten Mal öffnet. Scheitert die Kopie,
    gibt es einen Fehler, und die neue Version startet nicht.
    """
    data_dir.mkdir(parents=True, exist_ok=True)
    marker = data_dir / "version.txt"
    before = marker.read_text(encoding="utf-8").strip() if marker.exists() else "unbekannt"
    database = data_dir / DATABASE_NAME
    copy = None
    if database.exists() and before != version:
        folder = data_dir / "sicherungen"
        folder.mkdir(exist_ok=True)
        copy = folder / f"timbertalk-{before}-{datetime.now():%Y%m%d-%H%M%S}.db"
        # Die Kopierfunktion von SQLite erfasst auch Änderungen, die noch in der -wal-Datei stehen.
        with closing(sqlite3.connect(database)) as source, closing(sqlite3.connect(copy)) as target:
            source.backup(target)
        for old in sorted(folder.glob("timbertalk-*.db"), key=_time)[:-KEEP_COPIES]:
            old.unlink()
    marker.write_text(version, encoding="utf-8")
    return copy


def _time(file: Path) -> str:
    """Datum und Uhrzeit aus dem Dateinamen, zum Sortieren."""
    return file.stem[-15:]
