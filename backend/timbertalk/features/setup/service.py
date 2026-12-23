# Die Logik des Features „Installation, Handy-Zugang und lokale KI“ (F16) als einfache Funktionen.
# Die Einzelheiten stehen in eigenen Dateien: vpn.py (Handy-Zugang), hardware.py (Prüfung),
# ollama.py (lokale KI), updates.py (Kopie vor einem Update), processes.py (Hilfsprogramme).
# Fehler: ValueError – die Angabe passt nicht (422), LookupError – gibt es nicht (404).

import threading
from datetime import UTC, datetime

from sqlmodel import Session, select

from timbertalk.features.setup import hardware, ollama, vpn
from timbertalk.features.setup.models import (
    AiInfo,
    DeviceCode,
    DeviceInfo,
    NewDevice,
    VpnDevice,
    VpnInfo,
    VpnSettings,
    VpnSettingsIn,
)
from timbertalk.settings import DATA_DIR

# --- Handy-Zugang (VPN) --------------------------------------------------------------

# Änderungen laufen nacheinander. Sonst könnte eine mit einer alten Liste den VPN-Server als Letzte
# neu starten, und ein eben entferntes Handy käme wieder hinein.
_changing = threading.RLock()


def _settings(session: Session) -> VpnSettings:
    return session.get(VpnSettings, 1) or VpnSettings()


def _devices(session: Session) -> list[VpnDevice]:
    return list(session.exec(select(VpnDevice).order_by(VpnDevice.name)))


def _device_info(device: VpnDevice) -> DeviceInfo:
    return DeviceInfo(id=device.id, name=device.name, created_at=device.created_at)


def apply_vpn(session: Session) -> None:
    """Bringt den VPN-Server auf den Stand der Datenbank – beim Start und nach jeder Änderung."""
    with _changing:
        settings = _settings(session)
        if settings.enabled:
            vpn.restart(settings.port, _devices(session))
        else:
            vpn.stop()


def vpn_info(session: Session) -> VpnInfo:
    """Der Stand des Handy-Zugangs samt der eingerichteten Handys."""
    settings = _settings(session)
    devices = _devices(session)
    available = vpn.program() is not None
    running = vpn.running()
    problem = ""
    if not available:
        problem = "Das VPN-Programm fehlt. Es gehört zum installierten TimberTalk."
    elif settings.enabled and devices and not running:
        problem = (
            f"Der Handy-Zugang ist nicht gestartet. Benutzt ein anderes Programm den UDP-Port "
            f"{settings.port}? Näheres steht in {vpn.VPN_DIR / 'vpn.log'}."
        )
    return VpnInfo(
        available=available,
        enabled=settings.enabled,
        running=running,
        problem=problem,
        public_host=settings.public_host,
        port=settings.port,
        lan_address=vpn.lan_address(),
        url=vpn.URL,
        devices=[_device_info(device) for device in devices],
    )


def save_vpn(session: Session, data: VpnSettingsIn) -> VpnInfo:
    """Schaltet den Handy-Zugang ein oder aus und merkt sich Adresse und Port."""
    if not 1024 <= data.port <= 65535:
        raise ValueError("Der Port muss zwischen 1024 und 65535 liegen.")
    settings = _settings(session)
    settings.enabled = data.enabled
    settings.public_host = vpn.check_host(data.public_host)
    settings.port = data.port
    session.add(settings)
    session.commit()
    apply_vpn(session)
    return vpn_info(session)


def add_device(session: Session, name: str) -> NewDevice:
    """Richtet ein Handy ein und gibt seine QR-Codes zurück.

    Darin steht der private Schlüssel des Handys. Er wird nirgends gespeichert; geht der Code
    verloren, entfernt man das Handy und richtet es neu ein.
    """
    name = name.strip()
    if not name:
        raise ValueError("Bitte einen Namen angeben, z. B. „Handy Max“.")
    settings = _settings(session)
    if not settings.enabled:
        raise ValueError("Bitte zuerst den Handy-Zugang einschalten.")
    with _changing:
        devices = _devices(session)
        if name.casefold() in {device.name.casefold() for device in devices}:
            raise ValueError(f"Ein Handy „{name}“ gibt es schon.")
        lan = vpn.lan_address()
        if not settings.public_host and not lan:
            raise ValueError("Dieser Rechner ist mit keinem Netzwerk verbunden.")

        private_key = vpn.new_private_key()
        device = VpnDevice(
            name=name,
            address=vpn.next_address(device.address for device in devices),
            public_key=vpn.public_key(private_key),
            created_at=datetime.now(UTC),
        )
        session.add(device)
        session.commit()
        apply_vpn(session)

    codes = []
    if settings.public_host:
        codes.append(("Unterwegs", "Über Mobilfunk und fremdes WLAN.", settings.public_host))
    if lan:
        codes.append(("Im Betrieb", "Im WLAN des Betriebs, auch ohne Internet.", lan))
    return NewDevice(
        device=_device_info(device),
        codes=[
            DeviceCode(
                label=label,
                hint=hint,
                image=vpn.qr_image(
                    vpn.phone_config(private_key, device.address, host, settings.port)
                ),
            )
            for label, hint, host in codes
        ],
        url=vpn.URL,
    )


def remove_device(session: Session, device_id: int) -> None:
    """Sperrt ein Handy aus: Sein Schlüssel gilt ab sofort nicht mehr."""
    device = session.get(VpnDevice, device_id)
    if device is None:
        raise LookupError(f"Handy {device_id} gibt es nicht.")
    session.delete(device)
    session.commit()
    apply_vpn(session)


# --- Lokale KI -----------------------------------------------------------------------


def ai_info() -> AiInfo:
    """Hardware-Prüfung, vorgeschlagener KI-Modus und Stand der lokalen KI."""
    job = ollama.job()
    return AiInfo(
        hardware=hardware.check(DATA_DIR),
        model=ollama.MODEL,
        download_gb=ollama.DOWNLOAD_GB,
        needed_disk_gb=ollama.NEEDED_DISK_GB,
        state=ollama.state(),
        step=job.step,
        progress=job.progress,
        problem=job.problem,
        own_program=ollama.own_program() is not None,
    )


def install_ai() -> AiInfo:
    """Beginnt, das lokale Modell zu laden. Der Fortschritt steht danach in ai_info()."""
    if ollama.state() == ollama.STATE_MISSING:
        free = hardware.check(DATA_DIR).disk_free_gb
        if free < ollama.NEEDED_DISK_GB:
            raise ValueError(
                f"Auf der Festplatte sind nur {free:.0f} GB frei. Nötig sind etwa "
                f"{ollama.NEEDED_DISK_GB:.0f} GB."
            )
        ollama.install()
    return ai_info()


def cancel_ai() -> AiInfo:
    """Bricht das Laden ab. Beim nächsten Mal geht es dort weiter, wo es aufgehört hat."""
    ollama.cancel()
    return ai_info()


def remove_ai() -> AiInfo:
    """Löscht das von TimberTalk geladene KI-Programm samt Modell."""
    ollama.remove()
    return ai_info()


# --- Für den Start und das Ende des Programms (launcher.py) ---------------------------


def start_helpers(session: Session) -> None:
    """Startet beim Programmstart, was eingerichtet ist: Handy-Zugang und lokale KI."""
    apply_vpn(session)
    ollama.start_if_present()


def stop_helpers() -> None:
    """Beendet beim Programmende alle Hilfsprogramme."""
    vpn.stop()
    ollama.stop()
