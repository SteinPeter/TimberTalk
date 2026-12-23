# Einstellungen des Backends. Die Werte kommen aus der Umgebung oder aus backend/.env.
# Ist TimberTalk mit dem Installationsprogramm installiert (F16), liegen Daten und Einstellungen
# außerhalb des Programmordners – so überstehen sie jedes Update.

import os
import sys
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Der Ordner backend/. Davon ausgehend liegt die Datenbank immer am selben Platz,
# egal aus welchem Ordner der Server gestartet wird.
BACKEND_DIR = Path(__file__).resolve().parent.parent

# Wahr im installierten Programm (PyInstaller setzt `sys.frozen`), sonst falsch.
INSTALLED = bool(getattr(sys, "frozen", False))


def installed_data_dir() -> Path:
    """Der Datenordner des installierten Programms, wie das Betriebssystem ihn vorsieht."""
    if sys.platform == "win32":
        return Path(os.environ["LOCALAPPDATA"]) / "TimberTalk"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "TimberTalk"
    base = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share"
    return Path(base) / "timbertalk"


def _data_dir() -> Path:
    """TIMBERTALK_DATA_DIR, sonst je nach Betriebsart der übliche Ordner."""
    if chosen := os.environ.get("TIMBERTALK_DATA_DIR"):
        return Path(chosen)
    return installed_data_dir() if INSTALLED else BACKEND_DIR / "data"


DATA_DIR = _data_dir()


class Settings(BaseSettings):
    """Einstellungen dieser Installation; jeder Wert hat einen brauchbaren Standard."""

    model_config = SettingsConfigDict(
        env_prefix="TIMBERTALK_",
        env_file=(DATA_DIR if INSTALLED else BACKEND_DIR) / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Adresse der Datenbank. Standard: die SQLite-Datei backend/data/timbertalk.db
    database_url: str = f"sqlite:///{DATA_DIR / 'timbertalk.db'}"

    # Adresse, auf der der Server lauscht.
    host: str = "127.0.0.1"
    port: int = 8000

    # Während der Entwicklung: Vor der ersten Anmeldung zeigt die Anmeldeseite ein Fenster mit den
    # Anmeldedaten (Erst-Konto admin/admin, Standardpasswort). Im installierten Programm aus.
    # Sonst im Betrieb ausschalten: TIMBERTALK_DEV_LOGIN_HINT=false in backend/.env.
    dev_login_hint: bool = not INSTALLED

    # Demo: Eine neue, leere Datenbank bekommt beim Start einen Beispielbetrieb (timbertalk/demo.py)
    # und der Demo-Modus (ohne Passwort anmelden) ist an, bis jemand ihn ausschaltet. Im
    # installierten Programm aus. Sonst für den Betrieb: TIMBERTALK_DEMO=false in backend/.env.
    demo: bool = not INSTALLED


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Liest die Einstellungen einmal und merkt sie sich."""
    return Settings()
