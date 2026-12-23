# Die lokale KI (F16, LS-08): lädt das Programm „Ollama“ und das Sprachmodell und startet beides.
#
# Läuft auf dem Rechner schon ein Ollama, wird es benutzt und nicht verändert. Sonst lädt
# TimberTalk eine festgelegte Version in seinen Datenordner (ki/) und prüft sie mit ihrer Prüfsumme.
# Ollama lauscht nur auf diesem Rechner. Welcher KI-Modus gilt, stellt später F7/AP-4.2 um.

import hashlib
import json
import platform
import shutil
import subprocess
import sys
import tarfile
import threading
import time
import urllib.error
import urllib.request
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from os import environ
from pathlib import Path

from timbertalk.features.setup import processes
from timbertalk.settings import DATA_DIR

ADDRESS = "127.0.0.1:11434"
MODEL = "qwen3.6:27b"  # Referenzmodell aus dem Lastenheft
DOWNLOAD_GB = 20.0
NEEDED_DISK_GB = 27.0  # Programm, Modell und Platz zum Auspacken
AI_DIR = DATA_DIR / "ki"

VERSION = "v0.40.25"
_RELEASE = f"https://github.com/ollama/ollama/releases/download/{VERSION}/"
# Je System die Datei und ihre SHA-256-Prüfsumme (von der Release-Seite).
ARCHIVES = {
    ("darwin", "arm64"): (
        "ollama-darwin.tgz",
        "156f23311c9c6fe4c103f9f8dcbb9333856993d670991ab77205cfe23eadd988",
    ),
    ("linux", "x86_64"): (
        "ollama-linux-amd64.tar.zst",
        "48dae470e2cf4a5d42d36dcf8a9364facef4bd277bf2a7a5e7518a9991d4ef99",
    ),
    ("linux", "aarch64"): (
        "ollama-linux-arm64.tar.zst",
        "cdc2e8b70f6550fc42979eafc2dc1b8d1d2ed9343f430660696bb0a81027c373",
    ),
    ("win32", "AMD64"): (
        "ollama-windows-amd64.zip",
        "200af8fb0c11526e1f35fff6302edd18908e571da77d30a228eeed49a73b0ec1",
    ),
    ("win32", "ARM64"): (
        "ollama-windows-arm64.zip",
        "52b7b14809a96b14f982600a73dac4d23b9d53bdda49ead6018ea0fdb8570d3a",
    ),
}
ARCHIVES["darwin", "x86_64"] = ARCHIVES["darwin", "arm64"]  # eine Datei für beide Chips

STATE_MISSING = "fehlt"
STATE_LOADING = "laedt"
STATE_READY = "bereit"


@dataclass
class Job:
    """Der laufende oder letzte Ladevorgang."""

    step: str = ""
    progress: float | None = None
    problem: str = ""
    thread: threading.Thread | None = None

    def active(self) -> bool:
        return self.thread is not None and self.thread.is_alive()


class Cancelled(Exception):
    """Der Mensch hat den Ladevorgang abgebrochen."""


_job = Job()
_cancel = threading.Event()
_lock = threading.Lock()
_process: subprocess.Popen | None = None


# --- Mit Ollama sprechen -------------------------------------------------------------


def _request(path: str, body: dict | None = None, timeout: float = 2):
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(f"http://{ADDRESS}{path}", data=data)
    return urllib.request.urlopen(request, timeout=timeout)


def installed_models() -> list[str] | None:
    """Die Namen der geladenen Modelle – None, wenn kein Ollama antwortet."""
    try:
        with _request("/api/tags") as response:
            return [model["name"] for model in json.load(response)["models"]]
    except (OSError, ValueError, KeyError):
        return None


def state() -> str:
    """fehlt, laedt oder bereit."""
    if _job.active():
        return STATE_LOADING
    return STATE_READY if MODEL in (installed_models() or []) else STATE_MISSING


def job() -> Job:
    """Der laufende oder letzte Ladevorgang, für die Anzeige."""
    return _job


# --- Programm laden und starten -----------------------------------------------------


def own_program() -> Path | None:
    """Das von TimberTalk geladene Ollama, falls vorhanden."""
    folder = AI_DIR / "programm"
    candidates = [folder / "ollama.exe", folder / "bin" / "ollama", folder / "ollama"]
    return next((file for file in candidates if file.is_file()), None)


