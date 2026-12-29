# Tests für das Feature „Stunden buchen“ (F4).
# Fixtures aus backend/conftest.py: `session` für service.py, `client` (Admin) und
# `client_as("<rolle>")` für die Endpunkte. Jeder Test bekommt eine eigene, leere Datenbank.
# Am Ende: die KI-Werkzeuge aus tools.py (S-09 / S-13), jedes mit seinem Beispiel.

from collections.abc import Callable
from datetime import date, time
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlmodel import Session

from timbertalk.features.accounts import service as accounts
from timbertalk.features.hours import service, tools
from timbertalk.features.hours.models import HoursChange, HoursIn
from timbertalk.features.planning import service as planning
from timbertalk.features.planning.models import EntryIn

MON = date(2026, 11, 30)


def _person(session: Session, username: str) -> int:
    return accounts.create_account(session, username, username.title(), "journeyman")[0].id


@pytest.mark.parametrize(
    ("start", "end", "hours"),
    [
        (time(7, 0), time(12, 0), "5.00"),  # bis 6 Stunden keine Pause
        (time(7, 0), time(16, 0), "8.50"),  # 9 Stunden, davon 30 Minuten Pause
        (time(6, 0), time(16, 0), "9.25"),  # 10 Stunden, davon 45 Minuten Pause
    ],
)
def test_arbeitszeit_abzueglich_gesetzlicher_pause(start: time, end: time, hours: str) -> None:
    assert service.to_hours(service.working_minutes(start, end)) == Decimal(hours)


def test_vorschlaege_aus_dem_kalender_und_abends_bestaetigen(session: Session) -> None:
    max_ = _person(session, "max")
    job = planning.create_entry(
        session,
        EntryIn(
            title="Carport Berger",
            start_date=MON,
            end_date=date(2026, 12, 2),
            start_time=time(7, 0),
            end_time=time(16, 0),
            project_id=17,
            people=[max_],
        ),
        None,
    ).entry
    planning.create_entry(
        session, EntryIn(title="Werkstatt", kind="workshop", start_date=MON, people=[max_]), None
    )
    planning.create_entry(
        session, EntryIn(title="Schule", kind="school", start_date=MON, people=[max_]), None
    )

    found = service.suggestions(session, max_, MON)
    assert [(s.title, s.project_id, s.hours, s.time, s.booked) for s in found] == [
        ("Werkstatt", None, Decimal("8.00"), "ganzer Tag", False),
        ("Carport Berger", 17, Decimal("8.50"), "07:00–16:00", False),
    ]

    carport = next(s for s in found if s.calendar_entry_id == job.id)
    booked = service.confirm_day(
        session,
        [
            HoursIn(
                work_date=MON,
                hours=carport.hours,
                project_id=carport.project_id,
                title=carport.title,
                calendar_entry_id=carport.calendar_entry_id,
            )
        ],
        max_,
        may_manage=False,
    )
    assert [(b.title, b.hours, b.project_id) for b in booked] == [
        ("Carport Berger", Decimal("8.50"), 17)
    ]
    assert [s.booked for s in service.suggestions(session, max_, MON)] == [False, True]
    with pytest.raises(ValueError, match="schon gebucht"):
        service.book(
            session,
            HoursIn(work_date=MON, hours=Decimal("1"), project_id=17, calendar_entry_id=job.id),
            max_,
            may_manage=False,
        )


@pytest.mark.parametrize(
    ("fields", "text"),
    [
        ({"hours": Decimal("0")}, "größer als 0"),
        ({"hours": Decimal("17")}, "16 Stunden"),
        ({"hours": Decimal("7.555")}, "zwei Nachkommastellen"),
        ({"project_id": None, "title": " "}, "wofür"),
        ({"project_id": 0}, "positive"),
    ],
)
def test_stunden_eingaben_werden_geprueft(session: Session, fields: dict, text: str) -> None:
    max_ = _person(session, "max")
    values = {"work_date": MON, "hours": Decimal("8"), "project_id": 17} | fields
    with pytest.raises(ValueError, match=text):
        service.book(session, HoursIn(**values), max_, may_manage=False)


