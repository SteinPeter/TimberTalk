# Tests für das Feature „Projekte“ (F3): Service, Endpunkte, Schnittstelle S-03 und
# KI-Werkzeuge (S-09 / S-12). Fixtures `session`, `client` und `client_as` kommen aus
# backend/conftest.py; jeder Test bekommt eine eigene, leere Datenbank.
#
# Welche Kunden es gibt, legt jeder Test selbst fest: Ohne weitere Angabe läuft er „ohne F2“
# (Fixture `ohne_f2`), mit `_install_fake_customers()` gegen nachgespielte Kunden. So hängen die
# Tests nicht davon ab, wie weit F2 gerade ist. Das Zusammenspiel mit dem echten F2 prüft
# `test_zusammen_mit_dem_echten_f2`.

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from threading import Barrier
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine

from timbertalk.features.audit import service as audit_service
from timbertalk.features.customers import service as customers_service
from timbertalk.features.projects import service, tools
from timbertalk.features.projects.models import (
    LONG_TEXT,
    PROJECT_STATUSES,
    SHORT_TEXT,
    Project,
    ProjectDraft,
)

# Der Tag des Anlegens in den Beispieldaten und damit die erste Projektnummer. So hängen Tests
# und Werkzeug-Beispiele nicht vom heutigen Datum ab.
TODAY = date(2026, 11, 25)
FIRST = 20260001


@pytest.fixture(autouse=True)
def ohne_f2(monkeypatch: pytest.MonkeyPatch) -> None:
    """Blendet die Funktionen von F2 aus, falls es sie schon gibt (Übergangsweg von F3)."""
    monkeypatch.delattr(customers_service, "get_customer", raising=False)
    monkeypatch.delattr(customers_service, "list_customers", raising=False)


# --- Beispieldaten für S-09 / S-12 ----------------------------------------------


def seed_example_data(session: Session) -> None:
    """Legt den Beispielstand an, auf dem alle Werkzeug-Beispiele aus `tools.TOOLS` laufen."""
    service.create_project(
        session,
        customer_id=4,
        customer_name="Berger",
        name="Carport",
        baustelle="Potsdam",
        status="geplant",
        start_date=date(2026, 12, 1),
        duration_days=4,
        today=TODAY,
    )


def _install_fake_customers(
    monkeypatch: pytest.MonkeyPatch,
    customers: dict[int, str],
    archived: set[int] | None = None,
) -> None:
    """Spielt ein fertiges Feature F2 (`customers/service.py`) für Tests der Kopplung nach.

    Wie dort lässt die Liste archivierte Kunden weg, der Einzelabruf liefert sie trotzdem.
    """
    hidden = archived or set()

    def fake_customer(customer_id: int):
        return SimpleNamespace(
            id=customer_id, name=customers[customer_id], archived=customer_id in hidden
        )

    def fake_get_customer(_session: Session, customer_id: int):
        return fake_customer(customer_id) if customer_id in customers else None

    def fake_list_customers(_session: Session):
        return [fake_customer(cid) for cid in customers if cid not in hidden]

    monkeypatch.setattr(customers_service, "get_customer", fake_get_customer, raising=False)
    monkeypatch.setattr(customers_service, "list_customers", fake_list_customers, raising=False)


# --- Service: Projekte anlegen, suchen, ändern, Status, archivieren -------------


def test_projekt_anlegen_und_enddatum_berechnen(session: Session) -> None:
    created = service.create_project(
        session,
        customer_id=4,
        customer_name="Holzbau Berger",
        name="Carport",
        baustelle="Potsdam",
        status="geplant",
        start_date=date(2026, 12, 1),
        duration_days=4,
        notes="Zufahrt über Gartenstraße",
        today=TODAY,
    )

    assert created.id == FIRST
    assert created.customer_id == 4
    assert created.customer_name == "Holzbau Berger"
    assert created.name == "Carport"
    assert created.baustelle == "Potsdam"
    assert created.status == "geplant"
    assert created.start_date == date(2026, 12, 1)
    assert created.duration_days == 4
    assert created.end_date == date(2026, 12, 4)
    assert created.notes == "Zufahrt über Gartenstraße"
    assert created.archived is False


def test_projekt_ohne_kunde_wird_abgelehnt(session: Session) -> None:
    with pytest.raises(ValueError, match="Kunde"):
        service.create_project(session, customer_id=None, name="Dachstuhl")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="Kunde"):
        service.create_project(session, customer_id=0, name="Dachstuhl")
    with pytest.raises(ValueError, match="Kunde"):
        service.create_project(session, customer_id=-2, name="Dachstuhl")


def test_projekt_prueft_eingaben_zu_name_status_und_zeitraum(session: Session) -> None:
    with pytest.raises(ValueError, match="Projektname"):
        service.create_project(session, customer_id=1, name="   ")
    with pytest.raises(ValueError, match="Status"):
        service.create_project(session, customer_id=1, name="Carport", status="unbekannt")
    with pytest.raises(ValueError, match="Enddatum"):
        service.create_project(
            session,
            customer_id=1,
            name="Carport",
            start_date=date(2026, 12, 10),
            end_date=date(2026, 12, 5),
        )
    with pytest.raises(ValueError, match="Dauer"):
        service.create_project(session, customer_id=1, name="Carport", duration_days=0)


