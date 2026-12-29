# Die Werkzeuge des Features „Stunden buchen“ (F4) nach Werkzeug-Standard S-09 für die
# Schnittstelle S-13: Stunden abfragen, buchen, ändern und löschen – damit sie später auch per
# Sprache gehen. Jedes Werkzeug ruft nur Funktionen aus service.py auf.
#
# Bis der gemeinsame Dekorator `@werkzeug` im Kern (AP-0.5 / F7) im Repository liegt, hat dieses
# Feature einen kleinen eigenen Katalog `TOOLS` mit denselben Feldern wie in S-09 (wie F3 und F5).
# Sobald der gemeinsame Baustein da ist, wird nur der Dekorator getauscht.
#
# Regeln aus S-09: Namen deutsch in snake_case mit Verb. Mengen als Dezimal-Text („8.50“), Datum
# als JJJJ-MM-TT, Nummern als Zahl. Fehlt eine Angabe, antwortet das Werkzeug mit „rueckfrage“,
# statt zu raten. Schreibende Werkzeuge legen nur einen Entwurf an, den ein Mensch bestätigt
# (S-10, `service.confirm_draft()`).
#
# Anders als bei Projekten zählt hier, WER fragt: Ein Geselle sieht und bucht nur seine eigenen
# Stunden. Darum bekommt `call_tool()` den Aufrufer (`Caller`) mit seinen Rechten.
#
# Die Beispiele laufen im Test (test_hours.py, `example_data`) als Max (Person 1, Geselle) auf:
#   Buchung 1: Max, 2026-11-30, 8.50 h, Projekt 17 „Carport Berger“
#   Buchung 2: Max, 2026-12-01, 2.50 h, Projekt 18 „Aufmaß“
#   Buchung 3: Tom (Person 2), 2026-11-30, 7.00 h, Projekt 17 – für Max unsichtbar

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlmodel import Session

from timbertalk.features.hours import service
from timbertalk.features.hours.models import HoursChange, HoursIn, HoursInfo

KIND_READ = "lesen"  # führt direkt aus
KIND_DRAFT = "entwurf"  # legt nur einen Entwurf an, der Mensch bestätigt (S-10)


@dataclass(frozen=True)
class Caller:
    """Wer ein Werkzeug aufruft – mit den Rechten aus F10."""

    account_id: int
    view_all: bool = False  # „hours.view_all“: Stunden aller sehen
    may_manage: bool = False  # „hours.manage“: für andere buchen, ändern, löschen


@dataclass(frozen=True)
class Tool:
    """Ein registriertes Werkzeug mit Beschreibung, JSON-Schemata und prüfbarem Beispiel (S-09)."""

    name: str
    beschreibung: str  # 1–2 Sätze für das Modell, deutsch
    art: str
    schema_ein: dict  # JSON-Schema der Eingaben
    schema_aus: dict  # JSON-Schema von „daten“ (nur bei lesenden Werkzeugen)
    beispiel: dict  # {"args": Beispielaufruf, "ergebnis": das dokumentierte Ergebnis}
    modul: str
    function: Callable


# Der Katalog: Name → Werkzeug.
TOOLS: dict[str, Tool] = {}


def werkzeug(
    *,
    name: str,
    beschreibung: str,
    art: str,
    schema_ein: dict,
    schema_aus: dict,
    beispiel: dict,
    modul: str = "A",
):
    """Registriert eine Funktion als Werkzeug nach dem Standard S-09."""

    def register(function: Callable) -> Callable:
        if name in TOOLS:
            raise RuntimeError(f"Das Werkzeug „{name}“ ist schon registriert.")
        TOOLS[name] = Tool(
            name, beschreibung, art, schema_ein, schema_aus, beispiel, modul, function
        )
        return function

    return register


# --- Antworten und Umwandlungen -------------------------------------------------


def _ok(**fields) -> dict:
    return {"status": "ok", **fields}


def _question(field: str, question: str, options: list | None = None) -> dict:
    """Antwort mit Rückfrage nach S-09: Feld, Frage und mögliche Antworten."""
    return {
        "status": "rueckfrage",
        "rueckfrage": {"feld": field, "frage": question, "optionen": options or []},
    }