def test_fuer_andere_buchen_und_loeschen_nur_mit_recht(session: Session) -> None:
    max_ = _person(session, "max")
    tom = _person(session, "tom")
    data = HoursIn(work_date=MON, hours=Decimal("7.5"), project_id=17, account_id=tom)
    with pytest.raises(PermissionError):
        service.book(session, data, max_, may_manage=False)
    booked = service.book(session, data, max_, may_manage=True)
    assert (booked.person, booked.hours) == ("Tom", Decimal("7.50"))
    with pytest.raises(LookupError):
        service.delete_hours(session, booked.id, max_, may_manage=False)
    service.delete_hours(session, booked.id, tom, may_manage=False)  # die eigene geht
    assert service.list_hours(session, MON, MON, tom, view_all=False) == []


def test_api_geselle_sieht_nur_eigene_stunden(
    client: TestClient, client_as: Callable[[str], TestClient]
) -> None:
    geselle = client_as("journeyman")
    body = {"work_date": "2026-11-30", "hours": "8", "project_id": 17}
    assert geselle.post("/api/hours", json=body).status_code == 201
    chef = client_as("owner")
    assert chef.post("/api/hours", json=body).status_code == 201  # der Chef für sich

    params = {"start": "2026-11-30", "end": "2026-12-06"}
    assert len(geselle.get("/api/hours", params=params).json()) == 1
    assert len(client.get("/api/hours", params=params).json()) == 2  # der Admin sieht alle
    assert geselle.get("/api/hours/suggestions", params={"day": "2026-11-30"}).json() == []


def test_api_ohne_recht_auch_alte_buchungen_nicht_aendern(
    client: TestClient, client_as: Callable[[str], TestClient]
) -> None:
    geselle = client_as("journeyman")
    body = {"work_date": "2026-11-30", "hours": "8", "project_id": 17}
    url = f"/api/hours/{geselle.post('/api/hours', json=body).json()['id']}"
    right = "/api/accounts/roles/journeyman/permissions/hours.book_own"
    assert client.put(right, json={"allowed": False}).status_code < 300

    # Buchen geht nicht mehr – dann auch nicht über den Umweg einer alten Buchung.
    change = {**body, "hours": "16"}
    assert geselle.post("/api/hours", json=body).status_code == 403
    assert geselle.put(url, json=change).status_code == 403
    assert geselle.delete(url).status_code == 403
    params = {"start": "2026-11-30", "end": "2026-11-30"}
    assert geselle.get("/api/hours", params=params).json()[0]["hours"] == "8.00"  # sehen: ja

    # Der Admin hat „hours.book_own“ nicht, darf mit „hours.manage“ aber weiter korrigieren.
    assert client.put(url, json=change).status_code == 200
    assert client.delete(url).status_code == 204


# --- Decimal, ändern, Summen ----------------------------------------------------


def _book(session: Session, person: int, day: date, hours: str, project: int | None, title=""):
    data = HoursIn(work_date=day, hours=Decimal(hours), project_id=project, title=title)
    return service.book(session, data, person, may_manage=False)


def test_stunden_liegen_als_decimal_text_in_der_datenbank(session: Session) -> None:
    max_ = _person(session, "max")
    booked = _book(session, max_, MON, "7.5", 17)
    assert booked.hours == Decimal("7.50")
    raw = session.exec(text("SELECT hours FROM hours_booking")).one()[0]
    assert raw == "7.50"  # zeichengenau als Text, kein float
    assert service.list_hours(session, MON, MON, max_, view_all=False)[0].hours == Decimal("7.50")


def test_eigene_buchung_aendern_fremde_nur_mit_recht(session: Session) -> None:
    max_ = _person(session, "max")
    tom = _person(session, "tom")
    booked = _book(session, max_, MON, "8", 17)
    change = HoursChange(work_date=date(2026, 12, 1), hours=Decimal("6.25"), project_id=18)
    changed = service.update_hours(session, booked.id, change, max_, may_manage=False)
    assert (changed.work_date, changed.hours, changed.project_id) == (
        date(2026, 12, 1),
        Decimal("6.25"),
        18,
    )
    with pytest.raises(LookupError):
        service.update_hours(session, booked.id, change, tom, may_manage=False)
    with pytest.raises(ValueError, match="größer als 0"):
        service.update_hours(
            session, booked.id, change.model_copy(update={"hours": Decimal("0")}), max_, False
        )
    by_manager = service.update_hours(
        session, booked.id, change.model_copy(update={"note": "korrigiert"}), tom, may_manage=True
    )
    assert (by_manager.person, by_manager.note) == ("Max", "korrigiert")  # Person bleibt Max


