# Tabellen des Features „Installation, Handy-Zugang und lokale KI“ (F16) sowie die Eingabe- und
# Antwortklassen. Alle Tabellennamen beginnen mit `setup_`.
#
# Private Schlüssel stehen in keiner Tabelle: Der des Servers liegt in einer geschützten Datei
# (vpn.py), der eines Handys nur in dessen QR-Code.

from datetime import datetime

from sqlmodel import Field, SQLModel

# Die beiden KI-Modi aus dem Lastenheft (LN-08).
MODE_LOCAL = "lokal"
MODE_SUBSCRIPTION = "abo"


# --- Tabellen -------------------------------------------------------------------------


class VpnSettings(SQLModel, table=True):
    """Die Einstellungen des Handy-Zugangs – genau eine Zeile mit der Nummer 1."""

    __tablename__ = "setup_vpn"

    id: int = Field(default=1, primary_key=True)
    enabled: bool = False
    public_host: str = ""  # Adresse des Betriebs im Internet; leer: nur im Betriebs-WLAN
    port: int = 51820  # UDP, der einzige Port, der von außen offen sein muss


class VpnDevice(SQLModel, table=True):
    """Ein Handy, das über das VPN auf TimberTalk zugreifen darf."""

    __tablename__ = "setup_vpn_device"

    id: int | None = Field(default=None, primary_key=True)
    name: str  # z. B. „Handy Max“
    address: str = Field(unique=True)  # Adresse im VPN, z. B. 10.86.13.2
    public_key: str
    created_at: datetime


# --- Eingaben und Antworten (keine Tabellen) -----------------------------------------


class VpnSettingsIn(SQLModel):
    """Eingabe: Handy-Zugang ein- oder ausschalten und die Adresse des Betriebs festlegen."""

    enabled: bool
    public_host: str = Field(default="", max_length=253)
    port: int = 51820


class DeviceIn(SQLModel):
    """Eingabe: ein neues Handy."""

    name: str = Field(max_length=60)


class DeviceInfo(SQLModel):
    """Ein eingerichtetes Handy für die Liste."""

    id: int
    name: str
    created_at: datetime


class DeviceCode(SQLModel):
    """Ein QR-Code: das Bild als data:-Adresse und wofür er gilt."""

    label: str
    hint: str
    image: str


class NewDevice(SQLModel):
    """Ein gerade eingerichtetes Handy mit seinen QR-Codes. Die gibt es nur dieses eine Mal."""

    device: DeviceInfo
    codes: list[DeviceCode]
    url: str  # die Adresse, die man am Handy öffnet


class VpnInfo(SQLModel):
    """Der Stand des Handy-Zugangs für die Oberfläche."""

    available: bool  # liegt das VPN-Programm bei?
    enabled: bool
    running: bool
    problem: str  # leer, wenn alles läuft
    public_host: str
    port: int
    lan_address: str  # Adresse dieses Rechners im Betriebsnetz
    url: str
    devices: list[DeviceInfo]


class Hardware(SQLModel):
    """Das Ergebnis der Hardware-Prüfung mit dem vorgeschlagenen KI-Modus."""

    gpu: str  # Name der größten Grafikkarte, leer: keine gefunden
    gpu_gb: float
    memory_gb: float
    unified: bool  # Apple-Chip: Grafik und Programme teilen sich den Speicher
    disk_free_gb: float
    suggestion: str  # MODE_LOCAL oder MODE_SUBSCRIPTION


class AiInfo(SQLModel):
    """Der Stand der lokalen KI für die Oberfläche."""

    hardware: Hardware
    model: str
    download_gb: float  # ungefähr, für Programm und Modell
    needed_disk_gb: float
    state: str  # siehe STATE_… in ollama.py
    step: str  # was gerade geschieht, z. B. „Modell laden“
    progress: float | None  # 0 bis 1, None: unbekannt
    problem: str
    own_program: bool  # hat TimberTalk Ollama selbst geladen?
