"""Datenmodelle für Rechnungen und deren prüfbare Vorschau (S-15)."""

from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import Column, String
from sqlalchemy.types import TypeDecorator
from sqlmodel import Field, SQLModel


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


class DecimalText(TypeDecorator):
    impl = String
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return None if value is None else str(Decimal(value))

    def process_result_value(self, value, dialect):
        return None if value is None else Decimal(value)


def decimal_column(default: str = "0") -> Column:
    return Column(DecimalText, nullable=False, default=default)


STATUS_DRAFT = "draft"
STATUS_ISSUED = "issued"
STATUS_CANCELLED = "cancelled"
GROUP_LABOR = "Arbeit"
GROUP_MATERIAL = "Material"
GROUP_TRAVEL = "Fahrten"
GROUP_EQUIPMENT = "Geräte"


class Invoice(SQLModel, table=True):
    __tablename__ = "invoices_invoice"

    id: int | None = Field(default=None, primary_key=True)
    number: str | None = Field(default=None, index=True)
    project_id: int = Field(index=True)
    customer_id: int
    customer_name: str = ""
    customer_address: str = ""
    customer_type: str = "private"
    status: str = STATUS_DRAFT
    issue_date: date | None = None
    due_date: date | None = None
    payment_terms_days: int = 14
    discount_text: str = ""
    tax_number: str = ""
    vat_id: str = ""
    vat_rate: Decimal = Field(default=Decimal("19"), sa_column=decimal_column("19"))
    reverse_charge: bool = False
    advance_net: Decimal = Field(default=Decimal("0"), sa_column=decimal_column())
    advance_vat: Decimal = Field(default=Decimal("0"), sa_column=decimal_column())
    advance_gross: Decimal = Field(default=Decimal("0"), sa_column=decimal_column())
    labor_net: Decimal = Field(default=Decimal("0"), sa_column=decimal_column())
    material_net: Decimal = Field(default=Decimal("0"), sa_column=decimal_column())
    travel_net: Decimal = Field(default=Decimal("0"), sa_column=decimal_column())
    equipment_net: Decimal = Field(default=Decimal("0"), sa_column=decimal_column())
    total_net: Decimal = Field(default=Decimal("0"), sa_column=decimal_column())
    vat_amount: Decimal = Field(default=Decimal("0"), sa_column=decimal_column())
    total_gross: Decimal = Field(default=Decimal("0"), sa_column=decimal_column())
    seller_name: str = ""
    seller_address: str = ""
    bank_name: str = ""
    iban: str = ""
    bic: str = ""
    correction_for_id: int | None = None
    cancellation_reason: str = ""
    created_at: datetime = Field(default_factory=now_utc)
    issued_at: datetime | None = None
    cancelled_at: datetime | None = None


class InvoiceLine(SQLModel, table=True):
    __tablename__ = "invoices_line"

    id: int | None = Field(default=None, primary_key=True)
    invoice_id: int = Field(foreign_key="invoices_invoice.id", index=True)
    position: int = 0
    group_name: str
    description: str
    quantity: Decimal = Field(default=Decimal("1"), sa_column=decimal_column("1"))
    unit: str = "Stk"
    unit_price: Decimal = Field(default=Decimal("0"), sa_column=decimal_column())
    net_amount: Decimal = Field(default=Decimal("0"), sa_column=decimal_column())
    labor: bool = False
    source_kind: str = ""
    source_id: int | None = None
    hidden: bool = False
    summarized: bool = False


class InvoiceLineInfo(SQLModel):
    id: int
    position: int
    group_name: str
    description: str
    quantity: Decimal
    unit: str
    unit_price: Decimal
    net_amount: Decimal
    labor: bool
    hidden: bool
    summarized: bool
    source_id: int | None = None


class InvoiceInfo(SQLModel):
    id: int
    number: str | None
    project_id: int
    customer_id: int
    customer_name: str
    status: str
    issue_date: date | None
    due_date: date | None
    payment_terms_days: int
    discount_text: str
    reverse_charge: bool
    labor_net: Decimal
    material_net: Decimal
    travel_net: Decimal
    equipment_net: Decimal
    advance_net: Decimal
    total_net: Decimal
    vat_amount: Decimal
    total_gross: Decimal
    amount_due: Decimal
    lines: list[InvoiceLineInfo]


class InvoiceCreate(SQLModel):
    project_id: int
    issue_date: date | None = None
    payment_terms_days: int | None = None
    discount_text: str | None = None
    advance_net: Decimal = Decimal("0")
    advance_vat: Decimal | None = None
    reverse_charge: bool = False
    hidden_line_ids: list[int] = []
    summarize_groups: list[str] = []


class InvoicePreviewRequest(InvoiceCreate):
    pass


class ConfirmIn(SQLModel):
    confirm: bool = False


class CancelIn(SQLModel):
    reason: str
    confirm: bool = False


class InvoiceAction(SQLModel):
    status: str
    invoice_id: int
    correction_invoice_id: int | None = None
    message: str


class XRechnungInfo(SQLModel):
    invoice_id: int
    number: str
    media_type: str = "application/xml"
