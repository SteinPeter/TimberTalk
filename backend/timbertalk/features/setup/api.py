# Die Endpunkte des Features „Installation, Handy-Zugang und lokale KI“ (F16) unter /api/setup.
# Ein Endpunkt nimmt die Anfrage an, ruft eine Funktion aus service.py auf und gibt das Ergebnis
# zurück – sonst nichts. Alle verlangen das Recht „setup.manage“ (Voreinstellung: Admin, Chef).
# `summary` an den ändernden Endpunkten ist der Name im Änderungsprotokoll (F11).
# Das Objekt `router` muss bleiben: load_features() hängt es an die App.
# ruff: noqa: B008 – FastAPI erwartet Depends(...) als Standardwert, siehe materials/api.py.

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session

from timbertalk.db import get_session
from timbertalk.features.accounts.deps import require
from timbertalk.features.setup import service
from timbertalk.features.setup.models import (
    AiInfo,
    DeviceIn,
    NewDevice,
    VpnInfo,
    VpnSettingsIn,
)

router = APIRouter(
    prefix="/api/setup",
    tags=["Installation, Handy-Zugang und lokale KI"],
    dependencies=[Depends(require("setup.manage"))],
)


def _run(function, *args):
    """Ruft eine Service-Funktion auf und übersetzt ihre Fehler in HTTP-Antworten."""
    try:
        return function(*args)
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.get("/vpn")
def vpn_info(session: Session = Depends(get_session)) -> VpnInfo:
    return service.vpn_info(session)


@router.put("/vpn", summary="Handy-Zugang einstellen")
def save_vpn(data: VpnSettingsIn, session: Session = Depends(get_session)) -> VpnInfo:
    return _run(service.save_vpn, session, data)


@router.post("/vpn/devices", status_code=201, summary="Handy einrichten")
def add_device(data: DeviceIn, session: Session = Depends(get_session)) -> NewDevice:
    return _run(service.add_device, session, data.name)


@router.delete("/vpn/devices/{device_id}", status_code=204, summary="Handy entfernen")
def remove_device(device_id: int, session: Session = Depends(get_session)) -> None:
    _run(service.remove_device, session, device_id)


@router.get("/ai")
def ai_info() -> AiInfo:
    return service.ai_info()


@router.post("/ai", summary="Lokale KI laden")
def install_ai() -> AiInfo:
    return _run(service.install_ai)


@router.post("/ai/cancel", summary="Laden der lokalen KI abbrechen")
def cancel_ai() -> AiInfo:
    return service.cancel_ai()


@router.delete("/ai", summary="Lokale KI entfernen")
def remove_ai() -> AiInfo:
    return service.remove_ai()
