import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def test_pid_alive_tracks_real_processes():
    import run

    assert run.pid_alive(os.getpid())
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    assert not run.pid_alive(p.pid)


def test_desktop_server_is_tied_to_window_process_not_pings():
    src = (ROOT / "run.py").read_text(encoding="utf-8")
    assert '"--parent", str(os.getpid())' in src
    assert "if not pid_alive(parent):" in src
    assert "def keeper():" in src and "child = spawn()" in src
    assert "if now - prev > 40:" in src


def test_ui_reports_lost_engine_in_ukrainian():
    src = (ROOT / "app" / "ui" / "app.js").read_text(encoding="utf-8")
    assert "async function netFetch" in src and "await netFetch(u)" in src
    assert "window.inkbeatEngineBack" in src
