# Tests für den Beispielbetrieb (timbertalk/demo.py): Er legt alles an, was man zum Ausprobieren
# braucht, und ein zweiter Aufruf ändert nichts.

from datetime import date, timedelta

import pytest
from sqlmodel import Session

from timbertalk import demo
from timbertalk.features.accounts import service as accounts
from timbertalk.features.customers import service as customers
from timbertalk.features.hours import service as hours
from timbertalk.features.materials import service as materials
from timbertalk.features.planning import service as planning
from timbertalk.features.projects import service as projects


@pytest.mark.parametrize(
    "today",
    [date(2026, 11, 26), date(2026, 11, 30), date(2027, 1, 1)],  # Do, Montag, Neujahr (Freitag)
    ids=["donnerstag", "montag", "neujahr"],
)
def test_beispielbetrieb_hat_alles_zum_ausprobieren(session: Session, today: date) -> None:
    assert demo.seed(session, today)

    roles = {a.role for a in accounts.list_accounts(session)}
    assert roles == {"admin", "owner", "master", "office", "journeyman", "apprentice"}
    assert materials.get_company(session).company_name.startswith("Zimmerei")
    assert len(materials.list_materials(session, on_date=today)) == len(demo.MATERIALS)
    assert all(m.preis is not None for m in materials.list_materials(session, on_date=today))
    assert len(materials.list_hourly_rates(session)) == len(demo.HOURLY_RATES)
    assert len(planning.vehicles_with_rate(session)) == 2

    monday = today - timedelta(days=today.weekday())
    chef = next(a for a in accounts.list_accounts(session) if a.role == "owner")
    week = planning.list_entries(session, monday, monday + timedelta(days=6), chef.id, True)
    assert len(week) >= 5
    pending = [r for r in planning.list_requests(session, chef.id, True) if r.status == "pending"]
    assert len(pending) == 1  # steht beim Chef auf dem Dashboard
    by_name = {p.name: p for p in projects.list_projects(session)}
    assert set(by_name) == {"Carport", "Dachsanierung", "Dachgaube"}
    assert by_name["Carport"].customer_name == "Familie Berger"
    # Die Projektnummern richten sich nach dem Tag, an dem der Beispielbetrieb entsteht.
    first = today.year * 10_000 + 1
    assert sorted(p.id for p in by_name.values()) == [first, first + 1, first + 2]
    assert materials.project_costs(session, by_name["Carport"].id).total_net > 0
    booked = hours.list_hours(
        session, monday - timedelta(days=7), monday + timedelta(days=6), chef.id, True
    )
    assert booked

    # Demo-Modus an, automatisch als Chef.
    assert accounts.demo_settings(session).enabled
    assert accounts.demo_settings(session).account_id == chef.id


def test_zweiter_aufruf_aendert_nichts(session: Session) -> None:
    assert demo.seed(session, date(2026, 11, 26))
    count = len(accounts.list_accounts(session))
    assert not demo.seed(session, date(2026, 11, 26))
    assert len(accounts.list_accounts(session)) == count
    assert len(materials.list_materials(session)) == len(demo.MATERIALS)


def test_bestehende_datenbank_mit_admin_bekommt_den_beispielbetrieb_dazu(session: Session) -> None:
    accounts.ensure_initial_admin(session)  # wie eine schon benutzte Datenbank
    assert demo.seed(session, date(2026, 11, 26))
    admins = [a for a in accounts.list_accounts(session) if a.role == "admin"]
    assert len(admins) == 1  # der vorhandene Admin bleibt, kein zweiter


def test_beispielbetrieb_neben_vorhandenen_projekten(session: Session) -> None:
    """`python -m timbertalk.demo` läuft auch, wenn Kundennummer 1 schon vergeben ist."""
    if hasattr(customers, "create_customer"):
        from timbertalk.features.customers.models import CustomerInput

        customer = customers.create_customer(session, CustomerInput(last_name="Müller"))
        own = projects.create_project(session, customer_id=customer.id, name="Eigenes")
    else:
        own = projects.create_project(
            session, customer_id=1, name="Eigenes", customer_name="Müller"
        )

    assert demo.seed(session, date(2026, 11, 30)) is True
    by_name = {p.name: p for p in projects.list_projects(session)}
    assert by_name["Eigenes"] == own
    assert by_name["Carport"].customer_name == "Familie Berger"
    assert by_name["Carport"].customer_id != own.customer_id
