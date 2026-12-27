# Die Endpunkte des Features „Spracheingabe und Chat“ (F17) unter /api/agent.
# Ein Endpunkt nimmt die Anfrage an, ruft eine Funktion aus service.py auf und gibt das Ergebnis
# zurück – sonst nichts. Meldet der Service einen Fehler, wird daraus eine Antwort mit Text.
# /message und /confirm sind die Schnittstelle S-17. /transcribe und der Stand (GET) ergänzen sie
# für die Oberfläche: Text vor dem Absenden prüfen, Gespräch auf jedem Gerät weiterführen.
#
# Rechte (F10): Chatten darf jedes angemeldete Konto, jedes sieht nur sein eigenes Gespräch. Was
# eine Karte bucht, prüft der Service. Den Namen ändert, wer Firmendaten ändern darf.
# /message und /transcribe stehen nicht im Änderungsprotokoll (audit/middleware.py): Sie ändern
# nichts am Betrieb, und Gespräche gehen andere nichts an. /confirm steht darin.

# ruff: noqa: B008 – FastAPI erwartet Depends(...) als Standardwert, siehe materials/api.py.

from collections.abc import Callable

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session

from timbertalk.db import get_session
from timbertalk.features.accounts.deps import current_account, require
from timbertalk.features.accounts.models import Account
from timbertalk.features.agent import service
from timbertalk.features.agent.models import (
    AgentName,
    AgentState,
    ConfirmIn,
    ConfirmOut,
    MessageIn,
    MessageOut,
    TranscribeIn,
    TranscribeOut,
)

router = APIRouter(prefix="/api/agent", tags=["Spracheingabe und Chat"])


def _run(function: Callable, *args):
    """Ruft eine Service-Funktion auf und macht aus ihren Fehlern eine Antwort mit Text."""
    try:
        return function(*args)
    except service.CardClosedError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except PermissionError as error:
        raise HTTPException(status_code=403, detail=str(error)) from error
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.get("")
def get_state(
    account: Account = Depends(current_account), session: Session = Depends(get_session)
) -> AgentState:
    return service.get_state(session, account)


@router.post("/transcribe", summary="Aufnahme in Text umwandeln")
def transcribe(data: TranscribeIn) -> TranscribeOut:
    return _run(service.transcribe, data.audio)


@router.post("/message", summary="Nachricht an den Assistenten")
def send_message(
    data: MessageIn,
    account: Account = Depends(current_account),
    session: Session = Depends(get_session),
) -> MessageOut:
    return _run(
        service.send_message,
        session,
        account,
        data.modul,
        data.text,
        data.audio,
        data.kontext,
        data.gespraech_id,
    )


@router.post("/confirm", summary="Vorschlag des Assistenten bestätigen oder verwerfen")
def confirm(
    data: ConfirmIn,
    account: Account = Depends(current_account),
    session: Session = Depends(get_session),
) -> ConfirmOut:
    confirmed = data.aktion == "bestaetigen"
    return _run(
        service.decide_card, session, account, data.entwurf_id, confirmed, data.gespraech_id
    )


@router.put("/name", summary="Name des Assistenten ändern")
def save_name(
    data: AgentName,
    _: Account = Depends(require("finance.edit")),
    session: Session = Depends(get_session),
) -> AgentName:
    return AgentName(name=_run(service.save_name, session, data.name))
