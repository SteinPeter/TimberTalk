# Hilfsprogramme (VPN, lokale KI) starten und sicher wieder beenden (F16).
#
# Jedes Hilfsprogramm läuft unter einem „Wächter“: Das ist TimberTalk selbst, gestartet mit
# `--waechter`. Er wartet auf das Ende seiner Eingabe. Endet TimberTalk, auch durch einen Absturz,
# schließt das Betriebssystem diese Eingabe, und der Wächter beendet das Hilfsprogramm. Sonst liefe
# das VPN mit alten Zugängen weiter, und ein entferntes Handy käme noch hinein.

import os
import subprocess
import sys
import threading
from pathlib import Path

from timbertalk.settings import INSTALLED

# Unter Windows öffnet ein Hilfsprogramm sonst ein schwarzes Fenster.
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
STOP_SECONDS = 5


def own_command(*arguments: str) -> list[str]:
    """Der Befehl, der TimberTalk selbst mit diesen Angaben startet."""
    if INSTALLED:
        return [sys.executable, *arguments]
    return [sys.executable, "-m", "timbertalk.launcher", *arguments]


def start_guarded(command: list[str], log: Path, env: dict[str, str] | None = None):
    """Startet ein Hilfsprogramm unter einem Wächter. Seine Ausgaben landen in der Datei `log`."""
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("wb") as output:
        return subprocess.Popen(
            own_command("--waechter", *command),
            stdin=subprocess.PIPE,
            stdout=output,
            stderr=subprocess.STDOUT,
            env=env,
            creationflags=NO_WINDOW,
        )


def stop(process: subprocess.Popen | None) -> None:
    """Beendet ein mit start_guarded() gestartetes Programm und wartet, bis es weg ist."""
    if process is None or process.poll() is not None:
        return
    process.stdin.close()  # das Zeichen für den Wächter
    try:
        process.wait(STOP_SECONDS * 2)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def guard(command: list[str]) -> int:
    """Der Wächter: startet `command` und beendet es, sobald die eigene Eingabe endet."""
    child = subprocess.Popen(command, stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)

    def wait_for_end() -> None:
        # Direkt lesen: Ein Windows-Programm ohne Konsole hat kein sys.stdin.
        while os.read(0, 4096):
            pass
        child.terminate()
        try:
            child.wait(STOP_SECONDS)
        except subprocess.TimeoutExpired:
            child.kill()

    threading.Thread(target=wait_for_end, daemon=True).start()
    return child.wait()
