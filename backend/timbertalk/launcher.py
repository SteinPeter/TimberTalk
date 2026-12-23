# Der Start des installierten Programms (F16): Server, kleines Fenster, Handy-Zugang, lokale KI und
# das CAD-Modul (Modul B). Beim Entwickeln genügt weiter `uv run timbertalk` (main.py).
#
#   TimberTalk                 startet alles und öffnet den Browser; läuft es schon, nur den Browser
#   TimberTalk --ohne-fenster  nur der Server, z. B. für einen Rechner ohne Bildschirm
#   TimberTalk --beenden       beendet ein laufendes TimberTalk (vor Update und Deinstallation)
#   TimberTalk --aufraeumen    löscht die nachgeladene lokale KI (bei der Deinstallation); die
#                              Daten des Betriebs bleiben
#   --cad und --waechter       benutzt TimberTalk nur selbst (cad() und features/setup/processes.py)

import contextlib
import json
import os
import shutil
import signal
import sys
import threading
import time
import urllib.request
import webbrowser
from importlib.metadata import version

from timbertalk.settings import BACKEND_DIR, DATA_DIR, INSTALLED, get_settings

CAD_PORT = 8001
CAD_BACKEND = BACKEND_DIR.parent / "cad" / "backend"  # nur im installierten Programm
STOP_FILE = DATA_DIR / "beenden"


def answers(port: int) -> bool:
    """Antwortet auf diesem Port schon ein TimberTalk?"""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=2) as response:
            return json.load(response).get("status") == "ok"
    except (OSError, ValueError, AttributeError):
        return False


class Program:
    """Ein laufendes TimberTalk: der Server in einem eigenen Thread und seine Hilfsprogramme."""

    def __init__(self) -> None:
        import uvicorn

        from timbertalk.main import app

        settings = get_settings()
        self.url = f"http://{settings.host}:{settings.port}"
        config = uvicorn.Config(app, host=settings.host, port=settings.port, log_level="warning")
        self.server = uvicorn.Server(config)
        self.thread = threading.Thread(target=self.server.run, daemon=True)
        self.cad = None

    def start(self) -> None:
        """Startet den Server und danach Handy-Zugang, lokale KI und CAD-Modul."""
        from sqlmodel import Session

        from timbertalk.db import get_engine
        from timbertalk.features.setup import processes, service

        self.thread.start()
        while not self.server.started:
            if not self.thread.is_alive():
                raise RuntimeError(
                    f"TimberTalk konnte nicht starten. Benutzt ein anderes Programm den Port "
                    f"{get_settings().port}? Näheres steht in {DATA_DIR / 'protokoll.txt'}."
                )
            time.sleep(0.05)
        with Session(get_engine()) as session:
            service.start_helpers(session)
        if CAD_BACKEND.is_dir():
            self.cad = processes.start_guarded(processes.own_command("--cad"), DATA_DIR / "cad.log")

    def stop(self) -> None:
        """Beendet alles wieder."""
        from timbertalk.features.setup import processes, service

        service.stop_helpers()
        processes.stop(self.cad)
        self.server.should_exit = True
        self.thread.join(timeout=10)

    def wanted(self) -> bool:
        """Falsch, sobald der Server endet oder `--beenden` darum bittet."""
        return self.thread.is_alive() and not STOP_FILE.exists()


def show_window(program: Program, root) -> None:
    """Das kleine Fenster: TimberTalk öffnen, CAD öffnen, beenden. Kehrt beim Beenden zurück."""
    from tkinter import ttk

    root.title("TimberTalk")
    root.resizable(False, False)
    box = ttk.Frame(root, padding=24)
    box.grid()
    ttk.Label(box, text="TimberTalk läuft", font=("TkDefaultFont", 18, "bold")).grid(sticky="w")
    ttk.Label(
        box,
        text="Dieses Fenster kann in den Hintergrund. Solange es offen ist,\n"
        "erreichen auch die eingerichteten Handys TimberTalk.",
    ).grid(sticky="w", pady=(8, 0))
    if first_login():
        ttk.Label(box, text="Erste Anmeldung: Name „admin“, Passwort „admin“.").grid(
            sticky="w", pady=(8, 0)
        )
    buttons = ttk.Frame(box)
    buttons.grid(sticky="ew", pady=(20, 0))
    open_button = ttk.Button(
        buttons, text="TimberTalk öffnen", default="active", command=lambda: open_url(program.url)
    )
    open_button.pack(side="left")
    if program.cad is not None:
        ttk.Button(
            buttons,
            text="CAD öffnen",
            command=lambda: open_url(f"http://127.0.0.1:{CAD_PORT}"),
        ).pack(side="left", padx=8)
    ttk.Button(buttons, text="Beenden", command=root.quit).pack(side="right")
    root.protocol("WM_DELETE_WINDOW", root.quit)
    root.bind("<Return>", lambda _: open_url(program.url))
    if sys.platform == "darwin":
        # Cmd-Q beendet wie der Knopf; ein Klick auf das laufende Programm öffnet den Browser.
        root.createcommand("::tk::mac::Quit", root.quit)
        root.createcommand("::tk::mac::ReopenApplication", lambda: open_url(program.url))

    def watch() -> None:
        if program.wanted():
            root.after(500, watch)
        else:
            root.quit()

    root.after(0, watch)  # erst in mainloop(): Ein quit() davor geht verloren
    open_button.focus_set()
    root.mainloop()
    root.destroy()


