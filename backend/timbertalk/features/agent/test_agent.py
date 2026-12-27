# Tests für das Feature „Spracheingabe und Chat“ (F17) – ohne KI, gegen den Platzhalter.
# Geprüft werden die Schnittstelle S-17 (message, confirm), das Gespräch je Konto, die
# Aktionskarten und der Name des Assistenten.

import base64
from collections.abc import Callable
from datetime import date, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from timbertalk.features.agent import placeholder
from timbertalk.features.customers import service as customers
from timbertalk.features.customers.models import CustomerInput
from timbertalk.features.materials import service as materials
from timbertalk.features.projects import service as projects

AUDIO = base64.b64encode(b"eine Aufnahme").decode()


@pytest.fixture
def betrieb(session: Session) -> dict[str, int]:
    """Drei Materialien mit Preis und zwei Projekte. Gibt die Nummern zurück."""
    ids = {}
    for key, name, unit in [
        ("kvh120", "Konstruktionsvollholz C24 60×120", "m³"),
        ("kvh200", "Konstruktionsvollholz C24 80×200", "m³"),
        ("latten", "Dachlatten 30×50 sortiert", "m"),
    ]:
        item = materials.create_material(session, name, "Bauholz", unit)
        materials.add_price(session, item.id, Decimal("10.00"), date(2020, 1, 1))
        ids[key] = item.id
    for key, family, name in [("carport", "Berger", "Carport"), ("dach", "Sommer", "Dachstuhl")]:
        customer = customers.create_customer(
            session, CustomerInput(first_name="Familie", last_name=family)
        )
        ids[key] = projects.create_project(session, customer_id=customer.id, name=name).id
    return ids


def say(browser: TestClient, text: str, conversation: str | None = None, **extra) -> dict:
    """Schickt einen Satz und gibt die ganze Antwort zurück."""
    response = browser.post(
        "/api/agent/message",
        json={"modul": "A", "text": text, "gespraech_id": conversation, **extra},
    )
    assert response.status_code == 200, response.text
    return response.json()


def decide(browser: TestClient, card_id: int, aktion: str = "bestaetigen"):
    return browser.post("/api/agent/confirm", json={"entwurf_id": card_id, "aktion": aktion})


def booked(session: Session, project_id: int) -> list:
    return materials.list_bookings(session, project_id)


# --- Vom Satz zur Buchung ---------------------------------------------------------


def test_satz_wird_karte_und_erst_nach_bestaetigung_gebucht(client, session, betrieb) -> None:
    answer = say(client, "120 Meter Dachlatten bei Berger verbaut")
    assert answer["erkannter_text"] == "120 Meter Dachlatten bei Berger verbaut"
    assert answer["modus"] == "lokal"
    card = answer["antwort"]
    assert card["art"] == "entwurf"
    assert card["needs_confirmation"] is True
    assert {row["feld"]: row["neu"] for row in card["aenderungen"]} == {
        "Material": "Dachlatten 30×50 sortiert",
        "Menge": "120 m",
        "Projekt": f"Carport ({betrieb['carport']})",
        "Datum": f"{date.today():%d.%m.%Y}",
    }
    assert booked(session, betrieb["carport"]) == []

    response = decide(client, card["entwurf_id"])
    assert response.json()["status"] == "ausgefuehrt"
    assert response.json()["text"].startswith("Gebucht: 120 m Dachlatten")
    [booking] = booked(session, betrieb["carport"])
    assert booking.quantity == Decimal("120")


def test_rueckfragen_werden_mit_den_angebotenen_antworten_beantwortet(
    client, session, betrieb
) -> None:
    first = say(client, "2,5 m³ Konstruktionsvollholz verbaut")
    assert first["antwort"]["art"] == "rueckfrage"
    assert first["antwort"]["entwurf_id"] is None
    options = first["antwort"]["optionen"]
    assert options == ["Konstruktionsvollholz C24 60×120", "Konstruktionsvollholz C24 80×200"]

    second = say(client, options[1], first["gespraech_id"])
    assert second["gespraech_id"] == first["gespraech_id"]
    assert second["antwort"]["text"] == "Auf welches Projekt?"
    dach = next(o for o in second["antwort"]["optionen"] if o.startswith("Dachstuhl"))

    third = say(client, dach, first["gespraech_id"])
    assert third["antwort"]["art"] == "entwurf"
    decide(client, third["antwort"]["entwurf_id"])
    [booking] = booked(session, betrieb["dach"])
    assert booking.quantity == Decimal("2.5")
    assert booking.description == "Konstruktionsvollholz C24 80×200"


