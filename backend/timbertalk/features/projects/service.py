# Die Logik des Features „Projekte“ (F3) als einfache Funktionen.
# Jede Funktion bekommt als ersten Parameter die Datenbank-Sitzung: `session: Session`.
# Andere Features (z. B. Team B über S-03, F2 Kunden, F4 Stunden, F5 Material, F12 Planung)
# benutzen dieses Feature ausschließlich über die Funktionen in dieser Datei.

import json
from datetime import date, timedelta
from typing import Any

from sqlalchemy.dialects.sqlite import insert
from sqlmodel import Session, func, select, update

from timbertalk.features.customers import service as customers_service
from timbertalk.features.projects.models import (
    DRAFT_STATUS_CONFIRMED,
    DRAFT_STATUS_OPEN,
    DRAFT_STATUS_REJECTED,
    LONG_TEXT,
    PROJECT_STATUSES,
    SHORT_TEXT,
    STATUS_ANGEFRAGT,
    STATUS_IN_ARBEIT,
    CustomerInfo,
    CustomerLookupResponse,
    CustomerProjects,
    Project,
    ProjectDraft,
    ProjectInfo,
)

# Höchstzahl für KI-Suchen nach S-09 („höchstens 10 Treffer“).
MAX_SEARCH_RESULTS = 10
# Obergrenze für geplante Projektdauer in Tagen (10 Jahre).
MAX_DURATION_DAYS = 3650
# Größte Nummer, die SQLite speichern kann. Größere Zahlen führen sonst zum Absturz.
MAX_ID = 2**63 - 1

# Monat, in dem das Geschäftsjahr beginnt (1 = Januar).
FISCAL_YEAR_START_MONTH = 1
# Die Projektnummer ist das Geschäftsjahr mit vier laufenden Stellen: 20260001 bis 20269999.
NUMBERS_PER_YEAR = 9999
# So oft wird eine neue Nummer versucht, wenn gleichzeitig angelegt wird.
_NUMBER_ATTEMPTS = 100

# Felder, die `update_project` und `update_project_draft` annehmen.
_UPDATE_FIELDS = {
    "customer_id",
    "customer_name",
    "name",
    "baustelle",
    "status",
    "start_date",
    "duration_days",
    "end_date",
    "notes",
    "archived",
}

# Weitere Schreibweisen für den Status „in_arbeit“.
_STATUS_ALIASES = {
    "in arbeit": STATUS_IN_ARBEIT,
    "in-arbeit": STATUS_IN_ARBEIT,
}


class OutdatedProjectError(ValueError):
    """Jemand anderes hat das Projekt inzwischen geändert (Fehler „veraltet“ nach S-10)."""

    def __init__(self, project_id: int) -> None:
        super().__init__(
            f"Projekt {project_id} wurde inzwischen geändert. Bitte den neuen Stand ansehen "
            "und die Änderung wiederholen."
        )


# --- Prüfungen und Hilfen -------------------------------------------------------


def _is_id(value: Any) -> bool:
    """Wahr, wenn der Wert eine ganze Zahl ist, die als Nummer in der Datenbank stehen kann."""
    return isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= MAX_ID


def _require_id(value: Any, label: str) -> int:
    """Prüft, dass eine Nummer eine ganze Zahl ab 1 ist (keine bool, kein Text)."""
    if not _is_id(value):
        raise ValueError(f"{label} muss eine ganze Zahl ab 1 sein.")
    return value


