# Die Endpunkte des Features „Kunden“ unter /api/customers.
# Ein Endpunkt nimmt die Anfrage an, ruft eine Funktion aus service.py auf und gibt das Ergebnis
# zurück – sonst nichts. Die Sitzung kommt aus Depends(get_session).
# Das Objekt `router` muss bleiben: load_features() hängt es an die App.
#
# Fachliche Fehler (CustomerError) werden hier nur in HTTP-Statuscodes übersetzt:
# nicht_gefunden → 404, ungueltig → 422, nicht_archiviert und
# hat_projekte → 409. Die Antwort trägt die deutsche
# Meldung als Text in "detail" – so zeigt shared/api.js sie im Reiter an.
# Falsche Kundenart oder zu lange Texte weist FastAPI selbst mit 422 ab.
#
# Anmeldung: main.py hängt require_login an diesen Router, ohne Anmeldung kommt 401 (F10).
# Sehen darf jede angemeldete Person (Projekte brauchen den Kundennamen). Rechte (Steckbrief, D11):
# customers.manage zum Anlegen, Ändern, Archivieren und Wiederherstellen, customers.export für die
# CSV-Datei, customers.delete zum endgültigen Löschen. Ohne Recht kommt 403. Notizen und archivierte
# Kunden sieht nur, wer customers.manage hat.
# Jeder ändernde Endpunkt hat summary="…": sein Name im Änderungsprotokoll (F11).
#
# ruff meldet B008 bei `Depends(...)` im Parameter; CLAUDE.md schreibt genau das vor
# (so auch in den Branches von F3 und F5). Deshalb gilt die Ausnahme nur für diese Datei.
# ruff: noqa: B008

from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlmodel import Session

from timbertalk.db import get_session
from timbertalk.features.accounts.deps import can, require
from timbertalk.features.accounts.models import Account
from timbertalk.features.customers import service
from timbertalk.features.customers.models import CustomerInput, CustomerRead, CustomerUpdate

router = APIRouter(prefix="/api/customers", tags=["Kunden"])

# Fehlercode aus service.py → HTTP-Statuscode.
ERROR_STATUS = {
    "nicht_gefunden": status.HTTP_404_NOT_FOUND,
    "ungueltig": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "nicht_archiviert": status.HTTP_409_CONFLICT,
    "hat_projekte": status.HTTP_409_CONFLICT,
}


def _run(function: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    """Ruft eine Service-Funktion auf und macht aus CustomerError eine HTTP-Antwort.

    Die Antwort enthält {"detail": "<deutsche Meldung>"}.
    """
    try:
        return function(*args, **kwargs)
    except service.CustomerError as error:
        raise HTTPException(
            status_code=ERROR_STATUS.get(error.code, status.HTTP_400_BAD_REQUEST),
            detail=str(error),
        ) from error


@router.get("", response_model=list[CustomerRead])
def list_customers(
    q: str | None = None,
    include_archived: bool = False,
    session: Session = Depends(get_session),
    sees_all: bool = Depends(can("customers.manage")),
):
    """Kunden alphabetisch; q sucht in Name, PLZ, Ort, Telefon und E-Mail."""
    return service.read_customers(session, sees_all, query=q, include_archived=include_archived)


# Steht vor /{customer_id}, damit „export.csv“ nicht als Kundennummer gelesen wird.
@router.get("/export.csv")
def export_customers(
    include_archived: bool = False,
    session: Session = Depends(get_session),
    _: Account = Depends(require("customers.export")),
    sees_all: bool = Depends(can("customers.manage")),
):
    """Die Kundenliste als CSV-Datei zum Herunterladen (vorläufiges Format, S-11 offen)."""
    return Response(
        content=service.export_customers_csv(
            session, include_archived=include_archived, sees_all=sees_all
        ),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="kunden.csv"'},
    )


@router.get("/{customer_id}", response_model=CustomerRead)
def get_customer(
    customer_id: int,
    session: Session = Depends(get_session),
    sees_all: bool = Depends(can("customers.manage")),
):
    """Ein Kunde nach Nummer, mit customers.manage auch archiviert und mit Notiz."""
    return _run(service.read_customer, session, customer_id, sees_all)


@router.post(
    "", response_model=CustomerRead, status_code=status.HTTP_201_CREATED, summary="Kunde anlegen"
)
def create_customer(
    data: CustomerInput,
    session: Session = Depends(get_session),
    _: Account = Depends(require("customers.manage")),
):
    """Legt einen Kunden an."""
    return _run(service.create_customer, session, data)


@router.patch("/{customer_id}", response_model=CustomerRead, summary="Kunde bearbeiten")
def update_customer(
    customer_id: int,
    changes: CustomerUpdate,
    session: Session = Depends(get_session),
    _: Account = Depends(require("customers.manage")),
):
    """Ändert die mitgeschickten Felder eines Kunden."""
    return _run(service.update_customer, session, customer_id, changes)


@router.post("/{customer_id}/archive", response_model=CustomerRead, summary="Kunde archivieren")
def archive_customer(
    customer_id: int,
    session: Session = Depends(get_session),
    _: Account = Depends(require("customers.manage")),
):
    """Archiviert einen Kunden."""
    return _run(service.archive_customer, session, customer_id)


@router.post(
    "/{customer_id}/restore", response_model=CustomerRead, summary="Kunde wiederherstellen"
)
def restore_customer(
    customer_id: int,
    session: Session = Depends(get_session),
    _: Account = Depends(require("customers.manage")),
):
    """Holt einen archivierten Kunden zurück."""
    return _run(service.restore_customer, session, customer_id)


@router.delete("/{customer_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Kunde löschen")
def delete_customer(
    customer_id: int,
    session: Session = Depends(get_session),
    _: Account = Depends(require("customers.delete")),
) -> None:
    """Löscht einen Kunden endgültig – nur archivierte ohne Projekte (Steckbrief D3)."""
    _run(service.delete_customer, session, customer_id)
