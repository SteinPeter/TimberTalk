# Baut das Installationsprogramm für das Betriebssystem, auf dem es läuft (F16):
# Windows → .exe (Inno Setup), macOS → .dmg, Linux → .deb. Aufruf im Ordner backend/:
#
#   uv run --group installer python ../packaging/build.py
#
# Schritte: Code von Modul A und B zusammenstellen, VPN-Programm bauen, alles mit PyInstaller zu
# einem Programm mit eigenem Python packen, daraus die Installationsdatei machen.
# Gebraucht werden git, Go und je nach System Inno Setup (Windows) oder dpkg-deb (Linux).

import ast
import compileall
import os
import platform
import plistlib
import py_compile
import shutil
import struct
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGING = ROOT / "packaging"
BUILD = Path(os.environ.get("TIMBERTALK_BUILD_DIR", ROOT / "build"))
STAGE = BUILD / "stage"
DIST = BUILD / "dist"
OUTPUT = BUILD / "installer"

# Festgelegte Stände. Ein neuerer wird bewusst übernommen: hier ändern und neu testen.
CAD_REPOSITORY = "https://github.com/SteinPeter/TimberTalk_CAD.git"
CAD_COMMIT = "0bf588dabc92dda02f524d7540803ec83435445c"
WIREPROXY = "github.com/windtf/wireproxy"
WIREPROXY_VERSION = "v1.1.3"

WINDOWS, MACOS = sys.platform == "win32", sys.platform == "darwin"
VERSION = tomllib.loads((ROOT / "backend" / "pyproject.toml").read_text("utf-8"))["project"][
    "version"
]


def run(*command, **options) -> str:
    """Führt einen Befehl aus, zeigt ihn an und bricht bei einem Fehler ab."""
    print(">", *command, flush=True)
    options.setdefault("check", True)
    return subprocess.run([str(part) for part in command], text=True, **options).stdout or ""


# --- Code zusammenstellen --------------------------------------------------------------


def copy_package(source: Path, target: Path) -> None:
    """Kopiert ein Python-Paket ohne Tests und übersetzt es vor."""
    ignore = shutil.ignore_patterns("__pycache__", "test_*.py", "conftest.py", "tests")
    shutil.copytree(source, target, ignore=ignore)
    # „unchecked“: Python vergleicht beim Start keine Zeitstempel, die ein Installer verändert.
    mode = py_compile.PycInvalidationMode.UNCHECKED_HASH
    if not compileall.compile_dir(target, quiet=1, invalidation_mode=mode):
        raise SystemExit(f"{source} lässt sich nicht übersetzen.")


def stage_code() -> None:
    """Legt backend/, frontend/ und cad/ so nebeneinander wie im Repository."""
    copy_package(ROOT / "backend" / "timbertalk", STAGE / "backend" / "timbertalk")
    shutil.copytree(ROOT / "frontend", STAGE / "frontend")

    checkout = BUILD / "cad-quelle"
    if not checkout.exists():
        run("git", "clone", "--quiet", "--no-checkout", CAD_REPOSITORY, checkout)
    run("git", "-C", checkout, "checkout", "--quiet", CAD_COMMIT)
    copy_package(
        checkout / "backend" / "timbertalk_cad", STAGE / "cad" / "backend" / "timbertalk_cad"
    )
    shutil.copytree(checkout / "frontend", STAGE / "cad" / "frontend")


def used_modules() -> list[str]:
    """Alle Module, die der Code importiert. PyInstaller sieht sie nicht selbst, weil der Code
    als Datei beiliegt."""
    found = set()
    for file in STAGE.rglob("*.py"):
        for node in ast.walk(ast.parse(file.read_text("utf-8"))):
            if isinstance(node, ast.Import):
                found |= {alias.name for alias in node.names}
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                found.add(node.module)
    own = ("timbertalk", "timbertalk_cad", "FreeCAD", "Import", "Part")
    return sorted(name for name in found if name.split(".")[0] not in own)