def _error(code: str, message: str) -> dict:
    return {"status": "fehler", "fehler": {"code": code, "meldung": message}}


def _parse_date(value: str) -> date:
    """Liest ein Datum im Format JJJJ-MM-TT (S-09)."""
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    raise ValueError(f"„{value}“ ist kein Datum. Erwartet wird JJJJ-MM-TT.")


def _parse_hours(value: str) -> Decimal:
    """Liest Stunden als Dezimal-Text, z. B. „8.5“ oder „8,5“ (S-09: Mengen nie als float)."""
    try:
        return Decimal(value.strip().replace(",", "."))
    except InvalidOperation:
        raise ValueError(f"„{value}“ ist keine Stundenzahl. Beispiel: „8.50“.") from None


def _text(value: Decimal) -> str:
    """Stunden als Dezimal-Text mit zwei Nachkommastellen, z. B. „8.50“."""
    return str(value.quantize(service.CENT))


def _booking(info: HoursInfo) -> dict:
    return {
        "buchung_id": info.id,
        "mitarbeiter_id": info.account_id,
        "mitarbeiter": info.person,
        "datum": info.work_date.isoformat(),
        "stunden": _text(info.hours),
        "projekt_id": info.project_id,
        "beschreibung": info.title,
        "notiz": info.note,
    }


# Die Typnamen aus JSON-Schema und was sie in Python sind.
_JSON_TYPES: dict[str, type] = {
    "object": dict,
    "array": list,
    "string": str,
    "integer": int,
    "boolean": bool,
    "null": type(None),
}


def schema_violation(value: Any, schema: dict, field: str = "") -> str | None:
    """Prüft einen Wert gegen ein JSON-Schema und nennt den ersten Verstoß mit Feldnamen.

    Kann nur, was die Schemata dieser Datei benutzen: type, properties, additionalProperties und
    items. Eine Bibliothek dafür gibt es im Projekt nicht.
    """
    label = f"„{field}“" if field else "Die Eingabe"
    allowed = schema.get("type")
    if allowed is not None:
        names = allowed if isinstance(allowed, list) else [allowed]
        # `type(...) is` statt isinstance, weil True in Python auch eine Zahl wäre.
        if not any(type(value) is _JSON_TYPES[name] for name in names):
            return f"{label} hat den falschen Typ, erwartet: {' oder '.join(names)}."
    if isinstance(value, dict):
        properties = schema.get("properties", {})
        for key, item in value.items():
            path = f"{field}.{key}" if field else key
            if key in properties:
                violation = schema_violation(item, properties[key], path)
                if violation:
                    return violation
            elif schema.get("additionalProperties") is False:
                return f"„{path}“ ist kein bekanntes Feld."
    if isinstance(value, list) and "items" in schema:
        for index, item in enumerate(value):
            violation = schema_violation(item, schema["items"], f"{field}[{index}]")
            if violation:
                return violation
    return None


# Bausteine der Schemata.
_DATE = {"type": "string", "format": "date"}
_HOURS = {"type": "string", "description": "Stunden als Dezimal-Text, z. B. „8.50“"}
_BOOKING_SCHEMA = {
    "type": "object",
    "properties": {
        "buchung_id": {"type": "integer"},
        "mitarbeiter_id": {"type": "integer"},
        "mitarbeiter": {"type": "string"},
        "datum": {"type": "string"},
        "stunden": {"type": "string"},
        "projekt_id": {"type": ["integer", "null"]},
        "beschreibung": {"type": "string"},
        "notiz": {"type": "string"},
    },
}


# --- Die Werkzeuge (S-13) -------------------------------------------------------