def new_window():
    """Ein leeres Fenster – oder None ohne Bildschirm, z. B. auf einem Linux-Server."""
    try:
        import tkinter as tk
    except ImportError as error:
        print(f"TimberTalk läuft ohne Fenster: {error}")
        return None
    try:
        return tk.Tk()
    except tk.TclError as error:
        print(f"TimberTalk läuft ohne Fenster: {error}")
        return None


def wait_for_end(program: Program) -> None:
    """Wartet ohne Fenster, bis `--beenden`, Strg-C oder das Betriebssystem darum bittet."""
    stopped = threading.Event()
    for name in (signal.SIGINT, signal.SIGTERM):
        signal.signal(name, lambda *_: stopped.set())
    while program.wanted() and not stopped.wait(0.5):
        pass


def show_error(text: str) -> None:
    """Zeigt eine Fehlermeldung, wenn es noch kein Fenster gibt."""
    root = new_window()
    if root is None:
        return
    from tkinter import messagebox

    root.withdraw()
    messagebox.showerror("TimberTalk", text)
    root.destroy()


def first_login() -> bool:
    """Gilt noch das Passwort des Erst-Kontos „admin“?"""
    from sqlmodel import Session

    from timbertalk.db import get_engine
    from timbertalk.features.accounts import service as accounts

    with Session(get_engine()) as session:
        hint = accounts.login_info(session, show_hint=True).hint
    return hint is not None and hint.initial_admin


def open_url(url: str) -> None:
    webbrowser.open(url)


def run(window: bool) -> int:
    """Startet TimberTalk und wartet, bis es beendet wird."""
    from timbertalk.features.setup import updates

    settings = get_settings()
    if answers(settings.port):
        if window:
            open_url(f"http://{settings.host}:{settings.port}")
        return 0
    STOP_FILE.unlink(missing_ok=True)
    updates.prepare(DATA_DIR, version("timbertalk"))
    program = Program()
    try:
        program.start()
        if window:
            open_url(program.url)
        root = new_window() if window else None
        if root is None:
            wait_for_end(program)
        else:
            show_window(program, root)
    except RuntimeError as error:
        print(error)
        if window:
            show_error(str(error))
        return 1
    finally:
        program.stop()
        STOP_FILE.unlink(missing_ok=True)
    return 0


def quit_running() -> int:
    """Bittet ein laufendes TimberTalk, sich zu beenden, und wartet darauf."""
    port = get_settings().port
    if not answers(port):
        return 0
    STOP_FILE.touch()
    for _ in range(60):
        if not answers(port):
            time.sleep(1)  # dem Programm Zeit geben, seine Dateien loszulassen
            return 0
        time.sleep(0.5)
    return 1


def clean_up() -> int:
    """Löscht, was TimberTalk nachgeladen hat (lokale KI), und seine Protokolle.

    Die Daten des Betriebs bleiben: Datenbank, Sicherungen, CAD-Entwürfe und die Schlüssel des
    Handy-Zugangs. Nach einer neuen Installation geht alles dort weiter.
    """
    code = quit_running()
    shutil.rmtree(DATA_DIR / "ki", ignore_errors=True)
    for name in ("cad.log", "protokoll.txt", "vpn/vpn.log"):
        with contextlib.suppress(OSError):
            (DATA_DIR / name).unlink(missing_ok=True)
    return code


def cad() -> int:
    """Startet das CAD-Modul von Team B als eigenen Server, nur auf diesem Rechner erreichbar.

    Es benutzt dieselbe Datenbank. Eine Anmeldung hat es noch nicht, deshalb lauscht es nur auf
    127.0.0.1 und ist über den Handy-Zugang nicht zu erreichen.
    """
    os.environ["TIMBERTALK_DB_PATH"] = str(DATA_DIR / "timbertalk.db")
    os.environ["TIMBERTALK_DESIGNS_DIR"] = str(DATA_DIR / "entwuerfe")
    (DATA_DIR / "entwuerfe").mkdir(parents=True, exist_ok=True)
    os.chdir(DATA_DIR)
    sys.path.insert(0, str(CAD_BACKEND))

    import uvicorn
    from timbertalk_cad.main import app

    uvicorn.run(app, host="127.0.0.1", port=CAD_PORT, log_level="warning")
    return 0


def _redirect_output(target: str) -> None:
    """Schreibt alle Meldungen in die Datei `target`, wenn niemand sie sonst sehen könnte."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    sys.stdout = sys.stderr = open(target, "w", encoding="utf-8", buffering=1)  # noqa: SIM115


def main(arguments: list[str] | None = None) -> int:
    arguments = sys.argv[1:] if arguments is None else arguments
    # Mit Fenster gestartet sieht niemand eine Konsole; unter Windows gibt es nie eine.
    without_console = sys.stdout is None or sys.stderr is None
    if arguments in ([], ["--ohne-fenster"]) and (without_console or (INSTALLED and not arguments)):
        _redirect_output(str(DATA_DIR / "protokoll.txt"))
    elif without_console:
        _redirect_output(os.devnull)
    match arguments:
        case ["--waechter", *command] if command:
            from timbertalk.features.setup import processes

            return processes.guard(command)
        case ["--cad"]:
            return cad()
        case ["--beenden"]:
            return quit_running()
        case ["--aufraeumen"]:
            return clean_up()
        case ["--version"]:
            print(version("timbertalk"))
            return 0
        case [] | ["--ohne-fenster"]:
            return run(window=not arguments)
    print("Unbekannte Angabe. Erlaubt: --ohne-fenster, --beenden, --aufraeumen, --version")
    return 2


if __name__ == "__main__":
    sys.exit(main())
