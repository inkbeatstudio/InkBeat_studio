import os
import shutil
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("INKBEAT_NO_APP_HOME", "1")
os.environ.setdefault("INKBEAT_NO_FETCH", "1")

PREFIXES = ("inkbeat_core_", "inkbeat_hear_", "inkbeat_models_", "inkbeat_create_", "inkbeat_extra_", "inkbeat_fx_")


def _esc(s):
    return s.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def pytest_runtest_logreport(report):
    if not os.environ.get("GITHUB_ACTIONS") or not report.failed:
        return
    loc = report.location
    lines = [x for x in (report.longreprtext or "").splitlines() if x.strip()]
    msg = "\n".join(lines[-12:])[-1800:]
    line = f"::error file={loc[0]},line={(loc[1] or 0) + 1},title={_esc(report.nodeid)[:200]}::{_esc(msg)}\n"
    enc = getattr(sys.__stdout__, "encoding", None) or "utf-8"
    sys.__stdout__.write(line.encode(enc, "replace").decode(enc, "replace"))
    sys.__stdout__.flush()


def pytest_sessionfinish(session, exitstatus):
    if os.environ.get("INKBEAT_TEST_HOME"):
        return
    keep = {os.environ.get("HOME", ""), os.environ.get("TORCH_HOME", "")}
    for d in Path(tempfile.gettempdir()).iterdir():
        if d.is_dir() and d.name.startswith(PREFIXES):
            shutil.rmtree(d, ignore_errors=True)
    for k in keep:
        if k and Path(k).name.startswith(PREFIXES):
            shutil.rmtree(k, ignore_errors=True)
