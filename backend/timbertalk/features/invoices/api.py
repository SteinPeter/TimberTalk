"""HTTP-Schnittstelle S-15 für Rechnungsvorschau, PDF und E-Rechnung."""

# ruff: noqa: B008 – FastAPI dependency calls are intentional here.

from collections.abc import Callable

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlmodel import Session, select

from timbertalk.db import get_session
from timbertalk.features.accounts.deps import require
from timbertalk.features.accounts.models import Account
from timbertalk.features.invoices import service
from timbertalk.features.invoices.models import (
    CancelIn,
    ConfirmIn,
    Invoice,
    InvoiceAction,
    InvoiceCreate,
    InvoiceInfo,
)

router = APIRouter(prefix="/api/invoices", tags=["Rechnung als PDF"])


def _run(function: Callable, *args):
    try:
        return function(*args)
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except (ValueError, PermissionError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.get("", response_model=list[InvoiceInfo])
def list_invoices(
    project_id: int | None = None,
    _: Account = Depends(require("finance.view")),
    session: Session = Depends(get_session),
) -> list[InvoiceInfo]:
    statement = select(Invoice).order_by(Invoice.created_at.desc(), Invoice.id.desc())
    if project_id is not None:
        statement = statement.where(Invoice.project_id == project_id)
    return [service.info(session, invoice) for invoice in session.exec(statement)]


@router.post("/preview", response_model=InvoiceInfo, summary="Rechnungsvorschau berechnen")
def preview(
    data: InvoiceCreate,
    _: Account = Depends(require("finance.view")),
    session: Session = Depends(get_session),
) -> InvoiceInfo:
    return _run(service.preview, session, data)


@router.post("", status_code=201, response_model=InvoiceInfo, summary="Rechnungsentwurf anlegen")
def create(
    data: InvoiceCreate,
    _: Account = Depends(require("finance.edit")),
    session: Session = Depends(get_session),
) -> InvoiceInfo:
    return _run(service.create_draft, session, data)


@router.get("/{invoice_id}", response_model=InvoiceInfo)
def get(
    invoice_id: int,
    _: Account = Depends(require("finance.view")),
    session: Session = Depends(get_session),
) -> InvoiceInfo:
    return _run(lambda s, i: service.info(s, service.get_invoice(s, i)), session, invoice_id)


@router.put("/{invoice_id}", response_model=InvoiceInfo, summary="Rechnungsvorschau bearbeiten")
def update(
    invoice_id: int,
    data: InvoiceCreate,
    _: Account = Depends(require("finance.edit")),
    session: Session = Depends(get_session),
) -> InvoiceInfo:
    return _run(service.update_draft, session, invoice_id, data)


@router.post("/{invoice_id}/release", response_model=InvoiceAction, summary="rechnung_freigeben")
def release(
    invoice_id: int,
    data: ConfirmIn,
    _: Account = Depends(require("finance.edit")),
    session: Session = Depends(get_session),
) -> InvoiceAction:
    return _run(service.release, session, invoice_id, data)


@router.post("/{invoice_id}/cancel", response_model=InvoiceAction, summary="Rechnung stornieren")
def cancel(
    invoice_id: int,
    data: CancelIn,
    _: Account = Depends(require("finance.edit")),
    session: Session = Depends(get_session),
) -> InvoiceAction:
    return _run(service.cancel, session, invoice_id, data)


@router.get("/{invoice_id}/pdf", summary="Rechnung als PDF ausgeben")
def pdf(
    invoice_id: int,
    _: Account = Depends(require("finance.view")),
    session: Session = Depends(get_session),
) -> Response:
    content = _run(service.pdf, session, invoice_id)
    invoice = service.get_invoice(session, invoice_id)
    return Response(
        content=content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                f'attachment; filename="rechnung-{invoice.number or invoice_id}.pdf"'
            )
        },
    )


@router.get("/{invoice_id}/xrechnung", summary="XRechnung als XML ausgeben")
def xrechnung(
    invoice_id: int,
    _: Account = Depends(require("finance.view")),
    session: Session = Depends(get_session),
) -> Response:
    content = _run(service.xrechnung, session, invoice_id)
    invoice = service.get_invoice(session, invoice_id)
    return Response(
        content=content,
        media_type="application/xml",
        headers={
            "Content-Disposition": (
                f'attachment; filename="rechnung-{invoice.number or invoice_id}.xml"'
            )
        },
    )
