"""S-09-Werkzeuge des Rechnungsfeatures."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from sqlmodel import Session

from timbertalk.features.invoices import service
from timbertalk.features.invoices.models import CancelIn, ConfirmIn, InvoiceCreate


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
    "rechnung_vorschau",
    "Berechnet eine Rechnung aus bestätigten Stunden, Materialien und Fahrten.",
    "lesen",
    {
        "type": "object",
        "required": ["projekt_id"],
        "properties": {"projekt_id": {"type": "integer"}},
    },
    {"type": "object", "required": ["status", "total_net", "total_gross"]},
    {"projekt_id": 1},
)
def rechnung_vorschau(session: Session, args: dict) -> dict:
    result = service.preview(session, InvoiceCreate(project_id=args["projekt_id"]))
    return {"status": "ok", "daten": result.model_dump(mode="json")}


@_register(
    "rechnung_entwurf_anlegen",
    "Legt eine Rechnung als Entwurf zur Prüfung an.",
    "entwurf",
    {
        "type": "object",
        "required": ["projekt_id"],
        "properties": {"projekt_id": {"type": "integer"}},
    },
    {"type": "object", "required": ["invoice_id", "status"]},
    {"projekt_id": 1},
)
def rechnung_entwurf_anlegen(session: Session, args: dict) -> dict:
    result = service.create_draft(session, InvoiceCreate(project_id=args["projekt_id"]))
    return {"status": "ok", "invoice_id": result.id, "daten": result.model_dump(mode="json")}


@_register(
    "rechnung_freigeben",
    "Schreibt einen geprüften Rechnungsentwurf fest; danach ist er unveränderbar.",
    "entwurf",
    {
        "type": "object",
        "required": ["rechnung_id", "bestaetigt"],
        "properties": {"rechnung_id": {"type": "integer"}, "bestaetigt": {"type": "boolean"}},
    },
    {"type": "object", "required": ["status", "invoice_id"]},
    {"rechnung_id": 1, "bestaetigt": True},
)
def rechnung_freigeben(session: Session, args: dict) -> dict:
    result = service.release(session, args["rechnung_id"], ConfirmIn(confirm=args["bestaetigt"]))
    return result.model_dump(mode="json")


@_register(
    "rechnung_stornieren",
    "Storniert eine festgeschriebene Rechnung und erzeugt eine Korrekturrechnung.",
    "entwurf",
    {
        "type": "object",
        "required": ["rechnung_id", "grund", "bestaetigt"],
        "properties": {
            "rechnung_id": {"type": "integer"},
            "grund": {"type": "string"},
            "bestaetigt": {"type": "boolean"},
        },
    },
    {"type": "object", "required": ["status", "correction_invoice_id"]},
    {"rechnung_id": 1, "grund": "Fehler in der Position", "bestaetigt": True},
)
def rechnung_stornieren(session: Session, args: dict) -> dict:
    result = service.cancel(
        session, args["rechnung_id"], CancelIn(reason=args["grund"], confirm=args["bestaetigt"])
    )
    return result.model_dump(mode="json")


@_register(
    "rechnung_e_rechnung",
    "Gibt eine festgeschriebene Rechnung als XRechnung-XML aus.",
    "lesen",
    {
        "type": "object",
        "required": ["rechnung_id"],
        "properties": {"rechnung_id": {"type": "integer"}},
    },
    {"type": "object", "required": ["xml"]},
    {"rechnung_id": 1},
)
def rechnung_e_rechnung(session: Session, args: dict) -> dict:
    return {"status": "ok", "xml": service.xrechnung(session, args["rechnung_id"]).decode("utf-8")}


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
    except (ValueError, LookupError) as error:
        return {"status": "fehler", "fehler": {"code": "ungueltig", "meldung": str(error)}}
