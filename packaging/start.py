# Der Einstieg des installierten Programms. PyInstaller macht daraus TimberTalk(.exe).
#
# Der Code von TimberTalk liegt im Programmordner genau wie im Repository: backend/, frontend/ und
# cad/ nebeneinander. So finden load_features() und main.py ihre Dateien ohne Sonderweg.

import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # im Programmordner entsteht nach der Installation nichts Neues

# Unter Linux zeigt LD_LIBRARY_PATH auf die mitgelieferten Bibliotheken. Fremde Programme, die
# TimberTalk startet (Browser, Ollama), brauchen die des Systems, sonst stürzen sie womöglich ab.
if sys.platform == "linux":
    original = os.environ.pop("LD_LIBRARY_PATH_ORIG", None)
    os.environ.pop("LD_LIBRARY_PATH", None)
    if original:
        os.environ["LD_LIBRARY_PATH"] = original

sys.path.insert(0, str(Path(sys._MEIPASS) / "backend"))

from timbertalk.launcher import main  # noqa: E402

sys.exit(main())
