# Prüft ein fertig installiertes TimberTalk (F16), in der CI und von Hand. Aufruf in backend/:
#
#   uv run python ../packaging/probelauf.py neu <programm>     nach der Installation
#   uv run python ../packaging/probelauf.py update <programm>  nach der Installation darüber
#   uv run python ../packaging/probelauf.py weg <programm>     nach der Deinstallation
#
# „neu“ startet ohne Fenster, „update“ mit Fenster (dafür braucht es einen Bildschirm).
# „neu“ setzt ein eigenes Passwort und legt einen Kunden und ein Handy an, „update“ und „weg“
# prüfen, dass sie noch da sind. Deshalb nur auf einem Rechner ohne echte Daten benutzen oder
# TIMBERTALK_DATA_DIR auf einen leeren Ordner setzen.

import http.cookiejar
import json
import os
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
from contextlib import closing
from pathlib import Path

from timbertalk.features.setup.vpn import lan_address
from timbertalk.settings import installed_data_dir

DATA = Path(os.environ.get("TIMBERTALK_DATA_DIR") or installed_data_dir())
APP, CAD = "http://127.0.0.1:8000", "http://127.0.0.1:8001"
VPN_PORT = 51820
# Nur für die Daten dieses Probelaufs, deshalb darf es hier stehen.
PASSWORD = "Probelauf-2026"  # gitleaks:allow
CUSTOMER = "Probe & Söhne"

browser = urllib.request.build_opener(
    urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
)


def check(what: str, ok: bool) -> None:
    print(f"{'ok    ' if ok else 'FEHLER'} {what}", flush=True)
    if not ok:
        raise SystemExit(1)


def call(method: str, url: str, data: dict | None = None):
    body = None if data is None else json.dumps(data).encode()
    request = urllib.request.Request(url, body, {"Content-Type": "application/json"}, method=method)
    with browser.open(request, timeout=10) as response:
        text = response.read().decode()
        return json.loads(text) if "json" in response.headers["Content-Type"] else text


def wait_for(url: str, seconds: int = 30) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        try:
            call("GET", url)
            return True
        except (OSError, ValueError):
            time.sleep(0.3)
    return False


def login(password: str) -> None:
    call("POST", f"{APP}/api/accounts/login", {"identifier": "admin", "password": password})


def is_open(host: str, port: int) -> bool:
    with socket.socket() as probe:
        probe.settimeout(2)
        return probe.connect_ex((host, port)) == 0


def check_new() -> None:
    check("die Seite kommt", "<title>TimberTalk" in call("GET", APP))
    check("das CAD-Modul läuft", wait_for(f"{CAD}/api/cad/health"))
    login("admin")
    data = {"old_password": "admin", "new_password": PASSWORD}
    call("POST", f"{APP}/api/accounts/me/password", data)
    check("keine Beispieldaten", call("GET", f"{APP}/api/customers") == [])
    data = {"customer_type": "business", "company_name": CUSTOMER}
    call("POST", f"{APP}/api/customers", data)

    data = {"enabled": True, "public_host": "zimmerei.example", "port": VPN_PORT}
    call("PUT", f"{APP}/api/setup/vpn", data)
    created = call("POST", f"{APP}/api/setup/vpn/devices", {"name": "Probe"})
    check("zwei QR-Codes für das Handy", len(created["codes"]) == 2)
    vpn = call("GET", f"{APP}/api/setup/vpn")
    check(f"der Handy-Zugang läuft {vpn['problem']}", vpn["running"])
    check("TimberTalk ist im Netz nicht offen", not is_open(lan_address(), 8000))
    check("das CAD-Modul ist im Netz nicht offen", not is_open(lan_address(), 8001))
    hardware = call("GET", f"{APP}/api/setup/ai")["hardware"]
    check(f"KI-Vorschlag „{hardware['suggestion']}“ ({hardware['gpu']})", hardware["memory_gb"] > 0)


def check_updated() -> None:
    login(PASSWORD)
    check("der Kunde ist noch da", CUSTOMER in str(call("GET", f"{APP}/api/customers")))
    vpn = call("GET", f"{APP}/api/setup/vpn")
    check("das Handy hat noch Zugang", vpn["running"] and vpn["devices"][0]["name"] == "Probe")
    copies = list((DATA / "sicherungen").glob("timbertalk-0.0.1-*.db"))
    check("vor dem Update entstand eine Kopie der Datenbank", len(copies) == 1)


def main() -> None:
    step, program = sys.argv[1], Path(sys.argv[2])
    if step == "weg":
        check("keine Programmdateien mehr", not program.exists() and not program.parent.exists())
        with closing(sqlite3.connect(DATA / "timbertalk.db")) as database:
            row = database.execute("SELECT company_name FROM customer").fetchone()
        check("die Daten des Betriebs sind noch da", row == (CUSTOMER,))
        return
    if step == "update":  # so tun, als stammten die Daten von einer älteren Version
        (DATA / "version.txt").write_text("0.0.1", "utf-8")
    else:
        check("noch keine Daten auf diesem Rechner", not (DATA / "timbertalk.db").exists())

    options = ["--ohne-fenster"] if step == "neu" else []
    running = subprocess.Popen([program, *options])
    try:
        check("TimberTalk startet", wait_for(f"{APP}/api/health"))
        check_new() if step == "neu" else check_updated()
        ended = subprocess.run([program, "--beenden"], timeout=60).returncode
        check("TimberTalk lässt sich beenden", ended == 0 and running.wait(30) == 0)
        if step == "update":
            log = (DATA / "protokoll.txt").read_text("utf-8")
            check("das Fenster war offen", "läuft ohne Fenster" not in log)
        time.sleep(1)
        left = [port for port in (8000, 8001) if is_open("127.0.0.1", port)]
        check(f"danach läuft nichts weiter {left or ''}", not left)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.bind(("", VPN_PORT))  # scheitert, solange das VPN den Port noch hält
        check("auch der Handy-Zugang ist zu", True)
    except (urllib.error.HTTPError, SystemExit):
        for log in ("protokoll.txt", "cad.log", "vpn/vpn.log"):
            if (DATA / log).exists():
                print(f"--- {log}\n{(DATA / log).read_text('utf-8', 'replace')[-3000:]}")
        raise
    finally:
        running.kill()


if __name__ == "__main__":
    main()
