# Tabellen des Features „Spracheingabe und Chat“ (F17) als SQLModel-Klassen, dazu die Formen der
# Anfragen und Antworten. Die deutschen Feldnamen stehen so in der Schnittstelle S-17.
# Mengen stehen als Dezimal-Text („2.5“) in `args`, nie als float.

from datetime import datetime
from typing import Any, Literal

from pydantic import Base64Bytes
from sqlmodel import JSON, Column, Field, SQLModel

# Zustand einer Aktionskarte
CARD_OPEN = "offen"
CARD_DONE = "ausgefuehrt"
CARD_REJECTED = "verworfen"

MAX_TEXT = 2000  # Zeichen je Nachricht
MAX_AUDIO_BASE64 = 14_000_000  # als Base64-Text; das sind rund 10 MB Aufnahme

# --- Tabellen ---------------------------------------------------------------------


class Conversation(SQLModel, table=True):
    """Ein Gespräch. Es gehört zu einem Konto (OP-45), nicht zu einem Gerät."""

    __tablename__ = "agent_conversation"

    id: str = Field(primary_key=True)  # zufällig, damit man Nummern nicht raten kann
    account_id: int = Field(index=True)
    updated_at: datetime
    # Was zu einer offenen Rückfrage schon bekannt ist. Den Inhalt kennt nur der Agent.
    pending: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))


class ChatMessage(SQLModel, table=True):
    """Eine Zeile im Gespräch: von der Person oder vom Assistenten."""

    __tablename__ = "agent_message"

    id: int | None = Field(default=None, primary_key=True)
    conversation_id: str = Field(index=True, foreign_key="agent_conversation.id")
    from_user: bool
    text: str
    kind: str = "info"  # entwurf | rueckfrage | info | fehler (S-17: antwort.art)
    options: list[str] = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    created_at: datetime
    # Nur bei einer Aktionskarte (kind = entwurf): was gebucht würde und ob es entschieden ist.
    # Die id dieser Zeile ist die entwurf_id aus S-17.
    card_state: str | None = None
    changes: list[dict] = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    tool: str | None = None
    args: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))


class AgentSetting(SQLModel, table=True):
    """Eine Einstellung des Assistenten für den ganzen Betrieb, z. B. sein Name."""

    __tablename__ = "agent_setting"

    key: str = Field(primary_key=True)
    value: str


# --- Anfragen und Antworten (S-17) ------------------------------------------------


class Kontext(SQLModel):
    """Wo die Person gerade ist – hilft dem Agenten, „dieses Projekt“ zu verstehen."""

    seite: str | None = None
    projekt_id: int | None = None
    design_id: int | None = None


class MessageIn(SQLModel):
    """Eine Eingabe: Text oder eine Aufnahme (Base64)."""

    modul: Literal["A", "B"]
    text: str | None = Field(default=None, max_length=MAX_TEXT)
    audio: Base64Bytes | None = Field(default=None, max_length=MAX_AUDIO_BASE64)
    kontext: Kontext | None = None
    gespraech_id: str | None = None


class Aenderung(SQLModel):
    """Eine geplante Änderung auf der Karte (Form aus S-10)."""

    objekt: str
    feld: str
    alt: str | None = None
    neu: str | None = None


class Antwort(SQLModel):
    """Was der Agent antwortet. `aenderungen` ergänzt S-17 um die Zeilen der Karte aus S-10."""

    art: Literal["entwurf", "rueckfrage", "info", "fehler"]
    text: str
    entwurf_id: int | None = None
    optionen: list[str] = []
    needs_confirmation: bool = False
    aenderungen: list[Aenderung] = []


class MessageOut(SQLModel):
    erkannter_text: str
    antwort: Antwort
    gespraech_id: str
    modus: Literal["lokal", "abo"]


class ConfirmIn(SQLModel):
    entwurf_id: int
    aktion: Literal["bestaetigen", "verwerfen"]
    gespraech_id: str | None = None


class ConfirmOut(SQLModel):
    status: Literal["ausgefuehrt", "verworfen", "fehler"]
    text: str


# --- Ergänzungen zu S-17 für die Oberfläche ---------------------------------------


class TranscribeIn(SQLModel):
    """Eine Aufnahme, die nur in Text umgewandelt wird – die Person prüft ihn vor dem Senden."""

    audio: Base64Bytes = Field(max_length=MAX_AUDIO_BASE64)


class TranscribeOut(SQLModel):
    text: str
    modus: Literal["lokal", "abo"]
    hinweis: str | None = None  # z. B. dass der Text nur ein Beispiel ist


class MessageInfo(SQLModel):
    """Eine Zeile des gespeicherten Gesprächs, wie die Oberfläche sie zeigt."""

    id: int
    von_mir: bool
    text: str
    art: str
    optionen: list[str]
    aenderungen: list[Aenderung]
    karte: str | None  # offen | ausgefuehrt | verworfen – oder keine Karte


class AgentState(SQLModel):
    """Alles, was der Chat beim Öffnen braucht."""

    name: str
    begruessung: str
    beispiele: list[str]
    hinweis: str | None
    gespraech_id: str | None
    nachrichten: list[MessageInfo]


class AgentName(SQLModel):
    name: str
