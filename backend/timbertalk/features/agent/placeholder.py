# Der Platzhalter für den KI-Agenten: So lassen sich Aufnahme, Chat und Karten ohne KI vorführen
# und testen (S-17: „F8 testet gegen einen Platzhalter“). Er versteht nur Materialbuchungen, und
# zwar über feste Regeln: eine Zahl mit Einheit, ein Material aus dem Stamm und ein Projekt.
# Fehlt etwas oder passt mehreres, fragt er nach, statt zu raten.
#
# Der echte Agent (AP-4.4) und die Spracherkennung (AP-4.3) ersetzen genau diese Datei. service.py
# braucht davon nur NOTICE, MODE, transcribe(), reply() und execute() mit denselben Parametern.
# Gespeichert wird hier nichts: reply() plant nur, erst execute() bucht – nach der Bestätigung.

import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from sqlmodel import Session

from timbertalk.features.materials import service as materials
from timbertalk.features.projects import service as projects

NOTICE = "Testbetrieb ohne KI: Ich verstehe bisher nur Materialbuchungen."
MODE = "lokal"  # es verlässt nichts den Rechner

SAMPLE_TEXT = "2,5 m³ Konstruktionsvollholz verbaut"
SAMPLE_NOTICE = (
    "Das ist ein Beispielsatz, nicht Ihre Aufnahme – die Spracherkennung fehlt noch. "
    "Sie können ihn ändern."
)

MAX_OPTIONS = 6  # mehr Antwort-Knöpfe sind auf dem Handy unübersichtlich
TOOL_BOOK_MATERIAL = "material_buchen"  # Name aus S-14

# Wie Leute Einheiten sagen → wie sie im Materialstamm stehen.
UNITS = {
    "m³": ["m³", "m3", "kubikmeter", "kubik", "cbm"],
    "m²": ["m²", "m2", "quadratmeter", "qm"],
    "m": ["m", "meter", "lfm", "laufmeter"],
    "Stk": ["stk", "stück", "stücke"],
    "Pak": ["pak", "paket", "pakete"],
}
UNIT_BY_WORD = {word: unit for unit, words in UNITS.items() for word in words}

SIZE = re.compile(r"\d+\s*[x×]\s*\d+")  # Querschnitt wie 60×120 – keine Menge
NUMBER = re.compile(r"(?<![\w,.])(\d+(?:[.,]\d+)?)\s*([a-zäöüß]+[²³23]?)?(?![\w,.]*\d)", re.I)


@dataclass
class Reply:
    """Die Antwort des Agenten, bevor service.py sie speichert."""

    art: str  # entwurf | rueckfrage | info | fehler
    text: str
    options: list[str] = field(default_factory=list)
    changes: list[dict] = field(default_factory=list)
    tool: str | None = None
    args: dict = field(default_factory=dict)
    pending: dict = field(default_factory=dict)  # was bis zur Antwort auf eine Rückfrage gilt


def transcribe(audio: bytes) -> tuple[str, str | None]:
    """Text zur Aufnahme und ein Hinweis dazu. Der Platzhalter hört nicht zu: immer derselbe
    Beispielsatz."""
    return SAMPLE_TEXT, SAMPLE_NOTICE


def reply(session: Session, text: str, project_id: int | None, pending: dict) -> Reply:
    """Antwortet auf eine Eingabe: Karte, Rückfrage oder ein Satz.

    project_id ist das Projekt, das gerade offen ist (Kontext aus S-17). pending ist das, was die
    letzte Antwort mitgegeben hat – so weiß der Agent, worauf sich „Carport Berger“ bezieht.
    """
    if text.strip().casefold().rstrip(".!") in ("abbrechen", "stopp", "nein"):
        return Reply("info", "Gut, ich habe nichts gebucht.")

    known = {
        key: pending[key]
        for key in ("menge", "material_id", "projekt_id", "datum")
        if key in pending
    }
    asked = pending.get("frage")
    if asked:
        # Antwort auf eine Rückfrage: Knopf angetippt oder dasselbe getippt bzw. gesprochen.
        known.update(_answer(session, asked, text, pending.get("auswahl", {})))
        if asked not in known:
            quantity = _quantity(text)
            if not (quantity and quantity["einheit"]):
                return _again(pending)
            # Statt zu antworten, wurde etwas Neues gesagt („120 m Dachlatten“): von vorn.
            asked, known = None, {}
    if not asked:
        known["datum"] = _spoken_date(text).isoformat()
        if quantity := _quantity(text):
            known["menge"] = quantity
        # Das Projekt gleich merken – nach einer Rückfrage zum Material steht es nicht mehr da.
        named = _best_matches(text, _project_choices(session))
        if len(named) == 1:
            known["projekt_id"] = next(iter(named.values()))
    return _next_step(session, text, project_id, known)