def test_aendern_auf_einen_tag_mit_demselben_termin_wird_abgelehnt(session: Session) -> None:
    max_ = _person(session, "max")
    job = planning.create_entry(
        session,
        EntryIn(title="Carport", start_date=MON, end_date=date(2026, 12, 1), people=[max_]),
        None,
    ).entry
    first, second = (
        service.book(
            session,
            HoursIn(work_date=day, hours=Decimal("8"), title="Carport", calendar_entry_id=job.id),
            max_,
            may_manage=False,
        )
        for day in (MON, date(2026, 12, 1))
    )
    move = HoursChange(work_date=MON, hours=Decimal("8"), title="Carport")
    with pytest.raises(ValueError, match="schon gebucht"):
        service.update_hours(session, second.id, move, max_, may_manage=False)
    # Die Buchung selbst zählt nicht als doppelt: nur die Stunden ändern geht.
    service.update_hours(
        session, first.id, move.model_copy(update={"hours": Decimal("7")}), max_, False
    )


def test_summen_je_projekt_und_je_mitarbeiter(session: Session) -> None:
    max_ = _person(session, "max")
    tom = _person(session, "tom")
    _book(session, max_, MON, "8.5", 17)
    _book(session, max_, date(2026, 12, 1), "2.5", 18)
    _book(session, max_, date(2026, 12, 1), "0.1", None, "Werkstatt")
    _book(session, tom, MON, "7.25", 17)
    _book(session, tom, MON, "0.2", 17)  # 0.1 + 0.2 – mit float wäre das 0.30000000000000004

    week = service.summarize_hours(session, MON, date(2026, 12, 6), max_, view_all=True)
    assert week.total == Decimal("18.55")
    assert [(s.project_id, s.hours) for s in week.per_project] == [
        (17, Decimal("15.95")),
        (18, Decimal("2.50")),
        (None, Decimal("0.10")),  # ohne Projekt zuletzt
    ]
    assert [(s.person, s.hours) for s in week.per_person] == [
        ("Max", Decimal("11.10")),
        ("Tom", Decimal("7.45")),
    ]
    own = service.summarize_hours(session, MON, date(2026, 12, 6), tom, view_all=False)
    assert (own.total, [s.person for s in own.per_person]) == (Decimal("7.45"), ["Tom"])
    project = service.summarize_hours(
        session, date(2026, 1, 1), date(2026, 12, 31), max_, view_all=True, project_id=17
    )
    assert project.total == Decimal("15.95")
    with pytest.raises(ValueError, match="366 Tage"):
        service.summarize_hours(session, date(2025, 1, 1), date(2026, 12, 31), max_, True)


def test_stundenkonto_bekommt_weiter_minuten_je_tag(session: Session) -> None:
    max_ = _person(session, "max")
    _book(session, max_, MON, "7.5", 17)
    _book(session, max_, MON, "0.25", 18)
    assert service.minutes_per_day(session, max_, MON, MON) == {MON: 465}


def test_api_aendern_und_summen(client: TestClient, client_as: Callable[[str], TestClient]) -> None:
    geselle = client_as("journeyman")
    created = geselle.post(
        "/api/hours", json={"work_date": "2026-11-30", "hours": "8", "project_id": 17}
    ).json()
    change = {"work_date": "2026-11-30", "hours": "7,5", "project_id": 17}
    assert geselle.put(f"/api/hours/{created['id']}", json=change).status_code == 422
    change["hours"] = "7.5"
    response = geselle.put(f"/api/hours/{created['id']}", json=change)
    assert response.status_code == 200, response.text
    assert response.json()["hours"] == "7.50"
    other = client_as("journeyman")
    assert other.put(f"/api/hours/{created['id']}", json=change).status_code == 404
    office = client_as("office")
    body = {"work_date": "2026-11-30", "hours": "1.25", "title": "Büro"}
    assert office.post("/api/hours", json=body).status_code == 201

    params = {"start": "2026-11-30", "end": "2026-12-06"}
    mine = geselle.get("/api/hours/summary", params=params).json()
    assert (mine["total"], mine["per_project"]) == ("7.50", [{"project_id": 17, "hours": "7.50"}])
    everyone = client.get("/api/hours/summary", params=params).json()  # Admin: hours.view_all
    assert everyone["total"] == "8.75"
    assert sorted(p["hours"] for p in everyone["per_person"]) == ["1.25", "7.50"]


