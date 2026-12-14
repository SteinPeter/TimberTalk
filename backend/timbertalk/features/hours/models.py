# Tabellen des Features „Stunden buchen“ (F4) als SQLModel-Klassen, dazu Antwort- und
# Eingabeklassen. Die Tabellennamen beginnen mit `hours_`.
#
# Stunden sind eine Menge und deshalb Decimal (Speichertyp aus Block 1): In der Datenbank liegen
# sie als Text, zeichengenau, z. B. „7.50“. So gibt es keine Rundungsfehler in den Summen.
#
# Die Tabelle heißt `hours_booking`. Die Grundversion speicherte Minuten in `hours_entry`; weil es
# noch keine Migrationen gibt, bekommt der neue Speichertyp eine neue Tabelle, die beim Start von
# selbst entsteht. Die alte Tabelle wird nicht mehr gelesen.

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Column, String
from sqlalchemy.types import TypeDecorator
from sqlmodel import Field, SQLModel


class DecimalText(TypeDecorator):
    """Speichert ein Decimal als Text und liest es als Decimal – SQLite kennt kein Decimal."""

    impl = String
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return None if value is None else str(Decimal(value))

    def process_result_value(self, value, dialect):
        return None if value is None else Decimal(value)


class HoursBooking(SQLModel, table=True):
    """Gebuchte Arbeitszeit einer Person an einem Tag, wahlweise auf ein Projekt."""

    __tablename__ = "hours_booking"

    id: int | None = Field(default=None, primary_key=True)
    account_id: int = Field(index=True)  # wer gearbeitet hat (Konto aus F10)
    work_date: date = Field(index=True)
    hours: Decimal = Field(sa_column=Column(DecimalText, nullable=False))  # ohne Pausen, „7.50“
    project_id: int | None = Field(default=None, index=True)  # Projektnummer (F3), freiwillig
    title: str = ""  # wofür, z. B. „Carport Berger“ – aus dem Kalender oder von Hand
    note: str = ""
    calendar_entry_id: int | None = None  # aus welchem Kalendertermin (F8) vorgeschlagen
    created_by: int | None = None  # wer gebucht hat (bei „für andere buchen“ nicht die Person)
    created_at: datetime
    updated_at: datetime | None = None  # zuletzt geändert


# Zustände eines Entwurfs aus einem KI-Werkzeug (S-09 / S-10).
DRAFT_OPEN = "offen"
DRAFT_CONFIRMED = "bestaetigt"
DRAFT_DISCARDED = "verworfen"


class HoursDraft(SQLModel, table=True):
    """Ein noch nicht bestätigter Entwurf eines KI-Werkzeugs: buchen, ändern oder löschen.

    Bis Feature F7 eine gemeinsame Entwurfstabelle mitbringt, hält F4 seine Entwürfe hier
    (wie F3 in `projects_draft`). Erst `confirm_draft()` führt die Aktion aus – mit den Rechten
    der Person, die bestätigt.
    """

    __tablename__ = "hours_draft"

    id: int | None = Field(default=None, primary_key=True)
    action: str  # book, update, delete
    hours_id: int | None = None  # welche Buchung (bei update und delete)
    payload_json: str = "{}"  # die geprüften Angaben (bei book und update)
    requested_by: int  # für wen das Werkzeug lief
    status: str = Field(default=DRAFT_OPEN, index=True)
    created_at: datetime


# --- Eingaben und Antworten (keine Tabellen) ------------------------------------


class HoursIn(SQLModel):
    """Eingabe: Stunden buchen. Ohne account_id für sich selbst."""

    work_date: date
    hours: Decimal  # z. B. „7.5“
    project_id: int | None = None
    title: str = ""
    note: str = ""
    calendar_entry_id: int | None = None
    account_id: int | None = None  # nur mit dem Recht „hours.manage“ für jemand anderen


class HoursChange(SQLModel):
    """Eingabe: eine Buchung ändern. Es werden immer alle Felder geschickt."""

    work_date: date
    hours: Decimal
    project_id: int | None = None
    title: str = ""
    note: str = ""


class DayIn(SQLModel):
    """Eingabe: mehrere Vorschläge eines Tages auf einmal bestätigen."""

    items: list[HoursIn]


class HoursInfo(SQLModel):
    """Gebuchte Stunden für die Anzeige."""

    id: int
    account_id: int
    person: str
    work_date: date
    hours: Decimal
    project_id: int | None
    title: str
    note: str
    calendar_entry_id: int | None = None


class ProjectSum(SQLModel):
    """Summe der Stunden auf einem Projekt (project_id None: ohne Projekt)."""

    project_id: int | None
    hours: Decimal


class PersonSum(SQLModel):
    """Summe der Stunden einer Person."""

    account_id: int
    person: str
    hours: Decimal


class HoursSummary(SQLModel):
    """Summen im Zeitraum: gesamt, je Projekt und je Mitarbeiter."""

    start: date
    end: date
    total: Decimal
    per_project: list[ProjectSum]
    per_person: list[PersonSum]


class Suggestion(SQLModel):
    """Ein Vorschlag aus dem Kalender für einen Tag."""

    calendar_entry_id: int
    title: str
    project_id: int | None
    hours: Decimal  # Vorschlag: Arbeitszeit laut Kalender minus Pause, sonst 8
    time: str  # z. B. „07:00–16:00“ oder „ganzer Tag“
    booked: bool  # schon gebucht?
