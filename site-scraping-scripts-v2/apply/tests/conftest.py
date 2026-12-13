"""Tests never touch the real databases: apply.sqlite is copied to a temp folder and desk.sqlite is made there too.
(The old tests set APPLY_DB=:memory: inside one test module, after other modules had already imported apply, so a
run of the whole folder wrote a 'dummy:123' row into the real apply.sqlite and created desk.sqlite.)"""
import os
import shutil
import tempfile
from pathlib import Path

_tmp = Path(tempfile.mkdtemp(prefix="apply-tests-"))
_real = Path(__file__).resolve().parent.parent / "apply.sqlite"
if "APPLY_DB" not in os.environ or os.environ["APPLY_DB"] != ":memory:":
    if _real.exists():
        shutil.copy(_real, _tmp / "apply.sqlite")
    os.environ["APPLY_DB"] = str(_tmp / "apply.sqlite")
os.environ["DESK_DB"] = str(_tmp / "desk.sqlite")
os.environ["DESK_DRAFTS"] = str(_tmp / "drafts")
os.environ["SYSTEMS_RUNS_DIR"] = str(_tmp / "system-tests")
