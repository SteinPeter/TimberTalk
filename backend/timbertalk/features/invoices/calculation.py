"""Abrechnungsberechnung für S-15.

Die Quelle der Daten bleibt in den jeweiligen Features: Stunden werden über F4,
Material- und Fahrtbuchungen über F5 gelesen. Dieses Modul formt daraus die
abrechenbaren Positionen und berechnet alle Beträge kaufmännisch auf Cent.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from sqlmodel import Session

from timbertalk.features.hours import service as hours_service
from timbertalk.features.materials import service as materials_service
from timbertalk.features.materials.models import KIND_MATERIAL, Company
from timbertalk.features.invoices.models import (
    GROUP_EQUIPMENT,
    GROUP_LABOR,
    GROUP_MATERIAL,
    GROUP_TRAVEL,
)

CENT = Decimal("0.01")
ZERO = Decimal("0")


def money(value: Decimal | int | str) -> Decimal:
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def source_lines(session: Session, project_id: int, company: Company) -> list[dict]:
    """Sammelt Stunden, bestätigte Material- und Fahrtbuchungen als Positionen."""
    lines: list[dict] = []
    total_minutes = hours_service.project_minutes(session, project_id)
    if total_minutes:
        quantity = Decimal(total_minutes) / Decimal(60)
        rates = materials_service.list_hourly_rates(session)
        rate = money(rates[0].rate) if rates else ZERO
        lines.append(
            {
                "group_name": GROUP_LABOR,
                "description": "Arbeitszeit am Projekt",
                "quantity": quantity,
                "unit": "h",
                "unit_price": rate,
                "net_amount": money(quantity * rate),
                "labor": True,
                "source_kind": "hours",
                "source_id": None,
            }
        )

    markup = Decimal(1) + company.material_markup_percent / Decimal(100)
    for booking in materials_service.list_confirmed_bookings(session, project_id):
        unit_price = (
            money(booking.unit_price * markup)
            if booking.kind == KIND_MATERIAL
            else money(booking.unit_price)
        )
        group = GROUP_MATERIAL if booking.kind == KIND_MATERIAL else GROUP_TRAVEL
        description = "Material" if booking.kind == KIND_MATERIAL else "Fahrt"
        lines.append(
            {
                "group_name": group,
                "description": f"{description} vom {booking.booking_date:%d.%m.%Y}",
                "quantity": booking.quantity,
                "unit": booking.unit,
                "unit_price": unit_price,
                "net_amount": money(booking.quantity * unit_price),
                "labor": False,
                "source_kind": booking.kind,
                "source_id": booking.id,
            }
        )
    return lines


def apply_options(
    lines: list[dict], hidden_ids: list[int], summarize_groups: list[str]
) -> list[dict]:
    """Blendet Positionen aus oder fasst komplette Gruppen zusammen."""
    hidden = set(hidden_ids)
    filtered = [line for line in lines if line.get("source_id") not in hidden]
    groups = set(summarize_groups)
    result: list[dict] = []
    for group in (GROUP_LABOR, GROUP_MATERIAL, GROUP_TRAVEL, GROUP_EQUIPMENT):
        selected = [line for line in filtered if line["group_name"] == group]
        if not selected:
            continue
        if group in groups:
            amount = money(sum((line["net_amount"] for line in selected), ZERO))
            quantity = sum((line["quantity"] for line in selected), ZERO)
            result.append(
                {
                    "group_name": group,
                    "description": f"{group} (zusammengefasst)",
                    "quantity": quantity,
                    "unit": "Pauschal",
                    "unit_price": amount,
                    "net_amount": amount,
                    "labor": group == GROUP_LABOR,
                    "source_kind": "summary",
                    "source_id": None,
                    "summarized": True,
                }
            )
        else:
            result.extend(selected)
    return result


def totals(
    lines: list[dict],
    vat_rate: Decimal,
    advance_net: Decimal,
    advance_vat: Decimal,
    reverse_charge: bool,
) -> tuple[dict[str, Decimal], Decimal, Decimal, Decimal, Decimal]:
    grouped = {
        group: money(
            sum((line["net_amount"] for line in lines if line["group_name"] == group), ZERO)
        )
        for group in (GROUP_LABOR, GROUP_MATERIAL, GROUP_TRAVEL, GROUP_EQUIPMENT)
    }
    net = money(sum(grouped.values(), ZERO))
    vat = ZERO if reverse_charge else money(net * vat_rate / Decimal(100))
    gross = money(net + vat)
    due = money(gross - advance_net - advance_vat)
    return grouped, net, vat, gross, due