def test_offenes_projekt_kommt_aus_dem_kontext(client, betrieb) -> None:
    context = {"seite": "projects", "projekt_id": betrieb["dach"]}
    card = say(client, "gestern 40 m Dachlatten", kontext=context)["antwort"]
    rows = {row["feld"]: row["neu"] for row in card["aenderungen"]}
    assert rows["Projekt"].startswith("Dachstuhl")
    assert rows["Datum"] == f"{date.today() - timedelta(days=1):%d.%m.%Y}"


def test_falsche_einheit_wird_nachgefragt(client, betrieb) -> None:
    answer = say(client, "5 m² Dachlatten bei Berger")
    assert answer["antwort"]["text"] == (
        "Dachlatten 30×50 sortiert wird in m gebucht. Wie viele m?"
    )
    # „Berger“ aus dem ersten Satz gilt weiter: Nach der Menge ist alles bekannt.
    card = say(client, "80", answer["gespraech_id"])["antwort"]
    assert card["text"] == "80 m Dachlatten 30×50 sortiert auf „Carport“ buchen?"


def test_unpassende_antwort_fragt_noch_einmal_und_abbrechen_beendet(client, betrieb) -> None:
    first = say(client, "2 m³ Konstruktionsvollholz bei Berger")
    again = say(client, "weiß nicht", first["gespraech_id"])["antwort"]
    assert again["art"] == "rueckfrage"
    assert again["optionen"] == first["antwort"]["optionen"]
    assert say(client, "Abbrechen", first["gespraech_id"])["antwort"]["art"] == "info"


def test_neuer_satz_statt_antwort_beginnt_von_vorn(client, betrieb) -> None:
    first = say(client, "2 m³ Konstruktionsvollholz")
    card = say(client, "30 m Dachlatten bei Berger", first["gespraech_id"])["antwort"]
    assert card["text"] == "30 m Dachlatten 30×50 sortiert auf „Carport“ buchen?"


def test_unverstandener_satz_bekommt_ein_beispiel(client, betrieb) -> None:
    answer = say(client, "Wie wird das Wetter?")["antwort"]
    assert answer["art"] == "info"
    assert "zum Beispiel" in answer["text"]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("2,5 m³ Holz", ("2.5", "m³")),
        ("2.5 Kubikmeter Holz", ("2.5", "m³")),
        ("3 KVH C24 60×120", ("3", None)),
        ("60 x 120 Balken, 4 Stück", ("4", "Stk")),
        ("am 12.03.2026 Holz", None),
        ("0 m Latten", None),
        ("Holz", None),
    ],
)
def test_menge_im_satz(text: str, expected: tuple | None) -> None:
    found = placeholder._quantity(text)
    assert (found and (found["zahl"], found["einheit"])) == expected


# --- Karten -----------------------------------------------------------------------


def test_verwerfen_bucht_nichts(client, session, betrieb) -> None:
    card = say(client, "10 m Dachlatten bei Berger")["antwort"]
    assert decide(client, card["entwurf_id"], "verwerfen").json()["status"] == "verworfen"
    assert booked(session, betrieb["carport"]) == []


def test_karte_gilt_nur_einmal(client, session, betrieb) -> None:
    card = say(client, "10 m Dachlatten bei Berger")["antwort"]
    assert decide(client, card["entwurf_id"]).status_code == 200
    assert decide(client, card["entwurf_id"]).status_code == 409
    assert decide(client, card["entwurf_id"], "verwerfen").status_code == 409
    assert decide(client, 9999).status_code == 409
    assert len(booked(session, betrieb["carport"])) == 1


def test_normale_nachricht_laesst_sich_nicht_bestaetigen(client, betrieb) -> None:
    say(client, "Hallo zusammen")
    message = client.get("/api/agent").json()["nachrichten"][-1]
    assert decide(client, message["id"]).status_code == 409


def test_fehler_beim_buchen_laesst_die_karte_offen(
    client, session, betrieb, monkeypatch: pytest.MonkeyPatch
) -> None:
    card = say(client, "10 m Dachlatten bei Berger")["antwort"]

    def fail(*_args):
        raise ValueError("Kein Preis.")

    monkeypatch.setattr(materials, "book_material", fail)
    assert decide(client, card["entwurf_id"]).json() == {"status": "fehler", "text": "Kein Preis."}
    monkeypatch.undo()
    assert client.get("/api/agent").json()["nachrichten"][-1]["karte"] == "offen"
    assert decide(client, card["entwurf_id"]).json()["status"] == "ausgefuehrt"


