"""Berechnung, Festschreibung, PDF und E-Rechnung für S-15."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from xml.etree import ElementTree as ET

from sqlmodel import Session, delete, select

from timbertalk.features.customers import service as customers_service
from timbertalk.features.invoices import calculation
from timbertalk.features.invoices.models import (
    GROUP_EQUIPMENT,
    GROUP_LABOR,
    GROUP_MATERIAL,
    GROUP_TRAVEL,
    STATUS_CANCELLED,
    STATUS_DRAFT,
    STATUS_ISSUED,
    CancelIn,
    ConfirmIn,
    Invoice,
    InvoiceAction,
    InvoiceCreate,
    InvoiceInfo,
    InvoiceLine,
    InvoiceLineInfo,
    now_utc,
)
from timbertalk.features.materials.models import Company
from timbertalk.features.projects import service as projects_service

CENT = Decimal("0.01")
ZERO = Decimal("0")


def money(value: Decimal | int | str) -> Decimal:
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def _check_project(session: Session, project_id: int):
    if not isinstance(project_id, int) or isinstance(project_id, bool) or project_id < 1:
        raise ValueError("Die Projektnummer muss eine positive Zahl sein.")
    project = projects_service.get_project(session, project_id)
    if project is None:
        raise LookupError(f"Projekt {project_id} gibt es nicht.")
    return project


def _customer(session: Session, project):
    customer = customers_service.get_customer(session, project.customer_id)
    if customer is None:
        return project.customer_name, "", "private", project.customer_id
    address = "\n".join(
        value
        for value in (
            getattr(customer, "street", ""),
            " ".join(
                value
                for value in (getattr(customer, "zip", ""), getattr(customer, "city", ""))
                if value
            ),
        )
        if value
    )
    return customer.name, address, getattr(customer, "customer_type", "private"), customer.id


def _source_lines(session: Session, project_id: int, company: Company) -> list[dict]:
    """Sammelt abrechenbare Positionen über F4- und F5-Servicefunktionen."""
    return calculation.source_lines(session, project_id, company)


def _apply_options(
    lines: list[dict], hidden_ids: list[int], summarize_groups: list[str]
) -> list[dict]:
    return calculation.apply_options(lines, hidden_ids, summarize_groups)


def _totals(
    lines: list[dict],
    vat_rate: Decimal,
    advance_net: Decimal,
    advance_vat: Decimal,
    reverse_charge: bool,
):
    grouped, net, vat, gross, due = calculation.totals(
        lines, vat_rate, advance_net, advance_vat, reverse_charge
    )
    return grouped, net, vat, gross, money(advance_net), money(advance_vat), due


def _company(session: Session) -> Company:
    return session.get(Company, 1) or Company()


def _line_info(line: InvoiceLine) -> InvoiceLineInfo:
    return InvoiceLineInfo(
        id=line.id,
        position=line.position,
        group_name=line.group_name,
        description=line.description,
        quantity=line.quantity,
        unit=line.unit,
        unit_price=line.unit_price,
        net_amount=line.net_amount,
        labor=line.labor,
        hidden=line.hidden,
        summarized=line.summarized,
        source_id=line.source_id,
    )


def info(session: Session, invoice: Invoice) -> InvoiceInfo:
    lines = list(
        session.exec(
            select(InvoiceLine)
            .where(InvoiceLine.invoice_id == invoice.id)
            .order_by(InvoiceLine.position)
        )
    )
    return InvoiceInfo(
        id=invoice.id,
        number=invoice.number,
        project_id=invoice.project_id,
        customer_id=invoice.customer_id,
        customer_name=invoice.customer_name,
        status=invoice.status,
        issue_date=invoice.issue_date,
        due_date=invoice.due_date,
        payment_terms_days=invoice.payment_terms_days,
        discount_text=invoice.discount_text,
        reverse_charge=invoice.reverse_charge,
        labor_net=invoice.labor_net,
        material_net=invoice.material_net,
        travel_net=invoice.travel_net,
        equipment_net=invoice.equipment_net,
        advance_net=invoice.advance_net,
        total_net=invoice.total_net,
        vat_amount=invoice.vat_amount,
        total_gross=invoice.total_gross,
        amount_due=money(invoice.total_gross - invoice.advance_gross),
        lines=[_line_info(line) for line in lines],
    )


def _prepare(session: Session, data: InvoiceCreate):
    project = _check_project(session, data.project_id)
    company = _company(session)
    issue_date = data.issue_date or date.today()
    payment_days = (
        data.payment_terms_days
        if data.payment_terms_days is not None
        else company.payment_terms_days
    )
    if not 0 <= payment_days <= 365:
        raise ValueError("Das Zahlungsziel muss zwischen 0 und 365 Tagen liegen.")
    if data.advance_net < 0 or (data.advance_vat is not None and data.advance_vat < 0):
        raise ValueError("Abschlagsbeträge dürfen nicht negativ sein.")
    base = _source_lines(session, data.project_id, company)
    lines = _apply_options(base, data.hidden_line_ids, data.summarize_groups)
    advance_net = money(data.advance_net)
    vat_rate = money(company.vat_rate)
    advance_vat = (
        ZERO
        if data.reverse_charge
        else money(
            data.advance_vat
            if data.advance_vat is not None
            else advance_net * vat_rate / Decimal(100)
        )
    )
    grouped, net, vat, gross, _, _, due_amount = _totals(
        lines, vat_rate, advance_net, advance_vat, data.reverse_charge
    )
    customer_name, address, customer_type, customer_id = _customer(session, project)
    return {
        "project": project,
        "company": company,
        "issue_date": issue_date,
        "due_date": issue_date + timedelta(days=payment_days),
        "payment_days": payment_days,
        "customer_name": customer_name,
        "customer_address": address,
        "customer_type": customer_type,
        "customer_id": customer_id,
        "lines": lines,
        "grouped": grouped,
        "net": net,
        "vat": vat,
        "gross": gross,
        "amount_due": due_amount,
        "advance_net": advance_net,
        "advance_vat": advance_vat,
        "advance_gross": money(advance_net + advance_vat),
        "reverse_charge": data.reverse_charge,
    }


def preview(session: Session, data: InvoiceCreate) -> InvoiceInfo:
    """Berechnet eine Vorschau ohne Datenbankeintrag."""
    prepared = _prepare(session, data)
    temp = Invoice(
        id=0,
        project_id=data.project_id,
        customer_id=prepared["customer_id"],
        customer_name=prepared["customer_name"],
        status=STATUS_DRAFT,
        issue_date=prepared["issue_date"],
        due_date=prepared["due_date"],
        payment_terms_days=prepared["payment_days"],
        discount_text=data.discount_text or prepared["company"].discount_text,
        reverse_charge=data.reverse_charge,
        advance_net=prepared["advance_net"],
        advance_vat=prepared["advance_vat"],
        advance_gross=prepared["advance_gross"],
        labor_net=prepared["grouped"][GROUP_LABOR],
        material_net=prepared["grouped"][GROUP_MATERIAL],
        travel_net=prepared["grouped"][GROUP_TRAVEL],
        equipment_net=prepared["grouped"][GROUP_EQUIPMENT],
        total_net=prepared["net"],
        vat_amount=prepared["vat"],
        total_gross=prepared["gross"],
    )
    return InvoiceInfo(
        **info(session, temp).model_dump(exclude={"lines"}),
        lines=[
            InvoiceLineInfo(
                id=i + 1,
                position=i + 1,
                group_name=line["group_name"],
                description=line["description"],
                quantity=line["quantity"],
                unit=line["unit"],
                unit_price=line["unit_price"],
                net_amount=line["net_amount"],
                labor=line["labor"],
                hidden=False,
                summarized=line.get("summarized", False),
                source_id=line.get("source_id"),
            )
            for i, line in enumerate(prepared["lines"])
        ],
    )


def create_draft(session: Session, data: InvoiceCreate) -> InvoiceInfo:
    prepared = _prepare(session, data)
    company = prepared["company"]
    invoice = Invoice(
        project_id=data.project_id,
        customer_id=prepared["customer_id"],
        customer_name=prepared["customer_name"],
        customer_address=prepared["customer_address"],
        customer_type=prepared["customer_type"],
        issue_date=prepared["issue_date"],
        due_date=prepared["due_date"],
        payment_terms_days=prepared["payment_days"],
        discount_text=data.discount_text or company.discount_text,
        tax_number=company.tax_number,
        vat_id=company.vat_id,
        vat_rate=company.vat_rate,
        reverse_charge=prepared["reverse_charge"],
        advance_net=prepared["advance_net"],
        advance_vat=prepared["advance_vat"],
        advance_gross=prepared["advance_gross"],
        labor_net=prepared["grouped"][GROUP_LABOR],
        material_net=prepared["grouped"][GROUP_MATERIAL],
        travel_net=prepared["grouped"][GROUP_TRAVEL],
        equipment_net=prepared["grouped"][GROUP_EQUIPMENT],
        total_net=prepared["net"],
        vat_amount=prepared["vat"],
        total_gross=prepared["gross"],
        seller_name=company.company_name,
        seller_address=company.address,
        bank_name=company.bank_name,
        iban=company.iban,
        bic=company.bic,
    )
    session.add(invoice)
    session.flush()
    for position, line in enumerate(prepared["lines"], 1):
        session.add(
            InvoiceLine(
                invoice_id=invoice.id,
                position=position,
                summarized=line.get("summarized", False),
                **{
                    key: line[key]
                    for key in (
                        "group_name",
                        "description",
                        "quantity",
                        "unit",
                        "unit_price",
                        "net_amount",
                        "labor",
                        "source_kind",
                        "source_id",
                    )
                },
            )
        )
    session.commit()
    session.refresh(invoice)
    return info(session, invoice)


def get_invoice(session: Session, invoice_id: int) -> Invoice:
    invoice = session.get(Invoice, invoice_id)
    if invoice is None:
        raise LookupError(f"Rechnung {invoice_id} gibt es nicht.")
    return invoice


def update_draft(session: Session, invoice_id: int, data: InvoiceCreate) -> InvoiceInfo:
    invoice = get_invoice(session, invoice_id)
    if invoice.status != STATUS_DRAFT:
        raise ValueError(
            "Eine festgeschriebene Rechnung darf nicht bearbeitet werden; bitte stornieren."
        )
    if invoice.project_id != data.project_id:
        raise ValueError("Der Projektbezug eines Entwurfs darf nicht geändert werden.")
    prepared = _prepare(session, data)
    for key, value in {
        "issue_date": prepared["issue_date"],
        "due_date": prepared["due_date"],
        "payment_terms_days": prepared["payment_days"],
        "discount_text": data.discount_text or prepared["company"].discount_text,
        "reverse_charge": data.reverse_charge,
        "advance_net": prepared["advance_net"],
        "advance_vat": prepared["advance_vat"],
        "advance_gross": prepared["advance_gross"],
        "labor_net": prepared["grouped"][GROUP_LABOR],
        "material_net": prepared["grouped"][GROUP_MATERIAL],
        "travel_net": prepared["grouped"][GROUP_TRAVEL],
        "equipment_net": prepared["grouped"][GROUP_EQUIPMENT],
        "total_net": prepared["net"],
        "vat_amount": prepared["vat"],
        "total_gross": prepared["gross"],
    }.items():
        setattr(invoice, key, value)
    session.exec(delete(InvoiceLine).where(InvoiceLine.invoice_id == invoice.id))
    session.flush()
    for position, line in enumerate(prepared["lines"], 1):
        session.add(
            InvoiceLine(
                invoice_id=invoice.id,
                position=position,
                summarized=line.get("summarized", False),
                **{
                    key: line[key]
                    for key in (
                        "group_name",
                        "description",
                        "quantity",
                        "unit",
                        "unit_price",
                        "net_amount",
                        "labor",
                        "source_kind",
                        "source_id",
                    )
                },
            )
        )
    session.add(invoice)
    session.commit()
    session.refresh(invoice)
    return info(session, invoice)


def _next_number(session: Session, issue_date: date) -> str:
    prefix = f"{issue_date.year}-"
    numbers = [
        int(item.number.split("-")[-1])
        for item in session.exec(select(Invoice).where(Invoice.number.startswith(prefix)))
        if item.number and item.number.split("-")[-1].isdigit()
    ]
    return f"{prefix}{max(numbers, default=0) + 1:06d}"


def release(session: Session, invoice_id: int, data: ConfirmIn) -> InvoiceAction:
    invoice = get_invoice(session, invoice_id)
    if not data.confirm:
        raise ValueError("Die Festschreibung braucht die ausdrückliche Bestätigung confirm=true.")
    if invoice.status != STATUS_DRAFT:
        raise ValueError("Diese Rechnung ist bereits festgeschrieben oder storniert.")
    invoice.number = _next_number(session, invoice.issue_date or date.today())
    invoice.status = STATUS_ISSUED
    invoice.issued_at = now_utc()
    session.add(invoice)
    session.commit()
    return InvoiceAction(
        status=STATUS_ISSUED,
        invoice_id=invoice.id,
        message=f"Rechnung {invoice.number} wurde festgeschrieben.",
    )


def cancel(session: Session, invoice_id: int, data: CancelIn) -> InvoiceAction:
    invoice = get_invoice(session, invoice_id)
    if not data.confirm:
        raise ValueError("Das Storno braucht die ausdrückliche Bestätigung confirm=true.")
    reason = data.reason.strip()
    if not reason:
        raise ValueError("Bitte einen Stornogrund angeben.")
    if invoice.status != STATUS_ISSUED:
        raise ValueError("Nur festgeschriebene Rechnungen können storniert werden.")
    invoice.status = STATUS_CANCELLED
    invoice.cancellation_reason = reason
    invoice.cancelled_at = now_utc()
    correction = Invoice.model_validate(invoice, from_attributes=True)
    correction.id = None
    correction.number = None
    correction.status = STATUS_DRAFT
    correction.correction_for_id = invoice.id
    correction.issued_at = None
    correction.cancelled_at = None
    correction.cancellation_reason = ""
    correction.labor_net = -invoice.labor_net
    correction.material_net = -invoice.material_net
    correction.travel_net = -invoice.travel_net
    correction.equipment_net = -invoice.equipment_net
    correction.advance_net = -invoice.advance_net
    correction.advance_vat = -invoice.advance_vat
    correction.advance_gross = -invoice.advance_gross
    correction.total_net = -invoice.total_net
    correction.vat_amount = -invoice.vat_amount
    correction.total_gross = -invoice.total_gross
    correction.created_at = now_utc()
    session.add(invoice)
    session.add(correction)
    session.flush()
    old_lines = list(session.exec(select(InvoiceLine).where(InvoiceLine.invoice_id == invoice.id)))
    for old in old_lines:
        session.add(
            InvoiceLine(
                invoice_id=correction.id,
                position=old.position,
                group_name=old.group_name,
                description=f"Korrektur: {old.description}",
                quantity=-old.quantity,
                unit=old.unit,
                unit_price=old.unit_price,
                net_amount=-old.net_amount,
                labor=old.labor,
                source_kind=old.source_kind,
                source_id=old.source_id,
            )
        )
    session.commit()
    return InvoiceAction(
        status=STATUS_CANCELLED,
        invoice_id=invoice.id,
        correction_invoice_id=correction.id,
        message="Rechnung storniert; Korrekturrechnung als Entwurf angelegt.",
    )


def _pdf_text(value: str) -> str:
    return value.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)").replace("\n", " ")


def pdf(session: Session, invoice_id: int) -> bytes:
    invoice = get_invoice(session, invoice_id)
    if invoice.status == STATUS_DRAFT:
        raise ValueError("Ein PDF kann erst nach der Festschreibung ausgegeben werden.")
    lines = list(
        session.exec(
            select(InvoiceLine)
            .where(InvoiceLine.invoice_id == invoice.id)
            .order_by(InvoiceLine.position)
        )
    )
    tax_reference = invoice.vat_id or invoice.tax_number or "nicht hinterlegt"
    text = [
        "RECHNUNG",
        invoice.seller_name,
        invoice.seller_address,
        f"Steuernummer/USt-IdNr.: {tax_reference}",
        f"Rechnungsnummer: {invoice.number}",
        f"Rechnungsdatum: {invoice.issue_date:%d.%m.%Y}",
        f"Projekt: {invoice.project_id}",
        f"Kunde: {invoice.customer_name}",
        invoice.customer_address,
        "",
        "Positionen:",
    ]
    for line in lines:
        text.append(
            f"{line.group_name}: {line.description} | "
            f"{line.quantity} {line.unit} x {line.unit_price:.2f} EUR = "
            f"{line.net_amount:.2f} EUR"
        )
    for group, amount in (
        (GROUP_LABOR, invoice.labor_net),
        (GROUP_MATERIAL, invoice.material_net),
        (GROUP_TRAVEL, invoice.travel_net),
        (GROUP_EQUIPMENT, invoice.equipment_net),
    ):
        if amount:
            text.append(f"Zwischensumme {group}: {amount:.2f} EUR")
    text += [
        "",
        f"Arbeitslohn (§ 35a EStG): {invoice.labor_net:.2f} EUR",
        f"Netto: {invoice.total_net:.2f} EUR",
    ]
    if invoice.reverse_charge:
        text.append(
            "Steuerschuldnerschaft des Leistungsempfängers (§ 13b UStG). "
            "Keine Umsatzsteuer ausgewiesen."
        )
    else:
        text.append(f"Umsatzsteuer {invoice.vat_rate:.2f}%: {invoice.vat_amount:.2f} EUR")
    text += [
        f"Brutto: {invoice.total_gross:.2f} EUR",
        f"Abschlag: {invoice.advance_gross:.2f} EUR",
        f"Zahlbetrag: {invoice.total_gross - invoice.advance_gross:.2f} EUR",
        f"Zahlungsziel: {invoice.payment_terms_days} Tage (bis {invoice.due_date:%d.%m.%Y})",
        invoice.discount_text,
        f"Bank: {invoice.bank_name} IBAN: {invoice.iban} BIC: {invoice.bic}",
    ]
    if invoice.customer_type == "private":
        text.append(
            "Bitte bewahren Sie diese Rechnung für die gesetzliche Aufbewahrungspflicht auf."
        )
    streams = (
        "BT /F1 10 Tf 50 780 Td " + " T* ".join(f"({_pdf_text(line)}) Tj" for line in text) + " ET"
    )
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>"
        ),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        (
            f"<< /Length {len(streams.encode('latin-1', 'replace'))} >>\n"
            f"stream\n{streams}\nendstream"
        ).encode("latin-1", "replace"),
    ]
    output = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for index, obj in enumerate(objects, 1):
        offsets.append(len(output))
        output.extend(f"{index} 0 obj\n".encode())
        output.extend(obj if isinstance(obj, bytes) else obj.encode())
        output.extend(b"\nendobj\n")
    xref = len(output)
    output.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    output.extend("".join(f"{offset:010d} 00000 n \n" for offset in offsets[1:]).encode())
    output.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode()
    )
    return bytes(output)


def xrechnung(session: Session, invoice_id: int) -> bytes:
    invoice = get_invoice(session, invoice_id)
    if invoice.status == STATUS_DRAFT or not invoice.number:
        raise ValueError("Eine E-Rechnung kann erst nach der Festschreibung ausgegeben werden.")
    lines = list(
        session.exec(
            select(InvoiceLine)
            .where(InvoiceLine.invoice_id == invoice.id)
            .order_by(InvoiceLine.position)
        )
    )
    if not lines:
        lines = [
            InvoiceLine(
                position=1,
                description="Leistung gemäß Projekt",
                quantity=Decimal("1"),
                unit="Stk",
                unit_price=invoice.total_net,
                net_amount=invoice.total_net,
            )
        ]
    ns = {
        "cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
        "cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
    }
    ET.register_namespace("", "urn:oasis:names:specification:ubl:schema:xsd:Invoice-2")
    ET.register_namespace("cbc", ns["cbc"])
    ET.register_namespace("cac", ns["cac"])
    root = ET.Element("{urn:oasis:names:specification:ubl:schema:xsd:Invoice-2}Invoice")

    def add(parent, name, value, attrs=None):
        node = ET.SubElement(parent, f"{{{ns['cbc']}}}{name}", attrs or {})
        node.text = str(value)
        return node

    def aggregate(parent, name):
        return ET.SubElement(parent, f"{{{ns['cac']}}}{name}")

    def address(parent, value: str):
        postal = aggregate(parent, "PostalAddress")
        parts = [part for part in value.splitlines() if part.strip()]
        add(postal, "StreetName", parts[0] if parts else "")
        if len(parts) > 1:
            zip_city = parts[1].split(" ", 1)
            if zip_city[0].isdigit():
                add(postal, "PostalZone", zip_city[0])
                add(postal, "CityName", zip_city[1] if len(zip_city) > 1 else "")
            else:
                add(postal, "CityName", parts[1])
        add(aggregate(postal, "Country"), "IdentificationCode", "DE")

    add(root, "UBLVersionID", "2.1")
    add(
        root,
        "CustomizationID",
        "urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0",
    )
    add(root, "ProfileID", "urn:fdc:peppol.eu:2017:poacc:billing:01:1.0")
    add(root, "ID", invoice.number)
    add(root, "IssueDate", invoice.issue_date.isoformat())
    add(root, "DueDate", invoice.due_date.isoformat())
    add(root, "InvoiceTypeCode", "380")
    add(root, "DocumentCurrencyCode", "EUR")

    supplier = aggregate(root, "AccountingSupplierParty")
    party = aggregate(supplier, "Party")
    add(aggregate(party, "PartyName"), "Name", invoice.seller_name or "TimberTalk")
    address(party, invoice.seller_address)
    tax_scheme = aggregate(party, "PartyTaxScheme")
    add(tax_scheme, "CompanyID", invoice.vat_id or invoice.tax_number or "NOTPROVIDED")
    add(aggregate(tax_scheme, "TaxScheme"), "ID", "VAT")

    customer = aggregate(root, "AccountingCustomerParty")
    cparty = aggregate(customer, "Party")
    add(aggregate(cparty, "PartyName"), "Name", invoice.customer_name)
    address(cparty, invoice.customer_address)

    payment = aggregate(root, "PaymentMeans")
    add(payment, "PaymentMeansCode", "58")
    account = aggregate(payment, "PayeeFinancialAccount")
    add(account, "ID", invoice.iban or "NOTPROVIDED")
    add(aggregate(account, "FinancialInstitutionBranch"), "ID", invoice.bic or "NOTPROVIDED")
    terms = aggregate(root, "PaymentTerms")
    add(
        terms,
        "Note",
        invoice.discount_text or f"Zahlbar innerhalb von {invoice.payment_terms_days} Tagen",
    )

    for index, line in enumerate(lines, 1):
        item = aggregate(root, "InvoiceLine")
        add(item, "ID", index)
        unit_codes = {"h": "HUR", "km": "KMT", "stk": "C62", "pauschal": "C62"}
        add(
            item,
            "InvoicedQuantity",
            line.quantity,
            {"unitCode": unit_codes.get(line.unit.lower(), "C62")},
        )
        add(item, "LineExtensionAmount", f"{line.net_amount:.2f}", {"currencyID": "EUR"})
        detail = aggregate(item, "Item")
        add(detail, "Name", line.description)
        category = aggregate(detail, "ClassifiedTaxCategory")
        add(category, "ID", "AE" if invoice.reverse_charge else "S")
        add(category, "Percent", "0" if invoice.reverse_charge else invoice.vat_rate)
        add(aggregate(category, "TaxScheme"), "ID", "VAT")
        price = aggregate(item, "Price")
        add(price, "PriceAmount", f"{line.unit_price:.2f}", {"currencyID": "EUR"})

    tax = aggregate(root, "TaxTotal")
    add(tax, "TaxAmount", f"{invoice.vat_amount:.2f}", {"currencyID": "EUR"})
    subtotal = aggregate(tax, "TaxSubtotal")
    add(subtotal, "TaxableAmount", f"{invoice.total_net:.2f}", {"currencyID": "EUR"})
    add(subtotal, "TaxAmount", f"{invoice.vat_amount:.2f}", {"currencyID": "EUR"})
    category = aggregate(subtotal, "TaxCategory")
    add(category, "ID", "AE" if invoice.reverse_charge else "S")
    add(category, "Percent", "0" if invoice.reverse_charge else invoice.vat_rate)
    if invoice.reverse_charge:
        add(
            category,
            "TaxExemptionReason",
            "Steuerschuldnerschaft des Leistungsempfängers nach § 13b UStG",
        )
    add(aggregate(category, "TaxScheme"), "ID", "VAT")

    totals = aggregate(root, "LegalMonetaryTotal")
    add(totals, "LineExtensionAmount", f"{invoice.total_net:.2f}", {"currencyID": "EUR"})
    add(totals, "TaxExclusiveAmount", f"{invoice.total_net:.2f}", {"currencyID": "EUR"})
    add(totals, "TaxInclusiveAmount", f"{invoice.total_gross:.2f}", {"currencyID": "EUR"})
    add(totals, "PrepaidAmount", f"{invoice.advance_gross:.2f}", {"currencyID": "EUR"})
    add(
        totals,
        "PayableAmount",
        f"{invoice.total_gross - invoice.advance_gross:.2f}",
        {"currencyID": "EUR"},
    )
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)
