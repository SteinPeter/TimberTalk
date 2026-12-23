# Der Einstieg des installierten Programms. PyInstaller macht daraus TimberTalk(.exe).
#
# Der Code von TimberTalk liegt im Programmordner genau wie im Repository: backend/, frontend/ und
# cad/ nebeneinander. So finden load_features() und main.py ihre Dateien ohne Sonderweg.

import sys
from pathlib import Path

sys.dont_write_bytecode = True  # im Programmordner entsteht nach der Installation nichts Neues
sys.path.insert(0, str(Path(sys._MEIPASS) / "backend"))

from timbertalk.launcher import main  # noqa: E402

sys.exit(main())