def build_wireproxy() -> None:
    """Baut das VPN-Programm aus dem Quelltext. Go prüft ihn gegen sein öffentliches Verzeichnis."""
    target = STAGE / "bin"
    target.mkdir()
    env = {**os.environ, "GOBIN": str(target), "CGO_ENABLED": "0"}
    module = f"{WIREPROXY}/cmd/wireproxy@{WIREPROXY_VERSION}"
    run("go", "install", "-trimpath", "-ldflags", "-s -w", module, env=env)
    cache = Path(run("go", "env", "GOMODCACHE", stdout=subprocess.PIPE).strip())
    licenses = STAGE / "lizenzen"
    licenses.mkdir()
    shutil.copyfile(
        cache / f"{WIREPROXY}@{WIREPROXY_VERSION}" / "LICENSE", licenses / "wireproxy.txt"
    )


# --- Symbol ------------------------------------------------------------------------------


def make_icon() -> Path:
    """Macht aus icon.png (1024 Pixel) und icon-256.png das Symbol im Format des Systems.

    Beide Formate sind nur eine Hülle um PNG-Bilder, deshalb braucht es keine Bildbibliothek.
    """
    large = (PACKAGING / "icon.png").read_bytes()
    small = (PACKAGING / "icon-256.png").read_bytes()
    if MACOS:
        parts = [(b"ic08", small), (b"ic10", large)]
        body = b"".join(name + struct.pack(">I", len(data) + 8) + data for name, data in parts)
        icon, content = BUILD / "timbertalk.icns", b"icns" + struct.pack(">I", len(body) + 8) + body
    else:
        header = struct.pack("<HHH", 0, 1, 1)
        entry = struct.pack("<BBBBHHII", 0, 0, 0, 0, 1, 32, len(small), 22)
        icon, content = BUILD / "timbertalk.ico", header + entry + small
    icon.write_bytes(content)
    return icon


# --- Programm bauen ----------------------------------------------------------------------


def build_program() -> Path:
    """Packt alles mit PyInstaller in einen Ordner mit eigenem Python."""
    separator = os.pathsep
    command = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed"]
    command += ["--name", "TimberTalk", "--icon", make_icon()]
    command += ["--distpath", DIST, "--workpath", BUILD / "work", "--specpath", BUILD]
    command += ["--copy-metadata", "timbertalk"]
    for folder in ("backend", "frontend", "cad", "lizenzen"):
        command += ["--add-data", f"{STAGE / folder}{separator}{folder}"]
    for file in (STAGE / "bin").iterdir():
        command += ["--add-binary", f"{file}{separator}bin"]
    for module in used_modules():
        command += ["--hidden-import", module]
    # Gehört nur zur Entwicklung oder zieht unnötig viel mit.
    for module in ("pytest", "PyInstaller", "setuptools"):
        command += ["--exclude-module", module]
    if MACOS:
        command += ["--osx-bundle-identifier", "de.timbertalk.app"]
    run(*command, PACKAGING / "start.py")
    return DIST / ("TimberTalk.app" if MACOS else "TimberTalk")


# --- Installationsdatei je System ---------------------------------------------------------


def windows_installer(program: Path) -> Path:
    candidates = [shutil.which("iscc")]
    for variable in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        base = Path(os.environ.get(variable, "C:/"))
        candidates += sorted(
            base.glob("**/Inno Setup */ISCC.exe")
            if variable == "LOCALAPPDATA"
            else base.glob("Inno Setup */ISCC.exe")
        )
    compiler = next((path for path in candidates if path), None)
    if compiler is None:
        raise SystemExit("Inno Setup fehlt: https://jrsoftware.org/isinfo.php")
    run(
        compiler,
        "/Qp",
        f"/DVersion={VERSION}",
        f"/DProgram={program}",
        f"/DIcon={BUILD / 'timbertalk.ico'}",
        f"/O{OUTPUT}",
        PACKAGING / "windows.iss",
    )
    return OUTPUT / f"TimberTalk-{VERSION}-Setup.exe"


