from datetime import UTC, date, datetime
from decimal import Decimal
from xml.etree import ElementTree as ET

import pytest
from sqlmodel import Session

from timbertalk.features.customers import service as customers
from timbertalk.features.customers.models import CustomerInput
from timbertalk.features.hours.models import HoursBooking
from timbertalk.features.invoices import service, tools
from timbertalk.features.invoices.models import CancelIn, ConfirmIn, InvoiceCreate
from timbertalk.features.materials import service as materials
from timbertalk.features.materials.models import Booking, Company, HourlyRate
from timbertalk.features.projects import service as projects


def _seed(session: Session) -> int:
    customer = customers.create_customer(
        session,
        CustomerInput(
            customer_type="business",
            company_name="Bauunternehmen Berger",
            street="Hauptstr. 1",
            zip="14467",
            city="Potsdam",
        ),
    )
    project = projects.create_project(
        session,
        customer_id=customer.id,
        name="Carport",
        baustelle="Potsdam",
        status="geplant",
        start_date=date(2026, 12, 1),
        duration_days=4,
        today=date(2026, 12, 1),
    )
    session.add_all(
        [
            Company(
                id=1,
                company_name="Zimmerei TimberTalk",
                address="Werkstr. 2\nBerlin",
                tax_number="12/345/67890",
                bank_name="Berliner Bank",
                iban="DE123",
                bic="BANKDEFF",
            ),
            HourlyRate(name="Geselle", rate=Decimal("50")),
            HoursBooking(
                account_id=1,
                work_date=date(2026, 12, 2),
                hours=Decimal("2"),
                project_id=project.id,
                title="Aufbau",
                created_at=datetime.now(UTC),
            ),
            Booking(
                project_id=project.id,
                kind="material",
                booking_date=date(2026, 12, 2),
                status="confirmed",
                quantity=Decimal("2"),
                unit="Stk",
                unit_price=Decimal("10"),
            ),
            Booking(
                project_id=project.id,
                kind="travel",
                booking_date=date(2026, 12, 2),
                status="confirmed",
                quantity=Decimal("10"),
                unit="km",
                unit_price=Decimal("1.50"),
            ),
            Booking(
                project_id=project.id,
                kind="material",
                booking_date=date(2026, 12, 2),
                status="draft",
                quantity=Decimal("100"),
                unit="Stk",
                unit_price=Decimal("99"),
            ),
        ]
    )
    session.commit()
    return project.id


def test_vorschau_stimmt_mit_projektkosten_und_nur_bestaetigten_buchungen(session: Session) -> None:
    project_id = _seed(session)
    preview = service.preview(session, InvoiceCreate(project_id=project_id))
    costs = materials.project_costs(session, project_id)
    assert costs.total_net == Decimal("135.00")
    assert preview.total_net == costs.total_net
    assert preview.labor_net == Decimal("100.00")
    assert preview.material_net == Decimal("20.00")
    assert preview.travel_net == Decimal("15.00")
    assert preview.total_gross == Decimal("160.65")


def test_festschreiben_nummer_pdf_xrechnung_und_storno(session: Session) -> None:
    project_id = _seed(session)
    draft = service.create_draft(
        session, InvoiceCreate(project_id=project_id, advance_net=Decimal("10"))
    )
    with pytest.raises(ValueError, match="ausdrückliche"):
        service.release(session, draft.id, ConfirmIn())
    released = service.release(session, draft.id, ConfirmIn(confirm=True))
    assert released.status == "issued"
    invoice = service.get_invoice(session, draft.id)
    assert invoice.number == "2026-000001"
    assert b"%PDF-1.4" in service.pdf(session, invoice.id)
    root = ET.fromstring(service.xrechnung(session, invoice.id))
    assert root.find("{*}ID").text == invoice.number
    action = service.cancel(session, invoice.id, CancelIn(reason="Korrektur", confirm=True))
    assert action.correction_invoice_id is not None
    assert service.get_invoice(session, invoice.id).status == "cancelled"


def test_werkzeuge_sind_registriert() -> None:
    expected = {
        "rechnung_vorschau",
        "rechnung_entwurf_anlegen",
        "rechnung_freigeben",
        "rechnung_stornieren",
        "rechnung_e_rechnung",
    }
    assert expected <= set(tools.TOOLS)
    for tool in tools.list_tools():
        assert tool.schema_ein["type"] == "object"
        assert tool.beispiel


def test_jedes_rechnungswerkzeug_wird_mit_seinem_beispiel_ausgefuehrt(session: Session) -> None:
    project_id = _seed(session)

    preview_args = tools.TOOLS["rechnung_vorschau"].beispiel | {"projekt_id": project_id}
    assert tools.call_tool(session, "rechnung_vorschau", preview_args)["status"] == "ok"

    draft_args = tools.TOOLS["rechnung_entwurf_anlegen"].beispiel | {"projekt_id": project_id}
    draft = tools.call_tool(session, "rechnung_entwurf_anlegen", draft_args)
    assert draft["status"] == "ok"
    invoice_id = draft["invoice_id"]

    release_args = tools.TOOLS["rechnung_freigeben"].beispiel | {"rechnung_id": invoice_id}
    assert tools.call_tool(session, "rechnung_freigeben", release_args)["status"] == "issued"

    xml_args = tools.TOOLS["rechnung_e_rechnung"].beispiel | {"rechnung_id": invoice_id}
    xml = tools.call_tool(session, "rechnung_e_rechnung", xml_args)
    assert xml["status"] == "ok"
    assert "<" in xml["xml"]

    second = service.create_draft(session, InvoiceCreate(project_id=project_id))
    cancel_args = tools.TOOLS["rechnung_stornieren"].beispiel | {"rechnung_id": second.id}
    tools.call_tool(session, "rechnung_freigeben", {"rechnung_id": second.id, "bestaetigt": True})
    cancelled = tools.call_tool(session, "rechnung_stornieren", cancel_args)
    assert cancelled["status"] == "cancelled"