def execute(session: Session, tool: str, args: dict) -> str:
    """Führt eine bestätigte Karte aus und gibt den Satz für den Chat zurück."""
    if tool != TOOL_BOOK_MATERIAL:
        raise ValueError(f"Die Aktion „{tool}“ kenne ich nicht.")
    if projects.get_project(session, args["projekt_id"]) is None:
        raise ValueError("Das Projekt gibt es nicht mehr.")
    booking = materials.book_material(
        session,
        args["projekt_id"],
        args["material_id"],
        Decimal(args["menge"]),
        date.fromisoformat(args["datum"]),
    )
    name = materials.get_material(session, booking.material_id).name
    project = projects.get_project(session, booking.project_id).name
    return f"Gebucht: {_german(args['menge'])} {booking.unit} {name} auf „{project}“."


# --- Schritt für Schritt zur Karte -------------------------------------------------


def _next_step(session: Session, text: str, project_id: int | None, known: dict) -> Reply:
    """Prüft der Reihe nach Material, Menge und Projekt. Das Erste, was fehlt, wird gefragt."""
    if "material_id" not in known:
        found = _best_matches(
            text, [(m.id, m.name, m.name) for m in materials.list_materials(session)]
        )
        if not found:
            return Reply(
                "info",
                "Das habe ich nicht verstanden. Nennen Sie Menge und Material, zum Beispiel "
                f"„{SAMPLE_TEXT}“.",
            )
        if len(found) > 1:
            return _ask("material_id", "Welches Material meinen Sie?", found, known)
        known["material_id"] = next(iter(found.values()))
    material = next(
        (m for m in materials.list_materials(session) if m.id == known["material_id"]), None
    )
    if material is None:
        return Reply("fehler", "Dieses Material gibt es nicht mehr.")
    if material.preis is None:
        return Reply("info", f"Für {material.name} ist noch kein Preis eingetragen.")

    quantity = known.get("menge")
    if quantity is None or quantity["einheit"] not in (None, material.einheit):
        known.pop("menge", None)
        question = (
            f"{material.name} wird in {material.einheit} gebucht. Wie viele {material.einheit}?"
        )
        return _ask("menge", question, {}, known)

    if "projekt_id" not in known:
        all_projects = projects.list_projects(session)
        if not all_projects:
            return Reply("info", "Es gibt noch kein Projekt, auf das ich buchen kann.")
        if any(p.id == project_id for p in all_projects):
            known["projekt_id"] = project_id
        else:
            choices = _project_choices(session)
            found = _best_matches(text, choices)
            if len(found) != 1:
                found = found or {label: pid for pid, label, _ in choices[:MAX_OPTIONS]}
                return _ask("projekt_id", "Auf welches Projekt?", found, known)
            known["projekt_id"] = next(iter(found.values()))
    project = projects.get_project(session, known["projekt_id"])
    if project is None:
        return Reply("fehler", "Dieses Projekt gibt es nicht mehr.")

    day = date.fromisoformat(known["datum"])
    amount = f"{_german(quantity['zahl'])} {material.einheit}"
    rows = [
        ("Material", material.name),
        ("Menge", amount),
        ("Projekt", f"{project.name} ({project.id})"),
        ("Datum", f"{day:%d.%m.%Y}"),
    ]
    return Reply(
        "entwurf",
        f"{amount} {material.name} auf „{project.name}“ buchen?",
        changes=[
            {"objekt": "materialbuchung", "feld": label, "alt": None, "neu": value}
            for label, value in rows
        ],
        tool=TOOL_BOOK_MATERIAL,
        args={
            "projekt_id": project.id,
            "material_id": material.id,
            "menge": quantity["zahl"],
            "datum": known["datum"],
        },
    )


