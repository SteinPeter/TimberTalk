# Die Hardware-Prüfung (F16, LS-08): Wie viel Speicher hat die Grafikkarte, und welcher KI-Modus
# passt dazu? Jede Abfrage kann fehlen oder scheitern – dann gilt „nichts gefunden“, und
# vorgeschlagen wird der Abo-Modus, der auf jedem Büro-PC läuft.

import ctypes
import os
import platform
import shutil
import subprocess
import sys
from collections.abc import Callable
from functools import cache
from pathlib import Path

from timbertalk.features.setup.models import MODE_LOCAL, MODE_SUBSCRIPTION, Hardware
from timbertalk.features.setup.processes import NO_WINDOW

GIB = 1024**3
# Das lokale Modell braucht eine Grafikkarte mit 24 GB (LN-08). Karten melden etwas weniger, als auf
# der Packung steht, deshalb genügen hier 22.
MIN_VRAM_GB = 22
# Macs mit Apple-Chip teilen den Arbeitsspeicher mit der Grafik. macOS überlässt ihr davon nur
# einen Teil, deshalb sind mehr als 24 GB nötig.
MIN_UNIFIED_GB = 32


def _run(*command: str) -> str:
    """Die Ausgabe eines Systembefehls – oder leer, wenn es ihn nicht gibt oder er scheitert."""
    try:
        result = subprocess.run(
            command, capture_output=True, text=True, timeout=10, creationflags=NO_WINDOW
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return result.stdout if result.returncode == 0 else ""


def _safely(query: Callable[[], list[tuple[str, int]]]) -> list[tuple[str, int]]:
    """Das Ergebnis einer Abfrage – oder nichts, wenn das System sie verweigert."""
    try:
        return query()
    except OSError:
        return []


def parse_nvidia(output: str) -> list[tuple[str, int]]:
    """Liest „Name, Speicher in MiB“ je Zeile, wie nvidia-smi es ausgibt."""
    cards = []
    for line in output.splitlines():
        name, _, memory = line.rpartition(",")
        if name and memory.strip().isdigit():
            cards.append((name.strip(), int(memory) * 1024**2))
    return cards


def _nvidia() -> list[tuple[str, int]]:
    query = ["--query-gpu=name,memory.total", "--format=csv,noheader,nounits"]
    return parse_nvidia(_run("nvidia-smi", *query))


def _linux_amd(root: Path = Path("/sys/class/drm")) -> list[tuple[str, int]]:
    """AMD-Karten unter Linux: Der Treiber nennt den Speicher in einer Datei."""
    cards = []
    for file in sorted(root.glob("card*/device/mem_info_vram_total")):
        try:
            cards.append(("AMD-Grafikkarte", int(file.read_text())))
        except (OSError, ValueError):
            continue
    return cards


def _windows_registry() -> list[tuple[str, int]]:
    """Grafikkarten unter Windows: Name und Speicher stehen in der Registrierung."""
    import winreg

    path = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
    cards = []
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as root:
        for index in range(winreg.QueryInfoKey(root)[0]):
            try:
                with winreg.OpenKey(root, winreg.EnumKey(root, index)) as card:
                    memory = winreg.QueryValueEx(card, "HardwareInformation.qwMemorySize")[0]
                    name = winreg.QueryValueEx(card, "DriverDesc")[0]
            except OSError:
                continue  # kein Eintrag einer Grafikkarte
            if isinstance(memory, bytes):  # manche Treiber schreiben die Zahl als Bytefolge
                memory = int.from_bytes(memory, "little")
            if isinstance(memory, int):
                cards.append((str(name), memory))
    return cards


def _windows_memory() -> int:
    class Status(ctypes.Structure):
        _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
            (name, ctypes.c_ulonglong)
            for name in (
                "total",
                "free",
                "page",
                "page_free",
                "virtual",
                "virtual_free",
                "extended",
            )
        ]

    status = Status(length=ctypes.sizeof(Status))
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
    return status.total


def _memory() -> int:
    """Der Arbeitsspeicher in Byte."""
    if sys.platform == "win32":
        return _windows_memory()
    return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")


def suggest(gpu_gb: float, memory_gb: float, unified: bool) -> str:
    """Der passende KI-Modus: lokal nur, wenn das Modell ganz in den Grafikspeicher passt."""
    fits = memory_gb >= MIN_UNIFIED_GB if unified else gpu_gb >= MIN_VRAM_GB
    return MODE_LOCAL if fits else MODE_SUBSCRIPTION


@cache
def _measure() -> tuple[str, float, float, bool]:
    """Grafikkarte, ihr Speicher, der Arbeitsspeicher (GB) und ob beide derselbe sind.

    Wird nur einmal je Programmlauf gemessen – die Oberfläche fragt beim Laden jede Sekunde.
    """
    memory_gb = round(_memory() / GIB, 1)
    if sys.platform == "darwin" and platform.machine() == "arm64":
        chip = _run("sysctl", "-n", "machdep.cpu.brand_string").strip()
        return chip or "Apple-Chip", 0, memory_gb, True
    cards = _nvidia()
    if sys.platform == "win32":
        cards += _safely(_windows_registry)
    elif sys.platform == "linux":
        cards += _safely(_linux_amd)
    name, size = max(cards, key=lambda card: card[1], default=("", 0))
    return name, round(size / GIB, 1), memory_gb, False


def check(data_dir: Path) -> Hardware:
    """Untersucht diesen Rechner und schlägt den KI-Modus vor."""
    gpu, gpu_gb, memory_gb, unified = _measure()
    existing = next(folder for folder in (data_dir, *data_dir.parents) if folder.exists())
    return Hardware(
        gpu=gpu,
        gpu_gb=gpu_gb,
        memory_gb=memory_gb,
        unified=unified,
        disk_free_gb=round(shutil.disk_usage(existing).free / GIB, 1),
        suggestion=suggest(gpu_gb, memory_gb, unified),
    )
