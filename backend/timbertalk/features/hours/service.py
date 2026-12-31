# Die Logik des Features „Stunden buchen“ (F4) als einfache Funktionen.
# Fehler: ValueError – die Angabe passt nicht (422), LookupError – gibt es nicht (404),
# PermissionError – das darf diese Person nicht (403).
# Kalender (F8) und Konten (F10) werden nur über deren service.py benutzt.
#
# Stunden sind Decimal mit höchstens zwei Nachkommastellen („7.50“), nie float. Summen werden
# hier im Backend gerechnet, damit sie überall gleich und genau sind.

import json
from datetime import UTC, date, datetime, time
from decimal import ROUND_HALF_UP, Decimal

from sqlmodel import Session, col, func, select, update

from timbertalk.features.accounts import service as accounts
from timbertalk.features.hours.models import (
    DRAFT_CONFIRMED,
    DRAFT_DISCARDED,
    DRAFT_OPEN,
    HoursBooking,
    HoursChange,
    HoursDraft,
    HoursIn,
    HoursInfo,
    HoursSummary,
    PersonSum,
    ProjectSum,
    Suggestion,
)
from timbertalk.features.planning import service as planning
from timbertalk.features.planning.models import ABSENCE_KINDS

# Ohne Uhrzeit im Kalender schlagen wir einen normalen Arbeitstag vor.
DEFAULT_DAY_MINUTES = 8 * 60
# Gesetzliche Pause (Arbeitszeitgesetz §4): ab 6 Stunden 30 Minuten, ab 9 Stunden 45 Minuten.
BREAKS = [(9 * 60, 45), (6 * 60, 30)]
MAX_HOURS_PER_ENTRY = Decimal(16)
MAX_RANGE_DAYS = 62  # Liste der Buchungen
MAX_RECENT_PROJECTS = 5  # „Zuletzt verwendet“ in der Projektauswahl
MAX_SUMMARY_DAYS = 366  # Summen: bis zu einem Jahr, z. B. für ein ganzes Projekt
CENT = Decimal("0.01")
ZERO = Decimal("0.00")


def to_hours(minutes: int) -> Decimal:
    """Minuten als Stunden mit zwei Nachkommastellen, z. B. 450 → 7.50."""
    return (Decimal(minutes) / 60).quantize(CENT, rounding=ROUND_HALF_UP)


