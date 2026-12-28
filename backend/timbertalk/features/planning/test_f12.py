from datetime import date

from sqlmodel import Session

from timbertalk.features.accounts import service as accounts
from timbertalk.features.customers import service as customers
from timbertalk.features.customers.models import CustomerInput
from timbertalk.features.planning import service
from timbertalk.features.planning.models import EntryIn, ProjectScheduleIn
from timbertalk.features.projects import service as projects


def _project(session: Session):
    customer = customers.create_customer(
        session, CustomerInput(customer_type="business", company_name="Berger")
    )
    return projects.create_project(
        session,
        customer_id=customer.id,
        name="Carport",
        baustelle="Potsdam",
        start_date=date(2026, 12, 1),
        duration_days=4,
        today=date(2026, 12, 1),
    )


def test_neues_projekt_erscheint_im_gantt_und_laesst_sich_verschieben(session: Session) -> None:
    project = _project(session)
    item = service.gantt(session)[0]
    assert item.project_id == project.id
    assert item.end_date == date(2026, 12, 4)
    changed = service.move_project(
        session,
        project.id,
        ProjectScheduleIn(start_date=date(2026, 12, 3), duration_days=6, version=item.version),
    )
    assert changed.start_date == date(2026, 12, 3)
    assert changed.end_date == date(2026, 12, 8)


def test_tagesuebersicht_und_doppelbelegung(session: Session) -> None:
    project = _project(session)
    person = accounts.create_account(session, "max", "Max Berger", "journeyman")[0]
    service.create_entry(
        session,
        EntryIn(
            title="Aufmaß",
            kind="appointment",
            start_date=date(2026, 12, 2),
            project_id=project.id,
            people=[person.id],
        ),
        None,
    )
    second = service.create_entry(
        session,
        EntryIn(title="Baustelle", kind="job", start_date=date(2026, 12, 2), people=[person.id]),
        None,
    )
    assert second.warnings
    overview = service.today_overview(session, person.id, True, date(2026, 12, 2))
    assert len(overview.entries) == 2
