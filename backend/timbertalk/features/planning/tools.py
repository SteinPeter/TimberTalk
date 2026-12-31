"""S-09-Werkzeuge für Termine und Projektplanung (S-16)."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlmodel import Session

from timbertalk.features.planning import service
from timbertalk.features.planning.models import EntryIn, ProjectScheduleIn


@dataclass(frozen=True)
class Tool:
    name: str
    beschreibung: str
    art: str
    schema_ein: dict
    schema_aus: dict
    beispiel: dict
    function: Callable


TOOLS: dict[str, Tool] = {}


def _register(
    name: str, beschreibung: str, art: str, schema_ein: dict, schema_aus: dict, beispiel: dict
):
    def decorator(function: Callable):
        TOOLS[name] = Tool(name, beschreibung, art, schema_ein, schema_aus, beispiel, function)
        return function

    return decorator


@_register(
    "termin_anlegen",
    "Legt einen Termin für Baustelle, Kunde oder Aufmaß an und zeigt Doppelbelegungen.",
    "direkt",
    {
        "type": "object",
        "required": ["titel", "start", "personen"],
        "properties": {
            "titel": {"type": "string"},
            "start": {"type": "string", "format": "date"},
            "personen": {"type": "array", "items": {"type": "integer"}},
        },
    },
    {"type": "object", "required": ["entry", "warnings"]},
    {"titel": "Aufmaß Berger", "start": "2026-12-10", "personen": [1]},
)
def termin_anlegen(session: Session, args: dict) -> dict:
    data = EntryIn(
        title=args["titel"],
        start_date=date.fromisoformat(args["start"]),
        end_date=date.fromisoformat(args["ende"]) if args.get("ende") else None,
        project_id=args.get("projekt_id"),
        people=args["personen"],
        kind=args.get("art", "appointment"),
        location=args.get("ort", ""),
    )
    return service.create_entry(session, data, created_by=None).model_dump(mode="json")


@_register(
    "termin_verschieben",
    "Verschiebt oder verlängert einen bestehenden Termin.",
    "direkt",
    {
        "type": "object",
        "required": ["termin_id", "start", "personen"],
        "properties": {
            "termin_id": {"type": "integer"},
            "start": {"type": "string", "format": "date"},
            "personen": {"type": "array", "items": {"type": "integer"}},
        },
    },
    {"type": "object", "required": ["entry", "warnings"]},
    {"termin_id": 1, "start": "2026-12-11", "personen": [1]},
)
def termin_verschieben(session: Session, args: dict) -> dict:
    data = EntryIn(
        title=args.get("titel", "Termin"),
        start_date=date.fromisoformat(args["start"]),
        end_date=date.fromisoformat(args["ende"]) if args.get("ende") else None,
        people=args["personen"],
        project_id=args.get("projekt_id"),
        kind=args.get("art", "appointment"),
    )
    return service.update_entry(session, args["termin_id"], data, None).model_dump(mode="json")


@_register(
    "gantt_anzeigen",
    "Zeigt alle aktiven Projekte mit ihrem automatisch berechneten Zeitraum.",
    "lesen",
    {
        "type": "object",
        "properties": {
            "von": {"type": "string", "format": "date"},
            "bis": {"type": "string", "format": "date"},
        },
    },
    {"type": "object", "required": ["projekte"]},
    {"von": "2026-12-01", "bis": "2027-01-31"},
)
def gantt_anzeigen(session: Session, args: dict) -> dict:
    start = date.fromisoformat(args["von"]) if args.get("von") else None
    end = date.fromisoformat(args["bis"]) if args.get("bis") else None
    return {
        "status": "ok",
        "projekte": [item.model_dump(mode="json") for item in service.gantt(session, start, end)],
    }


@_register(
    "gantt_verschieben",
    "Verschiebt oder verlängert einen Projektbalken mit Versionsprüfung.",
    "direkt",
    {
        "type": "object",
        "required": ["projekt_id", "version"],
        "properties": {
            "projekt_id": {"type": "integer"},
            "start": {"type": "string", "format": "date"},
            "ende": {"type": "string", "format": "date"},
            "dauer_tage": {"type": "integer"},
            "version": {"type": "integer"},
        },
    },
    {"type": "object", "required": ["status", "projekt"]},
    {"projekt_id": 1, "start": "2026-12-03", "dauer_tage": 6, "version": 1},
)
def gantt_verschieben(session: Session, args: dict) -> dict:
    data = ProjectScheduleIn(
        start_date=date.fromisoformat(args["start"]) if args.get("start") else None,
        end_date=date.fromisoformat(args["ende"]) if args.get("ende") else None,
        duration_days=args.get("dauer_tage"),
        version=args["version"],
    )
    project = service.move_project(session, args["projekt_id"], data)
    return {"status": "ok", "projekt": project.model_dump(mode="json")}


@_register(
    "tagesuebersicht",
    "Liefert die Termine und den offenen Projektstand für heute.",
    "lesen",
    {"type": "object", "properties": {"tag": {"type": "string", "format": "date"}}},
    {"type": "object", "required": ["day", "entries", "open_project_count"]},
    {"tag": "2026-12-10"},
)
def tagesuebersicht(session: Session, args: dict) -> dict:
    day = date.fromisoformat(args["tag"]) if args.get("tag") else date.today()
    return service.today_overview(session, 0, True, day).model_dump(mode="json")


def list_tools() -> list[Tool]:
    return list(TOOLS.values())


def call_tool(session: Session, name: str, args: dict[str, Any]) -> dict:
    tool = TOOLS.get(name)
    if tool is None:
        return {
            "status": "fehler",
            "fehler": {"code": "unbekannt", "meldung": f"Werkzeug {name} gibt es nicht."},
        }
    if not isinstance(args, dict):
        return {
            "status": "fehler",
            "fehler": {"code": "ungueltig", "meldung": "Eingaben müssen ein Objekt sein."},
        }
    missing = [
        field
        for field in tool.schema_ein.get("required", [])
        if field not in args or args[field] is None
    ]
    if missing:
        return {
            "status": "rueckfrage",
            "rueckfrage": {"feld": missing[0], "frage": f"Bitte {missing[0]} angeben."},
        }
    try:
        return tool.function(session, args)
    except (TypeError, ValueError, LookupError) as error:
        return {"status": "fehler", "fehler": {"code": "ungueltig", "meldung": str(error)}}
