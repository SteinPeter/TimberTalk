# Der Handy-Zugang über das VPN „WireGuard“ (F16, LS-04, LS-09, LN-06).
#
# Als VPN-Server läuft das mitgelieferte Programm wireproxy. Es braucht keine Administratorrechte
# und legt keine Netzwerkkarte an: Es nimmt nur verschlüsselte Pakete bekannter Handys an und
# reicht sie an TimberTalk auf diesem Rechner weiter. TimberTalk selbst lauscht weiter nur auf
# 127.0.0.1. Von außen ist also allein der VPN-Port offen, und ein Handy erreicht über das VPN
# nur TimberTalk, nicht das übrige Betriebsnetz.

import base64
import ipaddress
import os
import re
import shutil
import socket
import subprocess
import threading
import time
from collections.abc import Iterable
from pathlib import Path

import segno
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey

from timbertalk.features.setup import processes
from timbertalk.features.setup.models import VpnDevice
from timbertalk.settings import BACKEND_DIR, DATA_DIR, get_settings

NETWORK = ipaddress.ip_network("10.86.13.0/24")
SERVER_ADDRESS = NETWORK[1]
URL = f"http://{SERVER_ADDRESS}"
VPN_DIR = DATA_DIR / "vpn"
# Im installierten Programm liegen die Hilfsprogramme neben backend/ und frontend/.
PROGRAM_DIR = BACKEND_DIR.parent / "bin"

_lock = threading.Lock()
_process: subprocess.Popen | None = None


def program() -> str | None:
    """Der Pfad zu wireproxy: mitgeliefert oder – beim Entwickeln – im Suchpfad."""
    return shutil.which("wireproxy", path=str(PROGRAM_DIR)) or shutil.which("wireproxy")


# --- Schlüssel ------------------------------------------------------------------------


def _text(raw: bytes) -> str:
    return base64.b64encode(raw).decode()


def new_private_key() -> str:
    """Ein neuer privater WireGuard-Schlüssel."""
    return _text(X25519PrivateKey.generate().private_bytes_raw())


def public_key(private_key: str) -> str:
    """Der öffentliche Schlüssel zu einem privaten."""
    key = X25519PrivateKey.from_private_bytes(base64.b64decode(private_key))
    return _text(key.public_key().public_bytes_raw())


def _write_secret(path: Path, text: str) -> None:
    """Schreibt eine Datei, die nur das eigene Benutzerkonto lesen darf.

    Unter Windows schützt der Ordner: %LOCALAPPDATA% ist für andere Benutzer gesperrt.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(handle, "w", encoding="utf-8") as file:
        file.write(text)


def server_key() -> str:
    """Der private Schlüssel des Servers. Entsteht beim ersten Mal und bleibt danach gleich."""
    file = VPN_DIR / "server.key"
    if not file.exists():
        _write_secret(file, new_private_key())
    return file.read_text(encoding="utf-8").strip()


# --- Adressen -------------------------------------------------------------------------


def check_host(value: str) -> str:
    """Prüft die Adresse des Betriebs: ein Name wie „zimmerei.dyndns.org“ oder eine IP-Adresse."""
    host = value.strip().strip("[]").lower()
    if not host:
        return ""
    try:
        return str(ipaddress.ip_address(host))
    except ValueError:
        pass
    label = r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?"
    # Mindestens ein Punkt, und der letzte Teil ist keine Zahl („192.168.1“ ist keine Adresse).
    if len(host) > 253 or not re.fullmatch(rf"({label}\.)+(?!\d+$){label}", host):
        raise ValueError(
            f"„{value.strip()}“ ist keine Adresse. Erwartet wird ein Name wie "
            "„zimmerei.dyndns.org“ oder eine IP-Adresse, ohne „http://“ und ohne Port."
        )
    return host


def lan_address() -> str:
    """Die Adresse dieses Rechners im Betriebsnetz, leer ohne Netzwerk.

    Der Aufruf schickt nichts: Er fragt nur, welche Netzwerkkarte das System nehmen würde.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("192.0.2.1", 9))
        except OSError:
            return ""
        address = probe.getsockname()[0]
    return "" if ipaddress.ip_address(address).is_loopback else address


def next_address(used: Iterable[str]) -> str:
    """Die nächste freie Adresse für ein Handy."""
    taken = set(used)
    for address in list(NETWORK.hosts())[1:]:
        if str(address) not in taken:
            return str(address)
    raise ValueError("Es sind schon alle Adressen vergeben. Bitte zuerst ein Handy entfernen.")


# --- Einstellungen für Server und Handy ----------------------------------------------


def server_config(port: int, devices: Iterable[VpnDevice]) -> str:
    """Die Einstellungsdatei für wireproxy: Port, erlaubte Handys und das Ziel TimberTalk."""
    lines = [
        "[Interface]",
        f"Address = {SERVER_ADDRESS}/32",
        f"PrivateKey = {server_key()}",
        f"ListenPort = {port}",
    ]
    for device in devices:
        lines += [
            "",
            "[Peer]",
            f"PublicKey = {device.public_key}",
            f"AllowedIPs = {device.address}/32",
        ]
    lines += ["", "[TCPServerTunnel]", "ListenPort = 80"]
    lines += [f"Target = 127.0.0.1:{get_settings().port}", ""]
    return "\n".join(lines)


def phone_config(private_key: str, address: str, host: str, port: int) -> str:
    """Die Einstellungen für die WireGuard-App. Nur Verbindungen zu TimberTalk gehen ins VPN."""
    endpoint = f"[{host}]" if ":" in host else host
    return "\n".join(
        [
            "[Interface]",
            f"PrivateKey = {private_key}",
            f"Address = {address}/32",
            "",
            "[Peer]",
            f"PublicKey = {public_key(server_key())}",
            f"AllowedIPs = {SERVER_ADDRESS}/32",
            f"Endpoint = {endpoint}:{port}",
            "",
        ]
    )


def qr_image(text: str) -> str:
    """Der Text als QR-Code: ein SVG-Bild als data:-Adresse für <img>."""
    return segno.make(text, error="m").svg_data_uri(scale=5, border=4, light="#fff")


# --- Server starten und beenden ------------------------------------------------------


def restart(port: int, devices: list[VpnDevice]) -> None:
    """Startet den VPN-Server mit diesen Handys neu. Ein laufender wird vorher beendet."""
    global _process
    with _lock:
        processes.stop(_process)
        _process = None
        found = program()
        if found is None or not devices:
            return
        config = VPN_DIR / "server.conf"
        _write_secret(config, server_config(port, devices))
        _process = processes.start_guarded([found, "-c", str(config)], VPN_DIR / "vpn.log")
        # Ein belegter Port oder ein Fehler in der Datei beendet das Programm sofort wieder.
        for _ in range(10):
            if _process.poll() is not None:
                break
            time.sleep(0.05)


def stop() -> None:
    """Beendet den VPN-Server. Danach kommt kein Handy mehr hinein."""
    restart(0, [])


def running() -> bool:
    """Läuft der VPN-Server?"""
    return _process is not None and _process.poll() is None