@werkzeug(
    name="stunden_abfragen",
    beschreibung="Zeigt gebuchte Stunden in einem Zeitraum (höchstens 62 Tage) mit Summe je "
    "Projekt und je Mitarbeiter. Ohne Recht „Stunden aller sehen“ nur die eigenen.",
    art=KIND_READ,
    schema_ein={
        "type": "object",
        "properties": {
            "von": _DATE,
            "bis": _DATE,
            "mitarbeiter_id": {"type": "integer"},
            "projekt_id": {"type": "integer"},
        },
        "required": ["von", "bis"],
        "additionalProperties": False,
    },
    schema_aus={
        "type": "object",
        "properties": {
            "buchungen": {"type": "array", "items": _BOOKING_SCHEMA},
            "summe": {"type": "string"},
            "je_projekt": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "projekt_id": {"type": ["integer", "null"]},
                        "stunden": {"type": "string"},
                    },
                },
            },
            "je_mitarbeiter": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "mitarbeiter_id": {"type": "integer"},
                        "mitarbeiter": {"type": "string"},
                        "stunden": {"type": "string"},
                    },
                },
            },
        },
    },
    beispiel={
        "args": {"von": "2026-11-30", "bis": "2026-12-06"},
        "ergebnis": {
            "status": "ok",
            "daten": {
                "buchungen": [
                    {
                        "buchung_id": 1,
                        "mitarbeiter_id": 1,
                        "mitarbeiter": "Max",
                        "datum": "2026-11-30",
                        "stunden": "8.50",
                        "projekt_id": 17,
                        "beschreibung": "Carport Berger",
                        "notiz": "",
                    },
                    {
                        "buchung_id": 2,
                        "mitarbeiter_id": 1,
                        "mitarbeiter": "Max",
                        "datum": "2026-12-01",
                        "stunden": "2.50",
                        "projekt_id": 18,
                        "beschreibung": "Aufmaß",
                        "notiz": "",
                    },
                ],
                "summe": "11.00",
                "je_projekt": [
                    {"projekt_id": 17, "stunden": "8.50"},
                    {"projekt_id": 18, "stunden": "2.50"},
                ],
                "je_mitarbeiter": [{"mitarbeiter_id": 1, "mitarbeiter": "Max", "stunden": "11.00"}],
            },
        },
    },
)
def stunden_abfragen(
    session: Session,
    caller: Caller,
    von: str,
    bis: str,
    mitarbeiter_id: int | None = None,
    projekt_id: int | None = None,
) -> dict:
    start, end = _parse_date(von), _parse_date(bis)
    args = (session, start, end, caller.account_id, caller.view_all, mitarbeiter_id, projekt_id)
    bookings = service.list_hours(*args)
    summary = service.summarize_hours(*args)
    return _ok(
        daten={
            "buchungen": [_booking(info) for info in bookings],
            "summe": _text(summary.total),
            "je_projekt": [
                {"projekt_id": s.project_id, "stunden": _text(s.hours)} for s in summary.per_project
            ],
            "je_mitarbeiter": [
                {"mitarbeiter_id": s.account_id, "mitarbeiter": s.person, "stunden": _text(s.hours)}
                for s in summary.per_person
            ],
        }
    )


@werkzeug(
    name="stunden_buchen",
    beschreibung="Bucht Arbeitsstunden an einem Tag auf ein Projekt oder mit kurzer "
    "Beschreibung, als Entwurf zur Bestätigung. Ohne mitarbeiter_id für den Aufrufer selbst.",
    art=KIND_DRAFT,
    schema_ein={
        "type": "object",
        "properties": {
            "datum": _DATE,
            "stunden": _HOURS,
            "projekt_id": {"type": "integer"},
            "beschreibung": {"type": "string"},
            "notiz": {"type": "string"},
            "mitarbeiter_id": {"type": "integer"},
        },
        "required": ["datum", "stunden"],
        "additionalProperties": False,
    },
    schema_aus={"type": "object", "properties": {}},
    beispiel={
        "args": {"datum": "2026-12-02", "stunden": "8.5", "projekt_id": 17},
        "ergebnis": {"status": "ok", "entwurf_id": 1},
    },
)
def stunden_buchen(
    session: Session,
    caller: Caller,
    datum: str,
    stunden: str,
    projekt_id: int | None = None,
    beschreibung: str = "",
    notiz: str = "",
    mitarbeiter_id: int | None = None,
) -> dict:
    if projekt_id is None and not beschreibung.strip():
        return _question("projekt_id", "Auf welches Projekt oder wofür sollen die Stunden?")
    data = HoursIn(
        work_date=_parse_date(datum),
        hours=_parse_hours(stunden),
        project_id=projekt_id,
        title=beschreibung,
        note=notiz,
        account_id=mitarbeiter_id,
    )
    draft_id = service.book_draft(session, data, caller.account_id, caller.may_manage)
    return _ok(entwurf_id=draft_id)