def _require_text(value: Any, label: str) -> str:
    """Prüft, dass ein Pflichttext nicht leer und nicht zu lang ist, und entfernt Ränder."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} darf nicht leer sein.")
    return _clean_text(value, label)


def _clean_text(value: Any, label: str, max_length: int = SHORT_TEXT) -> str:
    """Säubert einen optionalen Text und prüft seine Länge.

    Die Länge wird auch hier geprüft, weil Werkzeuge und Entwürfe nicht über die API kommen.
    """
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ValueError(f"{label}: Textangabe erwartet.")
    cleaned = value.strip()
    if len(cleaned) > max_length:
        raise ValueError(f"{label} darf höchstens {max_length} Zeichen lang sein.")
    return cleaned


def _require_status(value: Any) -> str:
    """Prüft den Projektstatus und normalisiert die Schreibweise „in Arbeit“ → „in_arbeit“."""
    if not isinstance(value, str):
        raise ValueError("Status muss ein Text sein.")
    cleaned = value.strip().lower()
    cleaned = _STATUS_ALIASES.get(cleaned, cleaned)
    if cleaned not in PROJECT_STATUSES:
        allowed = ", ".join(PROJECT_STATUSES)
        raise ValueError(f"Unbekannter Status „{value}“. Erlaubt sind: {allowed}.")
    return cleaned


def _require_date(value: Any, label: str) -> date | None:
    """Prüft, dass ein Datum wirklich ein Datum (oder leer) ist."""
    if value is not None and type(value) is not date:
        raise ValueError(f"{label} muss ein Datum sein.")
    return value


def _validate_schedule(
    start_date: date | None,
    duration_days: int | None,
    end_date: date | None,
) -> tuple[date | None, int | None, date | None]:
    """Prüft Beginn, Dauer und Ende und ergänzt das Enddatum, wenn Beginn und Dauer bekannt sind."""
    _require_date(start_date, "Startdatum")
    _require_date(end_date, "Enddatum")
    if duration_days is not None and (
        isinstance(duration_days, bool)
        or not isinstance(duration_days, int)
        or duration_days < 1
        or duration_days > MAX_DURATION_DAYS
    ):
        raise ValueError(
            f"Die Dauer muss eine ganze Zahl zwischen 1 und {MAX_DURATION_DAYS} Tagen sein."
        )
    if start_date is not None and end_date is not None and end_date < start_date:
        raise ValueError("Das Enddatum darf nicht vor dem Startdatum liegen.")
    if start_date is not None and duration_days is not None:
        try:
            computed = start_date + timedelta(days=duration_days - 1)
        except OverflowError:
            raise ValueError("Das Enddatum liegt zu weit in der Zukunft.") from None
        if end_date is None:
            end_date = computed
        elif end_date != computed:
            raise ValueError("Dauer und Enddatum passen nicht zusammen.")
    return start_date, duration_days, end_date


def _merge_schedule(
    project: Project,
    changes: dict[str, Any],
) -> tuple[date | None, int | None, date | None]:
    """Verbindet geänderte Angaben zum Zeitraum mit den gespeicherten.

    Maßgeblich ist, was sich wirklich ändert: Bei neuem Beginn oder neuer Dauer rückt das Ende
    nach, bei neuem Ende (und gleicher Dauer) rückt die Dauer nach. Ein unverändert
    mitgeschicktes Feld zählt nicht als Änderung.
    """
    start = _require_date(changes.get("start_date", project.start_date), "Startdatum")
    duration = changes.get("duration_days", project.duration_days)
    end = _require_date(changes.get("end_date", project.end_date), "Enddatum")

    duration_changed = duration != project.duration_days
    start_changed = start != project.start_date
    end_changed = end != project.end_date

    if start is not None and duration is not None and end is not None:
        if not end_changed and (start_changed or duration_changed):
            end = None  # wird aus Beginn und Dauer neu berechnet
        elif end_changed and not duration_changed and end >= start:
            duration = (end - start).days + 1
    return _validate_schedule(start, duration, end)


def customers_from_f2_available() -> bool:
    """Meldet, ob der Service von Feature F2 (`customers/service.py`) schon bereitsteht."""
    return all(
        callable(getattr(customers_service, name, None))
        for name in ("get_customer", "list_customers")
    )


def _placeholder_name(customer_id: int) -> str:
    """Der Anzeigename eines Kunden, dessen Namen noch niemand kennt."""
    return f"Kunde #{customer_id}"


def _stored_customer_names(session: Session, except_project: int | None = None) -> dict[int, str]:
    """Übergang ohne F2: die an Projekten gespeicherten Namen als Kundennummer → Name."""
    names: dict[int, str] = {}
    for row in session.exec(select(Project)).all():
        if row.id != except_project and row.customer_name:
            names[row.customer_id] = row.customer_name
    return names


def _transition_customer_name(
    session: Session,
    customer_id: int,
    name: Any,
    except_project: int | None = None,
) -> str:
    """Übergang ohne F2: Eine Kundennummer hat nur einen Namen.

    Ist die Nummer schon unter einem anderen Namen bekannt, wird abgelehnt – so hängt ein
    Tippfehler in der Nummer das Projekt nicht still an einen fremden Kunden.
    """
    cleaned = _clean_text(name, "Kundenname")
    if cleaned == _placeholder_name(customer_id):
        cleaned = ""
    known = _stored_customer_names(session, except_project).get(customer_id, "")
    if cleaned and known and cleaned.casefold() != known.casefold():
        raise ValueError(
            f"Kunde {customer_id} ist schon als „{known}“ bekannt. Bitte die Kundennummer "
            "prüfen oder den Namen leer lassen."
        )
    return known or cleaned


def _resolve_customer_for_write(
    session: Session,
    customer_id: Any,
    fallback_name: Any = "",
    except_project: int | None = None,
) -> tuple[int, str]:
    """Prüft die Kundennummer beim Speichern.

    Ist F2 (`customers/service.py`) vorhanden, muss der Kunde dort existieren und darf nicht
    archiviert sein; sein aktueller Name wird übernommen. Ohne F2 ist eine gültige
    Kundennummer ab 1 Pflicht.
    """
    if customer_id is None:
        raise ValueError(
            "Ein Projekt braucht einen Kunden und lässt sich ohne Kunde nicht speichern."
        )
    cid = _require_id(customer_id, "Kunde")

    if customers_from_f2_available():
        customer = customers_service.get_customer(session, cid)
        if customer is None:
            raise LookupError(f"Kunde {cid} gibt es nicht.")
        if getattr(customer, "archived", False):
            raise ValueError(
                f"Kunde {cid} ({customer.name}) ist archiviert. Bitte zuerst den Kunden "
                "wiederherstellen."
            )
        return cid, customer.name

    return cid, _transition_customer_name(session, cid, fallback_name, except_project)


def _customer_name_map(session: Session) -> dict[int, str]:
    """Baut eine Zuordnung Kundennummer → Name (aus F2, sonst aus den Projekten)."""
    if customers_from_f2_available():
        return {c.id: c.name for c in customers_service.list_customers(session)}
    return _stored_customer_names(session)


def _to_project_info(
    session: Session,
    project: Project,
    customer_names: dict[int, str] | None = None,
) -> ProjectInfo:
    """Macht aus einer Tabellenzeile das Antwortobjekt `ProjectInfo` (inkl. S-03-Felder)."""
    if customer_names is None:
        customer_names = _customer_name_map(session)
    name = customer_names.get(project.customer_id, "")
    if not name and customers_from_f2_available():
        # Die Liste von F2 lässt archivierte Kunden weg, deshalb hier einzeln nachfragen.
        customer = get_customer(session, project.customer_id)
        if customer is not None:
            name = customer.name
    name = name or project.customer_name or _placeholder_name(project.customer_id)

    return ProjectInfo(
        id=project.id,  # type: ignore[arg-type]
        name=project.name,
        customer_id=project.customer_id,
        customer_name=name,
        baustelle=project.site_address,
        status=project.status,
        start_date=project.start_date,
        duration_days=project.duration_days,
        end_date=project.end_date,
        notes=project.notes,
        archived=project.archived,
        version=project.version,
    )


def _get_project_row(session: Session, project_id: int) -> Project:
    """Holt eine Projektzeile oder meldet LookupError."""
    pid = _require_id(project_id, "Projektnummer")
    project = session.get(Project, pid)
    if project is None:
        raise LookupError(f"Projekt {pid} gibt es nicht.")
    return project


# --- Schnittstelle S-03 (für Team B und andere Features) ------------------------


def get_project(session: Session, project_id: int) -> ProjectInfo | None:
    """Liefert ein Projekt mit Kunde und Baustelle (S-03). Unbekannte ID → None."""
    if not _is_id(project_id):
        return None
    project = session.get(Project, project_id)
    if project is None:
        return None
    return _to_project_info(session, project)


def get_customer(session: Session, customer_id: int) -> CustomerInfo | None:
    """Liefert einen Kunden mit id und name (S-03). Unbekannte ID → None.

    Delegiert an `customers/service.py` (F2), sobald dort Kunden bereitstehen.
    Bis dahin liest die Funktion den Kunden aus bereits angelegten Projekten.
    """
    if not _is_id(customer_id):
        return None
    if customers_from_f2_available():
        customer = customers_service.get_customer(session, customer_id)
        if customer is None:
            return None
        return CustomerInfo(id=customer.id, name=customer.name)

    statement = select(Project.id).where(Project.customer_id == customer_id).limit(1)
    if session.exec(statement).first() is None:
        return None
    name = _stored_customer_names(session).get(customer_id)
    return CustomerInfo(id=customer_id, name=name or _placeholder_name(customer_id))


def list_customers(session: Session) -> CustomerLookupResponse:
    """Liefert bekannte Kunden für die Auswahl im Frontend (aus F2 oder aus Projekten).

    F2 lässt archivierte Kunden weg – für sie lässt sich kein Projekt anlegen.
    """
    if customers_from_f2_available():
        source = "customers"
        items = [
            CustomerInfo(id=c.id, name=c.name) for c in customers_service.list_customers(session)
        ]
    else:
        source = "fallback"
        names = _stored_customer_names(session)
        used = set(session.exec(select(Project.customer_id)).all())
        items = [
            CustomerInfo(id=cid, name=names.get(cid) or _placeholder_name(cid)) for cid in used
        ]
    items.sort(key=lambda item: (item.name.casefold(), item.id))
    return CustomerLookupResponse(source=source, customers=items)


# --- Projekte lesen und suchen --------------------------------------------------


def list_projects(
    session: Session,
    *,
    text: str | None = None,
    customer_id: int | None = None,
    status: str | None = None,
    include_archived: bool = False,
    limit: int | None = None,
) -> list[ProjectInfo]:
    """Sucht und filtert Projekte nach Text, Kunde, Status und Archiv-Kennzeichen."""
    statement = select(Project)
    if not include_archived:
        statement = statement.where(Project.archived == False)  # noqa: E712
    if customer_id is not None:
        cid = _require_id(customer_id, "Kunde")
        statement = statement.where(Project.customer_id == cid)
    if text is not None and not isinstance(text, str):
        raise ValueError("Der Suchtext muss ein Text sein.")
    if status is not None and status != "":
        checked_status = _require_status(status)
        statement = statement.where(Project.status == checked_status)

    statement = statement.order_by(
        Project.archived.asc(),  # type: ignore[attr-defined]
        Project.id.desc(),  # type: ignore[union-attr]
    )
    rows = session.exec(statement).all()
    customer_names = _customer_name_map(session)
    infos = [_to_project_info(session, row, customer_names) for row in rows]

    if text is not None and text.strip():
        terms = [term for term in text.casefold().split() if term]
        infos = [
            info
            for info in infos
            if all(
                term
                in (
                    f"{info.name} {info.customer_name} {info.baustelle} {info.notes} "
                    f"#{info.id} Nr. {info.id}"
                ).casefold()
                for term in terms
            )
        ]

    if limit is not None:
        return infos[:limit]
    return infos


def list_projects_for_customer(
    session: Session,
    customer_id: int,
    *,
    include_archived: bool = False,
) -> list[ProjectInfo]:
    """Liefert alle Projekte eines Kunden (u. a. für die Kundenliste in F2)."""
    return list_projects(
        session,
        customer_id=customer_id,
        include_archived=include_archived,
    )


def list_customer_projects(
    session: Session,
    *,
    include_archived: bool = False,
) -> list[CustomerProjects]:
    """Gruppiert Projekte je Kunde – zeigt auch Kunden ohne Projekt, wenn F2 aktiv ist."""
    lookup = list_customers(session)
    all_projects = list_projects(session, include_archived=include_archived)
    by_customer: dict[int, list[ProjectInfo]] = {}
    for project in all_projects:
        by_customer.setdefault(project.customer_id, []).append(project)

    result: list[CustomerProjects] = []
    seen_ids: set[int] = set()
    for customer in lookup.customers:
        seen_ids.add(customer.id)
        projects = by_customer.get(customer.id, [])
        if lookup.source == "customers" or projects:
            result.append(CustomerProjects(customer=customer, projects=projects))

    # Falls noch Projekte zu Kundennummern existieren, die nicht in der Kundenliste stehen.
    for cid, projects in sorted(by_customer.items()):
        if cid not in seen_ids:
            customer = CustomerInfo(id=cid, name=projects[0].customer_name)
            result.append(CustomerProjects(customer=customer, projects=projects))
    return result


# --- Projektnummern -------------------------------------------------------------


def _next_project_number(session: Session, today: date) -> int:
    """Die nächste freie Projektnummer im Geschäftsjahr von `today`, z. B. 20260002.

    Das Geschäftsjahr heißt nach dem Kalenderjahr, in dem es beginnt. Es zählt die höchste
    vergebene Nummer, auch von archivierten Projekten – keine Nummer wird zweimal vergeben.
    """
    year = today.year if today.month >= FISCAL_YEAR_START_MONTH else today.year - 1
    first = year * 10_000 + 1
    last = year * 10_000 + NUMBERS_PER_YEAR
    statement = select(func.max(Project.id)).where(Project.id >= first, Project.id <= last)
    highest = session.exec(statement).one()
    if highest is None:
        return first
    if highest >= last:
        raise ValueError(f"Für das Geschäftsjahr {year} sind alle Projektnummern vergeben.")
    return highest + 1


def _insert_with_next_number(session: Session, project: Project, today: date) -> int:
    """Schreibt das neue Projekt unter der nächsten freien Nummer (noch ohne commit).

    Legt gerade jemand anderes an und nimmt dieselbe Nummer, schreibt „ON CONFLICT DO NOTHING“
    nichts, und es wird die nächste versucht. Weil dabei weder ein Fehler noch ein rollback
    entsteht, bleibt der in `confirm_draft()` abgeschlossene Entwurf in der Sitzung erhalten.
    """
    for _ in range(_NUMBER_ATTEMPTS):
        number = _next_project_number(session, today)
        statement = (
            insert(Project)
            .values(**project.model_dump(exclude={"id"}), id=number)
            .on_conflict_do_nothing(index_elements=["id"])
        )
        if session.exec(statement).rowcount == 1:
            return number
    raise ValueError("Es ließ sich keine Projektnummer vergeben. Bitte noch einmal versuchen.")


# --- Projekte anlegen, ändern, Status setzen, archivieren -----------------------


def create_project(
    session: Session,
    *,
    customer_id: int,
    name: str,
    baustelle: str = "",
    status: str = STATUS_ANGEFRAGT,
    start_date: date | None = None,
    duration_days: int | None = None,
    end_date: date | None = None,
    notes: str = "",
    customer_name: str = "",
    today: date | None = None,
) -> ProjectInfo:
    """Legt ein neues Projekt zu einem Kunden an. Ohne Kunde wird abgelehnt.

    Die Projektnummer richtet sich nach dem Tag des Anlegens (`today`, sonst heute), nicht nach
    dem geplanten Beginn.
    """
    cid, resolved_customer_name = _resolve_customer_for_write(session, customer_id, customer_name)
    cleaned_name = _require_text(name, "Projektname")
    cleaned_site = _clean_text(baustelle, "Baustelle")
    checked_status = _require_status(status)
    cleaned_notes = _clean_text(notes, "Notiz", LONG_TEXT)
    start_date, duration_days, end_date = _validate_schedule(start_date, duration_days, end_date)

    project = Project(
        customer_id=cid,
        customer_name=resolved_customer_name,
        name=cleaned_name,
        site_address=cleaned_site,
        status=checked_status,
        start_date=start_date,
        duration_days=duration_days,
        end_date=end_date,
        notes=cleaned_notes,
        archived=False,
    )
    number = _insert_with_next_number(session, project, today or date.today())
    session.commit()
    return _to_project_info(session, _get_project_row(session, number))


def _clean_changes(
    session: Session,
    project: Project,
    fields: dict[str, Any],
) -> dict[str, Any]:
    """Prüft die Änderungen an einem Projekt und gibt sie gesäubert zurück.

    Das Projekt selbst wird dabei nicht angefasst: So bleibt bei einer abgelehnten Änderung
    nichts Halbes in der Sitzung zurück. Der Zeitraum wird erst in `_merge_schedule` geprüft.
    """
    if not isinstance(fields, dict) or not fields:
        raise ValueError("Es wurde kein Feld zum Ändern angegeben.")
    unknown = sorted(set(fields) - _UPDATE_FIELDS)
    if unknown:
        raise ValueError(f"Unbekannte Felder: {', '.join(unknown)}.")

    changes: dict[str, Any] = {}
    new_customer = "customer_id" in fields and fields["customer_id"] != project.customer_id
    if new_customer:
        cid, resolved_name = _resolve_customer_for_write(
            session, fields["customer_id"], fields.get("customer_name"), project.id
        )
        changes["customer_id"] = cid
        changes["customer_name"] = resolved_name
    elif "customer_name" in fields and not customers_from_f2_available():
        cleaned = _transition_customer_name(
            session, project.customer_id, fields["customer_name"], project.id
        )
        changes["customer_name"] = cleaned or project.customer_name
    elif "customer_id" in fields:
        # Derselbe Kunde wie bisher: nicht erneut gegen F2 prüfen, sonst ließe sich ein Projekt
        # eines inzwischen entfernten Kunden gar nicht mehr ändern.
        changes["customer_id"] = _require_id(fields["customer_id"], "Kunde")

    if "name" in fields:
        changes["name"] = _require_text(fields["name"], "Projektname")
    if "baustelle" in fields:
        changes["baustelle"] = _clean_text(fields["baustelle"], "Baustelle")
    if "status" in fields:
        changes["status"] = _require_status(fields["status"])
    if "notes" in fields:
        changes["notes"] = _clean_text(fields["notes"], "Notiz", LONG_TEXT)
    if "archived" in fields:
        if not isinstance(fields["archived"], bool):
            raise ValueError("Archiviert muss wahr oder falsch sein.")
        changes["archived"] = fields["archived"]
    for key in ("start_date", "duration_days", "end_date"):
        if key in fields:
            changes[key] = fields[key]
    return changes


def update_project(
    session: Session,
    project_id: int,
    fields: dict[str, Any],
    expected_version: int | None = None,
) -> ProjectInfo:
    """Ändert die übergebenen Felder eines Projekts und zählt seine Versionsnummer hoch.

    `expected_version` ist die Version, die der Mensch beim Ändern vor sich hatte. Passt sie
    nicht mehr, wird mit `OutdatedProjectError` abgelehnt statt still zu überschreiben.
    """
    project = _get_project_row(session, project_id)
    pid, version = project.id, project.version
    if expected_version is not None and expected_version != version:
        raise OutdatedProjectError(pid)
    changes = _clean_changes(session, project, fields)
    start_date, duration_days, end_date = _merge_schedule(project, changes)

    # Ab hier ist alles geprüft.
    if "baustelle" in changes:
        changes["site_address"] = changes.pop("baustelle")
    changes |= {"start_date": start_date, "duration_days": duration_days, "end_date": end_date}

    # Gespeichert wird nur, wenn die Version noch dieselbe ist – auch dann, wenn zwei
    # Anfragen gleichzeitig eintreffen.
    statement = (
        update(Project)
        .where(Project.id == pid, Project.version == version)
        .values(**changes, version=version + 1)
    )
    if session.exec(statement).rowcount != 1:
        session.rollback()
        raise OutdatedProjectError(pid)
    session.commit()
    session.refresh(project)
    return _to_project_info(session, project)


def set_project_status(
    session: Session,
    project_id: int,
    status: str,
    expected_version: int | None = None,
) -> ProjectInfo:
    """Setzt den Status eines Projekts."""
    return update_project(session, project_id, {"status": status}, expected_version)


def archive_project(
    session: Session,
    project_id: int,
    *,
    archived: bool = True,
    expected_version: int | None = None,
) -> ProjectInfo:
    """Archiviert ein Projekt oder stellt es wieder her."""
    return update_project(session, project_id, {"archived": archived}, expected_version)


# --- Entwürfe für KI-Werkzeuge (S-09 / S-10, Übergang bis F7) -------------------


def _serialize_payload(data: dict[str, Any]) -> str:
    """Speichert Entwurfsdaten als JSON; `date`-Werte werden als ISO-Text abgelegt."""
    serializable = {
        key: (value.isoformat() if isinstance(value, date) else value)
        for key, value in data.items()
    }
    return json.dumps(serializable, ensure_ascii=False)


def _deserialize_payload(payload_json: str) -> dict[str, Any]:
    """Liest Entwurfsdaten zurück und wandelt Datumsfelder wieder in `date`."""
    data = json.loads(payload_json)
    for key in ("start_date", "end_date"):
        if key in data and isinstance(data[key], str):
            data[key] = date.fromisoformat(data[key])
    return data


def create_project_draft(
    session: Session,
    *,
    customer_id: int,
    name: str,
    baustelle: str = "",
    status: str = STATUS_ANGEFRAGT,
    start_date: date | None = None,
    duration_days: int | None = None,
    end_date: date | None = None,
    notes: str = "",
) -> int:
    """Prüft alle Angaben und legt das neue Projekt als Entwurf an (S-09 / S-10)."""
    cid, _ = _resolve_customer_for_write(session, customer_id)
    cleaned_name = _require_text(name, "Projektname")
    cleaned_site = _clean_text(baustelle, "Baustelle")
    checked_status = _require_status(status)
    cleaned_notes = _clean_text(notes, "Notiz", LONG_TEXT)
    start_date, duration_days, end_date = _validate_schedule(start_date, duration_days, end_date)

    payload = {
        "customer_id": cid,
        "name": cleaned_name,
        "baustelle": cleaned_site,
        "status": checked_status,
        "start_date": start_date,
        "duration_days": duration_days,
        "end_date": end_date,
        "notes": cleaned_notes,
    }
    draft = ProjectDraft(action="create", project_id=None, payload_json=_serialize_payload(payload))
    session.add(draft)
    session.commit()
    session.refresh(draft)
    return draft.id  # type: ignore[return-value]


def update_project_draft(session: Session, project_id: int, fields: dict[str, Any]) -> int:
    """Prüft die Änderungen und legt sie als Entwurf zu einem bestehenden Projekt an.

    Der Entwurf merkt sich nur die verlangten Änderungen. Berechnete Werte wie das Enddatum
    entstehen erst beim Bestätigen – aus dem Stand, den das Projekt dann hat.
    """
    project = _get_project_row(session, project_id)
    changes = _clean_changes(session, project, fields)
    if not changes:
        raise ValueError("Es wurde kein Feld zum Ändern angegeben.")
    _merge_schedule(project, changes)  # nur prüfen

    draft = ProjectDraft(
        action="update",
        project_id=project.id,
        project_version=project.version,
        payload_json=_serialize_payload(changes),
    )
    session.add(draft)
    session.commit()
    session.refresh(draft)
    return draft.id  # type: ignore[return-value]


def set_project_status_draft(session: Session, project_id: int, status: str) -> int:
    """Prüft Projekt und Status und legt die Statusänderung als Entwurf an."""
    project = _get_project_row(session, project_id)
    checked_status = _require_status(status)
    draft = ProjectDraft(
        action="set_status",
        project_id=project.id,
        project_version=project.version,
        payload_json=_serialize_payload({"status": checked_status}),
    )
    session.add(draft)
    session.commit()
    session.refresh(draft)
    return draft.id  # type: ignore[return-value]


def archive_project_draft(session: Session, project_id: int, *, archived: bool = True) -> int:
    """Prüft das Projekt und legt das Archivieren als Entwurf an."""
    project = _get_project_row(session, project_id)
    if not isinstance(archived, bool):
        raise ValueError("Archiviert muss wahr oder falsch sein.")
    draft = ProjectDraft(
        action="archive",
        project_id=project.id,
        project_version=project.version,
        payload_json=_serialize_payload({"archived": archived}),
    )
    session.add(draft)
    session.commit()
    session.refresh(draft)
    return draft.id  # type: ignore[return-value]


def _close_draft(session: Session, draft_id: int, new_status: str) -> ProjectDraft:
    """Schließt einen offenen Entwurf ab (noch ohne commit).

    Die Änderung greift nur, solange der Entwurf offen ist. So lässt er sich auch bei zwei
    gleichzeitigen Aufrufen nur einmal bestätigen oder verwerfen.
    """
    did = _require_id(draft_id, "Entwurfsnummer")
    draft = session.get(ProjectDraft, did)
    if draft is None:
        raise LookupError(f"Entwurf {did} gibt es nicht.")
    statement = (
        update(ProjectDraft)
        .where(ProjectDraft.id == did, ProjectDraft.status == DRAFT_STATUS_OPEN)
        .values(status=new_status)
    )
    if session.exec(statement).rowcount != 1:
        session.refresh(draft)
        raise ValueError(f"Entwurf {did} ist bereits abgeschlossen ({draft.status}).")
    return draft


def confirm_draft(session: Session, draft_id: int, today: date | None = None) -> ProjectInfo:
    """Bestätigt einen offenen Entwurf und führt die gespeicherte Aktion aus (für F7).

    Aktion und Abschluss des Entwurfs werden gemeinsam gespeichert. Schlägt die Aktion fehl,
    bleibt der Entwurf offen. Wurde das Projekt seit dem Entwurf geändert, kommt
    `OutdatedProjectError`. Ein neues Projekt bekommt seine Nummer erst jetzt, mit dem Datum
    `today` (sonst heute) – verworfene Entwürfe hinterlassen so keine Lücken.
    """
    draft = _close_draft(session, draft_id, DRAFT_STATUS_CONFIRMED)
    action, project_id, version = draft.action, draft.project_id, draft.project_version
    try:
        payload = _deserialize_payload(draft.payload_json)
        if action == "create":
            result = create_project(session, **payload, today=today)
            draft.project_id = result.id
            session.add(draft)
            session.commit()
        elif action in ("update", "set_status", "archive"):
            result = update_project(session, project_id, payload, version)  # type: ignore[arg-type]
        else:
            raise ValueError(f"Unbekannte Entwurfsaktion „{action}“.")
    except Exception:
        session.rollback()
        raise
    return result


def reject_draft(session: Session, draft_id: int) -> None:
    """Verwirft einen offenen Entwurf ohne Änderung an den Projekten (für F7)."""
    _close_draft(session, draft_id, DRAFT_STATUS_REJECTED)
    session.commit()
