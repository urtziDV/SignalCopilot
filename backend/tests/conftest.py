"""Test isolation: never touch the real backend/data database.

This runs before any test module imports app.config, so the global settings pick
up a throw-away data directory. Temp files also go under that directory to keep
the workspace clean.
"""

import atexit
import os
import shutil
import tempfile

_DATA_DIR = tempfile.mkdtemp(prefix="signalcopilot-tests-")
_TMP_DIR = os.path.join(_DATA_DIR, "tmp")
os.makedirs(os.path.join(_DATA_DIR, "data"), exist_ok=True)
os.makedirs(_TMP_DIR, exist_ok=True)
os.environ["SIGNALCOPILOT_DATA_DIR"] = os.path.join(_DATA_DIR, "data")
os.environ["TMP"] = _TMP_DIR
os.environ["TEMP"] = _TMP_DIR
tempfile.tempdir = _TMP_DIR
def _cleanup() -> None:
    # Dispose the SQLite engine so Windows releases the file handles, then retry.
    try:
        import asyncio
        from app.db.database import engine

        asyncio.run(engine.dispose())
    except Exception:
        pass
    for _ in range(3):
        shutil.rmtree(_DATA_DIR, ignore_errors=True)
        if not os.path.exists(_DATA_DIR):
            break
        import time

        time.sleep(0.2)


atexit.register(_cleanup)