def macos_installer(program: Path) -> Path:
    plist = program / "Contents" / "Info.plist"
    info = plistlib.loads(plist.read_bytes())
    info |= {"CFBundleShortVersionString": VERSION, "CFBundleVersion": VERSION}
    plist.write_bytes(plistlib.dumps(info))
    # Die Änderung macht die Unterschrift ungültig. „-“ ist eine Unterschrift ohne Entwicklerkonto;
    # macOS fragt deshalb beim ersten Öffnen nach.
    run("codesign", "--force", "--deep", "--sign", "-", program)

    folder = BUILD / "dmg"
    shutil.copytree(program, folder / program.name, symlinks=True)
    (folder / "Programme").symlink_to("/Applications")
    script = folder / "TimberTalk deinstallieren.command"
    shutil.copyfile(PACKAGING / "macos-deinstallieren.command", script)
    script.chmod(0o755)
    target = OUTPUT / f"TimberTalk-{VERSION}-{platform.machine()}.dmg"
    options = ("-quiet", "-ov", "-volname", "TimberTalk")
    run("hdiutil", "create", *options, "-srcfolder", folder, target)
    return target


def linux_installer(program: Path) -> Path:
    root = BUILD / "deb"
    shutil.copytree(program, root / "opt" / "timbertalk", symlinks=True)
    (root / "usr" / "bin").mkdir(parents=True)
    (root / "usr" / "bin" / "timbertalk").symlink_to("/opt/timbertalk/TimberTalk")
    icons = root / "usr" / "share" / "icons" / "hicolor" / "256x256" / "apps"
    icons.mkdir(parents=True)
    shutil.copyfile(PACKAGING / "icon-256.png", icons / "timbertalk.png")
    menu = root / "usr" / "share" / "applications"
    menu.mkdir(parents=True)
    shutil.copyfile(PACKAGING / "linux" / "timbertalk.desktop", menu / "timbertalk.desktop")

    control = root / "DEBIAN"
    control.mkdir()
    size = sum(f.lstat().st_size for f in root.rglob("*") if not f.is_dir()) // 1024
    arch = run("dpkg", "--print-architecture", stdout=subprocess.PIPE).strip()
    text = (PACKAGING / "linux" / "control").read_text("utf-8")
    values = {"{version}": VERSION, "{arch}": arch, "{size}": str(size)}
    for name, value in values.items():
        text = text.replace(name, value)
    (control / "control").write_text(text, "utf-8")
    shutil.copyfile(PACKAGING / "linux" / "prerm", control / "prerm")
    (control / "prerm").chmod(0o755)
    target = OUTPUT / f"timbertalk_{VERSION}_{arch}.deb"
    run("dpkg-deb", "--root-owner-group", "--build", root, target)
    return target


def check_python() -> None:
    """Dem Python mancher Linux-Systeme fehlt tkinter; das Programm hätte dann kein Fenster."""
    try:
        import tkinter  # noqa: F401
    except ImportError:
        raise SystemExit(
            "Dieses Python hat kein tkinter. Mit dem Python von uv geht es: "
            "uv sync --managed-python --group installer"
        ) from None


def main() -> None:
    check_python()
    for folder in (STAGE, DIST, OUTPUT, BUILD / "dmg", BUILD / "deb"):
        shutil.rmtree(folder, ignore_errors=True)
    for folder in (STAGE, OUTPUT):
        folder.mkdir(parents=True)
    stage_code()
    build_wireproxy()
    program = build_program()
    pack = windows_installer if WINDOWS else macos_installer if MACOS else linux_installer
    result = pack(program)
    print(f"Fertig: {result} ({result.stat().st_size / 1024**2:.0f} MB)")


if __name__ == "__main__":
    main()