def to_minutes(hours: Decimal) -> int:
    """Stunden als ganze Minuten, z. B. 7.5 → 450."""
    return int((hours * 60).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def working_minutes(start: time, end: time) -> int:
    """Arbeitszeit zwischen Beginn und Ende, abzüglich der gesetzlichen Pause."""
    total = (end.hour * 60 + end.minute) - (start.hour * 60 + start.minute)
    for threshold, pause in BREAKS:
        if total > threshold:
            return total - pause
    return total


def check_hours(value: Decimal) -> Decimal:
    """Prüft eine Stundenzahl und gibt sie mit zwei Nachkommastellen zurück, z. B. 7.5 → 7.50.

    Mehr als zwei Nachkommastellen werden abgelehnt, nicht gerundet (Regel aus Block 1).
    """
    if not isinstance(value, Decimal) or not value.is_finite() or value <= 0:
        raise ValueError("Bitte die Stunden als Zahl größer als 0 angeben, z. B. 7,5.")
    if value > MAX_HOURS_PER_ENTRY:
        raise ValueError("Mehr als 16 Stunden in einem Eintrag gehen nicht.")
    if value != value.quantize(CENT):
        raise ValueError("Bitte die Stunden mit höchstens zwei Nachkommastellen angeben.")
    return value.quantize(CENT)


# --- Vorschläge aus dem Kalender ----------------------------------------------------


def suggestions(session: Session, account_id: int, day: date) -> list[Suggestion]:
    """Was diese Person laut Kalender an diesem Tag gearbeitet hat – ohne Urlaub, krank, Schule."""
    booked = set(
        session.exec(
            select(HoursBooking.calendar_entry_id).where(
                HoursBooking.account_id == account_id, HoursBooking.work_date == day
            )
        )
    )
    result = []
    for entry in planning.list_entries(session, day, day, account_id, view_all=False):
        if entry.kind in ABSENCE_KINDS:
            continue
        if entry.start_time is not None:
            minutes = working_minutes(entry.start_time, entry.end_time)
            span = f"{entry.start_time:%H:%M}–{entry.end_time:%H:%M}"
        else:
            minutes = DEFAULT_DAY_MINUTES
            span = "ganzer Tag"
        result.append(
            Suggestion(
                calendar_entry_id=entry.id,
                title=entry.title,
                project_id=entry.project_id,
                hours=to_hours(minutes),
                time=span,
                booked=entry.id in booked,
            )
        )
    return result


# --- Prüfen ---------------------------------------------------------------------


def _check_entry(
    session: Session,
    *,
    account_id: int,
    work_date: date,
    hours: Decimal,
    project_id: int | None,
    title: str,
    calendar_entry_id: int | None,
    except_id: int | None = None,
) -> tuple[Decimal, str]:
    """Prüft die Angaben einer Buchung; gibt Stunden und Titel gesäubert zurück.

    except_id: beim Ändern die Buchung selbst – sie zählt nicht als doppelt.
    """
    checked = check_hours(hours)
    if project_id is not None and project_id < 1:
        raise ValueError("Die Projektnummer muss eine positive Zahl sein.")
    title = title.strip()
    if not title and project_id is None:
        raise ValueError("Bitte angeben, wofür: Projektnummer oder kurze Beschreibung.")
    if calendar_entry_id is not None:
        statement = select(HoursBooking).where(
            HoursBooking.account_id == account_id,
            HoursBooking.work_date == work_date,
            HoursBooking.calendar_entry_id == calendar_entry_id,
        )
        if except_id is not None:
            statement = statement.where(HoursBooking.id != except_id)
        duplicate = session.exec(statement).first()
        if duplicate is not None:
            raise ValueError(f"„{title or duplicate.title}“ ist für diesen Tag schon gebucht.")
    return checked, title


def _new_booking(session: Session, data: HoursIn, acting_id: int, may_manage: bool) -> HoursBooking:
    """Prüft eine neue Buchung und baut sie – noch ohne sie zu speichern."""
    account_id = data.account_id or acting_id
    if account_id != acting_id and not may_manage:
        raise PermissionError("Stunden für andere bucht nur, wer „Stunden für andere buchen“ darf.")
    if account_id not in _names(session):
        raise ValueError(f"Die Person {account_id} gibt es nicht oder sie ist gesperrt.")
    hours, title = _check_entry(
        session,
        account_id=account_id,
        work_date=data.work_date,
        hours=data.hours,
        project_id=data.project_id,
        title=data.title,
        calendar_entry_id=data.calendar_entry_id,
    )
    return HoursBooking(
        account_id=account_id,
        work_date=data.work_date,
        hours=hours,
        project_id=data.project_id,
        title=title,
        note=data.note.strip(),
        calendar_entry_id=data.calendar_entry_id,
        created_by=acting_id,
        created_at=datetime.now(UTC),
    )


def _get_booking(session: Session, hours_id: int, acting_id: int, may_manage: bool) -> HoursBooking:
    """Holt eine Buchung: die eigene – oder, mit „hours.manage“, jede."""
    entry = session.get(HoursBooking, hours_id)
    if entry is None or (entry.account_id != acting_id and not may_manage):
        raise LookupError(f"Die Buchung {hours_id} gibt es nicht.")
    return entry


def _checked_change(session: Session, entry: HoursBooking, data: HoursChange) -> dict:
    """Prüft eine Änderung an einer Buchung und gibt die neuen Werte zurück (ohne zu speichern)."""
    hours, title = _check_entry(
        session,
        account_id=entry.account_id,
        work_date=data.work_date,
        hours=data.hours,
        project_id=data.project_id,
        title=data.title,
        calendar_entry_id=entry.calendar_entry_id,
        except_id=entry.id,
    )
    return {
        "work_date": data.work_date,
        "hours": hours,
        "project_id": data.project_id,
        "title": title,
        "note": data.note.strip(),
    }


# --- Buchen, ändern, löschen ----------------------------------------------------


def book(session: Session, data: HoursIn, acting_id: int, may_manage: bool) -> HoursInfo:
    """Bucht Stunden – für sich selbst oder, mit „hours.manage“, für jemand anderen."""
    entry = _new_booking(session, data, acting_id, may_manage)
    session.add(entry)
    session.commit()
    session.refresh(entry)
    return _info(entry, _names(session))


def confirm_day(
    session: Session, items: list[HoursIn], acting_id: int, may_manage: bool
) -> list[HoursInfo]:
    """Bucht mehrere Vorschläge auf einmal – alle oder keiner (bei einem Fehler gar nichts)."""
    if not items:
        raise ValueError("Bitte mindestens einen Eintrag auswählen.")
    entries = [_new_booking(session, item, acting_id, may_manage) for item in items]
    keys = [
        (e.account_id, e.work_date, e.calendar_entry_id) for e in entries if e.calendar_entry_id
    ]
    if len(keys) != len(set(keys)):
        raise ValueError("Derselbe Termin ist zweimal ausgewählt.")
    for entry in entries:
        session.add(entry)
    session.commit()
    names = _names(session)
    for entry in entries:
        session.refresh(entry)
    return [_info(entry, names) for entry in entries]


def update_hours(
    session: Session, hours_id: int, data: HoursChange, acting_id: int, may_manage: bool
) -> HoursInfo:
    """Ändert eine Buchung: die eigene – oder, mit „hours.manage“, jede.

    Die Person bleibt dieselbe; wer für die falsche Person gebucht hat, löscht und bucht neu.
    """
    entry = _get_booking(session, hours_id, acting_id, may_manage)
    for key, value in _checked_change(session, entry, data).items():
        setattr(entry, key, value)
    entry.updated_at = datetime.now(UTC)
    session.add(entry)
    session.commit()
    session.refresh(entry)
    return _info(entry, _names(session))


def delete_hours(session: Session, hours_id: int, acting_id: int, may_manage: bool) -> None:
    """Löscht eine Buchung: die eigene – oder, mit „hours.manage“, jede."""
    session.delete(_get_booking(session, hours_id, acting_id, may_manage))
    session.commit()


# --- Lesen ----------------------------------------------------------------------


def _names(session: Session) -> dict[int, str]:
    return {person.id: person.display_name for person in accounts.list_people(session)}


def _info(entry: HoursBooking, names: dict[int, str]) -> HoursInfo:
    return HoursInfo(
        id=entry.id,
        account_id=entry.account_id,
        person=names.get(entry.account_id, f"Person {entry.account_id}"),
        work_date=entry.work_date,
        hours=entry.hours,
        project_id=entry.project_id,
        title=entry.title,
        note=entry.note,
        calendar_entry_id=entry.calendar_entry_id,
    )


def _select(
    session: Session,
    start: date,
    end: date,
    viewer_id: int,
    view_all: bool,
    account_id: int | None,
    project_id: int | None,
    max_days: int,
) -> list[HoursBooking]:
    """Die Buchungen im Zeitraum, die diese Person sehen darf – gemeinsam für Liste und Summen."""
    if end < start:
        raise ValueError("Das Ende des Zeitraums liegt vor dem Anfang.")
    if (end - start).days > max_days:
        raise ValueError(f"Bitte höchstens {max_days} Tage auf einmal abfragen.")
    if not view_all:
        account_id = viewer_id
    statement = select(HoursBooking).where(
        HoursBooking.work_date >= start, HoursBooking.work_date <= end
    )
    if account_id is not None:
        statement = statement.where(HoursBooking.account_id == account_id)
    if project_id is not None:
        statement = statement.where(HoursBooking.project_id == project_id)
    statement = statement.order_by(HoursBooking.work_date, col(HoursBooking.id))
    return list(session.exec(statement))


def get_hours(session: Session, hours_id: int, acting_id: int, may_manage: bool) -> HoursInfo:
    """Eine Buchung: die eigene – oder, mit „hours.manage“, jede."""
    return _info(_get_booking(session, hours_id, acting_id, may_manage), _names(session))


def list_hours(
    session: Session,
    start: date,
    end: date,
    viewer_id: int,
    view_all: bool,
    account_id: int | None = None,
    project_id: int | None = None,
) -> list[HoursInfo]:
    """Gebuchte Stunden im Zeitraum. Ohne view_all nur die eigenen, mit account_id eine Person."""
    entries = _select(
        session, start, end, viewer_id, view_all, account_id, project_id, MAX_RANGE_DAYS
    )
    names = _names(session)
    return [_info(entry, names) for entry in entries]


def summarize_hours(
    session: Session,
    start: date,
    end: date,
    viewer_id: int,
    view_all: bool,
    account_id: int | None = None,
    project_id: int | None = None,
) -> HoursSummary:
    """Summen im Zeitraum: gesamt, je Projekt und je Mitarbeiter – gerechnet in Decimal.

    Sieht nur, was list_hours() auch zeigen würde. Projekte nach Nummer (ohne Projekt zuletzt),
    Personen nach Name.
    """
    entries = _select(
        session, start, end, viewer_id, view_all, account_id, project_id, MAX_SUMMARY_DAYS
    )
    names = _names(session)
    per_project: dict[int | None, Decimal] = {}
    per_person: dict[int, Decimal] = {}
    for entry in entries:
        per_project[entry.project_id] = per_project.get(entry.project_id, ZERO) + entry.hours
        per_person[entry.account_id] = per_person.get(entry.account_id, ZERO) + entry.hours
    people = [
        PersonSum(account_id=pid, person=names.get(pid, f"Person {pid}"), hours=total)
        for pid, total in per_person.items()
    ]
    return HoursSummary(
        start=start,
        end=end,
        total=sum((entry.hours for entry in entries), ZERO),
        per_project=[
            ProjectSum(project_id=pid, hours=total)
            for pid, total in sorted(per_project.items(), key=lambda kv: (kv[0] is None, kv[0]))
        ],
        per_person=sorted(people, key=lambda p: (p.person.casefold(), p.account_id)),
    )


def recent_projects(session: Session, account_id: int) -> list[int]:
    """Die Projektnummern, auf die diese Person zuletzt gebucht hat, die neueste zuerst.

    Es zählt, wann gebucht wurde, nicht für welchen Tag – und auch, was sie für andere gebucht hat.
    """
    statement = (
        select(HoursBooking.project_id)
        .where(
            col(HoursBooking.project_id).is_not(None),
            (HoursBooking.account_id == account_id) | (HoursBooking.created_by == account_id),
        )
        .group_by(col(HoursBooking.project_id))
        .order_by(func.max(HoursBooking.id).desc())
        .limit(MAX_RECENT_PROJECTS)
    )
    return list(session.exec(statement))


def project_minutes(session: Session, project_id: int) -> int:
    """Liefert die gebuchten Minuten eines Projekts für die Abrechnung."""
    statement = select(HoursBooking.hours).where(HoursBooking.project_id == project_id)
    total_hours = sum(session.exec(statement), ZERO)
    return to_minutes(total_hours)


def minutes_per_day(session: Session, account_id: int, start: date, end: date) -> dict[date, int]:
    """Gebuchte Minuten einer Person je Tag von start bis end – für das Stundenkonto (employees).

    Anders als list_hours() ohne Höchstdauer: Das Stundenkonto rechnet über ein ganzes Jahr.
    """
    statement = select(HoursBooking).where(
        HoursBooking.account_id == account_id,
        HoursBooking.work_date >= start,
        HoursBooking.work_date <= end,
    )
    totals: dict[date, Decimal] = {}
    for entry in session.exec(statement):
        totals[entry.work_date] = totals.get(entry.work_date, ZERO) + entry.hours
    return {day: to_minutes(hours) for day, hours in totals.items()}


# --- Entwürfe für die KI-Werkzeuge (S-09 / S-10) ---------------------------------
#
# Ein Werkzeug ändert nie direkt: Es prüft alles und legt einen Entwurf an. Erst wenn ein Mensch
# ihn bestätigt (confirm_draft), wird gebucht, geändert oder gelöscht – mit dessen Rechten.


def _save_draft(
    session: Session, action: str, requested_by: int, hours_id: int | None, payload: dict
) -> int:
    draft = HoursDraft(
        action=action,
        hours_id=hours_id,
        payload_json=json.dumps(payload, ensure_ascii=False),
        requested_by=requested_by,
        created_at=datetime.now(UTC),
    )
    session.add(draft)
    session.commit()
    session.refresh(draft)
    return draft.id


def book_draft(session: Session, data: HoursIn, acting_id: int, may_manage: bool) -> int:
    """Prüft eine Buchung wie book() und legt sie als Entwurf an. Gibt die Entwurfsnummer zurück."""
    entry = _new_booking(session, data, acting_id, may_manage)
    payload = data.model_copy(
        update={"account_id": entry.account_id, "hours": entry.hours, "title": entry.title}
    )
    return _save_draft(session, "book", acting_id, None, payload.model_dump(mode="json"))


def update_draft(
    session: Session, hours_id: int, data: HoursChange, acting_id: int, may_manage: bool
) -> int:
    """Prüft eine Änderung wie update_hours() und legt sie als Entwurf an."""
    entry = _get_booking(session, hours_id, acting_id, may_manage)
    _checked_change(session, entry, data)
    return _save_draft(session, "update", acting_id, entry.id, data.model_dump(mode="json"))


def delete_draft(session: Session, hours_id: int, acting_id: int, may_manage: bool) -> int:
    """Prüft, ob die Buchung gelöscht werden darf, und legt das Löschen als Entwurf an."""
    entry = _get_booking(session, hours_id, acting_id, may_manage)
    return _save_draft(session, "delete", acting_id, entry.id, {})


def _close_draft(session: Session, draft_id: int, new_status: str) -> HoursDraft:
    """Schließt einen offenen Entwurf ab (noch ohne commit) – auch bei zwei Klicks nur einmal."""
    draft = session.get(HoursDraft, draft_id)
    if draft is None:
        raise LookupError(f"Den Entwurf {draft_id} gibt es nicht.")
    statement = (
        update(HoursDraft)
        .where(HoursDraft.id == draft_id, HoursDraft.status == DRAFT_OPEN)
        .values(status=new_status)
    )
    if session.exec(statement).rowcount != 1:
        session.refresh(draft)
        raise ValueError(f"Der Entwurf {draft_id} ist schon abgeschlossen ({draft.status}).")
    return draft


def confirm_draft(
    session: Session, draft_id: int, acting_id: int, may_manage: bool
) -> HoursInfo | None:
    """Bestätigt einen Entwurf und führt ihn aus (für F7). Beim Löschen kommt None zurück.

    Geprüft wird noch einmal mit dem heutigen Stand und den Rechten der bestätigenden Person.
    Klappt die Aktion nicht, bleibt der Entwurf offen.
    """
    try:
        draft = _close_draft(session, draft_id, DRAFT_CONFIRMED)
        payload = json.loads(draft.payload_json)
        if draft.action == "book":
            entry = _new_booking(session, HoursIn(**payload), acting_id, may_manage)
            session.add(entry)
        elif draft.action == "update":
            entry = _get_booking(session, draft.hours_id, acting_id, may_manage)
            for key, value in _checked_change(session, entry, HoursChange(**payload)).items():
                setattr(entry, key, value)
            entry.updated_at = datetime.now(UTC)
            session.add(entry)
        else:
            session.delete(_get_booking(session, draft.hours_id, acting_id, may_manage))
            entry = None
        session.commit()
    except Exception:
        session.rollback()
        raise
    if entry is None:
        return None
    session.refresh(entry)
    return _info(entry, _names(session))


def discard_draft(session: Session, draft_id: int) -> None:
    """Verwirft einen offenen Entwurf – es wird nichts gebucht."""
    _close_draft(session, draft_id, DRAFT_DISCARDED)
    session.commit()