# --- Werkzeuge nach S-09 (S-13) -------------------------------------------------

DEC_1 = date(2026, 12, 1)


@pytest.fixture
def example_data(session: Session) -> Session:
    """Der Stand, auf dem die Beispiele der Werkzeuge laufen (siehe Kopf von tools.py)."""
    max_ = _person(session, "max")
    tom = _person(session, "tom")
    assert (max_, tom) == (1, 2)
    assert _book(session, max_, MON, "8.5", 17, "Carport Berger").id == 1
    assert _book(session, max_, DEC_1, "2.5", 18, "Aufmaß").id == 2
    assert _book(session, tom, MON, "7", 17).id == 3
    return session


MAX = tools.Caller(account_id=1)


def test_werkzeug_katalog_ist_vollstaendig() -> None:
    assert set(tools.TOOLS) == {
        "stunden_abfragen",
        "stunden_buchen",
        "stunden_aendern",
        "stunden_loeschen",
    }
    for tool in tools.TOOLS.values():
        assert tool.beschreibung and tool.modul == "A"
        assert tool.art in (tools.KIND_READ, tools.KIND_DRAFT)
        assert tool.schema_ein["type"] == "object"
        assert set(tool.beispiel) == {"args", "ergebnis"}


@pytest.mark.parametrize("tool_name", sorted(tools.TOOLS))
def test_jedes_werkzeug_liefert_sein_dokumentiertes_beispiel(
    example_data: Session, tool_name: str
) -> None:
    tool = tools.TOOLS[tool_name]
    assert tools.schema_violation(tool.beispiel["args"], tool.schema_ein) is None
    result = tools.call_tool(example_data, tool.name, tool.beispiel["args"], MAX)
    assert result == tool.beispiel["ergebnis"]
    if tool.art == tools.KIND_READ:
        assert tools.schema_violation(result["daten"], tool.schema_aus) is None


def test_werkzeug_entwuerfe_wirken_erst_nach_bestaetigung(example_data: Session) -> None:
    session = example_data
    week = (MON, date(2026, 12, 6))

    def total() -> Decimal:
        return service.summarize_hours(session, *week, 1, view_all=False).total

    booked = tools.call_tool(
        session, "stunden_buchen", {"datum": "2026-12-02", "stunden": "8,5", "projekt_id": 17}, MAX
    )
    assert total() == Decimal("11.00")  # der Entwurf allein bucht nichts
    info = service.confirm_draft(session, booked["entwurf_id"], 1, may_manage=False)
    assert (info.hours, info.project_id, total()) == (Decimal("8.50"), 17, Decimal("19.50"))
    with pytest.raises(ValueError, match="schon abgeschlossen"):
        service.confirm_draft(session, booked["entwurf_id"], 1, may_manage=False)

    changed = tools.call_tool(
        session, "stunden_aendern", {"buchung_id": 1, "felder": {"stunden": "9"}}, MAX
    )
    service.confirm_draft(session, changed["entwurf_id"], 1, may_manage=False)
    assert service.get_hours(session, 1, 1, False).hours == Decimal("9.00")
    assert service.get_hours(session, 1, 1, False).title == "Carport Berger"  # Rest bleibt

    removed = tools.call_tool(session, "stunden_loeschen", {"buchung_id": 2}, MAX)
    service.discard_draft(session, removed["entwurf_id"])
    assert total() == Decimal("20.00")  # verworfen: nichts gelöscht
    removed = tools.call_tool(session, "stunden_loeschen", {"buchung_id": 2}, MAX)
    assert service.confirm_draft(session, removed["entwurf_id"], 1, may_manage=False) is None
    assert total() == Decimal("17.50")


def test_bestaetigen_prueft_die_rechte_der_bestaetigenden_person(example_data: Session) -> None:
    chef = tools.Caller(account_id=2, view_all=True, may_manage=True)
    draft = tools.call_tool(example_data, "stunden_loeschen", {"buchung_id": 1}, chef)
    # Tom hat den Entwurf mit Recht angelegt, bestätigt ihn aber ohne: Max' Buchung ist für ihn
    # dann nicht zu sehen.
    with pytest.raises(LookupError):
        service.confirm_draft(example_data, draft["entwurf_id"], 2, may_manage=False)
    # Der Entwurf bleibt offen und lässt sich mit Recht bestätigen.
    assert service.confirm_draft(example_data, draft["entwurf_id"], 2, may_manage=True) is None