@werkzeug(
    name="stunden_aendern",
    beschreibung="Ändert eine gebuchte Stundenbuchung (Datum, Stunden, Projekt, Beschreibung "
    "oder Notiz) als Entwurf zur Bestätigung. Nicht genannte Felder bleiben.",
    art=KIND_DRAFT,
    schema_ein={
        "type": "object",
        "properties": {
            "buchung_id": {"type": "integer"},
            "felder": {
                "type": "object",
                "properties": {
                    "datum": _DATE,
                    "stunden": _HOURS,
                    "projekt_id": {"type": ["integer", "null"]},
                    "beschreibung": {"type": "string"},
                    "notiz": {"type": "string"},
                },
                "additionalProperties": False,
            },
        },
        "required": ["buchung_id", "felder"],
        "additionalProperties": False,
    },
    schema_aus={"type": "object", "properties": {}},
    beispiel={
        "args": {"buchung_id": 1, "felder": {"stunden": "9"}},
        "ergebnis": {"status": "ok", "entwurf_id": 1},
    },
)
def stunden_aendern(session: Session, caller: Caller, buchung_id: int, felder: dict) -> dict:
    if not felder:
        return _question("felder", "Was soll an der Buchung geändert werden?")
    current = service.get_hours(session, buchung_id, caller.account_id, caller.may_manage)
    change = HoursChange(
        work_date=_parse_date(felder["datum"]) if "datum" in felder else current.work_date,
        hours=_parse_hours(felder["stunden"]) if "stunden" in felder else current.hours,
        project_id=felder.get("projekt_id", current.project_id),
        title=felder.get("beschreibung", current.title),
        note=felder.get("notiz", current.note),
    )
    draft_id = service.update_draft(
        session, buchung_id, change, caller.account_id, caller.may_manage
    )
    return _ok(entwurf_id=draft_id)


@werkzeug(
    name="stunden_loeschen",
    beschreibung="Löscht eine Stundenbuchung als Entwurf zur Bestätigung. Fremde Buchungen nur "
    "mit dem Recht „Stunden für andere buchen und löschen“.",
    art=KIND_DRAFT,
    schema_ein={
        "type": "object",
        "properties": {"buchung_id": {"type": "integer"}},
        "required": ["buchung_id"],
        "additionalProperties": False,
    },
    schema_aus={"type": "object", "properties": {}},
    beispiel={
        "args": {"buchung_id": 2},
        "ergebnis": {"status": "ok", "entwurf_id": 1},
    },
)
def stunden_loeschen(session: Session, caller: Caller, buchung_id: int) -> dict:
    draft_id = service.delete_draft(session, buchung_id, caller.account_id, caller.may_manage)
    return _ok(entwurf_id=draft_id)


# --- Aufrufen -------------------------------------------------------------------


def call_tool(session: Session, name: str, args: dict, caller: Caller) -> dict:
    """Ruft ein Werkzeug mit seinen Eingaben auf und gibt immer eine Antwort mit `status` zurück.

    Entspricht `call_tool` aus S-09: unbekanntes Werkzeug → fehler „unbekannt“, fehlende
    Pflichtangabe → rueckfrage, Verstoß gegen das Schema oder die Regeln → fehler „ungueltig“,
    fehlendes Recht → fehler „verboten“. Eine freiwillige Angabe mit null gilt als nicht gemacht.
    """
    tool = TOOLS.get(name)
    if tool is None:
        return _error("unbekannt", f"Ein Werkzeug „{name}“ gibt es nicht.")
    if not isinstance(args, dict):
        return _error("ungueltig", "Die Eingaben müssen ein Objekt mit benannten Feldern sein.")

    for field in tool.schema_ein.get("required", []):
        value = args.get(field)
        if value is None or (isinstance(value, str) and not value.strip()):
            return _question(field, f"Es fehlt die Angabe „{field}“.")

    given = {key: value for key, value in args.items() if value is not None}
    violation = schema_violation(given, tool.schema_ein)
    if violation:
        return _error("ungueltig", violation)

    try:
        return tool.function(session, caller, **given)
    except PermissionError as error:
        return _error("verboten", str(error))
    except (ValueError, LookupError) as error:
        return _error("ungueltig", str(error))
