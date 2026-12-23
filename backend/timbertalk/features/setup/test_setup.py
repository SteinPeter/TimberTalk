# Tests für das Feature „Installation, Handy-Zugang und lokale KI“ (F16).
# Kein Test öffnet einen Port nach außen oder lädt etwas aus dem Internet: Das VPN-Programm fehlt
# hier absichtlich, und Ollama wird von einem kleinen Server auf diesem Rechner nachgespielt.

import hashlib
import io
import json
import shutil
import socket
import sqlite3
import subprocess
import sys
import tarfile
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel

from timbertalk import launcher, settings
from timbertalk.db import make_engine
from timbertalk.features.setup import hardware, ollama, processes, service, updates, vpn
from timbertalk.features.setup.models import VpnSettingsIn


@pytest.fixture(autouse=True)
def own_folders(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Jeder Test bekommt eigene Ordner, kein VPN-Programm und eine feste Netzwerkadresse."""
    monkeypatch.setattr(vpn, "VPN_DIR", tmp_path / "vpn")
    monkeypatch.setattr(vpn, "program", lambda: None)
    monkeypatch.setattr(vpn, "lan_address", lambda: "192.168.178.20")
    monkeypatch.setattr(ollama, "AI_DIR", tmp_path / "ki")
    monkeypatch.setattr(ollama, "ADDRESS", "127.0.0.1:9")  # dort antwortet niemand
    monkeypatch.setattr(ollama, "_job", ollama.Job())


def switch_on(session: Session, host: str = "zimmerei.dyndns.org", port: int = 51820):
    data = VpnSettingsIn(enabled=True, public_host=host, port=port)
    return service.save_vpn(session, data)


# --- Handy-Zugang ----------------------------------------------------------------------


def test_schluessel_passen_zu_wireguard() -> None:
    # Testwerte aus RFC 7748, Abschnitt 6.1 (dort als Hex-Zahlen).
    private = "77076d0a7318a57d3c16c17251b26645df4c2f87ebc0992ab177fba51db92c2a"
    public = "8520f0098930a754748b7ddcb43ef75a0dbf3a0d26381af4eba4a98eaa9b4e6a"
    assert vpn.public_key(vpn._text(bytes.fromhex(private))) == vpn._text(bytes.fromhex(public))


def test_handy_einrichten_und_entfernen(session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    texts = []
    monkeypatch.setattr(vpn, "qr_image", lambda text: texts.append(text) or "data:image/svg")
    switch_on(session)
    new = service.add_device(session, " Handy Max ")

    assert new.device.name == "Handy Max"
    assert [code.label for code in new.codes] == ["Unterwegs", "Im Betrieb"]
    outside, inside = texts
    assert "Endpoint = zimmerei.dyndns.org:51820" in outside
    assert "Endpoint = 192.168.178.20:51820" in inside
    # Nur Verbindungen zu TimberTalk gehen ins VPN, nicht das ganze Internet des Handys.
    assert "AllowedIPs = 10.86.13.1/32" in outside

    config = vpn.server_config(51820, service._devices(session))
    assert "Target = 127.0.0.1:8000" in config
    assert "AllowedIPs = 10.86.13.2/32" in config

    second = service.add_device(session, "Handy Tom")
    assert [d.address for d in service._devices(session)] == ["10.86.13.2", "10.86.13.3"]
    service.remove_device(session, new.device.id)
    assert [d.name for d in service.vpn_info(session).devices] == ["Handy Tom"]
    assert "10.86.13.2/32" not in vpn.server_config(51820, service._devices(session))
    service.remove_device(session, second.device.id)
    with pytest.raises(LookupError, match="gibt es nicht"):
        service.remove_device(session, second.device.id)


def test_privater_schluessel_des_handys_wird_nirgends_gespeichert(
    session: Session, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    key = vpn.new_private_key()
    monkeypatch.setattr(vpn, "new_private_key", lambda: key)
    vpn._write_secret(vpn.VPN_DIR / "server.key", "A" * 43 + "=")
    switch_on(session)
    service.add_device(session, "Handy Max")
    stored = service._devices(session)[0].model_dump_json()
    files = [file.read_text() for file in tmp_path.rglob("*") if file.is_file()]
    assert all(key not in text for text in [stored, *files])


@pytest.mark.skipif(sys.platform == "win32", reason="Windows schützt den Ordner, nicht die Datei")
def test_schluessel_des_servers_liest_nur_das_eigene_konto() -> None:
    assert vpn.server_key() == vpn.server_key()  # bleibt gleich
    assert (vpn.VPN_DIR / "server.key").stat().st_mode & 0o777 == 0o600


def test_ohne_adresse_gilt_der_code_nur_im_betrieb(session: Session) -> None:
    switch_on(session, host="")
    assert [c.label for c in service.add_device(session, "Handy Max").codes] == ["Im Betrieb"]


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("Zimmerei.DynDNS.org ", "zimmerei.dyndns.org"),
        ("abc123.myfritz.net", "abc123.myfritz.net"),
        ("203.0.113.7", "203.0.113.7"),
        ("[2001:db8::1]", "2001:db8::1"),
        ("", ""),
    ],
)
def test_adresse_des_betriebs(value: str, expected: str) -> None:
    assert vpn.check_host(value) == expected


@pytest.mark.parametrize(
    "value",
    [
        "http://zimmerei.de",
        "zimmerei.de:51820",
        "a.de\nPrivateKey = x",
        "192.168.1",
        "pc",
        "a b.de",
    ],
)
def test_falsche_adresse_wird_abgelehnt(session: Session, value: str) -> None:
    with pytest.raises(ValueError, match="ist keine Adresse"):
        switch_on(session, host=value)


def test_eingaben_werden_geprueft(session: Session) -> None:
    with pytest.raises(ValueError, match="zuerst den Handy-Zugang einschalten"):
        service.add_device(session, "Handy Max")
    with pytest.raises(ValueError, match="Port"):
        switch_on(session, port=80)
    switch_on(session)
    service.add_device(session, "Handy Max")
    with pytest.raises(ValueError, match="gibt es schon"):
        service.add_device(session, "handy max")
    with pytest.raises(ValueError, match="Namen angeben"):
        service.add_device(session, "  ")


def test_gleichzeitige_aenderungen_lassen_kein_entferntes_handy_hinein(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Der VPN-Server muss am Ende genau die Handys kennen, die in der Datenbank stehen."""
    engine = make_engine(f"sqlite:///{tmp_path / 'test.db'}")
    SQLModel.metadata.create_all(engine)
    known = []

    def slow_restart(_port: int, devices: list) -> None:
        addresses = {device.address for device in devices}
        time.sleep(0.02)
        known.append(addresses)

    monkeypatch.setattr(vpn, "restart", slow_restart)
    with Session(engine) as session:
        switch_on(session)
        old = [service.add_device(session, f"Alt {i}").device.id for i in range(4)]

    def change(function, argument) -> None:
        with Session(engine) as own_session:
            function(own_session, argument)

    jobs = [(service.remove_device, number) for number in old]
    jobs += [(service.add_device, f"Neu {i}") for i in range(4)]
    with ThreadPoolExecutor(len(jobs)) as pool:
        for result in [pool.submit(change, *job) for job in jobs]:
            result.result()
    with Session(engine) as session:
        stored = {device.address for device in service._devices(session)}
    assert len(stored) == 4 and known[-1] == stored
    engine.dispose()


def test_fehlendes_programm_wird_gemeldet(session: Session) -> None:
    info = switch_on(session)
    assert not info.available and not info.running
    assert "VPN-Programm fehlt" in info.problem


def test_api_nur_mit_recht(client_as) -> None:
    for role, status in (("admin", 200), ("owner", 200), ("office", 403), ("journeyman", 403)):
        assert client_as(role).get("/api/setup/vpn").status_code == status


def test_api_handy(client: TestClient) -> None:
    body = {"enabled": True, "public_host": "zimmerei.dyndns.org", "port": 51820}
    assert client.put("/api/setup/vpn", json=body).json()["enabled"] is True
    created = client.post("/api/setup/vpn/devices", json={"name": "Handy Max"})
    assert created.status_code == 201
    assert created.json()["codes"][0]["image"].startswith("data:image/svg+xml")
    url = f"/api/setup/vpn/devices/{created.json()['device']['id']}"
    assert client.delete(url).status_code == 204
    assert client.delete(url).status_code == 404
    assert client.put("/api/setup/vpn", json=body | {"public_host": "x y"}).status_code == 422
    # Der QR-Code steht nicht im Änderungsprotokoll.
    assert "svg" not in client.get("/api/audit").text


@pytest.mark.skipif(shutil.which("wireproxy") is None, reason="wireproxy fehlt (siehe Handbuch)")
def test_echter_tunnel_vom_handy_bis_timbertalk(
    session: Session, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Ein zweites wireproxy spielt das Handy, mit genau den Daten aus dem QR-Code."""
    texts = []
    monkeypatch.setattr(vpn, "program", lambda: shutil.which("wireproxy"))
    monkeypatch.setattr(vpn, "qr_image", lambda text: texts.append(text) or "data:")
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeOllama)  # antwortet an Stelle der App
    threading.Thread(target=server.serve_forever, daemon=True).start()
    app = settings.Settings(port=server.server_port)
    monkeypatch.setattr(vpn, "get_settings", lambda: app)
    udp, tcp = _free_port(socket.SOCK_DGRAM), _free_port(socket.SOCK_STREAM)

    def reachable(tries: int) -> bool:
        for _ in range(tries):
            try:
                url = f"http://127.0.0.1:{tcp}/api/tags"
                return urllib.request.urlopen(url, timeout=2).status == 200
            except OSError:
                time.sleep(0.2)
        return False

    phone = None
    try:
        switch_on(session, host="127.0.0.1", port=udp)
        new = service.add_device(session, "Handy Max")
        assert service.vpn_info(session).problem == ""
        config = tmp_path / "handy.conf"
        target = f"BindAddress = 127.0.0.1:{tcp}\nTarget = {vpn.SERVER_ADDRESS}:80"
        config.write_text(f"{texts[0]}\n[TCPClientTunnel]\n{target}\n")
        phone = processes.start_guarded(
            [shutil.which("wireproxy"), "-c", str(config)], tmp_path / "handy.log"
        )
        assert reachable(tries=20)
        service.remove_device(session, new.device.id)
        assert not reachable(tries=1)
    finally:
        vpn.stop()
        processes.stop(phone)
        server.shutdown()


def _free_port(kind: int) -> int:
    with socket.socket(socket.AF_INET, kind) as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


# --- Hilfsprogramme --------------------------------------------------------------------


def test_waechter_beendet_das_programm_wenn_timbertalk_endet(tmp_path: Path) -> None:
    """Der Wächter bekommt kein Zeichen außer dem Ende seiner Eingabe – wie bei einem Absturz."""
    script = "import pathlib, time\nwhile True: pathlib.Path('puls').touch(); time.sleep(0.05)"
    guard = subprocess.Popen(
        [*processes.own_command("--waechter", sys.executable, "-c", script)],
        stdin=subprocess.PIPE,
        cwd=tmp_path,
        env={**launcher.os.environ, "PYTHONPATH": str(settings.BACKEND_DIR)},
    )
    pulse = tmp_path / "puls"
    end = time.monotonic() + 15
    while not pulse.exists() and time.monotonic() < end:
        time.sleep(0.05)
    assert pulse.exists()
    guard.stdin.close()
    guard.wait(15)
    pulse.unlink()
    time.sleep(0.3)
    assert not pulse.exists()


def test_launcher_kennt_nur_seine_angaben(capsys: pytest.CaptureFixture) -> None:
    assert launcher.main(["--version"]) == 0
    assert capsys.readouterr().out.strip()
    assert launcher.main(["--quatsch"]) == 2


class FakeProgram:
    """Steht für ein laufendes TimberTalk, das schon beendet werden soll."""

    url, cad, stopped = "http://127.0.0.1:9", None, False

    def start(self) -> None:
        launcher.STOP_FILE.touch()  # `--beenden` kommt, bevor das Fenster da ist

    def wanted(self) -> bool:
        return not launcher.STOP_FILE.exists()

    def stop(self) -> None:
        type(self).stopped = True


@pytest.mark.parametrize("with_screen", [True, False])
def test_beenden_waehrend_des_starts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, with_screen: bool
) -> None:
    """Auch dann endet TimberTalk, mit Fenster und auf einem Rechner ohne Bildschirm."""
    root = launcher.new_window() if with_screen else None
    if with_screen and root is None:
        pytest.skip("kein Bildschirm")
    monkeypatch.setattr(launcher, "new_window", lambda: root)
    monkeypatch.setattr(launcher, "DATA_DIR", tmp_path)
    monkeypatch.setattr(launcher, "STOP_FILE", tmp_path / "beenden")
    monkeypatch.setattr(launcher, "Program", FakeProgram)
    monkeypatch.setattr(launcher, "answers", lambda _port: False)
    monkeypatch.setattr(launcher, "open_url", lambda _url: None)
    monkeypatch.setattr(launcher, "first_login", lambda: False)
    monkeypatch.setattr(launcher.signal, "signal", lambda *_: None)
    stuck = []
    if with_screen:
        root.after(5000, lambda: (stuck.append(True), root.quit()))
    assert launcher.run(window=True) == 0
    assert not stuck
    assert FakeProgram.stopped


def test_aufraeumen_laesst_die_daten_des_betriebs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(launcher, "DATA_DIR", tmp_path)
    monkeypatch.setattr(launcher, "answers", lambda *_: False)
    keep = ["timbertalk.db", "vpn/server.key", "sicherungen/a.db"]
    for name in [*keep, "ki/modelle/m", "protokoll.txt", "vpn/vpn.log"]:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("x")
    assert launcher.main(["--aufraeumen"]) == 0
    left = [str(f.relative_to(tmp_path).as_posix()) for f in tmp_path.rglob("*") if f.is_file()]
    assert sorted(left) == sorted(keep)


# --- Update ----------------------------------------------------------------------------


def test_vor_einem_update_wird_die_datenbank_kopiert(tmp_path: Path) -> None:
    assert updates.prepare(tmp_path, "1.0.0") is None  # neue Installation, noch keine Daten
    with closing(sqlite3.connect(tmp_path / "timbertalk.db")) as database:
        database.execute("PRAGMA journal_mode=WAL")
        database.execute("CREATE TABLE kunde (name TEXT)")
        database.execute("INSERT INTO kunde VALUES ('Berger')")
        database.commit()

        assert updates.prepare(tmp_path, "1.0.0") is None  # dieselbe Version
        copy = updates.prepare(tmp_path, "1.1.0")
        assert copy is not None and copy.name.startswith("timbertalk-1.0.0-")
        with closing(sqlite3.connect(copy)) as saved:
            assert saved.execute("SELECT name FROM kunde").fetchall() == [("Berger",)]
    assert updates.prepare(tmp_path, "1.1.0") is None


def test_nur_die_letzten_kopien_bleiben(tmp_path: Path) -> None:
    folder = tmp_path / "sicherungen"
    folder.mkdir()
    for year in range(2010, 2020):
        (folder / f"timbertalk-0.9.{year}-{year}0101-000000.db").touch()
    sqlite3.connect(tmp_path / "timbertalk.db").close()
    updates.prepare(tmp_path, "2.0.0")
    left = sorted(folder.iterdir(), key=updates._time)
    assert len(left) == updates.KEEP_COPIES
    assert left[-1].name.startswith("timbertalk-unbekannt-")
    assert left[0].name.startswith("timbertalk-0.9.2016")


# --- Hardware-Prüfung und lokale KI ------------------------------------------------------


@pytest.mark.parametrize(
    ("gpu_gb", "memory_gb", "unified", "mode"),
    [
        (0, 16, False, "abo"),  # Büro-PC
        (12, 64, False, "abo"),
        (23.9, 32, False, "lokal"),  # Karte mit 24 GB
        (0, 128, False, "abo"),  # viel Arbeitsspeicher ersetzt keine Grafikkarte
        (0, 16, True, "abo"),
        (0, 32, True, "lokal"),
    ],
)
def test_vorgeschlagener_ki_modus(gpu_gb, memory_gb, unified, mode) -> None:
    assert hardware.suggest(gpu_gb, memory_gb, unified) == mode


def test_grafikkarten_lesen(tmp_path: Path) -> None:
    output = "NVIDIA GeForce RTX 4090, 24564\nNVIDIA T400, 2048\nkaputt\n"
    assert hardware.parse_nvidia(output) == [
        ("NVIDIA GeForce RTX 4090", 24564 * 1024**2),
        ("NVIDIA T400", 2048 * 1024**2),
    ]
    file = tmp_path / "card0" / "device" / "mem_info_vram_total"
    file.parent.mkdir(parents=True)
    file.write_text("25753026560\n")
    assert hardware._linux_amd(tmp_path) == [("AMD-Grafikkarte", 25753026560)]


def test_nur_eine_pruefung_scheitert(monkeypatch: pytest.MonkeyPatch) -> None:
    """Eine Abfrage, die das System verweigert, darf die Seite nicht stören."""

    def forbidden() -> list:
        raise PermissionError

    assert hardware._safely(forbidden) == []


def test_hardware_pruefung_auf_diesem_rechner(tmp_path: Path) -> None:
    found = hardware.check(tmp_path / "gibt" / "es" / "nicht")
    assert found.memory_gb > 0 and found.disk_free_gb > 0


class FakeOllama(BaseHTTPRequestHandler):
    """Spielt Ollama und die Download-Seite nach."""

    models: list[str] = []
    archive = b""
    answers: list[dict] = []

    def log_message(self, *_) -> None:
        pass

    def _send(self, body: bytes) -> None:
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path == "/api/tags":
            self._send(json.dumps({"models": [{"name": n} for n in self.models]}).encode())
        else:
            self._send(self.archive)

    def do_POST(self) -> None:
        asked = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if not any("error" in answer for answer in self.answers):
            type(self).models = [asked["model"]]
        self._send(b"\n".join(json.dumps(answer).encode() for answer in self.answers))


@pytest.fixture
def fake_ollama(monkeypatch: pytest.MonkeyPatch):
    FakeOllama.models, FakeOllama.answers = [], [{"status": "success"}]
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeOllama)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    address = f"127.0.0.1:{server.server_port}"
    monkeypatch.setattr(ollama, "_RELEASE", f"http://{address}/")
    yield address
    server.shutdown()
    server.server_close()


def wait_for_job() -> None:
    ollama.job().thread.join(timeout=15)
    assert not ollama.job().active()


def test_vorhandenes_ollama_wird_benutzt(
    client: TestClient, fake_ollama: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ollama, "ADDRESS", fake_ollama)
    monkeypatch.setattr(ollama, "NEEDED_DISK_GB", 0)
    assert client.get("/api/setup/ai").json()["state"] == "fehlt"
    assert client.post("/api/setup/ai").status_code == 200
    wait_for_job()
    info = client.get("/api/setup/ai").json()
    assert (info["state"], info["problem"], info["own_program"]) == ("bereit", "", False)
    assert not ollama.AI_DIR.exists()  # am fremden Ollama wird nichts verändert


def test_fehler_von_ollama_wird_gezeigt(fake_ollama: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ollama, "ADDRESS", fake_ollama)
    FakeOllama.answers = [{"error": "model not found"}]
    ollama.install()
    wait_for_job()
    assert "model not found" in ollama.job().problem
    assert ollama.state() == "fehlt"


def _archive() -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as file:
        entry = tarfile.TarInfo("ollama")
        entry.size, entry.mode = 4, 0o755
        file.addfile(entry, io.BytesIO(b"echt"))
    return buffer.getvalue()


def test_programm_laden_pruefen_und_entfernen(
    fake_ollama: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    FakeOllama.archive = _archive()
    sha256 = hashlib.sha256(FakeOllama.archive).hexdigest()
    this = (sys.platform, ollama.platform.machine())
    monkeypatch.setitem(ollama.ARCHIVES, this, ("ollama.tgz", sha256))
    # Statt das nachgespielte Programm zu starten, antwortet ab dann der kleine Server.
    monkeypatch.setattr(
        ollama, "start_if_present", lambda: monkeypatch.setattr(ollama, "ADDRESS", fake_ollama)
    )
    ollama.install()
    wait_for_job()
    assert ollama.job().problem == ""
    assert ollama.own_program().read_bytes() == b"echt"
    assert ollama.state() == "bereit"
    ollama.remove()
    assert not ollama.AI_DIR.exists()


def test_beschaedigte_datei_wird_nicht_benutzt(
    fake_ollama: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    FakeOllama.archive = b"etwas anderes"
    this = (sys.platform, ollama.platform.machine())
    monkeypatch.setitem(ollama.ARCHIVES, this, ("ollama.tgz", "0" * 64))
    ollama.install()
    wait_for_job()
    assert "beschädigt" in ollama.job().problem
    assert ollama.own_program() is None and not (ollama.AI_DIR / "neu").exists()


def test_zu_wenig_platz(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ollama, "NEEDED_DISK_GB", 10**9)
    with pytest.raises(ValueError, match="Festplatte"):
        service.install_ai()