@pytest.mark.parametrize(
    ("name", "args", "expected"),
    [
        ("gibt_es_nicht", {}, ("fehler", "unbekannt")),
        ("stunden_buchen", {"datum": "2026-12-02"}, ("rueckfrage", "stunden")),
        ("stunden_buchen", {"datum": "2026-12-02", "stunden": "8"}, ("rueckfrage", "projekt_id")),
        (
            "stunden_buchen",
            {"datum": "2.12.", "stunden": "8", "projekt_id": 1},
            ("fehler", "ungueltig"),
        ),
        (
            "stunden_buchen",
            {"datum": "2026-12-02", "stunden": 8, "projekt_id": 1},
            ("fehler", "ungueltig"),
        ),
        (
            "stunden_buchen",
            {"datum": "2026-12-02", "stunden": "acht", "projekt_id": 1},
            ("fehler", "ungueltig"),
        ),
        (
            "stunden_buchen",
            {"datum": "2026-12-02", "stunden": "17", "projekt_id": 1},
            ("fehler", "ungueltig"),
        ),
        (
            "stunden_buchen",
            {"datum": "2026-12-02", "stunden": "8", "projekt_id": 1, "mitarbeiter_id": 2},
            ("fehler", "verboten"),
        ),
        ("stunden_aendern", {"buchung_id": 1, "felder": {}}, ("rueckfrage", "felder")),
        ("stunden_aendern", {"buchung_id": 3, "felder": {"stunden": "1"}}, ("fehler", "ungueltig")),
        ("stunden_loeschen", {"buchung_id": 3}, ("fehler", "ungueltig")),
        (
            "stunden_abfragen",
            {"von": "2026-11-30", "bis": "2026-12-06", "x": 1},
            ("fehler", "ungueltig"),
        ),
    ],
)
def test_werkzeuge_fragen_zurueck_und_lehnen_ab(
    example_data: Session, name: str, args: dict, expected: tuple[str, str]
) -> None:
    result = tools.call_tool(example_data, name, args, MAX)
    status, detail = expected
    assert result["status"] == status, result
    if status == "fehler":
        assert result["fehler"]["code"] == detail
    else:
        assert result["rueckfrage"]["feld"] == detail


def test_werkzeug_abfragen_zeigt_mit_recht_alle(example_data: Session) -> None:
    chef = tools.Caller(account_id=2, view_all=True)
    result = tools.call_tool(
        example_data, "stunden_abfragen", {"von": "2026-11-30", "bis": "2026-12-06"}, chef
    )
    assert result["daten"]["summe"] == "18.00"
    assert result["daten"]["je_mitarbeiter"] == [
        {"mitarbeiter_id": 1, "mitarbeiter": "Max", "stunden": "11.00"},
        {"mitarbeiter_id": 2, "mitarbeiter": "Tom", "stunden": "7.00"},
    ]
    assert result["daten"]["je_projekt"][0] == {"projekt_id": 17, "stunden": "15.50"}


# --- Zuletzt verwendete Projekte (Auswahlfeld) ----------------------------------------


def test_zuletzt_verwendete_projekte_neueste_zuerst(session: Session) -> None:
    max_, tom = _person(session, "max"), _person(session, "tom")
    day = date(2026, 11, 30)
    for project in (17, 18, 17):
        _book(session, max_, day, "1", project)
    _book(session, max_, day, "1", None, "Werkstatt")  # ohne Projekt: zählt nicht
    _book(session, tom, day, "1", 99)
    assert service.recent_projects(session, max_) == [17, 18]
    # Was jemand für andere bucht, hat er auch zuletzt verwendet.
    data = HoursIn(work_date=day, hours=Decimal("1"), project_id=42, account_id=tom)
    service.book(session, data, max_, may_manage=True)
    assert service.recent_projects(session, max_) == [42, 17, 18]
    for project in range(1, 8):
        _book(session, max_, day, "1", project)
    assert service.recent_projects(session, max_) == [7, 6, 5, 4, 3]


def test_api_zuletzt_verwendete_projekte(client_as: Callable[[str], TestClient]) -> None:
    geselle = client_as("journeyman")
    assert geselle.get("/api/hours/recent-projects").json() == []
    geselle.post("/api/hours", json={"work_date": "2026-11-30", "hours": "8", "project_id": 17})
    assert geselle.get("/api/hours/recent-projects").json() == [17]