def test_ohne_buchungsrecht_keine_karte_und_kein_bestaetigen(
    client, client_as: Callable[[str], TestClient], session, betrieb
) -> None:
    geselle = client_as("journeyman")
    card = say(geselle, "10 m Dachlatten bei Berger")["antwort"]
    path = "/api/accounts/roles/journeyman/permissions/bookings.create"
    assert client.put(path, json={"allowed": False}).status_code == 200
    assert decide(geselle, card["entwurf_id"]).status_code == 403
    assert say(geselle, "10 m Dachlatten bei Berger")["antwort"]["art"] == "info"
    assert booked(session, betrieb["carport"]) == []


# --- Gespräch je Konto ------------------------------------------------------------


def test_gespraech_gehoert_zum_konto_nicht_zum_geraet(client, client_as, betrieb) -> None:
    card = say(client, "10 m Dachlatten bei Berger")
    # Zweites Gerät: derselbe Mensch, neuer Browser.
    phone = TestClient(client.app, cookies=dict(client.cookies))
    state = phone.get("/api/agent").json()
    assert state["gespraech_id"] == card["gespraech_id"]
    assert [m["von_mir"] for m in state["nachrichten"]] == [True, False]
    assert state["nachrichten"][-1]["karte"] == "offen"

    # Ein anderes Konto sieht nichts davon und kommt auch mit der Nummer nicht heran.
    other = client_as("owner")
    assert other.get("/api/agent").json()["nachrichten"] == []
    foreign = {"modul": "A", "text": "Hallo", "gespraech_id": card["gespraech_id"]}
    assert other.post("/api/agent/message", json=foreign).status_code == 404
    assert decide(other, card["antwort"]["entwurf_id"]).status_code == 409


def test_ohne_gespraech_id_beginnt_ein_neues(client, betrieb) -> None:
    first = say(client, "Hallo zusammen")
    second = say(client, "Hallo nochmal")
    assert first["gespraech_id"] != second["gespraech_id"]
    state = client.get("/api/agent").json()
    assert [m["text"] for m in state["nachrichten"] if m["von_mir"]] == ["Hallo nochmal"]


# --- Eingaben ---------------------------------------------------------------------


def test_aufnahme_wird_text_und_kann_auch_direkt_geschickt_werden(client, betrieb) -> None:
    response = client.post("/api/agent/transcribe", json={"audio": AUDIO})
    assert response.status_code == 200
    assert response.json()["text"] == placeholder.SAMPLE_TEXT
    # Der Platzhalter erkennt nichts – das muss er dazusagen.
    assert "Beispielsatz" in response.json()["hinweis"]

    answer = client.post("/api/agent/message", json={"modul": "A", "audio": AUDIO}).json()
    assert answer["erkannter_text"] == placeholder.SAMPLE_TEXT


def test_leere_eingaben_werden_abgelehnt(client) -> None:
    assert client.post("/api/agent/message", json={"modul": "A"}).status_code == 400
    assert client.post("/api/agent/message", json={"modul": "A", "text": " "}).status_code == 400
    assert client.post("/api/agent/transcribe", json={"audio": ""}).status_code == 400


def test_modul_b_antwortet_mit_verstaendlicher_meldung(client) -> None:
    answer = client.post("/api/agent/message", json={"modul": "B", "text": "Carport"}).json()
    assert answer["antwort"]["art"] == "fehler"


def test_ohne_anmeldung_geht_nichts(anonymous_client: TestClient) -> None:
    assert anonymous_client.get("/api/agent").status_code == 401
    body = {"modul": "A", "text": "Hallo"}
    assert anonymous_client.post("/api/agent/message", json=body).status_code == 401


# --- Name und Protokoll -----------------------------------------------------------


def test_assistent_begruesst_mit_dem_neuen_namen(client, client_as) -> None:
    assert "Assistent" in client.get("/api/agent").json()["begruessung"]
    assert client.put("/api/agent/name", json={"name": "  Balthasar "}).json() == {
        "name": "Balthasar"
    }
    geselle = client_as("journeyman")
    assert "Balthasar" in geselle.get("/api/agent").json()["begruessung"]
    assert geselle.put("/api/agent/name", json={"name": "Max"}).status_code == 403
    assert client.put("/api/agent/name", json={"name": "  "}).status_code == 400
    assert client.put("/api/agent/name", json={"name": "x" * 31}).status_code == 400


def test_protokoll_nennt_die_bestaetigung_aber_nicht_das_gespraech(client, betrieb) -> None:
    card = say(client, "10 m Dachlatten bei Berger")["antwort"]
    client.post("/api/agent/transcribe", json={"audio": AUDIO})
    decide(client, card["entwurf_id"])
    events = [e for e in client.get("/api/audit").json() if e["area"] == "Spracheingabe und Chat"]
    assert [e["action"] for e in events] == ["Vorschlag des Assistenten bestätigen oder verwerfen"]