def test_alle_fuenf_status_setzbar_und_schreibweise_in_arbeit(session: Session) -> None:
    project = service.create_project(session, customer_id=2, name="Dachausbau")
    for status in PROJECT_STATUSES:
        updated = service.set_project_status(session, project.id, status)
        assert updated.status == status

    normalized = service.set_project_status(session, project.id, "in Arbeit")
    assert normalized.status == "in_arbeit"


def test_projekt_suchen_aendern_und_archivieren(session: Session) -> None:
    p1 = service.create_project(
        session,
        customer_id=4,
        customer_name="Berger",
        name="Carport",
        baustelle="Potsdam",
        status="geplant",
    )
    p2 = service.create_project(
        session,
        customer_id=7,
        customer_name="Müller",
        name="Gaube",
        baustelle="Werder",
        status="in_arbeit",
    )

    # Suche über mehrere Wörter aus Kundenname und Projektname
    hits = service.list_projects(session, text="Berger Carport")
    assert [p.id for p in hits] == [p1.id]

    # Suche nach der Projektnummer, auch so geschrieben, wie die Oberfläche sie zeigt
    for text in (str(p1.id), f"#{p1.id}", f"Nr. {p1.id}"):
        assert [p.id for p in service.list_projects(session, text=text)] == [p1.id]

    # Filtern nach Status und Kunde
    assert [p.id for p in service.list_projects(session, status="in_arbeit")] == [p2.id]
    assert [p.id for p in service.list_projects(session, customer_id=4)] == [p1.id]

    # Ändern
    edited = service.update_project(
        session,
        p1.id,
        {"baustelle": "Werder (Havel)", "notes": "Holz bestellt"},
    )
    assert edited.baustelle == "Werder (Havel)"
    assert edited.notes == "Holz bestellt"

    # Archivieren: verschwindet aus der normalen Liste, bleibt aber mit Filter sichtbar
    archived = service.archive_project(session, p1.id)
    assert archived.archived is True
    assert [p.id for p in service.list_projects(session)] == [p2.id]
    assert {p.id for p in service.list_projects(session, include_archived=True)} == {p1.id, p2.id}

    # Wiederherstellen
    restored = service.archive_project(session, p1.id, archived=False)
    assert restored.archived is False
    assert {p.id for p in service.list_projects(session)} == {p1.id, p2.id}


# --- Schnittstelle S-03 & Kopplung an F2 (Kunden) -------------------------------


def test_s03_get_project_und_get_customer_ohne_f2(session: Session) -> None:
    seed_example_data(session)

    project = service.get_project(session, FIRST)
    assert project is not None
    assert project.id == FIRST
    assert project.name == "Carport"
    assert project.customer_id == 4
    assert project.baustelle == "Potsdam"
    assert project.status == "geplant"
    assert service.get_project(session, 999) is None
    assert service.get_project(session, 0) is None

    customer = service.get_customer(session, 4)
    assert customer is not None
    assert customer.id == 4
    assert customer.name == "Berger"
    assert service.get_customer(session, 999) is None