def _download(url: str, target: Path, sha256: str) -> None:
    """Lädt eine Datei und prüft sie. Stimmt die Prüfsumme nicht, wird sie gelöscht."""
    digest = hashlib.sha256()
    with urllib.request.urlopen(url, timeout=30) as response, target.open("wb") as file:
        total = int(response.headers.get("Content-Length") or 0)
        done = 0
        while chunk := response.read(1024 * 1024):
            _check_cancel()
            file.write(chunk)
            digest.update(chunk)
            done += len(chunk)
            _job.progress = done / total if total else None
    if digest.hexdigest() != sha256:
        target.unlink()
        raise ValueError("Die geladene Datei ist beschädigt. Bitte noch einmal versuchen.")


def _unpack(archive: Path, folder: Path) -> None:
    folder.mkdir()
    if archive.suffix == ".zip":
        with zipfile.ZipFile(archive) as file:
            file.extractall(folder)
    elif archive.suffix == ".zst":
        # Python kann dieses Format erst ab 3.14; das Paket `zstd` verlangt der .deb-Installer.
        subprocess.run(["tar", "--zstd", "-xf", archive, "-C", folder], check=True)
    else:
        with tarfile.open(archive) as file:
            file.extractall(folder, filter="data")


def _load_program() -> None:
    entry = ARCHIVES.get((sys.platform, platform.machine()))
    if entry is None:
        raise ValueError("Für diesen Rechner gibt es Ollama nicht.")
    name, sha256 = entry
    work = AI_DIR / "neu"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    try:
        _download(_RELEASE + name, work / name, sha256)
        _job.step, _job.progress = "KI-Programm auspacken", None
        _unpack(work / name, work / "programm")
        shutil.rmtree(AI_DIR / "programm", ignore_errors=True)
        (work / "programm").rename(AI_DIR / "programm")
    finally:
        shutil.rmtree(work, ignore_errors=True)


def start_if_present() -> None:
    """Startet das von TimberTalk geladene Ollama, falls es da ist und noch keines läuft."""
    global _process
    found = own_program()
    with _lock:
        if found is None or installed_models() is not None:
            return
        env = {**environ, "OLLAMA_HOST": ADDRESS, "OLLAMA_MODELS": str(AI_DIR / "modelle")}
        _process = processes.start_guarded([str(found), "serve"], AI_DIR / "ollama.log", env)


def _wait_until_ready(seconds: float = 30) -> None:
    end = time.monotonic() + seconds
    while installed_models() is None:
        _check_cancel()
        if time.monotonic() > end:
            raise ValueError(f"Das KI-Programm startet nicht. Näheres: {AI_DIR / 'ollama.log'}")
        time.sleep(0.3)


# --- Modell laden --------------------------------------------------------------------


def _check_cancel() -> None:
    if _cancel.is_set():
        raise Cancelled


def _pull_model() -> None:
    """Lässt Ollama das Modell laden. Ein abgebrochener Vorgang macht später dort weiter."""
    with _request("/api/pull", {"model": MODEL}, timeout=300) as response:
        for line in response:
            _check_cancel()
            answer = json.loads(line)
            if "error" in answer:
                raise ValueError(f"Ollama meldet: {answer['error']}")
            if answer.get("total"):
                _job.progress = answer.get("completed", 0) / answer["total"]


def _install() -> None:
    steps: list[tuple[str, Callable[[], None]]] = []
    if installed_models() is None:
        if own_program() is None:
            steps.append(("KI-Programm laden", _load_program))
        steps.append(("KI-Programm starten", start_if_present))
        steps.append(("KI-Programm starten", _wait_until_ready))
    steps.append(("Modell laden", _pull_model))
    try:
        for name, function in steps:
            _job.step, _job.progress = name, None
            function()
    except Cancelled:
        pass
    except urllib.error.URLError:
        _job.problem = "Keine Verbindung zum Internet. Bitte prüfen und noch einmal versuchen."
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        _job.problem = str(error)
    finally:
        _job.step, _job.progress = "", None


def install() -> None:
    """Beginnt im Hintergrund, Programm und Modell zu laden. Läuft es schon, passiert nichts."""
    global _job
    with _lock:
        if _job.active():
            return
        _cancel.clear()
        _job = Job(thread=threading.Thread(target=_install, daemon=True))
        _job.thread.start()


def cancel() -> None:
    """Bricht das Laden ab und wartet, bis es wirklich aufgehört hat."""
    _cancel.set()
    if _job.active():
        _job.thread.join(timeout=10)


def stop() -> None:
    """Beendet das von TimberTalk gestartete Ollama. Ein fremdes läuft weiter."""
    global _process
    cancel()
    processes.stop(_process)
    _process = None


def remove() -> None:
    """Löscht das von TimberTalk geladene Programm samt Modell. Ein fremdes Ollama bleibt."""
    stop()
    if AI_DIR.exists():
        shutil.rmtree(AI_DIR)
