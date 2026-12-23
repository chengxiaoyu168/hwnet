"""Builds a copy of the page that needs no server: the market engine runs in the browser.

    npm pack pyodide && tar xzf pyodide-*.tgz       # unpacks to ./package
    python -m web.preview out/preview package

Receipts stay unsigned there, juries use a local random number, and chain data is ``network.json``.
"""

from __future__ import annotations

import json
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
ENGINE = ["web/__init__.py", "web/api.py", "web/market.py", "web/matching.py", "web/parts.py", "web/parts.json", "web/seed.py", "web/trial.py", "hwnet/__init__.py", "hwnet/builds.py", "hwnet/circuit.py",
          "hwnet/config.py", "hwnet/diagnosis.py", "hwnet/jury.py", "hwnet/orders.py", "hwnet/receipts.py"]
# receipts.py imports two names from the SDK, which has no browser build. Unsigned receipts never pass this check.
STUB = {"bittensor/__init__.py": "", "bittensor/sp_core.py": "CRYPTO_SR25519 = 1\n\n\ndef verify(*args, **kwargs):\n    return False\n"}
RUNTIME = ["pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "pyodide-lock.json"]
UNUSED = ("_pyrepl", "dbm", "ensurepip", "html", "multiprocessing", "pdb.py", "pydoc", "sqlite3", "unittest", "venv", "wsgiref", "xml", "xmlrpc")


def build(out: Path, pyodide: Path) -> None:
    shutil.copytree(ROOT / "web" / "static", out, dirs_exist_ok=True)
    (out / "pyodide").mkdir(exist_ok=True)
    for name in RUNTIME:
        shutil.copy(pyodide / name, out / "pyodide" / name)
    # hosts often refuse archives, so Python's library travels as readable text and is packed again in the browser
    with zipfile.ZipFile(pyodide / "python_stdlib.zip") as z:
        library = {n: z.read(n).decode() for n in z.namelist() if n.endswith(".py") and not n.startswith(UNUSED)}
    (out / "pyodide" / "stdlib.json").write_text(json.dumps(library))
    (out / "python.json").write_text(json.dumps(STUB | {p: (ROOT / p).read_text() for p in ENGINE}, indent=1))
    page = (ROOT / "web" / "static" / "index.html").read_text()
    (out / "index.html").write_text(page.replace('<meta name="color-scheme"', '<meta name="hwnet-mode" content="preview">\n<meta name="color-scheme"', 1))


if __name__ == "__main__":
    build(Path(sys.argv[1]), Path(sys.argv[2]))