def test_s03_und_kundenpruefung_mit_f2_service(
    session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install_fake_customers(monkeypatch, {4: "Familie Berger", 9: "Zimmerei Schulz"})

    assert service.get_customer(session, 4) == service.CustomerInfo(id=4, name="Familie Berger")
    assert service.get_customer(session, 999) is None

    # Unbekannter Kunde wird beim Anlegen abgelehnt
    with pytest.raises(LookupError, match="Kunde 999"):
        service.create_project(session, customer_id=999, name="Terrasse")

    # Bekannter Kunde bekommt automatisch seinen Namen aus F2
    created = service.create_project(session, customer_id=4, name="Terrasse", baustelle="Berlin")
    assert created.customer_name == "Familie Berger"

    # Kunden-Projekt-Liste zeigt alle F2-Kunden samt ihrer Projekte
    grouped = service.list_customer_projects(session)
    by_id = {entry.customer.id: entry for entry in grouped}
    assert set(by_id) == {4, 9}
    assert [p.id for p in by_id[4].projects] == [created.id]
    assert by_id[9].projects == []
    assert [p.id for p in service.list_projects_for_customer(session, 4)] == [created.id]


# --- Endpunkte (/api/projects) --------------------------------------------------


def test_api_projekt_lebenszyklus(client: TestClient) -> None:
    # Ohne Kunde abgelehnt (422)
    missing_customer = client.post("/api/projects", json={"name": "Carport"})
    assert missing_customer.status_code == 422

    # Anlegen
    created_resp = client.post(
        "/api/projects",
        json={
            "customer_id": 4,
            "customer_name": "Berger",
            "name": "Carport",
            "baustelle": "Potsdam",
            "status": "angefragt",
            "start_date": "2026-12-01",
            "duration_days": 4,
        },
    )
    assert created_resp.status_code == 201
    created = created_resp.json()
    project_id = created["id"]
    assert created["end_date"] == "2026-12-04"

    # Einzelabruf & 404
    assert client.get(f"/api/projects/{project_id}").status_code == 200
    assert client.get("/api/projects/999").status_code == 404

    # Ändern & Status setzen
    patched = client.patch(
        f"/api/projects/{project_id}", json={"version": 1, "baustelle": "Werder"}
    )
    assert patched.status_code == 200
    assert patched.json()["baustelle"] == "Werder"

    status_resp = client.patch(
        f"/api/projects/{project_id}/status",
        json={"version": 2, "status": "in_arbeit"},
    )
    assert status_resp.status_code == 200
    assert status_resp.json()["status"] == "in_arbeit"

    # Suche & Kunden-Projekt-Ansicht
    search = client.get("/api/projects", params={"text": "Berger Carport", "status": "in_arbeit"})
    assert search.status_code == 200
    assert [item["id"] for item in search.json()] == [project_id]

    customers_resp = client.get("/api/projects/customers")
    assert customers_resp.status_code == 200
    assert customers_resp.json()["customers"] == [{"id": 4, "name": "Berger"}]

    by_customer = client.get("/api/projects/by-customer")
    assert by_customer.status_code == 200
    assert len(by_customer.json()) == 1
    assert by_customer.json()[0]["projects"][0]["id"] == project_id

    # Archivieren & wieder einblenden
    archived = client.post(
        f"/api/projects/{project_id}/archive", json={"version": 3, "archived": True}
    )
    assert archived.status_code == 200
    assert archived.json()["archived"] is True
    assert client.get("/api/projects").json() == []
    assert len(client.get("/api/projects", params={"include_archived": True}).json()) == 1


# --- Werkzeuge nach S-09 und S-12 -----------------------------------------------


def test_werkzeug_katalog_ist_vollstaendig() -> None:
    expected = {
        "projekt_suchen",
        "projekt_anlegen",
        "projekt_aendern",
        "projekt_status_setzen",
        "projekt_archivieren",
    }
    assert set(tools.TOOLS) == expected
    for tool in tools.TOOLS.values():
        assert tool.beschreibung
        assert tool.art in (tools.KIND_READ, tools.KIND_DRAFT)
        assert tool.modul == "A"
        assert "args" in tool.beispiel and "ergebnis" in tool.beispiel


@pytest.mark.parametrize("tool_name", sorted(tools.TOOLS))
def test_jedes_werkzeug_liefert_sein_dokumentiertes_beispiel(
    session: Session,
    tool_name: str,
) -> None:
    seed_example_data(session)
    tool = tools.TOOLS[tool_name]
    result = tools.call_tool(session, tool.name, tool.beispiel["args"])
    assert result == tool.beispiel["ergebnis"]


def test_werkzeuge_entwurf_bestaetigen_und_verwerfen(session: Session) -> None:
    # 1. projekt_anlegen legt erst einen Entwurf an – noch kein echtes Projekt in der Liste
    res_create = tools.call_tool(
        session,
        "projekt_anlegen",
        {"kunde_id": 5, "name": "Dachstuhl", "baustelle_ort": "Spandau", "start": "2026-12-10"},
    )
    assert res_create["status"] == "ok"
    assert service.list_projects(session) == []

    # Erst nach confirm_draft existiert das Projekt
    created = service.confirm_draft(session, res_create["entwurf_id"])
    assert created.name == "Dachstuhl"
    assert created.baustelle == "Spandau"
    assert created.start_date == date(2026, 12, 10)

    # 2. projekt_aendern und projekt_status_setzen als Entwurf + Bestätigung
    res_edit = tools.call_tool(
        session,
        "projekt_aendern",
        {"projekt_id": created.id, "felder": {"baustelle_ort": "Falkensee", "dauer_tage": 5}},
    )
    assert res_edit["status"] == "ok"
    assert service.get_project(session, created.id).baustelle == "Spandau"  # type: ignore[union-attr]
    updated = service.confirm_draft(session, res_edit["entwurf_id"])
    assert updated.baustelle == "Falkensee"
    assert updated.end_date == date(2026, 12, 14)

    res_status = tools.call_tool(
        session,
        "projekt_status_setzen",
        {"projekt_id": created.id, "status": "abgeschlossen"},
    )
    confirmed_status = service.confirm_draft(session, res_status["entwurf_id"])
    assert confirmed_status.status == "abgeschlossen"

    # 3. projekt_archivieren verwerfen → Projekt bleibt aktiv
    res_arch = tools.call_tool(session, "projekt_archivieren", {"projekt_id": created.id})
    service.reject_draft(session, res_arch["entwurf_id"])
    assert service.get_project(session, created.id).archived is False  # type: ignore[union-attr]


def test_werkzeuge_rueckfragen_fehler_und_trefferlimit(
    session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Unbekanntes Werkzeug
    unknown = tools.call_tool(session, "gibt_es_nicht", {})
    assert unknown["status"] == "fehler"
    assert unknown["fehler"]["code"] == "unbekannt"

    # Fehlende Pflichtangabe → Rückfrage statt Raten
    missing = tools.call_tool(session, "projekt_anlegen", {"name": "Carport"})
    assert missing["status"] == "rueckfrage"
    assert missing["rueckfrage"]["feld"] == "kunde_id"

    # Leeres felder-Dict → Rückfrage
    seed_example_data(session)
    empty_fields = tools.call_tool(session, "projekt_aendern", {"projekt_id": FIRST, "felder": {}})
    assert empty_fields["status"] == "rueckfrage"
    assert empty_fields["rueckfrage"]["feld"] == "felder"

    # Unbekannter Kunde (wenn F2 aktiv) → fehler
    _install_fake_customers(monkeypatch, {4: "Berger"})
    bad_customer = tools.call_tool(
        session,
        "projekt_anlegen",
        {"kunde_id": 999, "name": "Schuppen"},
    )
    assert bad_customer["status"] == "fehler"
    assert bad_customer["fehler"]["code"] == "ungueltig"

    # Ungültiges Datum oder falscher Typ stürzen nicht ab
    bad_date = tools.call_tool(
        session,
        "projekt_anlegen",
        {"kunde_id": 4, "name": "Schuppen", "start": "kein-datum"},
    )
    assert bad_date["status"] == "fehler"

    bad_arg = tools.call_tool(session, "projekt_suchen", {"unbekannt": 1})
    assert bad_arg["status"] == "fehler"

    # Suche liefert höchstens 10 Treffer (S-09)
    for index in range(12):
        service.create_project(session, customer_id=4, name=f"Auftrag {index}")
    hits = tools.call_tool(session, "projekt_suchen", {"kunde_id": 4})
    assert hits["status"] == "ok"
    assert len(hits["daten"]["treffer"]) == service.MAX_SEARCH_RESULTS


@pytest.mark.parametrize("tool_name", sorted(tools.TOOLS))
def test_jedes_beispiel_passt_zu_den_schemata(session: Session, tool_name: str) -> None:
    seed_example_data(session)
    tool = tools.TOOLS[tool_name]
    assert tools.schema_violation(tool.beispiel["args"], tool.schema_ein) is None
    result = tools.call_tool(session, tool.name, tool.beispiel["args"])
    # schema_aus beschreibt nach S-09 nur „daten“, also die Antwort lesender Werkzeuge.
    if "daten" in result:
        assert tools.schema_violation(result["daten"], tool.schema_aus) is None


@pytest.mark.parametrize(
    ("tool_name", "args", "field"),
    [
        ("projekt_suchen", {"text": 5}, "text"),
        ("projekt_suchen", {"status": 5}, "status"),
        ("projekt_suchen", {"status": "fertig"}, "status"),
        ("projekt_suchen", {"archivierte_anzeigen": "false"}, "archivierte_anzeigen"),
        ("projekt_suchen", {"unbekannt": 1}, "unbekannt"),
        ("projekt_anlegen", {"kunde_id": "4", "name": "Carport"}, "kunde_id"),
        ("projekt_anlegen", {"kunde_id": 4, "name": "C", "dauer_tage": True}, "dauer_tage"),
        ("projekt_aendern", {"projekt_id": FIRST, "felder": "Werder"}, "felder"),
        ("projekt_aendern", {"projekt_id": FIRST, "felder": {"farbe": "rot"}}, "felder.farbe"),
        ("projekt_aendern", {"projekt_id": FIRST, "felder": {"start": 5}}, "felder.start"),
    ],
)
def test_werkzeug_nennt_bei_schemaverstoss_das_feld(
    session: Session,
    tool_name: str,
    args: dict,
    field: str,
) -> None:
    seed_example_data(session)
    result = tools.call_tool(session, tool_name, args)
    assert result["status"] == "fehler"
    assert result["fehler"]["code"] == "ungueltig"
    assert f"„{field}“" in result["fehler"]["meldung"]


def test_werkzeug_freiwillige_angabe_null_und_datumsformat(session: Session) -> None:
    seed_example_data(session)
    hits = tools.call_tool(session, "projekt_suchen", {"text": None, "kunde_id": None})
    assert hits["status"] == "ok"
    assert len(hits["daten"]["treffer"]) == 1

    for value in ("20261201", "2026-W49-1", "2026-13-01"):
        result = tools.call_tool(
            session,
            "projekt_anlegen",
            {"kunde_id": 4, "name": "Schuppen", "start": value},
        )
        assert result["status"] == "fehler"


# --- Zeitraum, Grenzwerte und Entwürfe ------------------------------------------


def _carport(session: Session):
    """Ein Projekt vom 01.12. bis 04.12. (4 Tage)."""
    seed_example_data(session)
    return service.get_project(session, FIRST)


@pytest.mark.parametrize(
    ("fields", "expected"),
    [
        # So schickt es die Oberfläche: alle Felder, nur eines wirklich geändert.
        (
            {"duration_days": 10, "end_date": date(2026, 12, 4)},
            (date(2026, 12, 1), 10, date(2026, 12, 10)),
        ),
        (
            {"start_date": date(2026, 12, 20), "end_date": date(2026, 12, 4)},
            (date(2026, 12, 20), 4, date(2026, 12, 23)),
        ),
        ({"end_date": date(2026, 12, 10)}, (date(2026, 12, 1), 10, date(2026, 12, 10))),
        ({"end_date": None}, (date(2026, 12, 1), 4, date(2026, 12, 4))),
        ({"duration_days": None}, (date(2026, 12, 1), None, date(2026, 12, 4))),
    ],
)
def test_zeitraum_bleibt_beim_aendern_stimmig(
    session: Session,
    fields: dict,
    expected: tuple,
) -> None:
    project = _carport(session)
    updated = service.update_project(session, project.id, fields)
    assert (updated.start_date, updated.duration_days, updated.end_date) == expected


def test_widerspruechlicher_oder_zu_spaeter_zeitraum_wird_abgelehnt(session: Session) -> None:
    with pytest.raises(ValueError, match="passen nicht zusammen"):
        service.create_project(
            session,
            customer_id=1,
            name="Carport",
            start_date=date(2026, 12, 1),
            duration_days=4,
            end_date=date(2026, 12, 20),
        )
    with pytest.raises(ValueError, match="zu weit"):
        service.create_project(
            session,
            customer_id=1,
            name="Carport",
            start_date=date(9999, 12, 30),
            duration_days=10,
        )


def test_riesige_nummern_sind_unbekannt_statt_absturz(
    session: Session,
    client: TestClient,
) -> None:
    huge = 10**30
    assert service.get_project(session, huge) is None
    assert service.get_customer(session, huge) is None
    with pytest.raises(ValueError, match="Kunde"):
        service.create_project(session, customer_id=huge, name="Carport")
    assert client.get(f"/api/projects/{huge}").status_code == 404
    assert client.get("/api/projects", params={"customer_id": huge}).status_code == 422
    body = {"version": 1, "name": "x"}
    assert client.patch(f"/api/projects/{huge}", json=body).status_code == 422


def test_abgelehnte_aenderung_hinterlaesst_nichts(session: Session) -> None:
    project = _carport(session)
    with pytest.raises(ValueError, match="Enddatum"):
        service.update_project(
            session,
            project.id,
            {"name": "Neuer Name", "end_date": date(2026, 1, 1)},
        )
    session.commit()  # eine spätere Speicherung darf nichts Halbes mitnehmen
    session.expire_all()
    assert service.get_project(session, project.id).name == "Carport"  # type: ignore[union-attr]


def test_veralteter_entwurf_wird_abgelehnt_und_bleibt_offen(session: Session) -> None:
    project = _carport(session)
    draft_id = service.update_project_draft(session, project.id, {"duration_days": 20})
    service.update_project(session, project.id, {"start_date": date(2027, 3, 1)})

    with pytest.raises(service.OutdatedProjectError, match="inzwischen geändert"):
        service.confirm_draft(session, draft_id)
    assert service.get_project(session, project.id).duration_days == 4  # type: ignore[union-attr]
    service.reject_draft(session, draft_id)  # noch offen, also verwerfbar


def test_entwurf_nur_einmal(session: Session) -> None:
    project = _carport(session)
    draft_id = service.update_project_draft(
        session,
        project.id,
        {"end_date": date(2026, 12, 10)},
    )
    service.reject_draft(session, draft_id)
    with pytest.raises(ValueError, match="bereits abgeschlossen"):
        service.confirm_draft(session, draft_id)

    create_id = service.create_project_draft(session, customer_id=4, name="Gaube")
    created = service.confirm_draft(session, create_id)
    assert created.customer_name == "Berger"  # ohne F2: der schon bekannte Name
    with pytest.raises(ValueError, match="bereits abgeschlossen"):
        service.confirm_draft(session, create_id)
    assert len(service.list_projects(session)) == 2


def test_entwurf_nur_mit_kundenname(session: Session) -> None:
    project = _carport(session)
    draft_id = service.update_project_draft(session, project.id, {"customer_name": "Familie B."})
    assert service.confirm_draft(session, draft_id).customer_name == "Familie B."


def test_projekt_eines_entfernten_kunden_bleibt_aenderbar(
    session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project = _carport(session)
    _install_fake_customers(monkeypatch, {9: "Zimmerei Schulz"})  # Kunde 4 fehlt jetzt
    updated = service.update_project(
        session,
        project.id,
        {"customer_id": 4, "baustelle": "Werder"},
    )
    assert updated.baustelle == "Werder"
    assert updated.customer_name == "Berger"


# --- Versionsnummer gegen stilles Überschreiben ---------------------------------


def test_zweite_aenderung_mit_alter_version_wird_abgelehnt(session: Session) -> None:
    project = _carport(session)
    assert project.version == 1

    first = service.update_project(session, project.id, {"baustelle": "Werder"}, 1)
    assert first.version == 2
    for change in (
        lambda: service.update_project(session, project.id, {"baustelle": "Berlin"}, 1),
        lambda: service.set_project_status(session, project.id, "in_arbeit", 1),
        lambda: service.archive_project(session, project.id, expected_version=1),
    ):
        with pytest.raises(service.OutdatedProjectError):
            change()
    stored = service.get_project(session, project.id)
    assert stored == first


def test_api_veraltete_version_gibt_409(client: TestClient) -> None:
    created = client.post("/api/projects", json={"customer_id": 4, "name": "Carport"}).json()
    url = f"/api/projects/{created['id']}"
    assert client.patch(url, json={"version": 1, "name": "Gaube"}).status_code == 200

    stale = client.patch(url, json={"version": 1, "name": "Schuppen"})
    assert stale.status_code == 409
    assert "inzwischen geändert" in stale.json()["detail"]
    assert (
        client.patch(f"{url}/status", json={"version": 1, "status": "geplant"}).status_code == 409
    )
    assert client.post(f"{url}/archive", json={"version": 1}).status_code == 409
    assert client.get(url).json()["name"] == "Gaube"
    # Ohne Version ließe sich wieder still überschreiben.
    assert client.patch(url, json={"name": "Schuppen"}).status_code == 422


# --- Rechte (F10) und Änderungsprotokoll (F11) ----------------------------------


@pytest.mark.parametrize("role", ["journeyman", "apprentice"])
def test_api_ohne_recht_nur_lesen(client_as, role: str) -> None:
    created = client_as("master").post("/api/projects", json={"customer_id": 4, "name": "C"})
    assert created.status_code == 201
    url = f"/api/projects/{created.json()['id']}"
    browser = client_as(role)

    for path in ("/api/projects", url, "/api/projects/customers", "/api/projects/by-customer"):
        assert browser.get(path).status_code == 200
    for response in (
        browser.post("/api/projects", json={"customer_id": 4, "name": "Neu"}),
        browser.patch(url, json={"version": 1, "name": "Neu"}),
        browser.patch(f"{url}/status", json={"version": 1, "status": "geplant"}),
        browser.post(f"{url}/archive", json={"version": 1}),
    ):
        assert response.status_code == 403
        assert "Projekte anlegen" in response.json()["detail"]


@pytest.mark.parametrize("role", ["admin", "owner", "master", "office"])
def test_api_mit_recht_anlegen(client_as, role: str) -> None:
    response = client_as(role).post("/api/projects", json={"customer_id": 4, "name": "Carport"})
    assert response.status_code == 201


def test_api_ohne_anmeldung(anonymous_client: TestClient) -> None:
    assert anonymous_client.get("/api/projects").status_code == 401


def test_aenderungen_stehen_im_protokoll(client: TestClient, session: Session) -> None:
    created = client.post("/api/projects", json={"customer_id": 4, "name": "Carport"}).json()
    url = f"/api/projects/{created['id']}"
    client.patch(url, json={"version": 1, "name": "Gaube"})
    client.patch(f"{url}/status", json={"version": 2, "status": "geplant"})
    client.post(f"{url}/archive", json={"version": 3})

    events = audit_service.list_events(session, "Projekte")
    assert [event.action for event in reversed(events)] == [
        "Projekt anlegen",
        "Projekt ändern",
        "Projektstatus setzen",
        "Projekt archivieren oder wiederherstellen",
    ]


# --- Kunden: ein Name je Nummer, archivierte Kunden, echtes F2 -------------------


def test_ohne_f2_hat_eine_kundennummer_nur_einen_namen(session: Session) -> None:
    first = service.create_project(session, customer_id=4, name="Carport", customer_name="Müller")
    with pytest.raises(ValueError, match="schon als „Müller“ bekannt"):
        service.create_project(session, customer_id=4, name="Gaube", customer_name="Schmidt")

    same = service.create_project(session, customer_id=4, name="Gaube", customer_name="müller")
    unnamed = service.create_project(session, customer_id=4, name="Zaun")
    assert same.customer_name == unnamed.customer_name == "Müller"
    with pytest.raises(ValueError, match="schon als"):
        service.update_project(session, first.id, {"customer_name": "Schmidt"})

    # Ein anderes Projekt lässt sich nicht an Kunde 4 hängen, wenn der Name nicht passt.
    other = service.create_project(session, customer_id=7, name="Dach", customer_name="Weber")
    with pytest.raises(ValueError, match="schon als"):
        service.update_project(session, other.id, {"customer_id": 4, "customer_name": "Weber"})


def test_ohne_f2_name_nachtragen_und_berichtigen(session: Session) -> None:
    unnamed = service.create_project(session, customer_id=4, name="Carport")
    assert unnamed.customer_name == "Kunde #4"

    # Der Platzhalter zählt nicht als Name.
    updated = service.update_project(session, unnamed.id, {"customer_name": "Kunde #4"})
    assert updated.customer_name == "Kunde #4"
    named = service.create_project(session, customer_id=4, name="Gaube", customer_name="Muler")
    assert service.get_project(session, unnamed.id).customer_name == "Muler"  # type: ignore[union-attr]

    # Solange nur ein Projekt den Namen trägt, lässt er sich berichtigen.
    fixed = service.update_project(session, named.id, {"customer_name": "Müller"})
    assert fixed.customer_name == "Müller"
    assert service.get_customer(session, 4) == service.CustomerInfo(id=4, name="Müller")


def test_kein_neues_projekt_fuer_archivierte_kunden(
    session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install_fake_customers(monkeypatch, {4: "Berger", 9: "Schulz"})
    project = service.create_project(session, customer_id=4, name="Carport")
    other = service.create_project(session, customer_id=9, name="Dach")
    draft_id = service.create_project_draft(session, customer_id=4, name="Zaun")
    _install_fake_customers(monkeypatch, {4: "Berger", 9: "Schulz"}, archived={4})

    with pytest.raises(ValueError, match="archiviert"):
        service.create_project(session, customer_id=4, name="Gaube")
    with pytest.raises(ValueError, match="archiviert"):
        service.update_project(session, other.id, {"customer_id": 4})
    with pytest.raises(ValueError, match="archiviert"):
        service.confirm_draft(session, draft_id)
    result = tools.call_tool(session, "projekt_anlegen", {"kunde_id": 4, "name": "Gaube"})
    assert result["status"] == "fehler"

    # Vorhandene Projekte bleiben lesbar und änderbar.
    changed = service.update_project(session, project.id, {"status": "abgeschlossen"})
    assert changed.customer_name == "Berger"
    assert [c.id for c in service.list_customers(session).customers] == [9]
    assert {g.customer.id for g in service.list_customer_projects(session)} == {4, 9}


def test_zusammen_mit_dem_echten_f2(session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.undo()  # hier gilt das echte F2, nicht `ohne_f2`
    if not hasattr(customers_service, "create_customer"):
        pytest.skip("F2 legt noch keine Kunden an.")
    from timbertalk.features.customers.models import CustomerInput

    customer = customers_service.create_customer(session, CustomerInput(last_name="Berger"))
    created = service.create_project(session, customer_id=customer.id, name="Carport")
    assert created.customer_name == customer.name
    with pytest.raises(LookupError, match="gibt es nicht"):
        service.create_project(session, customer_id=customer.id + 1, name="Gaube")

    customers_service.archive_customer(session, customer.id)
    with pytest.raises(ValueError, match="archiviert"):
        service.create_project(session, customer_id=customer.id, name="Gaube")
    assert service.get_project(session, created.id).customer_name == customer.name  # type: ignore[union-attr]


# --- Projektnummern --------------------------------------------------------------


def _create(session: Session, today: date = TODAY, **fields):
    """Legt ein Projekt für Kunde 4 an; nur die Nummer interessiert."""
    return service.create_project(session, customer_id=4, name="Dach", today=today, **fields)


def test_erste_nummer_und_weiterzaehlen(session: Session) -> None:
    assert [_create(session).id for _ in range(3)] == [FIRST, FIRST + 1, FIRST + 2]


def test_neues_geschaeftsjahr_beginnt_wieder_bei_eins(session: Session) -> None:
    # Es zählt der Tag des Anlegens, nicht der geplante Beginn.
    assert _create(session, date(2026, 12, 31), start_date=date(2027, 3, 1)).id == 20260001
    assert _create(session, date(2027, 1, 1), start_date=date(2026, 3, 1)).id == 20270001
    assert _create(session, date(2027, 1, 2)).id == 20270002
    assert _create(session, date(2026, 12, 31)).id == 20260002


def test_beginn_des_geschaeftsjahres_ist_einstellbar(
    session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(service, "FISCAL_YEAR_START_MONTH", 7)
    assert _create(session, date(2027, 6, 30)).id == 20260001
    assert _create(session, date(2027, 7, 1)).id == 20270001


def test_ohne_datum_gilt_heute(session: Session) -> None:
    created = service.create_project(session, customer_id=4, name="Dach")
    assert created.id // 10_000 == date.today().year


def test_archivierte_projekte_zaehlen_mit(session: Session) -> None:
    _create(session)
    last = _create(session)
    service.archive_project(session, last.id)
    assert _create(session).id == last.id + 1


def test_alte_kleine_nummern_und_volles_jahr(session: Session) -> None:
    # Ein Projekt aus der Zeit vor der Jahresnummer stört nicht.
    session.add(Project(id=17, customer_id=4, name="Alt"))
    session.commit()
    assert _create(session).id == FIRST

    session.add(Project(id=20269999, customer_id=4, name="Letztes"))
    session.commit()
    with pytest.raises(ValueError, match="alle Projektnummern vergeben"):
        _create(session)
    assert _create(session, date(2027, 1, 1)).id == 20270001


def test_nummer_laesst_sich_nicht_von_hand_setzen(client: TestClient) -> None:
    body = {"customer_id": 4, "name": "Carport", "id": 17}
    created = client.post("/api/projects", json=body).json()
    assert created["id"] // 10_000 == date.today().year

    url = f"/api/projects/{created['id']}"
    patched = client.patch(url, json={"version": 1, "name": "Gaube", "id": 17})
    assert patched.json()["id"] == created["id"]
    assert client.get("/api/projects/17").status_code == 404


def _stale_number_once(monkeypatch: pytest.MonkeyPatch) -> None:
    """Spielt gleichzeitiges Anlegen nach: Der erste Versuch bekommt eine vergebene Nummer."""
    real = service._next_project_number
    stale = [FIRST]
    monkeypatch.setattr(
        service,
        "_next_project_number",
        lambda session, today: stale.pop() if stale else real(session, today),
    )


def test_vergebene_nummer_wird_uebersprungen(
    session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = _create(session, notes="zuerst")
    _stale_number_once(monkeypatch)
    second = _create(session)
    assert (first.id, second.id) == (FIRST, FIRST + 1)
    assert service.get_project(session, FIRST).notes == "zuerst"  # type: ignore[union-attr]


def test_wirklich_gleichzeitiges_anlegen(tmp_path: Path) -> None:
    """Mehrere Verbindungen auf eine Datei legen im selben Augenblick an."""
    engine = create_engine(
        f"sqlite:///{tmp_path / 'gleichzeitig.db'}", connect_args={"check_same_thread": False}
    )
    SQLModel.metadata.create_all(engine)
    people = 8
    start = Barrier(people)

    def create(_: int) -> int:
        with Session(engine) as own_session:
            start.wait()
            return _create(own_session).id

    with ThreadPoolExecutor(max_workers=people) as pool:
        numbers = list(pool.map(create, range(people)))
    engine.dispose()
    assert sorted(numbers) == list(range(FIRST, FIRST + people))


def test_nummer_entsteht_erst_beim_bestaetigen(session: Session) -> None:
    rejected = service.create_project_draft(session, customer_id=4, name="Verworfen")
    kept = service.create_project_draft(session, customer_id=4, name="Gaube")
    assert service.list_projects(session) == []

    service.reject_draft(session, rejected)
    # Zwischen Entwurf und Bestätigung vergeht der Jahreswechsel.
    created = service.confirm_draft(session, kept, today=date(2027, 1, 4))
    assert created.id == 20270001  # keine Lücke durch den verworfenen Entwurf


def test_entwurf_bleibt_bei_vergebener_nummer_in_der_sitzung(
    session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _create(session)
    draft_id = service.create_project_draft(session, customer_id=4, name="Gaube")
    _stale_number_once(monkeypatch)

    created = service.confirm_draft(session, draft_id, today=TODAY)

    assert created.id == FIRST + 1
    draft = session.get(ProjectDraft, draft_id)
    assert (draft.status, draft.project_id) == ("confirmed", created.id)  # type: ignore[union-attr]
    with pytest.raises(ValueError, match="bereits abgeschlossen"):
        service.confirm_draft(session, draft_id)
    assert len(service.list_projects(session)) == 2


# --- Längengrenzen ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("field", "limit"),
    [
        ("name", SHORT_TEXT),
        ("baustelle", SHORT_TEXT),
        ("customer_name", SHORT_TEXT),
        ("notes", LONG_TEXT),
    ],
)
def test_zu_lange_texte_werden_abgelehnt(
    session: Session,
    client: TestClient,
    field: str,
    limit: int,
) -> None:
    fields = {"customer_id": 4, "name": "Carport", field: "x" * limit}
    created = client.post("/api/projects", json=fields)
    assert created.status_code == 201

    too_long = {**fields, field: "x" * (limit + 1)}
    assert client.post("/api/projects", json=too_long).status_code == 422
    url = f"/api/projects/{created.json()['id']}"
    patch = {"version": 1, field: "x" * (limit + 1)}
    assert client.patch(url, json=patch).status_code == 422
    # Auch ohne API, also für Werkzeuge und andere Features.
    with pytest.raises(ValueError, match=f"höchstens {limit} Zeichen"):
        service.create_project(session, **too_long)
    with pytest.raises(ValueError, match=f"höchstens {limit} Zeichen"):
        service.update_project(session, created.json()["id"], {field: "x" * (limit + 1)})


def test_werkzeug_meldet_zu_langen_text(session: Session) -> None:
    args = {"kunde_id": 4, "name": "x" * (SHORT_TEXT + 1)}
    result = tools.call_tool(session, "projekt_anlegen", args)
    assert result["status"] == "fehler"
    assert "höchstens" in result["fehler"]["meldung"]