def _ask(slot: str, question: str, choices: dict[str, int], known: dict) -> Reply:
    return Reply(
        "rueckfrage",
        question,
        options=list(choices),
        pending={**known, "frage": slot, "auswahl": choices, "text": question},
    )


def _again(pending: dict) -> Reply:
    """Die Antwort passte nicht zur Frage: dieselbe Frage noch einmal."""
    return Reply(
        "rueckfrage",
        f"Das passt nicht zur Frage. {pending['text']} Oder sagen Sie „Abbrechen“.",
        options=list(pending["auswahl"]),
        pending=pending,
    )


def _answer(session: Session, slot: str, text: str, choices: dict[str, int]) -> dict:
    """Deutet die Antwort auf eine Rückfrage. Passt sie nicht, bleibt das Ergebnis leer."""
    if slot == "menge":
        quantity = _quantity(text)
        return {"menge": quantity} if quantity else {}
    if text.strip() in choices:
        return {slot: choices[text.strip()]}
    found = _best_matches(text, [(value, label, label) for label, value in choices.items()])
    if not found and slot == "projekt_id":
        # Nicht unter den Vorschlägen: in allen Projekten suchen.
        found = _best_matches(text, _project_choices(session))
    return {slot: next(iter(found.values()))} if len(found) == 1 else {}


def _project_choices(session: Session) -> list[tuple[int, str, str]]:
    """Alle laufenden Projekte als (Nummer, Beschriftung, Suchtext), das neueste zuerst."""
    return [
        (p.id, f"{p.name} ({p.id})", f"{p.name} {p.customer_name} {p.id}")
        for p in projects.list_projects(session)
    ]


# --- Text deuten -------------------------------------------------------------------


def _quantity(text: str) -> dict | None:
    """Die Menge im Satz als {"zahl": "2.5", "einheit": "m³"}. Querschnitte zählen nicht."""
    hits = [
        (number.replace(",", "."), UNIT_BY_WORD.get(word.casefold()))
        for number, word in NUMBER.findall(SIZE.sub(" ", text))
    ]
    with_unit = [hit for hit in hits if hit[1]]
    if with_unit:
        number, unit = with_unit[0]
    elif len(hits) == 1:
        number, unit = hits[0]
    else:
        return None
    return {"zahl": number, "einheit": unit} if Decimal(number) > 0 else None


def _spoken_date(text: str) -> date:
    return date.today() - timedelta(days=1 if re.search(r"\bgestern\b", text, re.I) else 0)


def _words(text: str) -> set[str]:
    """Wörter ab 4 Zeichen und Querschnitte („60×120“), klein geschrieben."""
    sizes = {re.sub(r"\s*[x×]\s*", "×", size) for size in SIZE.findall(text)}
    return sizes | {word for word in re.findall(r"\w{4,}", text.casefold())}


def _best_matches(text: str, choices: list[tuple[int, str, str]]) -> dict[str, int]:
    """Vergleicht den Satz mit (Nummer, Beschriftung, Suchtext) und gibt die besten Treffer als
    {Beschriftung: Nummer} zurück – mehrere, wenn sie gleich gut passen."""
    said = _words(text)
    scores: dict[str, tuple[int, int]] = {}
    for number, label, search_text in choices:
        score = sum(
            any(a.startswith(b) or b.startswith(a) for b in said) for a in _words(search_text)
        )
        if score:
            # Zwei gleiche Namen: die Nummer macht sie unterscheidbar.
            scores[f"{label} ({number})" if label in scores else label] = (score, number)
    best = max((score for score, _ in scores.values()), default=0)
    found = {label: number for label, (score, number) in scores.items() if score == best}
    return dict(list(found.items())[:MAX_OPTIONS])


def _german(number: str) -> str:
    return number.replace(".", ",")
